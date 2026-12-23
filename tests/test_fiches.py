import copy
import json

import pytest

from pipeline import cartes, fiches

URL = "https://www.assemblee-nationale.fr/dyn/17/comptes-rendus/seance/x"


def argument(position="pour", **autres):
    return {"position": position, "resume": "Selon elle, la mesure aiderait beaucoup de familles.",
            "citation": "Cette mesure aidera des milliers de familles.", "nom": "Alice Martin",
            "sigle": "ABC", "depute": "PA1", "date": "2026-12-01", "url": f"{URL}#1", **autres}


def fiche(numero=10502, **autres):
    return {"nature": "loi", "cle": f"VTANR5L17V{numero}", "numero": numero, "date": "2026-12-01",
            "validee_le": "2026-12-21", "theme": "Logement", "titre": "Louer après des travaux",
            "question": "Faut-il assouplir les règles de location après des travaux ?",
            "concretement": "Le texte assouplit les règles de location après des travaux.",
            "resume": "Le texte change une règle. " * 12,
            "cartes": [{"titre": "Une nouvelle règle", "article": "Article 1er",
                        "texte": "La règle change pour les logements rénovés, sous conditions.",
                        "extrait": "le logement rénové peut être loué"}],
            "arguments": [argument(), argument("contre")], "hors_assemblee": [], **autres}


def ecrire(racine, *liste):
    chemin = racine / fiches.VALIDEES
    chemin.parent.mkdir(parents=True)
    chemin.write_text(json.dumps({"version": 1, "fiches": list(liste)}), encoding="utf-8")


def test_fiche_correcte():
    assert fiches.controler(fiche()) == []
    assert fiches.controler(fiche(type_texte="amendement")) == []


@pytest.mark.parametrize("modif", [
    {"theme": "Football"}, {"type_texte": "motion"}, {"question": "Oui ?"}, {"numero": 1},
    {"cle": "../../etc/passwd"},
    {"date": "hier"}, {"cartes": []}, {"arguments": [argument()]}, {"nature": "autre"},
    {"arguments": [argument(), argument(url="javascript:alert(1)")]},
    {"arguments": [argument(), argument(url="https://ailleurs.example/x")]},
    {"arguments": [argument(), argument(depute="../PA1")]},
    {"arguments": [argument(), argument("neutre")]}, {"arguments": [argument(), "texte"]},
    {"texte_url": "https://ailleurs.example/x"},
    {"hors_assemblee": [{"position": "pour", "resume": "r" * 40, "citation": "c" * 40,
                         "auteur": "Association", "editeur": "Site", "url": "http://a.example"}]},
])
def test_fiche_abimee(modif):
    assert fiches.controler(fiche() | modif)


def test_une_fiche_abimee_est_ecartee_sans_bloquer_les_autres(tmp_path):
    ecrire(tmp_path, fiche(), fiche(10429, theme="?"), fiche(), None)
    bonnes, ecartees = fiches.lire(tmp_path)
    assert [f["numero"] for f in bonnes] == [10502]
    assert len(ecartees) == 3
    assert fiches.exporter(tmp_path / "export", tmp_path) == 1
    assert len(json.loads((tmp_path / "export" / "fiches.json").read_text("utf-8"))) == 1


def test_sans_fichier_aucune_fiche(tmp_path):
    assert fiches.lire(tmp_path) == ([], [])
    assert fiches.exporter(tmp_path / "export", tmp_path) == 0


def test_fichier_illisible(tmp_path):
    for contenu in ("[]", '{"version": 2, "fiches": []}', "pas du json"):
        f = tmp_path / "f.json"
        f.write_text(contenu, encoding="utf-8")
        assert fiches.main([str(f)]) == 1


def test_carte_de_loi_et_carte_d_annonce(tmp_path):
    annonce = {c: fiche()[c] for c in ("titre", "question", "concretement", "theme", "date")}
    annonce |= {"nature": "annonce", "cle": "RUANR5L17S2027IDS1PT2", "numero": None}
    ecrire(tmp_path, copy.deepcopy(fiche()), annonce)
    seance = fiches.cartes_seance(tmp_path)
    assert set(seance) == {"scrutin:VTANR5L17V10502", "RUANR5L17S2027IDS1PT2"}
    loi = seance["scrutin:VTANR5L17V10502"]
    assert cartes.controler_format(cartes.depuis_json(loi)) == []
    assert [f["numero"] for f in fiches.lois(tmp_path)] == [10502]
