"""Les dossiers de rédaction : de quoi écrire la fiche d'une loi sans rien chercher ailleurs.

Usage :
    python -m pipeline.dossiers [--jours 21] [--numeros 10502,10429] [--sortie FICHIER]

Pour chaque vote récent sur un texte entier (hors motions de censure), un dossier réunit des
sources officielles, et rien d'autre :
- le résultat du vote et la position de chaque groupe (data/site.duckdb) ;
- le texte voté, article par article : le texte adopté s'il est déjà en ligne, sinon celui de la
  commission, avec les amendements adoptés en séance (l'Assemblée publie le texte adopté une
  dizaine de jours après le vote) ;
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
import zipfile
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from xml.etree import ElementTree

import duckdb
import httpx

from pipeline.an import champ
from pipeline.export_site import LIEN_DOSSIER, LIEN_SCRUTIN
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
MAX_TEXTE = 200_000     # caractères du texte voté gardés dans le dossier
MAX_DEBATS = 110_000    # caractères de prises de parole gardés par vote
MIN_PAROLE = 220        # une intervention plus courte n'est pas un argument
CATEGORIES = ("ensemble", "résolution")
LIEN_SEANCE = ("https://www.assemblee-nationale.fr/dyn/17/comptes-rendus/seance/"
               "session-{session}-de-{annees}/{seance}")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre")
RANGS = {"1": "premiere", "2": "deuxieme", "3": "troisieme", "4": "quatrieme"}
XMLNS = "{http://schemas.assemblee-nationale.fr/referentiel}"


# --- Textes ------------------------------------------------------------------------------------

def telecharger_document(client: httpx.Client, uid: str) -> str | None:
    """Le texte d'un document de l'Assemblée, ou None s'il n'est pas en ligne."""
    reponse = client.get(URL_DOCUMENT.format(uid=uid))
    if reponse.status_code == 404:
        return None
    reponse.raise_for_status()
    return texte_du_html(reponse.text)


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
        cite = set(re.findall(r"\d+", entete)) & d["numeros"]
        if re.search(rf"\b{re.sub('^1 ', '1(?:er)? ', quand)}\b", entete) and cite:
            return {"uid": doc, "version": "adopté", "url": URL_DOCUMENT.format(uid=doc),
                    "articles": articles(texte)}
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
        for doc in sorted(d["adoptes"], reverse=True):
            precedent = lire(doc)
            if not precedent:
                continue
            traites = {cle_article(a) for a in re.findall(r"(?m)^Article .*$", texte)}
            deja = {a: c for a, c in articles(precedent).items()
                    if cle_article(a) not in traites
                    and normaliser(c).strip("() .") != "conforme"}
            sortie["articles_deja_votes"] = {"uid": doc, "url": URL_DOCUMENT.format(uid=doc),
                                             "articles": deja}
            break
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
    session = re.match(r"Session (ordinaire|extraordinaire)(?: de)? (\d{4})-(\d{4})",
                       meta.get("session") or "")
    m = re.match(r"(\w+) (\d+)(?:er)? (\w+) (\d{4})", (meta.get("jour") or "").strip())
    if not session or not m:
        return None
    sans_accent = m[3].translate(str.maketrans("éèûô", "eeuo"))
    # Une séance unique dans la journée n'a pas de rang.
    rang = f"{RANGS[meta['rang']]}-seance" if meta.get("rang") in RANGS else "seance"
    jour = "1er" if int(m[2]) == 1 else f"{int(m[2]):02d}"
    return LIEN_SEANCE.format(session=session[1], annees=f"{session[2]}-{session[3]}",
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


def priorite(moment: str) -> int:
    """Les explications de vote d'abord, puis la discussion générale, puis le détail."""
    m = moment.lower()
    for rang, mot in enumerate(("explication", "vote sur l", "discussion générale",
                                "motion", "présentation")):
        if mot in m:
            return rang
    return 9


def debats(comptes_rendus: list, numeros: set[str], groupes: dict[str, tuple[str, str]],
           noms: dict[str, str], jusqu_a: date,
           texte_du: date | None = None) -> tuple[list[dict], set[str]]:
    retenues, adoptes = [], set()
    for meta, racine in comptes_rendus:
        if meta["date"] > jusqu_a:
            continue
        siennes, numeros_adoptes = paroles(racine, numeros)
        # Un numéro d'amendement ne vaut que pour la version du texte soumise au vote.
        if texte_du and meta["date"] >= texte_du:
            adoptes |= numeros_adoptes
        lien = adresse_seance(meta)
        for p in siennes:
            if p["depute"] not in groupes or not lien:
                continue  # un ministre, ou un sénateur : pas un député du site
            sigle, groupe = groupes[p["depute"]]
            retenues.append({"id": p["id"], "depute": p["depute"], "nom": noms[p["depute"]],
                             "sigle": sigle, "groupe": groupe, "date": meta["date"].isoformat(),
                             "moment": p["moment"], "url": f"{lien}#{p['id']}",
                             "texte": p["texte"]})
    # Le plus utile d'abord, dans la limite de taille ; rendu dans l'ordre des débats.
    ordre = sorted(range(len(retenues)), key=lambda i: (
        priorite(retenues[i]["moment"]), -date.fromisoformat(retenues[i]["date"]).toordinal(),
        -len(retenues[i]["texte"])))
    gardes, total = set(), 0
    for i in ordre:
        if total + len(retenues[i]["texte"]) > MAX_DEBATS:
            continue
        total += len(retenues[i]["texte"])
        gardes.add(i)
    return [p for i, p in enumerate(retenues) if i in gardes], adoptes


def amendements(archive: Path, texte: str, numeros: set[str]) -> list[dict]:
    """Le contenu des amendements adoptés en séance sur un texte (dispositif et objet)."""
    if not numeros or not archive.exists():
        return []
    sans_balises = lambda t: re.sub(  # noqa: E731
        r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()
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
    uid, numero, jour, titre, sort, pour, contre, abst, solennel, dossier_uid = ligne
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
    texte = texte_vote(con, dossier_uid, uid, jour, docs, lire)
    numeros = docs.get(dossier_uid, {"numeros": set()})["numeros"]
    depuis = date.fromisoformat(texte.pop("depuis")) if texte and "depuis" in texte else None
    prises, adoptes = debats(comptes_rendus, numeros, membres, noms, jour, depuis)
    changes = (amendements(archive_amendements, texte["uid"], adoptes)
               if texte and texte["version"] != "adopté" else [])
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
        "solennel": solennel, "decompte": {"pour": pour, "contre": contre, "abstention": abst},
        "lien": LIEN_SCRUTIN.format(numero=numero),
        "dossier": {"uid": dossier_uid, "titre": d[0], "procedure": d[2],
                    "lien": LIEN_DOSSIER.format(chemin=d[1] or dossier_uid)},
        "groupes": [{"sigle": s, "libelle": lib, "position": p, "pour": a, "contre": b,
                     "abstention": c, "membres": m} for s, lib, p, a, b, c, m in positions],
        "texte": texte, "amendements_adoptes": changes,
        "expose": expose(con, dossier_uid, lire), "paroles": prises,
    }


def votes(con, jour: date, jours: int, numeros: list[int] | None) -> list[tuple]:
    choix = ("s.numero IN (SELECT unnest($n::INTEGER[]))" if numeros
             else "s.date >= $d AND (s.solennel OR list_contains($c, s.categorie))")
    params = ({"n": numeros} if numeros
              else {"d": jour - timedelta(days=jours), "c": list(CATEGORIES)})
    return con.execute(f"""
        SELECT uid, numero, date, titre, sort, pour_publie, contre_publie, abstentions_publiees,
               solennel, dossier_uid FROM scrutin s
        WHERE {choix} AND NOT motion_censure AND dossier_uid IS NOT NULL
        ORDER BY numero DESC""", params).fetchall()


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
        print(f"n° {v['numero']} · {v['dossier']['titre'][:60]} · texte "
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
