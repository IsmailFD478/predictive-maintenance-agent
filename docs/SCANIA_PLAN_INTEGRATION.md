> **Archive historique avant l'intégration du 17/12/2026.** Pour toute installation, suivre [le guide Windows commun](SCANIA_WINDOWS.md). Les commandes et résultats ci-dessous sont conservés pour la traçabilité.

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
| 2 | Enregistrement MLflow local `scania-risk48-c1-final` v1, sans alias | **fait le 13/12/2026** (section 7) |
| 3 | API : contrôles au chargement, champs ajoutés, `/ui`, sélection par configuration ; tests | **intégration et tests faits le 14/12/2026, sans déploiement** (section 8) ; `/ui` reste à faire |
| 4 | Jeu de démonstration (développement uniquement) | avec l'étape 3 |
| 5 | Import dans MLflow Docker + sélection séparée ; recette Docker V1 → C1 → V1 | oui (démarrage de Docker) |
| 6 | Bascule de la démonstration sur C1 | décision de l'équipe |

À chaque étape : sauvegarde préalable, empreintes des CSV et du modèle vérifiées, tests,
contrôle des secrets, commit local ; pas de push sans accord.

## 7. Étape 2 exécutée : enregistrement MLflow local (13/12/2026)

Commande : `python -m scania.register_final register` (script commité avant exécution,
`bbbfe36`). Pas d'entraînement, pas de prédiction, pas d'accès aux observations du holdout,
pas de Docker.

**Contrôles avant** :

- base MLflow sauvegardée (`C:\IA-DEV\scania-backups\mlflow-before-c1-registration-20261213`) ;
- empreintes de `mlruns/` (77 fichiers), des sélections V1, V2 et Docker et des lignes du
  registre relevées ;
- SHA-256 du modèle égal à celui de ses métadonnées, du rapport final et du lock DVC
  (`6f56a052….dir`, vérifié sur disque) ;
- métadonnées : candidat C1, seuil figé, non enregistré, sans alias, non déployé.

**Résultat** :

- **modèle enregistré `scania-risk48-c1-final`, version 1**, run `9d7a9606e57e4aed9bf70ba97e132a4e`
  dans l'expérience `scania-risk48-c1-final-registration` ;
- artefact `model/model.joblib`, **fichier exact** : SHA-256 `75fa3c55…a2a44e9243`, identique
  après téléchargement depuis le registre (étiquette `registry_artifact_verified=true`) et dans
  le stockage `mlruns/8/…` ;
- artefacts de provenance : `metadata.json`, rapport d'évaluation finale, manifeste du holdout
  V1, vérification sur le développement ;
- étiquettes :
  - `status=RESEARCH_ONLY`, `threshold=0.657407128264385`, `output=uncalibrated risk score
    (not a probability)`, base du seuil (budget de 10 % sur le développement, convention de
    démonstration) ;
  - empreintes du modèle, des colonnes et du rapport ; commit d'entraînement `621ee14` et
    commit d'enregistrement `bbbfe36` ;
  - `holdout_consulted=true` ;
- métriques **recopiées** du rapport `reports/scania-final-evaluation.json` (étiquette
  `metrics_source` : « copied … not recomputed ») :
  - AP 0,1293 et ses bornes 0,0940 et 0,1894 ; ROC AUC 0,8263 ;
  - part d'alertes 0,1086, précision 0,1092, rappel 0,4074 ;
  - effectifs (3 710 véhicules, 108 positifs, 403 alertes) ;
  - VP 44, FP 359, FN 64, VN 3 243, déduits arithmétiquement des effectifs du rapport (aucune
    prédiction recalculée) ;
- **aucun alias, aucun stage** ; aucun fichier de sélection écrit ; la sélection déployée
  (V1) est inchangée.

**Idempotence** : une seconde exécution réutilise la version 1 (`reused_existing_version:
true`), vérifie de nouveau l'empreinte et ne crée ni run ni version (1 run, 1 version). Le
script refuse si le nom contient un autre modèle ou des doublons. Limite : si une exécution
s'interrompait après la création du run et avant celle de la version, une relance créerait
un second run (sans version en double).

**Contrôles après** :

- lignes du registre de `scania-risk48` v1 et `scania-risk48-v2` v1 identiques ; aucun alias
  dans la base ;
- les 77 fichiers existants de `mlruns/` sont inchangés ;
- sélections V1, V2 et Docker inchangées ;
- 9/9 CSV ; les 33 fichiers de référence sont inchangés ; modèle final inchangé ; `dvc status` à
  jour ;
- base et artefacts du nouveau run sauvegardés et vérifiés
  (`C:\IA-DEV\scania-backups\mlflow-after-c1-registration-20261213`, 6 fichiers, toujours
  sur le disque C:).

Journaux : `reports/scania-c1-final-registration.log` et `...-rerun.log`.

## 8. Étape 3 exécutée : intégration de C1 dans l'API (14/12/2026, sans déploiement)

Le service actuel n'a pas été changé : aucun conteneur ni processus redémarré, et la sélection
V1 (`artifacts/scania/selection.json`, ainsi que celle de Docker) n'a pas été modifiée. Pas
d'entraînement, pas d'accès au holdout, pas de Docker.

**Sélection distincte** : `config/scania/selection-c1-final.json` (versionnée, sans secret).
Elle contient le nom `scania-risk48-c1-final`, la version 1, le run `9d7a9606…`, l'artefact
`model/model.joblib`, le SHA-256 `75fa3c55…a2a44e9243`, le seuil 0.657407128264385, 422
colonnes, `RESEARCH_ONLY`, aucun alias, et la sélection de retour arrière. Activation :
`SCANIA_SELECTION=config/scania/selection-c1-final.json`. **Retour arrière** : remettre
`SCANIA_SELECTION` sur la sélection V1 (valeur par défaut), puis redémarrer.

**Chargement vérifié** (`scania.api.load_selected`, qui remplace `load_version` dans l'API) :

- la sélection doit être complète, `RESEARCH_ONLY` et sans alias ;
- la version doit exister dans le registre et pointer vers le run de la sélection ;
- l'étiquette `model_sha256` de la version, si elle existe, doit être égale à celle de la
  sélection ;
- le SHA-256 du fichier téléchargé est calculé et doit être égal à celui de la sélection
  (`model_sha256`, ou `import_verified_sha256` pour la sélection Docker V1). Une empreinte
  déclarée vide est refusée ;
- le seuil et le nombre de colonnes du paquet doivent correspondre à la sélection ;
- **toute erreur lève `ModelLoadError` et bloque le démarrage**, sans repli vers un autre
  modèle.

La sélection Windows V1 ne contient pas d'empreinte ; elle n'est pas modifiée. Le chargement
V1 calcule et expose quand même l'empreinte (`sha256_verified: false`).

**Réponse de `/predict`** (champs ajoutés ; anciens champs conservés) :

- `risk_score`, `score_type: "RISK_SCORE_NOT_PROBABILITY"` ;
- `threshold` (celui du modèle chargé), `alert` (score ≥ seuil) ;
- `model_name`, `model_version`, `status: "RESEARCH_ONLY"`.

`risk_within_48_steps` est conservé pour les clients existants (même score). Aucun champ ne
contient « probabilité ».

**`/health`** : nom, version, run, empreinte calculée, `sha256_verified`, seuil, type de
score, `RESEARCH_ONLY`.

**Agent** : `scania/workflow.py` compare `risk_score` au seuil du modèle chargé ; aucune
constante (un test vérifie l'absence de 0,93). Le brouillon reprend le nom du modèle, le
score, le type de score et le seuil.

Les règles existantes sont inchangées :

- droits séparés : jeton de l'agent pour proposer, jeton d'un approbateur pour valider ;
- idempotence des propositions et des validations ;
- **aucun ordre de travail avant validation humaine** (`PENDING_HUMAN_APPROVAL`, 0 ordre
  avant l'approbation, 1 après).

**Tests** (`tests/test_scania_api_c1.py`, 16 tests, registres temporaires avec
`monkeypatch.chdir`) :

- chargement C1 vérifié, champs exposés, aucun champ « probabilité » ;
- **refus explicite au démarrage** dans 10 cas :
  - empreinte fausse ou vide ;
  - run, version ou nom erronés ;
  - seuil ou colonnes différents ;
  - statut autre que `RESEARCH_ONLY` ;
  - alias présent ;
  - artefact absent ;
- sélection incomplète refusée ;
- **retour arrière** : même score 0,7 ; alerte et `INSPECTION_REVIEW` avec C1 (seuil
  0,657…), pas d'alerte et `MONITOR` avec V1 (seuil 0,93) ;
- droits, idempotence et absence d'ordre avant approbation, avec C1 chargé ;
- **cohérence `/predict` / prédiction directe avec le vrai modèle final**, sur 6 véhicules de
  développement (lus dans les premiers relevés du train, véhicules réservés exclus et
  vérifiés). Le score de l'API, calculé à partir des relevés bruts, est égal au score direct
  calculé sur les caractéristiques figées de `scania-dev-consolidated`, à 1e-12 près. Ce test
  est ignoré si les données ou le modèle sont absents. Ces scores sont des scores
  d'apprentissage, sans valeur de performance.

**Vérification réelle, en lecture seule** (`reports/scania-api-c1-real-load-check.log`) :

- la sélection C1 charge le modèle depuis le registre Windows avec empreinte vérifiée (seuil
  0.657407128264385, 422 colonnes) ;
- la sélection V1 charge `scania-risk48` v1 (empreinte calculée `c78adf5a…`, égale à la
  référence V1 connue, seuil 0,93) ;
- une empreinte fausse est refusée ;
- base MLflow et `mlruns/` inchangés.

**Résultats** :

- tests SCANIA : **141 réussis** ;
- `ruff check scania tests` : aucune erreur.

**Limites de la suite complète, signalées séparément** :

- dans `.venv-scania`, trois modules de tests de l'ancienne chaîne synthétique ne se chargent
  pas (`psycopg`, `paho` absents) ;
- parmi les autres tests non SCANIA, 68 réussissent et 2 échouent pour des raisons
  d'environnement :
  - `test_anomaly.py` (autoencodeur) : `torch` absent ;
  - `test_generator.py` : `postgres_password` requis dans la configuration ;
- ces fichiers n'ont pas été modifiés. **La suite complète du dépôt n'est donc pas validée
  dans cet environnement.**

**Avertissement non bloquant** : scikit-learn signale que l'API passe un DataFrame nommé à un
imputeur ajusté sans noms de colonnes. Les colonnes sont réindexées dans l'ordre du modèle ;
le test de cohérence montre des scores identiques. Le comportement est le même qu'avec V1.

**Reste à faire** : la page `/ui` et le jeu de démonstration (section 9), puis l'import
Docker et la recette (étape 5, avec accord).

## 9. Page `/ui` et jeu de démonstration (14/12/2026, sans Docker ni déploiement)

Le service actuel et le modèle par défaut (V1) sont inchangés. Il n'y a eu ni entraînement, ni
accès au holdout, ni Docker.

**Jeu de démonstration** (`python -m scania.demo build`) :

- Sortie dans `data/processed/scania-demo/`, non versionnée. Le script refuse d'écraser un
  dossier existant et vérifie la réserve mémoire avant de démarrer.
- 6 véhicules de l'ensemble d'évaluation de développement (`scania-dev-consolidated`), tirés
  avec la graine 20261225, 2 par catégorie :
  - réparé dans les 48 pas : 2745, 29151 ;
  - réparé plus tard : 9495, 33023 ;
  - non réparé pendant le suivi : 13414, 29118.
- Relevés bruts jusqu'à l'instant évalué ; 0 véhicule réservé (vérifié à la construction et
  par un test) ; sources vérifiées inchangées après la construction.
- **Ces véhicules ont servi à l'entraînement du modèle final** : la démonstration vérifie le
  fonctionnement, pas la performance. La page l'indique.
- Point à signaler : la construction (48 s) a été lancée avec 1 333 Mo disponibles, sous la
  réserve de 1,5 Go. Le contrôle mémoire a été ajouté au script après coup. Le jeu n'a pas
  été reconstruit.

**API**, ajouts en lecture seule :

- `GET /demo/vehicles` : manifeste du jeu de démonstration ;
- `GET /demo/vehicles/{id}` : requête d'un véhicule, refusée si son empreinte diffère du
  manifeste ;
- `GET /gmao-mock/drafts/{id}` : statut du brouillon et de l'ordre de travail (`null` avant
  approbation) ;
- `GET /ui`, `/ui/app.js`, `/ui/style.css` : page servie avec une CSP stricte (`'self'`
  uniquement, sans script ni style en ligne), `nosniff`, `no-referrer` et `no-store`.

**Page `/ui`**, en français :

- choix d'un véhicule de démonstration et résumé de son historique (pas de temps anonymisés,
  pas des heures) ;
- score de risque, seuil figé, alerte, nom et version du modèle, `RESEARCH_ONLY`, et la
  mention « Score non calibré, ce n'est pas une probabilité » ;
- proposition d'inspection à partir de créneaux et d'une date limite **saisis manuellement**,
  sans conversion des 48 pas en heures ;
- tâche : « le technicien détermine la cause et les pièces ». Aucun diagnostic physique n'est
  déduit des variables anonymisées ;
- validation par un approbateur et consultation du statut de l'ordre ;
- rappel des limites de l'évaluation finale.

**Jetons** : ils sont saisis dans des champs de type mot de passe et gardés uniquement en
mémoire. Ils ne sont écrits ni dans le stockage du navigateur ni dans un cookie, ne figurent
dans aucune URL ni aucun journal, et aucun jeton n'est intégré au code.

**Tests automatisés** (`tests/test_scania_ui.py`, 6 tests) :

- en-têtes de la page et mentions obligatoires ;
- absence de stockage navigateur, de cookie et de journalisation dans le JavaScript ;
- contrôle d'empreinte des véhicules de démonstration ;
- statut en lecture seule, sans ordre avant approbation ;
- tirage figé et refus d'un véhicule réservé ;
- absence de véhicule réservé dans le jeu réel.

Résultats : **tous les tests SCANIA réussissent (147)** et `ruff check scania tests` ne
signale aucune erreur.

**Vérification réelle dans le navigateur intégré** (14/12/2026). Elle est distincte des tests
automatisés.

Conditions :

- API locale de test sur `127.0.0.1:8765`, avec la sélection C1 ;
- base GMAO temporaire hors dépôt ;
- jetons jetables générés pour la session, hors dépôt ;
- 2 836 Mo disponibles au départ.

Le service actuel n'a pas été touché, la base MLflow est restée inchangée (empreinte
vérifiée) et le serveur de test a été arrêté ensuite.

Sur ordinateur :

- chargement de la page et du modèle `scania-risk48-c1-final v1` ;
- véhicule 2745 : score 0,619, sous le seuil, « surveillance » ;
- véhicule 29151 : score 0,791, au-dessus du seuil 0,657407 ;
- refus de la proposition sans jeton (message dans la page) et avec un jeton invalide (403) ;
- proposition « Inspection à examiner » sur le créneau saisi, statut « En attente de
  validation humaine », **0 ordre de travail dans la base** ;
- jeton de l'agent refusé comme approbateur (403) ;
- validation par l'approbateur : ordre `MOCK-68daa7c51b3967d4` ouvert, approbateur
  `DEMO_APPROVER` (identifié par le serveur) ;
- statut consulté.

Sur mobile (375 × 812) :

- aucun débordement horizontal ;
- champs de jeton vides après rechargement ;
- même parcours : proposition, puis validation qui renvoie le même ordre (idempotence :
  1 brouillon, 1 ordre).

Contrôles complémentaires :

- stockage local et de session vides, aucun cookie ;
- aucun jeton dans les URL de ressources ni dans le journal du serveur ;
- aucune violation CSP dans la console. Les seules erreurs sont les deux réponses 403
  provoquées volontairement.

Les styles et les scripts sont bien appliqués. Le rendu n'a été vérifié qu'avec le moteur
du navigateur intégré (Chromium) ; aucun autre navigateur n'a été testé.

**Limites de la suite complète** : inchangées depuis la section 8 (`psycopg`, `paho` et
`torch` absents ; `postgres_password` requis par l'ancienne chaîne synthétique). **La suite
complète du dépôt n'est pas validée dans cet environnement.**

## 10. Étape 5 (import Docker de C1 et recette) : reportée le 14/12/2026

Le moteur Docker démarré seul, sans conteneur, a fait passer la mémoire disponible de
3 072 Mo à 849 Mo, sous la réserve de 1,5 Go. Docker Desktop a été arrêté. Aucun service
n'a été lancé et aucun import n'a été fait. `.wslconfig`, les images, les volumes et les
sélections V1 sont inchangés.

Bilan à cette date :

- **C1 et `/ui` sont validés localement** (sections 8 et 9) ;
- **V1 reste la seule version vérifiée dans Docker** (`SCANIA_DOCKER_RECEPTION.md`) ;
- **la recette Docker de C1 n'est pas réalisée : le déploiement Docker de C1 n'est pas
  validé.**

La préparation (option `--lock-out`, testée sur registres temporaires), le contrôle de la
source en lecture seule, les empreintes et la procédure de reprise se trouvent dans
[`SCANIA_REPRISE_DOCKER_C1.md`](SCANIA_REPRISE_DOCKER_C1.md).

## 11. CI élargie et paquet avec la page `/ui` (14/12/2026)

**CI** (`.github/workflows/scania.yml`) :

- `ruff check scania tests` ;
- **tous les tests SCANIA** (`pytest -q -rs tests/test_scania*.py`). Les tests ignorés sont
  listés dans le journal ;
- `psutil` et `dvc-data` sont ajoutés à l'installation de la CI uniquement : ils servent aux
  contrôles mémoire et DVC des scripts, pas à l'image de l'API.

La CI n'a ni données SCANIA, ni modèle, ni registre, ni holdout : rien de cela n'est
versionné dans Git.

**Simulation locale avant le push** : copie des seuls fichiers suivis par Git, sans
`data/raw`, `data/processed`, `artifacts` ni `mlruns`, et environnement neuf installé depuis
`scania/requirements.lock`. Résultats :

- `ruff` sans erreur ;
- **148 tests réussis et 2 ignorés faute d'artefacts** :
  - `test_predict_matches_direct_predictions_on_development_vehicles` : modèle final et
    données de développement absents ;
  - `test_real_demo_set_has_no_reserved_vehicle` : jeu de démonstration non construit.

Ces deux tests ne s'exécutent que sur une machine disposant des artefacts. Ils ont réussi en
local le 14/12/2026 (sections 8 et 9). Avant l'ajout de `dvc-data`, le test DVC de l'import
était lui aussi ignoré ; il réussit désormais.

**Paquet** : `scania/pyproject.toml` déclare `static/*.html`, `*.js` et `*.css` comme données
du paquet. Le wheel construit contient bien `scania/static/app.js`, `style.css` et `ui.html`.

Vérification hors du dépôt, dans un environnement neuf où seul le wheel est installé :

- `/ui`, `/ui/app.js` et `/ui/style.css` répondent 200 depuis `site-packages` ;
- la page s'affiche dans le navigateur intégré, styles appliqués et console sans erreur,
  avec un modèle factice : aucun modèle réel n'est chargé.

La CI refait cette vérification sur le wheel.

La suite complète du dépôt (ancienne chaîne synthétique) reste **non validée** dans cet
environnement.

## 12. Refonte visuelle de `/ui` en tableau de bord (14/12/2026)

Seuls `scania/static/` et les tests de l'interface changent. Restent inchangés : les
endpoints, le seuil du modèle chargé, les droits séparés, l'idempotence, la CSP (`'self'`
uniquement) et les jetons, gardés uniquement en mémoire.

**Présentation** :

- en-tête bleu nuit, parcours visible Véhicule → Analyse → Proposition → Validation, avec
  l'état de chaque étape ;
- cartes au relief discret et icônes SVG locales, sans police, image ni script distants ;
- mise en évidence du véhicule, du score, du seuil et de l'action proposée ;
- version, run, empreinte SHA-256, type de sortie, seuil exact et référence du brouillon
  regroupés dans un panneau secondaire « Détails techniques » ;
- limites dans un panneau repliable ;
- avertissement sur le score non calibré affiché une seule fois, dans l'analyse.

**Corrections et règles d'affichage** :

- l'attribut `hidden` est respecté (`[hidden] { display: none !important; }`) : les résumés
  vides ne s'affichent plus avant la sélection d'un véhicule ;
- sous le seuil, la page affiche « Seuil d'alerte non dépassé — aucun risque exclu », en
  couleur neutre et sans symbole suggérant que le véhicule est sûr ;
- l'issue connue du véhicule d'entraînement n'apparaît qu'après l'analyse, dans un volet
  « Contexte de démonstration » distinct de la prédiction ;
- états explicites : en attente, approuvé, ordre créé, erreur (message en ligne), et « non
  applicable » quand l'action est une surveillance (aucun ordre possible) ;
- aucune donnée inventée ; la seule jauge représente le score renvoyé par l'API et le seuil
  du modèle.

**Vérifications** :

- tests de l'interface, de l'API et de l'intégration C1 : 50 réussis ;
- `ruff check scania tests` sans erreur ;
- nouveaux tests : masquage des panneaux, contexte affiché seulement après l'analyse,
  libellé sous le seuil, aucune ressource distante.

**Vérification réelle** dans le navigateur intégré, avec une API locale C1 isolée (base GMAO
temporaire, jetons jetables hors dépôt) :

- sur ordinateur :
  - parcours complet avec le véhicule 29151 (au-dessus du seuil) ;
  - jeton de l'agent refusé comme approbateur (erreur affichée) ;
  - validation, puis ordre créé ;
  - navigation au clavier avec anneau de focus visible ;
- sur mobile (375 px) :
  - véhicule 2745, sous le seuil ;
  - proposition de surveillance, avec validation « non applicable » ;
  - aucun débordement horizontal ;
- aucune erreur de CSP ; les seules erreurs de console sont les refus 403 provoqués
  volontairement ;
- aucun jeton affiché ni journalisé.

**Changement de véhicule** (contrôle fait après le push de `2fb017e`, correctif dans le
commit suivant) :

- un changement de véhicule efface bien l'ancien score, le contexte, la proposition,
  l'approbation et la référence du brouillon ;
- défaut trouvé : une réponse lente obtenue pour le véhicule précédent s'affichait encore
  sous le nouveau véhicule (constaté pour l'analyse, avec une latence simulée dans la page) ;
- correctif : un numéro de génération, incrémenté à chaque sélection, fait ignorer toute
  réponse d'analyse, de proposition, de validation ou de statut obtenue pour un véhicule
  précédent ;
- vérifié dans le navigateur pour les quatre cas, avec une latence simulée ;
- une validation déjà envoyée reste enregistrée côté serveur, car c'est l'action de
  l'approbateur ; seul son affichage sous l'autre véhicule est supprimé ;
- test ajouté ; **tous les tests SCANIA : 153 réussis**, `ruff` sans erreur.
