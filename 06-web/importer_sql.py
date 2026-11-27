#!/usr/bin/env python3
"""
Convertit le dump MariaDB de dw_pfe en fichiers CSV exploitables par le site.

    python importer_sql.py 00_dump_complet_dw_pfe.sql

Écrit dans data/ : dimclients.csv, dimproduits.csv, dimventes.csv, dimmag.csv,
dimtime.csv, facttab.csv, dimgendre.csv

Le parsing ne dépend pas d'un connecteur MySQL : le dump est lu comme du texte,
ce qui permet de rejouer l'import sur n'importe quelle machine, y compris sans
serveur de base de données installé.
"""
import os
import re
import sys
import csv

DOSSIER_SORTIE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def colonnes_de(schema_sql, table):
    """Lit la liste ordonnée des colonnes dans le CREATE TABLE."""
    m = re.search(r"CREATE TABLE `" + table + r"` \((.*?)\n\) ENGINE",
                  schema_sql, re.S)
    if not m:
        return None
    cols = []
    for ligne in m.group(1).split("\n"):
        ligne = ligne.strip()
        c = re.match(r"`([^`]+)`\s+\w", ligne)
        if c:
            cols.append(c.group(1))
    return cols


def decouper_tuples(bloc):
    """Découpe « (…),(…),(…) » en listes de valeurs.

    Écrit à la main plutôt qu'avec une expression régulière : les valeurs
    contiennent des virgules, des parenthèses et des apostrophes échappées
    (« Alexandrie de la Au », « L'Île-Rousse »), et un split naïf les coupe
    au mauvais endroit.
    """
    lignes, courant, valeur = [], [], []
    dans_chaine = False
    echap = False
    i = 0
    n = len(bloc)

    while i < n:
        c = bloc[i]

        if dans_chaine:
            if echap:
                valeur.append(c)
                echap = False
            elif c == "\\":
                echap = True
            elif c == "'":
                if i + 1 < n and bloc[i + 1] == "'":   # '' échappé
                    valeur.append("'")
                    i += 1
                else:
                    dans_chaine = False
            else:
                valeur.append(c)
        else:
            if c == "'":
                dans_chaine = True
            elif c == "(":
                courant, valeur = [], []
            elif c == ",":
                courant.append("".join(valeur).strip())
                valeur = []
            elif c == ")":
                courant.append("".join(valeur).strip())
                lignes.append(courant)
                courant, valeur = [], []
            elif c not in " \n\r\t":
                valeur.append(c)
        i += 1

    return lignes


def extraire(dump, schema, table):
    cols = colonnes_de(schema, table) or colonnes_de(dump, table)
    if cols is None:
        print(f"  ⚠ {table} : structure introuvable")
        return None, None

    m = re.search(r"INSERT INTO `" + table + r"` VALUES\s*(.*?);\s*\n",
                  dump, re.S)
    if not m:
        print(f"  ⚠ {table} : aucune donnée")
        return cols, []

    lignes = decouper_tuples(m.group(1))
    bonnes = [l for l in lignes if len(l) == len(cols)]
    if len(bonnes) != len(lignes):
        print(f"  ⚠ {table} : {len(lignes) - len(bonnes)} ligne(s) de largeur "
              f"inattendue, ignorée(s)")
    return cols, bonnes


def ecrire_csv(table, cols, lignes):
    os.makedirs(DOSSIER_SORTIE, exist_ok=True)
    chemin = os.path.join(DOSSIER_SORTIE, f"{table}.csv")
    with open(chemin, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for l in lignes:
            w.writerow(["" if v == "NULL" else v for v in l])
    print(f"  ✓ {table + '.csv':<20} {len(lignes):>5} lignes · "
          f"{len(cols)} colonnes")


def main():
    chemin_dump = sys.argv[1] if len(sys.argv) > 1 else "00_dump_complet_dw_pfe.sql"
    if not os.path.exists(chemin_dump):
        print(f"Fichier introuvable : {chemin_dump}")
        print("Usage : python importer_sql.py chemin/vers/dump.sql")
        sys.exit(1)

    dump = open(chemin_dump, encoding="utf-8", errors="replace").read()

    schema = dump
    chemin_schema = os.path.join(os.path.dirname(chemin_dump), "schema_complet.sql")
    if os.path.exists(chemin_schema):
        schema = open(chemin_schema, encoding="utf-8", errors="replace").read()

    print(f"\nImport de {os.path.basename(chemin_dump)}")
    print("=" * 56)

    tables = ["dimclients", "dimproduits", "dimventes", "dimmag",
              "dimtime", "facttab", "dimgendre"]
    for t in tables:
        cols, lignes = extraire(dump, schema, t)
        if cols and lignes is not None:
            ecrire_csv(t, cols, lignes)

    print("=" * 56)
    print(f"Fichiers écrits dans {DOSSIER_SORTIE}")
    print("Relancez maintenant : python app.py\n")


if __name__ == "__main__":
    main()
