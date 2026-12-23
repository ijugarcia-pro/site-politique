"""Les dossiers de rédaction : de quoi écrire la fiche d'une loi sans rien chercher ailleurs.

Usage :
    python -m pipeline.dossiers [--jours 21] [--numeros 10502,10429] [--sortie FICHIER]

Pour chaque vote récent sur un texte entier (loi ou résolution, hors motions de censure), et pour
les amendements les plus disputés, un dossier réunit des sources officielles, et rien d'autre :
- le résultat du vote et la position de chaque groupe (data/site.duckdb) ;
- le texte voté, article par article : le texte adopté s'il est déjà en ligne, sinon celui de la
  commission, avec les amendements adoptés en séance (l'Assemblée publie le texte adopté une
  dizaine de jours après le vote) ;
- pour un amendement : ce qu'il écrit dans la loi, l'explication de son auteur, et la discussion
  de cet amendement seulement ;
- l'exposé des motifs du texte déposé : les arguments des auteurs, pour comprendre ;
- les prises de parole des députés dans l'hémicycle, chacune avec son auteur, son groupe et son
  adresse sur le site de l'Assemblée. Une citation se vérifie donc mot pour mot
  (pipeline/fiches.py) et se relit d'un clic.
La séance de la semaine (data/semaines/) donne aussi les votes annoncés qui attendent une carte.

Le résultat est publié avec le site (/donnees/a-rediger.json) : la routine qui prépare les
brouillons du lundi le lit, Julien valide, et le pipeline n'affiche que ce qu'il a validé
(docs/fiches-de-loi.md).
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
import zipfile
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from xml.etree import ElementTree

import duckdb
import httpx

from pipeline.an import champ
from pipeline.export_site import LIEN_DOSSIER, LIEN_SCRUTIN, devenir
from pipeline.vulgarisation import (
    URL_DOCUMENT,
    articles,
    cle_article,
    expose_des_motifs,
    normaliser,
    texte_du_html,
)

RACINE = Path(__file__).resolve().parent.parent
BASE = RACINE / "data" / "site.duckdb"
RAW = RACINE / "data" / "raw"
DEBATS = RAW / "syseron.xml.zip"
SORTIE = RACINE / "export" / "site" / "a-rediger.json"
JOURS = 21
MAX_TEXTE = 500_000     # caractères du texte voté gardés dans le dossier
MAX_DEBATS = 110_000    # caractères de prises de parole gardés par vote
MIN_PAROLE = 220        # une intervention plus courte n'est pas un argument
CATEGORIES = ("ensemble", "résolution")
# Les amendements proposés à la rédaction : assez de votants, un vrai désaccord, et pas ceux qui
# suppriment un article (« oui » y voudrait dire « non »). Le tri ne regarde ni l'auteur ni le
# camp qui gagne ; le choix de fond revient à la rédaction, puis à Julien.
AMENDEMENT_VOTANTS = 100
AMENDEMENT_MINORITE = 0.2
AMENDEMENTS_MAX = 25
MIN_PAROLE_AMENDEMENT = 120
TITRE_AMENDEMENT = re.compile(r"^l.amendement n° ?((?:[IVX]+-)?[A-Z]*\d+)")
INTERRUPTION = re.compile(r"rappels? au règlement|suspension|faits? personnels?|\(suite\)", re.I)
PRESENTATION = re.compile(r"amendements?,? n[^.;]*?discussion commune|"
                          r"pour (?:soutenir|défendre) (?:l.|les )(?:sous-)?amendements? [^.;]*")
LIEN_SEANCE = ("https://www.assemblee-nationale.fr/dyn/17/comptes-rendus/seance/"
               "session-{session}-de-{annees}/{seance}")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre")
RANGS = {"1": "premiere", "2": "deuxieme", "3": "troisieme", "4": "quatrieme"}
LIEN_AMENDEMENT = "https://www.assemblee-nationale.fr/dyn/17/amendements/{uid}"
GOUVERNEMENT = "Gouvernement"
XMLNS = "{http://schemas.assemblee-nationale.fr/referentiel}"


# --- Textes ------------------------------------------------------------------------------------

def telecharger_document(client: httpx.Client, uid: str) -> str | None:
    """Le texte d'un document de l'Assemblée, ou None s'il n'est pas en ligne."""
    reponse = client.get(URL_DOCUMENT.format(uid=uid))
    if reponse.status_code == 404:
        return None
    reponse.raise_for_status()
    return texte_du_html(reponse.text)


def contenu(texte: str) -> dict[str, str]:
    """Les articles d'un texte. Une résolution adoptée n'a pas d'intitulé d'article : son contenu
    suit la formule d'adoption."""
    sortie = articles(texte)
    if not sortie:
        m = re.search(r"dont la teneur suit.*?^(L.Assemblée nationale,.*?)(?=^Délibéré en séance)",
                      texte, re.S | re.M)
        if m:
            sortie = {"Article unique": m[1].strip()}
    return sortie


def documents_dossier(archive: Path) -> dict[str, dict]:
    """Par dossier : ses textes adoptés par l'Assemblée et les numéros de tous ses documents."""
    sortie: dict[str, dict] = {}
    with zipfile.ZipFile(archive) as z:
        for nom in z.namelist():
            if not nom.startswith("json/document/"):
                continue
            uid = nom.rsplit("/", 1)[-1].removesuffix(".json")
            if "ANR5L17B" not in uid:
                continue
            dossier = champ(json.loads(z.read(nom)), "document", "dossierRef")
            if not dossier:
                continue
            d = sortie.setdefault(dossier, {"adoptes": [], "numeros": set()})
            m = re.search(r"ANR5L17B(TA)?(TC)?(\d+)$", uid)
            if m and m[1]:
                d["adoptes"].append(uid)
            elif m:
                d["numeros"].add(str(int(m[3])))
    return sortie


def deja_votes(texte: str, precedents: list[str],
               lire: Callable[[str], str | None]) -> dict | None:
    """Les articles dont le texte voté ne parle pas : les deux chambres les avaient déjà votés
    dans les mêmes termes, ils font partie de la loi. On les reprend de la version précédente la
    plus récente qui en donne le contenu (elle peut elle-même n'écrire que « Conforme »)."""
    lignes = re.findall(r"(?m)^Articles? .*$", texte)
    cites = {cle_article(x) for a in lignes
             for x in re.split(r", | et ", re.sub(r"^Articles? |\s*\(.*$", "", a))}
    # Un texte final parfois renuméroté de 1 à n, sans « bis » ni trou, est complet : comparer ses
    # numéros à ceux d'avant n'aurait pas de sens.
    simples = {int(c.removesuffix("er")) for c in cites if re.fullmatch(r"\d+(er)?", c)}
    if len(simples) == len(cites) and simples == set(range(1, len(simples) + 1)):
        return None
    # « Articles 4 bis AA à 4 bis AE (Supprimés) » : tout ce qui se trouve entre les deux.
    plages = [(cle_article(a), cle_article(b)) for a, b in re.findall(
        r"(?m)^Articles (.+?) à (.+?)\s*(?:\(.*)?$", texte)]
    sortie: dict[str, dict] = {}
    for doc in precedents:
        precedent = lire(doc)
        if not precedent:
            continue
        contenus = articles(precedent)
        ordre = [cle_article(a) for a in contenus]
        exclus = set(cites)
        for a, b in plages:
            if a in ordre and b in ordre:
                exclus |= set(ordre[ordre.index(a):ordre.index(b) + 1])
            elif a.isdigit() and b.isdigit():
                exclus |= {str(n) for n in range(int(a), int(b) + 1)}
        nouveaux = {a: c for a, c in contenus.items()
                    if cle_article(a) not in exclus
                    and not re.match(r"\W*(conforme|supprim|suppression)", normaliser(c))}
        if nouveaux and not sortie:
            sortie = {"uid": doc, "url": URL_DOCUMENT.format(uid=doc), "articles": {}}
        for a, c in nouveaux.items():
            sortie["articles"][a] = c
            cites.add(cle_article(a))
        # Un article absent d'une version plus récente et de celle-ci n'est pas à chercher plus
        # loin, sauf si cette version le dit « conforme » : son contenu est dans la précédente.
        if not re.search(r"(?mi)^\W*conformes?\W*$|\(conformes?\)", precedent):
            break
    return sortie or None


def texte_vote(con: duckdb.DuckDBPyConnection, dossier: str, uid: str, jour: date,
               docs: dict, lire: Callable[[str], str | None]) -> dict | None:
    """Le texte voté : le texte adopté s'il est en ligne et daté du vote, sinon la dernière
    version soumise au vote (commission, commission mixte paritaire ou dépôt)."""
    d = docs.get(dossier, {"adoptes": [], "numeros": set()})
    quand = f"{jour.day} {MOIS[jour.month - 1]} {jour.year}"
    dernier = max((int(re.search(r"BTA(\d+)$", u)[1]) for x in docs.values()
                   for u in x["adoptes"]), default=0)
    prefixe = next((u[:4] for u in con.execute(
        "SELECT texte_associe FROM etape WHERE dossier_uid = ? AND texte_associe LIKE 'P%ANR5%'",
        [dossier]).fetchone() or []), "PION")
    # Un texte adopté peut être en ligne avant d'entrer dans l'archive des dossiers.
    essais = sorted(d["adoptes"], reverse=True) + [
        f"{prefixe}ANR5L17BTA{n:04d}" for n in range(dernier + 1, dernier + 13)]
    for doc in essais:
        texte = lire(doc)
        if not texte:
            continue
        entete = texte[:2500]
        if re.search(r"Assemblée nationale n.a pas adopté", entete):
            continue  # un texte rejeté : la page ne dit que le rejet, pas le contenu
        cite = set(re.findall(r"\d+", entete)) & d["numeros"]
        if re.search(rf"\b{re.sub('^1 ', '1(?:er)? ', quand)}\b", entete) and cite:
            sortie = {"uid": doc, "version": "adopté", "url": URL_DOCUMENT.format(uid=doc),
                      "articles": contenu(texte)}
            # Après une navette, le texte adopté ne reprend que les articles encore en discussion.
            avant = [u for u in sorted(d["adoptes"], reverse=True) if u < doc]
            navette = [u for (u,) in con.execute("""
                SELECT texte_associe FROM etape
                WHERE dossier_uid = ? AND date < ? AND libelle LIKE '%navette%'
                  AND regexp_matches(texte_associe, '^P[A-Z]+ANR5L17B[0-9]+$')
                ORDER BY date DESC""", [dossier, jour]).fetchall()]
            if deja := deja_votes(texte, avant + navette, lire) if avant or navette else None:
                sortie["articles_deja_votes"] = deja
            return sortie
    ligne = con.execute("""
        SELECT coalesce(texte_adopte, texte_associe) AS t, date FROM etape
        WHERE dossier_uid = ? AND date <= ? AND regexp_matches(
              coalesce(texte_adopte, texte_associe), '^P[A-Z]+ANR5L17B(TC)?[0-9]+$')
        ORDER BY date DESC, texte_adopte IS NULL, ordre DESC LIMIT 1""", [dossier, jour]).fetchone()
    if not ligne:
        return None
    texte = lire(ligne[0])
    if not texte:
        return None
    version = "commission" if "BTC" in ligne[0] else "déposé"
    sortie = {"uid": ligne[0], "version": version, "url": URL_DOCUMENT.format(uid=ligne[0]),
              "depuis": ligne[1].isoformat(), "articles": articles(texte)}
    # Le texte d'une commission mixte paritaire remplace par des points les articles déjà votés
    # dans les mêmes termes par les deux chambres : on les reprend du dernier texte adopté.
    if "……" in texte:
        if deja := deja_votes(texte, sorted(d["adoptes"], reverse=True), lire):
            sortie["articles_deja_votes"] = deja
    return sortie


def expose(con: duckdb.DuckDBPyConnection, dossier: str,
           lire: Callable[[str], str | None]) -> str | None:
    """L'exposé des motifs du premier texte déposé (à l'Assemblée ; sinon rien)."""
    for (uid,) in con.execute("""
            SELECT texte_associe FROM etape WHERE dossier_uid = ?
              AND regexp_matches(texte_associe, '^P[A-Z]+ANR5L1[67]B[0-9]+$')
            ORDER BY date LIMIT 2""", [dossier]).fetchall():
        texte = lire(uid)
        motifs = expose_des_motifs(texte) if texte else None
        if motifs:
            return motifs[:20_000]
    return None


# --- Débats ------------------------------------------------------------------------------------

def propre(element) -> str:
    """Le texte d'un élément, balises retirées, un espace à chaque retour à la ligne."""
    brut = ElementTree.tostring(element, encoding="unicode", method="xml")
    brut = re.sub(r"<(?:\w+:)?br\s*/>", " ", brut)
    texte = html.unescape(re.sub(r"<[^>]+>", "", brut)).replace("\xa0", " ").replace(" ", " ")
    return re.sub(r"\s+", " ", texte).strip()


def adresse_seance(meta: dict) -> str | None:
    """L'adresse publique d'une séance, d'après sa date, son rang et sa session."""
    # L'archive écrit la session de plusieurs façons (« Session ordinaire 2025 -2026 », « Première
    # session extraordinaire 2026 ») : son type se lit là, ses années se déduisent de la date.
    session = re.match(r"(?:première )?session (ordinaire|extraordinaire)\b",
                       meta.get("session") or "", re.I)
    m = re.match(r"(\w+) (\d+)(?:er)? (\w+) (\d{4})", (meta.get("jour") or "").strip())
    if not session or not m:
        return None
    sans_accent = m[3].translate(str.maketrans("éèûô", "eeuo"))
    # Une séance unique dans la journée n'a pas de rang.
    rang = f"{RANGS[meta['rang']]}-seance" if meta.get("rang") in RANGS else "seance"
    jour = "1er" if int(m[2]) == 1 else f"{int(m[2]):02d}"
    debut = int(m[4]) - (m[3] not in ("octobre", "novembre", "décembre"))
    return LIEN_SEANCE.format(session=session[1].lower(), annees=f"{debut}-{debut + 1}",
                              seance=f"{rang}-du-{m[1]}-{jour}-{sans_accent}-{m[4]}")


def seances(archive: Path, depuis: date) -> list[tuple[dict, ElementTree.Element]]:
    """Les comptes rendus depuis une date, du plus ancien au plus récent."""
    sortie = []
    with zipfile.ZipFile(archive) as z:
        for nom in z.namelist():
            if not nom.endswith(".xml"):
                continue
            brut = z.read(nom)
            m = re.search(rb"<dateSeance>(\d{4})(\d\d)(\d\d)", brut[:4000])
            if not m or date(*(int(x) for x in m.groups())) < depuis:
                continue
            racine = ElementTree.fromstring(brut)
            f = lambda c, r=racine: r.findtext(f"{XMLNS}metadonnees/{XMLNS}{c}")  # noqa: E731
            meta = {"date": date(*(int(x) for x in m.groups())), "jour": f("dateSeanceJour"),
                    "rang": f("numSeanceJour"), "session": f("session"),
                    "numero": int(f("numSeance") or 0)}
            sortie.append((meta, racine))
    return sorted(sortie, key=lambda s: (s[0]["date"], s[0]["numero"]))


def radicaux(texte: str) -> set[str]:
    """Le début des mots qui comptent : « renforcer » et « renforcement » se ressemblent."""
    simple = unicodedata.normalize("NFD", texte.lower())
    simple = "".join(c for c in simple if not unicodedata.combining(c))
    return {m[:5] for m in re.findall(r"[a-z]{5,}", simple)}


def numeros_du_jour(racine: ElementTree.Element, titres: str) -> set[str]:
    """Les numéros de document sous lesquels la séance annonce ce texte. En dernière lecture, le
    compte rendu cite parfois un numéro absent du dossier (celui du Sénat) : on reconnaît alors
    le texte à son titre. À n'utiliser que le jour du vote."""
    connus, sortie = radicaux(titres), set()
    for e in racine.iter(f"{XMLNS}point"):
        titre = e.find(f"{XMLNS}texte")
        if e.get("nivpoint") != "1" or titre is None:
            continue
        mots = radicaux(propre(titre))
        # Un titre court (« Droit à l'aide à mourir ») doit se retrouver en entier.
        if len(mots) >= 2 and len(mots & connus) >= (0.8 if len(mots) >= 4 else 1) * len(mots):
            sortie |= set(re.findall(r"\d{3,}", e.get("valeur") or ""))
    return sortie


def paroles(racine: ElementTree.Element, numeros: set[str]) -> tuple[list[dict], set[str]]:
    """Les prises de parole sur un texte (reconnu par ses numéros de document) et les numéros
    des amendements adoptés pendant son examen."""
    dans_texte, moment = False, ""
    sortie, adoptes = [], set()
    for e in racine.iter():
        if e.tag == f"{XMLNS}point":
            niveau = e.get("nivpoint")
            titre = e.find(f"{XMLNS}texte")
            intitule = propre(titre) if titre is not None else ""
            if niveau == "1":
                dans_texte = bool(set(re.findall(r"\d{3,}", e.get("valeur") or "")) & numeros)
                moment = intitule
            elif niveau in ("2", "3") and dans_texte and intitule:
                moment = intitule
        elif e.tag == f"{XMLNS}paragraphe" and dans_texte:
            corps = e.find(f"{XMLNS}texte")
            texte = propre(corps) if corps is not None else ""
            # « (L'amendement n° 12, modifié, est adopté.) », « (Les amendements … sont adoptés.) »
            for m in re.finditer(r"\(Les? [^()]*?amendements?[^()]*?adoptés?[^()]*\)|"
                                 r"\(L.amendement[^()]*?adopté[^()]*\)", texte):
                if "pas adopté" not in m[0]:
                    adoptes |= set(re.findall(r"\d+", m[0]))
            acteur = e.get("id_acteur") or ""
            orateur = e.findtext(f"{XMLNS}orateurs/{XMLNS}orateur/{XMLNS}nom") or ""
            if len(texte) < MIN_PAROLE or not acteur.startswith("PA") or "président" in orateur:
                continue
            sortie.append({"id": e.get("id_syceron"), "depute": acteur, "orateur": orateur,
                           "moment": moment, "texte": texte})
    return sortie, adoptes


def paroles_amendement(racine: ElementTree.Element, numeros: set[str],
                       amendement: str) -> list[dict]:
    """Les prises de parole sur un amendement : de sa présentation (ou de celle du premier de la
    discussion commune) jusqu'à son vote."""
    dans_texte, bloc, vise, moment = False, [], False, ""
    memes = lambda v: amendement in re.findall(r"(?:[IVX]+-)?[A-Z]*\d+", v or "")  # noqa: E731
    for e in racine.iter():
        if e.tag == f"{XMLNS}point" and e.get("nivpoint") == "1":
            dans_texte = bool(set(re.findall(r"\d{3,}", e.get("valeur") or "")) & numeros)
            bloc, vise = [], False
        elif e.tag in (f"{XMLNS}point", f"{XMLNS}paragraphe") and dans_texte:
            corps = e.find(f"{XMLNS}texte")
            texte = propre(corps) if corps is not None else ""
            code = e.get("code_grammaire") or ""
            if e.tag == f"{XMLNS}point":
                if e.get("nivpoint") in ("2", "3"):
                    # Un rappel au règlement coupe la discussion, qui reprend sous « (suite) ».
                    if vise and INTERRUPTION.search(texte):
                        continue
                    if vise:
                        return bloc
                    bloc, moment = [], texte or moment
            # Sur un titre d'article (niveaux 2 et 3), « valeur » est le numéro de l'article.
            if code.startswith("DISC") and e.get("nivpoint") not in ("2", "3"):
                vise = vise or memes(e.get("adt")) or memes(e.get("valeur"))
            # Parfois, seule la phrase de la présidence dit de quel amendement on parle :
            # « Trois amendements, nos 7 et 8, peuvent être soumis à une discussion commune »,
            # « La parole est à Mme Untel, pour soutenir l'amendement no 7 ».
            vise = vise or any(memes(m[0]) for m in PRESENTATION.finditer(texte))
            if e.tag == f"{XMLNS}point":
                continue
            # « (L'amendement no 75 est adopté.) », avec ou sans scrutin public : fin d'un vote.
            if (re.match(r"\(L(?:.|es )(?:sous-)?amendements? (?:identiques )?n", texte)
                    and re.search(r"adopté|retiré|tombe", texte)):
                if memes(e.get("valeur")) or (vise and memes(texte)):
                    return bloc
                if not vise:
                    bloc = []
                continue
            acteur = e.get("id_acteur") or ""
            orateur = e.findtext(f"{XMLNS}orateurs/{XMLNS}orateur/{XMLNS}nom") or ""
            if (len(texte) >= MIN_PAROLE_AMENDEMENT and acteur.startswith("PA")
                    and "président" not in orateur and not code.startswith("SCRUT")):
                qualite = e.findtext(f"{XMLNS}orateurs/{XMLNS}orateur/{XMLNS}qualite") or ""
                bloc.append({"id": e.get("id_syceron"), "depute": acteur, "orateur": orateur,
                             "moment": moment, "texte": texte,
                             "ministre": bool(re.search(r"ministre|secrétaire d.État", qualite))})
    return bloc if vise else []


def priorite(moment: str) -> int:
    """Les explications de vote d'abord, puis la discussion générale, puis le détail."""
    m = moment.lower()
    for rang, mot in enumerate(("explication", "vote sur l", "discussion générale",
                                "motion", "présentation")):
        if mot in m:
            return rang
    return 9


def debats(comptes_rendus: list, numeros: set[str], groupes: dict[str, tuple[str, str]],
           noms: dict[str, str], jusqu_a: date, texte_du: date | None = None,
           amendement: str | None = None, titres: str = "") -> tuple[list[dict], set[str]]:
    retenues, adoptes = [], set()
    for meta, racine in comptes_rendus:
        if meta["date"] > jusqu_a or (amendement and meta["date"] != jusqu_a):
            continue
        cites = numeros | (numeros_du_jour(racine, titres) if meta["date"] == jusqu_a else set())
        siennes, numeros_adoptes = ((paroles_amendement(racine, cites, amendement), set())
                                    if amendement else paroles(racine, cites))
        # Un numéro d'amendement ne vaut que pour la version du texte soumise au vote.
        if texte_du and meta["date"] >= texte_du:
            adoptes |= numeros_adoptes
        lien = adresse_seance(meta)
        for p in siennes:
            if not lien:
                continue
            if p.get("ministre"):
                # Sur un amendement, la réponse du gouvernement est souvent la seule voix contre.
                nom = re.sub(r"^(M\.|Mme)\s+", "", p["orateur"].replace("\xa0", " ")).strip(" .,")
                sigle, groupe = GOUVERNEMENT, GOUVERNEMENT
            elif p["depute"] in groupes:
                nom, (sigle, groupe) = noms[p["depute"]], groupes[p["depute"]]
            else:
                continue  # un ministre, ou un sénateur : pas un député du site
            retenues.append({"id": p["id"], "depute": p["depute"], "nom": nom,
                             "sigle": sigle, "groupe": groupe, "date": meta["date"].isoformat(),
                             "moment": p["moment"], "url": f"{lien}#{p['id']}",
                             "texte": p["texte"]})
    # Le plus utile d'abord, dans la limite de taille ; rendu dans l'ordre des débats. Le débat du
    # jour du vote passe avant celui des lectures d'avant : un groupe a pu changer d'avis.
    ordre = sorted(range(len(retenues)), key=lambda i: (
        retenues[i]["date"] != jusqu_a.isoformat(),
        priorite(retenues[i]["moment"]), -date.fromisoformat(retenues[i]["date"]).toordinal(),
        -len(retenues[i]["texte"])))
    gardes, total = set(), 0
    for i in ordre:
        if total + len(retenues[i]["texte"]) > MAX_DEBATS:
            continue
        total += len(retenues[i]["texte"])
        gardes.add(i)
    return [p for i, p in enumerate(retenues) if i in gardes], adoptes


def sans_balises(texte: str | None) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", texte or ""))).strip()


def amendement_vote(archive: Path, dossier_uid: str, seance: str, titre: str) -> dict | None:
    """L'amendement soumis à un scrutin : même dossier, même numéro, même séance.

    La séance manque dans l'archive les premiers jours : le dernier texte examiné fait alors foi,
    si l'auteur et la rectification annoncés par le scrutin concordent."""
    m = TITRE_AMENDEMENT.match(titre)
    if not m or not archive.exists():
        return None
    numero, chiffres = m[1], re.search(r"\d+$", m[1])[0]
    trouves = []
    with zipfile.ZipFile(archive) as z:
        for nom in z.namelist():
            if (not nom.startswith(f"json/{dossier_uid}/")
                    or not re.search(rf"P\dD\dN0*{chiffres}\.json$", nom)):
                continue
            a = json.loads(z.read(nom))["amendement"]
            sa_seance = a.get("seanceDiscussionRef")
            sa_seance = sa_seance if isinstance(sa_seance, str) else ""
            long = re.match(r"[A-Z0-9-]+", champ(a, "identification", "numeroLong"))[0]
            # Au budget, l'archive écrit « I-628 » (la partie) et le scrutin « 628 » : la même
            # séance est alors exigée, les deux parties se partageant les numéros.
            partie = long in (f"I-{numero}", f"II-{numero}") and sa_seance == seance
            if (champ(a, "identification", "prefixeOrganeExamen") == "AN"
                    and (partie or (long == numero and sa_seance in ("", seance)))):
                trouves.append((sa_seance, re.search(r"\d+$", a["texteLegislatifRef"])[0], a))
    if not trouves:
        return None
    sa_seance, _, a = max(trouves, key=lambda x: x[:2])
    rectifie = str(champ(a, "identification", "numeroRect") or "0") != "0"
    auteur = re.match(r"[^(]*?(?:\([^)]*rect[^)]*\) )?de (?:M\.|Mme) "
                      r"(.+?)(?: et | à l| après | avant |$)", titre)
    signataires = sans_balises(champ(a, "signataires", "libelle")).replace("\xa0", " ")
    if rectifie != ("rect.)" in titre) or (
            not sa_seance and not (auteur and normaliser(auteur[1]) in normaliser(signataires))):
        return None
    contenu_auteur = champ(a, "corps", "contenuAuteur") or {}
    dispositif = sans_balises(contenu_auteur.get("dispositif"))
    if not dispositif or re.match(r"Supprimer (cet article|l.article)", dispositif):
        return None
    return {"texte": {"uid": a["uid"], "version": "amendement",
                      "url": LIEN_AMENDEMENT.format(uid=a["uid"]),
                      "vise": champ(a, "pointeurFragmentTexte", "division", "articleDesignation"),
                      "articles": {f"Amendement n° {numero}": dispositif}},
            "expose": sans_balises(contenu_auteur.get("exposeSommaire"))[:20_000] or None}


def amendements(archive: Path, texte: str, numeros: set[str]) -> list[dict]:
    """Le contenu des amendements adoptés en séance sur un texte (dispositif et objet)."""
    if not numeros or not archive.exists():
        return []
    sortie = []
    with zipfile.ZipFile(archive) as z:
        # …BTC3604P0D1N000183 : P0 est la séance publique.
        noms = [n for n in z.namelist() if f"/{texte}/" in n
                and str(int(n.rsplit("N", 1)[-1].removesuffix(".json"))) in numeros]
        for nom in noms:
            a = json.loads(z.read(nom))["amendement"]
            contenu = champ(a, "corps", "contenuAuteur") or {}
            sortie.append({
                "numero": champ(a, "identification", "numeroLong"),
                "article": champ(a, "pointeurFragmentTexte", "division", "titre"),
                "dispositif": sans_balises(contenu.get("dispositif"))[:900],
                "objet": sans_balises(contenu.get("exposeSommaire"))[:350]})
    return sortie[:80]


# --- Assemblage --------------------------------------------------------------------------------

def dossier(con, ligne: tuple, docs: dict, comptes_rendus: list,
            lire: Callable[[str], str | None], archive_amendements: Path) -> dict:
    (uid, numero, jour, titre, sort, pour, contre, abst, solennel, dossier_uid, categorie,
     seance) = ligne
    d = con.execute("SELECT titre, chemin_an, procedure FROM dossier WHERE uid = ?",
                    [dossier_uid]).fetchone()
    positions = con.execute("""
        SELECT g.sigle, g.libelle, p.position, count(*) FILTER (v.position = 'pour'),
               count(*) FILTER (v.position = 'contre'),
               count(*) FILTER (v.position = 'abstention'), count(*)
        FROM vote v JOIN groupe g ON g.uid = v.groupe_uid
        LEFT JOIN position_groupe p ON p.groupe_uid = g.uid AND p.scrutin_uid = v.scrutin_uid
        WHERE v.scrutin_uid = ? GROUP BY ALL ORDER BY 7 DESC""", [uid]).fetchall()
    membres = {dep: (s, lib) for dep, s, lib in con.execute("""
        SELECT a.depute_uid, g.sigle, g.libelle FROM appartenance a
        JOIN groupe g ON g.uid = a.groupe_uid
        WHERE a.debut <= $j AND (a.fin IS NULL OR a.fin >= $j)""", {"j": jour}).fetchall()}
    noms = dict(con.execute("SELECT uid, prenom || ' ' || nom FROM depute").fetchall())
    numeros = docs.get(dossier_uid, {"numeros": set()})["numeros"]
    vise = TITRE_AMENDEMENT.match(titre) if categorie == "amendement" else None
    if categorie in ("amendement", "sous-amendement"):
        trouve = amendement_vote(archive_amendements, dossier_uid, seance, titre)
        if not trouve:
            raise ValueError("amendement introuvable, rectifié depuis, ou de suppression")
        texte, motifs, depuis = trouve["texte"], trouve["expose"], None
    else:
        texte, motifs = texte_vote(con, dossier_uid, uid, jour, docs, lire), None
        depuis = date.fromisoformat(texte.pop("depuis")) if texte and "depuis" in texte else None
    prises, adoptes = debats(comptes_rendus, numeros, membres, noms, jour, depuis,
                             vise[1] if vise else None, f"{d[0]} {titre}")
    changes = (amendements(archive_amendements, texte["uid"], adoptes)
               if texte and texte["version"] in ("commission", "déposé") else [])
    if texte:
        total, garde = 0, {}
        for nom, contenu in texte["articles"].items():
            if total + len(contenu) > MAX_TEXTE:
                texte["tronque"] = True
                break
            total += len(contenu)
            garde[nom] = contenu
        texte["articles"] = garde
    return {
        "uid": uid, "numero": numero, "date": jour.isoformat(), "titre": titre, "sort": sort,
        "type": ("amendement" if vise else
                 "résolution" if "proposition de résolution" in titre else "loi"),
        "solennel": solennel, "decompte": {"pour": pour, "contre": contre, "abstention": abst},
        "lien": LIEN_SCRUTIN.format(numero=numero),
        "dossier": {"uid": dossier_uid, "titre": d[0], "procedure": d[2],
                    "lien": LIEN_DOSSIER.format(chemin=d[1] or dossier_uid)},
        "groupes": [{"sigle": s, "libelle": lib, "position": p, "pour": a, "contre": b,
                     "abstention": c, "membres": m} for s, lib, p, a, b, c, m in positions],
        "texte": texte, "amendements_adoptes": changes,
        "expose": motifs or (None if vise else expose(con, dossier_uid, lire)),
        "paroles": prises,
        # Loi publiée, décision du Conseil constitutionnel : null tant que rien n'est connu.
        "devenir": devenir(con, dossier_uid, jour),
    }


def votes(con, jour: date, jours: int, numeros: list[int] | None) -> list[tuple]:
    """Les votes à expliquer, du plus récent au plus ancien : textes entiers (l'article unique
    d'une résolution en est un), puis les amendements les plus disputés."""
    colonnes = """uid, numero, date, titre, sort, pour_publie, contre_publie,
        abstentions_publiees, solennel, dossier_uid, categorie, seance_uid FROM scrutin s"""
    if numeros:
        return con.execute(f"""SELECT {colonnes} WHERE s.numero IN (SELECT unnest($n::INTEGER[]))
            AND NOT motion_censure AND dossier_uid IS NOT NULL ORDER BY numero DESC""",
                           {"n": numeros}).fetchall()
    depuis = jour - timedelta(days=jours)
    textes = con.execute(f"""SELECT {colonnes}
        WHERE s.date >= $d AND (s.solennel OR list_contains($c, s.categorie)
              OR (s.categorie = 'article' AND s.titre LIKE '%article unique%résolution%'))
          AND NOT motion_censure AND dossier_uid IS NOT NULL
        ORDER BY numero DESC""", {"d": depuis, "c": list(CATEGORIES)}).fetchall()
    disputes = con.execute(f"""SELECT {colonnes}
        WHERE s.date >= $d AND s.categorie = 'amendement' AND NOT s.solennel
          AND s.titre NOT LIKE '%suppression%' AND dossier_uid IS NOT NULL
          AND s.votants >= $v
          AND least(pour_publie, contre_publie) >= $m * (pour_publie + contre_publie)
        ORDER BY votants * least(pour_publie, contre_publie)
                 / (pour_publie + contre_publie) DESC, numero DESC LIMIT $n""",
        {"d": depuis, "v": AMENDEMENT_VOTANTS, "m": AMENDEMENT_MINORITE,
         "n": AMENDEMENTS_MAX}).fetchall()
    return textes + sorted(disputes, key=lambda x: -x[1])


def annonces(semaine: Path) -> dict | None:
    """Les votes de la séance de la semaine qui attendent encore une carte."""
    if not semaine.exists():
        return None
    s = json.loads(semaine.read_text(encoding="utf-8"))
    return {"lundi": s["lundi"], "vacances": s["vacances"],
            "votes": [{"cle": v["cle"], "date": v["date"], "objet": v["objet"],
                       "dossier_uid": v["dossier_uid"], "dossier": v["dossier"]}
                      for v in s["votes"] if v["type"] == "annonce" and not v["carte"]]}


def textes_annonces(con, seance: dict | None, lire: Callable[[str], str | None]) -> None:
    """Joint à chaque vote annoncé le dernier texte de commission (ou déposé) et l'exposé."""
    for v in (seance or {}).get("votes", []):
        v["texte"] = v["expose"] = None
        if not v["dossier_uid"]:
            continue
        ligne = con.execute("""
            SELECT coalesce(texte_adopte, texte_associe) FROM etape
            WHERE dossier_uid = ? AND regexp_matches(coalesce(texte_adopte, texte_associe),
                  '^P[A-Z]+ANR5L17B(TC)?[0-9]+$')
            ORDER BY date DESC, texte_adopte IS NULL, ordre DESC LIMIT 1""",
            [v["dossier_uid"]]).fetchone()
        texte = lire(ligne[0]) if ligne else None
        if texte:
            v["texte"] = {"uid": ligne[0], "url": URL_DOCUMENT.format(uid=ligne[0]),
                          "version": "commission" if "BTC" in ligne[0] else "déposé",
                          "articles": articles(texte)}
        v["expose"] = expose(con, v["dossier_uid"], lire)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("--jours", type=int, default=JOURS)
    p.add_argument("--numeros", default="")
    p.add_argument("--debats", type=Path, default=DEBATS)
    p.add_argument("--sortie", type=Path, default=SORTIE)
    args = p.parse_args()
    jour = date.today()
    numeros = [int(n) for n in args.numeros.split(",") if n.strip()] or None
    docs = documents_dossier(RAW / "Dossiers_Legislatifs.json.zip")
    sortie = {"produit_le": jour.isoformat(), "votes": [], "seance": None}
    con = duckdb.connect(str(BASE), read_only=True)
    try:
        lignes = votes(con, jour, args.jours, numeros)
        depuis = min((x[2] for x in lignes), default=jour) - timedelta(days=45)
        comptes_rendus = (seances(args.debats, depuis)
                          if lignes and args.debats.exists() else [])
        with httpx.Client(follow_redirects=True, timeout=60) as client:
            vus: dict[str, str | None] = {}

            def lire(uid: str) -> str | None:
                if uid not in vus:
                    vus[uid] = telecharger_document(client, uid)
                return vus[uid]

            for ligne in lignes:
                try:
                    sortie["votes"].append(dossier(con, ligne, docs, comptes_rendus, lire,
                                                   RAW / "Amendements.json.zip"))
                except (httpx.HTTPError, ValueError) as erreur:
                    # Un dossier impossible à réunir attend le passage suivant : les autres partent.
                    print(f"  n° {ligne[1]} : dossier non réuni ({erreur})")
            sortie["seance"] = annonces(RACINE / "export" / "site" / "semaine.json")
            try:
                textes_annonces(con, sortie["seance"], lire)
            except httpx.HTTPError as erreur:
                print(f"  séance : textes non joints ({erreur})")
    finally:
        con.close()
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    args.sortie.write_text(json.dumps(sortie, ensure_ascii=False, separators=(",", ":")),
                           encoding="utf-8")
    for v in sortie["votes"]:
        t = v["texte"]
        print(f"n° {v['numero']} · {v['type']} · {v['dossier']['titre'][:60]} · texte "
              f"{t['version'] + ' ' + t['uid'] if t else 'absent'} "
              f"({len(t['articles']) if t else 0} articles) · {len(v['amendements_adoptes'])} "
              f"amendements adoptés · {len(v['paroles'])} prises de parole, "
              f"{len({p['sigle'] for p in v['paroles']})} groupes")
    if sortie["votes"] and not any(v["paroles"] for v in sortie["votes"]):
        # Sans débats, pas d'arguments : la routine attend, et l'alerte du lundi le dit.
        print("::warning::Aucune prise de parole : comptes rendus absents ou illisibles")
    print(f"{args.sortie.name} : {args.sortie.stat().st_size // 1000} ko")
    return 0


if __name__ == "__main__":
    sys.exit(main())
