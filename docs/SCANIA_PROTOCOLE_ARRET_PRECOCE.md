# SCANIA — protocole : arrêt précoce interne du modèle v1 (fixé avant exécution)

Rédigé le 13/12/2026. **Aucune exécution** n'a eu lieu à la date de ce document. Suite de
[SCANIA_DIAGNOSTIC.md](SCANIA_DIAGNOSTIC.md) (sections 4 et 7) : l'AP de validation du
modèle v1 varie de 0,055 à 0,072 selon la graine, et sa validation interne d'arrêt précoce
est tirée **par ligne** alors que chaque véhicule a jusqu'à 8 lignes.

## 0. Préservation des données originales (exigence du professeur)

- `data/raw/scania/` n'est **jamais modifié**. Les 9 CSV officiels ont été revérifiés le
  13/12/2026 contre `docs/scania-source-manifest.json` : **9/9 conformes** (SHA-256).
- Toute préparation produit des fichiers **séparés** ; aucune observation n'est corrigée,
  inventée ni réétiquetée. Les cibles dérivées et exclusions restent celles documentées dans
  [SCANIA_DEMARRAGE.md](SCANIA_DEMARRAGE.md) (cible à 48 pas, censure) : cette expérience
  n'en crée aucune nouvelle.
- Point signalé : `data/raw/scania/manifest.json` (fichier **généré par notre script**
  `scania/download.py`, pas un fichier SCANIA) a été réécrit le 13/12/2026 à 01:04 lors de la
  normalisation des fins de ligne : CRLF → LF, contenu JSON identique (SHA-256 avant
  `1a9d0139…`, après `f1e34dae…`). L'original octet pour octet est conservé dans
  `C:\IA-DEV\scania-backups\eol-20261213\`. **Décision (13/12/2026) : documenter seulement.**
  Le manifeste n'est pas restauré et `data/raw` ne sera plus modifié. Les références
  originales sont les 9 CSV officiels, vérifiés par SHA-256.

## 1. Ce que `random_state` influence réellement (vérifié dans le code)

Lecture du code de scikit-learn **1.8.0** (`ensemble/_hist_gradient_boosting/`), avec les
paramètres v1 (`max_iter=100`, `max_leaf_nodes=15`, `l2_regularization=1`,
`class_weight="balanced"`, autres valeurs par défaut) et ~30 800 lignes d'apprentissage :

| Mécanisme dépendant de la graine | Condition d'activation | Actif en v1 ? |
|---|---|---|
| Découpage apprentissage / validation interne de l'arrêt précoce (`train_test_split`, 10 %, stratifié sur la cible, **par ligne**) | `early_stopping="auto"` et plus de 10 000 lignes | **oui** |
| Sous-échantillon pour calculer les seuils de discrétisation (`_BinMapper`) | plus de 200 000 lignes | non |
| Sous-échantillon d'apprentissage pour un score autre que la perte (`_get_small_trainset`) | `scoring` différent de `"loss"` | non (`"loss"`) |
| Tirage des variables à chaque division | `max_features < 1` | non (1,0) |
| Imputation (`SimpleImputer`) | — | aucune part aléatoire |

Autres faits vérifiés : les poids `class_weight="balanced"` sont calculés sur **toutes** les
lignes avant le découpage interne ; le score d'arrêt est la perte sur les 10 % retenus,
avec `n_iter_no_change=10`. Le tirage des 5 000 véhicules v1 (graine 42) est fixe et n'est
pas en jeu ici.

**Conséquence attendue (à vérifier, pas à supposer)** : sans arrêt précoce, la graine ne
devrait plus avoir aucun effet ; les prédictions de toutes les graines devraient être
identiques. L'expérience le contrôle explicitement (écart maximal entre graines). Le nombre
de threads (fixé à 2) pourrait en théorie modifier des sommes flottantes : il reste constant.

## 2. Configurations comparées (données et caractéristiques identiques)

| | C0 — v1 actuelle | C1 — sans arrêt précoce interne |
|---|---|---|
| Exemples, poids | `data/processed/scania/train.parquet` (5 000 véhicules, 30 821 exemples, poids v1) | identiques |
| Colonnes | les 422 colonnes v1 | identiques |
| Modèle | imputation + gradient boosting v1, `early_stopping="auto"` | identique, `early_stopping=False` |
| Budget | 100 itérations au plus | **exactement 100** itérations |

Limite de conception : C1 diffère de C0 de deux façons indissociables avec ce seul
paramètre. C1 apprend sur **100 %** des lignes de la partie apprentissage (C0 en écarte 10 %),
et C1 ne peut pas s'arrêter avant 100 itérations. Les décomposer demanderait une variante
supplémentaire, qui n'est pas incluse ici.

## 3. Découpage de développement par véhicule (données d'entraînement seulement)

- **Population de l'expérience** : les 5 000 véhicules v1. Contrôles faits : tous
  appartiennent au train officiel ; **0** recouvrement avec les 3 710 véhicules du holdout
  réservé (liste d'IDs de `data/processed/scania-v2/protocol.json`, sans lire le holdout).
  513 véhicules ont au moins un exemple positif (1 251 exemples positifs).
- **5 plis par véhicule**, stratifiés sur « le véhicule a au moins un exemple positif »,
  tirage avec la graine **20261216**, fixé une fois et enregistré (`folds.csv`). Chaque pli
  compte environ 1 000 véhicules, dont environ 103 avec un exemple positif. Tous les
  exemples d'un véhicule restent dans le même pli.
- Toutes les transformations (imputation, discrétisation, poids de classe, découpage interne
  de C0) sont ajustées **sur les plis d'apprentissage uniquement**, dans le pipeline ;
  aucune statistique n'est calculée sur le pli évalué.
- **Pour les expériences suivantes** (proposition, hors de celle-ci) : le même principe
  s'applique aux **19 840** véhicules d'entraînement autorisés (23 550 − 3 710 réservés), ce
  qui demandera de produire de nouveaux exemples dans un dossier séparé (expérience de
  construction distincte, non lancée).

## 4. Graines, budget, métriques et règle (fixés à l'avance)

- Graines du modèle : **42, 1, 2, 3, 4** pour C0 et pour C1. Graine des plis : 20261216.
  Graine du bootstrap : 20261217, 1 000 tirages **par véhicule** (tous les exemples d'un
  véhicule tirés ensemble).
- Budget : C0 = 5 graines × 5 plis = **25 ajustements**. C1 : graine 42 sur les 5 plis
  (5 ajustements), puis **contrôle d'invariance** : graines 1 à 4 sur le pli 0 seulement
  (4 ajustements). Si leurs prédictions sont identiques à celles de la graine 42 (écart
  maximal 0), les prédictions hors pli de la graine 42 sont utilisées pour toutes les graines
  de C1, sans ajustement redondant ; sinon, repli fixé d'avance : C1 est ajusté pour les
  5 graines sur les 5 plis (16 ajustements de plus). Plus **1** ajustement pour le contrôle de
  validation (section 5). Total prévu : 35 ajustements (51 en cas de repli).
- Durée et mémoire **non mesurées** : ordre de grandeur supposé d'après les exécutions
  précédentes (environ 10 s par ajustement de 30 000 lignes ; moins de 2 Go), à vérifier.
- Prédictions hors pli (OOF) : chaque exemple est prédit par le modèle qui ne l'a pas vu.
- **Métrique principale** : AP hors pli, pondérée par les poids v1 (chaque véhicule compte 1).
- **Secondaires** : ROC AUC hors pli pondérée ; AP par pli ; moyenne et écart-type entre
  graines ; nombre d'itérations effectivement utilisées par C0 ; **écart maximal entre les
  prédictions des 5 graines de C1** (contrôle de la section 1).
- **Deux sources de variation, traitées séparément.**
  - *Incertitude liée aux véhicules* (quels véhicules on observe) : seule base de l'intervalle
    de confiance, par bootstrap des véhicules.
  - *Variabilité des graines* (tirage interne de l'arrêt précoce) : décrite à part (valeurs par
    graine, étendue, écart-type), **pas** traitée comme des observations indépendantes : les
    5 graines partagent les mêmes véhicules et les mêmes plis, elles n'apportent pas
    d'information supplémentaire sur la population.
- **Règle** : Δ = moyenne sur les 5 graines de [AP_OOF(C1, s) − AP_OOF(C0, s)], c'est-à-dire
  l'écart de C1 à **C0 moyenné sur ses graines**. IC 95 % par bootstrap des véhicules : à
  chaque tirage, les mêmes véhicules sont utilisés pour toutes les graines et Δ est recalculé.
  IC entièrement > 0 : C1 meilleur ; entièrement < 0 : C1 moins bon ; sinon **non
  concluant** (ni équivalence, ni non-infériorité).
- **Tous** les résultats par graine et par pli sont rapportés ; aucune graine n'est choisie.

## 5. Contrôle limité sur la validation officielle

La validation officielle a déjà été beaucoup consultée. Elle ne sert ici qu'à **un**
contrôle, non décisionnel. Modèle fixé d'avance : **C1 avec `random_state=42`** (la graine du
modèle v1 enregistré), réentraîné sur les 5 000 véhicules, quel que soit le résultat hors
pli et même si C1 dépend de la graine ; aucune graine n'est choisie après coup. Il est comparé
au modèle v1 **enregistré** (C0, graine 42) : AP, ROC AUC et IC 95 % de la différence par
bootstrap des véhicules. Aucun choix ne dépend de ce chiffre ; rien n'est enregistré ni promu.

## 6. Fichiers lus et créés

**Lus (lecture seule)** : `data/processed/scania/train.parquet` ;
`data/processed/scania/validation.parquet` (contrôle de la section 5 seulement) ;
`data/raw/scania/train_tte.csv` (appartenance au train) ;
`data/processed/scania-v2/protocol.json` (liste d'IDs réservés) ;
`artifacts/scania/gradient.joblib` (colonnes et prédictions de référence).
**Jamais lus** : fichiers du test officiel, `holdout.parquet`.

**Créés** : un nouveau dossier `artifacts/scania-early-stopping/` (refuse l'écrasement) avec
`folds.csv` (véhicule → pli), `summary.json` (toutes les métriques) et les prédictions hors
pli ; une copie des résumés dans `reports/` ; une expérience MLflow distincte
`scania-risk48-early-stopping` (de nouveaux runs s'ajoutent à `scania-mlflow.db`, sauvegardé
avant exécution ; le registre de modèles n'est pas modifié).
**Non modifiés** : `data/raw/`, `data/processed/`, les modèles et sélections v1/v2,
l'API et Docker.

## 7. Limites

- Les exemples évalués hors pli suivent la construction v1 (repères réguliers), **pas** celle
  de la validation officielle : un gain hors pli peut ne pas se transposer (cf. diagnostic,
  section 3). La construction des exemples n'est pas modifiée ici.
- Un seul découpage en plis ; une seule famille de modèles.
- 513 véhicules positifs au total, environ 103 par pli : estimations par pli bruitées.
- C1 regroupe deux changements (section 2).
- Le contrôle sur la validation officielle (136 positifs) a une précision limitée et
  réutilise un ensemble déjà consulté.
