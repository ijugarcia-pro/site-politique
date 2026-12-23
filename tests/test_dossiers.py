import json
import zipfile
from datetime import date
from xml.etree import ElementTree

import pytest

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



@pytest.mark.parametrize("session, rang, jour, attendu", [
    ("Session ordinaire 2025 -2026", "Première séance", "jeudi 12 février 2026",
     "session-ordinaire-de-2025-2026/premiere-seance-du-jeudi-12-fevrier-2026"),
    ("Première session extraordinaire 2025", "Première séance", "mardi 08 juillet 2025",
     "session-extraordinaire-de-2024-2025/premiere-seance-du-mardi-08-juillet-2025"),
    ("Session ordinaire 2026-2027", "Première séance", "jeudi 1er octobre 2026",
     "session-ordinaire-de-2026-2027/premiere-seance-du-jeudi-1er-octobre-2026"),
])
def test_adresse_de_seance(session, rang, jour, attendu):
    # Adresses ouvertes à la main le 2026-12-22 (la dernière : même forme).
    rang = next((r for r, mot in dossiers.RANGS.items() if mot == "premiere"), rang)
    meta = {"session": session, "rang": rang, "jour": jour}
    assert dossiers.adresse_seance(meta).endswith(attendu)


def test_une_session_dont_l_adresse_est_inconnue_n_a_pas_de_lien():
    for session in ("deuxième session extraordinaire 2025", "Session de droit juillet 2024", None):
        meta = {"session": session, "rang": None, "jour": "lundi 08 septembre 2025"}
        assert dossiers.adresse_seance(meta) is None


def test_contenu_d_une_resolution_adoptee():
    texte = ("L\u2019Assemblée nationale a adopté la résolution dont la teneur suit :\n"
             "\u2013 1 \u2013\n"
             "L\u2019Assemblée nationale,\nVu la Constitution,\nInvite le Gouvernement à agir.\n"
             "Délibéré en séance publique, à Paris.")
    articles = dossiers.contenu(texte)
    assert list(articles) == ["Article unique"]
    assert articles["Article unique"].endswith("Invite le Gouvernement à agir.")


def compte_rendu(*lignes):
    """Un débat réduit : (balise, attributs, texte) dans l'ordre du compte rendu."""
    ns = dossiers.XMLNS[1:-1]
    corps = "".join(
        f"<{b} {a}><orateurs><orateur><nom>{o}</nom><qualite>{q}</qualite></orateur></orateurs>"
        f"<texte>{t}</texte></{b}>" for b, a, o, q, t in lignes)
    return ElementTree.fromstring(f'<c xmlns="{ns}">{corps}</c>')


def parole(ident, acteur, orateur="M. Un Député", qualite="", texte="Une raison de fond. " * 8):
    return ("paragraphe", f'id_syceron="{ident}" id_acteur="{acteur}"', orateur, qualite, texte)


def test_paroles_d_un_amendement_seulement():
    racine = compte_rendu(
        ("point", 'nivpoint="1" valeur="(2341)"', "", "", "Réseaux sociaux"),
        ("point", 'nivpoint="4" code_grammaire="DISC_1" adt=" 74"', "", "", ""),
        parole(1, "PA1"),
        ("paragraphe", 'code_grammaire="SCRUT_1" valeur=" 74"', "", "",
         "(L\u2019amendement no 74 n\u2019est pas adopté.)"),
        ("point", 'nivpoint="4" code_grammaire="DISC_1" adt=" 75"', "", "", ""),
        parole(2, "PA2"), parole(3, "PA3", "Mme Une Ministre", "ministre déléguée"),
        parole(4, "PA4", texte="Très bien !"),
        ("paragraphe", 'code_grammaire="SCRUT_1" valeur=" 75"', "", "",
         "(L\u2019amendement no 75 est adopté.)"),
        parole(5, "PA5"))
    trouvees = dossiers.paroles_amendement(racine, {"2341"}, "75")
    assert [(p["id"], p["ministre"]) for p in trouvees] == [("2", False), ("3", True)]
    assert dossiers.paroles_amendement(racine, {"999"}, "75") == []


def test_paroles_d_un_amendement_presente_par_la_presidence():
    """Au budget, le numéro n'est parfois que dans la phrase de la présidence, et les amendements
    identiques sont votés ensemble ; le numéro d'un article n'est pas celui d'un amendement."""
    racine = compte_rendu(
        ("point", 'nivpoint="1" valeur="(2341)"', "", "", "Budget"),
        ("point", 'nivpoint="3" code_grammaire="DISC_2" valeur="Après_ 7"', "", "", "Article"),
        parole(1, "PA1"),
        ("paragraphe", 'code_grammaire="SCRUT_1" valeur=" 6"', "", "",
         "(L\u2019amendement no 6 n\u2019est pas adopté.)"),
        ("paragraphe", 'code_grammaire="ANN_1" valeur=""', "Mme la présidente", "",
         "La parole est à M. Un Député, pour soutenir l\u2019amendement no 7."),
        parole(2, "PA2"),
        ("paragraphe", 'code_grammaire="SCRUT_1" valeur=" 7 et 8"', "", "",
         "(Les amendements identiques nos 7 et 8 ne sont pas adoptés.)"),
        parole(3, "PA3"))
    for numero in ("7", "8"):
        trouvees = dossiers.paroles_amendement(racine, {"2341"}, numero)
        assert [p["id"] for p in trouvees] == ["2"]


def test_un_rappel_au_reglement_n_arrete_pas_la_discussion():
    """Sinon les arguments d'un seul camp restent : l'opposition répond après le rappel."""
    racine = compte_rendu(
        ("point", 'nivpoint="1" valeur="(2341)"', "", "", "Budget"),
        ("paragraphe", 'code_grammaire="ANN_1" valeur=""', "Mme la présidente", "",
         "La parole est à M. Un Député, pour soutenir l\u2019amendement no 7."),
        parole(1, "PA1"),
        ("point", 'nivpoint="2"', "", "", "Rappel au règlement"),
        ("point", 'nivpoint="2"', "", "", "Article 5 (suite)"),
        parole(2, "PA2"),
        ("point", 'nivpoint="2"', "", "", "Article 6"),
        parole(3, "PA3"))
    trouvees = dossiers.paroles_amendement(racine, {"2341"}, "7")
    assert [p["id"] for p in trouvees] == ["1", "2"]


def test_les_articles_deja_votes_par_les_deux_chambres():
    """Le texte final ne parle pas de l'article 3 : il vient de la version précédente."""
    final = ("Article 1er\nContenu final.\nArticle 1er bis\nAjout.\nArticle 2\n(Supprimé)\n"
             "Articles 4 à 6\n(Supprimés)\nArticle 7\nFin.")
    versions = {
        "A": "Article 1er\nAncien.\nArticle 2\nRetiré ensuite.\nArticle 3\n(Conforme)\n"
             "Article 5\nRetiré aussi.\nArticle 7\nAncien.\nArticle 8\nDéjà voté.",
        "B": "Article 3\nInterdiction de paraître.\nArticle 8\nPlus ancien.",
        "C": "Article 9\nTrop ancien."}
    deja = dossiers.deja_votes(final, ["A", "B", "C"], versions.get)
    assert deja["articles"] == {"Article 8": "Déjà voté.",
                                "Article 3": "Interdiction de paraître."}
    # Un texte renuméroté de 1 à n est complet.
    assert dossiers.deja_votes("Article 1er\nUn.\nArticle 2\nDeux.", ["A"], versions.get) is None


def test_le_debat_du_jour_du_vote_passe_avant_les_lectures_precedentes(monkeypatch):
    """Quand la place manque, on garde ce qui a été dit le jour du vote."""
    def seance(jour, acteur, moment):
        racine = compte_rendu(
            ("point", 'nivpoint="1" valeur="(2341)"', "", "", "Réseaux sociaux"),
            ("point", 'nivpoint="2"', "", "", moment),
            parole(jour.day, acteur, texte="Une raison de fond. " * 20))
        return {"date": jour, "uid": "CRSANR5L17S2026O1N094"}, racine

    monkeypatch.setattr(dossiers, "adresse_seance", lambda meta: "https://exemple.fr/cr")
    monkeypatch.setattr(dossiers, "MAX_DEBATS", 500)
    groupes = {"PA1": ("AA", "Groupe A"), "PA2": ("BB", "Groupe B")}
    gardees, _ = dossiers.debats(
        [seance(date(2026, 1, 5), "PA1", "Explications de vote"),
         seance(date(2026, 1, 20), "PA2", "Discussion générale")],
        {"2341"}, groupes, {"PA1": "Un", "PA2": "Deux"}, date(2026, 1, 20))
    assert [p["date"] for p in gardees] == ["2026-01-20"]


def test_un_texte_cite_sous_un_autre_numero_le_jour_du_vote():
    """En dernière lecture, la séance cite parfois le numéro du Sénat : le titre fait foi."""
    racine = compte_rendu(
        ("point", 'nivpoint="1" valeur="(n[[o]] 523)"', "", "",
         "Renforcement de la stabilité économique et de la compétitivité du secteur agricole"),
        ("point", 'nivpoint="1" valeur="(n[[o]] 1191)"', "", "",
         "Simplification de la vie économique du secteur"))
    titres = "Renforcer la stabilité économique et la compétitivité du secteur agricole"
    assert dossiers.numeros_du_jour(racine, titres) == {"523"}

    racine = compte_rendu(
        ("point", 'nivpoint="1" valeur="(n[[o]] 3059)"', "", "", "Droit à l’aide à mourir"),
        ("point", 'nivpoint="1" valeur="(n[[o]] 3018)"', "", "", "Droit des enfants"))
    titres = "Fin de vie proposition de loi relative au droit à l'aide à mourir"
    assert dossiers.numeros_du_jour(racine, titres) == {"3059"}


def archive_amendements(chemin, seance, rect="0", dispositif="<p>Rédiger ainsi l'article.</p>",
                        long="75"):
    a = {"uid": "AMX", "texteLegislatifRef": "PIONANR5L17BTC2341", "seanceDiscussionRef": seance,
         "identification": {"numeroLong": long, "prefixeOrganeExamen": "AN", "numeroRect": rect},
         "signataires": {"libelle": "M. Iordanoff, Mme Autre"},
         "pointeurFragmentTexte": {"division": {"articleDesignation": "ARTICLE 1"}},
         "corps": {"contenuAuteur": {"dispositif": dispositif, "exposeSommaire": "<p>But.</p>"}}}
    with zipfile.ZipFile(chemin, "w") as z:
        z.writestr("json/D1/T1/AMXP0D1N000075.json", json.dumps({"amendement": a}))
    return chemin


def test_amendement_du_scrutin(tmp_path):
    titre = "l'amendement n° 75 de M. Iordanoff après l'article premier de la proposition de loi."
    absent = {"@xsi:nil": "true"}
    lire = lambda **c: dossiers.amendement_vote(  # noqa: E731
        archive_amendements(tmp_path / "a.zip", **c), "D1", "S1", titre)
    trouve = lire(seance="S1")
    assert trouve["texte"]["articles"] == {"Amendement n° 75": "Rédiger ainsi l'article."}
    assert trouve["expose"] == "But."
    assert lire(seance=absent)  # la séance manque les premiers jours : l'auteur concorde
    assert lire(seance="S2") is None
    assert lire(seance="S1", rect="1") is None  # rectifié : le scrutin l'aurait dit
    assert lire(seance="S1", dispositif="<p>Supprimer cet article.</p>") is None
    autre = titre.replace("Iordanoff", "Untel")
    assert dossiers.amendement_vote(
        archive_amendements(tmp_path / "b.zip", seance=absent), "D1", "S1", autre) is None


def test_amendement_au_budget(tmp_path):
    """L'archive écrit « I-75 » (première partie du budget), le scrutin « 75 »."""
    titre = "l'amendement n° 75 de M. Iordanoff à l'article 2 du projet de loi de finances."
    lire = lambda s: dossiers.amendement_vote(  # noqa: E731
        archive_amendements(tmp_path / "c.zip", seance=s, long="I-75"), "D1", "S1", titre)
    assert lire("S1")
    assert lire({"@xsi:nil": "true"}) is None  # sans la séance, la partie resterait un pari
