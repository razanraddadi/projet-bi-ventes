"""Le moteur de recommandation hybride."""
from engine.recommender import MoteurRecommandation


def moteur_en_direct(appli):
    """Le moteur seul, sans l'export du notebook (reco_top5.csv) qui a autorité sur le site."""
    return MoteurRecommandation(appli.CATALOGUE, appli.VENTES, appli.FEEDBACKS, None)


def test_on_ne_recommande_jamais_un_produit_deja_achete(appli):
    moteur = moteur_en_direct(appli)
    for compte in appli.ANNUAIRE:
        recos, _ = moteur.recommander_hybride(compte["client_id"], top_n=5)
        ids = {r["produit_id"] for r in recos}
        cid = compte["client_id"]
        if cid in moteur.matrice.index:
            deja = set(moteur.matrice.columns[moteur.matrice.loc[cid] > 0])
            assert not (ids & deja), f"client {cid} : {ids & deja} déjà acheté(s)"


def test_un_client_sans_historique_recoit_quand_meme_des_recommandations(appli):
    moteur = moteur_en_direct(appli)
    sans_historique = [a["client_id"] for a in appli.ANNUAIRE if not a["historique"]]
    assert sans_historique, "le jeu de données doit contenir des clients sans achat"
    recos, origine = moteur.recommander_hybride(sans_historique[0], top_n=5)
    assert len(recos) == 5
    assert "démarrage à froid" in origine


def test_le_systeme_fait_mieux_que_les_best_sellers(appli):
    """La question n°1 du jury : « comment savez-vous que ça marche ? »"""
    evaluation = appli.EVAL_RECO
    assert evaluation is not None
    assert evaluation["precision_systeme"] > evaluation["precision_baseline"]