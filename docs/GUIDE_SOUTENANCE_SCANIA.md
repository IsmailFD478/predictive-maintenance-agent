# Guide de soutenance SCANIA

Durée visée : 8 minutes, plus les questions. Équipe : Hind HILAL, Asmaa EL RHERARI, Ismail FAIDA.

## La veille

1. Vérifier l'empreinte du paquet privé (`Get-FileHash <paquet>.zip -Algorithm SHA256`).
2. Installer avec `SCANIA-Installer.exe` jusqu'à l'écran « SCANIA est prêt », ou avec la commande de `docs/SCANIA_DEPLOYMENT.md`, et attendre `SCANIA_DEPLOYMENT_READY`.
3. Contrôler les comptages attendus : 6 véhicules, 46 relevés, 46 scores.
4. Préparer un dossier déjà approuvé, puis arrêter et redémarrer pour vérifier qu'il est conservé.
5. Mettre les deux jetons dans un gestionnaire de mots de passe. Ne jamais les afficher ni les coller dans un document partagé.
6. Fermer les applications gourmandes : le lanceur exige plus de 1 536 Mio disponibles.

## Déroulé

| Temps | Qui (proposition) | À montrer | À dire |
|---|---|---|---|
| 0:00 | Hind puis Ismail | Installateur, onglet Services (huit services opérationnels), puis `http://127.0.0.1:18002/health` et MLflow | Le modèle vient de l'équipe. Son nom, sa version et son SHA-256 sont vérifiés avant le chargement. |
| 1:00 | Ismail | Grafana, vue du parc | Les relevés sont rejoués depuis un fichier. Ce n'est pas une collecte en direct. |
| 2:00 | Asmaa | Véhicule 2745 | Score de 0,619, sous le seuil de 0,657. Une réparation a pourtant suivi : c'est une erreur du modèle, nous la montrons. |
| 3:00 | Asmaa | Véhicule 29151, facteurs SHAP | Score de 0,791. SHAP explique le calcul, pas la cause mécanique. |
| 4:00 | Hind | Proposition et créneau | Le dossier est en attente. Aucun ordre n'existe encore. |
| 5:00 | Hind | Essai d'approbation avec le jeton de l'agent, puis avec celui de l'approbateur | Refus 403, puis création de l'ordre simulé `MOCK-…`. |
| 6:00 | Hind | Decision Center : filtre, fiche, export CSV | La décision garde son motif, son auteur et sa date. L'export porte sur la page affichée. |
| 7:00 | Hind | Dossier préparé la veille | Il a survécu à l'arrêt et au redémarrage. |
| 7:30 | Tous | Conclusion | Score non calibré, GMAO simulée, RUL expérimentale. |

## Ordre des fenêtres

Préparer les onglets dans cet ordre : installateur, `/health`, MLflow, Grafana, SCANIA (analyse), SCANIA (Décisions & historique).

## À ne pas dire

- « Ce camion a 79 % de risque de panne. » Le score n'est pas une probabilité.
- « Il reste 48 heures. » Les pas de temps sont anonymisés.
- « Le modèle est validé sur le test SCANIA. » L'évaluation porte sur 3 710 véhicules réservés par l'équipe.
- « L'ordre part à l'atelier. » La GMAO est simulée.

## Questions probables

- **Pourquoi seulement 10,9 % de précision ?** Les réparations concernent 2,9 % des véhicules évalués. La précision vaut donc environ 3,8 fois le taux de base, mais une alerte sur neuf seulement précède une réparation sous 48 pas.
- **Pourquoi pas un modèle de langage ?** Les règles sont explicites, vérifiables et gratuites. Une même situation donne toujours la même action.
- **Pourquoi ne pas avoir retenu la RUL ?** Cox ordonne mieux les véhicules (0,687 contre 0,5), mais son erreur moyenne n'est pas inférieure à celle de Kaplan-Meier.
- **Que se passe-t-il si deux personnes approuvent en même temps ?** Un seul ordre est créé. Huit approbations simultanées ont été testées les 19 et 22 décembre.
- **Et si un nouveau relevé arrive ?** L'ancienne proposition est annulée dès que ce relevé est traité, et son approbation est refusée (409).

## Plan de secours

Si un service ne démarre pas, l'annoncer et utiliser les captures du rapport en donnant leur date. Ne pas abaisser le seuil de mémoire et ne pas supprimer les volumes Docker.
