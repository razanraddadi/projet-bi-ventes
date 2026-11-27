"""Qui a le droit de voir quoi : connexion, espace client, espace administrateur."""
import pytest

PAGES_CLIENT = ["/boutique", "/mes-recommandations", "/mon-compte"]
PAGES_ADMIN = ["/dashboard", "/admin/recommandations", "/admin/catalogue",
               "/admin/methodes", "/admin/qualite", "/admin/comptes", "/admin/parametres"]
ROUTES_API = ["/api/chat", "/api/reco", "/api/similaires", "/api/panier"]


def test_la_page_de_connexion_s_affiche(client):
    r = client.get("/")
    assert r.status_code == 200
    assert b'name="email"' in r.data


@pytest.mark.parametrize("url", PAGES_CLIENT + PAGES_ADMIN)
def test_une_page_protegee_renvoie_vers_la_connexion(client, url):
    r = client.get(url)
    assert r.status_code == 302
    assert r.headers["Location"].endswith("/")


@pytest.mark.parametrize("url", ROUTES_API)
def test_l_api_exige_une_connexion(client, url):
    r = client.post(url, json={})
    assert r.status_code == 302


def test_un_mauvais_mot_de_passe_est_refuse(se_connecter):
    r = se_connecter("admin@pfe.tn", "pas-le-bon")
    assert r.status_code == 200
    assert "incorrect" in r.get_data(as_text=True)


def test_l_administrateur_voit_toutes_les_pages_admin(client, se_connecter):
    r = se_connecter("jury@pfe.tn", "jury123")
    assert r.status_code == 302 and r.headers["Location"].endswith("/dashboard")
    for url in PAGES_ADMIN:
        assert client.get(url).status_code == 200, url


def test_un_client_voit_sa_boutique_mais_pas_le_back_office(client, se_connecter, appli):
    compte = appli.ANNUAIRE[0]
    r = se_connecter(compte["email"], compte["mdp"])
    assert r.status_code == 302 and r.headers["Location"].endswith("/boutique")
    for url in PAGES_CLIENT:
        assert client.get(url).status_code == 200, url
    for url in PAGES_ADMIN:
        r = client.get(url)
        assert r.status_code == 302, url
        assert r.headers["Location"].endswith("/boutique"), url


def test_un_client_ne_peut_consulter_que_son_propre_profil(client, se_connecter, appli):
    """/api/reco ignore le client_id demandé quand l'appelant n'est pas administrateur."""
    def achats(compte):
        return {h["produit_id"] for h in appli._historique(compte["client_id"], 10)}

    moi = appli.ANNUAIRE[0]
    autre = next(a for a in appli.ANNUAIRE[1:] if achats(a) and achats(a) != achats(moi))

    se_connecter(moi["email"], moi["mdp"])
    r = client.post("/api/reco", json={"client_id": autre["client_id"], "top_n": 3})
    assert r.status_code == 200
    historique_renvoye = {h["produit_id"] for h in r.get_json()["historique"]}
    assert historique_renvoye == achats(moi)