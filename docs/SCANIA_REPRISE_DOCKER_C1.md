> **Archive historique avant l'intégration du 17/12/2026.** Pour toute installation, suivre [le guide Windows commun](SCANIA_WINDOWS.md). Les commandes et résultats ci-dessous sont conservés pour la traçabilité.

# SCANIA — reprise de la recette Docker de C1 (procédure, non exécutée)

**Statut au 14/12/2026 : recette Docker de C1 non réalisée. Le déploiement Docker de C1
n'est pas validé.**

## 1. Où en est-on

| Élément | État |
|---|---|
| C1 dans l'API, en local (Windows, registre SQLite) | validé : tests automatisés et vérification réelle (`SCANIA_PLAN_INTEGRATION.md`, sections 8 et 9) |
| Page `/ui` en local, avec C1 | validée dans le navigateur intégré, sur ordinateur et mobile (section 9) |
| V1 dans Docker | déjà vérifiée le 13/12/2026 (`SCANIA_DOCKER_RECEPTION.md`) ; inchangée |
| Import de C1 dans MLflow Docker et recette Docker de C1 | **non réalisés** (blocage mémoire, section 2) |

## 2. Blocage mémoire (mesures du 14/12/2026)

Ces mesures ont été prises sur la machine Windows de 8 Go, Chrome fermé.

| Moment | Mémoire disponible |
|---|---|
| Avant Docker | 3 072 Mo |
| Moteur Docker Desktop démarré, **aucun conteneur** | 849 Mo |
| Après `docker desktop stop` | 2 530 Mo libres (VM WSL encore à 635 Mo) |

Le moteur seul consomme environ 2,2 Go et fait passer la machine sous la réserve de 1,5 Go
avant même MLflow et l'API. Aucun service n'a donc été démarré. Il n'y a eu ni import, ni
création ou suppression d'image ou de volume, ni modification de `.wslconfig`.

L'hypothèse selon laquelle MLflow et l'API tiendraient avec une limite WSL de 1,5 Go **n'est
pas démontrée** et n'a pas été testée.

## 3. Préparation déjà faite (commitée, testée sur registres temporaires)

- `scania/import_model.py` :
  - option `--lock-out`, pour vérifier le dossier source contre sa propre sortie DVC
    (`artifacts/scania-final-c1` dans `pipelines/scania-final/dvc.lock`) et non contre
    celle de V1 ;
  - refus d'écrire une sélection dans `artifacts/scania-final-c1`.
- Tests ajoutés dans `tests/test_scania_import.py` :
  - dossier protégé ;
  - vérification DVC sur la sortie nommée, avec refus de la sortie V1 par défaut ;
  - option disponible dans la ligne de commande.
- Le chargeur de l'API (`scania.api.load_selected`) vérifie `import_verified_sha256` dans
  une sélection Docker : une empreinte différente bloque le démarrage.

**Contrôle de la source exécuté le 14/12/2026**, en lecture seule et sans Docker
(`reports/scania-c1-docker-source-check.json`) :

- registre Windows `scania-risk48-c1-final` v1 → run `9d7a9606…` ;
- fichier local identique à l'artefact enregistré (SHA-256 `75fa3c55…`) ;
- seuil 0.657407128264385, 422 colonnes ;
- scikit-learn 1.8.0, comme la version figée dans l'image ;
- sortie DVC vérifiée (`6f56a05263fdbfb7176553726d1392fa.dir`) ;
- base MLflow et `mlruns/` inchangés.

Le champ `metrics_copied_from_source` est vide : le script ne recopie que les métriques
`validation_*`, et le run C1 n'en contient pas. Les métriques finales restent dans
`reports/scania-final-evaluation.json` ; l'import n'en calcule aucune.

Mesures mémoire brutes : `reports/scania-c1-docker-memory-block.log`.

## 4. Prérequis de la machine de reprise

- Environ **4,5 Go disponibles ou plus avant de démarrer Docker**. Cette valeur est estimée
  à partir des 2,2 Go du moteur, de la réserve de 1,5 Go et d'une marge pour MLflow et
  l'API ; **elle n'a pas été mesurée**.
- Docker Desktop, le volume `scania-maintenance_scania-tracking` (registre Docker qui contient
  V1) et l'image V1 existants. Sur une autre machine, il faut d'abord reproduire la
  réception V1 (`SCANIA_DOCKER_RECEPTION.md`).
- Le dépôt au commit de cette procédure, `.venv-scania` et le registre Windows
  `scania-mlflow.db` (lecture seule ; jamais copié dans Docker).

## 5. Artefacts nécessaires et empreintes SHA-256 (fichiers sur disque au 14/12/2026)

| Fichier | SHA-256 |
|---|---|
| `artifacts/scania-final-c1/model.joblib` | `75fa3c5526177009388b403c5057034ae20c4dbebb18400c90f129b2a44e9243` |
| `artifacts/scania-final-c1/metadata.json` | `02518ffcd897d39f33d9bfcaba593c274f3512c64eb1ea148dd6575b6c068af7` |
| `pipelines/scania-final/dvc.lock` | `5bacf28ff928224f04fa27c51d58b022da2a44493f08fbc0319d178512c816d9` |
| `scania/requirements.lock` | `eaeb78a126cf538dc455ca8257dba26c99f8a398c840636f514e27a637cc9bbe` |
| `scania/Dockerfile` | `95905923d2f68f6552200b695ff23831a62b19c8d3c69ebcb58dc91cbc00dc0d` |
| `compose.scania.yml` | `97c86d3946b4df029294b1acb1f14dc9ee4df10ee6c31dd52d8024c8628a3c7c` |
| `artifacts/scania-docker/selection.json` (V1 Docker, à ne pas modifier) | `c0af10af13cad4c8894a3722effb4a5cba23358574f5ca2ed7375363563b15ab` |
| `data/processed/scania-demo/manifest.json` | `1fe65cd4f48640bb71d964415ff1db0da8c13af7b51b060c0fb3eb2665d74173` |
| `data/processed/scania-demo/vehicles/2745.json` | `0292bbdc75c5db8086c089d8b212923ac342441a1945585a3e75664d6b39ccae` |
| `data/processed/scania-demo/vehicles/29151.json` | `56257bcd4ba6d564170b979aac6643fe91a8b8ca9a9c7862d2da9fd43d31d5ad` |
| `data/processed/scania-demo/vehicles/9495.json` | `9d9ea2dce0ac8f28a12f817240ab9a5b219810651ab6f4d402f9d4e179886657` |
| `data/processed/scania-demo/vehicles/33023.json` | `362ab9d5e6cae4bf7ed2c47853ea5caa6001961d64839232d583fa476f8985fb` |
| `data/processed/scania-demo/vehicles/13414.json` | `1ad54de7e20b6dc98e19f9aad1b022706b80bbd4240b3c4e50c1cd98e4aacbd9` |
| `data/processed/scania-demo/vehicles/29118.json` | `a59a4d20d3bdaaf5fd93c7ee10cbf0abae75b304c832919be3eef36cb329e432` |

Registre Windows : `scania-risk48-c1-final` v1, run `9d7a9606e57e4aed9bf70ba97e132a4e`,
artefact `model/model.joblib`.

Les fichiers versionnés par Git (sélections, Dockerfile, compose) peuvent changer
d'empreinte selon la conversion des fins de ligne. Pour eux, la référence est le contenu
Git ; pour les données et le modèle, c'est l'empreinte ci-dessus.

## 6. Procédure de reprise (PowerShell, à la racine du dépôt)

Chaque étape commence par une mesure de la mémoire. Si moins de 1,5 Go reste disponible,
on arrête et on revient en arrière (section 7).

```powershell
.venv-scania\Scripts\python.exe -c "import psutil; print(round(psutil.virtual_memory().available/2**20))"
```

**1. Vérifier les empreintes** de la section 5 (`Get-FileHash -Algorithm SHA256 <fichier>`),
puis lancer le contrôle de la source, en lecture seule :

```powershell
.venv-scania\Scripts\python.exe -m scania.import_model check --source-selection config/scania/selection-c1-final.json --source-dir artifacts/scania-final-c1 --dvc-lock pipelines/scania-final/dvc.lock --lock-out artifacts/scania-final-c1
```

**2. Démarrer seulement MLflow Docker**, avec l'image existante et sans `--build` :

```powershell
docker compose -f compose.scania.yml up -d mlflow
```

**3. Importer C1** dans une sélection Docker **distincte**
(`artifacts/scania-docker-c1/`). La sélection V1 `artifacts/scania-docker/` n'est pas
modifiée. La version utilisée est celle que renvoie le registre Docker, et l'empreinte est
vérifiée après téléchargement :

```powershell
.venv-scania\Scripts\python.exe -m scania.import_model import --source-selection config/scania/selection-c1-final.json --source-dir artifacts/scania-final-c1 --dvc-lock pipelines/scania-final/dvc.lock --lock-out artifacts/scania-final-c1 --target-uri http://localhost:5003 --out artifacts/scania-docker-c1
```

**4. Construire une image API sous une étiquette distincte**, sans remplacer l'image V1 :

```powershell
docker build -t scania-maintenance-api:c1 -f scania/Dockerfile .
```

**5. Lancer l'API C1 sur le port 8023**, avec une base GMAO de démonstration isolée. Le
fichier de jetons jetables est hors Git, par exemple dans `%TEMP%`. Il contient
`SCANIA_WRITE_TOKEN=...` et `SCANIA_APPROVERS=DEMO_APPROVER=<sha256 du jeton approbateur>`.

```powershell
docker run -d --name scania-api-c1-demo --network scania-maintenance_default -p 127.0.0.1:8023:8000 --env-file $env:TEMP\scania-c1-tokens.env -e MLFLOW_TRACKING_URI=http://mlflow:5000 -e SCANIA_SELECTION=/models/selection.json -e SCANIA_DB=/state/orders-c1-demo.db -e SCANIA_DEMO_DIR=/demo -v "${PWD}\artifacts\scania-docker-c1:/models:ro" -v "${PWD}\data\processed\scania-demo:/demo:ro" -v scania-gmao-c1-demo:/state scania-maintenance-api:c1
```

**6. Recette** :

- `/health` doit renvoyer `scania-risk48-c1-final`, la version du registre Docker,
  `sha256_verified: true`, l'empreinte `75fa3c55…` et le seuil 0.657407128264385.
- `/predict` sur les 6 véhicules de démonstration. Comparer aux scores de l'API locale
  (sélection C1 Windows) avec une **tolérance absolue de 1e-9, annoncée avant le test**.
- `/ui` : chargement, CSP sans violation, puis le parcours proposition → approbation →
  ordre.
- Refus :
  - proposition sans jeton et avec un jeton invalide ;
  - jeton de l'agent utilisé comme approbateur.
- Aucun ordre avant l'approbation. Une seconde approbation donne le même ordre
  (idempotence).
- Conserver les journaux et les réponses dans `reports/`, sans les jetons.

## 7. Arrêt et retour arrière

```powershell
docker stop scania-api-c1-demo
```

```powershell
docker rm scania-api-c1-demo
```

```powershell
docker compose -f compose.scania.yml stop mlflow
```

Le retour arrière vers V1 ne demande aucune modification. Le service V1 utilise toujours
`artifacts/scania-docker/selection.json` et l'image V1. L'entrée C1 du registre Docker et le
volume `scania-gmao-c1-demo` peuvent rester en place. Leur suppression éventuelle se décide
à part et ne fait pas partie de cette procédure.
