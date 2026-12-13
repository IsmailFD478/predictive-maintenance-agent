# CLAUDE.md

Le brief de référence est [`docs/PROJET_MAINTENANCE_PREDICTIVE.md`](docs/PROJET_MAINTENANCE_PREDICTIVE.md) : **lis-le en entier avant de générer du code** (contexte, architecture, données synthétiques, jalons, consignes de la section 13).

**Périmètre actuel : données réelles SCANIA Component X** (exigence du professeur : le groupe entraîne son propre modèle, scikit-learn sur SCANIA ; **aucun modèle préentraîné, aucun LLM type Qwen/Llama** ; l'agent est un workflow LangGraph déterministe). Le choix « 100 % synthétique » du brief est historique (jalons 1 à 3). Chaîne SCANIA : `scania/` (v1 : `data.py`, `train.py` ; v2 : `v2.py`), environnement `.venv-scania`, docs [`docs/SCANIA_DEMARRAGE.md`](docs/SCANIA_DEMARRAGE.md), [`docs/SCANIA_RESULTATS_INITIAL.md`](docs/SCANIA_RESULTATS_INITIAL.md), [`README_SCANIA_V2.md`](README_SCANIA_V2.md). Le test officiel a déjà été consulté (v1) ; `data/processed/scania-v2/holdout.parquet` est réservé à l'évaluation finale et ne sert jamais au développement ni à la sélection. Ablation par familles : `python -m scania.ablation` (validation seule, résultats dans `artifacts/scania-ablation/` et [`docs/SCANIA_ABLATION.md`](docs/SCANIA_ABLATION.md)) ; elle refuse d'écraser un dossier de résultats existant. Diagnostic des performances (lecture seule, sans entraînement) : `python -m scania.diagnose` → [`docs/SCANIA_DIAGNOSTIC.md`](docs/SCANIA_DIAGNOSTIC.md). ; comparaison v1 avec/sans `age`/`history_count` : `python -m scania.age_ablation` (refuse l'écrasement ; rapporter plusieurs graines, l'AP v1 varie de 0,055 à 0,072 selon la graine). Docker : le trainer et l'API n'utilisent que `artifacts/scania-docker/` ; import du modèle v1 existant via `python -m scania.import_model check|import` (MLflow Docker sur le port 5003), jamais de copie de `scania-mlflow.db`. Les tests utilisant un registre SQLite temporaire doivent faire `monkeypatch.chdir(tmp_path)`, sinon les artefacts atterrissent dans `mlruns/` du dépôt.

## Repères rapides (chaîne synthétique historique)

- Python 3.12 géré par `uv` (`uv sync`, `uv run …`). Ne pas utiliser le Python système.
- `make up` démarre Mosquitto + TimescaleDB + Grafana + ingestion (le conteneur `db-init` applique migrations et seed) ; `make test` (unitaires), `make test-integration` (stack démarrée), `make lint`.
- Données : `make generate` → `make replay` (vide la télémétrie, redémarre l'ingestion, diffuse via MQTT) → `make evaluate`.
- Configuration du parc : `config/fleet.yaml`, validée par `common/config.py` — source unique pour les machines, types, pièces et planning.
- Schéma SQL : `db/init/01_schema.sql` (premier démarrage du conteneur) puis `db/migrations/*.sql` (idempotentes, `python -m db.migrate`). Seed : `python -m db.seed` (idempotent).
- Règles d'ingestion : fonctions pures dans `ingestion/validate.py`, réutilisées par `preprocessing/evaluate.py` (ne pas dupliquer).
- Le notebook est généré : modifier `ml/notebooks/build_eda_notebook.py`, puis `make eda`.
- Anomalies : `make train` (modèles → MLflow, alias `production`), conteneur `anomaly-scorer` (toutes les 5 min), `make anomaly-eval` (comparaison multi-graines, choix dans `data/processed/anomaly_eval/best.json`). Les modèles se chargent par version (`ml/anomaly/registry.py`), jamais par chemin.
- Toute modification de la chaîne (nettoyage, indicateurs, profil, alertes) doit être revalidée par `make anomaly-eval SEEDS=20` : plusieurs « améliorations » plausibles ont dégradé les résultats (voir `docs/resultats_jalon3.md`).
- Secrets uniquement dans `.env` (jamais versionné), lus via `common/settings.py`.
- Avancer jalon par jalon ; proposer un plan avant chaque jalon.
