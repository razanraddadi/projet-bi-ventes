#!/usr/bin/env python3
"""
Diagnostic des bases — à lancer quand le site refuse de démarrer.

    python diagnostic.py

Interroge sa_pfe et dw_pfe, montre ce que MySQL renvoie réellement (types
Python compris) et vérifie chaque étape de la normalisation du catalogue.
Aucune écriture : lecture seule.
"""
import sys

from engine import db
from engine import data_loader as dl


def titre(t):
    print("\n" + "=" * 64)
    print(f"  {t}")
    print("=" * 64)


def verifier_source(reparer=False):
    from engine import users as U
    titre("0. Fichier source Talend")
    etat = U.etat_source()
    print(f"  chemin : {etat['chemin']}")
    print(f"  état   : {etat['note']}")

    if not etat["existe"]:
        print("\n  Aucune inscription en attente.")
        return

    if not etat["invalides"]:
        print("\n  Format homogène : le job Talend peut être lancé.")
        return

    print(f"\n  ⚠ {len(etat['invalides'])} valeur(s) que le job rejetterait :\n")
    for p_ in etat["invalides"]:
        print(f"    ligne {p_['ligne']:>4}  {p_['colonne']:<22} "
              f"{p_['valeur']!r}  (attendu : {p_['attendu']})")

    if not reparer:
        print("\n  Pour corriger :  python diagnostic.py --reparer")
        return

    n, corrections, sauvegarde = U.reparer_source()
    print(f"\n  {n} correction(s) appliquée(s) :\n")
    for c in corrections[:20]:
        print(f"    ligne {c['ligne']:>4}  {c['colonne']:<22} "
              f"{c['avant']!r} → {c['apres']!r}")
    if sauvegarde:
        print(f"\n  Sauvegarde : {sauvegarde}")
    print("  Relancez maintenant le job Talend clientsa, puis dw.")


def main():
    if "--source" in sys.argv or "--reparer" in sys.argv:
        verifier_source(reparer="--reparer" in sys.argv)
        return

    verifier_source()

    titre("1. Connexion")
    db.tester_sa()
    db.tester()
    print(f"  staging  : {db.ETAT_SA['message']}")
    print(f"  entrepôt : {db.ETAT['message']}")
    print(f"  mode     : {db.mode()}")

    if db.ETAT["connecte"]:
        print(f"\n  Tables dans {db.CONFIG['database']} :")
        for t in db.ETAT["tables"]:
            print(f"    · {t}")
    if db.ETAT_SA["connecte"]:
        print(f"\n  Tables dans {db.CONFIG_SA['database']} :")
        for t in db.ETAT_SA["tables"]:
            print(f"    · {t}")

    if not (db.ETAT["connecte"] or db.ETAT_SA["connecte"]):
        print("\n  Aucune base joignable. Démarrez MySQL dans XAMPP.")
        print("  Le site fonctionnera quand même sur les CSV de data/.")
        return

    titre("2. Volumétrie")
    for cfg, etat, nom in ((db.CONFIG, db.ETAT, "entrepôt"),
                           (db.CONFIG_SA, db.ETAT_SA, "staging")):
        if not etat["connecte"]:
            continue
        cx = db.connexion(cfg)
        with cx.cursor() as cur:
            for t in etat["tables"]:
                try:
                    cur.execute(f"SELECT COUNT(*) AS n FROM `{t}`")
                    n = cur.fetchone()["n"]
                    marque = "  " if n else "⚠ "
                    print(f"  {marque}{nom:<9} {t:<22} {n:>6} lignes")
                except Exception as e:
                    print(f"  ⚠ {nom:<9} {t:<22} {str(e)[:40]}")
        cx.close()

    titre("3. Ce que MySQL renvoie pour dimproduits")
    table = ("dimproduits" if "dimproduits" in db.ETAT.get("tables", [])
             else "saproduits")
    cfg = db.CONFIG if table == "dimproduits" else db.CONFIG_SA
    etat = db.ETAT if table == "dimproduits" else db.ETAT_SA
    if table not in etat.get("tables", []):
        print(f"  ⚠ ni dimproduits ni saproduits n'existent.")
        return

    cx = db.connexion(cfg)
    with cx.cursor() as cur:
        cur.execute(f"SELECT * FROM `{table}` LIMIT 3")
        lignes = cur.fetchall()
    cx.close()

    if not lignes:
        print(f"  ⚠ {table} est VIDE — c'est la cause du blocage.")
        print("     Réimportez le dump, ou coupez la base pour utiliser les CSV.")
        return

    print(f"  Colonnes de {table} et types Python reçus :\n")
    for k, v in lignes[0].items():
        apercu = repr(v)[:42]
        print(f"    {k:<22} {type(v).__name__:<12} {apercu}")

    titre("4. Normalisation du catalogue, étape par étape")
    import pandas as pd
    df = db._nettoyer(pd.DataFrame(lignes))

    if "Prix" not in df.columns:
        print("  ⚠ pas de colonne Prix.")
        return

    brut = (df["Prix"].astype(str)
            .str.replace("\u202f", "", regex=False)
            .str.replace("\xa0", "", regex=False)
            .str.replace(" ", "", regex=False)
            .str.replace(",", ".", regex=False)
            .str.replace(r"[^0-9.\-]", "", regex=True))
    prix = pd.to_numeric(brut, errors="coerce")
    for i in range(len(df)):
        etat_prix = "OK" if pd.notna(prix.iloc[i]) else "ÉCHEC"
        print(f"    {repr(df['Prix'].iloc[i]):<16} → {repr(brut.iloc[i]):<14} "
              f"→ {prix.iloc[i]!s:<10} {etat_prix}")

    titre("5. Chargement complet")
    catalogue = dl.charger_catalogue()
    print(f"  Catalogue final : {len(catalogue)} produits")
    if len(catalogue) >= dl.MINIMUM_PRODUITS:
        print(f"  Source          : {dl.SOURCES['catalogue']['fichier']}")
        print(f"  Exemple         : {catalogue.iloc[0]['titre']} — "
              f"{catalogue.iloc[0]['prix']:.2f} DT")
        print("\n  Tout va bien : lancez `python app.py`.")
    else:
        print("\n  ⚠ Catalogue inexploitable. Les messages ci-dessus")
        print("    indiquent à quelle étape la donnée se perd.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(1)
