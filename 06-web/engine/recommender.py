"""
Système de recommandation hybride.

Portage web du notebook « Étape 3 — Système de recommandation hybride ».
Les trois approches du notebook sont conservées, et surtout leurs corrections :

  • CONTENU        TF-IDF sur la fiche produit (nom + catégorie + avis reçus),
                   avec mots vides FRANÇAIS, diagonale neutralisée.
  • COLLABORATIF   matrice construite sur les VENTES, pas sur les 70 avis
                   (correction n°2 : 0,74 % → ~30 % de paires exploitables).
  • HYBRIDE        scores normalisés en [0,1] AVANT la somme
                   (correction n°7 : sinon 50/50 ne veut pas dire 50/50).

Démarrage à froid : repli sur les produits populaires, signalé comme tel.
"""
import re
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.neighbors import NearestNeighbors

MOTS_VIDES_FR = """a ai au aux avec avoir bien c ce ces cet cette ceux comme d dans de des du
elle elles en est et etre eu il ils j je l la le les leur lui m ma mais me meme mes moi mon n ne
nos notre nous on ont ou par pas peu plus pour qu que qui s sa sans se ses si son sont sur t ta
te tes toi ton tous tout toute toutes tres tu un une vos votre vous y ete deja encore aussi
quand alors donc car ca cela celui celle suis va fait faire peut apres avant contre""".split()


def mettre_sur_echelle(scores):
    """Ramène une série entre 0 et 1. Sans ça, une similarité de 0,1 et une note
    moyenne de 4 seraient additionnées comme si elles étaient comparables."""
    if len(scores) == 0:
        return scores
    mini, maxi = scores.min(), scores.max()
    if maxi - mini < 1e-12:
        return scores * 0 + 1.0
    return (scores - mini) / (maxi - mini)


class MoteurRecommandation:

    def __init__(self, catalogue, ventes=None, feedbacks=None, reco_precalcule=None):
        self.catalogue = catalogue.reset_index(drop=True)
        self.reco_precalcule = reco_precalcule
        self.feedbacks = feedbacks

        if ventes is None:
            ventes = self._simuler_ventes()
            self.ventes_simulees = True
        else:
            self.ventes_simulees = False
        self.ventes = ventes

        self._construire_contenu()
        self._construire_collaboratif()

    # ══════════════════════════════════════════════════════════════
    #  Ventes simulées — utilisées seulement si l'entrepôt est absent
    # ══════════════════════════════════════════════════════════════
    def _simuler_ventes(self):
        """400 clients, ~1000 ventes, avec des affinités par rayon.

        Le tirage n'est pas uniforme : chaque client se voit attribuer un rayon
        de prédilection, ce qui crée de vraies co-occurrences — sinon le
        collaboratif n'aurait rien à apprendre, exactement le problème
        diagnostiqué au §2 du notebook.
        """
        rng = np.random.default_rng(42)
        cats = self.catalogue["categorie"].unique()
        lignes = []
        for cid in range(1, 401):
            favori = rng.choice(cats)
            n_achats = int(rng.integers(1, 7))
            pool_fav = self.catalogue[self.catalogue["categorie"] == favori]
            for _ in range(n_achats):
                if rng.random() < 0.7 and len(pool_fav) > 0:
                    prod = pool_fav.sample(1, random_state=int(rng.integers(1e6)))
                else:
                    prod = self.catalogue.sample(1, random_state=int(rng.integers(1e6)))
                lignes.append({"Client_ID": cid,
                               "Produit_ID": prod["ID_Produit"].values[0]})
        return pd.DataFrame(lignes).drop_duplicates()

    # ══════════════════════════════════════════════════════════════
    #  1. FILTRAGE BASÉ SUR LE CONTENU
    # ══════════════════════════════════════════════════════════════
    def _construire_contenu(self):
        """Fiche texte par produit = nom + catégorie + enseigne + avis reçus.
        Ajouter le nom et la catégorie permet de couvrir aussi les produits
        qui n'ont reçu aucun avis."""
        profils = self.catalogue[["ID_Produit"]].copy()
        profils["texte"] = (self.catalogue["titre"].astype(str) + " "
                            + self.catalogue["categorie"].astype(str) + " "
                            + self.catalogue["enseigne"].astype(str))

        if self.feedbacks is not None and "Produit_ID" in self.feedbacks.columns:
            avis = (self.feedbacks.groupby("Produit_ID")["Commentaire"]
                    .apply(lambda x: " ".join(x.astype(str))))
            profils["texte"] += " " + profils["ID_Produit"].map(avis).fillna("")

        if len(profils) == 0:
            raise ValueError(
                "Catalogue vide : impossible de construire le profil des produits.\n"
                "Vérifiez que dimproduits contient des lignes et que la colonne "
                "Prix est lisible (voir les avertissements ci-dessus).")

        tfidf = TfidfVectorizer(stop_words=MOTS_VIDES_FR)
        try:
            M = tfidf.fit_transform(profils["texte"])
        except ValueError:
            # Corpus trop pauvre pour survivre au filtre des mots vides :
            # on préfère un vocabulaire bruité à un plantage.
            tfidf = TfidfVectorizer()
            M = tfidf.fit_transform(profils["texte"])
        sim = cosine_similarity(M, M)
        np.fill_diagonal(sim, 0.0)          # un produit n'est pas son propre voisin
        self.sim_contenu = pd.DataFrame(sim, index=profils["ID_Produit"],
                                        columns=profils["ID_Produit"])
        self.n_termes = len(tfidf.get_feature_names_out())

    def recommander_contenu(self, produit_id, top_n=5):
        if produit_id not in self.sim_contenu.index:
            return pd.Series(dtype=float)
        return self.sim_contenu.loc[produit_id].sort_values(ascending=False).head(top_n)

    # ══════════════════════════════════════════════════════════════
    #  2. FILTRAGE COLLABORATIF
    # ══════════════════════════════════════════════════════════════
    def _construire_collaboratif(self):
        """Matrice construite sur les VENTES.

            achat sans avis → 3   (le client a acheté, il était intéressé)
            achat avec avis → la note (1 à 5)
            pas d'achat     → 0
        """
        achats = self.ventes[["Client_ID", "Produit_ID"]].drop_duplicates()
        achats = achats.assign(valeur=3.0)

        if (self.feedbacks is not None
                and {"Client_ID", "Produit_ID", "Note"} <= set(self.feedbacks.columns)):
            notes = (self.feedbacks[["Client_ID", "Produit_ID", "Note"]]
                     .rename(columns={"Note": "valeur"}))
            notes["valeur"] = pd.to_numeric(notes["valeur"], errors="coerce")
            interactions = pd.concat([achats, notes.dropna()]).drop_duplicates(
                subset=["Client_ID", "Produit_ID"], keep="last")
        else:
            interactions = achats

        self.matrice = interactions.pivot_table(
            index="Client_ID", columns="Produit_ID", values="valeur",
            aggfunc="max").fillna(0)

        self.knn = NearestNeighbors(metric="cosine", algorithm="brute")
        self.knn.fit(self.matrice.values)

        self.populaires = self.ventes["Produit_ID"].value_counts()

        # Le diagnostic du notebook : quelle proportion de paires est exploitable ?
        sim = cosine_similarity(self.matrice)
        np.fill_diagonal(sim, 0)
        n = len(self.matrice)
        self.paires_utiles = int((sim > 1e-9).sum() / 2)
        self.paires_totales = max(1, n * (n - 1) // 2)
        self.densite = float((self.matrice.values > 0).mean())

    def clients_similaires(self, client_id, nb=10):
        if client_id not in self.matrice.index:
            return []
        v = self.matrice.loc[[client_id]].values
        _, pos = self.knn.kneighbors(v, n_neighbors=min(nb + 1, len(self.matrice)))
        voisins = self.matrice.index[pos.flatten()].tolist()
        return [c for c in voisins if c != client_id]

    def recommander_collaboratif(self, client_id, top_n=5):
        if client_id not in self.matrice.index:
            return pd.Series(dtype=float)
        voisins = self.clients_similaires(client_id)
        if not voisins:
            return pd.Series(dtype=float)
        scores = self.matrice.loc[voisins].mean()
        deja = self.matrice.columns[self.matrice.loc[client_id] > 0]
        reco = scores.drop(index=deja, errors="ignore")
        return reco[reco > 0].sort_values(ascending=False).head(top_n)

    def recommander_populaires(self, client_id, top_n=5):
        scores = self.populaires.copy().astype(float)
        if client_id in self.matrice.index:
            deja = self.matrice.columns[self.matrice.loc[client_id] > 0]
            scores = scores.drop(index=deja, errors="ignore")
        return scores.head(top_n)

    # ══════════════════════════════════════════════════════════════
    #  3. HYBRIDE
    # ══════════════════════════════════════════════════════════════
    def nom_produit(self, pid):
        ligne = self.catalogue[self.catalogue["ID_Produit"] == pid]
        return str(ligne["titre"].values[0]) if len(ligne) else str(pid)

    def _info(self, pid):
        ligne = self.catalogue[self.catalogue["ID_Produit"] == pid]
        if len(ligne) == 0:
            return {"titre": str(pid), "prix": 0.0, "categorie": "—", "enseigne": "—",
                    "promo": False, "remise": 0.0}
        r = ligne.iloc[0]
        return {"titre": str(r["titre"]), "prix": float(r["prix"]),
                "categorie": str(r["categorie"]), "enseigne": str(r["enseigne"]),
                "promo": int(r.get("en_promotion", 0)) == 1,
                "remise": float(r.get("taux_remise_pct", 0) or 0)}

    def recommander_hybride(self, client_id, produit_actuel=None,
                            poids_contenu=0.5, poids_collab=0.5, top_n=5):
        """Combine le produit consulté (contenu) et le profil du client (collaboratif).
        Chaque score est normalisé en [0,1] AVANT la somme."""

        # Si l'export du notebook est présent, il fait autorité
        if self.reco_precalcule is not None:
            sous = self.reco_precalcule[self.reco_precalcule["Client_ID"] == client_id]
            if len(sous) > 0:
                out = []
                for _, r in sous.sort_values("Rang").head(top_n).iterrows():
                    info = self._info(r["Produit_ID"])
                    info.update({"produit_id": r["Produit_ID"],
                                 "score": float(r.get("Score_interet", 0)),
                                 "base": str(r.get("Base_sur", "—")),
                                 "interesse": str(r.get("Interesse", "—"))})
                    out.append(info)
                return out, "reco_top5.csv (export du notebook)"

        scores_collab = self.recommander_collaboratif(client_id, top_n=50)

        scores_contenu = pd.Series(dtype=float)
        if client_id in self.matrice.index:
            deja = list(self.matrice.columns[self.matrice.loc[client_id] > 0])
            bases = [produit_actuel] if produit_actuel else deja
            bases = [p for p in bases if p in self.sim_contenu.index]
            if bases:
                scores_contenu = self.sim_contenu.loc[bases].mean()
                scores_contenu = scores_contenu.drop(index=deja, errors="ignore")
                scores_contenu = scores_contenu[scores_contenu > 0] \
                    .sort_values(ascending=False).head(50)

        tous = scores_collab.index.union(scores_contenu.index)

        # Démarrage à froid
        if len(tous) == 0:
            secours = self.recommander_populaires(client_id, top_n=top_n)
            if len(secours) == 0:
                return [], "aucune donnée"
            ech = mettre_sur_echelle(secours)
            out = []
            for pid, s in ech.items():
                info = self._info(pid)
                info.update({"produit_id": pid, "score": round(100 * s * 0.3, 1),
                             "base": "Produits populaires", "interesse": "Peut-être"})
                out.append(info)
            return out, "démarrage à froid (best-sellers)"

        c1 = mettre_sur_echelle(scores_collab).reindex(tous, fill_value=0)
        c2 = mettre_sur_echelle(scores_contenu).reindex(tous, fill_value=0)
        final = (poids_collab * c1 + poids_contenu * c2) \
            .sort_values(ascending=False).head(top_n)

        out = []
        for pid, score in final.items():
            sources = []
            if pid in scores_collab.index:
                sources.append("Clients similaires")
            if pid in scores_contenu.index:
                sources.append("Produits similaires")
            note = round(100 * float(score), 1)
            info = self._info(pid)
            info.update({
                "produit_id": pid,
                "score": note,
                "base": " + ".join(sources) if sources else "—",
                "interesse": "Oui" if note >= 60 else ("Peut-être" if note >= 30 else "Faible"),
                "collab": round(100 * float(c1.get(pid, 0)), 1),
                "contenu": round(100 * float(c2.get(pid, 0)), 1),
            })
            out.append(info)
        return out, "moteur hybride en direct"

    # ══════════════════════════════════════════════════════════════
    #  Évaluation — Precision@5 contre la baseline best-sellers
    # ══════════════════════════════════════════════════════════════
    def evaluer(self, k=5):
        """Split 80/20 sur les interactions. C'est la première question du jury :
        « comment savez-vous que ça marche ? »"""
        rng = np.random.default_rng(0)
        clients = [c for c in self.matrice.index
                   if (self.matrice.loc[c] > 0).sum() >= 3]
        if len(clients) < 10:
            return None

        best_sellers = list(self.populaires.head(10).index)
        bons_sys = bons_pop = total = 0

        for c in clients[:200]:
            achats = list(self.matrice.columns[self.matrice.loc[c] > 0])
            rng.shuffle(achats)
            coupe = max(1, int(0.8 * len(achats)))
            passe, futur = achats[:coupe], set(achats[coupe:])
            if not futur:
                continue

            voisins = self.clients_similaires(c, nb=10)
            if voisins:
                scores = self.matrice.loc[voisins].mean().drop(index=passe, errors="ignore")
                proposes = set(scores.sort_values(ascending=False).head(k).index)
            else:
                proposes = set()
            populaires = set([p for p in best_sellers if p not in passe][:k])

            bons_sys += len(proposes & futur)
            bons_pop += len(populaires & futur)
            total += 1

        if total == 0:
            return None
        return {
            "clients_testes": total,
            "precision_systeme": round(bons_sys / (k * total), 4),
            "precision_baseline": round(bons_pop / (k * total), 4),
            "gain": round((bons_sys - bons_pop) / (k * total), 4),
        }

    # ── statistiques affichées dans l'interface ───────────────────
    def statistiques(self):
        return {
            "clients": int(len(self.matrice)),
            "produits": int(self.matrice.shape[1]),
            "interactions": int((self.matrice.values > 0).sum()),
            "densite_pct": round(100 * self.densite, 2),
            "paires_utiles": self.paires_utiles,
            "paires_totales": self.paires_totales,
            "paires_pct": round(100 * self.paires_utiles / self.paires_totales, 2),
            "termes_tfidf": self.n_termes,
            "achats_median": int(self.matrice.gt(0).sum(axis=1).median()),
            "ventes_simulees": self.ventes_simulees,
        }
