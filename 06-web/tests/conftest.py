"""Réglages communs à tous les tests.

Les tests tournent TOUJOURS sur les fichiers CSV du dossier data/ : on coupe l'accès à la base
AVANT de charger l'application. Résultat identique sur ton PC, chez le jury et chez GitHub,
que XAMPP ou Docker tourne ou non.
"""
import os

import pytest

os.environ.setdefault("SECRET_KEY", "cle-de-test-pas-un-secret")

from engine import db  # noqa: E402

db.PILOTE = False  # « pilote MySQL absent » : l'application bascule d'elle-même en mode CSV

import app as application  # noqa: E402  (charge les modèles : ~2 s, une seule fois)


@pytest.fixture(scope="session")
def appli():
    """Le module app.py déjà chargé : CATALOGUE, CHATBOT, MOTEUR_RECO, ANNUAIRE..."""
    return application


@pytest.fixture()
def client():
    """Un navigateur de test, vierge (pas connecté)."""
    application.app.config.update(TESTING=True)
    return application.app.test_client()


@pytest.fixture()
def se_connecter(client):
    """Renvoie une fonction : se_connecter(email, mot_de_passe)."""
    def _se_connecter(email, mot_de_passe):
        return client.post("/", data={"email": email, "password": mot_de_passe})
    return _se_connecter