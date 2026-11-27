"""
Accès aux deux bases MariaDB du projet — avec repli automatique sur les CSV.

L'architecture décisionnelle a deux couches, et le site les distingue :

    sa_pfe   STAGING AREA    données opérationnelles (saclients, …)
    dw_pfe   DATA WAREHOUSE  dimensions et faits (dimclients, facttab, …)

Le sens de circulation est SA → ETL → DW. C'est pourquoi une inscription écrit
d'abord dans la staging area : un nouveau client est un événement opérationnel,
pas un fait analytique. La propagation vers l'entrepôt est ensuite explicite —
le site simule l'étape ETL et le dit.

Trois modes possibles, affichés dans l'interface :

    SA + DW    les deux bases répondent — inscription complète
    DW seul    la staging area est absente — écriture directe en dimension
    CSV        aucune base — repli hors ligne sur data/

Configuration par variables d'environnement (valeurs XAMPP par défaut) :

    DB_HOST=localhost  DB_PORT=3306  DB_USER=root  DB_PASSWORD=
    DB_NAME=dw_pfe     DB_SA_NAME=sa_pfe
"""
import os
import pandas as pd

_BASE = {
    "host": os.environ.get("DB_HOST", "localhost"),
    "port": int(os.environ.get("DB_PORT", 3306)),
    "user": os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASSWORD", ""),
    "charset": "utf8mb4",
}

CONFIG = dict(_BASE, database=os.environ.get("DB_NAME", "dw_pfe"))
CONFIG_SA = dict(_BASE, database=os.environ.get("DB_SA_NAME", "sa_pfe"))

ETAT = {"connecte": False, "message": "non testé", "moteur": None,
        "base": CONFIG["database"], "tables": []}
ETAT_SA = {"connecte": False, "message": "non testé", "moteur": None,
           "base": CONFIG_SA["database"], "tables": []}

# Correspondance staging → entrepôt. Les noms diffèrent d'une couche à l'autre
# (saclients / dimclients) : c'est la convention de nommage du projet, pas une
# incohérence, et elle rend le sens de circulation lisible.
CORRESPONDANCE = {
    "dimclients": "saclients",
    "dimproduits": "saproduits",
    "dimventes": "saventes",
    "dimmag": "samag",
}

try:
    import pymysql
    from pymysql.cursors import DictCursor
    PILOTE = True
except ImportError:
    PILOTE = False


def connexion(config=None):
    """Ouvre une connexion, ou lève une exception."""
    if not PILOTE:
        raise RuntimeError("PyMySQL n'est pas installé")
    return pymysql.connect(cursorclass=DictCursor, autocommit=True,
                           **(config or CONFIG))


def _tester(config, etat, libelle):
    if not PILOTE:
        etat.update(connecte=False,
                    message="PyMySQL absent — pip install PyMySQL")
        return False
    try:
        cx = connexion(config)
        with cx.cursor() as cur:
            cur.execute("SELECT VERSION() AS v")
            v = cur.fetchone()["v"]
            cur.execute("SHOW TABLES")
            tables = [list(r.values())[0] for r in cur.fetchall()]
        cx.close()
        etat.update(connecte=True, moteur=v, tables=tables,
                    message=f"MariaDB {v} · {len(tables)} tables · "
                            f"{config['database']}@{config['host']}")
        return True
    except Exception as e:
        court = str(e).split("\n")[0][:110]
        etat.update(connecte=False, tables=[],
                    message=f"{libelle} injoignable ({court})")
        return False


def tester():
    """Entrepôt dw_pfe."""
    return _tester(CONFIG, ETAT, "Entrepôt")


def tester_sa():
    """Staging area sa_pfe."""
    return _tester(CONFIG_SA, ETAT_SA, "Staging area")


def mode():
    """Libellé du mode de fonctionnement, pour l'interface."""
    if ETAT["connecte"] and ETAT_SA["connecte"]:
        return "SA + DW"
    if ETAT["connecte"]:
        return "DW seul"
    if ETAT_SA["connecte"]:
        return "SA seule"
    return "CSV"


def _nettoyer(df):
    """Ramène les types MySQL vers ce que pandas sait manipuler.

    Deux pièges qui vident silencieusement une colonne :

      • PyMySQL peut renvoyer des VARCHAR en `bytes` selon le jeu de caractères.
        « 1164,02 » devient alors b'1164,02', et to_numeric renvoie NaN —
        toutes les lignes sont ensuite écartées, sans erreur visible.
      • Les colonnes DECIMAL arrivent en `decimal.Decimal`, que pandas garde
        en `object` : les comparaisons et les moyennes échouent.
    """
    import decimal
    for c in df.columns:
        if df[c].dtype != object:
            continue
        df[c] = df[c].map(
            lambda v: v.decode("utf-8", "replace") if isinstance(v, (bytes, bytearray))
            else (float(v) if isinstance(v, decimal.Decimal) else v))
    return df


def _lire(config, etat, nom):
    """Lit une table. Ne l'interroge que si elle existe : demander une table
    absente produirait une erreur SQL bruyante pour un cas parfaitement normal
    (reco_top5 et feedbacks sont des artefacts de notebook, pas des tables)."""
    if not etat["connecte"] or nom not in etat["tables"]:
        return None
    try:
        cx = connexion(config)
        with cx.cursor() as cur:
            cur.execute(f"SELECT * FROM `{nom}`")
            lignes = cur.fetchall()
        cx.close()
        if not lignes:
            return None
        return _nettoyer(pd.DataFrame(lignes))
    except Exception as e:
        print(f"  ⚠ lecture {nom} : {str(e)[:90]}")
        return None


def lire_table(nom):
    """Lit une table de l'entrepôt, avec repli sur la staging area.

    L'entrepôt fait autorité : c'est lui qui porte les colonnes dérivées et les
    clés techniques dont dépendent les jointures. La SA ne sert que si la table
    manque côté DW.
    """
    df = _lire(CONFIG, ETAT, nom)
    if df is not None and len(df):
        return df
    equivalent = CORRESPONDANCE.get(nom)
    if equivalent and ETAT_SA["connecte"]:
        return _lire(CONFIG_SA, ETAT_SA, equivalent)
    return None


def lire_table_sa(nom):
    """Lit une table de la staging area, par son nom SA."""
    return _lire(CONFIG_SA, ETAT_SA, nom)


def comparer_couches():
    """Compte les lignes de part et d'autre de l'ETL.

    Un écart entre SA et DW n'est pas forcément une anomalie — l'ETL filtre,
    déduplique, agrège. Mais un écart NON EXPLIQUÉ en est une, et on ne peut
    le voir qu'en comparant les deux couches.
    """
    if not (ETAT["connecte"] and ETAT_SA["connecte"]):
        return []
    lignes = []
    for dw, sa in CORRESPONDANCE.items():
        if dw not in ETAT["tables"] or sa not in ETAT_SA["tables"]:
            continue
        try:
            cx = connexion(CONFIG)
            with cx.cursor() as cur:
                cur.execute(f"SELECT COUNT(*) AS n FROM `{dw}`")
                n_dw = cur.fetchone()["n"]
            cx.close()
            cx = connexion(CONFIG_SA)
            with cx.cursor() as cur:
                cur.execute(f"SELECT COUNT(*) AS n FROM `{sa}`")
                n_sa = cur.fetchone()["n"]
            cx.close()
            lignes.append({"sa": sa, "dw": dw, "n_sa": n_sa, "n_dw": n_dw,
                           "ecart": n_dw - n_sa})
        except Exception:
            continue
    return lignes


# ══════════════════════════════════════════════════════════════════
#  Table d'authentification — SÉPARÉE des dimensions
# ══════════════════════════════════════════════════════════════════
# dimclients est une dimension d'entrepôt : elle décrit des faits métier et
# se recharge à chaque alimentation ETL. Y écrire un mot de passe reviendrait
# à mélanger deux responsabilités et à perdre les comptes au prochain
# rechargement. Les identifiants vivent donc dans leur propre table.

SQL_WEBUSERS = """
CREATE TABLE IF NOT EXISTS `webusers` (
  `id`            INT AUTO_INCREMENT PRIMARY KEY,
  `ID_Client`     INT NOT NULL,
  `Nom`           VARCHAR(60) NULL,
  `Email`         VARCHAR(120) NOT NULL UNIQUE,
  `MotDePasse`    VARCHAR(255) NOT NULL,
  `Role`          VARCHAR(12) NOT NULL DEFAULT 'client',
  `Date_Creation` DATETIME NOT NULL,
  INDEX `idx_client` (`ID_Client`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci
"""


def rafraichir_tables():
    """Recharge la liste des tables après une création."""
    for cfg, etat in ((CONFIG, ETAT), (CONFIG_SA, ETAT_SA)):
        if not etat["connecte"]:
            continue
        try:
            cx = connexion(cfg)
            with cx.cursor() as cur:
                cur.execute("SHOW TABLES")
                etat["tables"] = [list(r.values())[0] for r in cur.fetchall()]
            cx.close()
        except Exception:
            pass


def preparer_comptes():
    """Crée la table webusers si elle n'existe pas.

    Elle est posée dans l'entrepôt (ou à défaut dans la SA) : peu importe la
    couche, l'essentiel est qu'elle soit SÉPARÉE des dimensions.
    """
    cible = CONFIG if ETAT["connecte"] else (CONFIG_SA if ETAT_SA["connecte"] else None)
    if cible is None:
        return False
    try:
        cx = connexion(cible)
        with cx.cursor() as cur:
            cur.execute(SQL_WEBUSERS)
        cx.close()
        rafraichir_tables()
        return True
    except Exception as e:
        print(f"  ⚠ création webusers : {str(e)[:90]}")
        return False


def lire_comptes():
    """Comptes web enregistrés via l'inscription."""
    cible = CONFIG if ETAT["connecte"] else (CONFIG_SA if ETAT_SA["connecte"] else None)
    if cible is None:
        return None
    try:
        cx = connexion(cible)
        with cx.cursor() as cur:
            cur.execute("SELECT * FROM `webusers`")
            lignes = cur.fetchall()
        cx.close()
        return _nettoyer(pd.DataFrame(lignes)) if lignes else None
    except Exception:
        return None


def prochains_identifiants():
    """(idpk, ID_Client) libres, en tenant compte des DEUX couches.

    Prendre le maximum d'une seule table exposerait à une collision : si la SA
    contient déjà un identifiant que le DW n'a pas encore reçu, réutiliser ce
    numéro casserait la prochaine alimentation.
    """
    idpk = cid = 0
    for cfg, etat, table in ((CONFIG, ETAT, "dimclients"),
                             (CONFIG_SA, ETAT_SA, "saclients")):
        if not etat["connecte"]:
            continue
        try:
            cx = connexion(cfg)
            with cx.cursor() as cur:
                cur.execute(f"SELECT COALESCE(MAX(idpk),0) AS a, "
                            f"COALESCE(MAX(ID_Client),0) AS b FROM `{table}`")
                r = cur.fetchone()
            cx.close()
            idpk = max(idpk, int(r["a"]))
            cid = max(cid, int(r["b"]))
        except Exception:
            continue
    if idpk == 0 and cid == 0:
        return None, None
    return idpk + 1, cid + 1


def email_existe(email):
    """Cherche l'adresse dans les deux couches et dans les comptes web."""
    for cfg, etat, tables in ((CONFIG, ETAT, ("dimclients", "webusers")),
                              (CONFIG_SA, ETAT_SA, ("saclients",))):
        if not etat["connecte"]:
            continue
        try:
            cx = connexion(cfg)
            with cx.cursor() as cur:
                for t in tables:
                    if t not in etat["tables"]:
                        continue
                    cur.execute(f"SELECT 1 FROM `{t}` WHERE Email=%s LIMIT 1",
                                (email,))
                    if cur.fetchone():
                        cx.close()
                        return True
            cx.close()
        except Exception:
            continue
    return False


def inserer_compte(id_client, email, hash_mdp, nom, date_creation):
    """Enregistre seulement les identifiants.

    La ligne de dimension n'est PAS écrite ici : elle arrivera par l'ETL, depuis
    le fichier source. Écrire les deux depuis le site ferait exister le client
    en aval sans qu'il existe en amont.
    """
    cible = CONFIG if ETAT["connecte"] else (CONFIG_SA if ETAT_SA["connecte"] else None)
    if cible is None:
        return False, "aucune base"
    try:
        cx = connexion(cible)
        with cx.cursor() as cur:
            cur.execute("""
                INSERT INTO `webusers`
                  (ID_Client, Nom, Email, MotDePasse, Role, Date_Creation)
                VALUES (%s,%s,%s,%s,'client',%s)
            """, (id_client, nom, email, hash_mdp, date_creation))
        cx.close()
        return True, f"{cible['database']}.webusers"
    except Exception as e:
        return False, str(e)[:120]


SQL_CLIENT = """
    INSERT INTO `{table}`
      (idpk, ID_Client, Nom_Client, Email, Genre, Ville, Pays, Age,
       Date_Inscription, Duplicate_Nom_Email, Date_Naissance_Format, genrehf)
    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
"""


def _valeurs(ligne, email):
    return (ligne["idpk"], ligne["ID_Client"], ligne["Nom_Client"], email,
            ligne["Genre"], ligne["Ville"], ligne["Pays"], ligne["Age"],
            ligne["Date_Inscription"], "FALSE",
            ligne["Date_Naissance_Format"], ligne["genrehf"])


def inserer_client(ligne, email, hash_mdp):
    """Écrit le nouveau client dans les deux couches, dans l'ordre de l'ETL.

        1. saclients   la source : un client s'inscrit dans l'opérationnel
        2. dimclients  la dimension : propagation, ce que ferait l'alimentation
        3. webusers    les identifiants, à part

    Chaque couche est écrite dans sa propre transaction. Si l'entrepôt échoue
    après la staging area, la ligne source subsiste — et c'est le comportement
    correct : une alimentation ratée ne doit pas effacer la donnée d'origine,
    elle doit être rejouée.
    """
    etapes = []

    # 1. Staging area — la source
    if ETAT_SA["connecte"] and "saclients" in ETAT_SA["tables"]:
        cx = None
        try:
            cx = connexion(CONFIG_SA)
            with cx.cursor() as cur:
                cur.execute(SQL_CLIENT.format(table="saclients"),
                            _valeurs(ligne, email))
            cx.close()
            etapes.append("sa_pfe.saclients")
        except Exception as e:
            if cx:
                try:
                    cx.close()
                except Exception:
                    pass
            return False, f"staging area : {str(e)[:110]}"

    # 2 + 3. Entrepôt — propagation et identifiants, liés
    if ETAT["connecte"]:
        cx = None
        try:
            cx = connexion(CONFIG)
            cx.autocommit(False)
            with cx.cursor() as cur:
                cur.execute(SQL_CLIENT.format(table="dimclients"),
                            _valeurs(ligne, email))
                cur.execute("""
                    INSERT INTO `webusers`
                      (ID_Client, Email, MotDePasse, Role, Date_Creation)
                    VALUES (%s,%s,%s,'client',%s)
                """, (ligne["ID_Client"], email, hash_mdp,
                      ligne["Date_Inscription"]))
            cx.commit()
            cx.close()
            etapes.append("dw_pfe.dimclients")
            etapes.append("webusers")
        except Exception as e:
            if cx:
                try:
                    cx.rollback()
                    cx.close()
                except Exception:
                    pass
            if etapes:
                return False, (f"écrit dans {etapes[0]} mais la propagation vers "
                               f"l'entrepôt a échoué : {str(e)[:80]}")
            return False, str(e)[:140]

    if not etapes:
        return False, "Aucune base disponible"
    return True, " → ".join(etapes)
