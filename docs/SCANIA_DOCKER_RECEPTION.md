# SCANIA — réception du déploiement Docker de démonstration (13 décembre 2026)

Déploiement du modèle v1 **existant** (aucun réentraînement ; le service `trainer` n'a pas
été lancé). Preuves brutes : `reports/scania-docker/` (journaux 01 à 08).
**Cette réception vérifie le déploiement, pas les performances** : le modèle reste
`RESEARCH_ONLY` (AP de validation 0,0723, promotion refusée, voir SCANIA_RESULTATS_INITIAL.md).

## Environnement

Windows 11 Pro 10.0.26300, Docker Desktop 4.66.1 (moteur 29.3.1, VM ≈ 3,7 Go), WSL 2.6.3.
Image `scania-maintenance-api` construite depuis `scania/requirements.lock` :
scikit-learn 1.8.0, MLflow 3.18.1, joblib 1.5.3, NumPy 2.3.5, identiques à `.venv-scania`.

Incident préalable : Docker Desktop refusait de démarrer (socket périmé
`%LOCALAPPDATA%\Docker\run\dockerInference`, erreur Windows 1920, après un arrêt brutal
le 11/12). Corrigé par l'utilisatrice en renommant le dossier `run` (rien supprimé).

## Résultats

| Contrôle | Résultat |
|---|---|
| Fichiers V1/V2/ablation, données brutes, `scania-mlflow.db` | inchangés avant/après (md5, SHA-256) |
| `mlflow` (port hôte 5003) | `healthy`, `/health` = OK |
| Import `scania.import_model` | version **1** renvoyée par MLflow Docker, run `e90053d8…` |
| SHA-256 téléchargé depuis MLflow Docker | `c78adf5a…` = source (run Windows `5db3393c…`), vérifié par le script et indépendamment |
| Provenance (tags du run) | run, version et SHA-256 source, commit Git, empreinte DVC vérifiée, `import_kind=copy_of_existing_model_no_retraining` |
| Métriques | 9 métriques de validation **recopiées** (`copied_source_metric.*`) ; aucune métrique MLflow calculée (`metrics_computed_during_import=none`) |
| Alias / statut | aucun alias ; `RESEARCH_ONLY` |
| Relance de l'import | version 1 réutilisée, sélection inchangée (idempotent) |
| `api` (port hôte 8002) | `healthy`, `/health` → `model_version: "1"` ; volume `/models` en lecture seule (`artifacts/scania-docker`) |
| `/predict`, 5 historiques de validation | probabilités **identiques** à l'API locale (8012, registre Windows) : écart absolu 0 ; tolérance annoncée 1e-9 |
| Garde-fous | `/agent/proposals` sans jeton → 503 ; schéma de capteurs invalide → 422 |

Véhicules comparés : les 5 premiers véhicules complets du fichier
`validation_operational_readouts.csv`, dans l'ordre du fichier, sans lecture d'étiquettes
(IDs 10, 16, 18, 23, 45 ; 20 à 102 relevés). Ni le test officiel ni le holdout n'ont été lus.

## Points ouverts

- Le conteneur MLflow consomme environ 2,2 Go sur les 3,7 Go de la VM Docker : serré sur
  une machine de 8 Go.
- Le workflow CI n'est pas vérifié (nécessite un push).
- Écritures GMAO mock : vérifiées dans Docker le 13/12, voir la section suivante.
- La sélection `artifacts/scania-docker/selection.json` et le registre Docker
  (volume `scania-maintenance_scania-tracking`) ne sont pas suivis par DVC.

## Parcours agent → proposition → validation humaine → ordre de travail (GMAO mock)

Vérifié le 13/12/2026 sur une **API Docker de test isolée** : conteneur `scania-gmao-test`
(même image, même modèle v1 importé, `/models` en lecture seule), port 8022, volume dédié
`scania-gmao-test-20261213`, base `orders-test.db`. Le jeton d'écriture était jetable,
gardé hors du dépôt et jamais journalisé. Le service `api` et son volume `scania-orders`
n'ont pas été touchés (SHA-256 de `orders.db` identique avant/après).
Preuves : `reports/scania-docker/gmao/`. **Test du parcours et de ses garde-fous, pas de la
qualité du modèle** (RESEARCH_ONLY).

Données de démonstration : historiques de `validation_operational_readouts.csv` sans
étiquettes, parcourus dans l'ordre du fichier jusqu'à trouver un véhicule au-dessus du seuil
0,93 (véhicule 726, risque 0,955, 105 véhicules parcourus) et un en dessous (véhicule 10).
Créneaux et échéance : saisis manuellement (`DEMONSTRATION_MANUAL`).

| Contrôle | Résultat |
|---|---|
| Authentification | proposition sans jeton ou avec un jeton faux → 403 ; approbation sans jeton ou jeton faux → 403 ; rien écrit |
| `/predict` (105 appels) | aucune écriture |
| Proposition | brouillon `PENDING_HUMAN_APPROVAL`, `INSPECTION_REVIEW`, créneau futur retenu (le créneau passé est écarté) ; **0 ordre de travail** |
| Proposition rejouée | même `draft_id` (empreinte du contenu), pas de doublon |
| Refus | brouillon `MONITOR` → 409 ; créneau passé seul (`HUMAN_SCHEDULING_REQUIRED`) → 409 ; brouillon inconnu → 404 ; approbateur vide → 422, blanc → 409 ; toujours 0 ordre |
| Validation humaine nommée | 1 ordre `OPEN` (`MOCK-e674a426…`), approbateur et horodatage enregistrés |
| Approbation rejouée (même ou autre nom) | même ordre, approbateur d'origine conservé, pas de doublon |
| 8 approbations concurrentes d'un nouveau brouillon | 8 × 200, un seul ordre |
| Redémarrage du conteneur | 4 brouillons et 2 ordres conservés |

Limites constatées (non corrigées) :

- Les brouillons **sont écrits dès la proposition** (table `drafts`) ; seule la table `orders`
  attend la validation humaine.
- Un **même jeton** autorise la proposition et l'approbation : la validation humaine est une
  étape séparée et nommée, mais l'identité de l'approbateur est déclarative (pas de rôle ni
  d'authentification distincte).
- Le statut du brouillon reste `PENDING_HUMAN_APPROVAL` après création de l'ordre ; l'état
  approuvé se lit dans `orders`.
- Agent déterministe (`DETERMINISTIC_LANGGRAPH_NO_LLM`), GMAO simulée en SQLite : aucune
  GMAO réelle.

Commandes (le fichier de jeton est créé hors du dépôt, par exemple dans un dossier temporaire) :

```powershell
docker volume create scania-gmao-test-20261213
docker run -d --name scania-gmao-test --network scania-maintenance_default -p 127.0.0.1:8022:8000 --env-file <fichier-jeton-hors-depot> -e MLFLOW_TRACKING_URI=http://mlflow:5000 -e SCANIA_SELECTION=/models/selection.json -e SCANIA_DB=/state/orders-test.db -v "${PWD}\artifacts\scania-docker:/models:ro" -v scania-gmao-test-20261213:/state scania-maintenance-api uvicorn scania.api:app --host 0.0.0.0 --port 8000
.\.venv-scania\Scripts\python.exe scripts\scania_gmao_acceptance.py --token-file <fichier-jeton-hors-depot>
```

Le script exige une base de test vide : pour le rejouer, utiliser un nouveau volume.
Depuis Git Bash, préfixer `docker run` par `MSYS_NO_PATHCONV=1` (premier lancement raté pour
cette raison, journal `gmao/00-first-start-failed.log`).

## Commandes de réception

```powershell
docker compose -f compose.scania.yml config --quiet
docker compose -f compose.scania.yml build mlflow api
docker compose -f compose.scania.yml up -d --wait mlflow
.\.venv-scania\Scripts\python.exe -m scania.import_model check
.\.venv-scania\Scripts\python.exe -m scania.import_model import --target-uri http://localhost:5003 --selection-uri http://mlflow:5000 --out artifacts/scania-docker
docker compose -f compose.scania.yml up -d --wait api
curl.exe -sS http://localhost:8002/health
# API locale de référence (autre terminal) :
.\.venv-scania\Scripts\python.exe -m uvicorn scania.api:app --host 127.0.0.1 --port 8012
.\.venv-scania\Scripts\python.exe scripts\scania_docker_acceptance.py --n 5
```

Arrêt sans perte (conserve volumes et registre Docker) :
`docker compose -f compose.scania.yml stop`. Ne pas utiliser `down -v`.
