# CLAUDE.md

Le brief de référence est [`docs/PROJET_MAINTENANCE_PREDICTIVE.md`](docs/PROJET_MAINTENANCE_PREDICTIVE.md) : **lis-le en entier avant de générer du code** (contexte, architecture, données synthétiques, jalons, consignes de la section 13).

## Repères rapides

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
