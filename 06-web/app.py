"""
DataVision BI — Plateforme PFE

Deux espaces séparés, deux rôles :

  CLIENT  /boutique      catalogue, recommandations personnalisées, chat flottant
  ADMIN   /dashboard     Power BI, évaluation des méthodes, données

Le routage est décidé à la connexion : un client ne voit jamais le back-office,
un admin n'a pas de panier.
"""
import os
from functools import wraps

import pandas as pd
from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, jsonify)

from engine import db
from engine import data_loader as dl
from engine import users as U
from engine import qualite as Q
from engine import prevision as PREV
from engine.chatbot import ChatbotFusion, LIBELLES_VOIE
from engine.recommender import MoteurRecommandation

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "pfe-datavision-changez-moi")

# ══════════════════════════════════════════════════════════════════
#  Chargement au démarrage
# ══════════════════════════════════════════════════════════════════
print("\n" + "=" * 62)
print("  DataVision BI — chargement")
print("=" * 62)

# Les deux couches de l'architecture décisionnelle, testées séparément.
db.tester_sa()
db.tester()
print(f"  {'✓' if db.ETAT_SA['connecte'] else '○'} staging  {db.ETAT_SA['message']}")
print(f"  {'✓' if db.ETAT['connecte'] else '○'} entrepôt {db.ETAT['message']}")
print(f"  → mode : {db.mode()}")
if db.ETAT["connecte"] or db.ETAT_SA["connecte"]:
    db.preparer_comptes()

CATALOGUE = dl.charger_catalogue()
RECO_CSV = dl.charger_recommandations()
FAITS, CLIENTS, PRODUITS = dl.charger_entrepot()
MAGASINS = dl.charger_magasins()
FEEDBACKS = dl.charger_feedbacks()
COMPARAISON = dl.charger_comparaison()
ABLATION = dl.charger_ablation()

VENTES = dl.ventes_pretes()
VENTES_BRUTES, _ = dl._lire("dimventes", (".csv",))

# Repli : si seule facttab est disponible, on passe par les clés techniques.
if VENTES is None and FAITS is not None and CLIENTS is not None:
    try:
        def _c(df, mots):
            for m in mots:
                for c in df.columns:
                    if m.lower() in c.lower():
                        return c
            return None
        cpk, ppk = _c(CLIENTS, ["idpk", "id_pk", "pk"]), _c(PRODUITS, ["idpk", "id_pk", "pk"])
        cfk, pfk = _c(FAITS, ["Client_FK"]), _c(FAITS, ["Produit_FK"])
        cid = _c(CLIENTS, ["ID_Client", "Client_ID"]) or cpk
        pid = _c(PRODUITS, ["Produit_ID"]) or ppk
        v = (FAITS.merge(CLIENTS[[cpk, cid]], left_on=cfk, right_on=cpk, how="left")
                  .merge(PRODUITS[[ppk, pid]], left_on=pfk, right_on=ppk, how="left"))
        VENTES = (v[[cid, pid]].rename(columns={cid: "Client_ID", pid: "Produit_ID"})
                  .dropna().astype({"Produit_ID": str}))
        print(f"  ✓ Repli facttab : {len(VENTES)} ventes")
    except Exception as e:
        print(f"  ⚠ Jointure facttab impossible ({e})")
        VENTES = None

# Le bilan des données s'affiche AVANT la construction des moteurs : si un
# chargement a mal tourné, on veut le lire ici plutôt que de le déduire d'une
# exception cent lignes plus bas.
print("-" * 62)
for cle, info in dl.SOURCES.items():
    print(f"  {'✓ réel ' if info['reel'] else '○ démo '} {cle:<12} {info['note']}")
print(f"  → catalogue : {len(CATALOGUE)} produits · "
      f"ventes : {0 if VENTES is None else len(VENTES)}")
print("-" * 62)

if len(CATALOGUE) < dl.MINIMUM_PRODUITS:
    raise SystemExit(
        "\nArrêt : le catalogue est vide ou inexploitable.\n"
        "  • Vérifiez que dimproduits contient des lignes :\n"
        "      SELECT COUNT(*), Prix FROM dw_pfe.dimproduits LIMIT 3;\n"
        "  • Les avertissements ci-dessus indiquent la colonne fautive.\n"
        "  • En dernier recours, coupez la base (DB_NAME=absent) pour\n"
        "    forcer le repli sur les CSV de data/.\n")

MOTEUR_RECO = MoteurRecommandation(CATALOGUE, VENTES, FEEDBACKS, RECO_CSV)
CHATBOT = ChatbotFusion(CATALOGUE, dl.FAQ_QUESTIONS, dl.FAQ_REPONSES)
STATS_RECO = MOTEUR_RECO.statistiques()
EVAL_RECO = MOTEUR_RECO.evaluer()

# Tous les clients de l'entrepôt reçoivent un compte. La liste ci-dessous ne
# filtre pas : elle marque seulement ceux qui ont un historique d'achat.
CLIENTS_ACTIFS = (MOTEUR_RECO.matrice.gt(0).sum(axis=1)
                  .pipe(lambda s: s[s > 0])
                  .sort_values(ascending=False).index.tolist())
USERS, ANNUAIRE = U.construire_comptes(CLIENTS_ACTIFS, CLIENTS)

# Trié par volume d'achats : les premiers comptes donnent les meilleures
# démonstrations, ce sont eux qui apparaissent sur la page de connexion.
_nb = MOTEUR_RECO.matrice.gt(0).sum(axis=1)
for _a in ANNUAIRE:
    _a["achats"] = int(_nb.get(_a["client_id"], 0))
ANNUAIRE.sort(key=lambda a: -a["achats"])

_avec = sum(1 for a in ANNUAIRE if a.get("historique"))
print(f"  → {len(ANNUAIRE)} comptes clients ({_avec} avec historique, "
      f"{len(ANNUAIRE) - _avec} en démarrage à froid) · 2 comptes admin")
print("=" * 62 + "\n")

QUALITE = Q.auditer(clients=CLIENTS, produits=PRODUITS,
                    ventes_brutes=VENTES_BRUTES, magasins=MAGASINS,
                    ventes_rattachees=VENTES, couches=db.comparer_couches(),
                    reco=RECO_CSV)
print(f"  → {len(QUALITE)} constats de qualité relevés")

# Modèle de prévision du CA (fichier .pkl du notebook). L'application démarre
# même si le fichier est absent : la page affiche alors un message explicite.
_poids_zone = (FAITS["Zone"].value_counts(normalize=True).to_dict()
               if FAITS is not None and "Zone" in FAITS.columns else None)
PREV.charger(poids_zone=_poids_zone)
print(f"  {'✓' if PREV.ETAT['charge'] else '○'} prévision  {PREV.ETAT['message']}")

POWERBI_URL = os.environ.get(
    "POWERBI_URL",
    "https://app.powerbi.com/reportEmbed?reportId=c4d8f54e-0a31-4a1f-a853-04dc6aac6837&autoAuth=true&ctid=dbd6664d-4eb9-46eb-99d8-5c43ba153c61")


# ══════════════════════════════════════════════════════════════════
#  Décorateurs
# ══════════════════════════════════════════════════════════════════
def login_required(f):
    @wraps(f)
    def w(*a, **kw):
        if "user" not in session:
            flash("Connectez-vous pour continuer.", "warning")
            return redirect(url_for("login"))
        return f(*a, **kw)
    return w


def admin_required(f):
    @wraps(f)
    def w(*a, **kw):
        if "user" not in session:
            return redirect(url_for("login"))
        if session["user"].get("role") != "admin":
            flash("Cette page est réservée à l'administration.", "warning")
            return redirect(url_for("boutique"))
        return f(*a, **kw)
    return w


def ctx():
    return {"user": session.get("user"), "sources": dl.SOURCES}


def accueil_du_role():
    return (url_for("dashboard") if session["user"].get("role") == "admin"
            else url_for("boutique"))


def _historique(cid, limite=None):
    out = []
    if cid in MOTEUR_RECO.matrice.index:
        cols = MOTEUR_RECO.matrice.columns[MOTEUR_RECO.matrice.loc[cid] > 0]
        for pid in (cols[:limite] if limite else cols):
            out.append(MOTEUR_RECO._info(pid) | {"produit_id": pid})
    return out


# ══════════════════════════════════════════════════════════════════
#  Authentification
# ══════════════════════════════════════════════════════════════════
@app.route("/", methods=["GET", "POST"])
def login():
    if "user" in session:
        return redirect(accueil_du_role())
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        pwd = request.form.get("password", "")
        if U.verifier_mot_de_passe(email, pwd, USERS):
            email, u = U.resoudre(email, USERS)
            u = u or _compte_inscrit(email)
            if u:
                session["user"] = {"email": email, "name": u["name"],
                                   "role": u["role"], "avatar": u["avatar"],
                                   "client_id": u.get("client_id")}
                session["panier"] = []
                return redirect(accueil_du_role())
        flash("Email ou mot de passe incorrect.", "error")
    return render_template("login.html", annuaire=ANNUAIRE[:4])


def _compte_inscrit(email):
    """Reconstruit la session d'un client inscrit après le démarrage du site."""
    inscrits = U.comptes_enregistres()
    if not len(inscrits):
        return None
    ligne = inscrits[inscrits["Email"].astype(str).str.lower() == email]
    if not len(ligne):
        return None
    cid = int(ligne.iloc[0]["ID_Client"])
    nom = f"Client {cid}"
    dim, _ = dl._lire("dimclients", (".csv",))
    if dim is not None and "ID_Client" in dim.columns:
        m = dim[pd.to_numeric(dim["ID_Client"], errors="coerce") == cid]
        if len(m) and "Nom_Client" in m.columns:
            nom = str(m.iloc[0]["Nom_Client"])
    return {"name": nom, "role": "client", "avatar": nom[0].upper(),
            "client_id": cid}


@app.route("/inscription", methods=["GET", "POST"])
def inscription():
    if "user" in session:
        return redirect(accueil_du_role())

    form = {}
    erreurs = []
    if request.method == "POST":
        form = request.form.to_dict()
        erreurs = U.valider_inscription(form)
        if not erreurs and U.email_deja_pris(form.get("email", ""), USERS):
            erreurs.append("Cette adresse e-mail est déjà utilisée.")
        if not erreurs:
            ok, msg, compte = U.inscrire(form)
            if ok:
                session["user"] = compte
                session["panier"] = []
                flash(f"Bienvenue {compte['name']} — {msg}. Votre profil "
                      f"rejoindra l'entrepôt à la prochaine alimentation Talend.",
                      "success")
                return redirect(url_for("boutique"))
            erreurs.append(msg)

    return render_template("inscription.html", form=form, erreurs=erreurs,
                           villes=U.VILLES, genres=U.GENRES,
                           mode=db.mode(), source=U.etat_source())


@app.route("/logout")
def logout():
    session.clear()
    flash("Déconnexion réussie.", "success")
    return redirect(url_for("login"))


# ══════════════════════════════════════════════════════════════════
#  ESPACE CLIENT
# ══════════════════════════════════════════════════════════════════
@app.route("/boutique")
@login_required
def boutique():
    if session["user"].get("role") == "admin":
        return redirect(url_for("dashboard"))

    cid = session["user"].get("client_id")
    recos, origine = MOTEUR_RECO.recommander_hybride(cid, top_n=4)

    produits = CATALOGUE.to_dict("records")
    for p in produits:
        p["prix"] = float(p["prix"])
        p["en_promotion"] = int(p.get("en_promotion", 0))
        p["taux_remise_pct"] = float(p.get("taux_remise_pct", 0) or 0)

    col_sc = "sous_categorie" if "sous_categorie" in CATALOGUE.columns else "categorie"
    return render_template(
        "boutique.html", page="boutique", produits=produits,
        recos=recos, origine_reco=origine,
        historique=_historique(cid, 6),
        categories=sorted(CATALOGUE["categorie"].unique()),
        sous_categories=sorted(CATALOGUE[col_sc].unique()),
        **ctx())


@app.route("/mes-recommandations")
@login_required
def mes_recommandations():
    if session["user"].get("role") == "admin":
        return redirect(url_for("recommandations"))
    cid = session["user"].get("client_id")
    recos, origine = MOTEUR_RECO.recommander_hybride(cid, top_n=8)
    return render_template("mes_reco.html", page="mesreco", recos=recos,
                           origine=origine, historique=_historique(cid),
                           voisins=MOTEUR_RECO.clients_similaires(cid, nb=6),
                           stats=STATS_RECO, **ctx())


@app.route("/mon-compte")
@login_required
def mon_compte():
    cid = session["user"].get("client_id")
    hist = _historique(cid)
    return render_template("mon_compte.html", page="compte", historique=hist,
                           total=round(sum(h["prix"] for h in hist), 2), **ctx())


# ══════════════════════════════════════════════════════════════════
#  ESPACE ADMIN
# ══════════════════════════════════════════════════════════════════
@app.route("/dashboard")
@admin_required
def dashboard():
    d = CATALOGUE
    kpis = [
        {"label": "Produits", "value": f"{len(d)}",
         "detail": f"{d['categorie'].nunique()} catégories"},
        {"label": "Marques", "value": f"{d['enseigne'].nunique()}",
         "detail": "fournisseurs référencés"},
        {"label": "Prix médian", "value": f"{d['prix'].median():.0f} DT",
         "detail": f"moyenne {d['prix'].mean():.0f} DT"},
        {"label": "Clients", "value": f"{len(ANNUAIRE)}",
         "detail": f"{STATS_RECO['interactions']} achats enregistrés"},
    ]
    par_cat = (d.groupby("categorie").agg(n=("titre", "count"), median=("prix", "median"))
                 .sort_values("n", ascending=False).reset_index())
    col_sc = "sous_categorie" if "sous_categorie" in d.columns else "categorie"
    par_sc = (d.groupby(col_sc).agg(n=("titre", "count"), median=("prix", "median"))
                .sort_values("n", ascending=False).reset_index()
                .rename(columns={col_sc: "sc"}))

    # Magasins et ventes par ville — l'entrepôt sert à autre chose qu'au ML
    mags, villes = [], []
    if MAGASINS is not None:
        m = MAGASINS.copy()
        if VENTES is not None and "Nom_Magasin" in VENTES.columns:
            vc = VENTES["Nom_Magasin"].value_counts()
            m["ventes"] = m["Nom_Magasin"].map(vc).fillna(0).astype(int)
        else:
            m["ventes"] = 0
        mags = m.sort_values("ventes", ascending=False).to_dict("records")
    if VENTES is not None and "Ville" in VENTES.columns:
        vv = VENTES["Ville"].value_counts()
        villes = [{"ville": k, "n": int(v)} for k, v in vv.items()]

    return render_template("dashboard.html", page="dashboard", kpis=kpis,
                           powerbi_url=POWERBI_URL,
                           par_cat=par_cat.to_dict("records"),
                           par_sc=par_sc.head(10).to_dict("records"),
                           magasins=mags, villes=villes,
                           stats_reco=STATS_RECO, eval_reco=EVAL_RECO, **ctx())


@app.route("/admin/recommandations")
@admin_required
def recommandations():
    return render_template("recommandations.html", page="reco",
                           clients=sorted(MOTEUR_RECO.matrice.index.tolist())[:500],
                           stats=STATS_RECO, evaluation=EVAL_RECO, **ctx())


@app.route("/admin/catalogue")
@admin_required
def catalogue():
    produits = CATALOGUE.to_dict("records")
    for p in produits:
        p["prix"] = float(p["prix"])
        p["en_promotion"] = int(p.get("en_promotion", 0))
        p["taux_remise_pct"] = float(p.get("taux_remise_pct", 0) or 0)
    return render_template("catalogue.html", page="catalogue", produits=produits,
                           categories=sorted(CATALOGUE["categorie"].unique()),
                           enseignes=sorted(CATALOGUE["enseigne"].unique())[:20],
                           **ctx())


@app.route("/admin/methodes")
@admin_required
def methodes():
    comp = COMPARAISON.copy()
    cols = [c for c in ["calcul", "produit", "faq", "hors_sujet", "global"]
            if c in comp.columns]
    for c in cols:
        comp[c] = (comp[c] * 100).round(1)
    return render_template("methodes.html", page="methodes",
                           comparaison=comp.to_dict("records"), colonnes=cols,
                           ablation=(ABLATION.to_dict("records")
                                     if ABLATION is not None else None),
                           compteur=CHATBOT.compteur, stats_reco=STATS_RECO,
                           evaluation=EVAL_RECO, **ctx())


@app.route("/admin/qualite")
@admin_required
def qualite():
    tables = []
    for nom, df in [("dimclients", CLIENTS), ("dimproduits", PRODUITS),
                    ("dimventes", VENTES_BRUTES), ("dimmag", MAGASINS)]:
        if df is not None:
            tables.append({"nom": nom, "lignes": len(df), "colonnes": len(df.columns)})
    return render_template("qualite.html", page="qualite", constats=QUALITE,
                           tables=tables, couches=db.comparer_couches(),
                           db_mode=db.mode(), **ctx())


@app.route("/admin/comptes")
@admin_required
def comptes():
    return render_template("comptes.html", page="comptes", annuaire=ANNUAIRE, **ctx())


@app.route("/admin/parametres")
@admin_required
def parametres():
    inscrits = U.comptes_enregistres()
    return render_template("parametres.html", page="parametres",
                           powerbi_url=POWERBI_URL,
                           db_etat=db.ETAT, sa_etat=db.ETAT_SA,
                           db_mode=db.mode(),
                           db_config={k: v for k, v in db.CONFIG.items()
                                      if k != "password"},
                           sa_config={k: v for k, v in db.CONFIG_SA.items()
                                      if k != "password"},
                           couches=db.comparer_couches(),
                           source=U.etat_source(),
                           n_inscrits=len(inscrits), **ctx())


@app.route("/admin/prevision")
@admin_required
def prevision():
    return render_template("prevision.html", page="prevision",
                           etat=PREV.ETAT, infos=PREV.infos(),
                           aujourdhui=pd.Timestamp.today().strftime("%Y-%m-%d"),
                           **ctx())


# ══════════════════════════════════════════════════════════════════
#  API
# ══════════════════════════════════════════════════════════════════
@app.route("/api/prevision", methods=["POST"])
@admin_required
def api_prevision():
    date = (request.get_json(silent=True) or {}).get("date", "")
    try:
        return jsonify(PREV.predire(date))
    except ValueError as e:
        return jsonify({"erreur": str(e)}), 400


@app.route("/api/chat", methods=["POST"])
@login_required
def api_chat():
    q = (request.get_json(force=True).get("message") or "").strip()
    if not q:
        return jsonify({"reponse": "Posez-moi une question.", "voie": "refus"})
    res = CHATBOT.repondre(q)
    res["voie_libelle"] = LIBELLES_VOIE.get(res["voie"], res["voie"])
    res["compteur"] = CHATBOT.compteur
    return jsonify(res)


@app.route("/api/reco", methods=["POST"])
@login_required
def api_reco():
    data = request.get_json(force=True)
    # Un client ne peut consulter que son propre profil.
    cid = (data.get("client_id") if session["user"].get("role") == "admin"
           else session["user"].get("client_id"))
    try:
        cid = int(cid)
    except (TypeError, ValueError):
        pass
    poids = float(data.get("poids_collab", 50)) / 100.0
    recos, origine = MOTEUR_RECO.recommander_hybride(
        cid, poids_contenu=1 - poids, poids_collab=poids,
        top_n=int(data.get("top_n", 5)))
    return jsonify({"recos": recos, "origine": origine,
                    "historique": _historique(cid, 10),
                    "voisins": [str(v) for v in MOTEUR_RECO.clients_similaires(cid, 5)]})


@app.route("/api/similaires", methods=["POST"])
@login_required
def api_similaires():
    pid = request.get_json(force=True).get("produit_id")
    out = []
    for p, s in MOTEUR_RECO.recommander_contenu(pid, top_n=5).items():
        out.append(MOTEUR_RECO._info(p) | {"produit_id": p,
                                           "score": round(100 * float(s), 1)})
    return jsonify({"similaires": out, "source": MOTEUR_RECO._info(pid)})


@app.route("/api/panier", methods=["POST"])
@login_required
def api_panier():
    d = request.get_json(force=True)
    panier = session.get("panier", [])
    pid, action = d.get("produit_id"), d.get("action", "add")
    if action == "add" and pid not in panier:
        panier.append(pid)
    elif action == "remove" and pid in panier:
        panier.remove(pid)
    elif action == "clear":
        panier = []
    session["panier"] = panier
    items = [MOTEUR_RECO._info(p) | {"produit_id": p} for p in panier]
    return jsonify({"panier": items, "n": len(panier),
                    "total": round(sum(i["prix"] for i in items), 2)})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
