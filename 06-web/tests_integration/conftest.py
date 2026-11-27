"""Tests d'intégration : le site lit-il bien l'entrepôt dw_pfe ?

Ici on NE coupe PAS la base : l'application se connecte pour de vrai, avec les variables
DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME. À lancer à part des autres tests :

    docker compose up -d --wait entrepot
    $env:DB_HOST="127.0.0.1"; $env:DB_PORT="3307"; $env:DB_USER="pfe"
    $env:DB_PASSWORD="pfe_local"; $env:DB_NAME="dw_pfe"
    pytest tests_integration

La CI les lance après avoir reconstruit l'entrepôt depuis le dump.
"""
import os

import pytest

os.environ.setdefault("SECRET_KEY", "cle-de-test-pas-un-secret")

import app as application  # noqa: E402
from engine import db  # noqa: E402


@pytest.fixture(scope="session")
def appli():
    if not db.ETAT["connecte"]:
        pytest.fail(
            "L'entrepôt n'est pas joignable : " + db.ETAT["message"] + "\n"
            "Démarre-le (docker compose up -d --wait entrepot) et définis DB_HOST, DB_PORT, "
            "DB_USER, DB_PASSWORD, DB_NAME avant de lancer pytest.", pytrace=False)
    return application