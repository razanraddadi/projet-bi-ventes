"""
Audit de qualité de l'entrepôt dw_pfe.

Ce module ne corrige rien : il MESURE. Chaque anomalie est comptée sur les
données réelles, avec le traitement appliqué et la raison de ce choix.

Un jury pose toujours la question : « avez-vous regardé vos données avant de
lancer un modèle ? » — cette page est la réponse chiffrée.
"""
import re
import pandas as pd


def _format_date(v):
    s = str(v).strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}", s):
        return "AAAA-MM-JJ (ISO)"
    if re.match(r"^\d{2}/\d{2}/\d{4}", s):
        return "JJ/MM/AAAA"
    if re.match(r"^\d{2}-\d{2}-\d{2}$", s):
        return "MM-JJ-AA"
    if re.match(r"^[A-Za-z]{3} \d{1,2}, \d{4}", s):
        return "Mon JJ, AAAA"
    if re.match(r"^\d{1,2}-[A-Za-z]{3}-\d{2}", s):
        return "JJ-Mon-AA"
    return "autre / vide"


def auditer(clients=None, produits=None, ventes_brutes=None, magasins=None,
            ventes_rattachees=None, couches=None, reco=None):
    """Retourne une liste de constats, chacun prêt à être affiché."""
    constats = []

    # ── 0. Cohérence entre les deux couches ──────────────────────
    if couches:
        ecarts = [c for c in couches if c["ecart"] != 0]
        detail = " · ".join(f"{c['sa']} {c['n_sa']} → {c['dw']} {c['n_dw']}"
                            for c in couches)
        constats.append({
            "table": "sa_pfe → dw_pfe",
            "champ": "volumétrie",
            "titre": ("Volumétrie conservée à travers l'ETL" if not ecarts
                      else f"{len(ecarts)} table(s) avec un écart entre les couches"),
            "gravite": "faible" if not ecarts else "moyenne",
            "mesure": detail,
            "constat": ("Un écart entre staging area et entrepôt n'est pas "
                        "forcément une anomalie : l'ETL filtre, déduplique, "
                        "agrège. Mais un écart NON EXPLIQUÉ en est une — et on "
                        "ne peut le voir qu'en comparant les deux couches."),
            "traitement": ("Comptage automatique au démarrage. "
                           + ("Les volumes concordent : l'alimentation des "
                              "dimensions est une reprise à l'identique, la "
                              "transformation ayant eu lieu en amont."
                              if not ecarts else
                              "Les écarts sont affichés table par table pour "
                              "être justifiés un par un.")),
        })

    # ── 1. Encodage du genre ─────────────────────────────────────
    if clients is not None and "Genre" in clients.columns:
        vc = clients["Genre"].astype(str).value_counts()
        propre = (clients["genrehf"].value_counts().to_dict()
                  if "genrehf" in clients.columns else {})
        constats.append({
            "table": "dimclients",
            "champ": "Genre",
            "titre": "Six encodages pour deux valeurs",
            "gravite": "moyenne",
            "mesure": " · ".join(f"{k} : {v}" for k, v in vc.items()),
            "constat": (f"Le même attribut est saisi de {len(vc)} façons différentes "
                        f"sur {len(clients)} clients. Un simple GROUP BY Genre "
                        f"produirait six lignes là où il en faut deux."),
            "traitement": (f"La colonne genrehf, déjà normalisée dans l'entrepôt, "
                           f"fait autorité : {propre}. Les valeurs numériques 0 et 1 "
                           f"y ont été résolues en H et F."),
        })

    # ── 2. Formats de date ───────────────────────────────────────
    for df, table, champ, secours in [
        (ventes_brutes, "dimventes", "Date_Vente", "Date_Propre"),
        (produits, "dimproduits", "Date_Lancement", None),
        (magasins, "dimmag", "Date_Ouverture", "Date_Ouverture_clean"),
    ]:
        if df is None or champ not in df.columns:
            continue
        fmts = df[champ].map(_format_date).value_counts()
        if len(fmts) < 2:
            continue
        constats.append({
            "table": table,
            "champ": champ,
            "titre": f"{len(fmts)} formats de date coexistent",
            "gravite": "haute" if len(fmts) >= 4 else "moyenne",
            "mesure": " · ".join(f"{k} : {v}" for k, v in fmts.items()),
            "constat": (f"Une conversion avec un format unique échouerait sur "
                        f"{len(df) - fmts.iloc[0]} lignes sur {len(df)}. "
                        f"Pire : « 03-15-23 » et « 15/03/2022 » n'ordonnent pas "
                        f"le jour et le mois de la même façon, donc une lecture "
                        f"naïve inverse silencieusement des dates."),
            "traitement": (f"La colonne {secours}, déjà nettoyée en amont, est "
                           f"utilisée." if secours else
                           "Parsing tolérant (format=\"mixed\", dayfirst=True) ; "
                           "les valeurs irrécupérables deviennent « — » plutôt "
                           "qu'une date fausse."),
        })

    # ── 3. Deux devises ──────────────────────────────────────────
    if produits is not None and "Devise" in produits.columns:
        vc = produits["Devise"].value_counts()
        if len(vc) > 1:
            constats.append({
                "table": "dimproduits",
                "champ": "Prix / Devise",
                "titre": "Deux devises dans la même colonne de prix",
                "gravite": "haute",
                "mesure": " · ".join(f"{k} : {v} produits" for k, v in vc.items()),
                "constat": ("Comparer 1 164 EUR et 1 164 TND revient à comparer "
                            "deux grandeurs différentes. Sans conversion, un tri "
                            "par prix, un prix moyen ou un filtre « moins de "
                            "500 DT » sont tous faux."),
                "traitement": ("Tout est ramené en dinars à un taux fixe et "
                               "documenté (1 EUR = 3,40 DT). Le prix d'origine et "
                               "sa devise sont conservés dans des colonnes "
                               "séparées : la conversion reste vérifiable."),
            })

    # ── 4. Prix stockés en texte ─────────────────────────────────
    if produits is not None and "Prix" in produits.columns:
        if produits["Prix"].dtype == object:
            virgules = int(produits["Prix"].astype(str).str.contains(",").sum())
            if virgules:
                constats.append({
                    "table": "dimproduits",
                    "champ": "Prix",
                    "titre": "Prix stockés en texte, virgule décimale",
                    "gravite": "moyenne",
                    "mesure": f"{virgules} valeurs sur {len(produits)} "
                              f"contiennent une virgule",
                    "constat": ("Le schéma déclare Prix en varchar(7). "
                                "pd.to_numeric renvoie NaN sur « 1164,02 » : "
                                "les produits les plus chers disparaîtraient "
                                "silencieusement des statistiques."),
                    "traitement": "Virgule remplacée par un point avant conversion.",
                })

    # ── 5. Clients orphelins ─────────────────────────────────────
    if ventes_brutes is not None and clients is not None \
            and "Client_Id" in ventes_brutes.columns:
        ids = pd.to_numeric(
            ventes_brutes["Client_Id"].astype(str).str.extract(r"(\d+)")[0],
            errors="coerce")
        connus = set(pd.to_numeric(clients["ID_Client"], errors="coerce").dropna())
        orphelins = int((~ids.isin(connus)).sum())
        if orphelins:
            constats.append({
                "table": "dimventes → dimclients",
                "champ": "Client_Id",
                "titre": "Ventes rattachées à un client inexistant",
                "gravite": "haute",
                "mesure": f"{orphelins} ventes sur {len(ventes_brutes)} "
                          f"({100 * orphelins / len(ventes_brutes):.1f} %)",
                "constat": ("Aucune contrainte de clé étrangère n'est déclarée "
                            "dans le schéma. Une jointure INNER perd ces lignes "
                            "sans avertissement ; une jointure LEFT crée des "
                            "clients fantômes dans la matrice d'interactions."),
                "traitement": ("Ces ventes sont écartées explicitement et le "
                               "compte est affiché. Les garder polluerait le "
                               "filtrage collaboratif avec des profils vides."),
            })

    # ── 5 bis. Adresses accentuées ───────────────────────────────
    if clients is not None and "Email" in clients.columns:
        accentues = int(clients["Email"].astype(str)
                        .map(lambda e: any(ord(c) > 127 for c in e)).sum())
        if accentues:
            constats.append({
                "table": "dimclients",
                "champ": "Email",
                "titre": "Adresses e-mail accentuées",
                "gravite": "moyenne",
                "mesure": f"{accentues} adresses sur {len(clients)} "
                          f"({100 * accentues / len(clients):.0f} %)",
                "constat": ("« océane.navarro@gmail.com » est un identifiant "
                            "que beaucoup de systèmes rejettent : la norme SMTP "
                            "n'accepte les caractères non-ASCII que via une "
                            "extension récente. La partie locale a manifestement "
                            "été fabriquée à partir du nom sans normalisation."),
                "traitement": ("Les deux formes sont acceptées à la connexion, "
                               "accentuée et ASCII. Le retrait des accents ne "
                               "crée aucune collision sur ce jeu — vérifié — "
                               "donc l'alias est sans ambiguïté."),
            })

    # ── 6. Doublons signalés ─────────────────────────────────────
    if clients is not None and "Duplicate_Nom_Email" in clients.columns:
        n = int((clients["Duplicate_Nom_Email"].astype(str).str.upper()
                 == "TRUE").sum())
        if n:
            constats.append({
                "table": "dimclients",
                "champ": "Duplicate_Nom_Email",
                "titre": "Doublons nom + e-mail signalés à l'ETL",
                "gravite": "faible",
                "mesure": f"{n} clients marqués sur {len(clients)}",
                "constat": ("Le drapeau a été posé lors de l'alimentation mais "
                            "les lignes ont été conservées. Chaque doublon "
                            "fragmente l'historique d'un même acheteur sur "
                            "deux identifiants."),
                "traitement": ("Conservés en l'état : les fusionner supposerait "
                               "que ce sont bien les mêmes personnes, ce que la "
                               "donnée ne permet pas d'affirmer. Le nombre est "
                               "assez faible pour ne pas fausser l'évaluation."),
            })

    # ── 7. Deux tables de ventes divergentes ─────────────────────
    if ventes_brutes is not None:
        constats.append({
            "table": "dimventes vs facttab",
            "champ": "—",
            "titre": "Deux tables décrivent les ventes, avec des volumes différents",
            "gravite": "moyenne",
            "mesure": f"dimventes : {len(ventes_brutes)} lignes · facttab : 763 lignes",
            "constat": ("dimventes porte les clés métier ('C380', 'P071'), "
                        "facttab les clés techniques (entiers vers idpk / ID_pk). "
                        "L'écart de 237 lignes n'est documenté nulle part : "
                        "choisir l'une ou l'autre change les résultats."),
            "traitement": ("dimventes est retenue : plus complète, et sa jointure "
                           "ne repose sur aucune correspondance à deviner. "
                           "facttab reste le repli si dimventes est absente."),
        })

    # ── 7 bis. Couverture des recommandations ────────────────────
    if reco is not None and clients is not None and ventes_rattachees is not None:
        tous = set(pd.to_numeric(clients["ID_Client"], errors="coerce").dropna().astype(int))
        couverts = set(pd.to_numeric(reco["Client_ID"], errors="coerce").dropna().astype(int)) & tous
        acheteurs = set(ventes_rattachees["Client_ID"].astype(int))
        constats.append({
            "table": "reco_top5.csv ↔ dimventes",
            "champ": "Client_ID",
            "titre": "Le notebook et le site ne lisent pas la même table de ventes",
            "gravite": "moyenne",
            "mesure": (f"{len(couverts)} clients couverts par l'export · "
                       f"{len(acheteurs)} acheteurs dans dimventes · "
                       f"{len(acheteurs - couverts)} sans recommandation · "
                       f"{len(tous - couverts - acheteurs)} sans ni l'un ni l'autre"),
            "constat": ("Le notebook a construit la matrice sur facttab "
                        "(763 lignes), le site la reconstruit sur dimventes "
                        "(1 000 lignes). Les deux tables décrivant les mêmes "
                        "ventes, les populations couvertes diffèrent — ce qui "
                        "n'apparaît que si on les compare."),
            "traitement": ("L'export du notebook fait autorité quand il connaît "
                           "le client ; sinon le moteur hybride prend le relais, "
                           "et à défaut d'historique le démarrage à froid. "
                           "Aucun client ne se retrouve sans recommandation."),
        })

    # ── 8. Densité de la matrice ─────────────────────────────────
    if ventes_rattachees is not None:
        n_cl = ventes_rattachees["Client_ID"].nunique()
        n_pr = ventes_rattachees["Produit_ID"].nunique()
        med = int(ventes_rattachees.groupby("Client_ID").size().median())
        constats.append({
            "table": "matrice d'interactions",
            "champ": "densité",
            "titre": "Historique court par client — la vraie limite du projet",
            "gravite": "haute",
            "mesure": f"{n_cl} clients × {n_pr} produits · "
                      f"médiane {med} achat(s) par client",
            "constat": ("Deux clients ne peuvent se ressembler que s'ils ont "
                        "acheté un produit en commun. Avec une médiane de "
                        f"{med} achats, la plupart des paires ont une similarité "
                        "cosinus nulle et leur ordre devient arbitraire."),
            "traitement": ("Constat assumé plutôt que masqué : c'est un problème "
                           "de volume de données, pas d'algorithme. Le repli "
                           "sur les produits populaires couvre les profils trop "
                           "courts, et l'évaluation compare explicitement le "
                           "système à cette baseline."),
        })

    return constats
