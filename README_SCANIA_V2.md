> **Archive historique avant l'intégration du 17/12/2026.** Pour toute installation, suivre [le guide Windows commun](docs/SCANIA_WINDOWS.md). Les commandes et résultats ci-dessous sont conservés pour la traçabilité.

# SCANIA v2 — expérience séparée, validation mesurée, holdout non évalué

Modèle entraîné par le groupe sur SCANIA avec scikit-learn, sans modèle préentraîné ;
l'agent reste un workflow déterministe sans LLM (voir docs/SCANIA_DEMARRAGE.md).

## Pourquoi une v2

Analyse rapportée de la validation v1 (chiffres **non tracés par un artefact versionné**,
à recalculer avant toute citation) : le meilleur seuil avec rappel >=80 % donnerait
110 vrais positifs, 2 995 faux positifs et 3,54 % de précision. Le modèle v1 n'atteint donc
pas 20 % de précision à ce rappel. Le seuil 0,5724 ne doit pas être promu.
Les valeurs 80 % / 20 % sont des critères proposés pendant le projet (assistant IA),
**pas des exigences chiffrées confirmées par le professeur** ni une garantie du dataset.

Ce correctif ajoute uniquement de nouveaux fichiers. Il ne remplace ni `scania/train.py`,
ni `scania/data.py`, ni les artefacts de v1, ni la sélection chargée par l'API actuelle.

## Changements proposés

- Niveaux positifs transformés par log1p, pour réduire les différences d'échelle.
- Accroissements par pas anonymisé ; décréments signalés comme candidats de remise à zéro,
  sans les interpréter automatiquement comme des pannes.
- Proportions des classes d'histogrammes, variations récentes et entropie. La moyenne
  d'indice de bin est un descripteur numérique, pas une grandeur physique.
- Spécifications catégorielles réelles des véhicules, encodées sur train uniquement.
- Quatre relevés tirés aléatoirement sans remise par véhicule d'apprentissage, avec
  historique disponible jusqu'à chaque relevé. Une observation censurée sans suivi
  suffisant est exclue. Chaque véhicule contribue un poids total de 1.
- Deux tailles d'arbres fixées avant entraînement (15 et 31 feuilles), 180 itérations.
  Pas d'arrêt précoce par découpage aléatoire de lignes d'un même véhicule.
- Comparaison sur average precision de validation, parmi les modèles satisfaisant les
  deux exigences s'il en existe. Sinon, meilleur candidat AP conservé comme expérimental.
- Seuil : meilleure précision parmi les seuils satisfaisant simultanément rappel 80 %
  et précision 20 %. À défaut, maximum F2 de validation, sans acceptation artificielle.

Une transformation de compteurs anonymisés est une hypothèse à évaluer : les valeurs
n'ont pas toutes nécessairement le même sens industriel. Aucune amélioration n'est garantie.
Il faudra ensuite comparer des ablations, sans toucher au nouveau jeu réservé.

**État de l'ablation :** `scania.ablation` a été ajouté et exécuté le 13 décembre 2026
(familles de caractéristiques, validation seule, holdout non lu). Protocole, résultats et
limites : [docs/SCANIA_ABLATION.md](docs/SCANIA_ABLATION.md).

## Nouveau groupe réservé

Le test officiel a déjà été consulté pendant v1. La v2 n'ouvre aucun fichier `test_*.csv`.
Elle retrouve les 5 000 IDs v1 par le même tirage `sample(random_state=42)` sur train_tte,
puis réserve aléatoirement 20 % des autres véhicules avec une graine distincte.
Aucun véhicule réservé ne sert à l'entraînement ou au réglage des seuils v2.

Le jeu réservé reçoit un relevé tiré au hasard par véhicule ; les censures non évaluables
sont exclues. Cette population de repères n'est pas identique au test officiel. Son futur
score devra être présenté séparément et ne sera pas directement interchangeable avec v1.
Le fichier holdout.parquet est préparé mais **jamais lu par la fonction train**. Ne pas
l'utiliser pour explorer des modèles ; une évaluation finale sera ajoutée après verrouillage.
La validation officielle reste l'ensemble de développement.

## Fichiers et exécution

La v2 est composée de `scania/v2.py`, `tests/test_scania_v2.py`, ce document,
`pipelines/scania-v2/dvc.yaml` et `.github/workflows/scania-v2.yml`. Aucun CSV n'est
versionné ; les neuf fichiers officiels déjà vérifiés par SHA-256 sont réutilisés.
Aucune dépendance supplémentaire n'est requise dans l'environnement `.venv-scania`.

Depuis le dossier du projet, PowerShell :

```powershell
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$env:OMP_NUM_THREADS = '2'
$env:OPENBLAS_NUM_THREADS = '2'
$env:MLFLOW_DISABLE_TELEMETRY = 'true'
$env:DO_NOT_TRACK = '1'

.\.venv-scania\Scripts\python.exe -m pytest -q tests\test_scania_v2.py
.\.venv-scania\Scripts\python.exe -m scania.v2 prepare --max-train-vehicles 5000
.\.venv-scania\Scripts\python.exe -m scania.v2 train
```

Exécuter les étapes séparément, en s'arrêtant à la première erreur. Fermer Docker pendant
ces calculs, sur la machine de 8 Go. Le sous-ensemble reste limité à 5 000 véhicules
pour cette première v2 ; la composition du train change parce que le groupe réservé
est exclu. Augmenter le volume seulement après mesure de la consommation mémoire.

Résumé de préparation : data/processed/scania-v2/quality.json.
Résultats : artifacts/scania-v2/validation.json et selection.json.
Expérience MLflow : scania-risk48-v2 ; même registre SQLite local que v1, nom de modèle distinct.
Aucun alias de production n'est attribué, même si accepted=true sur validation.
L'ancien scania.promote concerne v1 ; ne pas l'utiliser pour qualifier v2.
L'API v1 ne sait pas encore extraire ce nouveau schéma : ne pas modifier son selection.json.

DVC, à la place des deux commandes de préparation/entraînement :
```powershell
.\.venv-scania\Scripts\dvc.exe repro pipelines/scania-v2/dvc.yaml
```
Le serveur/registre MLflow est un état externe ; le cache DVC seul ne le reconstruit pas.
**État réel :** l'exécution Windows du 12 décembre 2026 a utilisé les commandes Python
directes, pas `dvc repro` ; il n'existe donc pas de `pipelines/scania-v2/dvc.lock`.
`dvc status` signale aussi des empreintes différentes pour la v1 sous Windows ; la cause
reste à confirmer avant toute normalisation ou `dvc commit`.

## Résultats mesurés sur Windows (12 décembre 2026)

Source : `artifacts/scania-v2/validation.json`, `selection.json`, `quality.json` locaux
(non versionnés) et MLflow local `scania-mlflow.db`, expérience `scania-risk48-v2`.

Préparation : 4 977 véhicules d'apprentissage effectifs (5 000 tirés), 15 849 exemples,
544 positifs, 4 151 repères censurés exclus. Validation officielle : 5 046 véhicules,
136 positifs (taux de base 2,7 %). Groupe réservé : 3 710 véhicules, préparé dans
`holdout.parquet`, **aucun modèle évalué dessus**.

| Run MLflow | Feuilles | AP validation | Seuil | Précision | Rappel | TP | FP | FN |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ec1ffe57…` | 15 | 0,0493 | 0,473 | 4,48 % | 52,9 % | 72 | 1 536 | 64 |
| `46e55a78…` | 31 | 0,0592 | 0,376 | 5,08 % | 40,4 % | 55 | 1 028 | 81 |

Candidat retenu par la règle fixée : 31 feuilles, enregistré `scania-risk48-v2` version 1,
`accepted=false`, sans alias. Pour comparaison sur la même validation, le gradient boosting
v1 (run Windows `5db3393c…`) obtient une AP de 0,0723 et la régression logistique v1 0,0613 :
**la v2 ne fait pas mieux que la v1**. Avec 136 positifs, l'incertitude de ces écarts n'est
pas encore estimée. L'ablation par familles (docs/SCANIA_ABLATION.md) montre que les
histogrammes et les spécifications aident, mais n'explique pas à elle seule l'écart avec la v1.

## Vérifications du correctif

Tests sur petits jeux artificiels destinés à vérifier le code : censure, absence de futur,
proportions, remises à zéro, spécification inconnue, séparation des IDs, préparation sans
fichier officiel de test, entraînement/enregistrement MLflow sans lecture de holdout.
Ces tests ne mesurent pas les performances SCANIA réelles.
Les 12 tests v2 (et les 18 tests v1) passent sous Windows avec `.venv-scania`.
Le workflow `.github/workflows/scania-v2.yml` n'a pas encore été exécuté sur GitHub.

Ce jalon ne livre pas encore la RUL, la qualification industrielle, la GMAO externe ou
l'intégration du nouveau schéma dans l'API/Docker. Ces travaux dépendent des résultats v2.
