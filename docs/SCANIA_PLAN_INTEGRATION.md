# SCANIA : plan d'intégration de C1 dans l'application (proposé, non exécuté)

Rédigé le 13/12/2026, après l'évaluation finale ([`SCANIA_BILAN.md`](SCANIA_BILAN.md)).
**Statut : plan seulement.** Rien n'est enregistré, déployé ni modifié dans l'API. Aucun
nouvel entraînement ni nouvelle évaluation du holdout. C1 et son seuil figé restent une
version expérimentale **RESEARCH_ONLY**. Le modèle V1 reste en place et sert de version de
retour arrière.

## 1. Sauvegarde durable : état actuel

| Élément | Où il est aujourd'hui | Durabilité |
|---|---|---|
| Modèle final `model.joblib` (SHA-256 `75fa3c55…a2a44e9243`) et `metadata.json` | `artifacts/scania-final-c1/` (ignoré par Git) **et** copie vérifiée `C:\IA-DEV\scania-backups\final-c1-20261213\` | 2 copies, **même disque** |
| Holdout V1 préparé (évaluation, caractéristiques, manifeste) | `data/processed/scania-holdout-v1/` + copie de sauvegarde | 2 copies, même disque |
| Prédictions hors pli et résumé de la comparaison consolidée | `artifacts/scania-dev-consolidated-run2/` + copie de sauvegarde | 2 copies, même disque |
| Rapports (évaluation finale, marqueur, manifestes, métadonnées, analyses) | `reports/`, commités | dépôt Git **local** (rien poussé) + copie de sauvegarde |
| Préparation consolidée (279 Mo) | `data/processed/scania-dev-consolidated/` | une copie ; reconstructible de façon déterministe à partir des CSV (empreintes figées dans son manifeste) |
| Registre MLflow local | `scania-mlflow.db` + sauvegardes datées | même disque ; ne contient pas le modèle final |

La copie de sauvegarde (17 fichiers, 11 Mo) a une liste d'empreintes `SHA256SUMS`, vérifiée
après copie. **Limite** : toutes les copies sont sur le disque C:. Une copie sur un support
externe (ou un remote DVC hors de ce disque) reste à faire par l'équipe. C'est aussi le cas
du push Git, qui n'est pas autorisé pour l'instant.

## 2. Ce qui reste à enregistrer (sans réentraîner)

### 2.1 DVC

Aujourd'hui, DVC suit les CSV bruts, la chaîne V1 (`dvc.yaml`) et la chaîne V2
(`pipelines/scania-v2/`). Il n'existe **aucun remote** : le cache n'est que local.

Non suivis par DVC : `data/processed/scania-dev-consolidated/`,
`artifacts/scania-dev-consolidated-run2/`, `artifacts/scania-final-c1/` et
`data/processed/scania-holdout-v1/`.

Proposition :

- un fichier `pipelines/scania-final/dvc.yaml` décrivant les étapes `consolidated_prepare`,
  `consolidated_run`, `final_model`, `holdout_v1` et `final_evaluation` (commandes, dépendances,
  sorties) ;
- enregistrement des sorties **préexistantes** par `dvc commit`, **jamais `dvc repro`**, comme
  pour V1 et V2 ;
- les étapes `holdout_v1` et `final_evaluation` marquées `frozen: true` : DVC refusera de les
  relancer (le marqueur `reports/scania-final-evaluation.started` les bloque déjà) ;
- limite documentée : `dvc commit` atteste l'état des fichiers, pas la reproductibilité d'une
  ré-exécution ;
- remote DVC sur un support hors du disque C: : à décider par l'équipe.

### 2.2 MLflow

Le modèle final n'est dans aucun registre. Proposition, sur le modèle de
`scania/import_model.py` (copie exacte, empreinte vérifiée avant et après) :

- registre local Windows : nouveau modèle **`scania-risk48-c1-final`**, version 1, distinct de
  `scania-risk48` (V1) et de `scania-risk48-v2` ;
- le run associé enregistre :
  - le fichier `model.joblib` tel quel ;
  - en artefacts, `metadata.json`, le rapport d'évaluation finale et le manifeste du
    holdout ;
  - les métriques **recopiées** du rapport, sans recalcul ;
  - les étiquettes `status=RESEARCH_ONLY`, `threshold`, `model_sha256`, `git_commit` et
    `holdout_consulted=true` ;
- **aucun alias, aucune promotion** ;
- MLflow Docker (port 5003) : même import, vers un fichier de sélection séparé
  `artifacts/scania-docker/selection-c1-final.json`. Le fichier
  `artifacts/scania-docker/selection.json` de V1 n'est pas modifié. Cette étape demande de
  démarrer Docker et ne sera faite que sur accord explicite.

## 3. Intégration dans l'API, avec retour arrière

**Constat (code actuel)** :

- `scania/api.py` charge un seul modèle, désigné par `SCANIA_SELECTION`, depuis le registre
  MLflow (`load_version`).
- Le paquet de C1 a les mêmes clés que celui de V1 (`model`, `columns`, `threshold`) et les
  mêmes 422 caractéristiques (`scania.data.features`). `predict` et l'agent déterministe
  (`scania/workflow.py`, qui compare le score au seuil du paquet) sont donc compatibles sans
  changement de calcul.
- Seuils : V1 0,93 ; C1 0,657407128264385.

**Proposition** :

1. **Sélection par configuration** : un fichier de sélection par version. Le choix se fait
   par `SCANIA_SELECTION`, par exemple via un fichier compose supplémentaire
   `compose.scania.c1.yml` qui ne change que cette variable.
2. **Retour arrière** : remettre `SCANIA_SELECTION` sur la sélection V1 et redémarrer le
   service `api`. Pas de migration de données ; les brouillons d'ordres déjà créés gardent
   leur `model_version`.
3. **Contrôles au chargement** (ajout) :
   - empreinte SHA-256 du fichier téléchargé égale à celle de la sélection, sinon refus de
     démarrer ;
   - nombre de colonnes égal à 422 ;
   - seuil du paquet égal à celui de la sélection.
4. **Réponse de `/predict`** (ajouts compatibles, champs existants conservés) :
   - `risk_score` : même valeur que `risk_within_48_steps` ;
   - `score_type: "RISK_SCORE_NOT_PROBABILITY"` ;
   - `model_name` et `model_sha256` ;
   - `threshold_basis` : « 10 % d'alertes visées sur le développement, convention de
     démonstration » ;
   - `alert` (score ≥ seuil) ;
   - `limitations` : codes courts renvoyant au bilan.

   Le champ `risk_within_48_steps` est conservé pour ne pas casser les clients existants.
   Il est documenté comme un score et non comme une probabilité.
5. **`/health`** : nom, version et empreinte du modèle actif, pour que l'interface affiche
   clairement V1 ou C1.
6. **Tests** :
   - pour chaque version (V1, C1), chargement, refus d'une empreinte incorrecte, réponse de
     `/predict` et passage de l'agent jusqu'au brouillon soumis à validation ;
   - test de bascule V1 → C1 → V1 ;
   - registres MLflow temporaires avec `monkeypatch.chdir(tmp_path)` ;
   - jeu de données de la section 5.

## 4. Interface proposée

Une page simple servie par l'API (`/ui`, HTML statique sans nouvelle dépendance). Elle
utilise les points d'accès existants (`/health`, `/predict`, `/agent/proposals`,
`/gmao-mock/drafts/{key}/approve`).

- **En-tête** :
  - modèle actif (nom, version, empreinte abrégée) ;
  - mention permanente « RESEARCH_ONLY — prototype de recherche » ;
  - « GMAO simulée (LOCAL_TEST_MOCK) ».
- **Résultat d'un véhicule** :
  - **« Score de risque »** (0 à 1, deux décimales) et seuil figé ;
  - position par rapport au seuil (« au-dessus du seuil : inspection à examiner » ou « sous
    le seuil : surveillance ») ;
  - avertissement « données incomplètes » si `data_incomplete` ;
  - pas de pourcentage, pas de « probabilité de panne », pas de durée de vie restante ; pas de
    durée en heures (pas anonymisés).
- **Proposition d'inspection** :
  - le brouillon produit par l'agent déterministe : action, créneau éventuel, « pièces à
    évaluer par le technicien » ;
  - libellé « Proposition — à valider par un responsable » ;
  - le bouton de validation exige le jeton d'un approbateur. Le nom enregistré est celui
    identifié par le serveur ; aucune intervention n'est déclenchée automatiquement.
- **Encadré « Limites »**, texte fixe tiré du bilan :
  - sur 3 710 véhicules réservés, environ 11 % d'alertes, environ 1 alerte sur 9 justifiée,
    environ 4 réparations sur 10 signalées ;
  - le seuil est une convention de démonstration ;
  - les scores ne sont pas calibrés ;
  - un résultat sur une population d'un instant par véhicule ;
  - pas de décision sans validation humaine.

## 5. Données de démonstration et tests d'intégration

- **Source** : uniquement des véhicules de développement autorisés, c'est-à-dire ceux de
  `data/processed/scania-dev-consolidated/evaluation.parquet`. Le code de construction refuse
  tout identifiant de `reserved_ids` (contrôle en test).
- **Choix fixé à l'avance** : un petit ensemble figé (par exemple 6 véhicules : 2 réparés dans
  les 48 pas, 2 réparés plus tard, 2 non réparés pendant le suivi), tiré par une graine écrite
  dans le script. On ne choisit pas des cas « qui marchent bien ».
- **Charge utile** : relevés anonymisés jusqu'à l'instant d'évaluation, au format de
  `PredictRequest`, écrits dans un dossier de démonstration séparé.
- **Avertissement** : le modèle final a été entraîné sur ces véhicules. Leurs scores sont des
  scores **d'apprentissage**, utiles pour vérifier le fonctionnement, **jamais** pour illustrer
  la performance. Les performances affichées sont uniquement celles du rapport final, en
  texte fixe.
- **Holdout** : non utilisé pour les démonstrations, les tests ni le réglage (seuil, libellés,
  règles de l'agent).

## 6. Ordre proposé et accords nécessaires

| Étape | Contenu | Accord nécessaire |
|---|---|---|
| 1 | Pipeline DVC `scania-final` + `dvc commit` (sans repro) | **fait le 13/12/2026** (voir `SCANIA_DVC_PROVENANCE.md`) |
| 2 | Enregistrement MLflow local `scania-risk48-c1-final` v1, sans alias | oui (modifie le registre ; sauvegarde avant) |
| 3 | API : contrôles au chargement, champs ajoutés, `/ui`, sélection par configuration ; tests | oui (code) |
| 4 | Jeu de démonstration (développement uniquement) | avec l'étape 3 |
| 5 | Import dans MLflow Docker + sélection séparée ; recette Docker V1 → C1 → V1 | oui (démarrage de Docker) |
| 6 | Bascule de la démonstration sur C1 | décision de l'équipe |

À chaque étape : sauvegarde préalable, empreintes des CSV et du modèle vérifiées, tests,
contrôle des secrets, commit local ; pas de push sans accord.
