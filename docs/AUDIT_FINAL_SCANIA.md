# Audit final SCANIA, 22 décembre 2026

> **Suite donnée le 22 décembre 2026.** Cet audit a été mené sans le paquet privé. Les points alors non vérifiés ont été rejoués sous Windows avec les modèles authentiques sur `f19e95c` : voir [VALIDATION_FINALE_SCANIA.md](VALIDATION_FINALE_SCANIA.md). La branche est publiée dans la PR 14.

## Périmètre

- Version auditée : `1d271fd`, qui réunit `f897417` (PR 13, intégration), `9a2b52b` (`main`) et la correction décrite plus bas. La fusion n'a produit aucun conflit.
- Environnement : conteneur Linux, Docker 29, Python 3.12. Le paquet privé (modèle C1, relevés de démonstration, modèle RUL) n'était pas disponible.

## État de GitHub

| Élément | Constat |
|---|---|
| `main` | `9a2b52b`, CI n° 45 réussie |
| Intégration | `f897417`, CI n° 47 et Windows installer n° 2 réussies |
| PR fusionnées | 1, 3, 4, 5, 6, 7, 10, 11 |
| PR ouvertes | 2, 8, 9, 13 (brouillons) et 12 |
| Contenu de l'intégration | Reprend les travaux des PR 2, 3, 9, 11 et 12. Il manque 4 commits de `asmaa/rul-scania` |
| Modèles et données | Absents du dépôt, de l'historique et des artefacts CI, comme prévu |

## Problèmes détectés

| N° | Gravité | Problème | Suite |
|---|---|---|---|
| 1 | Moyenne | `booked_slots` comptait les propositions refusées, annulées ou expirées : leur créneau futur restait bloqué. Reproduit sur TimescaleDB réel : 5 créneaux bloqués sur 5, contre 2 attendus | Corrigé (`1d271fd`), 2 tests ajoutés |
| 2 | Moyenne | Après un refus ou une expiration, l'agent ne crée pas de nouvelle proposition pour le même épisode d'alerte | Non modifié : c'est un choix de conception à confirmer par l'équipe. Documenté dans le rapport |
| 3 | Faible | La capacité de l'atelier est définie deux fois : `bays` dans `workshop.yaml` et `SCANIA_WORKSHOP_BAYS` côté API | Non modifié : les deux valent 1. À unifier avant d'ajouter une baie |
| 4 | Faible | `docs/DECISION_CENTER_HIND.md` ne cite que deux statuts pour le filtre, alors que l'API en accepte sept | Le rapport donne la liste exacte |
| 5 | Information | `reports/scania-final-acceptance.json` porte le statut `INTEGRATION_PENDING_DOCKER_RUL` et des recettes combinées `NOT_VALIDATED` | Conservé comme trace historique du 19 décembre ; la recette combinée du 22 décembre figure dans `FINAL_AUDIT.json` |

Aucun secret n'a été trouvé dans les fichiers livrés ni dans les captures.

## Installateur

La nouvelle interface (`7fab40f`) conserve les contrôles d'intégrité, le projet Compose, l'absence de suppression de volumes et les options de ligne de commande. Le lanceur annonce désormais ses neuf étapes ; aucune de ses vérifications n'a changé. Les étapes 3 à 9 n'ont pas pu être exécutées ici, faute de paquet.

Les 4 commits de `asmaa/rul-scania` absents de l'intégration correspondent à une version antérieure du module RUL, reprise ensuite dans la PR 12. Ils n'ont pas été fusionnés.

## Ce que l'audit n'a pas pu vérifier

Sans le paquet privé, l'API refuse de démarrer, ce qui est le comportement prévu. Les points suivants n'ont donc pas été rejoués : scores C1, SHAP, RUL, parcours de proposition et d'approbation dans l'interface, Decision Center rempli, Grafana après replay, installation complète et persistance. Leurs preuves restent celles des recettes des 17, 19 et 21 décembre.

La construction officielle de l'image installe PyTorch depuis `download-r2.pytorch.org`, hôte bloqué ici. L'image a été construite sans ce paquet, utilisé seulement par la chaîne synthétique historique.
