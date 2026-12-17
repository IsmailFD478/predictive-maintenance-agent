> **Archive historique avant l'intégration du 17/12/2026.** Pour toute installation, suivre [le guide Windows commun](SCANIA_WINDOWS.md). Les commandes et résultats ci-dessous sont conservés pour la traçabilité.

# Reprise SCANIA en équipe

Asmaa EL RHERARI, Ismail FAIDA et Hind HILAL • 16 décembre 2026

## Récupérer le code

La livraison est sur `codex/scania-reprise-equipe`. Le dernier commit de code est
`05e9031b53489ab20a596115df00a8bcc43d6713`, issu de `feature/scania-real-data`
au commit `6bc88d3`. Prendre la tête de la branche de livraison pour avoir aussi ce guide.
Les commandes suivantes s'exécutent dans PowerShell avec Git et Python 3.12 x64.

Pour une première installation, partir d'un dossier parent.

```powershell
git clone --branch codex/scania-reprise-equipe https://github.com/IsmailFD478/predictive-maintenance-agent.git scania-equipe
Set-Location scania-equipe
git merge-base --is-ancestor 05e9031 HEAD
if ($LASTEXITCODE) { throw "Code de reprise absent" }
```

Pour un dépôt existant, vérifier que l'origine est bien celle ci-dessus. Si le dépôt est
modifié ou divergent, conserver son état et utiliser un nouveau clone dans un dossier vide.

```powershell
git remote get-url origin
git status -sb
if (git status --porcelain) { throw "Travail local à conserver" }
git fetch origin
git switch codex/scania-reprise-equipe
if ($LASTEXITCODE) { throw "Branche indisponible" }
git merge --ff-only origin/codex/scania-reprise-equipe
if ($LASTEXITCODE) { throw "Historique divergent" }
```

## Préparer Python et les archives

Créer une fois un environnement neuf à la racine. Le verrou SCANIA est distinct
du projet synthétique général. Les deux outils supplémentaires sont ceux de la CI.

```powershell
if (Test-Path .venv-scania-dai) { throw "Environnement déjà présent" }
py -3.12 -m venv .venv-scania-dai
$py = ".\.venv-scania-dai\Scripts\python.exe"
& $py -m pip install -r scania/requirements.lock psutil==7.2.2 dvc-data==3.18.3
if ($LASTEXITCODE) { throw "Installation incomplète" }
& $py -m pip check
```

Asmaa remet les ZIP hors Git par un canal privé. Aucun remote DVC partagé n'est
configuré. Le dossier de départ sur sa machine est `C:\DAI\Livraison-SCANIA-6bc88d3`.
Chez le destinataire, placer les deux fichiers dans `$HOME\Downloads\SCANIA`.

| Fichier | Octets | SHA-256 |
|---|---:|---|
| SCANIA-A-modeles-demo.zip | 1045219 | `4d38e8a01198e1286557c53d58a87691081aa04fe69dfc3d01961bafd2e5ba1a` |
| SCANIA-B-CSV-V2.zip | 707291808 | `c6290dc775fd9d04563fbbeb21671bdc710dfc27e43c6c3bac32e2ebe7dae60a` |

A contient C1, ses métadonnées, V1, les sélections historiques, les six véhicules et
les références d'import. B contient les neuf CSV officiels, les manifestes et le pointeur
DVC. Conserver l'attribution [SCANIA Component X V2](https://doi.org/10.5878/jvb5-d390)
et la licence CC BY 4.0. Ne jamais modifier les originaux.

```powershell
$py = ".\.venv-scania-dai\Scripts\python.exe"
& $py scripts/scania_unpack.py "$HOME\Downloads\SCANIA"
if ($LASTEXITCODE) { throw "Livraison non vérifiée" }
```

Ajouter `--demo-only` pour utiliser A seule. L'outil vérifie le ZIP avant extraction
temporaire, contrôle SHA256SUMS et TAILLES.tsv, installe les fichiers absents,
conserve les références Git et refuse toute différence sur un fichier de données existant.
En cas d'écart, isoler la copie et redemander l'original. Ne jamais adapter les manifestes.

## Importer et démarrer

Depuis la racine, exécuter les commandes suivantes. Le script vérifie les empreintes,
les références historiques et les sorties DVC avant de charger les modèles. Il crée
`artifacts/scania-team/registry.db` et des artefacts locaux dans `mlruns/`.
Les chemins de registre sont propres à chaque installation. Ne pas copier ces dossiers
d'une machine à l'autre. Les anciennes sélections restent documentaires.

```powershell
$py = ".\.venv-scania-dai\Scripts\python.exe"
& $py -m scania.restore v1
if ($LASTEXITCODE) { throw "Import V1 refusé" }
& $py -m scania.restore c1
if ($LASTEXITCODE) { throw "Import C1 refusé" }
```

Une relance doit indiquer `reused_version` et `selection_unchanged` vrais.
Les identifiants du destinataire peuvent différer. Aucun alias n'est affecté.

Dans une console dédiée, choisir explicitement C1. Le modèle par défaut du dépôt reste V1.
Pour revenir à V1, arrêter avec Ctrl+C, remplacer `local/c1` par `local/v1` et relancer.

```powershell
$py = ".\.venv-scania-dai\Scripts\python.exe"
Remove-Item Env:MLFLOW_TRACKING_URI -ErrorAction SilentlyContinue
$env:SCANIA_SELECTION = "artifacts/scania-team/local/c1/selection.json"
$env:SCANIA_DB = "artifacts/scania-team/demo-orders.db"
& $py -m uvicorn scania.api:app --host 127.0.0.1 --port 8012
```

Ouvrir [l'interface](http://127.0.0.1:8012/ui) et vérifier
[la santé](http://127.0.0.1:8012/health) avec `sha256_verified` vrai.
Pour activer la GMAO simulée, définir les deux variables ci-dessous **avant** Uvicorn
dans la même console. Utiliser deux jetons aléatoires ASCII distincts, fournis séparément
à l'agent et à la personne habilitée. Remplacer DEMO_APPROVER par son identifiant.
Ne pas journaliser les jetons. Fermer la console après la séance.

```powershell
$env:SCANIA_WRITE_TOKEN = [Net.NetworkCredential]::new("", (Read-Host "Jeton agent" -AsSecureString)).Password
$hash = & $py -c "import getpass,hashlib; print(hashlib.sha256(getpass.getpass('Jeton approbateur : ').encode()).hexdigest())"
$env:SCANIA_APPROVERS = "DEMO_APPROVER=$hash"
```

L'agent propose. Seul l'approbateur humain valide une inspection avec créneau futur.
La démonstration utilise des véhicules d'apprentissage et ne mesure aucune performance.
C1 reste RESEARCH_ONLY, score non calibré, seuil 0.657407128264385. Les 48 pas
anonymisés ne représentent pas 48 heures. Ne pas réentraîner, reconstruire la démo,
relancer le holdout ou exécuter `dvc repro`.

## Docker de démonstration

Sur un poste neuf, démarrer Docker Desktop en mode Linux. Vérifier la mémoire avant
chaque étape, garder 1,5 Gio libres et arrêter si elle manque. Vérifier d'abord les
images et volumes existants. Construire V1 seulement si absente. Utiliser des noms
distincts pour C1 et ne jamais lancer le profil training.

```powershell
(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1MB
docker image ls
docker volume ls
docker compose -f compose.scania.yml config --quiet
# Poste neuf uniquement
docker compose -f compose.scania.yml build mlflow api
docker compose -f compose.scania.yml up -d --no-build --wait mlflow
& $py -m scania.restore v1 --docker
if ($LASTEXITCODE) { throw "Import Docker V1 refusé" }
docker build -t scania-maintenance-api:c1-equipe -f scania/Dockerfile .
& $py -m scania.restore c1 --docker
if ($LASTEXITCODE) { throw "Import Docker C1 refusé" }
docker run --rm -d --name scania-equipe-demo --network scania-maintenance_default -p 127.0.0.1:8023:8000 -e SCANIA_WRITE_TOKEN -e SCANIA_APPROVERS -e SCANIA_SELECTION=/models/selection.json -e SCANIA_DB=/state/orders.db -e SCANIA_DEMO_DIR=/demo -v "${PWD}\artifacts\scania-team\docker\c1:/models:ro" -v "${PWD}\data\processed\scania-demo:/demo:ro" scania-maintenance-api:c1-equipe
```

Ouvrir [la démo Docker](http://127.0.0.1:8023/ui) après démarrage.
La GMAO est temporaire. Pour V1, arrêter le conteneur puis remplacer `docker\c1`
par `docker\v1` et l'étiquette par `scania-maintenance-api:latest`.
La sélection historique dans `artifacts/scania-docker` ne désigne pas ce nouveau registre.
Ne pas démarrer le service API par défaut de Compose avec cette ancienne sélection.

```powershell
docker stop scania-equipe-demo
docker compose -f compose.scania.yml stop mlflow
```

Conserver le volume de suivi. Ne pas utiliser `down -v`.

## Résultats sur la machine de reprise

Le 16 décembre 2026, les deux ZIP ont été extraits séparément, comparés aux
originaux vérifiés, puis contrôlés à nouveau avec scania_unpack sans écrasement.
Python 3.12.10, 155 tests SCANIA réussis avec les fichiers locaux, 13 avertissements
(SQLAlchemy et noms des colonnes SimpleImputer). Sur copie sans données, 153 réussis
et deux ignorés. Après correction de l'affichage en console Windows, les dix tests
d'import et de restauration ont réussi. Ruff est passé.

| Modèle | Run local | Run Docker | Seuil |
|---|---|---|---:|
| V1 | `4b5b3a3aa9094a4cbc83c04b7c0b947e` | `11f024fc7364432db1dbaefd513faff7` | 0.93 |
| C1 | `56a6a2f294e540548310098ad83db3e7` | `54b49cb7b7c14c6aa0d0dfad597334ea` | 0.657407128264385 |

Les quatre imports ont donné la version 1, 422 colonnes, SHA-256 vérifié,
sans alias. Le second passage a réutilisé la version sans changer la sélection.
Au premier essai V1 Docker, un caractère Unicode de MLflow a interrompu la sortie
Windows après transfert et avant enregistrement de version. La reprise UTF-8 a réussi.

Les six scores C1 suivants sont identiques en local et sous Docker.
La tolérance absolue de 1e-9 a été fixée avant la recette. Écart maximal observé de 0.
V1 a aussi donné un écart maximal de 0 sur les six démonstrations et les historiques
de validation 10, 16, 18, 23, 45 et 726, sans utiliser les étiquettes.

| Véhicule | Score C1 |
|---:|---:|
| 2745 | 0.6191593898913478 |
| 29151 | 0.7914320994720752 |
| 9495 | 0.0762789042051301 |
| 33023 | 0.0036462603716684054 |
| 13414 | 0.19489568017743225 |
| 29118 | 0.001771082712204751 |

Pour chaque API, six refus HTTP 403 ont été vérifiés (jeton absent, incorrect
ou mauvais rôle pour chaque action). La répétition de la proposition a donné le même
brouillon, aucun ordre avant validation, un seul ordre OPEN après validation simulée
et répétition. Les vérifications d'écriture ont été faites par HTTP sur des bases
isolées. Dans le navigateur, C1 Docker a affiché les six choix et le score 0,791
au-dessus du seuil pour 29151, sans erreur de console ni violation CSP observée.
Ces vérifications ne constituent pas une validation de production.

## Contribution et suite

Asmaa remet les archives par canal privé. Ismail et Hind vérifient les deux ZIP puis
créent chacun leur registre. Conserver l'archive source hors du dépôt et ne jamais
commiter une base, un modèle, une donnée, un environnement ou un jeton.
Un stockage DVC partagé reste facultatif et nécessite un emplacement autorisé.

Après intégration de cette livraison, partir de la branche commune à jour. Avant
intégration, garder le clone de démonstration à part. Utiliser une branche personnelle
par tâche et ouvrir une PR vers `feature/scania-real-data`, sans modifier `main`
ni fusionner la PR nº 1. Exemple pour Hind, à adapter au nom et à la tâche.

```powershell
if (git status --porcelain) { throw "Conserver le travail local avant de changer de branche" }
git fetch origin
git switch -c hind/controle-interface origin/feature/scania-real-data
# Après modification et vérification des fichiers choisis
git add -p
git diff --cached --stat
git commit -m "SCANIA - contrôle de l'interface"
git push -u origin HEAD
```

Pour les tests de développement, utiliser le même environnement 3.12.

```powershell
& $py -m pip install -r scania/requirements.lock pytest==9.2.0 ruff==0.17.7 psutil==7.2.2 dvc-data==3.18.3
$env:MLFLOW_DISABLE_TELEMETRY = "true"
$env:DO_NOT_TRACK = "1"
$env:OMP_NUM_THREADS = "2"
$env:OPENBLAS_NUM_THREADS = "2"
& $py -m ruff check scania tests scripts/scania_unpack.py
$tests = (Get-ChildItem tests/test_scania*.py).FullName
& $py -m pytest -q -rs @tests
```

Les tests sur fichiers réels sont conditionnels. Un clone avec les ZIP n'inclut pas
la préparation consolidée de développement ni le holdout. Ces fichiers ne sont pas
nécessaires à l'application. Ne pas les reconstruire pour obtenir un compteur de tests.
