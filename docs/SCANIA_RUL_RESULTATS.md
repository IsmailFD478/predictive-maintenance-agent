# RUL expérimentale · Asmaa EL RHERARI

[Protocole avant ajustement](SCANIA_RUL.md), commit af54057. Un seul ajustement.
19 840 véhicules de développement, aucun exclu après filtrage. Apprentissage
15 872 dont 1 528 réparations, validation 3 968 dont 376 réparations.
Les 3 710 réservés sont hors population. L'horizon 384 ne satisfait pas les
critères de suivi. Les résultats concernent le deuxième relevé uniquement.

| Modèle | C de Uno à 192 | Brier IPCW 48 | 96 | 192 | Moyenne |
|---|---:|---:|---:|---:|---:|
| Kaplan-Meier | 0,5000 | 0,00000014 | 0,005563 | 0,047984 | 0,017849 |
| Cox L2 | 0,6869 | 0,00001063 | 0,006067 | 0,047903 | 0,017993 |

Cox classe mieux mais ne dépasse pas la référence sur le Brier moyen.
Les événements précoces sont rares. Pas de validation externe, ni de promesse de
calibration individuelle. La RUL décrit le temps avant réparation observée.
Le score C1, calculé au dernier relevé, garde ses propres SHAP et son seuil.

## Utilisation locale depuis la racine (PowerShell)

MLflow local, expérience `scania-rul-development`, run
`dbda18e3a14145c78c51226a97a569b5`, dossier d'artefacts `rul`.
Récupérer model.joblib et metadata.json de ce run de confiance dans
`artifacts/scania-rul`. Utiliser la sélection C1 déjà importée dans le registre local.
L'empreinte épinglée ci-dessous authentifie les métadonnées contenant le SHA du modèle.

```powershell
uv sync --frozen
$env:MLFLOW_TRACKING_URI="http://127.0.0.1:5001"
$env:SCANIA_SELECTION="artifacts/scania-team/mlflow/c1/selection.json"
$env:SCANIA_RUL_DIR="artifacts/scania-rul"
$env:SCANIA_RUL_META_SHA256="6dc0e29de6e89499fb1ae221b278f269ea6af43707cbd39f6108b894325417d6"
$env:SCANIA_DB="artifacts/scania-rul/demo-orders.db"
uv run --frozen uvicorn scania.api:app --host 127.0.0.1 --port 8002
```

Ouvrir http://127.0.0.1:8002/ui et analyser un véhicule. En Docker, monter
le répertoire RUL en lecture seule et transmettre son chemin interne et la même
empreinte à scania-api. Sans sélection RUL valide, C1 reste disponible.
POST /rul prend le même corps que /predict. Fournir l'historique depuis le début
du suivi, sans fenêtre glissante. La réponse donne la probabilité de rester sans
réparation après 48, 96 et 192 pas depuis le deuxième relevé. Les quantiles non
atteints valent null, notamment pour 29151 et 2745. Aucun ordre automatique.

## Reproduction séparée

Uniquement dans un clone neuf avec les CSV train, la liste positive figée
`data/processed/scania-dev-consolidated/folds.csv`, le verrou commun et
MLFLOW_TRACKING_URI local configuré comme ci-dessus, lancer
`uv run --frozen python -m scania.rul_train`. Cette commande entraîne un nouveau
Cox et refuse d'écraser le répertoire existant. Conserver la nouvelle empreinte
de métadonnées séparément. Pour les tests seuls, utiliser
`uv run --frozen pytest -q tests/test_scania_rul.py`.
