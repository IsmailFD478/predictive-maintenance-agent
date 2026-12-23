# Déploiement reproductible SCANIA — L3

> Version à installer : branche `claude/elegant-volta-la23x7` (PR 14), recettée sous Windows avec C1 et la RUL sur `f19e95c`. Les sections datées plus bas sont historiques.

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

## Finalisation Asmaa, Hind et Ismail

La PR nº 9 combine la RUL d'Asmaa et l'interface de Hind avec main a95af61.
La revue effective d'un autre membre reste nécessaire avant fusion. La PR nº 11
de Hind reste en stabilisation, avec validation réelle TimescaleDB encore attendue.
Le présent lanceur conserve donc la version déjà intégrée de la chaîne d'Ismail.

Le registre du déploiement possède sa sélection dans artifacts/deployment/c1.
Il préserve les sélections utilisées par les autres instances locales.
La RUL optionnelle est activée si les deux fichiers dans artifacts/scania-rul
satisfont les empreintes épinglées. Toute sélection absente ou invalide laisse C1
utilisable. Aucune extrapolation des quantiles, aucune conversion en calendrier.

Package local de livraison, extérieur au dépôt,
C:/DAI/SCANIA_LIVRAISON_FINALE/SCANIA_DEPLOYMENT_INPUTS_RUL.zip
(695 318 octets), SHA-256
ff01b4a1d675a4d122bf82cf5ca16f2f7b98ccfa69acb501fbce1bb8dd19ab3f.
Les 13 fichiers ont été extraits et vérifiés par install_bundle dans un répertoire
temporaire. SHA256SUMS, empreinte du ZIP et instructions accompagnent le package.
Le canal autorisé et l'accès effectif du professeur restent à fournir. Aucune URL
de téléchargement n'est disponible. Transmettre le ZIP et son empreinte séparément.

Après clonage de la branche de finalisation et uv sync --frozen, lancer
uv run --frozen python -m scripts.scania_deploy --bundle <chemin-du-ZIP>.
Ports et secrets privés du lanceur restent ceux de la section Services.
Arrêt sans suppression de volume depuis la racine du dépôt avec
docker compose -p scania-deployment-hind --env-file artifacts/deployment/.env
-f docker-compose.yml -f artifacts/deployment/override.yaml
-f artifacts/deployment/model.yaml -f artifacts/deployment/rul.yaml stop.

| Exigence | Implémentation et preuve | État |
|---|---|---|
| F1 collecte | MQTT, ingestion, TimescaleDB, replay de développement | Réalisé |
| F2 profil normal sain | Aucune annotation de périodes saines validée | Non réalisé |
| F3 anomalies et dérives | Score C1 supervisé, sans détecteur de normalité validé | Partiel |
| F4 RUL | Cox censuré, deuxième relevé, baseline Kaplan-Meier | Expérimental |
| F5 explication | SHAP de C1, séparé de la RUL | Réalisé |
| F6 planification | Créneaux humains, calendrier atelier | Prototype |
| F7 OT | GMAO simulée, deux rôles, approbation, idempotence | Prototype |
| F8 interface | Identité Hind, Decision Center, Grafana | Réalisé |

Le professeur doit valider la définition des périodes de référence avant tout
apprentissage d'un profil normal. La censure ne signifie pas un état sain.
Cette décision ne bloque pas la livraison du prototype existant.
Résultats scientifiques dans SCANIA_BILAN.md et SCANIA_RUL_RESULTATS.md.
Cox améliore le classement mais pas le Brier moyen face à Kaplan-Meier.
La RUL concerne la réparation observée, aucune durée physique garantie.

Données SCANIA Component X V2, DOI 10.5878/jvb5-d390, CC BY 4.0.
Attribuer les auteurs du dataset selon sa notice. Mesures anonymisées, aucune
identification de pièce ou de cause mécanique déduite. Aucun ordre réel.
Ismail a intégré la chaîne commune, Hind l'identité visuelle, le Decision Center
et le déploiement, Asmaa la validation Windows, les mesures et la RUL.
Le profil normal et la validation de la PR nº 11 restent des tâches distinctes.

## Recette de finalisation mesurée

Le 19 décembre 2026, campagne locale unique avec pytest-cov sur scania,
ingestion et scripts, 278 tests réussis, 9 intégrations désélectionnées,
19 avertissements. Couverture de lignes 51 % (2 604 / 5 060), branches non
mesurées. Les scripts de déploiement restent peu couverts par les tests unitaires.
Un test supplémentaire d'intégrité optionnelle a aussi réussi après la correction
de l'isolation des sélections. mypy avec explicit-package-bases,
follow-imports=silent et ignore-missing-imports réussit sur les deux scripts
de livraison. Ce résultat ne constitue pas un typage complet du projet.

Roue construite, Docker construit, huit services sains, six véhicules,
46 relevés et 46 scores. C1 vérifié par SHA-256, RUL disponible.
29151 donne 0,791 et une inspection simulée approuvée après refus HTTP 403
du rôle agent. Répéter proposition et approbation conserve le même identifiant.
2745 donne 0,619 et une surveillance. Aucun nouvel apprentissage ni métrique
scientifique recalculée. Grafana et MLflow répondent HTTP 200.
Affichage des deux véhicules, SHAP, quantiles non estimables et accès au Decision
Center vérifiés dans le navigateur intégré. Le contrôle de Chrome natif était
indisponible via l'outil de navigation. Les preuves locales restent sous artifacts.
