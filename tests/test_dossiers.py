import json

from pipeline import dossiers


def test_annonces_seulement_les_votes_sans_carte(tmp_path):
    chemin = tmp_path / "semaine.json"
    assert dossiers.annonces(chemin) is None
    vote = {"date": "2027-01-05", "objet": "Vote", "dossier_uid": "D1", "dossier": "Loi"}
    chemin.write_text(json.dumps({"lundi": "2027-01-04", "vacances": False, "votes": [
        vote | {"cle": "PT1", "type": "annonce", "carte": None},
        vote | {"cle": "PT2", "type": "annonce", "carte": {"titre": "t"}},
        vote | {"cle": "scrutin:X", "type": "passe", "carte": None}]}), encoding="utf-8")
    assert [v["cle"] for v in dossiers.annonces(chemin)["votes"]] == ["PT1"]
