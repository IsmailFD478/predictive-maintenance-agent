# SCANIA — provenance DVC de la v1 (13 décembre 2026)

## Ce qui a été fait

Le `dvc.lock` initial venait d'une première exécution sous Linux (commit `3fa1c18`).
Sous Windows, `dvc status` signalait des écarts. Diagnostic (sans rien modifier) :

- `scania/data.py`, `scania/train.py`, `reports/scania-test.json`,
  `data/raw/scania/manifest.json` et `data/processed/scania/quality.json` ne différaient
  que par les fins de ligne CRLF (extraction Git avec `core.autocrlf=true`, écriture JSON
  par `Path.write_text` sous Windows). Une fois convertis en LF, leurs empreintes et celles
  des dossiers `data/raw/scania` et `data/processed/scania` redonnaient exactement le lock Linux.
- Les neuf CSV officiels sont conformes au manifeste SHA-256 ; les trois parquet v1
  préparés sous Windows sont identiques à l'octet près à ceux de Linux.
- `artifacts/scania` diffère réellement : la v1 a été réentraînée sous Windows
  (runs MLflow `a749fb71…`, `7c74c9fe…`, `5db3393c…` ; `scania-risk48` version 1).

Corrections (commit `8dc414e`) : `.gitattributes` (LF pour les fichiers texte suivis par DVC)
et `newline="\n"` sur les écritures JSON. Les JSON existants ont été convertis en LF,
valeurs identiques, après sauvegarde hors du dépôt.

Enregistrement : `dvc commit` (jamais `dvc repro`) de `data/raw/scania.dvc` et des étapes
`scania_prepare`, `scania_train`, `scania_test`, avec un cache local de type copie
(`.dvc/config.local`, non versionné). Le cache local occupe environ 1,7 Go.

## Changements du `dvc.lock`

| Entrée | Avant (Linux) | Après (Windows) | Raison |
|---|---|---|---|
| `scania/data.py` | `a72592b1…` | `fa36f3ab…` | ajout de `newline="\n"` uniquement |
| `scania/train.py` | `61470994…` | `8700129f…` | ajout de `newline="\n"` uniquement |
| `artifacts/scania` | `ca5f1d60….dir` | `c1dc9031….dir` | modèles et JSON du réentraînement Windows |
| `artifacts/scania/selection.json` | `ea7741ac…` | `503e837c…` | identifiant du run Windows `5db3393c…` |
| `data/raw/scania`, `data/processed/scania`, parquet, `reports/scania-test.json` | — | inchangés | — |

Avant et après l'opération, les empreintes des 20 fichiers (CSV, parquet, `.joblib`,
JSON), les valeurs des sélections et du rapport de test, ainsi que la base
`scania-mlflow.db`, sont identiques. Aucun entraînement n'a été lancé.

## Limite importante

**Ces sorties sont préexistantes.** `dvc commit` enregistre l'état présent des fichiers ;
il ne prouve pas qu'une nouvelle exécution des commandes produirait ces sorties.
Les sorties v1 ont été produites avant l'ajout de `newline="\n"` ; ce changement ne
concerne que les fins de ligne des JSON écrits. La reproductibilité d'une ré-exécution
complète (`dvc repro`) n'est pas démontrée par cette opération.

Le registre MLflow reste un état externe non couvert par DVC. Aucun remote DVC n'est
encore configuré : le cache n'existe que sur ce poste. La v2 (`pipelines/scania-v2`)
n'a pas encore de lock.
