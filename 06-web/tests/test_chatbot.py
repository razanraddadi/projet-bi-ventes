"""Le chatbot de fusion : bon aiguillage, calculs exacts, refus honnêtes."""
import pytest

QUESTIONS = [
    ("bonjour", "conversation"),
    ("combien de produits sont en promotion ?", "regles"),
    ("quels sont vos délais de livraison ?", "faq"),
    ("quelle est la capitale de la Mongolie ?", "refus"),
    ("je cherche une cafetière", "regles"),
]


@pytest.mark.parametrize("question,voie_attendue", QUESTIONS)
def test_le_routeur_choisit_la_bonne_voie(appli, question, voie_attendue):
    assert appli.CHATBOT.repondre(question)["voie"] == voie_attendue


def test_le_nombre_de_promotions_est_exact(appli):
    """Voie « règles + pandas » : le chatbot CALCULE, il n'estime pas."""
    attendu = int((appli.CATALOGUE["en_promotion"] == 1).sum())
    reponse = appli.CHATBOT.repondre("combien de produits sont en promotion ?")["reponse"]
    assert f"{attendu} produit(s) en promotion" in reponse


def test_le_prix_le_plus_bas_est_exact(appli):
    mini = appli.CATALOGUE["prix"].min()
    reponse = appli.CHATBOT.repondre("le produit le moins cher")["reponse"]
    assert f"{mini:.2f} DT" in reponse


def test_un_article_absent_du_catalogue_n_est_pas_invente(appli):
    resultat = appli.CHATBOT.repondre("je cherche une cafetière")
    assert "aucun article" in resultat["reponse"]
    assert resultat["produits"] == []


@pytest.mark.xfail(strict=False, reason=(
    "Limite connue : « montre-moi » est reconnu comme la sous-catégorie « Montres » "
    "(tolérance aux fautes de frappe). Quand elle sera corrigée, ce test passera tout seul."))
def test_montre_moi_n_est_pas_pris_pour_la_sous_categorie_montres(appli):
    resultat = appli.CHATBOT.repondre("montre-moi des produits Informatique à moins de 500 DT")
    assert "Montres" not in resultat["reponse"]
    