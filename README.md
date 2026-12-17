# Agent de maintenance prédictive

Asmaa EL RHERARI, Ismail FAIDA et Hind HILAL.

Chaîne complète sur **données réelles SCANIA Component X** :

> relevés capteurs (MQTT) → ingestion contrôlée → TimescaleDB → score de risque C1 + explication SHAP
> → agent LangGraph déterministe → proposition d'ordre de travail → **validation humaine** → GMAO simulée,
> avec supervision Grafana et registre MLflow.

Brief : [`docs/PROJET_MAINTENANCE_PREDICTIVE.md`](docs/PROJET_MAINTENANCE_PREDICTIVE.md).
Sous Windows, suivre le [guide commun de recette isolée](docs/SCANIA_WINDOWS.md).
La cible `make scania-replay` réinitialise le parc SQL. Pour préserver un parc existant,
utiliser une instance distincte et omettre l'option `--reset`.
Intégration des deux chaînes, choix et limites : [`docs/INTEGRATION_SCANIA.md`](docs/INTEGRATION_SCANIA.md).
Bilan scientifique du modèle : [`docs/SCANIA_BILAN.md`](docs/SCANIA_BILAN.md).

> **À lire avant toute démonstration.** C1 donne un **score de risque non calibré** (pas une
> probabilité, pas une durée de vie restante) : « réparation du composant X dans les 48 prochains
> pas de temps ». Les pas de temps sont **anonymisés** et ne sont jamais convertis en heures.
> Les véhicules rejoués ont servi à l'entraînement : la démonstration montre le fonctionnement,
> pas la performance (AP 0,129 sur les véhicules réservés ; voir le bilan).

## Prérequis

- Docker Desktop démarré (≈ 4 Go de mémoire libre conseillés)
- [`uv`](https://docs.astral.sh/uv/) : installe Python 3.12 et **un seul environnement** pour tout le dépôt
- Les deux livraisons hors Git d'Asmaa (`SCANIA-A-modeles-demo`, `SCANIA-B-CSV-V2`) copiées à leur
  place, sans écrasement : `data/raw/scania/`, `data/processed/scania-demo/`, `artifacts/`
  (contrôle : `scripts/scania_unpack.py`, ou `shasum -a 256 -c SHA256SUMS` dans chaque livraison).

## Démarrage

```bash
make install         # environnement Python unique (uv.lock)
make scania-setup    # une fois : liste des véhicules réservés, jetons, enregistrement de C1 dans MLflow
make up              # toute la chaîne, attend que chaque service soit sain
make scania-replay   # rejoue le parc de démonstration (6 véhicules) par MQTT
```

Pour un parc plus grand : `make scania-replay ARGS="--development 20 --seed 7 --speed 50"`
(véhicules de développement tirés au hasard, jamais les véhicules réservés).

| Service | Adresse | Rôle |
|---|---|---|
| Grafana | <http://localhost:3000> | tableau « Parc SCANIA — risque, explications et OT » |
| Interface `/ui` | <http://127.0.0.1:8002/ui> | analyse d'un véhicule, facteurs SHAP, proposition, **validation humaine** |
| API | <http://127.0.0.1:8002/health> | modèle chargé, SHA-256 vérifié, seuil |
| MLflow | <http://localhost:5001> | registre : `scania-risk48-c1-final` (+ modèles historiques) |
| MQTT | `localhost:1883` | topic `scania/{vehicle_id}/readout` |
| TimescaleDB | `localhost:5433` | `scania_readouts`, `scania_risk`, `scania_proposals`, `notifications` |

Les identifiants Grafana sont dans `.env`. Le jeton de l'approbateur humain est dans
`.scania-approver-token` (créé par `make scania-tokens`, jamais affiché ni versionné) : c'est lui
qu'on saisit dans `/ui` pour valider un OT. Le jeton de l'agent ne peut jamais valider.

`make scania-status` résume le parc et les propositions ; `make test` (unitaires),
`make test-integration` (stack démarrée), `make lint`.

## Ce que fait chaque brique

| Brique | Code | Détail |
|---|---|---|
| Diffusion des relevés | `scania/replay.py` | véhicules de développement uniquement, contrôle des véhicules réservés |
| Ingestion | `ingestion/service.py`, `ingestion/scania_validate.py` | schéma exact des 105 capteurs, valeurs finies et positives, pas de temps jamais en arrière, doublons ignorés, rejets tracés |
| Score + explication | `scania/scorer.py`, `scania/explain.py` | même fonction que l'API ; SHAP exact (additivité contrôlée) |
| Agent | `scania/workflow.py`, `scania/agent_service.py` | évaluer → expliquer → prioriser → planifier → préparer ; notification ; suivi de la validation |
| Planification | `config/scania/workshop.yaml` | calendrier de l'atelier et délai d'inspection : **saisies humaines**, jamais déduites du modèle |
| GMAO simulée | `scania/workflow.py` (`Store`) | brouillons idempotents, OT créé seulement par un approbateur nommé, audit |
| Modèle | `scania/final_model.py`, `scania/restore.py` | C1 figé (gradient boosting, 422 caractéristiques), aucun réentraînement |
| Supervision | `infra/grafana/generator/build_scania_dashboard.py` | tableau généré (modifier le script, pas le JSON) |

## Chaîne synthétique historique (jalons 1 à 3)

Le générateur, le prétraitement évalué contre des défauts injectés et la détection d'anomalies
restent dans le dépôt (`simulator/`, `preprocessing/`, `ml/`) et dans le tableau « Chaîne
synthétique (historique) ». Ils ne servent plus de données de projet (le professeur exige des
données réelles) : `make up-synthetique`, puis `make generate` et `make replay`.
Résultats : [`docs/resultats_jalon3.md`](docs/resultats_jalon3.md). Le travail RUL synthétique
interrompu est conservé sur la branche `archive/jalon4-rul-synthetique`.

## Structure

```
scania/          chaîne SCANIA : préparation, modèles, API, agent, score continu, diffusion
ingestion/       service MQTT → TimescaleDB (SCANIA et historique)
db/              schéma initial et migrations idempotentes (005 = SCANIA)
config/scania/   capteurs officiels, calendrier de l'atelier, sélection C1
infra/           Mosquitto, Grafana (provisioning, tableaux, générateur de tableau)
docs/            brief, intégration, protocoles et résultats SCANIA, jalons historiques
pipelines/       étapes DVC gelées de la chaîne SCANIA
simulator/ preprocessing/ ml/   chaîne synthétique historique
```

Données : SCANIA Component X v2, [DOI 10.5878/jvb5-d390](https://doi.org/10.5878/jvb5-d390),
licence CC BY 4.0. Les CSV originaux ne sont jamais modifiés.
