# Agent de maintenance prédictive

Chaîne complète : capteurs simulés → détection de dérive → estimation de la RUL → planification → ordre de travail GMAO.
Brief détaillé : [`docs/PROJET_MAINTENANCE_PREDICTIVE.md`](docs/PROJET_MAINTENANCE_PREDICTIVE.md).

| Jalon | État |
|---|---|
| 1. Cadrage (parc, schéma, docker-compose) | ✅ |
| 2. Données (générateur, MQTT, ingestion, prétraitement) | ✅ |
| 3. Détection d'anomalies | à venir |

## Prérequis

- Docker Desktop (démarré)
- [`uv`](https://docs.astral.sh/uv/) — installe Python 3.12 pour le projet

## Démarrage rapide

```bash
make install                      # Python 3.12 + dépendances
make up                           # stack complète : Mosquitto, TimescaleDB, Grafana, ingestion
make generate                     # 60 jours × 6 machines, nouvelle graine
make replay                       # diffuse le dernier run via MQTT (~3 min)
make evaluate                     # évalue le prétraitement contre les labels
```

Puis ouvrir Grafana sur <http://localhost:3000> → tableau de bord « État du parc ».

| Service | Adresse |
|---|---|
| Mosquitto (MQTT) | `localhost:1883` |
| TimescaleDB | `localhost:5433` (5433 pour ne pas gêner un PostgreSQL local) |
| Grafana | <http://localhost:3000> |
| Ingestion | conteneur `ingestion` (`docker compose logs -f ingestion`) |

Autres commandes : `make test`, `make test-integration` (stack démarrée), `make lint`, `make eda` (notebook), `make down`, `make reset` (supprime les volumes).

## Données synthétiques

Le parc est défini dans [`config/fleet.yaml`](config/fleet.yaml) : 6 machines (2 pompes, 2 moteurs, 2 compresseurs) sur 2 lignes, leurs scénarios de panne, leurs pièces et leur planning.

```bash
uv run python -m simulator.generate                                   # nouvelle graine
uv run python -m simulator.generate --seed 42 --end "2026-12-08 12:00" # rejoue un run à l'identique
uv run python -m simulator.generate --mode trajectories --n 50        # trajectoires jusqu'à la panne (RUL)
```

Chaque run (`data/raw/<run_id>/`) contient `clean.parquet` (vérité terrain), `corrupted.parquet` (messages diffusés), `labels.parquet` (défauts injectés) et `meta.json` (graine, dates de dérive et de panne).

Défauts injectés : pics, valeurs impossibles, messages perdus, capteur déconnecté, capteur figé, dérive de calibration, horodatages aberrants, doublons.

## Architecture des données

```
simulator.generate ─▶ data/raw/<run> ─▶ simulator.stream ─MQTT─▶ ingestion (conteneur)
                                                                    │ validation (schéma, bornes, horloge)
                                                                    ▼
                                                        TimescaleDB: telemetry, ingestion_rejects
                                                                    │
                                                  preprocessing.clean (pics, figé, dérive, lacunes)
```

`preprocessing.evaluate` rejoue l'ingestion hors ligne (même code) et mesure précision, rappel, fausses alertes et erreur d'imputation par type de défaut.

## Structure

```
config/          parc, simulation, défauts (fleet.yaml)
common/          configuration validée (Pydantic), paramètres .env
db/              schéma SQL, migrations, seed
simulator/       physique des machines, injection de défauts, générateur, diffusion MQTT
ingestion/       règles de validation (pures) + service MQTT → TimescaleDB
preprocessing/   nettoyage + évaluation contre les labels
ml/notebooks/    exploration (notebook généré par build_eda_notebook.py)
infra/           configuration Mosquitto et Grafana
tests/           tests unitaires et d'intégration
```
