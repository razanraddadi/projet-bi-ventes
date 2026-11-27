"""
Chatbot — architecture de fusion (routeur).

Portage web du notebook « Chatbot — comparaison de cinq méthodes, puis fusion ».
L'ordre du routeur est celui du notebook, et pour la même raison :

    question ─▶ conversation (salutations)
             ─▶ règles + pandas        (calcul EXACT : une certitude)
             ─▶ garde-fou vocabulaire  (refus si hors périmètre)
             ─▶ index FAQ              (recherche sémantique)
             ─▶ index produits         (recherche sémantique)
             └▶ refus explicite, avec suggestions

Chaque réponse renvoie la VOIE empruntée : c'est ce qui rend le système
explicable, et c'est ce que l'interface affiche.
"""
import re
import difflib
import unicodedata
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


# ══════════════════════════════════════════════════════════════════
#  Normalisation
# ══════════════════════════════════════════════════════════════════
def normaliser(t):
    t = unicodedata.normalize("NFKD", str(t))
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", t)).strip()


# ══════════════════════════════════════════════════════════════════
#  Vocabulaires  (§4 du notebook)
# ══════════════════════════════════════════════════════════════════
MOTS_VIDES = {"avec", "pour", "sans", "dans", "plus", "tout", "tous", "cette", "votre",
              "vous", "nous", "quel", "quelle", "quels", "quelles", "est", "sont", "les",
              "des", "une", "aux", "que", "qui", "quoi", "combien", "comment", "pourquoi",
              "noir", "blanc", "bleu", "rouge", "gris", "vert", "elle", "elles",
              "leur", "leurs", "mais", "donc", "alors", "ainsi", "meme", "aussi",
              "chez", "vers", "sous", "cela", "ceci", "faire", "fait", "etre"}

MOTS_SERVICE = {
    "garantie", "livraison", "livrer", "livrez", "livrons", "paiement", "payer", "paye",
    "retour", "rendre", "renvoyer", "rembourse", "remboursement", "echange", "echanger",
    "commande", "commander", "annuler", "facture", "joindre", "contact", "contacter",
    "service", "client", "reclamation", "colis", "suivi", "expedition", "expediee",
    "delai", "delais", "compte", "connexion", "passe", "ttc", "tva", "taxe", "taxes",
    "defectueux", "casse", "panne", "sav", "magasin", "retrait", "avis",
}

MOTS_INTENTION = {
    "moins", "plus", "cher", "chere", "chers", "cheres", "mons", "prix", "cout", "coute",
    "coutent", "couteux", "tarif", "recommande", "recommandez", "recommander", "conseil",
    "conseille", "conseillez", "montre", "montrez", "montrer", "cherche", "chercher",
    "veux", "voudrais", "vouloir", "acheter", "achete", "achat", "peux", "pouvez",
    "donne", "donnez", "donner", "aide", "aider", "besoin", "trouve", "trouver",
    "disponible", "disponibles", "stock", "catalogue", "produit", "produits", "article",
    "articles", "existe", "propose", "proposez", "vendez", "vendre", "avez", "svp",
    "merci", "bonjour", "salut", "esque", "estce", "quelle", "quels", "quelles",
    "combien", "liste", "lister", "meilleur", "meilleure", "bien", "bonne", "interesse",
    "contient", "contenir", "compte", "comprend", "comporte", "represente", "figure",
    "moyen", "moyenne", "median", "mediane", "total", "somme", "nombre", "pourcentage",
    "difference", "ecart", "classement", "forte", "grande", "eleve", "haut", "faible",
    "entre", "budget", "maximum", "minimum", "chaque", "different", "differentes",
    "vendu", "vendus", "vendue", "concerne", "dinars", "dinar",
    # Vocabulaire du domaine : ces mots figurent aussi dans des raisons sociales
    # (« Ledoux Marques SA »). Les laisser identifier une marque faisait dériver
    # « combien de marques ? » vers un seul fournisseur.
    "marque", "marques", "enseigne", "enseignes", "magasin", "magasins",
    "boutique", "boutiques", "société", "societe", "groupe", "france", "sarl",
}

# Termes GÉNÉRIQUES qui désignent un rayon entier.
# Les titres disent « Smartphone Galaxy », jamais « téléphone ».
SYNONYMES_CATEGORIE = {
    "TV & video": ["televiseur", "television", "tele", "ecran plat", "ecran tv",
                   "smart tv", "ecran", "tv"],
    "Smartphones": ["telephone", "portable", "mobile", "smartphone", "gsm"],
    "PC portables": ["ordinateur portable", "ordinateur", "laptop", "notebook", "pc"],
    "Ordinateurs fixes": ["ordinateur de bureau", "unite centrale", "imac"],
    "Audio": ["casque", "ecouteur", "ecouteurs", "enceinte", "musique", "audio", "son"],
    "Accessoires": ["accessoire", "coque", "housse", "chargeur", "cable", "protection",
                    "souris", "clavier", "verre trempe"],
    "Gaming": ["console", "manette", "jeu video", "gaming", "playstation", "xbox"],
    "Photo": ["appareil photo", "camera", "objectif"],
    "Electromenager": ["cuisine", "electromenager", "bouilloire", "friteuse", "aspirateur"],
}

# Objets PARTICULIERS, qui peuvent très bien ne pas figurer au catalogue.
# Pour ceux-là, la seule réponse honnête est « je n'en ai pas ».
ARTICLES_PRECIS = [
    "machine a cafe", "cafetiere", "bouilloire", "friteuse", "aspirateur", "mixeur",
    "blender", "micro onde", "seche cheveux", "sechoir", "fer a repasser", "grille pain",
    "climatiseur", "imprimante", "scanner", "montre connectee", "trottinette", "velo",
    "refrigerateur", "lave linge", "chauffage", "ventilateur", "drone",
]

UNITES = r"(?:pouces?|\"|go|gb|to|mo|mah|w|watts?|mm|cm|hz|tr|min|kg|ans?|mois)"

SALUTATIONS = [r"\bbonjour\b", r"\bbonsoir\b", r"\bsalut\b", r"\bcoucou\b", r"\bhello\b",
               r"\bhey\b", r"\bahla\b", r"\baslema\b", r"\bmarhaba\b", r"\bbjr\b",
               r"\bslt\b", r"\bsbe?h el kheir\b", r"\bhi\b"]
REMERCIEMENTS = [r"\bmerci\b", r"\bthanks\b", r"\bchokran\b", r"\byaichek\b", r"\bmrc\b"]
ADIEUX = [r"\bau revoir\b", r"\bbye\b", r"\ba bientot\b", r"\bbonne journee\b",
          r"\bbonne soiree\b", r"\bbslama\b"]
CA_VA = [r"\bca va\b", r"comment vas tu", r"comment allez vous", r"\blabes\b"]
CAPACITES = [r"qui es tu", r"qui etes vous", r"tu es qui", r"que sais tu faire",
             r"que peux tu faire", r"tu sers a quoi", r"\baide\b", r"\bhelp\b",
             r"comment ca marche", r"\bmenu\b"]

MOTS_CALCUL = [r"combien", r"nombre de", r"moyen", r"moyenne", r"median", r"mediane",
               r"total", r"somme", r"pourcentage", r"plus cher", r"moins cher",
               r"plus forte", r"meilleure remise", r"classement", r"combien coute"]


# ══════════════════════════════════════════════════════════════════
#  Reconnaissance tolérante aux fautes  (§4, correctif du garde-fou)
# ══════════════════════════════════════════════════════════════════
def construire_index(vocabulaire):
    v = set(vocabulaire)
    return {"exact": v, "prefixes": {m[:5] for m in v if len(m) >= 5}, "liste": sorted(v)}


def mot_connu(mot, index, cutoff=0.82):
    if mot in index["exact"]:
        return True
    if len(mot) >= 5 and mot[:5] in index["prefixes"]:
        return True
    return bool(difflib.get_close_matches(mot, index["liste"], n=1, cutoff=cutoff))


def contient_expression(texte_normalise, expression, tolerant=False):
    """Mots entiers, pluriel toléré — pas de sous-chaîne.

    C'est le correctif n°4 : « art » ne doit pas se déclencher sur « smartphone ».

    `tolerant=True` accepte en plus une faute de frappe sur les mots simples de
    5 lettres ou plus. Sans cela, « accesoire » n'était pas reconnu et la question
    « je cherche un accesoire telephone qui protege lecran » — une vraie question,
    posée en session — renvoyait le téléphone le moins cher.
    """
    e = normaliser(expression)
    if re.search(rf"(?<!\w){re.escape(e)}s?(?!\w)", texte_normalise):
        return True
    if not tolerant or " " in e or len(e) < 5:
        return False
    for mot in texte_normalise.split():
        if len(mot) >= 5 and difflib.SequenceMatcher(None, mot, e).ratio() >= 0.84:
            return True
    return False


def _retirer(motifs, t):
    for m in motifs:
        t = re.sub(m, " ", t)
    return re.sub(r"\s+", " ", t).strip()


def extraire_budget(t):
    """Retourne (minimum, maximum) en dinars. Les unités techniques sont écartées."""
    m = re.search(rf"entre\s+(\d+)\D{{1,12}}?(\d+)(?!\s*{UNITES})", t)
    if m:
        a, b = sorted([float(m.group(1)), float(m.group(2))])
        return a, b
    m = re.search(rf"(?:moins de|sous|jusqu a|au maximum|maximum|max|budget de|budget|"
                  rf"pas plus de|inferieur a|ne depasse pas)\s*(\d+)(?!\s*{UNITES})", t)
    if m:
        return None, float(m.group(1))
    m = re.search(r"(?:plus de|superieur a|a partir de|au moins)\s*(\d+)", t)
    if m:
        return float(m.group(1)), None
    m = re.search(r"(\d{2,6})\s*(?:dt|dinars?|tnd)\b", t)
    if m:
        return None, float(m.group(1))
    m = re.search(rf"\b(?:a|avec|pour|vers|autour de|environ)\s+(\d{{2,6}})\b(?!\s*{UNITES})", t)
    if m:
        return None, float(m.group(1))
    return None, None


# ══════════════════════════════════════════════════════════════════
#  Détection de langue  (§4 bis — avec les garde-fous du notebook)
# ══════════════════════════════════════════════════════════════════
LANGUES_SUPPORTEES = {"fr", "en", "ar"}

try:
    from langdetect import detect, DetectorFactory, LangDetectException
    DetectorFactory.seed = 0          # correctif 1 : détection reproductible
    LANGDETECT_DISPO = True
except Exception:
    LANGDETECT_DISPO = False

    class LangDetectException(Exception):
        pass


def contient_arabe(texte):
    return any("\u0600" <= c <= "\u06ff" for c in str(texte))


def detect_lang(text):
    texte = str(text).strip()
    if contient_arabe(texte):
        return "ar"                      # l'écriture ne laisse aucun doute
    if not LANGDETECT_DISPO:
        return "fr"
    if len(texte) < 12 or len(texte.split()) < 3:
        return "fr"                      # correctif 2 : trop court pour décider
    try:
        langue = detect(texte)
    except Exception:
        return "fr"
    return langue if langue in LANGUES_SUPPORTEES else "fr"


# ══════════════════════════════════════════════════════════════════
#  M4 — Règles + pandas  (calcul exact)
# ══════════════════════════════════════════════════════════════════
class MoteurRegles:
    """Pas de modèle : des expressions reconnues, puis un calcul exact sur le DataFrame.
    Sur les questions chiffrées, une méthode qui CALCULE ne peut pas se tromper."""

    nom = "M4 — Règles + pandas"

    def __init__(self, df):
        self.df = df
        self.categories = sorted(df["categorie"].dropna().unique())
        self.a_sous_cat = "sous_categorie" in df.columns
        self.sous_categories = (sorted(df["sous_categorie"].dropna().unique())
                                if self.a_sous_cat else [])
        self.enseignes = sorted(df["enseigne"].dropna().unique())

        # Index de marques : on ne retient que les mots DISTINCTIFS.
        # Sans ce filtre, la marque « De Sousa » se déclenchait sur toute phrase
        # contenant « de » — soit la quasi-totalité des questions françaises.
        self.mots_enseigne = {}
        for ens in self.enseignes:
            for mot in normaliser(ens).split():
                if len(mot) >= 4 and mot not in MOTS_VIDES and mot not in MOTS_INTENTION:
                    self.mots_enseigne.setdefault(mot, ens)

        mots_titres = set()
        for titre in df["titre"]:
            mots_titres |= {m for m in normaliser(titre).split() if len(m) >= 3}
        vocab = mots_titres | MOTS_SERVICE | MOTS_INTENTION
        for syns in SYNONYMES_CATEGORIE.values():
            vocab |= {m for s in syns for m in normaliser(s).split()}
        for lib in list(self.categories) + list(self.sous_categories) + self.enseignes:
            vocab |= set(normaliser(lib).split())
        self.index_catalogue = construire_index(vocab)

    # ── périmètre ─────────────────────────────────────────────────
    def dans_le_perimetre(self, t):
        """Au moins un mot de la question appartient-il au domaine ?"""
        mots = [m for m in t.split() if len(m) >= 4 and m not in MOTS_VIDES]
        return any(mot_connu(m, self.index_catalogue) for m in mots)

    # ── détection du sujet ────────────────────────────────────────
    def detecter_categorie(self, t):
        """Deux règles de priorité, apprises à la dure sur de vraies questions.

        1. LE PLUS FIN D'ABORD. Les sous-catégories (« Casques », « Écrans »)
           sont plus précises que les catégories (« Électronique »). Quand les
           deux correspondent, la sous-catégorie gagne : « montre-moi des
           casques » ne doit pas renvoyer toute l'électronique.

        2. EXPRESSION LA PLUS LONGUE D'ABORD. « portable » désigne un smartphone,
           « ordinateur portable » un PC. En parcourant le dictionnaire dans
           l'ordre, « prix moyen des PC portables » tombait sur Smartphones.

        Retourne (colonne, valeur) ou (None, None).
        """
        # 1 — sous-catégories, du libellé le plus long au plus court
        if self.a_sous_cat:
            for sc in sorted(self.sous_categories, key=lambda x: -len(x)):
                if contient_expression(t, sc, tolerant=True):
                    return "sous_categorie", sc

        # 2 — accessoires en priorité sur les appareils
        if "Accessoires" in self.categories:
            for s in SYNONYMES_CATEGORIE["Accessoires"]:
                if contient_expression(t, s, tolerant=True):
                    return "categorie", "Accessoires"

        # 3 — synonymes génériques, expression la plus longue d'abord
        candidats = []
        for cat, syns in SYNONYMES_CATEGORIE.items():
            if cat == "Accessoires":
                continue
            for s in syns:
                if not contient_expression(t, s):
                    continue
                if cat in self.categories:
                    candidats.append((len(s.split()), len(s), "categorie", cat))
                elif self.a_sous_cat:
                    # « casque » n'est pas une catégorie ici mais une sous-catégorie
                    for sc in self.sous_categories:
                        if contient_expression(normaliser(sc), s) or \
                           contient_expression(s, normaliser(sc)):
                            candidats.append((len(s.split()), len(s),
                                              "sous_categorie", sc))

        for cat in self.categories:
            if contient_expression(t, cat):
                candidats.append((len(cat.split()), len(cat), "categorie", cat))

        if candidats:
            candidats.sort(reverse=True)
            return candidats[0][2], candidats[0][3]
        return None, None

    def detecter_enseigne(self, t):
        """Une marque n'est reconnue que sur un mot distinctif (≥ 4 lettres,
        hors mots vides). « De Sousa » ne doit pas se déclencher sur « de »."""
        mots = set(t.split())
        for mot, ens in self.mots_enseigne.items():
            if mot in mots:
                return ens
        return None

    def detecter_article_precis(self, t):
        for art in ARTICLES_PRECIS:
            if contient_expression(t, art):
                return art
        return None

    # ── formatage ─────────────────────────────────────────────────
    def _fiche(self, ligne):
        rayon = (ligne.get("sous_categorie") or ligne["categorie"]
                 if self.a_sous_cat else ligne["categorie"])
        promo = ""
        if ligne["en_promotion"] == 1 and ligne["taux_remise_pct"] > 0:
            promo = f" · en promotion −{ligne['taux_remise_pct']:.0f} %"
        return (f"{ligne['titre']} — {ligne['prix']:.2f} DT "
                f"({rayon}, {ligne['enseigne']}){promo}")

    def _liste(self, sous_df, n=5):
        return "\n".join("• " + self._fiche(r) for _, r in sous_df.head(n).iterrows())

    # ── moteur principal ──────────────────────────────────────────
    def repondre_detaille(self, question):
        """Retourne (réponse, verdict, données).
        verdict ∈ {reponse, absent, incompris}"""
        t = normaliser(question)
        df = self.df
        mini, maxi = extraire_budget(t)

        # ── L'article précis demandé existe-t-il ? ────────────────
        # Le cas « cafetière » du notebook : le catalogue n'en contient aucune,
        # la bonne réponse est de le dire, surtout pas de proposer autre chose.
        article = self.detecter_article_precis(t)
        if article:
            motif = "|".join(re.escape(m) for m in article.split() if len(m) > 3)
            if motif:
                trouves = df[df["titre"].map(normaliser).str.contains(motif, na=False)]
                if len(trouves) == 0:
                    return (f"Le catalogue ne contient aucun article correspondant à "
                            f"« {article} ». Je préfère vous le dire plutôt que de vous "
                            f"proposer un produit sans rapport.\n\n"
                            f"Rayons disponibles : {', '.join(self.categories)}.",
                            "absent", None)

        colonne, categorie = self.detecter_categorie(t)
        enseigne = self.detecter_enseigne(t)

        # Sous-ensemble concerné par la question
        sel = df
        filtres = []
        if categorie:
            sel = sel[sel[colonne] == categorie]
            filtres.append(f"{categorie}")

            # Raffinement par le titre : si un mot de la question apparaît dans
            # des titres de ce rayon, on restreint à ceux-là. « un chargeur pas
            # cher » ne doit pas renvoyer le premier accessoire venu.
            mots = [m for m in t.split()
                    if len(m) >= 5 and m not in MOTS_INTENTION and m not in MOTS_VIDES]
            for m in mots:
                precis = sel[sel["titre"].map(normaliser).str.contains(m, na=False)]
                if 0 < len(precis) < len(sel):
                    sel = precis
                    filtres[-1] = f"« {m} » dans {categorie}"
                    break
        if enseigne:
            sel = sel[sel["enseigne"] == enseigne]
            filtres.append(f"enseigne {enseigne}")
        if maxi is not None:
            sel = sel[sel["prix"] <= maxi]
            filtres.append(f"≤ {maxi:.0f} DT")
        if mini is not None:
            sel = sel[sel["prix"] >= mini]
            filtres.append(f"≥ {mini:.0f} DT")

        contexte_txt = (" (" + ", ".join(filtres) + ")") if filtres else ""

        # ── PROMOTIONS ────────────────────────────────────────────
        if re.search(r"promotion|promo|solde|remise|reduction|rabais", t):
            promos = sel[sel["en_promotion"] == 1]
            if re.search(r"combien|nombre", t):
                return (f"{len(promos)} produit(s) en promotion{contexte_txt}, "
                        f"soit {100 * len(promos) / max(1, len(sel)):.0f} % de la sélection.",
                        "reponse", promos.head(5))
            if re.search(r"meilleure|plus forte|maximum", t):
                if len(promos) == 0:
                    return "Aucune promotion en cours sur cette sélection.", "reponse", None
                top = promos.nlargest(1, "taux_remise_pct").iloc[0]
                return (f"La plus forte remise : {self._fiche(top)}", "reponse",
                        promos.nlargest(5, "taux_remise_pct"))
            if len(promos) == 0:
                return "Aucune promotion en cours sur cette sélection.", "reponse", None
            return (f"{len(promos)} produit(s) en promotion{contexte_txt} :\n"
                    + self._liste(promos.nlargest(5, "taux_remise_pct")),
                    "reponse", promos.nlargest(5, "taux_remise_pct"))

        # ── COMPTAGES ─────────────────────────────────────────────
        if re.search(r"combien|nombre de", t):
            if re.search(r"enseigne|magasin|boutique|site|marque", t) and not enseigne:
                lignes = df["enseigne"].value_counts().head(12)
                detail = "\n".join(f"• {k} : {v} produit(s)" for k, v in lignes.items())
                return (f"{df['enseigne'].nunique()} marques référencées. "
                        f"Les plus présentes :\n{detail}", "reponse", None)
            if re.search(r"categorie|rayon", t) and not categorie:
                col = "sous_categorie" if (self.a_sous_cat and
                                           re.search(r"sous", t)) else "categorie"
                lignes = df[col].value_counts()
                detail = "\n".join(f"• {k} : {v} produits" for k, v in lignes.items())
                return (f"{len(lignes)} rubriques :\n{detail}", "reponse", None)
            return (f"{len(sel)} produit(s){contexte_txt}.", "reponse", sel.head(5))

        # ── MOINS CHER ────────────────────────────────────────────
        if re.search(r"moins cher|pas cher|bon marche|economique|abordable|prix bas|"
                     r"le plus bas|petit budget", t):
            if len(sel) == 0:
                return (f"Aucun produit ne correspond{contexte_txt}.", "reponse", None)
            top = sel.nsmallest(min(3, len(sel)), "prix")
            titre = f"Le moins cher{contexte_txt} :" if filtres else "Les moins chers du catalogue :"
            return (titre + "\n" + self._liste(top, 3), "reponse", top)

        # ── PLUS CHER ─────────────────────────────────────────────
        if re.search(r"plus cher|haut de gamme|premium|luxe|le plus eleve", t):
            if len(sel) == 0:
                return (f"Aucun produit ne correspond{contexte_txt}.", "reponse", None)
            top = sel.nlargest(min(3, len(sel)), "prix")
            return (f"Le plus cher{contexte_txt} :\n" + self._liste(top, 3), "reponse", top)

        # ── STATISTIQUES DE PRIX ──────────────────────────────────
        if re.search(r"prix moyen|moyenne|moyen", t):
            if len(sel) == 0:
                return (f"Aucun produit{contexte_txt}.", "reponse", None)
            return (f"Prix moyen{contexte_txt} : {sel['prix'].mean():.2f} DT "
                    f"(sur {len(sel)} produits).", "reponse", None)
        if re.search(r"median|mediane", t):
            if len(sel) == 0:
                return (f"Aucun produit{contexte_txt}.", "reponse", None)
            return (f"Prix médian{contexte_txt} : {sel['prix'].median():.2f} DT.",
                    "reponse", None)

        # ── LISTE / RECHERCHE PAR RAYON OU BUDGET ─────────────────
        if categorie or enseigne or maxi is not None or mini is not None:
            if len(sel) == 0:
                return (f"Aucun produit ne correspond{contexte_txt}. "
                        f"Essayez d'élargir le budget ou de changer de rayon.",
                        "reponse", None)
            tri = sel.nsmallest(min(5, len(sel)), "prix")
            return (f"{len(sel)} produit(s){contexte_txt} — les moins chers :\n"
                    + self._liste(tri, 5), "reponse", tri)

        # ── CATALOGUE GLOBAL ──────────────────────────────────────
        if re.search(r"catalogue|combien de produits|tous les produits", t):
            return (f"Le catalogue compte {len(df)} produits, "
                    f"{df['categorie'].nunique()} catégories et "
                    f"{df['enseigne'].nunique()} enseignes.", "reponse", None)

        return None, "incompris", None


# ══════════════════════════════════════════════════════════════════
#  M1/M3 — Recherche sémantique (TF-IDF, ou embeddings si disponibles)
# ══════════════════════════════════════════════════════════════════
class MoteurSemantique:
    """FAQ et produits sont DEUX index séparés, avec chacun son seuil.

    Les mélanger revient à laisser une fiche produit gagner contre une question
    de service : « Quels sont vos délais de livraison ? » finissait sur un câble USB.
    """

    def __init__(self, df, faq_questions, faq_reponses,
                 seuil_faq=0.42, seuil_produit=0.38):
        self.df = df
        self.faq_questions = faq_questions
        self.faq_reponses = faq_reponses
        self.seuil_faq = seuil_faq
        self.seuil_produit = seuil_produit

        self.fiches = df.apply(self._fiche_texte, axis=1).tolist()
        corpus = list(faq_questions) + self.fiches

        self.vec = TfidfVectorizer(analyzer="word", ngram_range=(1, 2),
                                   sublinear_tf=True, preprocessor=normaliser)
        self.vec.fit(corpus)
        self.v_faq = self.vec.transform(faq_questions)
        self.v_prod = self.vec.transform(self.fiches)
        self.nom = "M1 — TF-IDF + cosinus"

    @staticmethod
    def _fiche_texte(r):
        bouts = [str(r["titre"]), f"categorie {r['categorie']}",
                 f"vendu par {r['enseigne']}", f"prix {r['prix']:.2f} DT"]
        if r.get("en_promotion", 0) == 1:
            bouts.append(f"en promotion remise {r.get('taux_remise_pct', 0):.0f} %")
        return ", ".join(bouts)

    def chercher_faq(self, question):
        q = self.vec.transform([question])
        s = cosine_similarity(q, self.v_faq)[0]
        i = int(np.argmax(s))
        return self.faq_reponses[i], float(s[i])

    def chercher_produit(self, question):
        q = self.vec.transform([question])
        s = cosine_similarity(q, self.v_prod)[0]
        i = int(np.argmax(s))
        p = self.df.iloc[i]
        texte = (f"{p['titre']} — {p['prix']:.2f} DT, catégorie {p['categorie']}, "
                 f"vendu par {p['enseigne']}.")
        return texte, float(s[i]), p

    def candidats(self, question, k=3):
        q = self.vec.transform([question])
        s_faq = cosine_similarity(q, self.v_faq)[0]
        s_prod = cosine_similarity(q, self.v_prod)[0]
        top_faq = [(self.faq_questions[i], float(s_faq[i]))
                   for i in np.argsort(-s_faq)[:k]]
        top_prod = [(self.df.iloc[i]["titre"], float(s_prod[i]))
                    for i in np.argsort(-s_prod)[:k]]
        return top_faq, top_prod


# ══════════════════════════════════════════════════════════════════
#  F — La fusion (routeur)
# ══════════════════════════════════════════════════════════════════
class Contexte:
    """Mémoire courte. Sans elle, « et moins cher ? » repart de zéro."""

    def __init__(self, memoire=6):
        self.memoire = memoire
        self.reinitialiser()

    def reinitialiser(self):
        self.sujet = None
        self.budget = None
        self.echanges = []

    def noter(self, question, reponse, voie):
        self.echanges.append({"q": question, "r": reponse, "voie": voie})
        self.echanges = self.echanges[-self.memoire:]


class ChatbotFusion:
    nom = "F — Fusion (routeur)"

    def __init__(self, df, faq_questions, faq_reponses, marge=0.12):
        self.df = df
        self.regles = MoteurRegles(df)
        self.semantique = MoteurSemantique(df, faq_questions, faq_reponses)
        self.marge = marge
        self.compteur = {"conversation": 0, "regles": 0, "faq": 0,
                         "produit": 0, "refus": 0}
        mots = set()
        for q in faq_questions:
            mots |= {m for m in normaliser(q).split() if len(m) >= 4}
        self.index_faq = construire_index(mots - MOTS_VIDES)

    # ── couches ───────────────────────────────────────────────────
    def _message_capacites(self):
        d = self.df
        return (f"Je renseigne sur le catalogue ({len(d)} produits, "
                f"{d['enseigne'].nunique()} enseignes, {d['categorie'].nunique()} rayons) "
                f"et sur le service : livraison, paiement, garantie, retours.\n\n"
                f"Essayez par exemple :\n"
                f"  • « combien de produits sont en promotion ? »\n"
                f"  • « le smartphone le moins cher »\n"
                f"  • « montre-moi des téléviseurs à moins de 1500 DT »\n"
                f"  • « quels sont vos délais de livraison ? »")

    def _touche_la_faq(self, t):
        return any(mot_connu(m, self.index_faq)
                   for m in t.split() if len(m) >= 4 and m not in MOTS_VIDES)

    def _conversation(self, t):
        salue = any(re.search(m, t) for m in SALUTATIONS)
        reste = _retirer(SALUTATIONS, t) if salue else t
        utiles = [m for m in reste.split() if len(m) >= 4 and m not in MOTS_VIDES]

        if salue and len(utiles) < 2:
            return f"Bonjour 👋\n\n{self._message_capacites()}", None
        if any(re.search(m, t) for m in CAPACITES) and len(utiles) < 6:
            return self._message_capacites(), None
        if any(re.search(m, t) for m in REMERCIEMENTS) and len(utiles) < 2:
            return "Avec plaisir. Autre chose ?", None
        if any(re.search(m, t) for m in ADIEUX) and len(utiles) < 2:
            return "Au revoir, et à bientôt.", None
        if any(re.search(m, t) for m in CA_VA) and len(utiles) < 2:
            return f"Très bien, merci.\n\n{self._message_capacites()}", None
        return None, reste

    def _refus_utile(self, question, proposer=True):
        """Un refus qui propose des pistes plutôt qu'un cul-de-sac."""
        if not proposer:
            return ("Je ne trouve pas de réponse adaptée — cette question sort de "
                    "mon périmètre.\n\n" + self._message_capacites())
        faq_top, prod_top = self.semantique.candidats(question, k=2)
        pistes = []
        if faq_top and faq_top[0][1] >= self.semantique.seuil_faq - self.marge:
            pistes.append(f"« {faq_top[0][0]} »")
        if prod_top and prod_top[0][1] >= self.semantique.seuil_produit - self.marge:
            pistes.append(f"« {prod_top[0][0]} »")
        if pistes:
            return ("Je ne suis pas certain d'avoir compris. Vouliez-vous dire :\n"
                    + "\n".join("  → " + p for p in pistes))
        return ("Je ne trouve pas de réponse adaptée.\n\n" + self._message_capacites())

    # ── le routeur ────────────────────────────────────────────────
    def repondre(self, question, contexte=None):
        """Retourne un dict complet : réponse, voie, score, produits, langue."""
        langue = detect_lang(question)
        t = normaliser(question)

        # 1. Conversation
        social, reste = self._conversation(t)
        if social:
            self.compteur["conversation"] += 1
            return self._sortie(social, "conversation", langue,
                                explication="Salutation reconnue — couche de politesse")
        if reste and reste != t:
            question, t = reste, reste

        # 2. Règles + pandas — une CERTITUDE passe devant une estimation
        reponse, verdict, donnees = self.regles.repondre_detaille(question)
        if verdict in ("reponse", "absent"):
            self.compteur["regles"] += 1
            expl = ("Calcul exact sur le catalogue (pandas)" if verdict == "reponse"
                    else "Article absent du catalogue — refus honnête")
            return self._sortie(reponse, "regles", langue, produits=donnees,
                                explication=expl)

        # 3. Garde-fou de vocabulaire
        dans = self.regles.dans_le_perimetre(t)
        touche = self._touche_la_faq(t)
        if not dans and not touche:
            self.compteur["refus"] += 1
            return self._sortie(self._refus_utile(question, proposer=False), "refus",
                                langue, explication="Hors du vocabulaire du domaine")

        # 4. Index FAQ
        r_faq, s_faq = self.semantique.chercher_faq(question)
        seuil = self.semantique.seuil_faq + (0 if touche else self.marge)
        if s_faq >= seuil:
            self.compteur["faq"] += 1
            return self._sortie(r_faq, "faq", langue, score=s_faq,
                                explication=f"Similarité FAQ {s_faq:.0%} ≥ seuil {seuil:.0%}")

        # 5. Index produits
        r_prod, s_prod, ligne = self.semantique.chercher_produit(question)
        seuil = self.semantique.seuil_produit + (0 if dans else self.marge)
        if s_prod >= seuil:
            self.compteur["produit"] += 1
            return self._sortie(r_prod, "produit", langue, score=s_prod,
                                produits=pd.DataFrame([ligne]),
                                explication=f"Similarité produit {s_prod:.0%} ≥ seuil {seuil:.0%}")

        # 6. Refus explicite
        self.compteur["refus"] += 1
        return self._sortie(self._refus_utile(question), "refus", langue,
                            explication="Aucun index au-dessus de son seuil")

    def _sortie(self, texte, voie, langue, score=None, produits=None, explication=""):
        cartes = []
        if produits is not None and len(produits) > 0:
            for _, r in produits.head(5).iterrows():
                cartes.append({
                    "titre": str(r["titre"]),
                    "prix": float(r["prix"]),
                    "categorie": str(r["categorie"]),
                    "enseigne": str(r["enseigne"]),
                    "promo": int(r.get("en_promotion", 0)) == 1,
                    "remise": float(r.get("taux_remise_pct", 0) or 0),
                })
        return {
            "reponse": texte,
            "voie": voie,
            "score": round(score, 3) if score is not None else None,
            "langue": langue,
            "explication": explication,
            "produits": cartes,
        }


LIBELLES_VOIE = {
    "conversation": "Conversation",
    "regles": "Règles + pandas",
    "faq": "Index FAQ",
    "produit": "Index produits",
    "refus": "Refus explicite",
}
