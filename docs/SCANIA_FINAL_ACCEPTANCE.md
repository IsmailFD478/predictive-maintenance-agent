# SCANIA — validation finale non acquise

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
