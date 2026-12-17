# CLAUDE.md

Brief : [`docs/PROJET_MAINTENANCE_PREDICTIVE.md`](docs/PROJET_MAINTENANCE_PREDICTIVE.md).
Chaîne actuelle et choix d'intégration : [`docs/INTEGRATION_SCANIA.md`](docs/INTEGRATION_SCANIA.md).
Avancer jalon par jalon ; proposer un plan avant chaque jalon.

## Périmètre

**Données réelles SCANIA Component X** (exigence du professeur) : le groupe entraîne ses propres
modèles scikit-learn ; **aucun modèle préentraîné, aucun LLM** ; l'agent est un workflow
LangGraph déterministe. La chaîne synthétique (jalons 1 à 3 : `simulator/`, `preprocessing/`,
`ml/`) est historique : elle reste testée mais ne fournit plus les données du projet.

## Règles SCANIA (non négociables)

- Ne jamais modifier `data/raw/scania/` (CSV ni manifeste) : toute préparation écrit ailleurs ;
  documenter transformations, exclusions et cibles dérivées, sans corriger ni réétiqueter.
- **Aucun réentraînement de C1** et **jamais** d'évaluation sur le holdout : les 3 710 véhicules
  réservés (`data/processed/scania-v2/protocol.json`) ont été consultés une fois, le 13/12/2026
  (AP 0,129) ; ne plus s'en servir pour choisir ou régler quoi que ce soit, ne jamais relancer
  `scania.final_evaluation` (marqueur `reports/scania-final-evaluation.started`).
- Validation et test officiels déjà consultés : contrôles limités seulement. Toute décision se
  prend sur un découpage par véhicule du train autorisé, avec un protocole écrit avant.
- Le score C1 est **non calibré** (`RISK_SCORE_NOT_PROBABILITY`) : jamais présenté comme une
  probabilité ni comme une durée de vie restante. Les pas de temps sont anonymisés : jamais
  convertis en heures. Seuil : celui du modèle chargé (0,657407128264385 pour C1).
- La démonstration n'utilise que des véhicules de développement (`scania.replay` le vérifie).
- Les 13 modules `scania/*.py` listés dans `[tool.ruff.format] exclude` sont des dépendances DVC
  figées : ne pas les modifier ni les reformater (`ruff format` ciblé sur ses propres fichiers).
- Jetons : `SCANIA_WRITE_TOKEN` (agent, propose) et `SCANIA_APPROVERS` (empreintes des humains,
  valident) restent distincts ; jamais journalisés ni affichés (`make scania-tokens`).

## Repères

- Un seul environnement : `uv sync`, `uv run …` (versions alignées sur celles de C1 :
  scikit-learn 1.8.0, pandas 2.2.3, numpy 2.3.5). Ne pas utiliser le Python système.
- `make scania-setup` (une fois), `make up`, `make scania-replay`, `make scania-status` ;
  `make test`, `make test-integration` (stack démarrée), `make lint`.
- Modèles chargés depuis MLflow par une **sélection** vérifiée (`scania.api.load_selected` :
  nom, version, run, SHA-256, seuil, colonnes ; erreur bloquante sans repli). C1 est importé dans
  le registre commun par `python -m scania.restore c1 --tracking-uri http://localhost:5001`.
- `scania.scorer` réutilise `scania.api.predict` : ne pas dupliquer le calcul du score.
- Règles d'ingestion : fonctions pures (`ingestion/scania_validate.py`, `ingestion/validate.py`).
- Schéma : `db/init/01_schema.sql` puis `db/migrations/*.sql` (idempotentes, `python -m db.migrate`).
- Tableau Grafana SCANIA généré : modifier `infra/grafana/generator/build_scania_dashboard.py`.
- Planification : `config/scania/workshop.yaml` (saisie humaine, jamais déduite du modèle).
- Tests avec registre SQLite temporaire : `monkeypatch.chdir(tmp_path)`, sinon les artefacts
  atterrissent dans `mlruns/` du dépôt.
- Chaîne historique : toute modification du nettoyage ou des anomalies se revalide par
  `make anomaly-eval SEEDS=20` (voir `docs/resultats_jalon3.md`).
- Secrets uniquement dans `.env` (jamais versionné), lus via `common/settings.py`.

Historique détaillé des expériences SCANIA (ablation, arrêt précoce, construction, comparaison
consolidée, finalisation, gel) : [`docs/SCANIA_BILAN.md`](docs/SCANIA_BILAN.md) et les documents
`docs/SCANIA_*.md` qu'il cite.
