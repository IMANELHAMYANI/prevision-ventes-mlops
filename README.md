# Prévision des ventes par magasin et par rayon — projet MLOps (Sujet 21)

Prévoir chaque semaine les ventes de 54 magasins × 33 rayons (Favorita), et mesurer en dirhams le gain par rapport à la règle actuelle : commander la moyenne des 4 dernières semaines.

Cadrage complet : [docs/cadrage.md](docs/cadrage.md).

## État d'avancement

| Jalon | Contenu | État |
|---|---|---|
| J1 — Cadrage | 4 sources versionnées, fermetures et promos traitées, règle de référence chiffrée | en cours |
| J2 — Pipeline | variables, modèles, MLflow (15+ exécutions), FLAML, registre et alias | à venir |
| J3 — Service | FastAPI sécurisée, Docker, tests, Django, mobile, assistant | à venir |
| J4 — Soutenance | dérive, réentraînement hebdomadaire (Prefect), Node-RED, SHAP, fiche modèle | à venir |

## Structure

```
prevision-ventes/
├── params.yaml            tous les réglages (aucune valeur en dur dans le code)
├── dvc.yaml               pipeline : ingest_meteo, ingest_osm, ingest_change -> preparer -> reference
├── data/
│   ├── ref/               villes.csv (coordonnées), rayons.csv (hypothèses de prix) — suivis par Git
│   ├── raw/favorita/      données Kaggle — suivies par DVC
│   ├── raw/bam/           cours USD/MAD Bank Al-Maghrib — suivi par DVC
│   ├── external/          météo NASA POWER, OpenStreetMap — produits par le pipeline
│   ├── interim/           cours de change nettoyé
│   └── processed/         hebdo.parquet : table magasin × rayon × semaine
├── src/                   un script par étape
├── tests/                 pytest
├── reports/               rapport_donnees.json, reference.json, reference_par_rayon.csv
└── docs/                  cadrage, puis fiche modèle et architecture
```

## Installation (Windows PowerShell)

Prérequis : Python 3.12, Git, un compte Kaggle.

```powershell
cd prevision-ventes
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.in
pip freeze > requirements.txt
```

Si l'activation est refusée : `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned`, puis relancer `.venv\Scripts\Activate.ps1`.

`requirements.in` liste les dépendances directes. `requirements.txt` fige toutes les versions exactes : c'est lui qu'on utilise pour reconstruire l'environnement ailleurs (`pip install -r requirements.txt`).

## J1 pas à pas

### 1. Git et DVC

```powershell
git init
dvc init
git add .
git commit -m "J1 : structure du projet"
```

### 2. Données Favorita

Sur kaggle.com, ouvrir la compétition **Store Sales - Time Series Forecasting**, accepter le règlement (onglet *Rules*), puis *Data* > *Download All*. Dézipper dans `data\raw\favorita\` : on doit y trouver `train.csv`, `stores.csv`, `oil.csv`, `holidays_events.csv`, `transactions.csv` (et `test.csv`, `sample_submission.csv`, non utilisés).

Variante en ligne de commande, avec le jeton `kaggle.json` placé dans `$HOME\.kaggle\` :

```powershell
pip install kaggle
kaggle competitions download -c store-sales-time-series-forecasting -p data\raw\favorita
Expand-Archive data\raw\favorita\store-sales-time-series-forecasting.zip -DestinationPath data\raw\favorita
Remove-Item data\raw\favorita\store-sales-time-series-forecasting.zip
```

### 3. Cours USD/MAD de Bank Al-Maghrib

Sur bkam.ma, rubrique des marchés > marché des changes > cours de référence, relever le cours **USD/MAD** sur la période la plus large disponible, idéalement mars à août 2017 (la période de test). L'organisation du site peut changer : l'important est d'obtenir des dates et des cours réels.

Les enregistrer dans `data\raw\bam\usd_mad.csv` avec deux colonnes, séparées par `;` ou `,` :

```
Date;Cours
01/03/2017;10,1234
```

(valeur d'exemple, à remplacer par les vraies). Le script accepte la virgule décimale et les dates jour/mois/année.

Si la série ne couvre pas la période de test, le script prend la moyenne de toute la série et l'écrit dans le journal. On peut aussi fixer un taux dans `params.yaml` (`couts.taux_usd_mad`).

### 4. Versionner les données brutes

```powershell
dvc add data\raw\favorita data\raw\bam
git add data\raw\favorita.dvc data\raw\bam.dvc data\raw\.gitignore
git commit -m "J1 : donnees brutes Favorita et Bank Al-Maghrib versionnees"
New-Item -ItemType Directory -Force C:\dvcstore | Out-Null
dvc remote add -d local C:\dvcstore
git add .dvc\config
git commit -m "J1 : stockage DVC local"
```

### 5. Lancer le pipeline

`ingest_meteo` et `ingest_osm` ont besoin d'Internet au premier lancement, environ 1 à 3 minutes. Leurs résultats sont ensuite en cache.

```powershell
dvc repro
dvc metrics show
dvc dag
```

Ensuite, compléter les crochets de `docs/cadrage.md` avec `reports/reference.json`, puis :

```powershell
dvc push
git add .
git commit -m "J1 : pipeline de preparation et reference 4 semaines"
git tag j1
```

### 6. Démontrer le cache (soutenance)

```powershell
dvc repro            # rien n'a changé : toutes les étapes sont sautées
# modifier params.yaml : reference.nb_semaines: 6
dvc repro            # seule l'étape reference est rejouée ; météo, OSM et préparation viennent du cache
git checkout params.yaml
```

### 7. Tests

```powershell
python -m pytest -v
```

## Rejouer le projet sur un autre poste

```powershell
git clone <depot> ; cd prevision-ventes
python -m venv .venv ; .venv\Scripts\Activate.ps1
pip install -r requirements.txt
dvc pull      # récupère données et résultats depuis le stockage DVC
dvc repro     # tout est à jour : rien n'est recalculé
```
