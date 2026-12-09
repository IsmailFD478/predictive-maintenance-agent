.PHONY: env install up migrate seed down reset logs generate replay evaluate eda test test-integration lint format anomaly-eval train score eda-anomaly

env:  ## Crée .env à partir de .env.example (sans écraser)
	@test -f .env || cp .env.example .env

install:  ## Installe Python 3.12 et les dépendances
	uv sync

up: env  ## Démarre la stack (migrations + seed + ingestion inclus) et attend qu'elle soit saine
	docker compose up -d --build --wait

migrate:  ## Applique les migrations SQL (idempotent)
	uv run python -m db.migrate

seed:  ## Recharge les données de référence (idempotent)
	uv run python -m db.seed

down:  ## Arrête la stack (garde les données)
	docker compose down

reset:  ## Arrête la stack ET supprime les volumes (base réinitialisée)
	docker compose down -v

logs:
	docker compose logs -f

generate:  ## Génère un run synthétique (ex. make generate ARGS="--seed 42")
	uv run python -m simulator.generate $(ARGS)

# Vide la télémétrie, redémarre l'ingestion (référence de temps remise à zéro) puis diffuse.
# RUN=data/raw/<run_id> ; par défaut le run le plus récent.
replay:  ## Rejoue un run dans la base via MQTT (ex. make replay RUN=data/raw/<run_id>)
	docker compose exec -T timescaledb sh -c 'psql -U "$$POSTGRES_USER" -d "$$POSTGRES_DB" -c "TRUNCATE telemetry, ingestion_rejects"'
	docker compose restart ingestion
	docker compose up -d --wait ingestion
	uv run python -m simulator.stream $(if $(RUN),--run $(RUN),--latest) $(ARGS)

evaluate:  ## Évalue le prétraitement d'un run contre ses labels (ex. make evaluate RUN=...)
	uv run python -m preprocessing.evaluate $(if $(RUN),--run $(RUN),--latest)

test:  ## Tests unitaires
	uv run pytest

test-integration:  ## Tests d'intégration (stack démarrée)
	uv run pytest -m integration

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff format .
	uv run ruff check --fix .

eda:  ## Régénère et exécute le notebook d'exploration sur le run le plus récent
	uv run python ml/notebooks/build_eda_notebook.py
	uv run jupyter nbconvert --to notebook --execute --inplace ml/notebooks/01_eda_donnees_synthetiques.ipynb

anomaly-eval:  ## Compare les détecteurs d'anomalies sur N graines (ex. make anomaly-eval SEEDS=20)
	uv run python -W ignore -m ml.anomaly.evaluate --seeds $(or $(SEEDS),20)

train:  ## Entraîne les modèles d'anomalie sur la base et les versionne dans MLflow (alias production)
	uv run python -m ml.anomaly.train $(ARGS)

score:  ## Score tout l'historique une fois (remplissage initial de Grafana)
	uv run python -m ml.anomaly.scorer --backfill

eda-anomaly:  ## Régénère et exécute le notebook comparatif des détecteurs
	uv run python ml/notebooks/build_anomaly_notebook.py
	uv run jupyter nbconvert --to notebook --execute --inplace ml/notebooks/02_detection_anomalies.ipynb
