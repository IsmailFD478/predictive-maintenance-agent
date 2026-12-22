# Validation de bout en bout

Chaque campagne vaut pour son commit et son environnement. Les totaux ne s'additionnent pas.

## Campagne du 22 décembre 2026, commit `1d271fd`, Linux, sans paquet privé

| Contrôle | Commande | Résultat |
|---|---|---|
| Tests unitaires | `pytest -q -ra` | 295 réussis, 2 ignorés, 10 désélectionnés, **1 échec** : `test_detectors_rank_degraded_windows_higher[autoencoder]`, PyTorch absent |
| Tests d'intégration | `pytest -m integration` | 8 réussis, 2 ignorés (aucun modèle, aucun jeu de démonstration) |
| Tests métier ciblés | 9 fichiers `test_scania_*` | 33 réussis (inclus dans les tests unitaires) |
| Style | `ruff check .`, `ruff format --check .` | Réussi |
| Image Docker | Dockerfile, sans PyTorch, base prise sur Docker Hub | Construite |
| Services | Compose | Mosquitto, TimescaleDB, Grafana, MLflow et ingestion sains ; `db-init` terminé avec le code 0 |
| API sans modèle | Compose | Arrêt au démarrage, `selection.json` absent : comportement attendu |
| Installateur | Interface tkinter réelle, sous Linux | Prérequis acceptés, archive invalide refusée |
| Interface | Fichiers servis sans API | Deux écrans affichés sans erreur JavaScript, aucune donnée |

## Recette C1 + RUL + stabilisation

**Non exécutée.** Cause : le paquet `SCANIA_DEPLOYMENT_INPUTS_RUL.zip` (SHA-256 attendu `ff01b4a1d675a4d122bf82cf5ca16f2f7b98ccfa69acb501fbce1bb8dd19ab3f`) n'a pas été fourni.

Pour la réaliser sur un poste qui possède le paquet :

```powershell
uv sync --frozen
uv run --frozen python -m scripts.scania_deploy --bundle C:\chemin\SCANIA_DEPLOYMENT_INPUTS_RUL.zip --vehicles 6 --project scania-deployment-final-integrated
```

Critères de réussite : huit services sains, `sha256_verified` vrai, 6 véhicules, 46 relevés, 46 scores, `/rul` disponible, refus 403 avec le jeton de l'agent, un seul ordre après deux approbations, comptages et ordre inchangés après arrêt et redémarrage.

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
