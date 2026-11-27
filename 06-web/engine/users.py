"""
Comptes utilisateurs — deux rôles, deux espaces.

  ADMIN   → back-office : dashboard Power BI, évaluation des méthodes, catalogue
  CLIENT  → boutique : produits, recommandations personnalisées, chatbot

Les comptes clients sont dérivés de dimclients.csv quand il est présent.
Convention demandée : mot de passe = prénom en minuscules + « 123 ».
"""
import os
import re
import csv
import unicodedata
from datetime import datetime

import pandas as pd
from werkzeug.security import generate_password_hash, check_password_hash

from . import data_loader as dl
from . import db

VILLES = ["Paris", "Lyon", "Marseille", "Toulouse", "Nice", "Nantes",
          "Lille", "Bordeaux"]
GENRES = [("F", "Femme"), ("H", "Homme")]

# ══════════════════════════════════════════════════════════════════
#  Où écrire un nouveau client
# ══════════════════════════════════════════════════════════════════
# La chaîne du projet est :
#
#     CSV source  ──Talend──▶  sa_pfe  ──Talend──▶  dw_pfe
#
# Une inscription entre donc par le CSV source, en amont de tout. Écrire
# directement dans saclients ou dimclients court-circuiterait l'ETL : la ligne
# existerait en aval sans exister en amont, et la prochaine alimentation
# l'écraserait. Le site respecte le sens de la chaîne et le dit à l'écran.
#
# Chemin surchargeable :  set TALEND_CLIENTS_CSV=C:\...\cletntalendclient.csv
CSV_SOURCE_CLIENTS = os.environ.get(
    "TALEND_CLIENTS_CSV",
    os.path.join(dl.DOSSIER, "source_clients.csv"))

# Colonnes écrites si le fichier source n'existe pas encore. Si le fichier
# existe, c'est SON en-tête qui fait foi : le job Talend a été mappé dessus.
COLONNES_SOURCE = ["ID_Client", "Nom_Client", "Email", "Genre", "Ville",
                   "Pays", "Age", "Date_Inscription"]

# Formats de date reconnus dans un fichier source, du plus précis au plus court.
FORMATS_DATE = [
    ("%Y-%m-%d %H:%M:%S", r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$"),
    ("%Y-%m-%d",          r"^\d{4}-\d{2}-\d{2}$"),
    ("%d/%m/%Y %H:%M:%S", r"^\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}$"),
    ("%d/%m/%Y",          r"^\d{2}/\d{2}/\d{4}$"),
    ("%m/%d/%Y",          r"^\d{2}/\d{2}/\d{4}$"),
    ("%d-%m-%Y",          r"^\d{2}-\d{2}-\d{4}$"),
    ("%Y/%m/%d",          r"^\d{4}/\d{2}/\d{2}$"),
]


def _lire_source():
    """Le fichier source tel quel, ou None."""
    if not os.path.exists(CSV_SOURCE_CLIENTS):
        return None
    try:
        return pd.read_csv(CSV_SOURCE_CLIENTS, sep=None, engine="python",
                           dtype=str, keep_default_na=False)
    except Exception:
        return None


def _format_date_du_fichier(df, colonne):
    """Déduit le format de date employé dans une colonne existante.

    Un fichier alimenté par Talend a un schéma figé : le `tFileInputDelimited`
    déclare un pattern précis, et une ligne écrite dans un autre format fait
    échouer le parsing — la date devient nulle, MySQL reçoit
    « 0000-00-00 00:00:00 » et rejette l'insertion. On recopie donc le format
    déjà présent au lieu d'en imposer un.
    """
    if df is None or colonne not in df.columns:
        return None
    for v in df[colonne].astype(str):
        v = v.strip()
        if not v:
            continue
        for fmt, motif in FORMATS_DATE:
            if re.match(motif, v):
                try:
                    datetime.strptime(v, fmt)
                    return fmt
                except ValueError:
                    continue
    return None


def _code_genre(df, feminin):
    """Reprend un code de genre DÉJÀ présent dans le fichier.

    La colonne Genre du projet contient six encodages (F, M, Homme, Femme,
    0, 1) mais jamais « H ». Écrire une valeur absente du vocabulaire fait
    dérailler le mapping du tMap.
    """
    candidats_f = ["F", "Femme", "1"]
    candidats_m = ["M", "Homme", "0"]
    voulus = candidats_f if feminin else candidats_m

    if df is not None and "Genre" in df.columns:
        presents = set(df["Genre"].astype(str).str.strip())
        for c in voulus:
            if c in presents:
                return c
    return voulus[0]

# Prénoms utilisés quand dimclients.csv est absent : le site doit rester
# démontrable sans les fichiers de l'entrepôt.
PRENOMS_DEMO = [
    ("Amine", "Ben Salah"), ("Sarra", "Trabelsi"), ("Youssef", "Gharbi"),
    ("Nadia", "Bouzid"), ("Karim", "Mansouri"), ("Ines", "Chaabane"),
    ("Mehdi", "Jelassi"), ("Rania", "Belhadj"), ("Sami", "Ferchichi"),
    ("Leila", "Nasri"), ("Wassim", "Khelifi"), ("Emna", "Bouaziz"),
    ("Anis", "Zouari"), ("Dorra", "Hamdi"), ("Bilel", "Sassi"),
    ("Salma", "Ayari"), ("Hatem", "Ouertani"), ("Nour", "Rekik"),
    ("Firas", "Mejri"), ("Asma", "Kacem"), ("Zied", "Guesmi"),
    ("Maha", "Sboui"), ("Oussama", "Dridi"), ("Ihsen", "Baccouche"),
]


def _slug(t):
    t = unicodedata.normalize("NFKD", str(t))
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "", t)


def sans_accent(email):
    """Version ASCII d'une adresse. 136 e-mails de l'entrepôt sont accentués
    (« océane.navarro@gmail.com ») alors que le mot de passe dérivé ne l'est
    pas (« oceane123 »). Les deux formes sont acceptées à la connexion : le
    retrait des accents ne crée aucune collision sur ce jeu de données."""
    e = unicodedata.normalize("NFKD", str(email).strip().lower())
    return "".join(c for c in e if not unicodedata.combining(c))


def _col(df, mots):
    for m in mots:
        for c in df.columns:
            if m.lower() in c.lower():
                return c
    return None


def construire_comptes(clients_ids=None, dim_clients=None):
    """Retourne (dict de comptes, annuaire).

    UN COMPTE PAR CLIENT DE L'ENTREPÔT, sans exception. Les e-mails viennent de
    dimclients, le mot de passe suit la convention prénom + « 123 ».

    Les clients sans historique d'achat en ont un aussi : leur exclure l'accès
    reviendrait à décider qu'un client n'existe que s'il a déjà acheté. Ils
    reçoivent simplement des recommandations de démarrage à froid — ce qui est
    le comportement correct, et une démonstration utile en soi.

    `clients_ids` ne filtre plus : il sert à marquer qui a un historique.
    """
    comptes = {
        "admin@pfe.tn": {"password": "admin123", "name": "Administrateur",
                         "role": "admin", "avatar": "A", "client_id": None},
        "jury@pfe.tn": {"password": "jury123", "name": "Membre du jury",
                        "role": "admin", "avatar": "J", "client_id": None},
    }
    annuaire = []
    avec_historique = set(clients_ids or [])

    dim = dim_clients
    if dim is None:
        dim, _ = dl._lire("dimclients", (".csv",))

    lignes = []
    if dim is not None:
        c_nom = _col(dim, ["Nom_Client", "Nom_Complet", "Nom", "Name"])
        c_pre = _col(dim, ["Prenom", "Prénom", "First"])
        c_id = _col(dim, ["ID_Client", "Client_ID"]) or _col(dim, ["idpk", "id_pk"])
        c_mail = _col(dim, ["Email", "Mail", "Courriel"])
        c_ville = _col(dim, ["Ville", "City"])
        c_age = _col(dim, ["Age"])
        c_genre = _col(dim, ["genrehf", "Genre"])

        for _, r in dim.iterrows():
            cid = r[c_id] if c_id else None
            try:
                cid = int(cid)
            except (TypeError, ValueError):
                continue
            if c_pre and pd.notna(r.get(c_pre)):
                prenom = str(r[c_pre]).strip()
                nom = str(r[c_nom]).strip() if c_nom else ""
            elif c_nom and pd.notna(r.get(c_nom)):
                parts = str(r[c_nom]).strip().split()
                prenom = parts[0] if parts else f"Client{cid}"
                nom = " ".join(parts[1:]) if len(parts) > 1 else ""
            else:
                prenom, nom = f"Client{cid}", ""

            lignes.append({
                "cid": cid, "prenom": prenom, "nom": nom,
                "mail": (str(r[c_mail]).strip().lower()
                         if c_mail and pd.notna(r.get(c_mail)) else None),
                "ville": str(r[c_ville]) if c_ville and pd.notna(r.get(c_ville)) else None,
                "age": int(r[c_age]) if c_age and pd.notna(r.get(c_age)) else None,
                "genre": str(r[c_genre]) if c_genre and pd.notna(r.get(c_genre)) else None,
            })
        n_hist = sum(1 for L in lignes if L["cid"] in avec_historique)
        dl.SOURCES["clients"] = {
            "reel": True,
            "fichier": dl.ORIGINES.get("dimclients", "dimclients.csv"),
            "note": (f"{len(lignes)} comptes · {n_hist} avec historique · "
                     f"{len(lignes) - n_hist} en démarrage à froid")}
    else:
        ids = (list(avec_historique)[:len(PRENOMS_DEMO)]
               or list(range(1, len(PRENOMS_DEMO) + 1)))
        for i, cid in enumerate(ids):
            prenom, nom = PRENOMS_DEMO[i % len(PRENOMS_DEMO)]
            lignes.append({"cid": cid, "prenom": prenom, "nom": nom,
                           "mail": None, "ville": None, "age": None, "genre": None})
        dl.SOURCES["clients"] = {"reel": False, "fichier": None,
                                 "note": f"{len(lignes)} comptes de démonstration"}

    vus = set()
    for L in lignes:
        if L["cid"] in vus:
            continue
        vus.add(L["cid"])
        sp, sn = _slug(L["prenom"]), _slug(L["nom"])
        base = f"{sp}.{sn}" if sn else sp
        email = L["mail"] or f"{base}@client.tn"
        n = 2
        while email in comptes:                       # homonymes
            email = f"{base}{n}@client.tn"
            n += 1

        mdp = f"{sp}123"
        fiche = {
            "password": mdp, "name": f"{L['prenom']} {L['nom']}".strip(),
            "role": "client", "avatar": L["prenom"][0].upper(),
            "client_id": L["cid"], "ville": L["ville"], "age": L["age"],
        }
        comptes[email] = fiche
        alias = sans_accent(email)
        if alias != email and alias not in comptes:
            comptes[alias] = fiche          # même compte, saisie plus simple
        annuaire.append({"email": email, "mdp": mdp,
                         "nom": f"{L['prenom']} {L['nom']}".strip(),
                         "client_id": L["cid"], "ville": L["ville"],
                         "age": L["age"], "genre": L["genre"],
                         "alias": alias if alias != email else None,
                         "historique": L["cid"] in avec_historique})

    return comptes, annuaire


# ══════════════════════════════════════════════════════════════════
#  Inscription d'un nouveau client
# ══════════════════════════════════════════════════════════════════
FICHIER_COMPTES = os.path.join(dl.DOSSIER, "webusers.csv")


def _comptes_csv():
    """Comptes créés hors ligne, quand la base n'est pas joignable."""
    if not os.path.exists(FICHIER_COMPTES):
        return pd.DataFrame(columns=["ID_Client", "Email", "MotDePasse",
                                     "Role", "Date_Creation"])
    try:
        return pd.read_csv(FICHIER_COMPTES)
    except Exception:
        return pd.DataFrame(columns=["ID_Client", "Email", "MotDePasse",
                                     "Role", "Date_Creation"])


def comptes_enregistres():
    """Les comptes issus d'une inscription, quel que soit le support."""
    depuis_base = db.lire_comptes()
    if depuis_base is not None and len(depuis_base):
        return depuis_base
    return _comptes_csv()


def verifier_mot_de_passe(email, saisi, comptes):
    """Vérifie le mot de passe, en tolérant la forme accentuée ou non."""
    """Deux familles de comptes cohabitent, avec deux vérifications.

    Les clients importés de l'entrepôt n'ont pas de mot de passe stocké : le
    leur est DÉRIVÉ (prénom + 123) et comparé en clair — c'est une commodité
    de démonstration, pas un mécanisme d'authentification.

    Les clients inscrits via le formulaire ont un mot de passe HACHÉ, jamais
    stocké en clair et jamais affiché nulle part.
    """
    variantes = {email, sans_accent(email)}

    inscrits = comptes_enregistres()
    if len(inscrits):
        colonne = inscrits["Email"].astype(str).str.lower()
        ligne = inscrits[colonne.isin(variantes)
                         | colonne.map(sans_accent).isin(variantes)]
        if len(ligne):
            return check_password_hash(str(ligne.iloc[0]["MotDePasse"]), saisi)

    for v in variantes:
        u = comptes.get(v)
        if u and u["password"] == saisi:
            return True
    return False


def resoudre(email, comptes):
    """Retrouve la fiche d'un compte quelle que soit la forme de l'adresse."""
    for v in (email, sans_accent(email)):
        if v in comptes:
            return v, comptes[v]
    return email, None


def _prochains_ids_csv():
    dim, _ = dl._lire("dimclients", (".csv",))
    if dim is None:
        return 1, 1
    idpk = int(pd.to_numeric(dim["idpk"], errors="coerce").max() or 0) + 1
    cid = int(pd.to_numeric(dim["ID_Client"], errors="coerce").max() or 0) + 1
    return idpk, cid


def _email_existe_csv(email):
    dim, _ = dl._lire("dimclients", (".csv",))
    if dim is not None and "Email" in dim.columns:
        if (dim["Email"].astype(str).str.lower() == email).any():
            return True
    # Le fichier source contient les inscrits pas encore alimentés : sans ce
    # contrôle, deux personnes pourraient réserver la même adresse entre deux
    # exécutions du job Talend.
    if os.path.exists(CSV_SOURCE_CLIENTS):
        try:
            src = pd.read_csv(CSV_SOURCE_CLIENTS, sep=None, engine="python")
            c = _col(src, ["Email", "Mail"])
            if c and (src[c].astype(str).str.lower() == email).any():
                return True
        except Exception:
            pass
    c = _comptes_csv()
    return bool(len(c) and (c["Email"].astype(str).str.lower() == email).any())


def email_deja_pris(email, comptes):
    email = email.strip().lower()
    if email in comptes:
        return True
    if db.ETAT["connecte"] or db.ETAT_SA["connecte"]:
        if db.email_existe(email):
            return True
    return _email_existe_csv(email)


def valider_inscription(f):
    """Contrôles de saisie. Retourne une liste d'erreurs (vide si tout va bien)."""
    err = []
    if len(f.get("prenom", "").strip()) < 2:
        err.append("Le prénom doit contenir au moins 2 caractères.")
    if len(f.get("nom", "").strip()) < 2:
        err.append("Le nom doit contenir au moins 2 caractères.")
    email = f.get("email", "").strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", email):
        err.append("L'adresse e-mail n'est pas valide.")
    mdp = f.get("motdepasse", "")
    if len(mdp) < 6:
        err.append("Le mot de passe doit faire au moins 6 caractères.")
    if mdp != f.get("confirmation", ""):
        err.append("Les deux mots de passe ne correspondent pas.")
    try:
        age = int(f.get("age", 0))
        if not 16 <= age <= 100:
            err.append("L'âge doit être compris entre 16 et 100 ans.")
    except (TypeError, ValueError):
        err.append("L'âge doit être un nombre.")
    if f.get("ville") not in VILLES:
        err.append("Choisissez une ville dans la liste.")
    if f.get("genre") not in ("F", "H"):
        err.append("Choisissez un genre.")
    return err


def inscrire(f):
    """Crée le client. Retourne (succès, message, dict de session).

    L'écriture va dans dimclients (la dimension) ET dans webusers (les
    identifiants). Deux tables, deux responsabilités : la dimension se
    recharge à chaque ETL, les comptes doivent y survivre.
    """
    email = f["email"].strip().lower()
    prenom, nom = f["prenom"].strip().title(), f["nom"].strip().title()
    age = int(f["age"])
    genre = f["genre"]
    maintenant = datetime.now()
    naissance = maintenant.replace(year=maintenant.year - age)

    idpk, cid = db.prochains_identifiants()
    if idpk is None:
        idpk, cid = _prochains_ids_csv()
    cid = max(cid, _prochain_id_source())

    ligne = {
        "idpk": idpk,
        "ID_Client": cid,
        "Nom_Client": f"{prenom} {nom}"[:25],
        "Email": email,
        "Genre": genre,                       # remplacé par le code du fichier
        "Ville": f["ville"],
        "Pays": "France",
        "Age": age,
        "Date_Inscription": maintenant.strftime("%Y-%m-%d %H:%M:%S"),
        "Date_Naissance_Format": naissance.strftime("%Y-%m-%d %H:%M:%S"),
        "Duplicate_Nom_Email": "FALSE",
        "genrehf": genre,
        "_feminin": genre == "F",
        "_naissance": naissance,
    }
    hash_mdp = generate_password_hash(f["motdepasse"])

    # 1. Le CSV source — l'entrée de la chaîne ETL
    ok_src, msg_src, detail = ecrire_source_talend(ligne, maintenant)
    if not ok_src:
        return False, f"écriture du fichier source impossible ({msg_src})", None
    ligne = {k: v for k, v in ligne.items() if not k.startswith("_")}

    # 2. Les identifiants — pour que le client puisse se connecter tout de suite
    ok_cpt, msg_cpt = _ecrire_compte(ligne, email, hash_mdp)
    if not ok_cpt:
        return False, f"compte non enregistré ({msg_cpt})", None

    return True, f"ajouté à {msg_src} · identifiants dans {msg_cpt}", {
        "email": email, "name": f"{prenom} {nom}", "role": "client",
        "avatar": prenom[0].upper(), "client_id": cid,
    }


def _prochain_id_source():
    """Plus grand ID_Client déjà présent dans le fichier source."""
    if not os.path.exists(CSV_SOURCE_CLIENTS):
        return 0
    try:
        df = pd.read_csv(CSV_SOURCE_CLIENTS, sep=None, engine="python")
        col = _col(df, ["ID_Client", "Client_ID"])
        if col is None:
            return 0
        return int(pd.to_numeric(df[col], errors="coerce").max() or 0) + 1
    except Exception:
        return 0


def etat_source():
    """Décrit le fichier source, et signale les lignes que Talend rejetterait."""
    chemin = CSV_SOURCE_CLIENTS
    if not os.path.exists(chemin):
        return {"chemin": chemin, "existe": False, "lignes": 0, "invalides": [],
                "note": "sera créé à la première inscription"}

    df = _lire_source()
    if df is None:
        return {"chemin": chemin, "existe": True, "lignes": 0, "invalides": [],
                "note": "fichier illisible"}

    invalides = []
    for col in df.columns:
        if "date" not in col.lower():
            continue
        fmt = _format_date_du_fichier(df, col)
        if not fmt:
            continue
        for i, v in enumerate(df[col].astype(str)):
            v = v.strip()
            if not v:
                continue
            try:
                datetime.strptime(v, fmt)
            except ValueError:
                invalides.append({"ligne": i + 2, "colonne": col, "valeur": v,
                                  "attendu": fmt})

    if "Genre" in df.columns:
        connus = {"F", "M", "Homme", "Femme", "0", "1"}
        for i, v in enumerate(df["Genre"].astype(str)):
            v = v.strip()
            if v and v not in connus:
                invalides.append({"ligne": i + 2, "colonne": "Genre",
                                  "valeur": v, "attendu": " / ".join(sorted(connus))})

    note = f"{len(df)} ligne(s)"
    if invalides:
        note += f" · ⚠ {len(invalides)} valeur(s) que Talend rejetterait"
    return {"chemin": chemin, "existe": True, "lignes": len(df),
            "invalides": invalides[:10], "note": note}


def ecrire_source_talend(ligne, moment):
    """Ajoute le client au CSV que lit le job Talend.

    La ligne écrite imite les lignes déjà présentes : mêmes colonnes, même
    ordre, même format de date, mêmes codes de genre. Un fichier hétérogène
    fait échouer le `tFileInputDelimited`, et le job s'arrête au milieu — la
    table cible se retrouve alors partiellement alimentée.
    """
    chemin = CSV_SOURCE_CLIENTS
    dossier = os.path.dirname(chemin)
    if dossier and not os.path.isdir(dossier):
        return False, f"dossier introuvable : {dossier}", None

    try:
        existant = _lire_source()
        if existant is not None and len(existant.columns):
            entetes = list(existant.columns)
        else:
            entetes = list(COLONNES_SOURCE)
            with open(chemin, "w", newline="", encoding="utf-8") as fp:
                csv.writer(fp).writerow(entetes)
            existant = None

        # Adaptation aux conventions du fichier
        ligne = dict(ligne)
        ligne["Genre"] = _code_genre(existant, ligne.get("_feminin", True))
        ligne.pop("_feminin", None)

        for col in entetes:
            if "date" not in col.lower():
                continue
            fmt = _format_date_du_fichier(existant, col) or "%Y-%m-%d %H:%M:%S"
            base = moment if "inscription" in col.lower() else ligne.get("_naissance", moment)
            ligne[col] = base.strftime(fmt)
        ligne.pop("_naissance", None)

        with open(chemin, "a", newline="", encoding="utf-8") as fp:
            csv.writer(fp).writerow([ligne.get(c, "") for c in entetes])

        detail = {"colonnes": len(entetes), "genre": ligne.get("Genre"),
                  "date": ligne.get("Date_Inscription", "—")}
        return True, os.path.basename(chemin), detail
    except Exception as e:
        return False, str(e)[:120], None


def _ecrire_compte(ligne, email, hash_mdp):
    """Les identifiants, dans webusers — jamais dans une dimension."""
    if db.ETAT["connecte"] or db.ETAT_SA["connecte"]:
        ok, msg = db.inserer_compte(ligne["ID_Client"], email, hash_mdp,
                                    ligne["Nom_Client"],
                                    ligne["Date_Inscription"])
        if ok:
            return True, msg
        # la base a refusé : on retombe sur le fichier plutôt que de perdre
        # le compte, et on le signale
        print(f"  ⚠ webusers en base : {msg} — repli fichier")

    try:
        neuf = not os.path.exists(FICHIER_COMPTES)
        with open(FICHIER_COMPTES, "a", newline="", encoding="utf-8") as fp:
            w = csv.writer(fp)
            if neuf:
                w.writerow(["ID_Client", "Nom", "Email", "MotDePasse", "Role",
                            "Date_Creation"])
            w.writerow([ligne["ID_Client"], ligne["Nom_Client"], email,
                        hash_mdp, "client", ligne["Date_Inscription"]])
        return True, "webusers.csv"
    except Exception as e:
        return False, str(e)[:120]


def reparer_source():
    """Remet le fichier source dans un format que Talend sait lire.

    Une ligne mal formatée suffit à interrompre le job en cours de route : la
    table cible se retrouve alimentée à moitié, sans que rien ne le signale
    ailleurs que dans la console. Cette fonction reformate ce qui est
    récupérable et laisse une sauvegarde.

    Retourne (nombre de corrections, liste des corrections, chemin sauvegarde).
    """
    import shutil

    df = _lire_source()
    if df is None or not len(df):
        return 0, [], None

    corrections = []

    # ── Dates : on aligne tout sur le format majoritaire ─────────
    for col in df.columns:
        if "date" not in col.lower():
            continue
        # Le format de référence est celui qui parse le plus de valeurs
        scores = {}
        for fmt, motif in FORMATS_DATE:
            n = 0
            for v in df[col].astype(str):
                v = v.strip()
                if v and re.match(motif, v):
                    try:
                        datetime.strptime(v, fmt)
                        n += 1
                    except ValueError:
                        pass
            if n:
                scores[fmt] = n
        if not scores:
            continue
        reference = max(scores, key=scores.get)

        nouvelles = []
        for i, v in enumerate(df[col].astype(str)):
            v = v.strip()
            if not v:
                nouvelles.append(v)
                continue
            try:
                datetime.strptime(v, reference)
                nouvelles.append(v)
                continue
            except ValueError:
                pass
            # Valeur lisible dans un autre format : on la reformate
            converti = None
            for fmt, _ in FORMATS_DATE:
                try:
                    converti = datetime.strptime(v, fmt).strftime(reference)
                    break
                except ValueError:
                    continue
            if converti:
                corrections.append({"ligne": i + 2, "colonne": col,
                                    "avant": v, "apres": converti})
                nouvelles.append(converti)
            else:
                corrections.append({"ligne": i + 2, "colonne": col,
                                    "avant": v, "apres": "(illisible, vidé)"})
                nouvelles.append("")
        df[col] = nouvelles

    # ── Genre : on remplace les codes inconnus ───────────────────
    if "Genre" in df.columns:
        connus = {"F", "M", "Homme", "Femme", "0", "1"}
        masculin = _code_genre(df, feminin=False)
        feminin = _code_genre(df, feminin=True)
        nouvelles = []
        for i, v in enumerate(df["Genre"].astype(str)):
            v = v.strip()
            if v in connus or not v:
                nouvelles.append(v)
                continue
            # « H » est le cas typique : masculin écrit hors vocabulaire
            remplacant = masculin if v.upper() in ("H", "HOMME", "M") else feminin
            corrections.append({"ligne": i + 2, "colonne": "Genre",
                                "avant": v, "apres": remplacant})
            nouvelles.append(remplacant)
        df["Genre"] = nouvelles

    if not corrections:
        return 0, [], None

    sauvegarde = CSV_SOURCE_CLIENTS + ".avant-reparation"
    shutil.copy2(CSV_SOURCE_CLIENTS, sauvegarde)
    df.to_csv(CSV_SOURCE_CLIENTS, index=False)
    return len(corrections), corrections, sauvegarde
