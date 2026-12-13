# Prévision des ventes par magasin et par rayon : projet MLOps (Sujet 21)

Chaque semaine, le projet prévoit les ventes de **54 magasins × 33 rayons** (enseigne Favorita, Équateur) et en déduit la **quantité à commander** par rayon. Le gain est chiffré en dirhams par rapport à la règle actuelle de l'enseigne : commander la moyenne des 4 dernières semaines.

Le cadrage complet se trouve dans [docs/cadrage.md](docs/cadrage.md).

## Résultats (version 3, en service)

Les résultats sont mesurés sur **23 semaines de test** (mars à août 2017), que le modèle n'a jamais vues pendant l'entraînement ni pendant le réglage.

| | Règle actuelle (moyenne 4 semaines) | Modèle | Écart |
|---|---|---|---|
| Erreur de prévision (WAPE) | 9,03 % | **7,73 %** | −14,4 % |
| Coût des ruptures et invendus, prévision seule | 48,6 M MAD | 44,5 M MAD | −8,5 % |
| Coût avec la commande conseillée (coefficients par rayon) | 48,6 M MAD | **30,2 M MAD** | −37,8 %, soit environ **41,5 M MAD par an** |

Les prix et les marges par rayon (`data/ref/rayons.csv`) sont des **hypothèses**, car l'enseigne ne publie pas ses prix. Le gain de la commande conseillée dépend surtout du coût de stockage supposé (2 % par semaine pour les produits non périssables). Les montants en dirhams donnent donc un ordre de grandeur. La baisse de l'erreur de prévision, elle, ne dépend d'aucune hypothèse.

## Architecture

```mermaid
flowchart LR
  subgraph Données["Données (DVC)"]
    F[Favorita<br/>ventes, promos, fériés]
    N[NASA POWER<br/>météo de 22 villes]
    O[OpenStreetMap<br/>commerces]
    B[Bank Al-Maghrib<br/>USD/MAD]
  end
  F & N & O & B --> P[preparer<br/>fermetures, promos, semaines]
  P --> V[features<br/>45 variables sans fuite]
  V --> E[entrainer<br/>LightGBM, cible ratio<br/>+ coefficients de commande]
  E -->|exécutions, métriques| M[(MLflow<br/>registre : champion,<br/>challenger, precedent)]
  M --> X[exporter<br/>champion vers l'API]
  X --> A[API FastAPI<br/>Docker, clé, limite de débit]
  A --> W[Site Django<br/>+ assistant]
  A --> T[Application Flutter<br/>+ assistant hors ligne]
```

## Outils utilisés, par TP

| Besoin | Outil |
|---|---|
| Versionner données et pipeline, cache des étapes | **DVC** (`dvc.yaml`, `params.yaml`) |
| Suivre les expériences, registre de modèles, alias | **MLflow** (plus de 40 exécutions, alias `champion`, `challenger`, `precedent`) |
| Recherche automatique de modèle | **FLAML** (AutoML, budget de 300 s) |
| Modèle | **LightGBM** (cible = ventes / niveau de référence) |
| Service de prédiction | **FastAPI** + pydantic (clé d'API, validation, limite de débit, CORS) |
| Conteneur et orchestration | **Docker** (image slim, utilisateur non root, aucun secret, contrôle de santé) et **Kubernetes** (kind : 2 replicas, mise à jour progressive, retour arrière) |
| Interface web | **Django** (tableau de bord, prévision, bon de commande, historique, assistant) |
| Application mobile | **Flutter** (mêmes écrans et même design que le site, copie hors ligne) |
| Assistant sans modèle de langage | TF-IDF sur une base de connaissances de 19 sujets, et règles pour les questions sur les données |
| Orchestration, réentraînement hebdomadaire | **Prefect** (planification `0 6 * * 1`, champion contre challenger en observation) |
| Surveillance de la dérive | PSI et KS (`src/derive.py`), alertes vers Node-RED |
| Tests | **pytest** (27), tests Django (13), `flutter test` (24) |

## Lancer le projet (Windows PowerShell)

Prérequis : Python 3.12, Git, Docker Desktop, Flutter 3.50 ou plus récent.

### 1. Environnement et données

```powershell
git clone https://github.com/IMANELHAMYANI/prevision-ventes-mlops.git prevision-ventes
cd prevision-ventes
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
dvc pull        # données et résultats depuis le stockage DVC
dvc repro       # tout est à jour : aucune étape n'est recalculée
python -m pytest -v
```

### 2. MLflow : expériences et registre

```powershell
mlflow server --backend-store-uri sqlite:///mlflow.db --workers 1
```

L'interface est sur http://localhost:5000. Les commandes utiles :

```powershell
python -m src.experiences            # comparaison des modèles (expérience j2-comparaison)
python -m src.automl                 # FLAML
dvc repro entrainer                  # modèle final, enregistré en challenger
python -m src.promouvoir --statut    # versions et alias
python -m src.promouvoir             # promeut le challenger s'il fait mieux que le champion
python -m src.promouvoir --retour-arriere
```

### 3. API dans Docker

Le fichier `.env`, à la racine et **jamais versionné**, contient la clé :

```
CLES_API=<une longue clé aléatoire>
LIMITE_PAR_MINUTE=120
```

```powershell
python -m src.exporter                     # copie le champion dans api/artefacts/
docker build -t prevision-api:v3 .
docker run -d --name prevision-api -p 8001:8001 --env-file .env prevision-api:v3
curl http://localhost:8001/health
python scripts\mesurer_latence.py          # p50, p95, p99 (rapport : reports/latence.json)
```

La documentation interactive de l'API se trouve sur http://localhost:8001/docs.

### 4. Site web

```powershell
cd web
python manage.py migrate
python manage.py runserver 8000
```

Le site est sur http://localhost:8000. Il lit la clé d'API dans `../.env`.

### 5. Application mobile

```powershell
cd mobile
$cle = ((Get-Content ..\.env | Select-String '^CLES_API=').ToString() -split '=', 2)[1]
flutter test
flutter build web --dart-define=CLE_API=$cle
python -m http.server 8082 --directory build\web
```

L'application est sur http://localhost:8082. Sur un ordinateur, elle s'affiche au format d'un téléphone.

Pour l'ouvrir sur un téléphone du même réseau Wi-Fi, il faut ajouter `--dart-define=URL_API=http://<adresse du PC>:8001` et autoriser `http://<adresse du PC>:8082` dans `ORIGINES_WEB` (fichier `.env`).

## Déploiement sur Kubernetes (kind)

Les manifestes sont dans `k8s/` : un espace de noms `prevision`, un Deployment de 2 replicas (mise à jour progressive sans coupure, contrôles de santé, utilisateur non root, système de fichiers en lecture seule) et un Service. La clé d'API n'est écrite dans aucun fichier : elle est créée comme Secret Kubernetes à partir de `.env`.

```powershell
python -m src.exporter                                   # champion du registre -> api/artefacts/
docker build -t prevision-api:v7 .
kind load docker-image prevision-api:v7 --name tp-mlops  # l'image entre dans le cluster, sans registre
kubectl apply -f k8s/namespace.yaml
kubectl -n prevision create secret generic prevision-api-env --from-env-file=.env
kubectl apply -f k8s/
kubectl -n prevision rollout status deployment/prevision-api
kubectl -n prevision port-forward service/prevision-api 8001:8001   # meme adresse que Docker
```

Démonstration : `kubectl -n prevision scale deployment/prevision-api --replicas=3`, suppression d'un pod (il est recréé), `kubectl -n prevision rollout undo deployment/prevision-api` (retour à la version précédente).

## Traitement des points imposés par le sujet

- **Fermetures** : chaque jour manquant ou sans vente reçoit une cause (`absent_fichier`, `zero_ventes`, `avant_ouverture`). Le modèle reçoit le nombre de jours ouverts de la semaine, et une semaine fermée donne une commande de zéro.
- **Promotions** : le modèle reçoit le nombre d'articles en promotion de la semaine prévue et de la suivante. L'écran de prévision permet de tester une autre hypothèse de promotion.
- **Gain en dirhams** : le coût des ruptures (marge perdue) et des invendus (perte pour le frais, stockage pour le reste) est calculé dans `src/couts.py` pour la règle actuelle et pour le modèle, sur les mêmes semaines.
- **Réentraînement hebdomadaire** : voir la section suivante.

## Réentraînement hebdomadaire automatique (Prefect)

Favorita s'arrête en août 2017 : le cycle est **rejoué** semaine après semaine à partir du 5 juin 2017. Une horloge (`reports/reentrainement/horloge.json`) donne le lundi « d'aujourd'hui », et rien de postérieur n'est utilisé.

Chaque lundi à 6 h (heure du Maroc), le flux `reentrainement-hebdomadaire` enchaîne :

1. **Données** : la semaine écoulée est chargée et contrôlée (lignes manquantes, ventes négatives ou absentes). Si les données sont invalides, le cycle s'arrête, envoie une alerte, et rien n'est appris ni déployé.
2. **Dérive** : PSI et KS sur 10 variables, entre les 52 dernières semaines apprises par le champion et la nouvelle semaine, et erreur du champion sur cette semaine (`src/derive.py`).
3. **Champion contre challenger** : le challenger appris le lundi précédent est resté **en observation** (pas servi). Les deux modèles sont comparés sur la semaine écoulée, qu'aucun des deux n'a vue. Le challenger n'est promu que s'il coûte moins cher en ruptures et invendus, avec un biais de moins de 10 %.
4. **Déploiement** : en cas de promotion, l'ancien champion devient `precedent`, le nouveau est exporté vers l'API, puis le conteneur est relancé.
5. **Nouveau challenger** : un modèle est appris sur toutes les semaines connues, enregistré dans MLflow (expérience `j4-reentrainement`) et mis en observation jusqu'au lundi suivant.
6. **Rapport** : `reports/reentrainement/<date>.json`, `historique.csv`, un résumé dans Prefect, et une notification à Node-RED.

```powershell
pip install prefect
prefect server start                                   # interface : http://127.0.0.1:4200
# dans un autre terminal
prefect config set PREFECT_API_URL=http://127.0.0.1:4200/api
python -m flows.reentrainement --remettre              # horloge au 5 juin 2017
python -m flows.reentrainement --semaines 3            # trois lundis d'affilée
python -m flows.reentrainement --incident              # chargement raté simulé : cycle arrêté, alerte
python -m flows.reentrainement --planifier             # se lance seul chaque lundi à 6 h
python -m src.promouvoir --retour-arriere              # revenir à la version précédente
```

Pour que l'API serve chaque nouveau champion sans reconstruire l'image, le conteneur lit les artefacts dans un volume :

```powershell
docker run -d --name prevision-api -p 8001:8001 --env-file .env -v "${PWD}\api\artefacts:/app/api/artefacts:ro" prevision-api:v3
```

## Sécurité et données personnelles

- La clé d'API se trouve uniquement dans `.env`, ignoré par Git et exclu de l'image Docker. L'application mobile la reçoit à la compilation (`--dart-define`).
- Les données sont versionnées par DVC et ne sont pas sur GitHub.
- Aucune donnée personnelle n'est traitée : les ventes sont agrégées par magasin et par rayon (loi 09-08).

## Structure

```
prevision-ventes/
├── params.yaml        tous les réglages (aucune valeur en dur dans le code)
├── dvc.yaml           pipeline : ingestion -> preparer -> features -> entrainer, reference
├── configs/           liste des expériences comparées
├── data/ref/          villes.csv, rayons.csv (hypothèses de prix), suivis par Git
├── src/               un script par étape, modèles, coûts, promotion, export
├── api/               service FastAPI
├── web/               site Django et assistant
├── mobile/            application Flutter
├── tests/             tests pytest (données, absence de fuite, API)
├── scripts/           mesure de latence, dépendances de l'image
├── reports/           métriques, prédictions de test, latence
└── docs/              cadrage, puis fiche modèle et architecture
```

## Avancement

| Jalon | Contenu | État |
|---|---|---|
| J1 : cadrage | 4 sources versionnées, fermetures et promotions, règle de référence chiffrée | fait (tag `j1`) |
| J2 : pipeline | 45 variables, plus de 40 exécutions MLflow, FLAML, registre et alias | fait (tag `j2`) |
| J3 : service | API sécurisée, Docker, tests, site Django, application Flutter, assistant | fait |
| J4 : soutenance | dérive et réentraînement hebdomadaire (Prefect) faits ; Node-RED, SHAP, Fairlearn, fiche modèle | en cours |
