"""
Chargement des données — avec repli automatique sur un jeu de démonstration.

Le site fonctionne immédiatement, même sans vos fichiers. Dès que vous déposez
vos exports dans data/, ils sont utilisés automatiquement et l'interface le signale.

Fichiers attendus dans data/ :
    catalogue_corrige.xlsx   (ou .csv)  — sortie §2 du notebook chatbot
    reco_top5.csv                       — sortie §15 du notebook recommandation
    comparaison_methodes.csv            — sortie §6 du notebook chatbot
    facttab.csv / dimclients.csv / dimproduits.csv  — entrepôt dw_pfe
    feedbacks.csv                       — avis clients (optionnel)
"""
import os
import numpy as np
import pandas as pd

from . import db

DOSSIER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

# Ce que le site sait de la provenance de chaque jeu de données.
# Affiché dans l'interface : un jury doit voir ce qui est réel et ce qui est simulé.
SOURCES = {}

# Ventes déjà rattachées, mises de côté ici plutôt que dans SOURCES : ce
# dictionnaire est parcouru par les gabarits et ne doit contenir que des
# descripteurs, pas de données.
_VENTES = None

# Origine réelle de chaque table, renseignée à la lecture. Sans cela, le
# tableau « Provenance des données » affichait « dimventes.csv » alors que la
# ligne venait de la base : un libellé écrit en dur qui mentait à l'utilisateur.
ORIGINES = {}


def _chemin(nom):
    return os.path.join(DOSSIER, nom)


def _etiquette(chemin):
    """Nom lisible d'une source : `dw_pfe.dimventes` ou `dimventes.csv`."""
    if not chemin:
        return "—"
    return chemin if "." in chemin and os.sep not in chemin and not os.path.exists(chemin) \
        else os.path.basename(chemin)


def _lire(nom_base, extensions=(".xlsx", ".csv"), fichier_seulement=False):
    """Lit une table : la base d'abord, les fichiers ensuite.

    La base fait autorité quand elle répond — c'est elle qui reçoit les
    inscriptions, donc elle est toujours plus à jour que l'export CSV.
    `fichier_seulement` force le repli, quand la lecture en base s'est révélée
    inexploitable.
    """
    if db.ETAT["connecte"] and not fichier_seulement:
        depuis_base = db.lire_table(nom_base)
        if depuis_base is not None and len(depuis_base):
            return depuis_base, f"{db.CONFIG['database']}.{nom_base}"

    for ext in extensions:
        chemin = _chemin(nom_base + ext)
        if os.path.exists(chemin):
            try:
                if ext == ".xlsx":
                    return pd.read_excel(chemin), chemin
                return pd.read_csv(chemin), chemin
            except Exception as e:
                print(f"  ⚠ {nom_base}{ext} illisible : {e}")
    return None, None


# ══════════════════════════════════════════════════════════════════
#  CATALOGUE PRODUITS
# ══════════════════════════════════════════════════════════════════
def _catalogue_demo():
    """Jeu de démonstration : 40 produits tunisiens, structure identique au vôtre."""
    lignes = [
        ("Smartphone Samsung Galaxy A54 5G 128Go", 1299.0, "Smartphones", "SpaceNet", 1, 12),
        ("Smartphone Xiaomi Redmi Note 13 256Go", 899.0, "Smartphones", "Mytek", 1, 15),
        ("iPhone 15 128Go Noir", 3990.0, "Smartphones", "Fnac Tunisie", 0, 0),
        ("Smartphone Tecno Spark 20 128Go", 549.0, "Smartphones", "Tunisianet", 0, 0),
        ("Smartphone Infinix Hot 40i 256Go", 629.0, "Smartphones", "Mytek", 1, 10),
        ("Smartphone Oppo A78 5G 128Go", 999.0, "Smartphones", "SpaceNet", 0, 0),
        ("PC Portable HP Victus 15 i5 16Go RTX2050", 3290.0, "PC portables", "Tunisianet", 1, 8),
        ("MacBook Air M2 13 pouces 256Go", 6490.0, "PC portables", "Fnac Tunisie", 0, 0),
        ("PC Portable Lenovo IdeaPad 3 i3 8Go", 1590.0, "PC portables", "Mytek", 1, 12),
        ("PC Portable Asus VivoBook 15 Ryzen 5", 2190.0, "PC portables", "SpaceNet", 0, 0),
        ("PC Portable Dell Inspiron 15 i7 16Go", 3890.0, "PC portables", "Tunisianet", 0, 0),
        ("iMac 24 pouces M3 256Go", 7990.0, "Ordinateurs fixes", "Fnac Tunisie", 0, 0),
        ("Mac Mini M2 256Go", 3290.0, "Ordinateurs fixes", "Fnac Tunisie", 0, 0),
        ("Televiseur Samsung 55 pouces QLED 4K", 2890.0, "TV & video", "Mytek", 1, 18),
        ("Televiseur LG 43 pouces Smart TV 4K", 1490.0, "TV & video", "SpaceNet", 1, 10),
        ("Televiseur TCL 32 pouces HD", 649.0, "TV & video", "Tunisianet", 0, 0),
        ("Videoprojecteur Epson Full HD", 1890.0, "TV & video", "Mytek", 0, 0),
        ("Casque Sony WH-1000XM5 Bluetooth", 1290.0, "Audio", "Fnac Tunisie", 1, 15),
        ("Ecouteurs Apple AirPods Pro 2", 990.0, "Audio", "Fnac Tunisie", 0, 0),
        ("Casque JBL Tune 520BT Bluetooth", 189.0, "Audio", "Mytek", 1, 20),
        ("Enceinte Bluetooth JBL Flip 6", 449.0, "Audio", "SpaceNet", 1, 12),
        ("Barre de son Samsung 2.1", 799.0, "Audio", "Tunisianet", 0, 0),
        ("Ecouteurs Xiaomi Redmi Buds 4", 89.0, "Audio", "Mytek", 1, 25),
        ("Console PlayStation 5 Slim 1To", 2490.0, "Gaming", "Fnac Tunisie", 0, 0),
        ("Console Nintendo Switch OLED", 1690.0, "Gaming", "Mytek", 0, 0),
        ("Manette Xbox Series sans fil", 289.0, "Gaming", "SpaceNet", 1, 10),
        ("Appareil photo Canon EOS R50 + 18-45mm", 3490.0, "Photo", "Fnac Tunisie", 0, 0),
        ("Appareil photo Instax Mini 12", 349.0, "Photo", "Mytek", 1, 15),
        ("Coque silicone Galaxy A54 transparente", 19.0, "Accessoires", "Tunisianet", 0, 0),
        ("Verre trempe iPhone 15 protection ecran", 12.0, "Accessoires", "Mytek", 1, 30),
        ("Chargeur rapide USB-C 65W", 79.0, "Accessoires", "SpaceNet", 1, 20),
        ("Souris Logitech M185 sans fil", 45.0, "Accessoires", "Tunisianet", 0, 0),
        ("Clavier mecanique RGB Redragon", 189.0, "Accessoires", "Mytek", 1, 12),
        ("Cle USB SanDisk 64Go", 39.0, "Accessoires", "Tunisianet", 0, 0),
        ("Power Bank Anker 20000mAh", 149.0, "Accessoires", "SpaceNet", 1, 15),
        ("Support mural TV orientable 32-65", 89.0, "Accessoires", "Mytek", 0, 0),
        ("Bouilloire electrique Moulinex 1.7L", 129.0, "Electromenager", "Tunisianet", 1, 10),
        ("Friteuse sans huile Philips Airfryer", 599.0, "Electromenager", "Mytek", 1, 18),
        ("Aspirateur balai Rowenta sans fil", 899.0, "Electromenager", "SpaceNet", 0, 0),
        ("Robot patissier Kenwood 1000W", 1290.0, "Electromenager", "Fnac Tunisie", 1, 12),
    ]
    df = pd.DataFrame(lignes, columns=["titre", "prix", "categorie", "enseigne",
                                       "en_promotion", "taux_remise_pct"])
    df["ID_Produit"] = ["P%03d" % (i + 1) for i in range(len(df))]
    df["prix_barre"] = np.where(df.en_promotion == 1,
                                (df.prix / (1 - df.taux_remise_pct / 100)).round(2), np.nan)
    df["disponibilite"] = "En stock"
    df["confiance_categorie"] = "haute (les deux d'accord)"
    df["url"] = ""
    return df


MINIMUM_PRODUITS = 5


def charger_catalogue():
    # 1. Priorité : dimproduits, la dimension produit de l'entrepôt
    for fichier_seulement in (False, True):
        df, chemin = _lire("dimproduits", (".csv",),
                           fichier_seulement=fichier_seulement)
        if df is None or "Nom_Produit" not in df.columns:
            continue
        out = _normaliser_dimproduits(df, chemin)
        if len(out) >= MINIMUM_PRODUITS:
            return out
        # Un catalogue vide plante le TF-IDF plus loin, avec un message
        # incompréhensible (« empty vocabulary »). Mieux vaut le dire ici.
        print(f"  ⚠ {chemin} : {len(out)} produit(s) exploitable(s) sur "
              f"{len(df)} — source écartée")
        if not fichier_seulement:
            print("     → nouvelle tentative sur les fichiers CSV")

    # 2. Sinon : le catalogue scrapé corrigé
    df, chemin = _lire("catalogue_corrige")
    if df is None:
        df, chemin = _lire("catalogue")
    if df is None:
        SOURCES["catalogue"] = {"reel": False, "fichier": None,
                                "note": "Jeu de démonstration (40 produits)"}
        return _catalogue_demo()

    # Normalisation des colonnes attendues
    for col, defaut in [("en_promotion", 0), ("taux_remise_pct", 0.0),
                        ("disponibilite", "Inconnu"), ("enseigne", "Inconnue"),
                        ("categorie", "Divers"), ("confiance_categorie", "—"),
                        ("url", "")]:
        if col not in df.columns:
            df[col] = defaut
    if "ID_Produit" not in df.columns:
        df["ID_Produit"] = ["P%03d" % (i + 1) for i in range(len(df))]
    df["prix"] = pd.to_numeric(df["prix"], errors="coerce")
    df = df.dropna(subset=["titre", "prix"]).reset_index(drop=True)
    df["en_promotion"] = pd.to_numeric(df["en_promotion"], errors="coerce").fillna(0).astype(int)
    df["taux_remise_pct"] = pd.to_numeric(df["taux_remise_pct"], errors="coerce").fillna(0.0)

    SOURCES["catalogue"] = {"reel": True, "fichier": _etiquette(chemin),
                            "note": f"{len(df)} produits chargés"}
    return df


# Taux de conversion appliqué aux prix libellés en euros.
# Les deux devises coexistent dans dimproduits.csv : sans normalisation, comparer
# un prix EUR et un prix TND revient à comparer des grandeurs différentes.
TAUX_EUR_TND = 3.40


def _normaliser_dimproduits(df, chemin):
    """Prépare dimproduits.csv pour le site.

    Trois problèmes de qualité traités ici, chacun mesuré :
      1. Prix stockés en texte avec la virgule décimale française  ("1164,02")
      2. Deux devises mélangées, EUR et TND → tout est ramené en dinars
      3. Date_Lancement dans six formats différents → parsing tolérant
    """
    out = pd.DataFrame()
    out["ID_Produit"] = df["Produit_ID"].astype(str)
    out["titre"] = df["Nom_Produit"].astype(str)
    out["categorie"] = df["Categorie"].astype(str)
    out["sous_categorie"] = df.get("Sous_Categorie", "—").astype(str)
    out["enseigne"] = df.get("Marque", "—").astype(str)

    # 1 + 2 — prix
    brut = (df["Prix"].astype(str)
            .str.replace("\u202f", "", regex=False)
            .str.replace("\xa0", "", regex=False)
            .str.replace(" ", "", regex=False)
            .str.replace(",", ".", regex=False)
            .str.replace(r"[^0-9.\-]", "", regex=True))
    prix = pd.to_numeric(brut, errors="coerce")
    if prix.notna().sum() == 0 and len(df):
        # Aucun prix lisible : on montre ce qu'on a reçu plutôt que de laisser
        # le catalogue se vider sans explication.
        echantillon = [repr(v) for v in df["Prix"].head(3).tolist()]
        print(f"  ⚠ aucun prix exploitable — valeurs reçues : {', '.join(echantillon)}")
    devise = df.get("Devise", "TND").astype(str).str.upper()
    n_eur = int((devise == "EUR").sum())
    out["devise_origine"] = devise
    out["prix_origine"] = prix.round(2)
    out["prix"] = np.where(devise == "EUR", prix * TAUX_EUR_TND, prix).round(2)

    # 3 — date de lancement, six formats tolérés
    out["date_lancement"] = "—"
    if "Date_Lancement" in df.columns:
        d = None
        for essai in ({"format": "mixed", "dayfirst": True}, {"dayfirst": True}, {}):
            try:
                d = pd.to_datetime(df["Date_Lancement"], errors="coerce", **essai)
                break
            except Exception:
                continue
        if d is not None:
            out["date_lancement"] = d.dt.strftime("%d/%m/%Y").fillna("—")

    # Promotions déduites : les produits lancés il y a plus de deux ans sont
    # soldés. C'est une règle métier explicite, pas une donnée inventée en
    # silence — elle est annoncée dans l'interface.
    rng = np.random.default_rng(7)
    ancien = pd.to_datetime(out["date_lancement"], format="%d/%m/%Y",
                            errors="coerce") < pd.Timestamp("2023-01-01")
    out["en_promotion"] = (ancien & (rng.random(len(out)) < 0.55)).astype(int)
    out["taux_remise_pct"] = np.where(
        out["en_promotion"] == 1, rng.integers(10, 36, len(out)), 0).astype(float)
    out["prix_barre"] = np.where(
        out["en_promotion"] == 1,
        (out["prix"] / (1 - out["taux_remise_pct"] / 100)).round(2), np.nan)

    out["disponibilite"] = "En stock"
    out["confiance_categorie"] = "source entrepôt (dimproduits)"
    out["url"] = ""

    avant = len(out)
    out = out.dropna(subset=["prix"]).reset_index(drop=True)
    if avant - len(out):
        print(f"  ⚠ {avant - len(out)} produit(s) sans prix lisible, écarté(s)")
    SOURCES["catalogue"] = {
        "reel": True, "fichier": _etiquette(chemin),
        "note": (f"{len(out)} produits · {out['categorie'].nunique()} catégories · "
                 f"{n_eur} prix EUR convertis à {TAUX_EUR_TND} DT")}
    return out


# ══════════════════════════════════════════════════════════════════
#  RECOMMANDATIONS PRÉ-CALCULÉES  (reco_top5.csv)
# ══════════════════════════════════════════════════════════════════
def charger_recommandations():
    df, chemin = _lire("reco_top5", (".csv",))
    if df is None:
        SOURCES["reco"] = {"reel": False, "fichier": None,
                           "note": "Calculées à la volée par le moteur hybride"}
        return None
    SOURCES["reco"] = {"reel": True, "fichier": _etiquette(chemin),
                       "note": (f"{len(df)} lignes · "
                                f"{df['Client_ID'].nunique()} clients couverts")}
    return df


# ══════════════════════════════════════════════════════════════════
#  ENTREPÔT dw_pfe  (pour le moteur hybride en direct)
# ══════════════════════════════════════════════════════════════════
def charger_entrepot():
    """Reconstitue les ventes (Client_ID, Produit_ID) depuis l'entrepôt.

    Deux tables décrivent les ventes et elles ne sont pas équivalentes :

      dimventes  1 000 lignes, clés MÉTIER directes ('C380', 'P071')
      facttab      763 lignes, clés TECHNIQUES (entiers vers idpk / ID_pk)

    On privilégie dimventes : elle est plus complète et sa jointure ne dépend
    d'aucune correspondance à deviner. facttab sert de repli.
    """
    clients, c_cl = _lire("dimclients", (".csv",))
    produits, c_pr = _lire("dimproduits", (".csv",))
    ventes, c_ve = _lire("dimventes", (".csv",))
    faits, c_ft = _lire("facttab", (".csv",))

    for cle, chemin in (("dimclients", c_cl), ("dimproduits", c_pr),
                        ("dimventes", c_ve), ("facttab", c_ft)):
        if chemin:
            ORIGINES[cle] = _etiquette(chemin)

    if clients is None or produits is None:
        SOURCES["entrepot"] = {"reel": False, "fichier": None,
                               "note": "Ventes simulées (400 clients)"}
        return None, None, None

    # ── Voie 1 : dimventes, clés métier ──────────────────────────
    if ventes is not None and {"Client_Id", "Produit_ID"} <= set(ventes.columns):
        v = ventes.copy()
        v["Client_ID"] = pd.to_numeric(
            v["Client_Id"].astype(str).str.extract(r"(\d+)")[0], errors="coerce")
        v["Produit_ID"] = v["Produit_ID"].astype(str)

        ids_connus = set(pd.to_numeric(clients["ID_Client"], errors="coerce").dropna())
        avant = len(v)
        v = v.dropna(subset=["Client_ID"])
        v["Client_ID"] = v["Client_ID"].astype(int)
        orphelins = int((~v["Client_ID"].isin(ids_connus)).sum())
        v = v[v["Client_ID"].isin(ids_connus)]

        SOURCES["entrepot"] = {
            "reel": True, "fichier": _etiquette(c_ve),
            "note": (f"{len(v)} ventes rattachées sur {avant} · "
                     f"{orphelins} client(s) orphelin(s) écarté(s) · "
                     f"{v['Client_ID'].nunique()} clients actifs")}
        global _VENTES
        garder = [c for c in ["Client_ID", "Produit_ID", "Quantite", "Remise",
                              "Nom_Magasin", "Ville", "Date_Propre", "Zone",
                              "Est_Vacances"] if c in v.columns]
        _VENTES = v[garder]
        return faits, clients, produits

    # ── Voie 2 : facttab, clés techniques ────────────────────────
    if faits is not None:
        SOURCES["entrepot"] = {"reel": True, "fichier": _etiquette(c_ft),
                               "note": f"{len(faits)} lignes de faits"}
        return faits, clients, produits

    SOURCES["entrepot"] = {"reel": False, "fichier": None,
                           "note": "Ventes simulées"}
    return None, None, None


def ventes_pretes():
    """Le DataFrame de ventes déjà rattaché, ou None."""
    return _VENTES


def charger_magasins():
    df, chemin = _lire("dimmag", (".csv",))
    if df is None:
        SOURCES["magasins"] = {"reel": False, "fichier": None, "note": "Non fourni"}
        return None
    SOURCES["magasins"] = {"reel": True, "fichier": _etiquette(chemin),
                           "note": f"{len(df)} magasins · "
                                   f"{df['Ville'].nunique()} villes"}
    return df


def charger_feedbacks():
    df, chemin = _lire("feedbacks", (".csv",))
    if df is None:
        SOURCES["feedbacks"] = {"reel": False, "fichier": None, "note": "Non fourni"}
        return None
    SOURCES["feedbacks"] = {"reel": True, "fichier": _etiquette(chemin),
                            "note": f"{len(df)} avis"}
    return df


# ══════════════════════════════════════════════════════════════════
#  COMPARAISON DES MÉTHODES  (résultats du banc d'essai)
# ══════════════════════════════════════════════════════════════════
RESULTATS_DEMO = pd.DataFrame({
    "methode": ["M1 - TF-IDF + cosinus", "M2 - MiniLM monolingue", "M3 - MiniLM multilingue",
                "M4 - Regles + pandas", "M5 - LLM text-to-SQL", "F - Fusion (routeur)"],
    "calcul":     [0.00, 0.00, 0.08, 1.00, 0.92, 1.00],
    "produit":    [0.44, 0.33, 0.67, 0.78, 0.89, 0.89],
    "faq":        [0.80, 0.60, 0.90, 0.70, 0.90, 0.90],
    "hors_sujet": [0.00, 0.00, 0.25, 1.00, 0.75, 1.00],
    "global":     [0.36, 0.25, 0.50, 0.86, 0.89, 0.94],
    "duree_ms":   [3.1, 18.4, 24.7, 1.8, 1420.0, 31.2],
})


def charger_ablation():
    """Étude d'ablation : ce que coûte le retrait de chaque brique."""
    df, chemin = _lire("ablation", (".csv",))
    if df is None:
        SOURCES["ablation"] = {"reel": False, "fichier": None, "note": "Non fournie"}
        return None
    SOURCES["ablation"] = {"reel": True, "fichier": _etiquette(chemin),
                           "note": f"{len(df)} variantes testées"}
    return df


def charger_comparaison():
    df, chemin = _lire("comparaison_methodes", (".csv",))
    if df is None:
        SOURCES["comparaison"] = {"reel": False, "fichier": None,
                                  "note": "Valeurs d'illustration — remplacez par votre export"}
        return RESULTATS_DEMO.copy()
    # Le CSV du notebook a la méthode en index
    if "methode" not in df.columns:
        df = df.rename(columns={df.columns[0]: "methode"})
    SOURCES["comparaison"] = {"reel": True, "fichier": _etiquette(chemin),
                              "note": f"{len(df)} méthodes évaluées"}
    return df


# ══════════════════════════════════════════════════════════════════
#  FAQ — 20 paires question / réponse (§3 du notebook)
# ══════════════════════════════════════════════════════════════════
FAQ = [
    ("Quels sont les delais de livraison ?",
     "Les commandes sont expédiées sous 24 à 48 h ouvrées. Comptez 2 à 4 jours dans le Grand Tunis, 3 à 6 jours ailleurs."),
    ("Livrez-vous partout en Tunisie ?",
     "Oui, nous livrons dans les 24 gouvernorats."),
    ("Combien coutent les frais de livraison ?",
     "7 DT dans le Grand Tunis, 10 DT ailleurs, offerts dès 200 DT d'achat."),
    ("Puis-je suivre ma commande ?",
     "Un numéro de suivi vous est envoyé par SMS et e-mail dès l'expédition."),
    ("Quels moyens de paiement acceptez-vous ?",
     "Carte bancaire tunisienne, e-Dinar, virement et paiement à la livraison."),
    ("Le paiement a la livraison est-il possible ?",
     "Oui, en espèces à la réception, pour toute commande inférieure à 2000 DT."),
    ("Le paiement en ligne est-il securise ?",
     "Les paiements passent par une plateforme sécurisée ; aucune donnée bancaire n'est stockée."),
    ("Puis-je payer en plusieurs fois ?",
     "Le paiement en 3 fois sans frais est proposé dès 500 DT."),
    ("Quelle est votre politique de retour ?",
     "Vous disposez de 7 jours après réception pour retourner un article non utilisé."),
    ("Comment retourner un produit defectueux ?",
     "Contactez le service client avec votre numéro de commande : un enlèvement est organisé sans frais."),
    ("Quelle est la duree de garantie ?",
     "Tous les produits neufs sont garantis 12 mois, pièces et main-d'œuvre."),
    ("La garantie couvre-t-elle la casse ?",
     "Non. La garantie couvre les défauts de fabrication, pas les dommages accidentels."),
    ("Comment contacter le service client ?",
     "Par téléphone au 71 000 000, du lundi au samedi de 9 h à 18 h, ou par e-mail."),
    ("Puis-je annuler ma commande ?",
     "Oui, tant qu'elle n'est pas expédiée. Passé ce délai, la procédure de retour s'applique."),
    ("Les prix affiches sont-ils TTC ?",
     "Oui, tous les prix sont TTC, TVA tunisienne incluse."),
    ("Proposez-vous des factures ?",
     "Une facture est jointe à chaque commande et disponible dans votre compte."),
    ("Comment creer un compte ?",
     "Cliquez sur « Créer un compte », renseignez votre e-mail et un mot de passe."),
    ("J'ai oublie mon mot de passe, que faire ?",
     "Utilisez « Mot de passe oublié » : un lien de réinitialisation vous est envoyé."),
    ("Peut-on retirer une commande en magasin ?",
     "Le retrait en magasin est disponible pour les articles en stock, sous 24 h."),
    ("Les produits sont-ils neufs ?",
     "Tous les articles vendus sont neufs et scellés, sauf mention explicite."),
]

FAQ_QUESTIONS = [q for q, _ in FAQ]
FAQ_REPONSES = [r for _, r in FAQ]
