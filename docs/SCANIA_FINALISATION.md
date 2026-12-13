# SCANIA : analyse de finalisation et plan de l'évaluation finale

Rédigé le 13/12/2026, après la comparaison consolidée
([`SCANIA_PROTOCOLE_CONSOLIDE.md`](SCANIA_PROTOCOLE_CONSOLIDE.md), section 12).

**Statut** : analyse et plan. Les décisions de l'équipe et le gel sont dans
[`SCANIA_GEL_EVALUATION_FINALE.md`](SCANIA_GEL_EVALUATION_FINALE.md). Aucun ajustement, aucune lecture de la validation
officielle, du test officiel ni du holdout, aucun Docker, aucun push. **C1 est retenu comme
candidat** selon la règle fixée à l'avance ; il n'est ni promu, ni enregistré, ni substitué au
modèle V1 déployé, qui reste le modèle de démonstration.

**Analyse** : `python -m scania.finalization_analysis` (lecture seule, refuse l'écrasement) →
`reports/scania-finalization-analysis.json`. Elle lit uniquement les prédictions hors pli
existantes (`artifacts/scania-dev-consolidated-run2/oof_predictions.parquet`), la préparation
consolidée figée (empreintes vérifiées), et, après vérification de leurs empreintes,
`train_tte.csv` (suivi restant des véhicules non réparés pendant le suivi) et `train_specifications.csv`
(sous-groupes), dont les lignes des véhicules réservés sont écartées dès la lecture.

**Tests** : les 110 tests SCANIA (`tests/test_scania*.py`) passaient lors de cette analyse (121 après
l'ajout des scripts de gel) dans `.venv-scania`. **La
suite complète du dépôt n'a pas été validée dans cet environnement** : les tests de
l'ancienne chaîne synthétique exigent `psycopg` et `paho`, absents de `.venv-scania`.

Toutes les métriques ci-dessous sont **descriptives** (non corrigées pour la multiplicité),
calculées sur 19 839 véhicules de développement, 531 positifs (2,68 %), une ligne par
véhicule. Elles ne sont pas comparables aux AP de la validation officielle.

## 1. Analyse des erreurs du candidat C1 (prédictions hors pli)

### 1.1 Score selon la distance à la réparation

| Groupe | Véhicules | Score médian | Part dans le top 5 % | Part dans le top 10 % |
|---|---|---|---|---|
| Réparé, écart 0–6 pas (positif) | 84 | 0,73 | 46 % | 60 % |
| Réparé, écart 6–12 (positif) | 73 | 0,70 | 38 % | 56 % |
| Réparé, écart 12–24 (positif) | 124 | 0,68 | 37 % | 56 % |
| Réparé, écart 24–48 (positif) | 250 | 0,60 | 24 % | 41 % |
| Réparé, écart 48–96 (négatif) | 460 | 0,46 | 15 % | 28 % |
| Réparé, écart 96–192 (négatif) | 652 | 0,20 | 4 % | 10 % |
| Réparé, écart > 192 (négatif) | 261 | 0,04 | 1 % | 1 % |
| Non réparé pendant le suivi (négatif) | 17 935 | 0,13 | 4 % | 8 % |

Le score décroît régulièrement avec l'écart à la réparation. La frontière des 48 pas n'est pas
nette : les véhicules réparés 48 à 96 pas plus tard reçoivent des scores proches de ceux de la
fenêtre 24–48.

### 1.2 Faux positifs (top 5 %, 819 véhicules)

- 98 sont **réparés plus tard** : 68 entre 48 et 96 pas après l'instant évalué, 28 entre 96 et
  192 pas, 2 au-delà. Ce sont surtout des alertes « trop précoces » plutôt que sans objet.
- 721 ne sont **pas réparés pendant le suivi** (clé `never_repaired` du rapport JSON). Ils sont plus âgés que les vrais négatifs
  (âge médian 196 contre 78) et ont plus de relevés (64 contre 43) ; leur suivi restant médian
  est de 83 pas contre 125.
- Hypothèse, non testée : une part importante des faux positifs reflète l'âge plus que l'état
  du composant (corrélation score–âge 0,81).

### 1.3 Faux négatifs (positifs hors du top 20 %, 169 sur 531)

- Par fenêtre : 101 en 48–24, 33 en 24–12, 18 en 12–6, 17 en 6–0.
- Écart médian à la réparation 27,8 pas (contre 19,3 pour les positifs détectés) ; plus jeunes
  (âge médian 107 contre 173) et avec moins de relevés (28 contre 43).
- Les pannes lointaines et les véhicules jeunes ou peu observés sont les plus difficiles.

### 1.4 Sous-groupes (AP ; « descriptif seulement » si moins de 30 positifs)

- **Quartiles d'âge** : 0,16 (8 positifs, descriptif seulement) / 0,04 / 0,14 / 0,19. Avec le
  seuil global du top 10 %, le dernier quartile reçoit 29 % d'alertes, le premier 0,1 %.
- **Quartiles du nombre de relevés** : 0,21 / 0,29 / 0,22 / 0,09. Le quartile le plus observé a
  le taux de positifs le plus faible (1,5 %) mais 18 % d'alertes au top 10 %.
- **Véhicules V1 / autres** : 0,150 / 0,154. **Plis** : 0,146 à 0,162.
- **Spécifications** (`Spec_0` à `Spec_7`) : la plupart des catégories ont moins de 30 positifs.
  Parmi les catégories d'au moins 30 positifs, l'AP va de 0,098 (`Spec_2` Cat2) à 0,234
  (`Spec_2` Cat5). Aucun écart n'est testé ; le détail est dans le rapport JSON.

## 2. Règle opérationnelle de déclenchement (proposition, à décider par l'équipe)

### 2.1 Compromis alertes / rappel (C1, hors pli)

| Budget d'alertes | Alertes / 1 000 véhicules | Seuil de score | Précision | Rappel | Rappel 48–24 | Rappel 6–0 |
|---|---|---|---|---|---|---|
| 1 % | 10 | 0,841 | 0,27 | 0,10 | 0,05 | 0,18 |
| 2 % | 20 | 0,813 | 0,23 | 0,17 | 0,10 | 0,30 |
| 5 % | 50 | 0,748 | 0,17 | 0,33 | 0,24 | 0,46 |
| 10 % | 100 | 0,658 | 0,13 | 0,50 | 0,41 | 0,60 |
| 15 % | 150 | 0,580 | 0,11 | 0,59 | 0,52 | 0,67 |
| 20 % | 200 | 0,507 | 0,09 | 0,68 | 0,60 | 0,80 |
| 30 % | 300 | 0,367 | 0,07 | 0,81 | 0,73 | 0,89 |

Budget nécessaire pour atteindre un rappel donné : 50 % → 10,3 % d'alertes (précision 0,13) ;
60 % → 15,2 % (0,11) ; 70 % → 21,9 % (0,09) ; **80 % → 29,4 % (0,07)**. Pour LR, 80 % de rappel
demande 30,9 % d'alertes ; pour R, 28,7 %.

Les objectifs « 80 % de rappel / 20 % d'alertes » **ne sont pas des exigences confirmées** du
professeur. Sur ce développement, ils ne sont pas atteints simultanément : 20 % d'alertes
donnent environ 68 % de rappel, et 80 % de rappel demandent environ 29 % d'alertes.

### 2.2 Stabilité du seuil entre les cinq modèles de pli

Au budget de 10 %, les seuils par pli vont de 0,648 à 0,668 (médiane 0,657). Appliqué à chaque
pli, ce seuil médian donne 9,5 à 10,6 % d'alertes et un rappel de 0,47 à 0,52. Au budget de
5 % : seuils 0,733 à 0,756, alertes 4,4 à 5,5 %. Les seuils numériques sont donc stables entre
modèles entraînés sur 80 % des véhicules ; ils pourraient se décaler pour le modèle final
entraîné sur 100 % des véhicules (non vérifiable avant l'entraînement final).

### 2.3 Proposition

- **Règle** : « alerte si score ≥ seuil numérique figé », le seuil étant la médiane des seuils
  par pli au budget choisi (0,657 pour 10 %, 0,749 pour 5 %). On rapportera sur le holdout la
  part d'alertes réellement obtenue ; la règle « top x % » du lot évalué sera rapportée en
  secondaire.
- **Budget par défaut proposé : 10 %** (≈ 100 alertes pour 1 000 véhicules, précision ≈ 0,13,
  rappel ≈ 0,50, rappel 6–0 ≈ 0,60). C'est un compromis, non un optimum : le choix dépend du
  coût d'une intervention inutile par rapport à une panne manquée, que le projet n'a pas
  quantifié.
- **Décision de l'équipe (13/12/2026)** : budget de 10 % retenu comme **convention de
  démonstration**, ni exigence du professeur ni capacité métier validée. Seuil figé :
  0,657407128264385 (voir [`SCANIA_GEL_EVALUATION_FINALE.md`](SCANIA_GEL_EVALUATION_FINALE.md)).
  10 % est le budget visé sur le développement, pas une proportion garantie sur de nouvelles
  données.

## 3. Scores de risque ou probabilités

Les sorties **ne sont pas des probabilités fiables** :

| Modèle | Score moyen | Taux observé | Brier | Brier d'une constante | Écart moyen par décile |
|---|---|---|---|---|---|
| LR | 0,303 | 0,027 | 0,143 | 0,026 | 0,276 |
| C1 | 0,246 | 0,027 | 0,120 | 0,026 | 0,219 |
| R | 0,282 | 0,027 | 0,139 | 0,026 | 0,255 |

Pour C1, le décile supérieur a un score moyen de 0,75 pour un taux observé de 0,13 ; le
classement est globalement monotone (un décile intermédiaire fait exception). La pondération
équilibrée des classes, choisie pour le classement, peut contribuer à cette surestimation ;
qu'elle en soit la seule cause n'est pas démontré.

**Proposition** : les sorties restent des **scores de risque** (rang, centile, au-dessus ou
non du seuil), présentés comme tels dans le rapport, l'API et l'agent, jamais comme des
probabilités de panne. La règle de déclenchement (section 2) ne nécessite pas de calibration.
Une calibration (par exemple isotone ajustée sur les prédictions hors pli du développement)
ne serait ajoutée que si l'équipe a besoin de probabilités. Elle devrait alors être fixée avant
l'évaluation finale et vérifiée sur le holdout (fiabilité par décile, Brier). Même calibrées,
ces probabilités ne vaudraient que pour la population évaluée (un instant par véhicule).

## 4. Compatibilité du candidat avec le holdout réservé

Constat (lecture du code `scania/v2.py` et de `data/processed/scania-v2/protocol.json`
uniquement, **sans ouvrir `holdout.parquet`**) :

| Élément | Holdout V2 existant | Candidat C1 |
|---|---|---|
| Véhicules | 3 710 IDs réservés (`protocol.json`, hors des 5 000 véhicules V1) | mêmes IDs |
| Caractéristiques | schéma V2 (`v2.extract` : log-niveaux, taux, fractions d'histogrammes, entropies, spécifications) | schéma V1 (`scania.data.features`, 422 colonnes, sans spécifications) |
| Instant évalué | un relevé tiré parmi **tous** les relevés (`default_rng(42 + id)`), exclu s'il est indéterminable | un instant tiré parmi les instants **évaluables** (`default_rng([20261221, id])`) dans le développement |
| Cible, censure | `label` V2, identique à `target48` | `target48` |

**Le fichier `holdout.parquet` est incompatible avec C1** (caractéristiques différentes) et
n'est pas utilisable tel quel. Il reste réservé et inchangé.

**Préparation proposée (non exécutée)** : un nouveau module `scania/holdout_v1.py`, qui écrit
dans un nouveau dossier `data/processed/scania-holdout-v1/` et refuse l'écrasement.

- Véhicules : exactement les 3 710 IDs réservés de `protocol.json` ; aucun autre.
- Instant évalué : **même règle que le développement**, `select_eval` avec la graine 20261221,
  pour estimer la même population que les résultats hors pli. **Retenu par l'équipe** ;
  l'instant tiré par V2 n'est pas utilisé et aucun autre tirage n'est comparé.
- Caractéristiques : `scania.data.features(history[: pos + 1])`, strictement causales, colonnes
  dans l'ordre du modèle V1 de référence.
- Cible et censure : `target48` ; un véhicule sans instant évaluable est exclu et compté ; aucune
  observation n'est corrigée ni réétiquetée.
- Contrôles : empreintes des 9 CSV avant et après ; aucun ID hors réserve ; causalité (`age` =
  instant, `history_count` = pos + 1) ; manifeste avec SHA-256 des sorties.
- **Vérification avant usage, sans le holdout** : exécuter le même code sur des véhicules de
  développement et vérifier qu'il reproduit à l'identique les lignes de
  `scania-dev-consolidated/evaluation.parquet` et `features.parquet`.
- Les observations des véhicules réservés ne seront lues qu'à l'étape d'évaluation finale
  (section 6), après le gel.

## 5. Ce qui sera figé avant l'évaluation finale

À enregistrer et commiter dans un protocole d'évaluation finale **avant** toute lecture des
observations réservées :

1. **Caractéristiques** : `scania.data.features`, 422 colonnes, liste et ordre (empreinte de la
   liste), commit du code.
2. **Préparation** : règle L0 (au plus 8 instants régulièrement espacés, dernier relevé
   inclus), poids véhicule = 1 / instants inclus, pondération explicite commune (poids véhicule
   × n / (2 · n_c), effectifs bruts), `class_weight=None` ; empreintes de
   `scania-dev-consolidated/` ; module `holdout_v1.py` et ses tests.
3. **Paramètres de C1** : `SimpleImputer(keep_empty_features=True)` (moyenne) +
   `HistGradientBoostingClassifier(max_iter=100, max_leaf_nodes=15, l2_regularization=1,
   early_stopping=False, random_state=42)`, 2 threads, scikit-learn 1.8.0.
4. **Seuil** : budget choisi par l'équipe et seuil numérique correspondant (section 2.3).
5. **Population** : les 3 710 véhicules réservés, un instant évaluable par véhicule (règle de
   la section 4), exclusions comptées.
6. **Censure** : instants indéterminables exclus (`target48` = None), comme dans le
   développement ; véhicules sans instant évaluable exclus et comptés.
7. **Métriques** :
   - principale : AP, IC à 95 % par bootstrap par véhicule (2 000 tirages, graine fixée à
     l'avance) ;
   - secondaires : ROC AUC ; au seuil figé, part d'alertes, précision, rappel et rappel par
     fenêtre ; précision et rappel au top 5, 10 et 20 % ; AP par quartile d'âge ; fiabilité
     par décile et Brier (descriptifs) ;
   - **aucun comparateur** (décision de l'équipe) : seul le candidat C1 figé est évalué.
8. **Interprétation fixée** : un seul rapport ; aucun réajustement, changement de seuil, de
   population ou de métrique après lecture. Effectif attendu (estimation, non mesurée) :
   environ 100 positifs si le taux est voisin de 2,7 %, donc des intervalles larges.

## 6. Entraînement final et évaluation unique (prévus, non exécutés)

1. **Gel** : protocole d'évaluation finale (section 5) relu par l'équipe et commité ; budget de
   seuil choisi.
2. **Préparation du holdout au schéma V1** : implémentation de `holdout_v1.py`, tests sur
   données fictives et reproduction exacte sur des véhicules de développement. Rien n'est lu
   des véhicules réservés à cette étape.
3. **Entraînement final unique** : C1 sur les instants L0 de tous les véhicules de
   développement autorisés (19 840 véhicules, 122 127 exemples, déjà dans
   `scania-dev-consolidated/features.parquet`), un seul ajustement (déterministe), sous la
   même supervision mémoire. Modèle enregistré dans un nouveau dossier
   (`artifacts/scania-final-c1/`) avec son empreinte ; **aucun enregistrement dans le registre,
   aucun alias, aucune substitution au modèle déployé**. Estimation non mesurée : pic ≈ 1,6 Go
   (1,35 Go mesuré pour ≈ 98 000 exemples).
4. **Préparation des véhicules réservés** (première lecture de leurs observations), empreintes
   vérifiées.
5. **Évaluation unique** : un script qui refuse de s'exécuter si son rapport existe déjà,
   calcule les métriques figées et écrit un seul rapport. Pas de seconde exécution.
6. **Documentation** : résultats, limites et intégrité ; toute suite (registre, déploiement,
   calibration) est une décision séparée de l'équipe.

## 7. Limites de cette analyse

- Prédictions hors pli de cinq modèles différents, regroupées ; le modèle final sera entraîné
  sur davantage de données et ses scores peuvent se décaler.
- Nombreuses métriques secondaires et sous-groupes, non corrigés pour la multiplicité ; la
  plupart des catégories de spécifications ont moins de 30 positifs.
- Les mêmes données de développement ont servi à concevoir le protocole, à comparer les
  modèles et maintenant à proposer le seuil : seule l'évaluation sur le holdout donnera une
  estimation non biaisée par ces choix.
- Le coût relatif des fausses alertes et des pannes manquées n'est pas connu ; le budget
  proposé n'est pas un optimum économique.
