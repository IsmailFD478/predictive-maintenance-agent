> **Archive historique avant l'intégration du 17/12/2026.** Pour toute installation, suivre [le guide Windows commun](SCANIA_WINDOWS.md). Les commandes et résultats ci-dessous sont conservés pour la traçabilité.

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

Limites constatées lors de ce premier passage, et suite donnée :

- Les brouillons **sont écrits dès la proposition** (table `drafts`) : c'est voulu, le
  brouillon est la proposition ; seule la table `orders` attend la validation humaine.
- Un **même jeton** autorisait proposition et approbation, et le nom de l'approbateur était
  déclaratif → **corrigé**, voir la section suivante.
- Le statut du brouillon restait `PENDING_HUMAN_APPROVAL` après approbation → **corrigé**.
- Agent déterministe (`DETERMINISTIC_LANGGRAPH_NO_LLM`), GMAO simulée en SQLite : aucune
  GMAO réelle. C'est un choix : aucun modèle préentraîné ni LLM (exigence du professeur).

Les preuves `gmao/00` à `gmao/04` ont été produites avec la version précédente de l'API et du
script (commit `5b9d7ea`). Le script actuel cible les droits séparés.

### Droits séparés (seconde réception, 13/12/2026)

Correction : `SCANIA_WRITE_TOKEN` ne donne plus que le droit de **proposition** (agent) ;
les approbateurs humains sont listés dans `SCANIA_APPROVERS` (`NOM=sha256(jeton)`), et
l'approbateur enregistré est **identifié par le serveur** à partir du jeton. Après
approbation, le brouillon passe à `APPROVED` (avec `order_id`, approbateur, horodatage).
Tests unitaires : 48 réussis (41 existants inchangés + 7 nouveaux).

Réception sur un **nouveau** conteneur isolé `scania-gmao-roles` (port 8023, image
`scania-maintenance-api:roles-20261213` construite à part, volume
`scania-gmao-roles-20261213`, deux jetons jetables hors dépôt). L'API principale (8002),
son image et son volume `scania-orders` sont inchangés. Preuves : `gmao/10` à `gmao/13`.

| Contrôle | Résultat |
|---|---|
| Proposition sans jeton, jeton faux ou **jeton d'approbateur** | 403, rien écrit |
| Approbation avec le **jeton de l'agent** | 403 |
| Nom déclaré différent de l'approbateur du jeton (`SOMEONE_ELSE`, blanc) | 403 |
| Brouillon `MONITOR`, créneau passé seul, inconnu, nom vide | 409, 409, 404, 422 ; 0 ordre |
| Validation humaine | 1 ordre `OPEN`, approbateur `DEMO_APPROVER` déduit du jeton |
| Approbation rejouée (sans nom ou nom correct) | même ordre, pas de doublon |
| Proposition rejouée après approbation | même `draft_id`, statut `APPROVED`, `order_id` renseigné |
| 8 approbations concurrentes d'un nouveau brouillon | 8 × 200, un seul ordre |

Limite restante : l'authentification repose sur des jetons partagés statiques (pas de
comptes utilisateurs, d'expiration ni de révocation) ; suffisant pour une GMAO de
démonstration, pas pour un usage réel.

Commandes du premier passage (le fichier de jeton est créé hors du dépôt) ; pour les droits
séparés, fournir au conteneur `SCANIA_WRITE_TOKEN` et `SCANIA_APPROVERS`, et au script un fichier
contenant `SCANIA_WRITE_TOKEN` et `SCANIA_APPROVER_TOKEN`, avec `--base`/`--container` adaptés :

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
