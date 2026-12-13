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
- Les écritures GMAO mock (`SCANIA_WRITE_TOKEN`) n'ont pas été testées dans Docker.
- La sélection `artifacts/scania-docker/selection.json` et le registre Docker
  (volume `scania-maintenance_scania-tracking`) ne sont pas suivis par DVC.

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
