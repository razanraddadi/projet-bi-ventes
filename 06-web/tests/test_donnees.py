"""Les données que le site charge au démarrage."""


def test_le_catalogue_est_sain(appli):
    catalogue = appli.CATALOGUE
    assert len(catalogue) >= 5
    assert catalogue["ID_Produit"].is_unique
    assert catalogue["prix"].notna().all()
    assert (catalogue["prix"] > 0).all()


def test_les_ventes_retenues_pointent_vers_des_produits_du_catalogue(appli):
    inconnus = set(appli.VENTES["Produit_ID"]) - set(appli.CATALOGUE["ID_Produit"])
    assert not inconnus, f"{len(inconnus)} produit(s) vendu(s) absent(s) du catalogue"


def test_chaque_client_de_l_annuaire_a_un_identifiant_unique(appli):
    ids = [a["client_id"] for a in appli.ANNUAIRE]
    assert len(ids) == len(set(ids))