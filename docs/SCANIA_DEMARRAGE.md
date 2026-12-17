> **Archive historique avant l'intégration du 17/12/2026.** Pour toute installation, suivre [le guide Windows commun](SCANIA_WINDOWS.md). Les commandes et résultats ci-dessous sont conservés pour la traçabilité.

# Migration SCANIA — prototype expérimental

Cette branche ajoute une chaîne **distincte** pour les données réelles SCANIA Component X.
Le simulateur et les services d'usine existants restent des démonstrations séparées.
Les anciens résultats sur 20 graines ne valident pas les nouveaux modèles.

## Nature du modèle et de l'agent (exigence du professeur)

Le professeur demande que le groupe **entraîne son propre modèle sur les données réelles**,
sans utiliser de modèle préentraîné (par exemple Qwen ou Llama). En conséquence :

- **Modèle prédictif :** entraîné par le groupe sur SCANIA Component X avec scikit-learn
  (`HistGradientBoostingClassifier`, comparé à une régression logistique et à une baseline
  majoritaire), suivi dans MLflow, aucun poids préentraîné. Le modèle de démonstration est
  la v1 (`scania-risk48`, statut `RESEARCH_ONLY`, AP de validation 0,0723).
- **Agent :** workflow LangGraph **déterministe** (évaluer le risque → chercher un créneau →
  préparer une proposition), sans LLM ni modèle de langage, préentraîné ou non. Il n'apprend
  rien et ne génère pas de texte : il applique des règles explicites au score du modèle.
- Aucun LLM préentraîné ne doit être ajouté au projet.

## Données et tâche

Source officielle : https://researchdata.se/en/catalogue/dataset/2024-34/2
DOI : 10.5878/jvb5-d390. Licence : CC BY 4.0.
Auteurs : Kharazian, Lindgren, Magnússon, Steinert, Andersson Reyna, SCANIA Component X,
Scientific Data (2025), DOI 10.1038/s41597-025-04802-6.
Les CSV sont réels, anonymisés et perturbés pour protéger les informations industrielles.
Les empreintes vérifiées sont dans `docs/scania-source-manifest.json`.

Cible initiale : **réparation/remplacement observé dans les 48 pas anonymisés**.
Ce proxy d'événement ne fournit ni diagnostic physique ni RUL exacte.
Les caractéristiques anonymisées ne sont jamais renommées température/vibration.
Les spécifications sont téléchargées et conservées mais non utilisées par cette baseline numérique.

Pour une mesure au temps t et une fin d'étude T :
- événement observé : y=1 si 0 <= T-t <= 48, sinon y=0 ;
- véhicule censuré : y=0 seulement si T-t >= 48 ; sinon observation exclue.
- validation et test : une prédiction au dernier relevé ; y=1 pour class_label 1..4.
- les trois ensembles officiels sont disjoints par véhicule.

Premier entraînement : sous-échantillon aléatoire de **5 000 véhicules train**, graine 42,
8 observations repères régulièrement réparties au maximum par véhicule, pondération
inverse du nombre de repères retenus. Les historiques de ces véhicules restent complets.
La validation et le test officiels sont complets. Ce premier résultat ne représente pas
un entraînement sur les 23 550 véhicules disponibles. `--max-vehicles 0` utilise tout le train.

Caractéristiques : âge en pas, nombre de relevés, dernière valeur, moyenne des 5 derniers
relevés, pente entre premier et dernier de ces 5 relevés, proportion manquante.
Fréquences irrégulières conservées ; aucune interpolation avec le futur.
Imputation et standardisation apprises sur train uniquement.

## Installation Windows PowerShell

Ouvrir PowerShell dans le dépôt contenant ce document. Python 3.12 est requis par le dépôt.
Le composant SCANIA a son environnement séparé, sans Torch et sans modification de `uv.lock`.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\SCANIA_WINDOWS.ps1 -Step install
powershell -ExecutionPolicy Bypass -File scripts\SCANIA_WINDOWS.ps1 -Step download
powershell -ExecutionPolicy Bypass -File scripts\SCANIA_WINDOWS.ps1 -Step prepare
powershell -ExecutionPolicy Bypass -File scripts\SCANIA_WINDOWS.ps1 -Step train
powershell -ExecutionPolicy Bypass -File scripts\SCANIA_WINDOWS.ps1 -Step evaluate
powershell -ExecutionPolicy Bypass -File scripts\SCANIA_WINDOWS.ps1 -Step test
```

À 8 Go de RAM : fermer Docker pendant la préparation et l'entraînement. Les lectures sont
par blocs et le train limité ; l'usage mémoire maximal reste à mesurer sur Windows.
Arrêter chaque étape si elle échoue. Ne pas recopier un ancien environnement virtuel.

## Expériences, registre et qualification

`scania.train` compare Dummy/prior, régression logistique pondérée, gradient boosting.
Le seuil et le modèle sont choisis sur validation uniquement, coût FP=1/FN=10,
**hypothèse du projet**, pas la matrice officielle du challenge.
L'accuracy n'est pas le critère de sélection. Le test est lu uniquement par `--evaluate`.
Le modèle retenu, les colonnes et le seuil sont sauvegardés ensemble.
Chaque run contient métriques de validation, paramètres, empreintes train/code et modèle.
Le registre donne un numéro de version exact ; `selection.json` fige cette version et le run.
Tous les modèles restent `RESEARCH_ONLY`.

```powershell
.\.venv-scania\Scripts\mlflow.exe ui --backend-store-uri sqlite:///scania-mlflow.db --port 5002
.\.venv-scania\Scripts\python.exe -m scania.promote --min-recall 0.8 --min-precision 0.2
```

La qualification accepte ou refuse selon validation et amélioration du coût de la majorité.
Un refus n'est pas contourné en baissant les seuils après consultation du test.
L'alias `validation-qualified` ne constitue pas une autorisation de maintenance industrielle.

## DVC

Initialisation déjà réalisée dans cette branche ; données brutes décrites par `data/raw/scania.dvc`.
Le cache DVC brut (~1,65 Go) n'est pas dans Git. Un autre poste peut retélécharger les CSV
avec le script et vérifier leurs empreintes. Pour partager le cache, configurer un remote
commun à l'équipe puis `dvc push`, sans exposer les identifiants dans `.dvc/config`.

```powershell
.\.venv-scania\Scripts\dvc.exe repro
.\.venv-scania\Scripts\dvc.exe status
```

Les trois étapes DVC sont préparation, entraînement/validation, test. La base/les artefacts
MLflow constituent un état externe persistant : un cache DVC seul ne recrée pas le registre.
Sur un nouveau poste sans le serveur MLflow d'origine, refaire **l'entraînement** :
`dvc repro --force scania_train scania_test`.
Le MLflow local SQLite contient des chemins d'artefacts propres au poste ; utiliser le serveur
Docker pour partager les modèles entre le trainer et l'API. Ne pas transférer seulement sa base.

## API et Docker Compose (ports distincts des TP)

L'API charge une version explicite depuis MLflow, sans repli vers un modèle de démonstration.
Elle échoue au démarrage si la version ou l'artefact est absent. Le volume du modèle est en lecture seule.

Pour une exécution locale, laisser `selection.json` pointer sur le registre local :
```powershell
$env:SCANIA_WRITE_TOKEN = [guid]::NewGuid().ToString('N')
.\.venv-scania\Scripts\python.exe -m uvicorn scania.api:app --host 127.0.0.1 --port 8002
```
Documentation interactive : http://localhost:8002/docs ; santé : http://localhost:8002/health.
Conserver le jeton dans ce terminal pour tester les écritures via l'en-tête `x-write-token`.
Ne jamais le committer. Les prédictions ne nécessitent pas de jeton ; l'API reste locale.

**Séparation des artefacts Docker.** Dans `compose.scania.yml`, le trainer écrit uniquement
dans `artifacts/scania-docker/` et l'API Docker lit ce dossier en lecture seule.
Aucun service ne monte `artifacts/scania`, `artifacts/scania-v2` ni `artifacts/scania-ablation`
(ni un dossier parent) : les sélections Windows, liées au registre SQLite local, ne peuvent
pas être écrasées. Le test `test_compose_cannot_overwrite_local_v1_v2_artifacts` le vérifie.
Ne pas copier `scania-mlflow.db` dans le conteneur MLflow : ses chemins d'artefacts
(`file:///C:/…`) ne sont pas valables dans Docker.

Les commandes ci-dessous **réentraînent la v1 contre le MLflow Docker** (nouveaux runs,
nouvelle version de registre, dans `artifacts/scania-docker/`). Elles n'ont pas encore été
exécutées ; la voie privilégiée est d'importer le modèle v1 existant (procédure à valider)
plutôt que de réentraîner :
```powershell
docker compose -f compose.scania.yml up -d --build --wait mlflow
docker compose -f compose.scania.yml --profile training run --rm trainer
docker compose -f compose.scania.yml up -d --wait api
docker compose -f compose.scania.yml ps
curl.exe -sS http://localhost:8002/health
```
La sélection produite dans `artifacts/scania-docker/selection.json` est lue par l'API Docker.
MLflow Docker : http://localhost:5003 (le port 5002 reste celui de l'interface MLflow Windows).
L'ancien Compose du simulateur n'est pas démarré par ces commandes.

### Import du modèle v1 existant dans MLflow Docker (voie privilégiée, non encore exécutée)

`python -m scania.import_model` copie **le fichier `.joblib` déjà enregistré**, sans
réentraînement ni nouvelle métrique, et refuse un registre de destination identique à la
source. Le registre Windows `scania-mlflow.db` n'est que lu.

1. Contrôle en lecture seule (sans Docker) : registre Windows → run `5db3393c…`, SHA-256 du
   fichier local identique à l'artefact enregistré, empreinte DVC de `artifacts/scania`
   identique au `dvc.lock`, scikit-learn identique à `scania/requirements.lock` :
   ```powershell
   .\.venv-scania\Scripts\python.exe -m scania.import_model check
   ```
2. Démarrer uniquement MLflow Docker, puis importer depuis l'hôte (port 5003) en écrivant
   une sélection qui pointe vers `http://mlflow:5000` pour l'API dans Docker :
   ```powershell
   docker compose -f compose.scania.yml up -d --build --wait mlflow
   .\.venv-scania\Scripts\python.exe -m scania.import_model import --target-uri http://localhost:5003 --selection-uri http://mlflow:5000 --out artifacts/scania-docker
   ```
   L'import crée l'expérience `scania-risk48-docker-import`, un run portant la provenance en
   tags (run, version et SHA-256 source, commit Git, empreinte DVC) et les métriques de
   validation **recopiées** (`copied_source_metric.*`, aucune métrique calculée), puis une
   version de `scania-risk48` dont le numéro est celui que renvoie MLflow Docker. Le fichier
   est retéléchargé depuis la destination et son SHA-256 comparé à la source **avant**
   l'écriture de `artifacts/scania-docker/selection.json`. Aucun alias ; `RESEARCH_ONLY`.
   Une relance réutilise la version déjà vérifiée. Une sélection Docker différente n'est
   remplacée qu'avec `--replace-selection` (l'ancienne est conservée en
   `selection.previous-<date>.json`).
3. Démarrer l'API et comparer `/predict` sur un véhicule de **validation** avec l'API locale
   (lancer alors l'API locale sur un autre port que 8002, par exemple 8012) :
   ```powershell
   docker compose -f compose.scania.yml up -d --wait api
   curl.exe -sS http://localhost:8002/health
   ```

## Agent et GMAO de test

`POST /predict` : vehicle_id + observations (time_step, values anonymisées).
`POST /agent/proposals` : même corps + contraintes manuelles (créneaux, durée, échéance).
Le graphe LangGraph expose sa trace : évaluer risque -> chercher créneau -> préparer proposition.
Il est **déterministe, sans LLM** (voir « Nature du modèle et de l'agent »), et ne prédit
aucune valeur supplémentaire.
Absence d'historique suffisant ou >20 % de valeurs manquantes au dernier relevé : revue de données.
La valeur de 20 % est une garde du prototype, à valider, pas une règle SCANIA.

Aucune conversion pas -> heures/calendrier. Sans échéance manuelle et créneau compatible,
le système exige une planification humaine. Le planning est une donnée de démonstration.
`POST /gmao-mock/drafts/{draft_id}/approve` crée l'OT après approbation humaine.

**Droits séparés** (en-tête `x-write-token` dans les deux cas) :
- `SCANIA_WRITE_TOKEN` : droit de **proposition** (agent) ; il ne permet jamais d'approuver ;
- `SCANIA_APPROVERS` : approbateurs humains, sous la forme `NOM=sha256(jeton);NOM2=...`.
  L'API ne connaît que les empreintes. L'approbateur enregistré est celui **identifié par
  le jeton côté serveur** ; un nom déclaré dans le corps doit lui correspondre (sinon 403).
  Sans `SCANIA_APPROVERS` valide, les approbations sont désactivées (503).

Calcul d'une empreinte sans afficher le jeton :
```powershell
.\.venv-scania\Scripts\python.exe -c "import getpass,hashlib;print(hashlib.sha256(getpass.getpass('Jeton : ').encode()).hexdigest())"
```
Jetons et empreintes vont uniquement dans `.env` (jamais commité).

SQLite conserve brouillons, approbations et OT. Après approbation, le brouillon passe au
statut `APPROVED` (avec `order_id`, approbateur, horodatage) ; son identifiant reste
l'empreinte de la proposition initiale. Propositions et approbations rejouées sont idempotentes.
Les OT sont de **vraies écritures dans un mock local**, pas dans une GMAO industrielle.
La pièce et la cause précise doivent être déterminées par le technicien.

## Limites et reste du sujet

Le prototype ne livre pas encore : RUL avec incertitude/survie, modèles d'anomalie réappris
sur SCANIA, SHAP/diagnostic métier validé, connexion à une GMAO externe, inventaire réel,
streaming MQTT SCANIA vers TimescaleDB et dashboard SCANIA complet. Un agent LLM n'est
pas prévu : l'agent reste un workflow déterministe (exigence : pas de modèle préentraîné).
Le pipeline MQTT/Grafana de l'usine synthétique existante ne réalise pas ces adaptations.
Les services Docker et le workflow GitHub Actions doivent être exécutés avant toute revendication
sur leur validation. La CI exclut les téléchargements lourds et l'entraînement complet.

La suite du projet consiste à traiter ces limites, puis à produire le rapport final et la vidéo.
Ce jalon ne signifie donc pas que le sujet complet est terminé.

Les mesures du premier jalon et son refus de promotion sont dans
[SCANIA_RESULTATS_INITIAL.md](SCANIA_RESULTATS_INITIAL.md).
La règle « données réelles » du professeur remplace le choix synthétique du brief initial.
