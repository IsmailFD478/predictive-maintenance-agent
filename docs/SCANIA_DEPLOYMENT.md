# Déploiement reproductible SCANIA — L3

## Prérequis

Git, uv, Docker Desktop, Docker Compose et espace mémoire suffisant.
Le package privé SCANIA_DEPLOYMENT_INPUTS.zip est fourni séparément.

## Commande de lancement

    uv run --frozen python -m scripts.scania_deploy --bundle "$HOME\Desktop\SCANIA_DEPLOYMENT_INPUTS.zip"

Le lanceur vérifie les artefacts, génère les secrets, construit l'image,
initialise les services et rejoue les données SCANIA réelles.

## Services

- SCANIA : http://127.0.0.1:18002/ui
- Grafana : http://127.0.0.1:13000
- MLflow : http://127.0.0.1:15001

## Résultats vérifiés

- 8 services permanents sains.
- 6 véhicules réels.
- 46 relevés et 46 scores.
- Modèle C1 vérifié par SHA-256 et DVC.
- Ordre de travail simulé MOCK-a94808ef1fdd7b5d approuvé.
- Réutilisation de la version MLflow au redémarrage.
- Package minimal sans secrets, vérifié avant installation.

## Sécurité et limites

Secrets locaux dans artifacts/deployment, hors Git.
Ne pas supprimer les volumes pour un redémarrage normal.
Prototype de recherche : score non calibré, validation humaine obligatoire,
GMAO simulée et démonstration sur des véhicules de développement.
