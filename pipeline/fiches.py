"""Les fiches de loi validées par Julien (docs/fiches-de-loi.md).

`data/fiches/validees.json` vient du Dash : le serveur dépose les fiches validées, et elles
seules, à l'adresse FICHIER_PUBLIC ; le workflow « Fiches validées » (`fiches.yml`) les recopie
ici. Une fiche est une donnée venue de l'extérieur du dépôt : chacune est contrôlée de nouveau
(champs, longueurs, identifiants, adresses). Une fiche abîmée est écartée et signalée, jamais
publiée, et ne bloque pas les autres.

Deux natures :
- « loi » : un vote passé, sur une loi, une résolution ou un amendement (`type_texte`). Sa carte
  (thème, titre, question, « Concrètement »), ce que le texte change (articles cités mot pour mot),
  les arguments des députés (citation, auteur, lien) ;
- « annonce » : un vote à venir de la séance de la semaine : la carte seule.

Usage : python -m pipeline.fiches FICHIER     (contrôle un fichier ; code 1 s'il est illisible)
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from pipeline.cartes import CHAMPS, THEMES, UID
from pipeline.vulgarisation import LONGUEURS

RACINE = Path(__file__).resolve().parent.parent
VALIDEES = Path("data") / "fiches" / "validees.json"
FICHIER_PUBLIC = "https://vote.garcia-lab.cloud/donnees/fiches-validees.json"
TYPES = ("loi", "resolution", "amendement")
POSITIONS = ("pour", "contre", "insuffisant", "abstention")
TAILLES = {"titre": LONGUEURS["titre"], "question": LONGUEURS["question"],
           "concretement": LONGUEURS["concretement"], "resume": (200, 900), "suite": (30, 400)}
CARTE = {"titre": (5, 60), "texte": (40, 240), "extrait": (15, 220), "article": (3, 60)}
ARGUMENT = {"resume": (30, 260), "citation": (30, 420), "nom": (3, 80), "sigle": (1, 12)}
HORS = {"resume": (30, 260), "citation": (30, 420), "auteur": (2, 120), "editeur": (2, 120)}
ASSEMBLEE = "https://www.assemblee-nationale.fr/"
JOUR = re.compile(r"^\d{4}-\d\d-\d\d$")
ADRESSE = re.compile(r"^https://[^\s\"<>\\]{4,500}$")


def _textes(objet: dict, tailles: dict, ou: str) -> list[str]:
    erreurs = []
    for cle, (mini, maxi) in tailles.items():
        v = objet.get(cle)
        if not isinstance(v, str) or not mini <= len(v.strip()) <= maxi:
            erreurs.append(f"{ou}{cle} : absent ou de longueur inattendue ({mini} à {maxi})")
    return erreurs


def _date(objet: dict, cle: str, ou: str = "") -> list[str]:
    return [] if JOUR.match(str(objet.get(cle) or "")) else [f"{ou}{cle} : date attendue"]


def controler(f: object) -> list[str]:
    """Tout ce qui empêche d'afficher une fiche."""
    if not isinstance(f, dict):
        return ["fiche illisible"]
    base = {c: TAILLES[c] for c in ("titre", "question", "concretement")}
    erreurs = _textes(f, base, "") + _date(f, "date")
    if f.get("theme") not in THEMES:
        erreurs.append(f"thème « {f.get('theme')} » hors de la liste")
    if not re.match(r"^[A-Za-z0-9_:.\-]{3,120}$", str(f.get("cle") or "")):
        erreurs.append("clé inattendue")
    if f.get("nature") == "annonce":
        return erreurs
    if f.get("nature") != "loi":
        return [*erreurs, "nature inconnue"]
    if f.get("type_texte", "loi") not in TYPES:
        erreurs.append("type de texte inconnu")
    m = UID.match(str(f.get("cle") or ""))
    if not m or int(m[1]) != f.get("numero"):
        erreurs.append("identifiant et numéro du scrutin ne concordent pas")
    erreurs += _textes(f, {"resume": TAILLES["resume"]}, "") + _date(f, "validee_le")
    if f.get("suite"):
        erreurs += _textes(f, {"suite": TAILLES["suite"]}, "")
    for cle in ("texte_url", "dossier_url"):
        if f.get(cle) and not str(f[cle]).startswith(ASSEMBLEE):
            erreurs.append(f"{cle} : adresse de l'Assemblée attendue")
    cartes, arguments, hors = (f.get(c) or [] for c in ("cartes", "arguments", "hors_assemblee"))
    if not isinstance(cartes, list) or not 1 <= len(cartes) <= 6:
        return [*erreurs, "de 1 à 6 mesures attendues"]
    if not isinstance(arguments, list) or not 2 <= len(arguments) <= 20:
        return [*erreurs, "de 2 à 20 arguments attendus"]
    if not isinstance(hors, list) or len(hors) > 4:
        return [*erreurs, "4 arguments extérieurs au plus"]
    if any(not isinstance(x, dict) for x in [*cartes, *arguments, *hors]):
        return [*erreurs, "mesure ou argument illisible"]
    for i, c in enumerate(cartes, 1):
        erreurs += _textes(c, CARTE, f"mesure {i}, ")
        if c.get("ecartee") not in (None, True):  # écartée par le Conseil constitutionnel
            erreurs.append(f"mesure {i}, « ecartee » : vrai ou absent")
    for i, a in enumerate(arguments, 1):
        ou = f"argument {i}, "
        erreurs += _textes(a, ARGUMENT, ou) + _date(a, "date", ou)
        if a.get("position") not in POSITIONS:
            erreurs.append(f"{ou}position inconnue")
        if not re.match(r"^PA\d+$", str(a.get("depute") or "")):
            erreurs.append(f"{ou}député inconnu")
        if not (ADRESSE.match(str(a.get("url") or "")) and a["url"].startswith(ASSEMBLEE)):
            erreurs.append(f"{ou}adresse du débat attendue")
    for i, h in enumerate(hors, 1):
        ou = f"argument extérieur {i}, "
        erreurs += _textes(h, HORS, ou)
        if h.get("position") not in POSITIONS or not ADRESSE.match(str(h.get("url") or "")):
            erreurs.append(f"{ou}position ou adresse inattendue")
    return erreurs


def lire(racine: Path = RACINE) -> tuple[list[dict], list[str]]:
    """Les fiches affichables, et ce qui a été écarté. Pas de fichier : aucune fiche."""
    chemin = racine / VALIDEES
    if not chemin.exists():
        return [], []
    return trier(json.loads(chemin.read_text(encoding="utf-8")))


def trier(donnees: object) -> tuple[list[dict], list[str]]:
    if (not isinstance(donnees, dict) or donnees.get("version") != 1
            or not isinstance(donnees.get("fiches"), list)):
        raise ValueError("fichier de fiches illisible")
    bonnes, ecartees, vues = [], [], set()
    for f in donnees["fiches"]:
        erreurs = controler(f)
        cle = f.get("cle") if isinstance(f, dict) else None
        if cle in vues:
            erreurs.append("fiche en double")
        if erreurs:
            ecartees.append(f"{cle or '?'} : {' ; '.join(erreurs[:4])}")
            continue
        vues.add(cle)
        bonnes.append(f)
    return bonnes, ecartees


def lois(racine: Path = RACINE) -> list[dict]:
    return [f for f in lire(racine)[0] if f["nature"] == "loi"]


def carte(f: dict) -> dict:
    """La carte de vote d'une fiche (pipeline/cartes.py)."""
    if f["nature"] == "loi":
        return {c: f["cle"] if c == "uid" else f[c] for c in CHAMPS}
    return {c: f[c] for c in ("theme", "titre", "question", "concretement")}


def cartes_seance(racine: Path = RACINE) -> dict[str, dict]:
    """Les cartes validées par clé de vote de la séance (`scrutin:<uid>` pour un vote passé)."""
    return {f"scrutin:{f['cle']}" if f["nature"] == "loi" else f["cle"]: carte(f)
            for f in lire(racine)[0]}


def exporter(dossier: Path, racine: Path = RACINE) -> int:
    """`export/site/fiches.json`, lu par le site : les fiches de loi affichables."""
    bonnes, ecartees = lire(racine)
    for e in ecartees:
        print(f"::warning::Fiche écartée, {e}")
    liste = [f for f in bonnes if f["nature"] == "loi"]
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "fiches.json").write_text(json.dumps(liste, ensure_ascii=False), encoding="utf-8")
    return len(liste)


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    chemin = Path((argv if argv is not None else sys.argv[1:])[0])
    try:
        bonnes, ecartees = trier(json.loads(chemin.read_text(encoding="utf-8")))
    except (OSError, ValueError) as erreur:
        print(f"ÉCHEC : {erreur}")
        return 1
    print(f"{len(bonnes)} fiche(s) affichable(s), {len(ecartees)} écartée(s).")
    for e in ecartees:
        print(f"  {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
