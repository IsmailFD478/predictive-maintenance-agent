# Validation finale SCANIA

**État : recette Windows réalisée avec C1 et la RUL authentiques, commit `f19e95c`.**

| Contrôle (Windows 11, 22 décembre 2026) | Résultat |
|---|---|
| Tests unitaires | 322 réussis, 0 échec, 0 ignoré (quatre lots) |
| Tests d'intégration | 9 réussis, 1 ignoré : modèle synthétique historique absent |
| Parcours dans le navigateur | 19 sur 19 |
| Règles métier par l'API | 13 sur 13, pile isolée |
| RUL, API comparée au calcul direct | 6 véhicules sur 6 |
| Installation graphique, paquet C1 + RUL | 9 étapes sur 9, 8 services, 6 / 46 / 46 |
| Persistance | Ordre du 21 décembre conservé |

Limites : un seul poste, image Docker déjà en cache, quatre essais d'installation arrêtés auparavant par le garde-fou mémoire. GMAO simulée, relevés rejoués, RUL expérimentale.

Chaque campagne vaut pour son commit et son environnement. Les totaux ne s'additionnent pas.

## Campagne du 22 décembre 2026, Linux, sans paquet privé

Tests unitaires et installateur : `7fab40f`. Autres lignes : `1d271fd`.

| Contrôle | Commande | Résultat |
|---|---|---|
| Tests unitaires | `pytest -q -ra` | 312 réussis, 2 ignorés, 10 désélectionnés, **1 échec** : `test_detectors_rank_degraded_windows_higher[autoencoder]`, PyTorch absent |
| Tests d'intégration | `pytest -m integration` | 8 réussis, 2 ignorés (aucun modèle, aucun jeu de démonstration) |
| Tests métier ciblés | 9 fichiers `test_scania_*` | 33 réussis (inclus dans les tests unitaires) |
| Style | `ruff check .`, `ruff format --check .` | Réussi |
| Image Docker | Dockerfile, sans PyTorch, base prise sur Docker Hub | Construite |
| Services | Compose | Mosquitto, TimescaleDB, Grafana, MLflow et ingestion sains ; `db-init` terminé avec le code 0 |
| API sans modèle | Compose | Arrêt au démarrage, `selection.json` absent : comportement attendu |
| Créneaux libérés | Même test d'intégration sur TimescaleDB, code `d0c5e3e` puis `1d271fd` | Échec avant, réussite après |
| Installateur, tests | `pytest tests/test_scania_installer.py` avec écran | 21 réussis |
| Installateur, exécution | Programme réel sous Linux | Prérequis acceptés, archive étrangère refusée, 3 services réels lus dans Docker, arrêt sans suppression, interruption expliquée à l'étape 2 faute de modèle |
| Exécutable | PyInstaller 6.17.0, sous Linux | Construit et ouvert (code 0). Version Windows non construite |
| Interface | Fichiers servis sans API | Deux écrans affichés sans erreur JavaScript, aucune donnée |

## Rejouer la recette C1 + RUL

Docker Desktop démarré, depuis le dépôt :

```powershell
uv sync --frozen
uv run --frozen python -m scripts.scania_installer_capture --bundle C:\chemin\SCANIA_DEPLOYMENT_INPUTS_RUL.zip
```

Critères de réussite : huit services sains, `sha256_verified` vrai, 6 véhicules, 46 relevés, 46 scores, `/rul` disponible, comptages et ordres inchangés après arrêt et redémarrage.

## Scénarios métier sur `f19e95c`

Les scénarios qui écrivent ont été joués dans une pile Docker isolée, avec le modèle C1 authentique. Certains utilisent un véhicule de test (990001), qui n'est pas un véhicule SCANIA.

| Scénario | Rejoué avec C1 | Autre preuve |
|---|---|---|
| Surveillance (2745), données insuffisantes | Oui | Tests unitaires |
| Proposition refusée, avec confirmation | Oui, dans le navigateur | `test_scania_refusal.py` |
| Proposition annulée, puis non approuvable | Oui | Tests unitaires |
| Proposition expirée | Non | Tests unitaires |
| Proposition dépassée par un relevé plus récent | Oui, une seule proposition reste en attente (`241274f`) | `test_scania_inspection_identity.py` |
| Huit approbations simultanées, un seul ordre | Oui | Tests unitaires |
| Créneau déjà pris | Oui | `test_scania_slot_capacity.py` |
| Créneau libéré | Non | Test d'intégration sur TimescaleDB |
| Refus sans jeton et avec le jeton de l'agent | Oui | Tests unitaires |
| Persistance après redémarrage et réinstallation | Oui | Ordre du 21 décembre relu |

## Historique

| Date | Commit | Environnement | Résultat | Limite |
|---|---|---|---|---|
| 17/12 | `5a0084d` | macOS | 243 unitaires, 9 intégration, 1 ignoré ; 26 véhicules, 922 relevés, 922 scores | Avant stabilisation |
| 17/12 | base `5a0084d` | Windows | 244 unitaires, 7 intégration ; 46 scores ; 1 ordre | Un passage |
| 19/12 | `7bdab00` | Docker | 8 services, 6/46/46 | Sans RUL |
| 19/12 | recette isolée | Docker | 10 contrôles, 8 approbations simultanées, 1 ordre | GMAO seule |
| 19/12 | `dad70a0` | Windows | 278 réussis, 9 désélectionnés, couverture 51 %, RUL disponible | Sans stabilisation |
| 21/12 | `f897417` | CI | 295 réussis, 2 ignorés, 9 désélectionnés | Sans services |
| 21/12 | `f897417` | Windows 11 | 8 services, 6/46/46, ordre conservé après réinstallation | Sans RUL |
| 22/12 | `f19e95c` | Windows 11 | 322 unitaires, 9 intégration, 1 ignoré ; 8 services, 6/46/46, C1 et RUL | Un seul poste |
