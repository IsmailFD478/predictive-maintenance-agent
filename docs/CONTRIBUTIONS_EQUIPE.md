# Contributions de l'équipe

Établies à partir des commits, des demandes de fusion, des fichiers et des tests. Aucun pourcentage : le nombre de commits ne mesure pas le travail.

| Membre | Responsabilité | Contributions techniques | Livrables | Preuves | Impact |
|---|---|---|---|---|---|
| **Hind HILAL** | Industrialisation, expérience utilisateur, fiabilité opérationnelle | Refonte web en cinq étapes, Decision Center (registre, filtres, pagination, CSV), refus des propositions obsolètes ou expirées, déduplication, capacité transactionnelle, réconciliation TimescaleDB, lanceur, installateur Windows, intégration et transfert | `/ui`, `scania/decision_center.py`, `scripts/scania_deploy.py`, `scripts/scania_deploy_bundle.py`, `scripts/scania_installer.py`, guides | PR 4, 7, 10, 11, 13 ; `013a423`, `07d1297`, `317bedf`, `79c9cc9`, `7bdab00`, `7fa152e`, `f897417`, `7fab40f` ; `test_scania_decision_*`, `test_scania_inspection_identity`, `test_scania_replay_resume`, `test_scania_installer` | Décisions retrouvables, ordres uniques, installation reproductible |
| **Asmaa EL RHERARI** | Données, modèles, validation scientifique | Audit des données, cible à 48 pas, protocoles, comparaison des modèles, C1, évaluation unique, première API avec agent, GMAO simulée et page web, droits séparés, recette Windows, étude RUL | Modèle C1 gelé, rapports de qualité et d'évaluation, `scania/rul.py` | PR 3, 8, 12 ; gel `621ee14` ; `reports/scania-final-evaluation.json` | Résultat scientifique traçable, limites connues |
| **Ismail FAIDA** | Infrastructure, ingestion, chaîne commune | Compose, MQTT, schéma SQL, ingestion contrôlée, chaîne synthétique, scoreur, SHAP, service agent, replay, Grafana, CI | Chaîne Docker complète, tableau Grafana, calendrier de l'atelier | `da3b72b`, `6ddb98c`, `5a0084d` ; replay de 922 relevés | Une chaîne unique, du relevé à la proposition |

## Précisions d'attribution

- Le score C1, SHAP et le premier circuit de proposition existaient avant la refonte de l'interface : ils ne sont pas attribués à Hind HILAL.
- La séparation entre jeton de l'agent et jeton de l'approbateur date de la première version de l'API, écrite par Asmaa EL RHERARI. Hind HILAL a renforcé les transitions entre proposition et approbation.
- L'installateur Windows (`f897417`) est de Hind HILAL, qui a aussi défini la refonte de son interface. Le code de cette refonte (`7fab40f`) a été écrit avec l'assistance de Claude Code.
- La correction des créneaux libérés (`1d271fd`), les schémas et la mise en page du rapport ont été produits pendant l'audit du 22 décembre avec l'assistance de Claude Code. Ils ne sont attribués à aucun membre.
