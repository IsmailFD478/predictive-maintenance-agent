# SCANIA Predictive Maintenance Agent

Plateforme académique de maintenance prédictive combinant analyse de données SCANIA, modèles de machine learning, suivi des véhicules et aide à la décision pour les interventions de maintenance.

Le projet propose un parcours allant de l’ingestion des relevés jusqu’à la proposition d’une intervention, sa validation humaine et la création d’un ordre de travail dans une GMAO simulée.

## Membres de l’équipe

- **Asmaa EL RHERARI**
- **Ismail FAIDA**
- **Hind HILAL**

## Objectif

L’objectif est d’aider une équipe de maintenance à identifier les véhicules nécessitant une attention et à préparer une décision documentée.

La plateforme utilise des données du jeu **SCANIA Component X**. Elle fournit notamment :

- Un score de risque issu du modèle C1.
- Des explications associées aux résultats du modèle.
- Une interface de suivi du parc et d’aide à la décision.
- Une proposition de maintenance soumise à validation humaine.
- Un historique des décisions et des ordres de travail simulés.

## Parcours fonctionnel

1. **Sélection du véhicule** : choisir un véhicule disponible dans le parc.
2. **Analyse** : consulter le score de risque et les explications associées.
3. **Proposition** : préparer une action de surveillance ou d’inspection.
4. **Approbation** : lorsqu’une inspection est proposée, un responsable autorisé peut la valider.
5. **Suivi** : consulter l’historique des décisions et l’ordre de travail simulé.

La création d’une proposition nécessite un jeton agent. La validation et l’accès au registre nécessitent les droits prévus pour l’approbateur.

## Architecture

```text
Données SCANIA Component X
          │
          ▼
     Replay des relevés
          │
          ▼
  MQTT / service d’ingestion
          │
          ▼
      TimescaleDB
          │
          ├──────────────► Grafana : tableaux de bord
          │
          ▼
  Scoring et agent SCANIA
          │
          ├──────────────► MLflow : suivi des modèles
          │
          ▼
       API FastAPI
          │
          ▼
  Interface de maintenance
          │
          ▼
Validation humaine → GMAO simulée → Historique
```

## Technologies principales

| Domaine | Technologies |
|---|---|
| Langage | Python |
| API et interface | FastAPI, JavaScript, HTML, CSS |
| Conteneurisation | Docker, Docker Compose |
| Messagerie | MQTT, Eclipse Mosquitto |
| Base de données | PostgreSQL / TimescaleDB |
| Visualisation | Grafana |
| Suivi des modèles | MLflow |
| Qualité du code | Ruff, Pytest |
| Gestion de version | Git, GitHub Actions |
| Dépendances Python | `uv` |

## Prérequis

- Git
- Docker Desktop avec Docker Compose
- Python et `uv`
- Mémoire disponible suffisante pour les services
- Package privé des artefacts SCANIA requis pour le déploiement

Le package privé doit être obtenu auprès de l’équipe selon les modalités convenues. Il contient les artefacts nécessaires à la démonstration et n’est pas inclus dans ce dépôt.

## Déploiement local

Cloner le dépôt :

```powershell
git clone https://github.com/IsmailFD478/predictive-maintenance-agent.git
cd predictive-maintenance-agent
```

Consulter le guide de déploiement pour les prérequis et les détails propres à la version utilisée :

```text
docs/SCANIA_DEPLOYMENT.md
```

Avec un package privé disponible sur le Bureau, la commande documentée est :

```powershell
uv run --frozen python -m scripts.scania_deploy --bundle "$HOME\Desktop\SCANIA_DEPLOYMENT_INPUTS.zip"
```

Le lanceur vérifie les entrées nécessaires et démarre les services du projet.

Les adresses suivantes correspondent à la configuration locale documentée :

| Service | Adresse |
|---|---|
| Interface SCANIA | http://127.0.0.1:18002/ui |
| Grafana | http://127.0.0.1:13000 |
| MLflow | http://127.0.0.1:15001 |

Ces adresses sont locales à la machine sur laquelle la stack fonctionne.

## Utilisation

### Analyse et proposition

1. Ouvrir l’interface SCANIA.
2. Sélectionner un véhicule.
3. Lancer ou consulter son analyse.
4. Examiner le score et l’action proposée.
5. Si nécessaire, renseigner les créneaux d’intervention.
6. Saisir le **jeton agent** et préparer la proposition.

### Approbation

Pour une proposition nécessitant une inspection :

1. Accéder à l’étape d’approbation.
2. Vérifier le véhicule, l’action et le créneau proposé.
3. Saisir le **jeton approbateur**.
4. Valider la proposition.
5. Consulter l’ordre de travail généré dans la GMAO simulée.

Pour une action de **surveillance**, une validation d’inspection peut ne pas être applicable.

### Registre des décisions

Le registre permet à un approbateur autorisé de consulter les décisions enregistrées et de filtrer l’historique.

Les jetons sont propres à l’environnement de déploiement. Ils ne doivent pas être publiés dans GitHub ni transmis dans une conversation publique.

## Tests et qualité

Les contrôles suivants utilisent les dépendances verrouillées :

```powershell
uv run --frozen python -m ruff check .
uv run --frozen python -m ruff format --check .
uv run --frozen python -m pytest
```

Les résultats doivent être interprétés pour le **commit effectivement testé**. Les résultats de la CI sont disponibles dans l’onglet **Actions** du dépôt.

## État de validation

La version de déploiement présentée par l’équipe a notamment permis de vérifier :

- Huit services Docker indiqués comme sains.
- Six véhicules dans TimescaleDB.
- Quarante-six relevés et quarante-six scores.
- Une réponse HTTP 200 de l’interface `/ui`.
- Une décision d’inspection approuvée avec un ordre de travail simulé.

**La validation de la version combinant les PR #11 et #12 doit encore être confirmée avant de considérer l’intégration finale comme terminée.** Vérifier l’état actuel des PR et de la CI sur GitHub.

## Limites du projet

- Le projet est un **prototype académique et de recherche**.
- Le score C1 est un **score de risque non calibré** : il ne doit pas être présenté comme une probabilité de panne.
- Le score ne représente pas une durée de vie restante.
- Les pas de temps SCANIA sont anonymisés et ne doivent pas être convertis arbitrairement en heures.
- Les variables anonymisées ne permettent pas de déduire directement un diagnostic physique précis.
- La démonstration mentionnée utilise des véhicules de développement ; elle ne constitue pas une validation industrielle indépendante.
- Les propositions nécessitant une intervention restent soumises à une validation humaine.
- La GMAO utilisée dans le workflow présenté est **simulée**.
- Les résultats de démonstration sur six véhicules ne prouvent pas à eux seuls la performance sur l’ensemble du parc ou en production.

## Documentation

Selon les fichiers présents dans la version utilisée, consulter :

- `docs/SCANIA_DEPLOYMENT.md` : déploiement local.
- `docs/SCANIA_FINAL_ACCEPTANCE.md` : résultats et limites de validation.
- Les descriptions des PR GitHub : changements, revues et état de la CI.

## Données et utilisation

Les données de démonstration proviennent du jeu **SCANIA Component X**. Les conditions de téléchargement, d’utilisation et de partage des données et des artefacts doivent être vérifiées avant leur redistribution.

## Statut

Projet académique de maintenance prédictive. La livraison finale dépend de la validation de la version intégrée, de la revue de l’équipe et des contrôles GitHub applicables.
