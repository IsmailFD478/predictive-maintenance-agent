# Agent de maintenance prédictive — Brief projet

> **Mise à jour du périmètre (décembre 2026).** Le professeur exige des données réelles et un modèle entraîné par le groupe. Le projet utilise **SCANIA Component X** (données réelles anonymisées, DOI 10.5878/jvb5-d390), intégré à l'infrastructure de ce brief (MQTT, TimescaleDB, Grafana, MLflow) : voir [`INTEGRATION_SCANIA.md`](INTEGRATION_SCANIA.md) (architecture, choix, couverture F1–F8, limites) et [`SCANIA_BILAN.md`](SCANIA_BILAN.md) (modèle C1). Les sections 1 et 7 (« 100 % synthétique », parc de 6 machines) décrivent la **version historique** des jalons 1 à 3 ; le reste du brief s'applique à la chaîne SCANIA avec les adaptations de la section 11.

> Document de référence pour Claude Code. Il décrit le contexte, les objectifs, l'architecture cible, la stack technique, les données et le plan de réalisation. **Lis ce fichier en entier avant de générer du code.**

---

## 1. Contexte

- **Domaine** : maintenance industrielle (Industrie 4.0)
- **Niveau** : avancé — sujet professionnel recommandé
- **Type** : industriel
- **Cadre** : projet académique d'école d'ingénieurs (filière IA & Data Science)
- **Données** : *(historique)* 100 % synthétiques, parc simulé de 6 machines — voir section 7 ; **actuel** : SCANIA Component X réel (voir l'encadré en tête)

Dans une usine, les machines tournantes (moteurs, pompes, compresseurs) tombent en panne de façon progressive : la vibration augmente, la température monte, le courant consommé dérive. Aujourd'hui, la maintenance est souvent :

- **corrective** : on répare après la panne → arrêt de production non planifié, coûteux ;
- **préventive** : on remplace selon un calendrier fixe → on change des pièces encore bonnes.

La **maintenance prédictive** intervient au bon moment, en s'appuyant sur l'état réel de la machine mesuré par des capteurs.

## 2. Objectif

**Anticiper les pannes d'équipements avant qu'elles ne surviennent**, et automatiser la chaîne complète :

> mesure capteur → détection de dérive → estimation du temps restant → planification → ordre de travail dans la GMAO

Bénéfices attendus : moins d'arrêts non planifiés, des coûts de maintenance plus bas, une durée de vie des équipements prolongée.

## 3. Fonctionnalités (périmètre fonctionnel)

| # | Fonctionnalité | Description |
|---|---|---|
| F1 | Collecte des données capteurs | Ingestion continue de la vibration, de la température et du courant, par machine |
| F2 | Profil normal appris | Modèle du comportement sain de chaque machine (baseline) |
| F3 | Détection des dérives et signaux faibles | Anomalies ponctuelles + dérives progressives (tendance) |
| F4 | Estimation de la RUL | Remaining Useful Life : temps restant avant défaillance, avec intervalle de confiance |
| F5 | Diagnostic explicable | Quels capteurs/features expliquent l'alerte (SHAP), et en quels termes métier |
| F6 | Planification des interventions | Fenêtre d'intervention compatible avec le planning de production, avant la date de panne estimée |
| F7 | Génération d'un ordre de travail (OT) | Création automatique dans la GMAO avec machine, diagnostic, priorité, pièces nécessaires, fenêtre |
| F8 | Tableau de bord | État du parc, alertes, courbes, RUL, OT générés |

## 4. Points clés (critères d'évaluation implicites)

1. **Qualité des données capteurs** : valeurs manquantes, bruit, capteurs défaillants, dérive de calibration, synchronisation temporelle.
2. **Modèles de détection d'anomalies** : choix justifié, métriques, gestion des faux positifs.
3. **Intégration GMAO** : création réelle d'OT via une API.
4. **Explicabilité du diagnostic** : un technicien doit comprendre pourquoi l'agent alerte.

## 5. Architecture cible

```
┌──────────────┐   MQTT    ┌───────────────┐        ┌──────────────────────┐
│ Générateur   │ ────────▶ │ Broker MQTT   │ ─────▶ │ Service d'ingestion  │
│ synthétique  │           │ (Mosquitto)   │        │ (validation, nettoy.)│
└──────────────┘           └───────────────┘        └──────────┬───────────┘
                                                               │
                                                               ▼
                                                   ┌──────────────────────┐
                                                   │ Base séries tempo.   │
                                                   │ (TimescaleDB)        │
                                                   └──────────┬───────────┘
                                                              │
                         ┌────────────────────────────────────┼─────────────────┐
                         ▼                                    ▼                 ▼
              ┌────────────────────┐           ┌────────────────────┐  ┌──────────────┐
              │ Feature engineering│──────────▶│ Détection anomalies│  │ Modèle RUL   │
              │ (fenêtres, FFT,    │           │ (IsolationForest / │  │ (LSTM / XGB) │
              │  RMS, kurtosis…)   │           │  Autoencoder)      │  │              │
              └────────────────────┘           └─────────┬──────────┘  └──────┬───────┘
                                                         │                    │
                                                         ▼                    ▼
                                               ┌─────────────────────────────────────┐
                                               │  AGENT (LangGraph)                  │
                                               │  1. analyse l'alerte + SHAP         │
                                               │  2. diagnostic en langage métier    │
                                               │  3. consulte planning production    │
                                               │  4. choisit fenêtre d'intervention  │
                                               │  5. détermine les pièces (BOM)      │
                                               │  6. crée l'OT dans la GMAO          │
                                               └──────────────┬──────────────────────┘
                                                              │ REST / XML-RPC
                                                              ▼
                                   ┌────────────────────┐    ┌────────────────────┐
                                   │ GMAO (Odoo Maint.  │    │ Dashboard          │
                                   │ ou API mock)       │    │ (Grafana/Streamlit)│
                                   └────────────────────┘    └────────────────────┘
```

### Couches

1. **Acquisition** : générateur synthétique (parc de 6 machines, pannes et défauts de données injectés) diffusé en streaming via MQTT.
2. **Ingestion et stockage** : validation (schéma, bornes physiques), nettoyage, stockage en séries temporelles.
3. **Analytique ML** : features, détection d'anomalies, estimation de la RUL, explicabilité.
4. **Agent décisionnel** : orchestration LLM + outils (tools) : diagnostic, planification, création d'OT.
5. **Intégration** : GMAO, planning de production, stock de pièces.
6. **Restitution** : dashboard, alertes, historique.

### Principe important

**Le ML calcule, l'agent décide et agit.** Les scores d'anomalie et la RUL viennent de modèles déterministes et évalués. Le LLM ne prédit rien numériquement : il interprète, raisonne sur les contraintes (planning, pièces) et appelle des outils. Garder des garde-fous : validation des sorties, seuil de criticité, et validation humaine (human-in-the-loop) pour les OT critiques.

## 6. Stack technique

| Couche | Technologie | Alternative |
|---|---|---|
| Langage | Python 3.11+ | — |
| Messagerie IoT | MQTT (Eclipse Mosquitto), `paho-mqtt` | Kafka si volume élevé |
| Stockage séries temporelles | TimescaleDB (PostgreSQL) | InfluxDB |
| Traitement | pandas, numpy, scipy (FFT, signal) | Polars |
| Détection d'anomalies | scikit-learn (Isolation Forest), PyTorch (autoencoder LSTM) | PyOD |
| RUL | PyTorch LSTM / 1D-CNN, XGBoost sur features | Modèle de survie (lifelines) |
| Explicabilité | SHAP | Erreur de reconstruction par capteur |
| Agent | LangGraph + LLM (API ou modèle local via Ollama) | LangChain agents |
| API backend | FastAPI | — |
| GMAO | Odoo Community, module Maintenance (XML-RPC) | API mock FastAPI |
| Dashboard | Grafana (sur TimescaleDB) + Streamlit pour l'agent | React |
| Suivi ML | MLflow | — |
| Déploiement | Docker Compose | — |
| Tests | pytest | — |

## 7. Données

### Décision historique : données synthétiques

> Décision remplacée en décembre 2026 par l'utilisation de SCANIA Component X réel (voir l'encadré en tête du document). Le simulateur reste une démonstration séparée ; ses résultats ne valident pas les modèles SCANIA.

Le projet n'utilise **pas de machines réelles**. Toutes les données de télémétrie viennent d'un **générateur synthétique** (`simulator/`). Avantage principal : la **vérité terrain est connue** (position exacte des défauts injectés, début de dérive, date de panne), ce qui permet d'évaluer précisément le prétraitement, la détection et la RUL.

#### Parc simulé (6 machines, 3 types, 2 lignes)

| Machine | Type | Ligne | Criticité | Scénario de démo |
|---|---|---|---|---|
| PUMP-01 | Pompe | L1 | Haute | Défaut de roulement → OT critique avec validation humaine |
| PUMP-02 | Pompe | L2 | Moyenne | Saine (témoin) |
| MOTOR-01 | Moteur | L1 | Haute | Surchauffe |
| MOTOR-02 | Moteur | L2 | Basse | Balourd lent → OT non urgent |
| COMP-01 | Compresseur | L1 | Moyenne | Usure (dérive du courant) |
| COMP-02 | Compresseur | L2 | Basse | Saine mais capteur défaillant → fausse alerte à éviter |

- Le parc est **défini dans un fichier de configuration** (nombre de machines, types, criticité, scénarios) : 6 machines pour la démo, extensible (ex. 50) pour les tests de charge.
- **Développer d'abord sur une seule machine (PUMP-01)**, puis généraliser : tout le code est paramétré par `machine_id`.
- **Profil normal (anomalies)** : un par machine. **Modèle RUL** : un par type de machine, entraîné sur de nombreuses trajectoires jusqu'à la panne générées.

#### Ce que le générateur produit

1. **Comportement sain** : valeurs nominales par machine (ex. pompe : vibration ≈ 2 mm/s, 60 °C, 12 A, 1480 tr/min), bruit gaussien, cycles de charge (production / arrêt, jour / nuit), corrélations physiques (charge ↑ → courant ↑ → température ↑).
2. **Dégradation jusqu'à la panne**, avec une signature par mode de défaillance :

   | Mode | Signature |
   |---|---|
   | Défaut de roulement | Vibration en hausse exponentielle, kurtosis ↑, hautes fréquences |
   | Balourd | Vibration à 1× la fréquence de rotation, stable puis croissante |
   | Surchauffe | Dérive lente de la température, puis du courant |
   | Usure moteur / compresseur | Dérive progressive du courant |

   La date de panne est connue : `RUL = date_panne − t` sert de label.
3. **Défauts de qualité de données** (pour le prétraitement) :
   - pics isolés (valeur ×10 sur une mesure) ;
   - valeurs physiquement impossibles (−50 °C, régime négatif…) ;
   - valeurs manquantes : lacunes courtes et longues (capteur déconnecté) ;
   - capteur figé (valeur constante) ;
   - dérive de calibration (décalage lent sans lien avec l'usure) ;
   - décalage d'horloge et messages en double.

   Les taux sont réglables dans la configuration (ex. `outlier_rate: 0.01`).
4. **Trois sorties** : la série **propre**, la série **corrompue** (celle qui est diffusée), et un fichier de **labels** (type et position de chaque défaut injecté, début de dérive, date de panne).

#### Graine aléatoire et reproductibilité

- **Par défaut, chaque exécution tire une nouvelle graine**, donc des données différentes : parc, pannes (machine, date, mode, vitesse), position et type des défauts.
- La graine utilisée est **toujours enregistrée** (logs, métadonnées des fichiers, MLflow).
- `--seed N` rejoue exactement le même jeu de données.
- **Évaluation** : les graines des jeux d'entraînement et de test sont **figées**, pour que tous les modèles soient comparés sur les mêmes données.
- **Robustesse** : évaluer chaque modèle sur plusieurs graines (ex. 10) et rapporter les métriques sous forme **moyenne ± écart-type**.

```bash
python -m simulator.generate              # nouvelles données, graine affichée
python -m simulator.generate --seed 42    # rejoue le même jeu
```

#### Réalisme et validation externe

- Les paramètres du générateur sont **calés sur des ordres de grandeur réels** (seuils vibratoires ISO 10816, formes de dégradation inspirées de NASA IMS Bearing), et ces choix sont documentés.
- Pour répondre à l'objection « le modèle détecte ce qu'on a soi-même injecté », le **modèle RUL est aussi validé hors ligne sur NASA C-MAPSS**, un dataset réel.

### Datasets publics (référence et validation uniquement)

| Dataset | Contenu | Usage dans le projet |
|---|---|---|
| **NASA C-MAPSS** (turbofan) | 21 capteurs, trajectoires jusqu'à la panne | **Validation externe du modèle RUL** |
| **NASA IMS Bearing** | Vibrations de roulements jusqu'à la casse | Inspiration des courbes de dégradation |
| **CWRU Bearing** | Vibrations avec défauts connus | Référence de signatures de défauts (optionnel) |
| **FEMTO / PRONOSTIA** | Dégradation accélérée de roulements | Référence (optionnel) |
| **MetroPT-3** | Compresseur (train), pression, température, courant | Ordres de grandeur pour le compresseur (optionnel) |

### Schéma de mesure (message MQTT)

Topic : `factory/{site}/{line}/{machine_id}/telemetry`

```json
{
  "machine_id": "PUMP-01",
  "timestamp": "2026-12-05T09:21:00Z",
  "vibration_rms": 2.31,
  "temperature_c": 64.2,
  "current_a": 12.8,
  "rpm": 1480,
  "vib_1x": 1.20,
  "vib_hf": 0.70
}
```

`vib_1x` (énergie vibratoire à la fréquence de rotation) et `vib_hf` (énergie haute fréquence), en mm/s RMS, sont fournis comme par un capteur vibratoire « intelligent ». Ils permettent de distinguer un **balourd** (1× ↑) d'un **défaut de roulement** (HF ↑) sans transmettre le signal brut.

### Tables principales

- `machines(id, type, site, line, criticality, install_date)`
- `telemetry(time, machine_id, vibration_rms, vib_1x, vib_hf, temperature_c, current_a, rpm)` → hypertable TimescaleDB, unique `(machine_id, time)`
- `ingestion_rejects(id, received_at, machine_id, msg_time, topic, reason, detail JSONB, payload)` → traçabilité des messages ou valeurs rejetés
- `features(time, machine_id, window_size, feature_name, value)`
- `anomalies(id, time, machine_id, score, severity, top_contributors JSONB)`
- `rul_predictions(time, machine_id, rul_hours, ci_low, ci_high, model_version)`
- `production_schedule(machine_id, start_time, end_time, status)` → planned / idle / maintenance
- `spare_parts(part_id, name, machine_type, stock_qty, lead_time_days)`
- `work_orders(id, machine_id, created_at, priority, window_start, window_end, diagnosis, parts JSONB, gmao_ref, status)`

## 8. Pipeline ML (détail)

1. **Prétraitement** : rééchantillonnage, interpolation des courtes lacunes, filtrage, suppression des valeurs physiquement impossibles, normalisation par machine.
2. **Features par fenêtre glissante** : RMS, crête, facteur de crête, kurtosis, skewness, énergie par bande FFT, pente de tendance, moyenne mobile, écart à la baseline.
3. **Profil normal** : entraîné uniquement sur des périodes saines.
4. **Détection** :
   - anomalie ponctuelle → Isolation Forest / erreur de reconstruction d'un autoencoder ;
   - dérive progressive → CUSUM / EWMA sur les features clés, ou test de tendance.
5. **RUL** : régression sur fenêtres de séquence (LSTM) ; label RUL tronqué (piecewise linear, plafond ≈ 125 cycles sur C-MAPSS).
6. **Explicabilité** : SHAP sur les modèles à features ; contribution par capteur à l'erreur de reconstruction pour l'autoencoder.
7. **Évaluation** :
   - anomalies : précision, rappel, F1, taux de fausses alertes, délai de détection (lead time) ;
   - RUL : RMSE, MAE, score asymétrique NASA (pénalise davantage les prédictions trop tardives).

## 9. Logique de l'agent

États (LangGraph) :

```
alerte_recue → analyser (scores + SHAP + RUL)
            → diagnostiquer (cause probable : balourd, défaut roulement, surchauffe…)
            → évaluer_criticite (RUL × criticité machine)
            → consulter_planning (créneaux idle avant RUL − marge)
            → verifier_pieces (stock + délai d'appro)
            → [si critique] validation_humaine
            → creer_OT (GMAO)
            → notifier
```

Outils exposés à l'agent :

- `get_machine_status(machine_id)`
- `get_anomaly_explanation(anomaly_id)`
- `get_rul(machine_id)`
- `get_production_schedule(machine_id, horizon_days)`
- `get_spare_parts(machine_type, failure_mode)`
- `create_work_order(payload)`
- `notify(channel, message)`

Règle de planification : fenêtre = premier créneau d'arrêt de production tel que `window_end < now + RUL_ci_low − marge_sécurité`. Si aucun créneau n'existe, l'agent propose un arrêt dédié et marque l'OT comme urgent.

## 10. Structure du dépôt

```
predictive-maintenance-agent/
├── CLAUDE.md                  # repères pour Claude Code (renvoie vers ce brief)
├── docs/                      # ce brief
├── docker-compose.yml
├── Dockerfile                 # image commune des services Python
├── .env.example
├── config/fleet.yaml          # parc, simulation, défauts de données (source unique)
├── common/                    # configuration validée, paramètres (.env)
├── db/                        # schéma, migrations, seed
├── data/
│   ├── raw/                   # jeux générés + C-MAPSS pour validation (non versionnés)
│   └── processed/
├── simulator/                 # générateur synthétique (config parc, graine) + diffusion MQTT
├── ingestion/                 # consumer MQTT → validation → TimescaleDB
├── preprocessing/             # nettoyage + évaluation contre les labels
├── ml/
│   ├── features/
│   ├── anomaly/
│   ├── rul/
│   ├── explain/
│   └── notebooks/             # EDA, expérimentations
├── agent/
│   ├── graph.py               # LangGraph
│   ├── tools/
│   └── prompts/
├── gmao/                      # client Odoo + API mock
├── api/                       # FastAPI
├── dashboard/                 # Streamlit + config Grafana
└── tests/
```

## 11. Plan de réalisation (jalons)

1. **Cadrage** : configuration du parc (6 machines, 3 types), schéma de données, docker-compose (Mosquitto, TimescaleDB, Grafana).
2. **Données** : générateur synthétique (dégradation + défauts injectés, graine aléatoire enregistrée), diffusion MQTT, ingestion, prétraitement évalué contre les labels. Commencer par PUMP-01.
3. **Détection d'anomalies** : baseline, features, modèles, évaluation. ✅ Retenu : score z robuste + EWMA (écrêtage, persistance, hystérésis), comparé à Isolation Forest et autoencodeur sur 20 graines — voir [`resultats_jalon3.md`](resultats_jalon3.md).
4. **RUL** : modèle par type de machine, évaluation RMSE + score NASA, intervalles de confiance, validation externe sur C-MAPSS. ⚠️ Remplacé sur SCANIA par le score de risque à 48 pas de C1 (pas de durée) ; travail synthétique interrompu sur la branche `archive/jalon4-rul-synthetique`. Un modèle de survie sur `train_tte.csv` reste possible (nouvel entraînement, à décider).
5. **Explicabilité** : SHAP + diagnostic métier. ✅ SHAP exact sur C1, par relevé (Grafana, `/ui`, OT).
6. **Agent** : graphe LangGraph, outils, planification, garde-fous. ✅ évaluer → expliquer → prioriser → planifier → préparer ; validation humaine obligatoire.
7. **GMAO** : intégration Odoo (ou mock), création d'OT de bout en bout. ⚠️ GMAO simulée (API, audit, idempotence) ; Odoo non fait.
8. **Dashboard et démo** : scénario de panne rejouée de bout en bout. ✅ relevés réels rejoués → OT validé (`make scania-replay`).
9. **Rapport et soutenance**.

## 12. KPIs du projet

- F1 détection ≥ objectif fixé ; taux de fausses alertes faible (moyenne ± écart-type sur plusieurs graines)
- Qualité du prétraitement : % de défauts injectés détectés, erreur d'imputation
- Délai moyen d'anticipation (heures/cycles avant la panne)
- RMSE de la RUL
- % d'OT générés correctement (bons champs, bonne fenêtre, pièces disponibles)
- Latence capteur → alerte

## 13. Consignes pour Claude Code

- Code Python typé (type hints), docstrings, formaté avec `ruff`/`black`.
- Configuration via variables d'environnement (`.env`), jamais de secrets en dur.
- Chaque service est dockerisé et démarre avec `docker compose up`.
- Tests `pytest` pour l'ingestion, les features et les outils de l'agent.
- Les modèles sont versionnés (MLflow) et chargés par version, pas par chemin en dur.
- Le LLM ne produit jamais de valeur numérique de RUL ou de score : il les lit via les outils.
- Toute création d'OT passe par une validation de schéma (Pydantic) avant l'appel GMAO.
- Avancer jalon par jalon (section 11) ; proposer un plan avant chaque jalon.
- Le générateur enregistre toujours sa graine ; les évaluations utilisent des graines figées.
- Tout le code est paramétré par `machine_id` : développer sur PUMP-01, puis généraliser au parc.
