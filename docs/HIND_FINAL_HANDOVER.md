# Transfert final de la contribution Hind HILAL

> **Mise à jour du 23 décembre 2026.** Le paquet RUL authentique a été reçu, vérifié et validé avec C1 sous Windows (`f19e95c`). La version réunie est proposée dans la PR 14, qui attend l'accord de l'équipe. Les mentions plus bas d'un paquet RUL absent décrivent l'état du 21 décembre. Résultats : [VALIDATION_FINALE_SCANIA.md](VALIDATION_FINALE_SCANIA.md).

## Contributions publiées

La PR #11, fusionnée dans `main` au commit `6bba94a`, livre la reprise du replay, le parc TimescaleDB dans l'API et le frontend, les contrôles d'accès, les réservations transactionnelles, le refus des propositions obsolètes ou expirées, les statuts métier, la réconciliation GMAO simulée et la déduplication des décisions. Son dernier commit est `7bdab00`. La PR #13 (`7fa152e`) réunit ces changements avec la PR #12 RUL d'Asmaa. Elle reste ouverte en brouillon.

## Preuves disponibles

La CI #39 de la PR #11 et la CI #42 de la PR #13 sont vertes. L'intégration locale a obtenu 291 tests réussis, 2 ignorés et 9 désélectionnés. La stack `scania-deployment-stabilized` présente huit services sains. TimescaleDB contient six véhicules, 46 relevés et 46 scores. La route `/ui` répond 200 dans le conteneur API. Les contrôles du workflow métier et de la persistance sont détaillés dans `SCANIA_FINAL_ACCEPTANCE.md`. Les résultats historiques sont conservés séparément dans `reports/scania-final-acceptance.json`.

## Déploiement reproductible

Utiliser Python et `uv sync --frozen`, Docker Desktop et le guide `SCANIA_DEPLOYMENT.md`. Depuis la racine du dépôt, lancer `uv run --frozen python -m scripts.scania_deploy --bundle <chemin-du-ZIP> --vehicles 6 --project scania-deployment-stabilized`. Le lanceur crée les jetons localement sous `artifacts/deployment`, hors Git. Consulter le guide pour les accès à `/ui`, Grafana et MLflow. Conserver les volumes au redémarrage. Les scores C1 sont des scores non calibrés et la GMAO reste simulée. Une approbation humaine est obligatoire avant tout ordre.

## Package privé

Le ZIP C1 existant est `C:\Users\hindh\Desktop\SCANIA_DEPLOYMENT_INPUTS.zip` (648192 octets, SHA-256 `82723098CCFDB83AFA452DDF4B75F597E7AFD3FC51305D2C945F7CDF0A197016`). Ses 11 fichiers ont été vérifiés. Le ZIP RUL mentionné dans le guide, `C:\DAI\SCANIA_LIVRAISON_FINALE\SCANIA_DEPLOYMENT_INPUTS_RUL.zip`, est absent sur cette machine. Asmaa doit fournir le package RUL authentique et son empreinte. Ismail doit confirmer l'adresse Google du professeur et les droits de redistribution avant tout partage. Prévoir Google Drive avec accès restreint en lecture seule, puis transmettre le ZIP et son empreinte séparément. Ne jamais inclure les jetons ou les fichiers `.env` privés.

## Actions restantes attribuées

Le nouvel installateur graphique Windows est décrit dans
`SCANIA_INSTALLER_WINDOWS.md`. Sa recette C1 locale sur la branche
d'intégration a vérifié les huit services, les 6/46/46 données et scores,
le parcours de proposition et d'approbation, l'arrêt, le redémarrage et la
réinstallation avec volumes conservés. Le ZIP RUL authentique reste absent
de ce poste ; sa validation combinée revient à l'équipe qui possède ce ZIP.

- **Asmaa** fournit les artefacts RUL authentiques et confirme leurs empreintes.
- **Ismail et Asmaa** valident la version combinée en Docker sur la PR #13, notamment RUL, C1, agent, GMAO et persistance. Ils vérifient la CI sur le commit final et les revues requises.
- **Ismail** coordonne l'adresse du professeur, les conditions de distribution, le partage privé, la fusion de la PR #12 et de la PR #13 selon les règles du dépôt, puis la CI de `main` et l'autorisation du tag `v1.0.0`.

La PR #11 est déjà fusionnée. La version combinée et la publication finale n'ont pas de preuve suffisante à ce stade.
