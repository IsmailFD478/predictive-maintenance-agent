# SCANIA : gel de l'évaluation finale du candidat C1

Enregistré le 13/12/2026, **avant** l'entraînement final et avant toute lecture des
observations des véhicules réservés. Contexte : comparaison consolidée
([`SCANIA_PROTOCOLE_CONSOLIDE.md`](SCANIA_PROTOCOLE_CONSOLIDE.md), section 12) et analyse de
finalisation ([`SCANIA_FINALISATION.md`](SCANIA_FINALISATION.md)).

Les valeurs figées sont dans `scania/final_config.py`. Les modifier après l'entraînement final
ou après la préparation du holdout invalide l'évaluation finale.

## 1. Décisions de l'équipe

1. **Candidat** : C1, retenu selon la règle de sélection fixée à l'avance. Il n'est ni promu,
   ni enregistré au registre, ni substitué au modèle V1 déployé.
2. **Budget d'alertes** : 10 %, retenu comme **convention de démonstration**. Ce n'est ni une
   exigence du professeur ni une capacité métier validée. Les objectifs « 80 % de rappel /
   20 % d'alertes » ne sont pas des exigences confirmées.
3. **Sorties** : des **scores de risque**, sans calibration supplémentaire. Ils ne sont pas
   présentés comme des probabilités de panne.
4. **Population du holdout** : les mêmes 3 710 véhicules réservés, avec la règle d'observation
   du développement.
5. **Aucun comparateur** dans l'évaluation finale : seul le candidat C1 figé est évalué.

## 2. Seuil figé

- **Valeur exacte : `0.657407128264385`** (`final_config.THRESHOLD`).
- **Méthode** (annoncée dans `SCANIA_FINALISATION.md`, section 2.3) : pour chacun des cinq
  modèles de pli de la comparaison consolidée, quantile 0,90 de ses scores C1 hors pli
  (`numpy.quantile`, interpolation linéaire par défaut) ; seuil = médiane des cinq valeurs.
  Valeurs par pli : 0,64836 / 0,66667 / 0,65741 / 0,65269 / 0,66849 ; la médiane est celle du
  pli 2. Source : `reports/scania-finalization-analysis.json`, `fold_thresholds["0.1"]` ; un
  test vérifie que la constante est égale à cette médiane.
- **Règle** : alerte si score ≥ 0,657407128264385.
- **Portée** : 10 % est le budget **visé sur le développement**. Ce n'est pas une proportion
  garantie sur de nouvelles données : le modèle final, entraîné sur tous les véhicules de
  développement, peut produire des scores décalés. La part d'alertes obtenue sur le holdout
  sera mesurée et rapportée, sans ajustement du seuil.

## 3. Règle d'observation du holdout

- **Véhicules** : exactement les 3 710 IDs de `data/processed/scania-v2/protocol.json`
  (`reserved_ids`), disjoints des véhicules de développement (contrôlé).
- **Instant évalué** : un instant tiré uniformément parmi les instants dont la cible est
  déterminable, `scania.construction.select_eval` avec la graine **20261221**
  (`final_config.EVAL_SEED`), soit la règle et la graine de l'ensemble d'évaluation du
  développement.
- **Justification** : la population évaluée sur le holdout est alors construite comme celle
  sur laquelle C1 a été choisi et le seuil fixé. Les résultats hors pli et le résultat final
  portent donc sur la même définition de population. Ce choix n'a été comparé à aucun autre
  tirage, et aucun autre tirage ne sera essayé.
- **Non utilisé** : `data/processed/scania-v2/holdout.parquet`, au schéma V2 (incompatible avec
  C1), et l'instant tiré par V2. Ce fichier reste réservé et inchangé.

## 4. Éléments figés

| Élément | Valeur figée |
|---|---|
| Caractéristiques | `scania.data.features(history[: pos + 1])`, 422 colonnes dans l'ordre du modèle V1 de référence (`artifacts/scania/gradient.joblib`, empreinte vérifiée) ; empreinte de la liste enregistrée avec le modèle |
| Cible | `scania.data.target48` : réparation dans les 48 pas → 1 ; véhicule non réparé pendant le suivi avec au moins 48 pas de suivi restant → 0 ; sinon indéterminable |
| Censure | instants indéterminables exclus ; véhicule sans instant évaluable exclu et compté ; aucune observation corrigée ni réétiquetée |
| Préparation d'apprentissage | instants L0 des 19 840 véhicules autorisés (`data/processed/scania-dev-consolidated/`, empreintes du manifeste vérifiées) ; poids véhicule 1 / instants inclus × n / (2 · n_c) sur les effectifs bruts ; `class_weight=None` |
| Préparation du holdout | `scania/holdout_v1.py` (section 3), reproduction exacte vérifiée sur le développement (section 5) |
| Modèle | `SimpleImputer(keep_empty_features=True)` (moyenne) + `HistGradientBoostingClassifier(max_iter=100, max_leaf_nodes=15, l2_regularization=1, early_stopping=False, class_weight=None, random_state=42)`, 2 threads ; scikit-learn 1.8.0 |
| Seuil | 0,657407128264385 (section 2) |
| Sorties | scores de risque, aucune calibration |
| Métrique principale | AP ; IC à 95 % par bootstrap des véhicules, 2 000 tirages, graine 20261223, centiles 2,5 et 97,5 |
| Métriques secondaires (descriptives) | ROC AUC ; au seuil figé : part d'alertes, nombre d'alertes, précision, rappel, rappel par fenêtre (48–24, 24–12, 12–6, 6–0) ; précision et rappel au top 5, 10 et 20 % ; AP par quartile d'âge ; fiabilité par décile et Brier, comparé à une constante |
| Comparateur | aucun |
| Rapport | un seul : `reports/scania-final-evaluation.json` |

## 5. Vérification de la préparation V1 (exécutée, développement uniquement)

`python -m scania.holdout_v1 verify-dev` reconstruit, avec le code de la préparation du
holdout, les lignes d'évaluation des véhicules de développement. Elle les compare ensuite à
`data/processed/scania-dev-consolidated/`. Résultat (`reports/scania-holdout-v1-dev-check.json`
et `.log`) :

- 19 840 véhicules demandés, **aucun véhicule réservé** (contrôlé avant lecture) ; 12105 exclu
  faute d'instant évaluable, comme dans la préparation consolidée ;
- 19 839 lignes d'évaluation **identiques** (instant, cible, écart à la réparation, fenêtre,
  statut de réparation, nombre de relevés) ;
- 422 caractéristiques **identiques au bit près** pour les 19 839 véhicules ;
- 9 CSV conformes aux empreintes avant, sources inchangées après ; durée 71 s ; pic de mémoire
  échantillonné 308 Mo ;
- empreintes SHA-256 du code utilisé enregistrées dans le rapport (code non encore commité au
  moment de l'exécution, `dirty: true`, puis commité tel quel avec ce document).

Lecture des fichiers : `train_tte.csv` et `train_operational_readouts.csv` sont lus par blocs ;
les lignes des véhicules réservés sont écartées dès la lecture, comme dans les préparations
précédentes. Aucune valeur des véhicules réservés n'est conservée ni rapportée.

## 6. Procédure prévue (non exécutée)

Chaque étape refuse l'écrasement ; aucune n'est relancée pour améliorer un résultat.

1. **Entraînement final** : `python -m scania.final_model run`.
   - Refusé si l'arbre de travail Git n'est pas propre ou si les empreintes de la préparation
     diffèrent.
   - Un seul ajustement, dans un processus enfant supervisé (réserve de 1,5 Go, plafond de
     6 Go).
   - Sauvegarde dans `artifacts/scania-final-c1/` :
     - `model.joblib` : pipeline, colonnes, seuil, statut `FINAL_CANDIDATE_NOT_REGISTERED` ;
     - `metadata.json` : paramètres, versions (Python, scikit-learn, NumPy, pandas, SciPy,
       pyarrow, joblib), commit Git, empreintes des entrées (préparation, sources, document de
       gel, rapport de finalisation), effectifs, durée, mesures du superviseur et empreinte du
       modèle.
   - Aucun enregistrement MLflow, aucun alias, aucune substitution au modèle déployé.
   - Estimation non mesurée : pic d'environ 1,6 Go.
2. **Préparation du holdout** : `python -m scania.holdout_v1 prepare-holdout
   --confirm-final-evaluation`. C'est la **première lecture des observations réservées**.
   - Refusée sans ce document, sans vérification de développement réussie, sans modèle final
     sauvegardé, ou si l'arbre de travail n'est pas propre.
   - Écrit `data/processed/scania-holdout-v1/` (évaluation, caractéristiques, manifeste avec
     règles, effectifs, exclusions et empreintes).
3. **Évaluation unique** : `python -m scania.final_evaluation --confirm-final-evaluation`.
   - Vérifie les empreintes du modèle et du holdout.
   - Crée un marqueur exclusif avant toute lecture : une seconde exécution est refusée, même
     après un échec.
   - Écrit un seul rapport.
4. **Documentation** : résultats, limites et contrôles d'intégrité. Toute suite (registre,
   déploiement, calibration) est une décision séparée de l'équipe.

Avant chaque étape : mémoire disponible vérifiée, base MLflow sauvegardée, 9 CSV vérifiés ;
aucun accès à la validation officielle ni au test, aucun Docker, aucun push.

## 7. Limites connues avant l'évaluation

- Effectif attendu (estimation, non mesurée) : environ 100 positifs si le taux est voisin de
  2,7 %. L'intervalle de l'AP sera donc large.
- Une estimation unique, sur une population construite comme celle du développement (un
  instant évaluable par véhicule). Elle ne décrit pas directement une surveillance continue
  à chaque relevé.
- Le seuil vient de modèles entraînés sur 80 % des véhicules de développement ; le modèle
  final peut s'en écarter. La part d'alertes réelle est une mesure, pas une garantie.
- Vocabulaire : dans les rapports JSON, la clé `never_repaired` désigne les véhicules **non
  réparés pendant le suivi**, et non des véhicules qui ne le seraient jamais.

## 8. Entraînement final (exécuté le 13/12/2026)

**Avant** : mémoire disponible mesurée à 3 210–3 217 Mo pendant 5 s (3 216 Mo au lancement).
Avec le pic estimé (non mesuré) d'environ 1,6 Go, la réserve de 1,5 Go devait tenir. Base
MLflow sauvegardée (`C:\IA-DEV\scania-backups\mlflow-before-final-c1-20261213`). 9/9 CSV
conformes.

**Première tentative refusée avant tout ajustement** : le contrôle « arbre de travail propre »
a refusé de démarrer, car son propre journal avait été écrit dans `reports/` (fichier non
suivi). Durée 4,3 s, aucune donnée d'apprentissage chargée, aucun modèle produit
(`reports/scania-final-c1-training-refused-attempt.log`). Le journal a été déplacé hors du
dépôt et l'entraînement relancé **une seule fois**, sans aucun changement de code, de données
ni de paramètres.

**Ajustement unique** (`python -m scania.final_model run`, journal
`reports/scania-final-c1-training.log`) :

- 19 839 véhicules (12105 n'a aucun instant d'apprentissage), 122 127 exemples, 4 502 positifs ;
  ces effectifs sont conformes à la section 1 du protocole consolidé ;
- 100 itérations (pas d'arrêt précoce) ; durée de l'ajustement 24,8 s, du processus 34,7 s ;
- superviseur : pic de mémoire du processus 1 414 Mo, **minimum disponible 1 878 Mo** (réserve
  respectée, garde-fou non déclenché) ;
- provenance : commit `621ee14` (arbre propre), scikit-learn 1.8.0, NumPy 2.3.5, pandas 2.2.3,
  SciPy 1.17.0, pyarrow 26.0.1, joblib 1.5.3, Python 3.12.0 ;
- modèle : `artifacts/scania-final-c1/model.joblib` (non versionné), SHA-256
  `75fa3c5526177009388b403c5057034ae20c4dbebb18400c90f129b2a44e9243` ; métadonnées
  copiées dans `reports/scania-final-c1-metadata.json` (paramètres, versions, empreintes des
  entrées, seuil 0,657407128264385, `registered: false`, `alias: null`, `deployed: false`).

**Après** : 9/9 CSV conformes ; les 33 fichiers de référence sont inchangés ; la base MLflow est
identique à sa sauvegarde (aucun run, aucun enregistrement, aucun alias) ; le modèle V1
déployé n'est pas modifié. Aucune lecture des véhicules réservés, de la validation officielle
ni du test ; aucun Docker, aucun push.

**Pas encore exécutés** : la préparation du holdout (étape 2 de la section 6) et l'évaluation
unique (étape 3).

## 9. Préparation du holdout et évaluation unique (exécutées le 13/12/2026)

**Contrôles avant toute lecture** :

- scripts (`scania/`, `tests/`) inchangés depuis le commit de gel `621ee14` ;
- sections 1 à 7 de ce document inchangées (ajouts seulement) ; empreinte du document au
  commit de gel identique à celle enregistrée avec le modèle ;
- empreinte du modèle conforme à ses métadonnées ; modèle entraîné au commit `621ee14`, arbre
  propre ;
- code de préparation identique à celui de la vérification sur le développement ;
- seuil 0,657407128264385 (configuration et modèle sauvegardé), graine d'observation 20261221,
  graine du bootstrap 20261223 ;
- séparation : 3 710 véhicules réservés, 0 en commun avec l'ensemble d'évaluation et 0 avec les
  instants d'apprentissage du développement ;
- 9/9 CSV conformes ; 3 172 Mo disponibles.

**Préparation** (`python -m scania.holdout_v1 prepare-holdout --confirm-final-evaluation`,
journal `reports/scania-holdout-v1-preparation.log`, manifeste copié dans
`reports/scania-holdout-v1-manifest.json`) :

- **3 710 véhicules, 3 710 évalués, aucune exclusion** (tous ont un instant évaluable),
  **108 positifs (2,91 %)** ;
- positifs par fenêtre : 47 (48–24), 27 (24–12), 16 (12–6), 18 (6–0) ;
- durée 36 s, pic de mémoire échantillonné 210 Mo ; sources inchangées après ;
- sorties dans `data/processed/scania-holdout-v1/` (non versionnées) : `evaluation.parquet`
  (SHA-256 `afbcacef…44cea2fd`), `features.parquet` (`cc874e6f…f620f246`).

**Évaluation unique** (`python -m scania.final_evaluation --confirm-final-evaluation`, rapport
`reports/scania-final-evaluation.json`, journal `reports/scania-final-evaluation.log`, marqueur
`reports/scania-final-evaluation.started` conservé) : modèle sauvegardé
`75fa3c55…a2a44e9243`, sans réentraînement.

| Métrique | Holdout (3 710 véhicules, 108 positifs) |
|---|---|
| **AP** | **0,129**, IC à 95 % [0,094 ; 0,189] (2 000 tirages) |
| Taux de positifs (AP d'un classement aléatoire) | 0,029 |
| ROC AUC | 0,826 |

**Au seuil figé 0,657407128264385** :

| | Positif réel | Négatif réel | Total |
|---|---|---|---|
| Alerte | 44 (VP) | 359 (FP) | 403 |
| Pas d'alerte | 64 (FN) | 3 243 (VN) | 3 307 |
| Total | 108 | 3 602 | 3 710 |

- **proportion réelle d'alertes : 10,86 %** (403 / 3 710), pour un budget visé de 10 % sur le
  développement ;
- **précision 0,109** (44 / 403) ; **rappel 0,407** (44 / 108) ;
- rappel par fenêtre : 0,40 (48–24, 19/47), 0,30 (24–12, 8/27), 0,50 (12–6, 8/16), 0,50
  (6–0, 9/18) ;
- la matrice de confusion est déduite exactement des effectifs du rapport (alertes, rappel,
  positifs, véhicules).

**Secondaires (descriptifs)** :

- top 5 % : précision 0,151, rappel 0,259 ; top 10 % : 0,111, 0,380 ; top 20 % : 0,096, 0,657 ;
- AP par quartile d'âge : 0,008 (1 positif) / 0,134 (13) / 0,134 (42) / 0,148 (52), effectifs
  trop faibles pour conclure ;
- fiabilité : score moyen 0,253 pour un taux observé de 0,029 ; décile supérieur 0,765 contre
  0,111 ; Brier 0,126 contre 0,028 pour une constante. Les scores sont des **scores de
  risque**, pas des probabilités.

**Lecture** :

- C1 classe les véhicules nettement mieux qu'au hasard : AP 0,129, environ 4,4 fois le taux de
  positifs, avec un IC entièrement au-dessus de 0,029 ; ROC AUC 0,83.
- Avec 10 % d'alertes environ, il signale 4 pannes sur 10 dans les 48 pas, avec environ
  1 alerte utile sur 9.
- Les valeurs sont **inférieures aux estimations hors pli du développement** (AP 0,152, ROC AUC
  0,842, rappel ≈ 0,50 au même budget). L'AP de développement reste à l'intérieur de l'IC du
  holdout ; aucun test de différence n'était prévu et aucune conclusion sur l'écart n'est
  tirée.
- La part d'alertes (10,86 %) est proche du budget visé, sans être garantie.

**Limites** :

- 108 positifs seulement : intervalle large ; les métriques par fenêtre (16 à 47 positifs) et
  par quartile sont descriptives.
- Une population d'un instant évaluable par véhicule ; ces résultats ne décrivent pas
  directement une surveillance à chaque relevé.
- Une seule estimation, sur un seul tirage d'instants fixé à l'avance ; la variabilité liée au
  choix des instants n'est pas mesurée.
- Le holdout est désormais consulté : il ne peut plus servir à choisir ni à régler un modèle
  sans perdre son rôle d'estimation indépendante.
- La cible est la nôtre (`target48` sur le suivi du train officiel), pas les étiquettes de la
  validation officielle ; les valeurs ne sont pas comparables aux AP de la validation
  officielle.

**Aucun ajustement après lecture** : modèle, seuil, tirage et métriques inchangés ; aucune
seconde exécution.

**Intégrité après** :

- 9/9 CSV conformes ;
- les 33 fichiers de référence de `pre-deploy.md5` sont inchangés, dont
  `data/processed/scania-v2/holdout.parquet` (non lu) ;
- l'instantané plus ancien `v2-before.md5` (13/12, 01:16:08) signale 4 fichiers JSON V2. Ils
  ont été modifiés à 01:16:13 le même jour, lors d'une étape antérieure, et sont conformes au
  contrôle de référence plus récent ; ils n'ont pas été modifiés à cette étape ;
- base MLflow identique à sa sauvegarde ; empreinte du modèle inchangée ; aucun déploiement,
  aucun enregistrement, aucun Docker, aucun push, aucune lecture de la validation officielle
  ni du test.
