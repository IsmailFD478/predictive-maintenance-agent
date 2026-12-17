# Intégration de la chaîne SCANIA dans l'infrastructure commune

17/12/2026 — fusion de la branche `codex/scania-reprise-equipe` (travail d'Asmaa : données
réelles, modèle C1, API, agent, GMAO simulée, `/ui`) avec `main` (travail d'Ismail : MQTT,
TimescaleDB, ingestion contrôlée, Grafana, MLflow, chaîne synthétique des jalons 1 à 3).

## 1. Résultat

Une seule chaîne, un seul environnement Python, un seul `docker-compose.yml`, un seul registre
MLflow, une seule CI :

```
scania.replay ──MQTT scania/{id}/readout──▶ ingestion ──▶ scania_readouts (TimescaleDB)
                                                              │
                     MLflow (C1, SHA-256 vérifié) ──▶ scania-scorer ──▶ scania_risk (score + SHAP)
                                                              │
        config/scania/workshop.yaml ──▶ scania-agent ──POST /agent/proposals──▶ scania-api
                                             │                    (LangGraph : évaluer, expliquer,
                                             │                     prioriser, planifier, préparer)
                                             ▼                                 │
                           notifications, scania_proposals ◀── suivi ── GMAO simulée (SQLite)
                                             │                                 ▲
                                          Grafana                 /ui : validation humaine (jeton)
```

## 2. Décisions

| Sujet | Décision | Raison |
|---|---|---|
| Environnement | un seul `uv.lock` ; numpy 2.3.5, pandas 2.2.3, scipy 1.17.0, scikit-learn 1.8.0 | versions sur lesquelles C1 a été entraîné et validé ; avec pandas 3, 34 tests d'Asmaa échouaient |
| Modèles synthétiques | réentraînés (`make train`, version 3) | les versions enregistrées sous pandas 3 ne se rechargeaient plus |
| Modèle SCANIA | C1 importé tel quel dans le MLflow commun par `scania.restore --tracking-uri` | toutes les vérifications d'Asmaa (SHA-256, DVC, seuil, colonnes, version de scikit-learn) ; **aucun réentraînement** |
| Véhicules rejoués | jeu de démonstration + véhicules de développement ; contrôle des 3 710 réservés | le holdout ne doit plus servir à rien |
| Score en continu | `scania.scorer` appelle `scania.api.predict` | même score dans Grafana et dans `/ui` (vérifié à 1e-12 par le test d'intégration) |
| Explication | SHAP `TreeExplainer` exact sur le gradient boosting ; additivité contrôlée à chaque appel | F5 sans réentraînement ; capteurs anonymisés nommés par famille et calcul, sans grandeur inventée |
| Agent | 2 étapes ajoutées au graphe d'Asmaa (`explain_risk`, `set_priority`) | diagnostic et priorité du brief ; la cause et les pièces restent au technicien |
| Planification | calendrier de l'atelier et délai d'inspection dans `config/scania/workshop.yaml` | ce sont des saisies humaines, comme le voulait Asmaa ; le modèle ne fixe jamais d'échéance |
| Docker | `compose.scania.yml` et `scania/Dockerfile` remplacés par les services `scania-*` du compose commun | une seule stack ; la recette Docker de C1, bloquée par la mémoire chez Asmaa, est faite (section 4) |
| Fichiers figés | les 13 modules SCANIA suivis par DVC ne sont ni modifiés ni reformatés (`[tool.ruff.format] exclude`) | leurs empreintes sont dans `dvc.lock` |

## 3. Modifications du code d'Asmaa

- `scania/api.py` : champ `explanation` (facteurs SHAP) dans la réponse de `/predict`.
- `scania/workflow.py` : étapes `explain_risk` et `set_priority` ; source de planification
  `WORKSHOP_CALENDAR` acceptée en plus de `DEMONSTRATION_MANUAL`.
- `scania/restore.py` : option `--tracking-uri` (registre commun).
- `scania/static/` : bloc « Pourquoi ce score ? » dans `/ui`.
- `tests/test_scania.py` : trace de l'agent à 5 étapes ; contrôle des montages Docker porté
  sur le compose commun (aucun service SCANIA n'écrit sur l'hôte).
- `scania/requirements.txt` et `requirements.lock` : alignés sur `uv.lock` (+ shap).
- CI : un seul workflow `.github/workflows/ci.yml` (lint, format, tests, roue, `/ui`, Docker).

Ajouts : `ingestion/scania_validate.py`, `scania/{explain,scorer,agent_service,replay}.py`,
`db/migrations/005_scania.sql`, `config/scania/{sensors.txt,workshop.yaml}`,
`scripts/scania_tokens.py`, `infra/grafana/generator/build_scania_dashboard.py`, tests
`tests/test_ingestion_scania.py` et `tests/test_scania_integration_chain.py`.

## 4. Vérifications faites (17/12/2026, macOS, Docker Desktop)

- Livraisons : 26 fichiers de données et de modèles conformes à leurs SHA-256 ; 4 références
  Git identiques hors fins de ligne.
- `protocol.json` (véhicules réservés) régénéré par `scania.v2 prepare` : MD5 identique à la
  référence DVC `3b081a20…`.
- Tests : 243 unitaires, 9 d'intégration (stack démarrée), lint et format au vert ; 1 test
  ignoré (il demande les données de développement consolidées, non livrées).
- **Recette Docker de C1** : `/health` renvoie `scania-risk48-c1-final`, `sha256_verified: true`,
  empreinte `75fa3c55…`, seuil 0,657407128264385.
- Bout en bout, 6 véhicules de démonstration : scores identiques au calcul direct du modèle
  (0,619 ; 0,791 ; 0,076 ; 0,004 ; 0,195 ; 0,002). Le véhicule 29151 dépasse le seuil →
  proposition d'inspection au premier créneau libre → refus du jeton de l'agent pour valider
  (403) → validation par l'approbateur → OT `MOCK-…`, suivi et notifications à jour.
- 26 véhicules (6 + 20 de développement, graine 7) : 922 relevés, 922 scores, 11 propositions
  sans double réservation de créneau.

## 5. Couverture du brief

| | Exigence | État |
|---|---|---|
| F1 | collecte continue | ✅ MQTT → ingestion contrôlée → TimescaleDB (relevés réels rejoués) |
| F2 | profil normal appris | ❌ sur SCANIA (demanderait un nouvel entraînement) ; ✅ sur la chaîne historique |
| F3 | détection des dérives | ⚠️ remplacée par le score de risque supervisé C1, calculé après chaque relevé |
| F4 | RUL avec intervalle | ❌ C1 ne donne pas de durée (voir section 6) |
| F5 | diagnostic explicable | ✅ SHAP exact par relevé (Grafana, `/ui`, OT) ; la cause physique reste au technicien |
| F6 | planification | ✅ calendrier de l'atelier, créneaux non doublés, échéance de politique humaine |
| F7 | OT dans la GMAO | ⚠️ GMAO simulée avec validation et audit ; pièces « à évaluer » (composant anonymisé) |
| F8 | tableau de bord | ✅ parc, courbes de score, facteurs, propositions, notifications, rejets |

## 6. Limites et suites possibles

- **RUL et profil normal sur SCANIA** : `train_tte.csv` permettrait un modèle de survie, et les
  véhicules non réparés un profil normal ; les deux demandent d'entraîner de nouveaux modèles,
  sur les seuls véhicules de développement, avec un protocole écrit avant (règle d'Asmaa). À
  décider avec le professeur.
- **Taux d'alertes** : sur 26 véhicules rejoués avec tout leur historique, 11 finissent au-dessus
  du seuil. Le seuil a été fixé pour 10 % d'alertes sur *un instant par véhicule* ; une
  surveillance à chaque relevé, sur des véhicules souvent âgés, alerte davantage (corrélation
  score–âge documentée dans le bilan). À présenter comme tel.
- **Vraie GMAO** (Odoo) : non faite ; l'API simulée est le point d'intégration.
- **Reset du parc** : `make scania-replay` vide le suivi dans TimescaleDB, pas la GMAO simulée
  (ses ordres restent tracés) ; un ancien OT validé peut donc partager un créneau avec une
  nouvelle proposition.
