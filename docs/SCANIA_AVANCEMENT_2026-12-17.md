# Avancement du projet SCANIA · 17 décembre 2026

**Contribution d’Asmaa EL RHERARI** — validation Windows, mesures et documentation
après intégration d’Ismail FAIDA. Équipe avec Hind HILAL, revue collective à réaliser.
Base `main@5a0084d`, issue de la livraison `f9805e6`.
[PR nº 3](https://github.com/IsmailFD478/predictive-maintenance-agent/pull/3).

## Décision de recette

La chaîne commune a fonctionné sous Windows sur les six véhicules de démonstration.
Les 46 scores ont été observés. L'unique ordre examiné respecte la grille de contrôle.
La démonstration technique peut être préparée sur instance isolée.

La chaîne est évaluée comme prototype de recherche. Une proposition ne constitue
ni un diagnostic physique ni une intervention. Le modèle C1 reste RESEARCH_ONLY,
score non calibré, seuil 0,657407128264385. L'évaluation scientifique unique du
13 décembre est citée d'après le [bilan existant](SCANIA_BILAN.md) uniquement :
AP 0,129, IC 95 % [0,094 à 0,189]. Aucun nouvel accès aux observations ni aux
étiquettes réservées pour cette analyse, aucun ajustement du seuil.

## Qui a vérifié quoi ?

| Environnement | Périmètre et résultats | Limites |
|---|---|---|
| macOS, Ismail, 17/12 | [Compte rendu d'intégration](INTEGRATION_SCANIA.md) : 243 tests unitaires, 9 intégrations, 1 test ignoré. Essai élargi de 922 relevés, 922 scores, 11 véhicules avec proposition sur 26. | Résultats rapportés par Ismail, non réattribués à Windows. |
| Windows, Asmaa, 17/12 | uv.lock commun, Python 3.12.15, 183 paquets compatibles. 244 tests unitaires réussis, 9 intégrations désélectionnées par défaut, 19 avertissements (SQLAlchemy, noms de colonnes SimpleImputer). Ruff, format, roue installée et HTTP 200 pour les trois ressources /ui. | Les tests unitaires utilisent des fixtures factices. Aucun pipeline d'apprentissage du projet n'a été lancé. |
| CI Linux sur main | [Job initial](https://github.com/IsmailFD478/predictive-maintenance-agent/actions/runs/50173315029) : 241 réussites, 1 échec, 2 ignorés, 9 désélectionnés. | Le test CLI chargeait les paramètres PostgreSQL pour trouver fleet.yaml sans .env. |
| CI Linux du correctif | [Exécution 5c60f92](https://github.com/IsmailFD478/predictive-maintenance-agent/actions/runs/50176946880) : 242 réussites, 2 ignorés faute de modèle/développement et de démonstration, 9 désélectionnés, 1 avertissement. Ruff, roue, /ui de la roue, configuration Compose et construction Docker réussis. | Le test utilise désormais --config avec le fichier du parc. La CI ne démarre pas la chaîne de services. |

Les 11/26 d'Ismail (42,3 %) décrivent des véhicules ayant déclenché des propositions
pendant un replay. À plusieurs instants par véhicule, les occasions de franchissement
dépendent de la longueur et de l'âge des historiques. Ce rapport ne mesure ni la
précision ni le taux de fausses alertes. Il n'est pas directement comparable au
budget de démonstration de 10 % du protocole figé à un instant par véhicule.

## Qualité du train autorisé

Le [rapport détaillé](SCANIA_QUALITE_DONNEES.md) couvre 19 840 véhicules et
945 957 relevés. Il sépare les 293 746 mesures absentes des 170 701 instants dont
le suivi ne permet pas de déterminer la cible. Aucun doublon de clé. Sept baisses
de compteur, sans attribution causale. Les écarts observés sont irréguliers pour
tous les véhicules selon la règle retenue. Les pas anonymisés ne sont pas des heures.

## Expérience Windows

[Protocole fixé avant replay](SCANIA_PROTOCOLE_WINDOWS.md) · [Installation et schéma](SCANIA_WINDOWS.md)
· [Mesures agrégées](../reports/scania-windows-validation.json)

### Poste et exécution

Windows, 4 processeurs logiques et 24 456 Mio de RAM, environ 410 Gio libres sur disque.
Docker Desktop Linux dispose de 3 processeurs et 7,76 Gio. Deux conteneurs externes
sont restés actifs. Le minimum observé sur 284 échantillons pendant la mise en service
et la recette est de 2 636 Mio disponibles, dont 4 118 Mio minimum pendant la sonde
selon ses propres prélèvements. Mesures ponctuelles, sans garantie entre prélèvements
ni couverture continue du build. Réserve demandée de 1,5 Gio.

Construction du Dockerfile commun réussie, image locale `asmaa-validation:5a0084d`.
Projet isolé `asmaa-win-5a0084d`, cinq volumes dédiés. Migration 005 exécutée,
db-init sorti avec code 0. Huit services sains après démarrage progressif.
Dans MLflow, import de C1 version locale 1, 422 colonnes et SHA-256 vérifié.
Le JSON donne le run et l'empreinte. Grafana 11.6.0 a répondu HTTP 200 sur la santé,
la source TimescaleDB et le tableau de 14 panneaux.

### Du message au score visible en base

Les six véhicules ont produit 46 publications MQTT QoS 1 à 4,9789 messages/s.
TimescaleDB 2.32.3 contient 46 relevés et 46 scores avec facteurs SHAP, sans rejet
ni événement manquant. Deux lignes en alerte sur
le même véhicule (29151), dont le dernier état est en alerte.

| Publication → observation SQL | n | Médiane (ms) | p95 linéaire (ms) | Maximum (ms) |
|---|---:|---:|---:|---:|
| Tous scores | 46 | 7 609,217 | 11 421,243 | 13 183,318 |
| Lignes en alerte | 2 | 8 151,457 | 10 773,241 | 11 064,550 |

Le processus Windows a chronométré chaque couple véhicule et pas avec
`perf_counter_ns`, premier message inclus. Le délai englobe Mosquitto, ingestion,
SQL, attente du scorer (cycle de 5 s), C1, SHAP et détection par requêtes espacées
d'environ 50 ms. La première lecture positive donne une borne supérieure du délai
d'enregistrement. Le JSON conserve pour chaque publication son rang à partir de
zéro, le délai en ms et l'indicateur d'alerte. Le cycle de l'agent (10 s), la
notification et l'approbation sont exclus. Un passage et deux alertes ne suffisent
pas à estimer un engagement de service. Aucune anticipation physique n'est mesurée.

### De la proposition à l'ordre

Une proposition planifiable sur un véhicule, deux notifications. La trace montre
évaluation, explication, priorité, recherche de créneau et préparation du brouillon.
**1 OT conforme sur 1 examiné**, aucun brouillon restant sans ordre dans cette expérience.

| Contrôle | Observation |
|---|---|
| Identité et décision | Véhicule, pas, version C1, score et seuil concordants, inspection à examiner |
| Planification | Créneau futur de 60 min dans les sept jours, calendrier Europe/Paris. Conflit entre plusieurs OT non éprouvé |
| Habilitations | Trois refus HTTP 403 de proposition et quatre d'approbation, incluant jeton absent, invalide, rôle incorrect et usurpation de nom |
| Approbation | Zéro ordre avant validation. Rôle humain simulé REVUE_DEMO distinct de l'agent, ordre OPEN après validation |
| Répétition | Même ordre au second appel. Contrôle SQLite sur la GMAO isolée, un ordre et un brouillon distinct associé. Suivi APPROVED dans TimescaleDB |

Le résultat porte sur le respect des règles logicielles. Il ne démontre ni efficacité
industrielle, ni cause de défaillance, ni pertinence mécanique de l'inspection.

### Interfaces et contrôles complémentaires

Dans Chrome, six véhicules sélectionnables. Le passage du 29151 au 2745 efface
le résultat précédent. Scores affichés 0,791 puis 0,619. Les champs de jetons
sont vides. La capture /ui illustre une analyse interactive indépendante de l'OT
visible dans Grafana.

![Analyse C1 et explication dans /ui](captures/scania-c1-windows.png)

![Parc après approbation, 46 relevés, un OT](captures/scania-grafana-windows.png)

Après les mesures et captures, sept tests d'intégration ont réussi en 12,44 s
(`test_infra.py`, `test_ingestion_service.py`, `test_scania_integration_chain.py`,
option `-m integration` avec l'environnement privé du projet). Les deux tests
d'intégration d'anomalie synthétique sont hors périmètre. Les services de recette
ont été arrêtés, volumes conservés. Les quatre tests de `test_scania_windows.py`
ont réussi séparément des 244 tests Windows. La [CI du code 8319eb2](https://github.com/IsmailFD478/predictive-maintenance-agent/actions/runs/50180116011)
a réussi avec 246 tests, les deux mêmes exclusions faute d'artefacts, neuf
désélections et un avertissement.

## Couverture du brief

| Fonction | Preuve et niveau atteint | Limite |
|---|---|---|
| F1 Collecte | Replay de relevés réels par MQTT, ingestion et persistance SQL | Flux rejoué, aucun capteur en direct |
| F2 Profil normal | Non réalisé sur SCANIA | Décision avec le professeur avant tout apprentissage supplémentaire |
| F3 Détection | Couverture partielle par score supervisé à chaque relevé | Ni profil normal ni mesure de dérive de calibration |
| F4 RUL | Non réalisé | Aucune durée de vie, RMSE RUL ou anticipation physique déduite |
| F5 Explication | Facteurs SHAP sur le score brut, contrôle d'additivité du code | Capteurs anonymisés, interprétation technique à confirmer |
| F6 Planification | Créneau issu du calendrier d'atelier et du délai humain | Pas d'inventaire de pièces ni d'optimisation des coûts |
| F7 OT | Approbation séparée et audit dans une GMAO simulée | Intégration réelle non couverte, aucune conclusion sur la pertinence de l'inspection |
| F8 Visualisation | Tableau Grafana et interface /ui | Vérification de démonstration, pas de campagne de charge |

## Prochaines décisions et pièces à obtenir

- Ismail et Hind relisent la PR, les dénominateurs, les refus et le scénario.
  Discuter avec le professeur des exigences F2 et F4 avant de décider d'autres modèles.
- Le brief versionné a servi de grille de travail. Aucun gabarit officiel de rapport,
  questionnaire, rapport d'avancement antérieur ni maquette source n'a été identifié
  dans le dépôt. Emplacements proposés pour réception, sans supposer leurs noms d'origine :
  `docs/modeles/rapport-avancement.docx`, `docs/modeles/rapport-final.docx`,
  `docs/modeles/questionnaire.pdf`, `docs/archives/rapport-avancement.docx` et
  `docs/maquettes/scania.fig`. Aucun de ces documents absents n'a été mis à jour.
- [Trame et questionnaire partiel](SCANIA_TRAME_RAPPORT_FINAL.md) et
  [scénario, checklist et soutenance](SCANIA_SOUTENANCE.md). Liens Drive laissés
  vides. Aucune vidéo enregistrée ni soumission de formulaire.
