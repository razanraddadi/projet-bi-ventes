"""Le site, la base et les fichiers CSV racontent-ils la même histoire ?"""
import os

import pandas as pd
import pytest

from engine import data_loader as dl
from engine import db

TABLES = ["dimclients", "dimproduits", "dimventes", "dimmag", "dimtime", "facttab"]


def test_le_site_est_branche_sur_l_entrepot(appli):
    assert db.ETAT["connecte"]
    assert db.mode() in ("DW seul", "SA + DW")


def test_le_catalogue_et_les_ventes_viennent_de_la_base_et_non_des_csv(appli):
    assert dl.SOURCES["catalogue"]["fichier"].endswith("dimproduits")
    assert dl.SOURCES["entrepot"]["fichier"].endswith("dimventes")


@pytest.mark.parametrize("table", TABLES)
def test_les_csv_du_site_sont_synchronises_avec_l_entrepot(appli, table):
    """Si ce test échoue : l'entrepôt a changé et data/*.csv n'a pas suivi.
    Régénère les CSV avec :  python importer_sql.py ../02-sql/00_dump_complet_dw_pfe.sql"""
    en_base = db.lire_table(table)
    en_csv = pd.read_csv(os.path.join(dl.DOSSIER, f"{table}.csv"))
    assert en_base is not None, f"table {table} introuvable dans l'entrepôt"
    assert len(en_base) == len(en_csv)


def test_les_pages_admin_s_affichent_avec_les_donnees_de_la_base(appli):
    navigateur = appli.app.test_client()
    navigateur.post("/", data={"email": "jury@pfe.tn", "password": "jury123"})
    for url in ["/dashboard", "/admin/qualite", "/admin/parametres", "/admin/methodes"]:
        assert navigateur.get(url).status_code == 200, url