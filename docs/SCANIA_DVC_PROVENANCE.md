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
encore configuré : le cache n'existe que sur ce poste.

# SCANIA — provenance DVC de la v2 (13 décembre 2026)

La v2 avait été exécutée sous Windows le 12 décembre 2026 par les commandes Python
directes (`python -m scania.v2 prepare` puis `train`), sans `dvc repro` : aucun lock
n'existait. Le 13 décembre, les sorties **préexistantes** ont été enregistrées par
`dvc commit pipelines/scania-v2/dvc.yaml` (jamais `dvc repro`), ce qui a créé
`pipelines/scania-v2/dvc.lock` et copié les fichiers dans le cache local.

Avant l'enregistrement, quatre JSON écrits en CRLF ont été convertis en LF, après
sauvegarde hors du dépôt, avec des valeurs identiques (vérifiées après lecture JSON) :
`data/processed/scania-v2/protocol.json` et `quality.json`,
`artifacts/scania-v2/selection.json` et `validation.json`. Les identifiants de runs
(`ec1ffe57…`, `46e55a78…`) et la version `scania-risk48-v2` 1 sont inchangés.
La copie de `protocol.json` journalisée dans MLflow reste celle d'origine, en CRLF.

Fichiers inchangés à l'octet près : `fit.parquet`, `validation.parquet`,
`holdout.parquet`, `candidate-15.joblib`, `candidate-31.joblib`, la base
`scania-mlflow.db`, ainsi que toutes les données et sorties v1. Le holdout a seulement
été haché et copié dans le cache par DVC : aucune observation chargée, aucune prédiction
ni métrique calculée dessus.

Le lock enregistre `scania/v2.py` dans sa version actuelle (`1adbad22…`), qui diffère de
la version exécutée uniquement par l'ajout de `newline="\n"` aux écritures JSON
(commit `8dc414e`). Comme pour la v1, **`dvc commit` ne démontre pas qu'une nouvelle
exécution produirait ces sorties** ; une ré-exécution de l'étape `train` créerait en
outre une nouvelle version dans le registre MLflow.

Après l'opération, `dvc status` indique « Data and pipelines are up to date » pour les
étapes v1 et v2. Le cache local occupe environ 1,8 Go ; aucun remote n'est configuré.
