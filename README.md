> **Chaîne actuelle : données réelles SCANIA Component X (prototype de recherche)** : voir [le guide Windows et les limites](docs/SCANIA_DEMARRAGE.md), [les résultats v1](docs/SCANIA_RESULTATS_INITIAL.md) et [l'expérience v2](README_SCANIA_V2.md). Le reste de ce README décrit la **version synthétique historique** (jalons 1 à 3) ; ses résultats restent séparés et ne valident pas les modèles SCANIA.

# Agent de maintenance prédictive

Chaîne complète : capteurs simulés → détection de dérive → estimation de la RUL → planification → ordre de travail GMAO.
Brief détaillé : [`docs/PROJET_MAINTENANCE_PREDICTIVE.md`](docs/PROJET_MAINTENANCE_PREDICTIVE.md).

| Jalon | État |
|---|---|
| 1. Cadrage (parc, schéma, docker-compose) | ✅ |
| 2. Données (générateur, MQTT, ingestion, prétraitement) | ✅ |
| 3. Détection d'anomalies (profil sain, score z + EWMA, MLflow, scorer continu) | ✅ — [résultats](docs/resultats_jalon3.md) |
| 4. Estimation de la RUL | à venir |

## Prérequis

- Docker Desktop (démarré)
- [`uv`](https://docs.astral.sh/uv/) — installe Python 3.12 pour le projet

## Démarrage rapide

```bash
make install                      # Python 3.12 + dépendances
make up                           # stack complète : Mosquitto, TimescaleDB, Grafana, ingestion, MLflow, scorer
make generate                     # 60 jours × 6 machines, nouvelle graine
make replay                       # diffuse le dernier run via MQTT (~3 min)
make evaluate                     # évalue le prétraitement contre les labels
make train                        # entraîne les modèles d'anomalie, versionnés dans MLflow
make score                        # score tout l'historique (le scorer continu prend le relais)
```

Comparaison des détecteurs : `make anomaly-eval SEEDS=20` (≈ 5 min), notebook : `make eda-anomaly`.

Puis ouvrir Grafana sur <http://localhost:3000> → tableau de bord « État du parc ».

| Service | Adresse |
|---|---|
| Mosquitto (MQTT) | `localhost:1883` |
| TimescaleDB | `localhost:5433` (5433 pour ne pas gêner un PostgreSQL local) |
| Grafana | <http://localhost:3000> |
| Ingestion | conteneur `ingestion` (`docker compose logs -f ingestion`) |
| MLflow (expériences, registre des modèles) | <http://localhost:5001> |
| Scorer d'anomalies | conteneur `anomaly-scorer` (toutes les 5 min) |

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

## Détection d'anomalies

```
télémétrie ─▶ nettoyage ─▶ indicateurs (fenêtres 1 h, pas 10 min, régime établi)
           ─▶ profil sain (résidus de charge/heure, scores z robustes)
           ─▶ score z ─▶ écrêtage + EWMA ─▶ seuil, persistance, hystérésis, sévérité
           ─▶ anomaly_scores (chaque fenêtre) + anomalies (alertes machine / défauts capteur)
```

Un modèle par machine, versionné dans MLflow (`anomaly-<machine>`, alias `production`) et chargé par version par le scorer. Sur 20 graines : 100 % des machines franchement dégradées détectées, ~15 jours avant la panne, 0,03 fausse alerte par machine et par mois, aucune alerte machine sur un capteur défaillant. Détails, comparaison avec Isolation Forest et autoencodeur, limites : [`docs/resultats_jalon3.md`](docs/resultats_jalon3.md).

## Structure

```
config/          parc, simulation, défauts (fleet.yaml)
common/          configuration validée (Pydantic), paramètres .env
db/              schéma SQL, migrations, seed
simulator/       physique des machines, injection de défauts, générateur, diffusion MQTT
ingestion/       règles de validation (pures) + service MQTT → TimescaleDB
preprocessing/   nettoyage + évaluation contre les labels
ml/features/     indicateurs par fenêtre glissante
ml/anomaly/      profil sain, détecteurs, alertes, évaluation, entraînement, registre MLflow, scorer
ml/notebooks/    notebooks (générés par build_*_notebook.py)
infra/           configuration Mosquitto et Grafana
tests/           tests unitaires et d'intégration
```
