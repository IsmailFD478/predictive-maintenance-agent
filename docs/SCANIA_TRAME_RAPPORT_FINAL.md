# Trame du rapport final · SCANIA Component X

Version de travail du 17 décembre 2026. Structure déduite du brief disponible, à
reporter dans le modèle du professeur dès réception. Les responsabilités proposées
pour la soutenance ne constituent pas une attribution de travaux réalisés.

## Page de garde et résumé

Asmaa EL RHERARI, Ismail FAIDA, Hind HILAL. Titre proposé : « De la télémétrie
SCANIA à une proposition d'inspection validée par un humain ». Compléter
l'établissement, le module, l'encadrement et la date selon le modèle officiel.

Présenter la question, la population, le modèle, les deux mesures de fonctionnement
et la limite principale. Distinguer la réparation observée d'une panne physique.

## Chapitres et preuves

| Chapitre | Question à traiter | Sources et figure attendues |
|---|---|---|
| 1. Besoin et périmètre | Quelle décision l'agent prépare-t-il et qui peut la valider ? | [Brief F1–F8](PROJET_MAINTENANCE_PREDICTIVE.md), périmètre révisé, rôles et risques |
| 2. Données | Quelle information manque ou arrive irrégulièrement ? | [Qualité](SCANIA_QUALITE_DONNEES.md), provenance, populations, classes d'histogramme et censure |
| 3. Méthode | Comment éviter la fuite entre véhicules ? | [Protocole consolidé](SCANIA_PROTOCOLE_CONSOLIDE.md), caractéristiques disponibles à t, plis et exclusions |
| 4. Évaluation | Pourquoi C1, quels compromis et quelles incertitudes ? | [Bilan scientifique](SCANIA_BILAN.md), [gel](SCANIA_GEL_EVALUATION_FINALE.md), AP et intervalle déjà publiés, seuil non optimisé sur holdout |
| 5. Réalisation | Comment relier replay, ingestion, C1, SHAP et supervision ? | [Architecture et guide](SCANIA_WINDOWS.md), modèle de données, sélection MLflow et preuves d'interface |
| 6. Agent et gouvernance | Quel contrôle empêche un ordre prématuré ? | Graphe déterministe, calendrier humain, rôles séparés, refus, audit et idempotence |
| 7. Validation | Que mesurent les expériences et dans quel environnement ? | [Protocole](SCANIA_PROTOCOLE_WINDOWS.md), [avancement](SCANIA_AVANCEMENT_2026-12-17.md), dénominateurs Windows, macOS et CI distincts |
| 8. Discussion | Que reste-t-il à établir avant un usage industriel ? | Échantillonnage, calibration, coût des erreurs, expertise mécanique, authentification et intégration GMAO réelle |

## Conclusion et annexes

Conclure sur ce qui a été démontré. Réserver les décisions d'apprentissage futur au
professeur. Annexer le dictionnaire des variables anonymisées, la référence du dépôt,
les empreintes, les tableaux agrégés, les commandes reproductibles et le
[scénario de démonstration](SCANIA_SOUTENANCE.md). Ne pas annexer les CSV, bases,
identifiants, jetons ou modèles. Référencer le [jeu V2](https://doi.org/10.5878/jvb5-d390)
et les auteurs selon le format bibliographique demandé.

## Questionnaire · informations vérifiées à reporter

| Champ | Réponse |
|---|---|
| Équipe | Asmaa EL RHERARI, Ismail FAIDA, Hind HILAL |
| Sujet | Maintenance prédictive sur SCANIA Component X avec validation humaine |
| Source | Données réelles anonymisées V2, DOI 10.5878/jvb5-d390, CC BY 4.0 |
| Modèle | C1 du groupe, gradient boosting scikit-learn, score non calibré à 48 pas |
| Agent | LangGraph déterministe, explication SHAP, GMAO simulée |
| Dépôt | https://github.com/IsmailFD478/predictive-maintenance-agent |
| Contribution Windows | https://github.com/IsmailFD478/predictive-maintenance-agent/pull/3 |
| Drive du rapport | |
| Drive de la vidéo | |
| Drive de la présentation | |

Aucune soumission du questionnaire. Le formulaire d'origine et les URL Drive
ne figurent pas dans les pièces du dépôt.
