# SCANIA — premier jalon exécuté le 12 décembre 2026

## Exécution réelle

Les neuf CSV officiels v2 ont été téléchargés, empreintes SHA-256 enregistrées.
Données brutes : 1 651 669 225 octets (manifest compris).
Apprentissage : 5 000 véhicules tirés sans utiliser les étiquettes, 238 034 relevés,
30 821 exemples après sélection des repères, 1 251 positifs, 8 969 repères censurés exclus.
Validation : 5 046 véhicules, 136 positifs. Test : 5 045 véhicules, 142 positifs.
Une observation terminale par véhicule dans validation/test.
La cible est la réparation à 48 pas anonymisés, **pas la RUL**.

Trois modèles entraînés et tracés localement dans MLflow ; gradient boosting retenu sur
validation, seuil 0,93, registre `scania-risk48`, version 1 dans cette exécution.
Pas d'alias de production. Les identifiants de runs sont dans `reports/scania-validation.json`.

## Résultats

| Ensemble | Précision | Rappel | F1 | Average precision | FP | FN | TP |
|---|---:|---:|---:|---:|---:|---:|---:|
| Validation | 20,00 % | 5,15 % | 0,0819 | 0,0723 | 28 | 129 | 7 |
| Test officiel | 22,22 % | 1,41 % | 0,0265 | 0,0547 | 7 | 140 | 2 |

Le coût FP=1/FN=10 est une hypothèse d'essai, pas celui du challenge officiel.
Cette politique privilégie trop peu les événements manqués pour cet usage industriel.
Le coût de validation du modèle est 0,2612 contre 0,2695 pour la majorité, mais ce léger
avantage ne compense pas le rappel extrêmement faible.

**Verdict : modèle expérimental insuffisant. Promotion REFUSÉE** par le contrôle de
validation (rappel minimal 80 %, précision minimale 20 %, amélioration du coût).
Ne pas abaisser les exigences après consultation du test pour faire accepter ce modèle.

Le test officiel a maintenant été consulté. Toute nouvelle itération doit être choisie
sur validation uniquement ; si les observations du test influencent les modifications,
il faut réserver un nouveau jeu final indépendant, par exemple parmi les véhicules train
non utilisés (sans recouvrement avec les 5 000 de ce jalon), avant de revendiquer une
nouvelle estimation indépendante des performances.

## Vérifications

- 18 tests SCANIA réussis ; contrôles ruff réussis.
- DVC initialise et suit les données brutes, décrit les trois étapes, état à jour.
- Wheel construit : scania_maintenance_prototype-0.1.0-py3-none-any.whl.
- Installation de ce wheel dans un environnement vierge : dépendances compatibles et
  18 tests réussis depuis le paquet installé (sans importer le code source du dépôt).
- API exécutée avec TestClient, modèle chargé par version depuis le registre réel.
- Un historique réel a produit une prédiction et un brouillon, puis un OT approuvé dans
  le mock SQLite ; une seconde approbation renvoie le même OT.
- Le véhicule de démonstration est choisi pour son score élevé : ce scénario vérifie
  l'intégration, et ne constitue pas une preuve d'efficacité du modèle.
- Pas de moteur Docker disponible dans l'environnement d'exécution : image et Compose
  préparés, exécution conteneurisée non vérifiée localement.
- Workflow CI écrit ; son résultat doit être lu sur GitHub après publication de la branche.
- Ancienne suite du simulateur non réexécutée ; aucun ancien code ML n'a été modifié.
- Windows n'a pas été testé dans cet environnement Linux.

MLflow a été relancé avec télémétrie désactivée après blocage automatique d'une tentative
d'envoi vers son service de télémétrie. Les exécutions retenues utilisent le registre local.
DVC analytics et LangSmith tracing sont également désactivés pour cette chaîne.

## Limites fonctionnelles

Le graphe est un workflow LangGraph déterministe, sans LLM. Le planning est saisi manuellement,
sans conversion des pas en heures. Le système GMAO est un mock SQLite local.
La RUL, la survie avec incertitude, les anomalies SCANIA, les explications métier validées,
le rejeu MQTT SCANIA, le dashboard SCANIA et la connexion GMAO externe restent à réaliser.
Les six axes demandés ont donc une base de code et des essais partiels ; le sujet complet
n'est pas terminé et le modèle ne doit pas piloter de maintenance réelle.
