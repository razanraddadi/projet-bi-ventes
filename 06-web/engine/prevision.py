"""
Prévision du chiffre d'affaires — utilise le modèle exporté par le notebook
(`modele_prevision.pkl`, cellule 8.1).

Le modèle prévoit le CA d'un MOIS. Pour une date saisie, on retrouve donc le
mois, on reconstruit les mêmes variables que dans le notebook (tendance,
saisonnalité, jours fériés, week-ends, vacances scolaires) et on appelle
`modele.predict`.

Le fichier .pkl est cherché, dans l'ordre :
  1. variable d'environnement MODELE_PKL
  2. models/modele_prevision.pkl
  3. modele_prevision.pkl (racine du projet)
  4. data/modele_prevision.pkl
Ne chargez que des fichiers .pkl que vous avez produits vous-même : pickle
exécute du code à l'ouverture.
"""
import datetime as dt
import math
import os
import pickle

import numpy as np
import pandas as pd

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOM_FICHIER = "modele_prevision.pkl"
DEBUT_PAR_DEFAUT = pd.Timestamp(2020, 12, 1)       # t = 0 dans le notebook
PART_VACANCES_DEFAUT = 0.34                         # part moyenne officielle (notebook, étape 3.3)
MOIS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
           "août", "septembre", "octobre", "novembre", "décembre"]

# ── État du chargement (lu par la page pour afficher un message clair) ──
ETAT = {"charge": False, "message": "Modèle non chargé.", "fichier": None}
_PAQUET = None
_POIDS_ZONE = None
_CAL_SCOLAIRE = None
_VACANCES_OK = False


# ══════════════════════════════════════════════════════════════════
#  Calendrier (copie fidèle des fonctions du notebook, étape 3.3)
# ══════════════════════════════════════════════════════════════════
def _paques(annee):
    n = annee % 19
    c, u = divmod(annee, 100)
    s, t = divmod(c, 4)
    p = (c + 8) // 25
    q = (c - p + 1) // 3
    e = (19 * n + c - s - q + 15) % 30
    b, d = divmod(u, 4)
    L = (32 + 2 * t + 2 * b - e - d) % 7
    h = (n + 11 * e + 22 * L) // 451
    m = (e + L - 7 * h + 114) // 31
    j = (e + L - 7 * h + 114) % 31 + 1
    return dt.date(annee, m, j)


def _jours_feries(annee):
    p, jours = _paques(annee), dt.timedelta
    return {dt.date(annee, 1, 1), p + jours(days=1), dt.date(annee, 5, 1),
            dt.date(annee, 5, 8), p + jours(days=39), p + jours(days=50),
            dt.date(annee, 7, 14), dt.date(annee, 8, 15), dt.date(annee, 11, 1),
            dt.date(annee, 11, 11), dt.date(annee, 12, 25)}


def _en_vacances(jour, zone):
    try:
        return int(_CAL_SCOLAIRE.is_holiday_for_zone(jour, zone))
    except Exception:
        return None          # année absente du calendrier officiel


def _part_vacances(jours):
    """Part (0 à 1) des jours du mois en vacances scolaires, pondérée par zone.
    Renvoie (valeur, approximative?)."""
    if not (_VACANCES_OK and _POIDS_ZONE):
        return PART_VACANCES_DEFAUT, True
    total = 0.0
    for zone, poids in _POIDS_ZONE.items():
        flags = [_en_vacances(j.date(), zone) for j in jours]
        if any(f is None for f in flags):
            return PART_VACANCES_DEFAUT, True
        total += poids * float(np.mean(flags))
    return total, False


def variables_du_mois(mois, debut):
    """Mêmes variables que `variables_calendrier` + `t` dans le notebook."""
    jours = pd.date_range(mois, mois + pd.offsets.MonthEnd(0), freq="D")
    feries = _jours_feries(mois.year)
    part, approx = _part_vacances(jours)
    t = (mois.year - debut.year) * 12 + (mois.month - debut.month)
    return {
        "n_jours": len(jours),
        "n_weekend": int((jours.dayofweek >= 5).sum()),
        "n_feries": sum(1 for j in jours if j.date() in feries),
        "part_vacances": part,
        "num_mois": mois.month,
        "sin_m": math.sin(2 * math.pi * mois.month / 12),
        "cos_m": math.cos(2 * math.pi * mois.month / 12),
        "t": t,
    }, approx


# ══════════════════════════════════════════════════════════════════
#  Chargement
# ══════════════════════════════════════════════════════════════════
def _chemin():
    candidats = [os.environ.get("MODELE_PKL"),
                 os.path.join(RACINE, "models", NOM_FICHIER),
                 os.path.join(RACINE, NOM_FICHIER),
                 os.path.join(RACINE, "data", NOM_FICHIER)]
    for c in candidats:
        if c and os.path.isfile(c):
            return c
    # Dernier recours : un seul .pkl dans models/
    dossier = os.path.join(RACINE, "models")
    if os.path.isdir(dossier):
        pkl = [f for f in os.listdir(dossier) if f.lower().endswith(".pkl")]
        if len(pkl) == 1:
            return os.path.join(dossier, pkl[0])
    return None


def _debut_entrainement(paquet):
    """Mois correspondant à t = 0. Lu dans 'entraine_sur' (ex. « 12/2020 → 10/2025 »)."""
    texte = str(paquet.get("entraine_sur", ""))
    for mot in texte.replace("→", " ").split():
        if "/" in mot:
            try:
                m, a = mot.split("/")
                return pd.Timestamp(int(a), int(m), 1)
            except ValueError:
                pass
    return DEBUT_PAR_DEFAUT


def charger(poids_zone=None):
    """Charge le .pkl. Ne lève jamais d'exception : l'état est dans ETAT."""
    global _PAQUET, _POIDS_ZONE, _CAL_SCOLAIRE, _VACANCES_OK
    _POIDS_ZONE = dict(poids_zone) if poids_zone else None
    try:
        from vacances_scolaires_france import SchoolHolidayDates
        _CAL_SCOLAIRE = SchoolHolidayDates()
        _VACANCES_OK = True
    except Exception:
        _VACANCES_OK = False

    chemin = _chemin()
    if chemin is None:
        ETAT.update(charge=False, fichier=None,
                    message=f"Fichier {NOM_FICHIER} introuvable. Placez-le dans le dossier "
                            f"models/ du projet puis relancez l'application.")
        return False
    try:
        with open(chemin, "rb") as f:
            paquet = pickle.load(f)
        if not isinstance(paquet, dict) or "variables" not in paquet:
            raise ValueError("ce fichier n'a pas le format du notebook (dictionnaire avec la clé 'variables')")
        _PAQUET = paquet
        ETAT.update(charge=True, fichier=os.path.basename(chemin),
                    message=f"Modèle « {paquet.get('nom', '?')} » chargé.")
        return True
    except Exception as e:                                     # version sklearn, fichier corrompu…
        ETAT.update(charge=False, fichier=os.path.basename(chemin),
                    message=f"Impossible de lire {os.path.basename(chemin)} : {e}. "
                            f"Si le message parle de scikit-learn, installez la même version "
                            f"que celle du notebook.")
        return False


def infos():
    if not ETAT["charge"]:
        return None
    p = _PAQUET
    pv = p.get("prevision")
    return {
        "nom": p.get("nom", "?"),
        "entraine_sur": p.get("entraine_sur", "?"),
        "variables": list(p["variables"]),
        "rmse": p.get("rmse_validation_eur"),
        "premier_mois_prevu": (pd.Timestamp(pv["mois"].iloc[0]).strftime("%m/%Y")
                               if pv is not None and len(pv) else None),
        "vacances_officielles": bool(_VACANCES_OK and _POIDS_ZONE),
    }


# ══════════════════════════════════════════════════════════════════
#  Prédiction
# ══════════════════════════════════════════════════════════════════
def _predire_mois(mois, debut):
    p = _PAQUET
    var, approx = variables_du_mois(mois, debut)
    modele = p.get("modele")
    if modele is None:       # moyenne de l'historique sans modèle sklearn : on reprend la prévision sauvegardée
        pv = p["prevision"]
        valeur = float(pv["ca_prevu_eur"].mean())
    else:
        X = pd.DataFrame([{c: var[c] for c in p["variables"]}])
        valeur = float(np.ravel(modele.predict(X))[0])
    return max(valeur, 0.0), var, approx


def _marges(paquet):
    """Écarts bas/haut de la fourchette à 80 %, relus dans la prévision sauvegardée."""
    pv = paquet.get("prevision")
    if pv is None or not len(pv):
        return None
    ok = pv[pv["borne_basse_80_eur"] > 0]            # on écarte les mois où la borne a été ramenée à 0
    ref = ok if len(ok) else pv
    bas = float((ref["borne_basse_80_eur"] - ref["ca_prevu_eur"]).median())
    haut = float((ref["borne_haute_80_eur"] - ref["ca_prevu_eur"]).median())
    return bas, haut


def predire(date_iso):
    """Renvoie un dict prêt pour le JSON, ou lève ValueError (message affichable)."""
    if not ETAT["charge"]:
        raise ValueError(ETAT["message"])
    try:
        d = pd.Timestamp(dt.date.fromisoformat(str(date_iso)))
    except ValueError:
        raise ValueError("Date invalide : utilisez le format AAAA-MM-JJ.") from None
    if d.year > 2100:
        raise ValueError("Date trop lointaine (limite : 2100).")

    p = _PAQUET
    debut = _debut_entrainement(p)
    mois = d.replace(day=1)
    if mois < debut:
        raise ValueError(f"Le modèle a appris à partir de {MOIS_FR[debut.month - 1]} {debut.year} : "
                         f"choisissez une date à partir de cette période.")

    valeur, var, approx = _predire_mois(mois, debut)

    # Le modèle est-il sensible au mois ? (moyenne de l'historique = même valeur partout)
    echantillon = [_predire_mois(pd.Timestamp(mois.year, m, 1), debut)[0] for m in range(1, 13)]
    constant = (max(echantillon) - min(echantillon)) < 1e-6

    marges = _marges(p)
    bas = haut = None
    if marges:
        bas, haut = max(valeur + marges[0], 0.0), valeur + marges[1]

    # Où se situe le mois par rapport à la période prévue par le notebook ?
    pv = p.get("prevision")
    statut, avertissements = "hors_horizon", []
    if pv is not None and len(pv):
        debut_prev, fin_prev = pd.Timestamp(pv["mois"].iloc[0]), pd.Timestamp(pv["mois"].iloc[-1])
        if mois < debut_prev:
            statut = "passe"
            avertissements.append("Ce mois fait partie de la période d'apprentissage : la valeur affichée "
                                  "est celle du modèle, pas le chiffre d'affaires réellement encaissé.")
        elif mois <= fin_prev:
            statut = "horizon"
        else:
            avertissements.append(f"Ce mois est au-delà des 12 mois validés par le notebook "
                                  f"(jusqu'à {MOIS_FR[fin_prev.month - 1]} {fin_prev.year}) : "
                                  f"la fourchette n'a pas été testée à cette distance.")
    if approx and "part_vacances" in p["variables"]:
        avertissements.append("Calendrier des vacances scolaires indisponible : valeur moyenne utilisée "
                              "pour cette variable (installez vacances-scolaires-france).")

    return {
        "date": d.strftime("%Y-%m-%d"),
        "mois": f"{MOIS_FR[mois.month - 1]} {mois.year}",
        "ca_prevu": round(valeur, 2),
        "borne_basse": None if bas is None else round(bas, 2),
        "borne_haute": None if haut is None else round(haut, 2),
        "modele": p.get("nom", "?"),
        "entraine_sur": p.get("entraine_sur", "?"),
        "modele_constant": constant,
        "statut": statut,
        "avertissements": avertissements,
        "calendrier": {
            "jours": var["n_jours"], "weekends": var["n_weekend"], "feries": var["n_feries"],
            "vacances_pct": round(var["part_vacances"] * 100),
            "vacances_approx": bool(approx),
        },
    }
