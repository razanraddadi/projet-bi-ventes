"""Inscription d'un nouveau client.

Les fichiers écrits par l'inscription (webusers.csv et le fichier source lu par Talend)
sont redirigés vers un dossier temporaire : les vrais fichiers du projet ne sont jamais touchés.
"""
import pytest

from engine import users

FORMULAIRE = {
    "prenom": "Test", "nom": "Devops", "email": "test.devops@example.com",
    "motdepasse": "secret123", "confirmation": "secret123",
    "age": "30", "ville": "Paris", "genre": "F",
}


@pytest.fixture()
def dossier_temporaire(tmp_path, monkeypatch):
    monkeypatch.setattr(users, "FICHIER_COMPTES", str(tmp_path / "webusers.csv"))
    monkeypatch.setattr(users, "CSV_SOURCE_CLIENTS", str(tmp_path / "source_clients.csv"))
    return tmp_path


def test_une_inscription_valide_cree_le_compte_et_la_ligne_pour_talend(
        client, appli, dossier_temporaire):
    r = client.post("/inscription", data=FORMULAIRE)
    assert r.status_code == 302 and r.headers["Location"].endswith("/boutique")

    # La ligne que le job Talend lira : en-tête + 1 client.
    source = (dossier_temporaire / "source_clients.csv").read_text(encoding="utf-8").splitlines()
    assert source[0].startswith("ID_Client,Nom_Client,Email")
    assert len(source) == 2 and "test.devops@example.com" in source[1]

    # Le mot de passe n'est JAMAIS écrit en clair.
    comptes = (dossier_temporaire / "webusers.csv").read_text(encoding="utf-8")
    assert "secret123" not in comptes
    assert "scrypt:" in comptes

    # Le nouveau client peut se reconnecter ; un mauvais mot de passe est refusé.
    ok = appli.app.test_client().post(
        "/", data={"email": FORMULAIRE["email"], "password": "secret123"})
    assert ok.status_code == 302
    refus = appli.app.test_client().post(
        "/", data={"email": FORMULAIRE["email"], "password": "mauvais"})
    assert refus.status_code == 200


def test_une_adresse_deja_utilisee_est_refusee(client, appli, dossier_temporaire):
    assert client.post("/inscription", data=FORMULAIRE).status_code == 302
    # Le premier navigateur est maintenant connecté : on réessaie depuis un navigateur vierge.
    r = appli.app.test_client().post("/inscription", data=FORMULAIRE)
    assert r.status_code == 200
    assert "déjà utilisée" in r.get_data(as_text=True)


def test_une_saisie_invalide_n_ecrit_aucun_fichier(client, dossier_temporaire):
    mauvais = dict(FORMULAIRE, email="pas-un-mail", motdepasse="123", confirmation="456")
    r = client.post("/inscription", data=mauvais)
    assert r.status_code == 200
    assert list(dossier_temporaire.iterdir()) == []