# SCANIA — protocole consolidé : comparaison de trois configurations sur les véhicules de développement autorisés

Rédigé le 13/12/2026, **avant toute préparation et tout entraînement**. Fait suite à
[SCANIA_PROTOCOLE_ARRET_PRECOCE.md](SCANIA_PROTOCOLE_ARRET_PRECOCE.md) et
[SCANIA_PROTOCOLE_CONSTRUCTION.md](SCANIA_PROTOCOLE_CONSTRUCTION.md). À ce stade, **L0** (règle
de sélection des instants) et **C1** (gradient boosting sans arrêt précoce) sont conservés
**provisoirement**, sans supériorité démontrée. L0/L1 n'est pas relancé.

## 1. Effectifs réellement disponibles (comptés en lecture seule le 13/12/2026)

Comptage sans écriture de fichier, à partir de `train_tte.csv`, des colonnes `vehicle_id` et
`time_step` de `train_operational_readouts.csv` et de la liste d'IDs réservés de
`data/processed/scania-v2/protocol.json` (le holdout lui-même n'est pas lu). Mesure : 14 s,
231 Mo.

| Élément | Effectif |
|---|---|
| Véhicules du train officiel (`train_tte.csv`) | 23 550 |
| Véhicules réservés au holdout, tous présents dans le train officiel | 3 710 (**exclus strictement**) |
| **Véhicules de développement autorisés** | **19 840**, dont 1 904 réparés (9,6 %) |
| dont véhicules v1 (déjà utilisés dans tout le développement précédent) | 5 000 |
| Relevés des véhicules autorisés | 945 957 (médiane 43 par véhicule, moyenne 47,7, maximum 303) |
| Véhicules sans aucun instant évaluable | 1 |
| Apprentissage L0 sur les 19 840 véhicules | 122 127 exemples, 4 502 positifs (3,69 % brut), 35 686 instants censurés exclus, 1 véhicule sans exemple, 1 895 véhicules avec au moins un positif |
| Positifs attendus dans l'ensemble d'évaluation (espérance, avant tirage) | **≈ 540** (taux ≈ 2,72 %) ; ≈ 108 par pli |

Le fichier des relevés est trié par véhicule (vérifié), ce qui permet un traitement par
blocs de véhicules.

## 2. Coût estimé à partir des mesures déjà réalisées (non mesuré pour cette expérience)

| Mesure de référence | Valeur |
|---|---|
| Préparation L0/L1 (5 000 véhicules, 238 034 relevés, 92 695 lignes de caractéristiques) | 195 s, pic 1 707 Mo |
| Ajustement C1 sur 24 600 exemples (5 plis × L0, 5 000 véhicules) | 6 à 7 s, RSS ≈ 1,08 Go (caractéristiques de 92 695 lignes chargées) |
| Arrêt précoce (30 821 exemples) | ≈ 6 à 7,5 s par ajustement, pic 872 Mo |

**Extrapolations (hypothèses, à mesurer)** :

- Préparation : ≈ 142 000 lignes de caractéristiques (122 127 L0 + au plus 19 839 instants
  d'évaluation), soit environ 1,5 fois la préparation précédente, et 4 fois plus de relevés.
  Tableau de caractéristiques ≈ 142 000 × 422 × 8 octets ≈ 480 Mo (doublé pendant
  l'assemblage). Pour limiter la mémoire, les relevés sont lus et traités **par blocs de
  véhicules complets** (fichier trié), sans charger les 946 000 relevés à la fois. Estimation :
  5 à 10 min, pic 2 à 3 Go.
- Ajustements : ≈ 98 000 exemples d'apprentissage par pli (4 fois plus qu'avant). C1 :
  ≈ 30 à 40 s par ajustement si le coût croît linéairement ; variante régularisée (200
  itérations, arbres plus petits) : ≈ 40 à 80 s ; régression logistique : **non mesurée**,
  estimée 30 s à 3 min. Mémoire : données en float64 (≈ 400 Mo par copie), copies de
  l'imputation et de la standardisation : pic estimé 2 à 3 Go.
- **Arrêt automatique** si la mémoire du processus dépasse 6 Go ; durée et pic réels seront
  mesurés et rapportés.

## 3. Ensemble d'évaluation et plis (fixés avant tout ajustement)

- **Population** : les 19 840 véhicules autorisés. Contrôles à l'exécution : 0 véhicule
  réservé, 0 véhicule hors train officiel.
- **Évaluation** : une observation par véhicule, tirée uniformément parmi ses instants dont la
  cible `target48` est évaluable, générateur `default_rng([20261221, vehicle_id])`. Le véhicule
  sans instant évaluable est exclu de l'évaluation (rapporté) mais reste disponible pour
  l'apprentissage. Fichier figé avec son SHA-256 **avant** le premier ajustement.
- **Cible et censure** : `scania.data.target48`, sans modification. Aucune étiquette de
  validation officielle n'est lue.
- **Plis** : 5 plis par véhicule, `StratifiedKFold(shuffle=True, random_state=20261220)`,
  stratifiés sur la cible de l'instant d'évaluation (le véhicule sans instant évaluable compte
  comme négatif). Mêmes plis pour les trois configurations, enregistrés dans un fichier
  véhicule → pli.
- **Apprentissage** : règle **L0** (au plus 8 instants régulièrement espacés, dernier relevé
  inclus), poids 1 / (nombre d'exemples retenus du véhicule). Caractéristiques v1
  (`scania.data.features`, 422 colonnes) calculées sur l'historique limité à l'instant.
- **Hors pli strict** : l'observation d'évaluation d'un véhicule du pli f est prédite par un
  modèle appris sur les véhicules des quatre autres plis ; aucune observation de ce véhicule
  ne sert à cet apprentissage (contrôle explicite, comme en section 8 du protocole
  précédent).
- **Transformations et pondérations ajustées sur les seuls véhicules d'apprentissage de
  chaque pli** : imputation, standardisation et poids de classe (`class_weight="balanced"`)
  sont dans le pipeline et recalculés à chaque ajustement ; les poids L0 ne dépendent que du
  véhicule lui-même.

## 4. Configurations (au maximum trois, paramètres fixés, sans réglage)

| Nom | Modèle |
|---|---|
| **LR** (référence simple) | `SimpleImputer(strategy="median", keep_empty_features=True)` → `StandardScaler()` → `LogisticRegression(C=1.0, penalty l2, solver="lbfgs", max_iter=1000, class_weight="balanced")`. La convergence est rapportée ; en cas de non-convergence, aucun paramètre n'est modifié. |
| **C1** (référence expérimentale actuelle) | imputation moyenne → `HistGradientBoostingClassifier(max_iter=100, max_leaf_nodes=15, l2_regularization=1, class_weight="balanced", early_stopping=False, random_state=42)` |
| **R** (variante régularisée unique) | même pipeline que C1 avec `learning_rate=0.05, max_iter=200, max_leaf_nodes=7, min_samples_leaf=100, l2_regularization=10`, `early_stopping=False` |

Les trois configurations sont **déterministes** avec ces données : pas d'arrêt précoce, pas
de sous-échantillonnage de variables, et moins de 200 000 lignes d'apprentissage (seuil
du sous-échantillonnage de discrétisation). Contrôle prévu : un ajustement de C1 avec
`random_state=1` sur le pli 0, dont les prédictions doivent être identiques (écart 0) ;
sinon, l'écart est rapporté avant toute interprétation. Aucune variabilité de graine n'est
donc attendue ; l'incertitude rapportée est celle liée aux véhicules.

## 5. Métriques, règle de sélection et budget (fixés à l'avance)

**Principale** : AP sur les prédictions hors pli de l'ensemble d'évaluation (une ligne par
véhicule, non pondérée).

**Secondaires** : ROC AUC ; précision et rappel au top 1, 5, 10 et 20 % ; AP par pli ; ROC
AUC des positifs de chaque fenêtre d'écart à la réparation (48–24, 24–12, 12–6, 6–0 pas)
contre tous les négatifs, et rappel par fenêtre au top 5, 10 et 20 % ; AP par quartile d'âge
de l'instant d'évaluation ; AP séparée sur les 5 000 véhicules v1 et sur les 14 840 autres ;
corrélation de Spearman score–âge ; convergence de LR. Les scores ne sont pas calibrés
(poids de classe équilibrés) : aucune métrique de calibration n'entre dans la sélection.

**Analyse des erreurs (descriptive, fixée à l'avance)**, pour chaque configuration :

- faux positifs au top 5 % : part de véhicules réparés plus tard (au-delà de 48 pas) et de
  véhicules jamais réparés pendant l'étude ; âge et nombre de relevés comparés aux vrais
  négatifs ;
- faux négatifs (positifs hors du top 20 %) : répartition par fenêtre d'écart à la
  réparation, âge et nombre de relevés ;
- recouvrement des véhicules du top 5 % entre configurations.

**Comparaisons prévues (deux seulement)** : (a) R − C1 ; (b) C1 − LR. L'écart R − LR est
rapporté à titre descriptif, sans décision. Pour chaque comparaison : écart d'AP, IC par
bootstrap **apparié par véhicule** (2 000 tirages, graine 20261222, même tirage pour toutes
les configurations), **corrigé pour deux comparaisons** (Bonferroni : IC à 97,5 %, centiles
1,25 et 98,75).

**Règle de sélection de la référence expérimentale** :

- C1 reste la référence par défaut.
- R remplace C1 seulement si l'IC corrigé de (a) est entièrement > 0.
- Si l'IC corrigé de (b) est entièrement < 0 (LR meilleur que C1), le résultat est rapporté
  et LR est proposé comme référence ; la décision revient à l'équipe.
- Si l'IC corrigé de (b) contient 0, on rapporte que le gradient boosting **n'a pas montré
  de gain** sur la régression logistique, sans conclure à l'équivalence.
- Un IC qui contient 0 est **non concluant**. Aucune configuration n'est enregistrée,
  promue ni déployée ; le modèle v1 déployé reste inchangé.

**Budget** : 3 configurations × 5 plis = **15 ajustements**, plus **1** contrôle de
déterminisme = **16 ajustements**, deux threads ; une préparation. Estimation non mesurée :
préparation 5 à 10 min, ajustements 15 à 30 min, pic 2 à 3 Go. Aucun ajustement
supplémentaire, aucun réglage d'hyperparamètre, aucun autre tirage après lecture des
résultats.

## 6. Fichiers lus et créés

**Lus (lecture seule)** : `data/raw/scania/train_operational_readouts.csv` (par blocs),
`data/raw/scania/train_tte.csv` (SHA-256 vérifiés contre le manifeste de référence avant
lecture, et les 9 CSV avant et après) ; liste d'IDs réservés de
`data/processed/scania-v2/protocol.json` ; liste des véhicules v1 (pour le découpage des
métriques). **Jamais lus** : validation officielle, test officiel, holdout.

**Créés**, uniquement dans de nouveaux dossiers qui refusent l'écrasement :
`data/processed/scania-dev-consolidated/` (instants L0, ensemble d'évaluation, plis,
caractéristiques, `manifest.json` avec règles, graines et SHA-256, `quality.json`) ;
`artifacts/scania-dev-consolidated/` (prédictions hors pli, résultats) ; copies des résumés
dans `reports/` ; expérience MLflow `scania-risk48-dev-consolidated` (base sauvegardée avant,
registre non modifié, aucun modèle enregistré).

**Non modifiés** : `data/raw/`, toutes les préparations existantes, les modèles et sélections
v1/v2, l'API, Docker.

## 7. Limites

- **Population d'évaluation** : un instant tiré uniformément parmi les instants évaluables de
  véhicules de développement. Ce n'est pas la construction de la validation officielle
  (dernier relevé tiré par SCANIA, positifs concentrés à 56 % dans la fenêtre 6–0 pas, contre
  environ 23 % attendus ici ; étiquette officielle connue même quand notre suivi ne permet pas
  de déterminer la cible). Les instants indéterminables sont exclus. Les AP ne sont donc pas
  comparables à celles de la validation officielle, ni aux AP des expériences précédentes
  (populations différentes) ; elles dépendent du taux de positifs (≈ 2,7 % attendu).
- **Réutilisation** : 5 000 des 19 840 véhicules ont servi à tout le développement v1 ; la
  métrique séparée sur les 14 840 autres le rend visible, sans l'éliminer.
- **Comparaisons multiples** : deux comparaisons décisionnelles corrigées par Bonferroni ;
  les nombreuses métriques secondaires et l'analyse des erreurs ne sont pas corrigées et sont
  descriptives : un écart isolé parmi elles peut être dû au hasard. Le protocole a lui-même été
  conçu après plusieurs analyses des mêmes données de développement.
- **Précision** : ≈ 540 positifs attendus (≈ 108 par pli ; ≈ 120 à 180 par fenêtre) ; un
  seul découpage en plis et un seul ensemble d'évaluation.
- **Portée** : une seule variante régularisée et une régression logistique à C fixé, non
  réglées ; un résultat défavorable ne montre pas que la régularisation ou un modèle linéaire
  ne peuvent pas mieux faire. Un seul jeu de caractéristiques (v1) et une seule règle
  d'apprentissage (L0).
- **Sélection ≠ validation** : la configuration retenue n'est qu'une référence expérimentale ;
  sa performance devra être estimée une seule fois sur le holdout réservé, dans une étape
  finale séparée et décidée par l'équipe.

## 8. Préparation et contrôles préalables (exécutés le 13/12/2026, aucun ajustement)

Commande : `python -m scania.consolidated` ([`scania/consolidated.py`](../scania/consolidated.py)),
relevés lus par blocs de véhicules complets. **Mesuré** : 212 s, pic de mémoire 1 751 Mo.
Mémoire **disponible** sur la machine au départ : 1 913 Mo seulement (8 Go au total),
minimum observé pendant la préparation 1 702 Mo ; garde-fou : arrêt si le processus dépasse
6 Go **ou** si la mémoire disponible descend sous 1 500 Mo (non déclenché). Sorties dans
`data/processed/scania-dev-consolidated/` (nouveau dossier, ignoré par Git) ; copies :
[`reports/scania-consolidated-quality.json`](../reports/scania-consolidated-quality.json),
[`reports/scania-consolidated-manifest.json`](../reports/scania-consolidated-manifest.json),
[`reports/scania-consolidated-v1_check.json`](../reports/scania-consolidated-v1_check.json),
[`reports/scania-dev-folds-consolidated.csv`](../reports/scania-dev-folds-consolidated.csv),
journal `reports/scania-consolidated-preparation.log`.

**Contrôles**

| Contrôle | Résultat |
|---|---|
| 9 CSV officiels, SHA-256, avant et après | 9/9 et 9/9 |
| Fichiers existants (33 empreintes) | inchangés |
| Véhicules réservés au holdout dans les sorties (évaluation, instants, caractéristiques, plis) | 0 |
| Véhicules hors train officiel | 0 |
| L0 sur les 5 000 véhicules v1 contre `data/processed/scania/train.parquet` | identique (30 821 lignes, 0 écart, 0 NaN déplacé) |
| Causalité : `age` = instant et `history_count` = position + 1, 136 928 lignes | vérifié |
| Un pli par véhicule, identique pour l'évaluation et l'apprentissage | vérifié (19 840 véhicules) |
| Véhicule évalué présent dans l'apprentissage de son propre pli | 0 |
| Poids L0 : somme 1 par véhicule | vérifié |
| Empreintes de toutes les sorties dans `manifest.json` | vérifiées |

**Empreintes figées avant tout ajustement** : `evaluation.parquet`
`c4b30ced03421dbd3abd1ed85bbbf6939b087ce141e9c31f69f77dc7b54355f4` ; `folds.csv`
`3f4f37beef6a8342ca8c27c7c4b885167abf3ca6d20f24ba3e5f1ce00a24f9d4`.

**Population** : 19 840 véhicules autorisés, 945 957 relevés, 3 710 réservés exclus.
Exclusion : le véhicule **12105** n'a aucun instant évaluable ni aucun exemple
d'apprentissage L0 (non réparé, suivi trop court) ; il a un pli mais n'intervient nulle part.

**Évaluation** : 19 839 véhicules, **531 positifs (2,68 %)** ; 77 instants sont le dernier
relevé. Positifs par écart à la réparation : 48–24 pas : 250 ; 24–12 : 124 ; 12–6 : 73 ;
6–0 : 84. Véhicules v1 : 5 000 (136 positifs, 2,72 %) ; autres : 14 839 (395, 2,66 %).

| Pli | Véhicules évalués | Positifs (taux) | 48–24 / 24–12 / 12–6 / 6–0 | Apprentissage : exemples / véhicules / positifs |
|---|---|---|---|---|
| 0 | 3 967 | 106 (2,67 %) | 49 / 21 / 16 / 20 | 97 726 / 15 872 / 3 555 |
| 1 | 3 968 | 106 (2,67 %) | 57 / 22 / 13 / 14 | 97 663 / 15 871 / 3 620 |
| 2 | 3 968 | 106 (2,67 %) | 49 / 31 / 12 / 14 | 97 680 / 15 871 / 3 619 |
| 3 | 3 968 | 106 (2,67 %) | 46 / 24 / 16 / 20 | 97 719 / 15 871 / 3 662 |
| 4 | 3 968 | 107 (2,70 %) | 49 / 26 / 16 / 16 | 97 720 / 15 871 / 3 552 |

Par quartile d'âge de l'instant (bornes 0 ; 43,6 ; 82,6 ; 142,6 ; 441,6 pas) : 8 / 60 /
177 / 286 positifs (0,16 / 1,21 / 3,57 / 5,78 %). Sur cette population, l'âge est donc
fortement lié à la cible (constat descriptif).

**Apprentissage L0 (tous véhicules)** : 122 127 exemples, 4 502 positifs (3,69 % brut ;
2,85 % pondéré par véhicule), 35 686 instants censurés exclus, 19 839 véhicules, dont 1 895
avec au moins un positif.

**Pondération par véhicule et équilibrage des classes (vérifié dans scikit-learn 1.8.0)** :
`class_weight="balanced"` ne se combine pas de la même façon dans les deux familles.
`HistGradientBoostingClassifier` multiplie le poids par véhicule par n / (2 n_c), avec n_c le
nombre **brut** de lignes de la classe c ; `LogisticRegression` calcule n_c à partir des
lignes **déjà pondérées** par véhicule. Avec 3,69 % de positifs bruts contre 2,85 % pondérés,
les deux modèles ne recevraient pas les mêmes poids. **Précision proposée avant exécution**
(à approuver) : calculer explicitement, dans chaque pli et sur les seuls exemples
d'apprentissage, poids final = poids par véhicule × n / (2 n_c) avec les effectifs bruts
(règle actuelle de C1, résultat numériquement identique pour C1 et R), et le passer aux trois
configurations avec `class_weight=None`.
**Décision (13/12/2026, avant tout ajustement) : adoptée.** Pour les trois configurations,
dans chaque pli : poids final = poids par véhicule × n / (2 n_c), n et n_c comptés en lignes
brutes sur les seuls exemples d'apprentissage du pli ; `class_weight=None` dans les trois
modèles. Cette règle remplace `class_weight="balanced"` de la section 4 ; pour C1 et R elle
donne exactement les mêmes poids (vérifié par un test unitaire : prédictions identiques). Les
poids ne sont ni renormalisés ni modifiés par modèle : la même échelle est passée aux trois
configurations (pour LR, cette échelle interagit avec C=1, identique pour tous les plis).
Ajustements **séquentiels**, deux threads au plus.

**Risque mémoire pour les ajustements** : la machine n'avait que 1,9 à 2,4 Go disponibles ;
l'estimation non mesurée des ajustements (2 à 3 Go) dépasse cette marge. Avant les
ajustements : libérer de la mémoire (fermer des applications), garder le garde-fou de
mémoire disponible, et charger les caractéristiques en float32 si nécessaire (changement de
précision à décider avant exécution, car il modifie C1 par rapport aux expériences
précédentes).

## 9. Vérification de la mémoire avant les ajustements (13/12/2026, aucun ajustement)

Script prêt, non exécuté : [`scania/consolidated_eval.py`](../scania/consolidated_eval.py).
Il applique la pondération commune (test : poids **identiques** à
`class_weight="balanced"` de scikit-learn, et **prédictions de C1 identiques** sur un jeu
contrôlé), ajuste les configurations l'une après l'autre avec deux threads, et s'arrête si la
mémoire disponible descend sous 1 500 Mo ou si le processus dépasse 6 Go (contrôle avant et
après chaque ajustement).

**Mesures de chargement (sans entraînement)** : chargement des caractéristiques par lots
dans une matrice float64 de 136 928 × 422 (441 Mo), mémoire Arrow libérée ensuite.

| Étape | Mémoire du processus | Mémoire disponible sur la machine |
|---|---|---|
| Départ (bibliothèques chargées) | 158 Mo | 2 169 Mo |
| Caractéristiques chargées | 636 Mo | 1 707 Mo |
| + copie d'un pli d'apprentissage (97 700 lignes, 315 Mo) | 952 Mo | 1 396 Mo |
| Pic pendant le chargement | 1 497 Mo | |

(Un premier chargement direct par pandas montait à 1 886 Mo et laissait 232 Mo disponibles :
remplacé par la lecture par lots.)

**Estimation pour l'ajustement le plus coûteux (LR, non mesurée)** : imputation puis
standardisation ajoutent deux copies de 315 Mo, soit environ 1,6 Go pour le processus. Avec
≈ 2,1 Go disponibles au départ, il resterait ≈ 0,5 Go : **la réserve de 1,5 Go ne peut pas être
respectée dans l'état actuel de la machine** ; le garde-fou arrêterait l'exécution dès le
premier pli. Il faut environ **3,5 Go disponibles au départ** (≈ 1,4 Go de plus qu'aujourd'hui),
par exemple en fermant d'autres applications, avant de lancer les 16 ajustements.

## 10. Première exécution : arrêt de sécurité (13/12/2026)

Lancée après fermeture d'applications avec **3 264 Mo disponibles** (un peu moins que les
3,5 Go visés, au-dessus du besoin estimé d'environ 3,1 Go), commit `ef35f33`, surveillance de
la mémoire toutes les 0,2 s pendant chaque ajustement.

**Résultat** : le garde-fou a arrêté l'exécution **pendant le premier ajustement (LR, pli 0)** :
processus à 2 044 Mo, mémoire disponible tombée à 1 472 Mo (< réserve de 1 500 Mo)
([`reports/scania-consolidated-stopped.json`](../reports/scania-consolidated-stopped.json),
journal `reports/scania-consolidated-eval.log`). **Aucun ajustement n'est terminé** : il n'y a
aucun résultat à conserver ni à interpréter. L'estimation de 1,6 Go pour LR était trop basse :
le processus a dépassé 2 Go avant la fin du premier ajustement (pic final de LR inconnu).
Durée et pic final non enregistrés (arrêt immédiat du processus).

**Contrôles après l'arrêt** : 9 CSV conformes avant et après ; fichiers existants inchangés ;
préparation consolidée intacte (empreintes du manifeste) ; base MLflow identique à sa
sauvegarde (aucun run enregistré) ; registre inchangé. Ni validation officielle, ni test, ni
holdout, ni Docker. Le dossier `artifacts/scania-dev-consolidated/` conserve la trace de
l'arrêt ; une nouvelle exécution écrira dans un autre dossier (`--out`), sans l'écraser.

**Aucune configuration, donnée ou pli n'a été modifié.** Pour relancer, il faut plus de mémoire
disponible : au moins ≈ 2,1 Go pour le processus (valeur atteinte, non finale) plus la réserve
de 1,5 Go, soit **au moins ≈ 4 Go disponibles au départ**, sans garantie puisque le pic de LR
reste inconnu.

## 11. Amendement d'exécution (enregistré le 13/12/2026, avant toute relance)

**La question scientifique ne change pas** : mêmes configurations LR, C1 et R (paramètres,
solveur lbfgs, précision float64), mêmes exemples L0, plis, poids explicites communs,
ensemble d'évaluation figé, métriques, comparaisons corrigées et règle de sélection (sections
3 à 5 et 8). Seule l'exécution change, pour tenir dans la mémoire disponible.

1. **Ordre** : C1 (plis 0 à 4), puis le contrôle de déterminisme de C1 (graine 1, pli 0), puis
   R (plis 0 à 4), puis LR (plis 0 à 4). Ainsi, les résultats de C1 et R sont conservés même
   si LR ne peut pas être ajusté.
2. **Un processus par ajustement** (`python -m scania.consolidated_run fit …`), qui charge
   uniquement les lignes de caractéristiques nécessaires à ce pli et enregistre
   immédiatement ses prédictions (`<config>_fold<f>_seed<s>.npz` et `.json`). La mémoire est
   rendue au système entre deux ajustements ; une relance reprend après le dernier ajustement
   terminé, sans le refaire.
3. **Superviseur** (`python -m scania.consolidated_run run`) : il lance les ajustements un
   par un (deux threads au plus) et mesure toutes les 0,2 s la mémoire de l'arbre de processus
   de l'ajustement et la mémoire disponible sur la machine. Si moins de **1,5 Go** restent
   disponibles (ou si l'ajustement dépasse 6 Go), il arrête l'ajustement en cours. Il
   enregistre ses mesures (`supervisor.json`) après chaque ajustement et à l'arrêt, donc
   aussi en cas d'arrêt.
4. **Réduction des copies pour LR, sans changer le solveur, la précision ni les paramètres.**
   Le profilage de la mémoire sur des données fictives a montré que l'essentiel du coût ne
   venait ni de la standardisation (≈ 1,1 fois la taille des données) ni du solveur (≈ 0,1
   fois), mais du calcul des médianes par `SimpleImputer`, qui masque puis trie toute la
   matrice (≈ 3,4 fois la taille des données). Modifications :
   - les médianes sont calculées par `SimpleImputer(strategy="median",
     keep_empty_features=True)` **identique**, appliqué par blocs de 40 colonnes : les médianes
     étant indépendantes d'une colonne à l'autre, statistiques et sortie sont **identiques au
     bit près** (test sur données fictives, avec une colonne entièrement vide et des effectifs
     pairs et impairs) ; le remplacement des valeurs manquantes se fait sur place ;
   - `StandardScaler(copy=False)` : standardisation sur place, mêmes valeurs ;
   - test sur données fictives : coefficients et prédictions de LR **identiques** à la
     configuration d'origine, même solveur et mêmes paramètres ; mémoire allouée pendant
     l'ajustement réduite (sous 1,5 fois la taille des données, contre plus de 3 fois).
   C1 et R ne sont pas modifiés (test : configurations identiques).
5. **Si LR reste impossible**, cette limite sera rapportée : sa configuration ne sera pas
   remplacée, et le résumé sera marqué **incomplet** (`complete: false`, ajustements
   manquants listés). Les métriques de C1 et R et la comparaison R − C1 seront rapportées,
   mais **aucune sélection** ne sera faite et la comparaison ne sera pas présentée comme
   terminée.

**Résultats** : dans un nouveau dossier, `artifacts/scania-dev-consolidated-run2/` (celui de la
première exécution, qui garde la trace de l'arrêt, n'est pas réutilisé). Le résumé
(`summarize`) n'est produit qu'à la fin ; les runs MLflow ne sont enregistrés qu'à ce
moment-là, base sauvegardée avant.

**Estimation (non mesurée)** par ajustement : C1 et R ≈ 0,8 à 0,9 Go (lignes du pli 315 Mo,
copie de l'imputation moyenne 315 Mo, discrétisation 40 Mo, bibliothèques ≈ 160 Mo) ; LR
≈ 0,9 à 1 Go (lignes du pli, médianes par blocs ≈ 100 Mo, standardisation ≈ 350 Mo
temporaires). Avec ≈ 3,3 Go disponibles, il devrait rester plus de 2 Go pendant chaque
ajustement ; les mesures réelles seront rapportées.

## 12. Résultats de l'exécution amendée (13/12/2026)

Exécution selon la section 11, sans changement de configuration, d'exemples, de plis, de
poids ni de règle : `python -m scania.consolidated_run run`, puis `summarize`. Avant le
lancement : 9/9 CSV conformes aux empreintes de référence, mémoire disponible 3 044 Mo
(2 880 Mo mesurés par le superviseur à son démarrage), base MLflow sauvegardée
(`C:\IA-DEV\scania-backups\mlflow-before-consolidated-run2-20261213`).
Journaux : `reports/scania-consolidated-run2.log`, `reports/scania-consolidated-summary.log` ;
résumé : `reports/scania-consolidated-summary.json` ; mesures du superviseur :
`reports/scania-consolidated-supervisor.json`.

**Exécution complète** : 16/16 ajustements terminés (`complete: true`, aucun ajustement
manquant), garde-fou jamais déclenché, aucune relance.

### 12.1 Critère principal (AP hors pli, 19 839 véhicules, 531 positifs, taux 2,68 %)

| Configuration | AP | ROC AUC | Précision top 1 % | Rappel top 5 % | Rappel top 20 % |
|---|---|---|---|---|---|
| LR | 0,1086 | 0,821 | 0,186 | 0,279 | 0,648 |
| C1 | **0,1517** | 0,842 | 0,266 | 0,326 | 0,682 |
| R | 0,1443 | 0,837 | 0,276 | 0,305 | 0,669 |

Comparaisons appariées (bootstrap par véhicule, 2 000 tirages, graine 20261222, IC 97,5 %) :

| Comparaison | Δ AP | IC 97,5 % | Verdict |
|---|---|---|---|
| (a) R − C1 | −0,0074 | [−0,0201 ; +0,0047] | non concluant |
| (b) C1 − LR | +0,0430 | [+0,0219 ; +0,0679] | C1 supérieur à LR |
| R − LR (descriptif) | +0,0357 | [+0,0162 ; +0,0578] | descriptif seulement |

**Application de la règle (section 5)** : l'IC de (a) n'est pas entièrement positif, donc R ne
remplace pas C1 ; (b) ne montre pas LR meilleur que C1, donc aucune décision d'équipe n'est
requise. **C1 reste la référence expérimentale.** Le résultat (a) ne prouve ni l'équivalence
ni la non-infériorité de R. Rien n'est promu ni enregistré comme modèle ; V1 reste le modèle
de démonstration.

### 12.2 Critères secondaires

- **AP par pli** : LR 0,095 à 0,129 ; C1 0,146 à 0,162 ; R 0,141 à 0,160. C1 ≥ LR dans les
  5 plis.
- **Fenêtres (ROC AUC / rappel top 10 %)** : C1 0,804 / 0,412 (48–24), 0,869 / 0,565
  (24–12), 0,870 / 0,562 (12–6), 0,892 / 0,595 (6–0). Les trois modèles détectent mieux les
  pannes proches que la fenêtre 48–24.
- **Quartiles d'âge (AP)** : C1 0,162 / 0,043 / 0,135 / 0,187 ; le premier quartile ne compte
  que 8 positifs, son AP est très instable.
- **Véhicules V1 / autres (AP)** : LR 0,118 / 0,107 ; C1 0,150 / 0,154 ; R 0,152 / 0,145.
- **Corrélation de Spearman score-âge** : LR 0,74 ; C1 0,81 ; R 0,83. Les scores suivent
  fortement l'âge (hypothèse : une part du signal est l'âge, voir `SCANIA_DIAGNOSTIC.md`).
- **Analyse des erreurs (C1)** : 819 faux positifs dans le top 5 %, d'âge médian 196 contre
  78 pour les vrais négatifs hors top 5 % ; 98 d'entre eux sont réparés plus tard (hors de
  48 pas). 169 positifs hors du top 20 %, dont 101 dans la fenêtre 48–24.
- **Recouvrement des top 5 %** : C1/R 80 % ; LR/C1 54 % ; LR/R 58 %.
- **Déterminisme de C1** : graine 1 contre graine 42 sur le pli 0, écart maximal des
  prédictions 0,0 (confirme la section 8 du protocole d'arrêt précoce).

### 12.3 Convergence de la régression logistique

Itérations lbfgs par pli : 409, 476, 409, 472, 417, toutes sous `max_iter=1000`
(`converged_all: true`). Configuration inchangée (C=1, lbfgs, précision float64), seules les
copies ont été réduites (section 11).

### 12.4 Mesures réelles (superviseur, échantillonnage 0,2 s)

| Configuration | Durée par processus (s) | Pic RSS de l'arbre de processus (Mo) | Minimum disponible (Mo) |
|---|---|---|---|
| C1 (5 plis + contrôle) | 26,5 à 27,1 | 1 317 à 1 351 | 1 732 à 1 979 |
| R | 33,9 à 36,7 | 1 302 à 1 339 | 1 951 à 1 986 |
| LR | 29,9 à 35,2 | 1 304 à 1 339 | 1 955 à 2 337 |

Durée totale des 16 ajustements ≈ 500 s (≈ 8 min 20 s). Les pics mesurés (≈ 1,3 Go)
**dépassent l'estimation** de la section 11 (0,8 à 1 Go). La marge la plus faible au-dessus de
la réserve de 1,5 Go a été de 232 Mo (C1, pli 0).

### 12.5 Contrôles d'intégrité après exécution

- 9/9 CSV de `data/raw/scania/` conformes aux empreintes de référence (avant et après).
- Sorties de préparation (`data/processed/scania-dev-consolidated/`) identiques à leur
  manifeste (vérifié au lancement par `run` et après).
- 33 fichiers existants de référence (données V1/V2, modèles, sélections) inchangés (MD5).
- Registre MLflow : `scania-risk48` v1 et `scania-risk48-v2` v1 inchangés, aucun alias. La base
  contient désormais l'expérience `scania-risk48-dev-consolidated` avec trois runs de
  métriques (LR, C1, R ; aucun modèle enregistré).
- Aucune lecture de la validation officielle, du test officiel ni du holdout ; aucun Docker,
  aucun push.

### 12.6 Limites

- Résultats de développement hors pli, sur notre cible `target48` et un instant évaluable
  tiré par véhicule : ils ne sont pas comparables aux AP mesurées sur la validation
  officielle (≈ 0,07), ni à l'AP L0 de la section 9 du protocole de construction (ensemble de
  5 000 véhicules différent).
- Une seule graine par configuration : C1 est déterministe (vérifié) ; R n'utilise pas non
  plus l'arrêt précoce, mais son déterminisme n'a pas été testé séparément.
- Les intervalles reflètent l'incertitude sur les véhicules d'évaluation, pas la variabilité
  du découpage en plis.
- Sous-groupes à faibles effectifs (premier quartile d'âge : 8 positifs ; fenêtres 12–6 et
  6–0 : 73 et 84 positifs) : métriques secondaires descriptives seulement.
- La forte corrélation score-âge laisse ouverte la question de la part du signal propre au
  composant (hypothèse, non testée ici).
- Marge mémoire faible (232 Mo au-dessus de la réserve) : une reproduction sur une machine
  plus chargée pourrait être arrêtée par le garde-fou.
