# DataVision BI — Plateforme PFE

Site Flask branché sur l'entrepôt **dw_pfe**, intégrant les trois volets du projet :
dashboard Power BI, système de recommandation hybride, chatbot à architecture de fusion.

---

## Lancement

```bash
cd pfe
pip install -r requirements.txt
python app.py
```

→ **http://localhost:5000**

### Architecture de la chaîne

```
CSV source ──Talend──▶ sa_pfe ──Talend──▶ dw_pfe ──lecture──▶ Flask
cletntalendclient.csv  saclients          dimclients…        reco · chatbot · BI
        ▲
        └── une inscription entre ICI
```

Le site lit l'entrepôt et n'écrit jamais dedans. Les deux bases sont testées
séparément au démarrage.

Les deux sont testées séparément au démarrage. Quatre modes possibles :

| Mode | Condition | Inscription écrit dans |
|---|---|---|
| **SA + DW** | les deux bases répondent | `saclients` → `dimclients` → `webusers` |
| **DW seul** | staging absente | `dimclients` → `webusers` |
| **SA seule** | entrepôt absent | `saclients` → `webusers` |
| **CSV** | aucune base | `dimclients.csv` + `webusers.csv` |

L'entrepôt fait autorité en lecture : c'est lui qui porte les colonnes dérivées
(`genrehf`) et les clés techniques dont dépendent les jointures. La staging area
n'est lue que si la table manque côté DW.

Connexion par variables d'environnement (valeurs XAMPP par défaut) :

```bash
DB_HOST=localhost  DB_PORT=3306  DB_USER=root  DB_PASSWORD=
DB_NAME=dw_pfe     DB_SA_NAME=sa_pfe
```

Sous Windows avec un mot de passe root vide, il n'y a rien à configurer :
démarrez MySQL dans XAMPP et lancez `python app.py`. Le mode retenu s'affiche
dans la console et dans **Paramètres**, avec un schéma du flux.

### Si le site refuse de démarrer

```bash
python diagnostic.py
```

Le script interroge les deux bases en lecture seule, liste les tables avec leur
volumétrie, montre **les types Python réellement renvoyés par MySQL**, et déroule
la normalisation du prix valeur par valeur. Il indique à quelle étape la donnée
se perd.

Pour forcer le repli sur les CSV sans toucher à XAMPP :

```bash
set DB_NAME=absent && python app.py        # Windows
DB_NAME=absent python app.py               # macOS / Linux
```

### Réimporter depuis un dump

```bash
python importer_sql.py chemin/vers/00_dump_complet_dw_pfe.sql
```

Le convertisseur lit le dump comme du texte — pas besoin de serveur MariaDB.

---

## Deux espaces séparés

| Rôle | Compte | Mot de passe | Ouvre sur |
|---|---|---|---|
| **Admin** | `admin@pfe.tn` | `admin123` | Dashboard, qualité, évaluation |
| **Admin** | `jury@pfe.tn` | `jury123` | idem |
| **Client** | `olivie.mathieu@gmail.com` | `olivie123` | Boutique + chat flottant |
| **Client** | `lorraine.marques@gmail.com` | `lorraine123` | idem |

Un visiteur peut aussi **créer son compte** depuis `/inscription` — sa ligne
part dans le fichier source de Talend, pas directement dans l'entrepôt.

**498 comptes clients** — un par ligne de `dimclients`, avec leurs vrais e-mails.
407 ont un historique d'achat, 91 sont en démarrage à froid : leur refuser un
compte reviendrait à décider qu'un client n'existe que s'il a déjà acheté.

136 adresses sont accentuées (`océane.navarro@gmail.com`) alors que le mot de
passe dérivé ne l'est pas (`oceane123`). **Les deux formes fonctionnent** à la
connexion — le retrait des accents ne crée aucune collision sur ce jeu.
Convention : **mot de passe = prénom en minuscules sans accent + `123`**.
La liste complète est dans l'espace admin → **Comptes clients**, triée par volume
d'achats — les premiers donnent les meilleures démonstrations.

Seuls les clients ayant un historique reçoivent un compte : ouvrir une session sur
un profil vide donnerait du démarrage à froid et ne démontrerait rien.

Un client ne voit jamais le back-office ; l'API de recommandation refuse qu'il
consulte le profil d'un autre.

---

## Inscription d'un nouveau client

Le formulaire `/inscription` écrit à **deux endroits seulement** :

| Destination | Contenu | Pourquoi |
|---|---|---|
| **CSV source** (lu par Talend) | la ligne client | c'est l'entrée de la chaîne |
| `webusers` (base ou CSV) | e-mail + mot de passe **haché** | pour se connecter immédiatement |

Ni `saclients` ni `dimclients` ne sont touchées par le site.

**Pourquoi entrer par le fichier source.** Écrire directement dans `dimclients`
court-circuiterait l'architecture : l'entrepôt recevrait une ligne que sa source
ignore, et la prochaine exécution du job Talend l'écraserait. Le nouveau client
suit donc le même chemin que tous les autres — c'est le seul moyen de garantir
que l'entrepôt reste le reflet fidèle de ses sources.

**Pourquoi `webusers` séparée.** Une dimension se recharge à chaque ETL. Y stocker
un mot de passe mélangerait deux responsabilités et les comptes disparaîtraient au
prochain rechargement.

Chemin du fichier source, à adapter à votre poste :

```bash
set TALEND_CLIENTS_CSV=C:\Users\razan\Downloads\pfeclean\xlsx\cletntalendclient.csv
python app.py
```

Sans variable, le site écrit dans `data/source_clients.csv`.

**La ligne écrite imite les lignes existantes**, colonne par colonne : même
ordre, même format de date, mêmes codes de genre. Ce n'est pas du zèle — le
`tFileInputDelimited` déclare un pattern figé, et une seule ligne au mauvais
format interrompt le job **en cours de route**. La table cible reste alors à
moitié alimentée, sans que rien ne le signale ailleurs que dans la console
Talend.

Deux pièges concrets sur ce projet :

| Colonne | Piège | Ce que fait le site |
|---|---|---|
| `Date_Inscription` | vos lignes sont en `yyyy-MM-dd`, sans heure | détecte le format majoritaire du fichier et l'applique |
| `Genre` | le vocabulaire est `F/M/Homme/Femme/0/1` — **jamais `H`** | reprend un code déjà présent dans le fichier |

### Si le job Talend a échoué

```bash
python diagnostic.py --source     # liste les valeurs que le job rejetterait
python diagnostic.py --reparer    # les corrige, avec sauvegarde
```

Puis relancez `clientsa`, ensuite `dw`. La page **Paramètres** affiche la même
alerte en rouge dès qu'une ligne du fichier source pose problème.

Les identifiants sont attribués en prenant le maximum du fichier source **et**
des deux bases : sans cela, deux inscriptions entre deux exécutions du job
recevraient le même numéro.

**Après l'inscription**, le client peut se connecter immédiatement et reçoit des
recommandations de **démarrage à froid**. Lancez le job Talend `clientsa` puis
`dw` : au redémarrage du site, il rejoint les 407 autres.

Deux familles de comptes cohabitent, avec deux vérifications :

- **Clients importés** — mot de passe *dérivé* (prénom + 123), comparé en clair.
  C'est une commodité de démonstration, jamais un mécanisme d'authentification.
- **Clients inscrits** — mot de passe *haché* (`scrypt`), jamais stocké en clair
  ni affiché nulle part.

Après inscription, le nouveau client n'a aucun historique : ses recommandations
passent par le **démarrage à froid** (best-sellers), et l'interface l'indique.
C'est une bonne démonstration en soutenance — le chemin de repli se voit en direct.

---

## Ce qui tourne sur vos données réelles

| Volet | Chiffres |
|---|---|
| Catalogue | 200 produits · 5 catégories · 15 sous-catégories · 191 marques |
| Clients | 498 comptes · 407 avec historique · 91 en démarrage à froid |
| Ventes | 948 rattachées sur 1 000 · 407 clients actifs · 197 produits vendus |
| Magasins | 10 points de vente · 6 villes |
| Recommandation | **Precision@5 = 0,179** contre **0,009** pour la baseline best-sellers |
| Chatbot | **Fusion 80,6 %** contre 77,8 % pour la meilleure méthode isolée |
| Ablation | Retirer les règles coûte **46,8 points** — la brique centrale |

Deux résultats à mettre en avant. Sur la recommandation, le gain de 0,17 sur la
Precision@5 montre que la personnalisation bat largement un simple « top ventes ».
Sur le chatbot, la fusion dépasse chacune des méthodes prises isolément, et
l'étude d'ablation chiffre l'apport de chaque brique au lieu de l'affirmer.

---

## Pages

**Espace client** — `/boutique` avec recommandations personnalisées en tête (score
et base affichés), historique d'achat, catalogue filtrable, panier, et **chat flottant
en bas à droite**. `/mes-recommandations` détaille la décomposition collaboratif /
contenu de chaque score.

**Espace admin** — `/dashboard` (Power BI, catalogue, magasins, villes),
`/admin/qualite` (9 constats mesurés), `/admin/recommandations` (moteur explorable
avec curseur de pondération), `/admin/methodes` (banc d'essai des 5 méthodes),
`/admin/comptes`, `/admin/catalogue`, `/admin/parametres`.

---

## Power BI

Dans `app.py`, remplacez `POWERBI_URL` :

```python
POWERBI_URL = "https://app.powerbi.com/reportEmbed?reportId=XXX&autoAuth=true&ctid=YYY"
```

Power BI Service → **Fichier → Intégrer le rapport → Site web ou portail**.

---

## Ce que le site montre au jury

Le site n'enrobe pas le travail scientifique, il l'expose.

**Qualité des données.** Onze anomalies comptées sur vos tables, dont la cohérence
de volumétrie entre `sa_pfe` et `dw_pfe` : six encodages du
genre pour deux valeurs, quatre formats de date dans `dimproduits`, deux devises
mélangées dans la colonne prix, 52 ventes rattachées à un client inexistant. Chaque
constat indique le traitement appliqué **et pourquoi**. Ce qui n'a pas pu être corrigé
est signalé comme tel.

**Chatbot explicable.** Chaque réponse affiche la voie empruntée par le routeur avec
le score de similarité et le seuil franchi. Tapez « quelle est la capitale du Japon » :
le badge *Refus explicite* apparaît avec la mention « hors du vocabulaire du domaine ».

**Recommandations traçables.** Barre bicolore décomposant collaboratif et contenu,
base affichée (« Clients similaires + Produits similaires »), curseur de pondération
qui montre l'effet du mélange en direct.

**Évaluation honnête.** Precision@5 contre baseline, et une section « Limites assumées »
qui reprend vos propres réserves : calibration du seuil sur le jeu de test, absence
d'avis clients, historique court.

---

## Cas de démonstration

| Question au chatbot | Attendu |
|---|---|
| `combien de produits en promotion ?` | Voie **Règles** — calcul exact |
| `montre-moi des casques` | Les 12 casques, pas les 34 produits électroniques |
| `combien de marques` | 191 marques — pas un seul fournisseur |
| `prix moyen des écrans` | Voie **Règles**, bonne sous-catégorie |
| `je cherche une cafetière` | **Refus honnête** : absent du catalogue |
| `quelle est la capitale du Japon ?` | **Refus** — hors périmètre |
| `quels sont vos délais de livraison ?` | Voie **FAQ** avec score |

---

## Structure

```
pfe/
├── app.py                  routes Flask, routage par rôle, API JSON
├── importer_sql.py         dump MariaDB → CSV
├── diagnostic.py           inspection des bases quand rien ne démarre
├── engine/
│   ├── db.py               connexion MariaDB, repli CSV, table webusers
│   ├── data_loader.py      chargement, normalisation, repli démo
│   ├── users.py            comptes, inscription, vérification du mot de passe
│   ├── chatbot.py          règles, sémantique, routeur de fusion
│   ├── recommender.py      contenu, collaboratif, hybride, évaluation
│   └── qualite.py          audit chiffré de l'entrepôt
├── templates/              base + client_base, 14 pages
├── static/css/main.css     thème bleu ciel, mode jour/nuit
└── data/                   CSV de l'entrepôt
```

---

## Avant la soutenance

- [ ] Renseigner `POWERBI_URL`
- [ ] Déposer `comparaison_methodes.csv` (§6 du notebook chatbot) dans `data/`
- [ ] Déposer `feedbacks.csv` si vous voulez enrichir le filtrage par contenu
- [ ] Adapter les 20 réponses de la FAQ (`engine/data_loader.py`)
- [ ] Changer `app.secret_key` et passer `debug=False`
