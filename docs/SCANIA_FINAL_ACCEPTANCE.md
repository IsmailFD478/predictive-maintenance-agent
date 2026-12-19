# SCANIA - Journal de validation finale

Référence de base : `a95af61` (main, PR #10). Cette branche reste en cours de validation.

## Modifications vérifiées

- Replay idempotent des relevés absents. Les historiques supplémentaires et doublons sont refusés.
- Profils de déploiement 6, 26 et 100 paramétrables, avec graine reproductible.
- Lecture du parc et du dernier score TimescaleDB par l'API et sélection dans le frontend.
- Contrôle d'accès au statut GMAO pour l'agent ou l'approbateur.
- Contrôle transactionnel de la capacité lors de l'approbation.
- Refus des propositions obsolètes, expiration des créneaux, rejet et annulation.
- Statuts de surveillance et revue des données sans approbation ; réconciliation des décisions manuelles et automatiques de la GMAO simulée vers TimescaleDB.

Le package `SCANIA_DEPLOYMENT_INPUTS.zip` a restauré 11 fichiers vérifiés. Le profil six véhicules contient 6 véhicules et 46 relevés attendus. Aucun replay réel de ce worktree ni score en base n'a été validé.

## Vérifications

- Tests ciblés des transitions, du registre, du parc, du replay et des réservations : 21 réussis.
- Ruff check et format : réussis.
- Les deux tests auparavant échoués ont réussi isolément avec environ 2 116 Mo disponibles. La RAM n'est pas une cause établie pour le test du superviseur.
- La suite globale s'est interrompue sans bilan. Exécutée en deux processus : 276 réussis, 1 ignoré, 1 échec, 9 désélectionnés. L'échec `test_build_counts_exclusions_and_checks_causality` vient du garde mémoire : 1 475 Mo disponibles sous les 1 500 Mo requis. Aucun seuil ni test n'a été contourné.
- Couverture : non mesurée.

`train_tte.csv` n'est pas disponible. `train_specifications.csv` est présent dans le package vérifié. Les profils 26 et 100 n'ont pas été exécutés.

## Docker

La stack précédente `scania-deployment-hind` a été arrêtée temporairement avec autorisation, sans supprimer ses volumes. Le projet distinct `scania-deployment-stabilized` a construit son image et démarré MLflow, puis le lanceur s'est arrêté deux fois à sa barrière de sécurité mémoire (seuil 1 536 Mo ; 1 448 Mo lors de la première tentative). MLflow de la nouvelle stack a été arrêté. La stack précédente a été redémarrée avec les mêmes volumes ; ses huit services sont sains.

La validation Docker du nouveau code sur six véhicules et 46 relevés reste **non réalisée** : ingestion, scores, frontend, SHAP, Grafana, approbation, droits, registre, reprise et persistance de la nouvelle version n'ont pas de preuve d'intégration. La synchronisation TimescaleDB n'est pas validée contre une base réelle. `SCANIA_FINAL_RELEASE_READY` ne peut pas être déclaré.

## Démarrage et reprise

Après validation et avec les ressources nécessaires :

    uv run --frozen python -m scripts.scania_deploy --bundle C:\Users\hindh\Desktop\SCANIA_DEPLOYMENT_INPUTS.zip --vehicles 6 --project scania-deployment-stabilized

Le même lancement republie seulement les relevés absents. Les scores manquants sont pris en charge par le service de scoring. Les jetons sont générés localement par le lanceur dans `artifacts/deployment`, hors Git. Le redémarrage utilise le même projet et les volumes existants.

## Travaux restants

Valider la stack stabilisée avec plus de 1 536 Mo libres pendant toutes les barrières du lanceur, puis exécuter la suite globale dans des conditions mémoire suffisantes. Les volumes des deux projets doivent être conservés.


## Actualisation du 19 décembre 2026

Cette section actualise les constats historiques précédents.

### Déploiement Docker

- Projet : scania-deployment-stabilized.
- Huit services opérationnels et sains.
- Profil de six véhicules : 46 relevés et 46 scores présents.
- Marqueur SCANIA_DEPLOYMENT_READY obtenu.
- API, frontend, Grafana et MLflow accessibles.
- Persistance des données vérifiée après redéploiement.
- Correction du renouvellement de l'image dans override.yaml.
- Concordance des images des cinq services applicatifs vérifiée.
- Conservation des fichiers de configuration et des jetons.

### Modèle

- Modèle : scania-risk48-c1-final, version 1.
- Empreinte SHA-256 vérifiée.
- Seuil : 0.657407128264385.
- Contrat de 422 variables.
- Scores de risque, non probabilités calibrées.
- Statut scientifique : RESEARCH_ONLY.

### Tests logiciels

- Première suite ciblée : 38 tests réussis.
- Deuxième suite ciblée : 40 réussis, 1 ignoré, 1 désélectionné.
- Quatre tests desktop E2E confirmés lors d'une nouvelle exécution.
- Six contrôles RBAC réussis sur le déploiement Docker.
- Ruff check, Ruff format et git diff --check conformes.

### Acceptation métier GMAO

Dix contrôles réussis dans un conteneur Docker isolé,
avec une base SQLite indépendante et des jetons temporaires.

- Véhicule 10 : score 0.8031619186809531, inspection.
- Véhicule 16 : score 0.555585077928526, surveillance.
- Prédiction sans écriture.
- Séparation des droits agent et approbateur.
- Création et rejeu idempotent des propositions.
- Refus des approbations invalides.
- Approbation humaine et création d'un ordre simulé.
- Huit approbations concurrentes : un seul ordre créé.
- Bilan : quatre brouillons et deux ordres.
- Rapport : all_passed=true, code de sortie 0.

### Périmètre de validation

Le profil six véhicules est opérationnel.
Les tests métier utilisent une GMAO simulée.
La réconciliation avec TimescaleDB doit encore être vérifiée
sur le déploiement réel.
La validation scientifique, les profils 26 et 100 véhicules,
la suite globale et la couverture ne sont pas attestés
par cette campagne.

## Validation complementaire du 19 decembre 2026

- Reconciliation frontend, GMAO simulee et TimescaleDB verifiee sur le vehicule 29151.
- Ordre MOCK-c7e42922452dd1f3 et approbation humaine persistants.
- Correction de la duree des inspections selon inspection_minutes.
- Deduplication transactionnelle des propositions pour une meme observation.
- Protection contre les doubles ordres et les creneaux expires.
- Campagnes ciblees : 47 tests reussis, 1 ignore ; 43 tests reussis ; 10 tests reussis.
- Ces campagnes comportent des tests communs.
- Redploiement : 8 services healthy, 6 vehicules, 46 releves, 46 scores.
- Identite des images verifiee pour les 5 services applicatifs.
- Integrite SHA-256 du modele C1 confirmee.
- INSPECTION_DURATION: PASS
- PROPOSAL_DEDUPLICATION: PASS
- APPROVAL_IDEMPOTENCE: PASS
- SCANIA_DOCKER_WORKFLOW_ACCEPTANCE_PASSED

Les decisions historiques sont conservees sans modification retroactive.
Le modele reste RESEARCH_ONLY et la GMAO LOCAL_TEST_MOCK.
La suite globale, la validation scientifique et les profils 26 et 100
vehicules ne sont pas attestes par cette campagne.
