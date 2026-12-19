# SCANIA sur Windows · installation commune

**Asmaa EL RHERARI · 17 décembre 2026.** La référence technique est
[l'intégration d'Ismail FAIDA](INTEGRATION_SCANIA.md) au commit `5a0084d`.
Le [rapport de validation](SCANIA_AVANCEMENT_2026-12-17.md) distingue les résultats
des trois environnements. Le [guide du 16 décembre](SCANIA_REPRISE_EQUIPE.md)
reste utile pour les empreintes des deux ZIP uniquement.

## Chemin d'un relevé

```mermaid
flowchart LR
  R[Replay de développement] -->|MQTT QoS 1| M[Mosquitto]
  M --> I[Ingestion et contrôles]
  I -->|relevés valides| T[(TimescaleDB)]
  I -->|rejets| T
  L[(Registre MLflow)] -->|sélection et SHA-256| S[C1 et SHAP]
  T -->|historique au pas t| S
  S -->|score, alerte, facteurs| T
  T -->|épisode en alerte| A[Agent de suivi]
  W[Calendrier atelier] --> A
  A -->|proposer| API[API et LangGraph]
  L --> API
  API -->|brouillon| G[(GMAO simulée)]
  H[Approbateur habilité] --> UI["/ui"]
  UI -->|analyse ou validation| API
  API -->|après approbation| G
  G -->|statut via API| A
  A -->|suivi et notifications| T
  T --> F[Grafana]
```

L'agent consulte le dernier état par véhicule. Une alerte intermédiaire peut ne plus
être active à son passage. Le scorer note chaque relevé. L'interface peut aussi
analyser directement un historique figé via /predict. Cette voie ne teste pas MQTT.
Les contributions SHAP sont additives sur les log-odds et ne déterminent aucune cause.

## 1. Récupérer les fichiers sans écraser un poste existant

PowerShell, Git, uv et Docker Desktop Linux avec Compose acceptant `!override`.
Dans un dossier parent libre, avant fusion de la PR nº 3 :

```powershell
git clone --branch asmaa/validation-windows-documentation https://github.com/IsmailFD478/predictive-maintenance-agent.git scania-validation
Set-Location scania-validation
git status -sb
uv sync --frozen
if ($LASTEXITCODE) { throw "Installation incomplète" }
uv pip check
uv run --frozen python scripts/scania_unpack.py "$HOME\Downloads\SCANIA"
if ($LASTEXITCODE) { throw "ZIP à vérifier" }
```

Recevoir séparément SCANIA-A-modeles-demo.zip et SCANIA-B-CSV-V2.zip. Le script
compare les empreintes du ZIP, les tailles et les fichiers. Ne jamais adapter un
manifeste à un écart. Pour mettre à jour une copie propre déjà sur cette branche,
utiliser `git fetch origin` puis `git merge --ff-only origin/asmaa/validation-windows-documentation`.
En cas de divergence garder la copie et cloner ailleurs. Après fusion utiliser main.

## 2. Démarrer une instance dédiée

Les commandes créent un environnement de service privé sous artifacts/asmaa-win,
avec identifiants générés et sélection MLflow distincte des anciennes sélections.
Le fichier de surcharge ne remplace pas le Compose commun. Il limite les ports à
127.0.0.1, utilise une image commune, un worker MLflow et désactive l'exécution des
jobs MLflow inutiles à l'import. Ne jamais imprimer la configuration résolue ni les
variables. Ne pas utiliser une sélection d'une autre machine.

```powershell
$env:PYTHONUTF8 = "1"
docker context show
docker ps
docker volume ls --filter label=com.docker.compose.project=asmaa-win-5a0084d
Get-NetTCPConnection -State Listen | Where-Object LocalPort -in 1883,5433,3000,5001,8002
(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1MB
```

Si des ports sont pris ou le projet existe, ne pas l'écraser. Pour une nouvelle
recette choisir un autre nom après `-p` et des ports libres. Les scripts de mesure
ci-dessous supposent les ports indiqués. Vérifier la mémoire entre les étapes,
arrêter le projet dédié si elle approche 1,5 Gio. Laisser une marge pour le build.

```powershell
uv run --frozen python -m scripts.scania_windows_setup
if ($LASTEXITCODE) { throw "Préparation refusée" }
$dc = @('compose','-p','asmaa-win-5a0084d','--env-file','artifacts/asmaa-win/.env','-f','docker-compose.yml','-f','artifacts/asmaa-win/override.yaml')
docker @dc --profile synthetique --profile replay config --quiet
docker build -t asmaa-validation:5a0084d .
if ($LASTEXITCODE) { throw "Construction interrompue" }
docker @dc up -d --no-build --wait mosquitto timescaledb grafana
docker @dc up -d --no-build --wait mlflow ingestion
if ($LASTEXITCODE) { throw "Vérifier les services" }
uv run --frozen python -m scania.restore c1 --tracking-uri http://127.0.0.1:5001
if ($LASTEXITCODE) { throw "Import refusé" }
docker @dc up -d --no-build --wait scania-api scania-scorer scania-agent
docker @dc ps
Invoke-RestMethod http://127.0.0.1:8002/health
```

Une fois la configuration créée, conserver le même projet pour les redémarrages.
Attendre `healthy` et db-init terminé avec code 0. Contrôler le nom
`scania-risk48-c1-final`, sha256_verified vrai et seuil 0.657407128264385.
Ouvrir [l'interface](http://127.0.0.1:8002/ui), [MLflow](http://127.0.0.1:5001)
et [le parc Grafana](http://127.0.0.1:3000/d/scania-fleet). Les secrets Grafana
restent dans le fichier privé. Ne jamais distribuer la base SQLite.

## 3. Choisir un seul parcours

**Démonstration interactive.** Les ZIP permettent immédiatement d'utiliser /ui.
Le replay standard demande aussi le protocole figé, absent des ZIP. Sur un poste
disposant déjà du fichier, vérifier sa référence DVC avant de diffuser. Sur un
nouveau poste demander ce fichier de contrôle à l'équipe par canal privé.

```powershell
$protocol = "data/processed/scania-v2/protocol.json"
if (!(Test-Path $protocol) -or (Get-FileHash $protocol -Algorithm MD5).Hash -ne "3b081a200eec26408c55dc6aecc27010") { throw "Protocole absent ou différent" }
docker @dc --profile replay run --rm --no-deps scania-replay python -m scania.replay
```

Ne pas utiliser `make scania-replay` sur une base à conserver car cette cible ajoute
`--reset`. Dans /ui, seul le jeton d'agent permet de proposer. Le responsable valide
avec le jeton distinct du fichier local .scania-approver-token. La liste de suivi
Grafana et une proposition manuelle /ui peuvent désigner des brouillons différents.

**Mesure automatisée sur le poste de validation uniquement.** Lire le
[protocole](SCANIA_PROTOCOLE_WINDOWS.md). Utiliser un projet vierge, la liste positive
consolidée déjà disponible et une destination de résultats neuve. Le rôle humain est
simulé sur la GMAO de test. Aucun ordre réel. La mesure refuse une base déjà alimentée.

```powershell
uv run --frozen python -m scripts.scania_windows_probe
```

Résultats privés dans `artifacts/asmaa-win/validation.json`. Le rapport versionné
dans reports est la copie examinée de la recette du 17 décembre. Ne pas le remplacer.

## 4. Arrêter sans supprimer de volume

```powershell
docker @dc stop
docker @dc ps
```

Ne pas arrêter Docker Desktop si d'autres projets l'utilisent. Ne jamais lancer le
profil synthétique, une commande de réentraînement ou une nouvelle évaluation finale
pour préparer la démonstration. Les contributions se font par branche personnelle
et PR vers main, après revue et sans push forcé.
