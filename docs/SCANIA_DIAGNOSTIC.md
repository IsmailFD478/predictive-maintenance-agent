# SCANIA — diagnostic des performances prédictives faibles (13 décembre 2026)

**Objet :** comprendre pourquoi les modèles v1 (AP de validation 0,0723) et v2 (0,0592)
restent faibles, avant d'ajouter des fonctionnalités. **Lecture seule** : aucun entraînement,
modèles existants utilisés en inférence (fichiers suivis par DVC ; SHA-256 du modèle v1
`c78adf5a…` vérifié), ni test officiel ni holdout v2 lus.

- Code : [`scania/diagnose.py`](../scania/diagnose.py) (`python -m scania.diagnose`,
  refuse d'écraser un dossier de résultats ; garde-fou refusant tout fichier `test*` ou
  `holdout*` avant ouverture). Durée ≈ 36 s, graine 20261214, deux threads.
- Résultats : `artifacts/scania-diagnostic/diagnostic.json`, copie identique versionnée
  [`reports/scania-diagnostic.json`](../reports/scania-diagnostic.json).
- Sources officielles : documentation du jeu (Kharazian et al., arXiv 2401.15199 v1,
  sections 3.1.2 et 3.2, p. 4 et 6) pour les définitions de `train_tte` et des classes.

Les constats **prouvés** sont des mesures reproductibles sur ces données. Les **hypothèses**
sont des explications compatibles avec ces mesures, non démontrées.

## Effectifs

| Ensemble | Véhicules | Exemples | Positifs |
|---|---|---|---|
| Train officiel (`train_tte.csv`) | 23 550 | — | 2 272 réparés (9,65 %) |
| v1, exemples d'entraînement | 5 000 | 30 821 (8 repères max/véhicule) | 1 251 (4,06 % ; 3,14 % pondéré) ; 8 969 repères censurés exclus |
| v2, exemples `fit` | 4 977 | 15 849 (4 repères aléatoires max) | 544 (3,43 %) ; 4 151 exclus |
| Validation officielle | 5 046 | 5 046 (dernier relevé) | 136 (2,70 %) : classes 1/2/3/4 = 16/14/30/76 |

Avec 136 positifs, toute AP de validation a un intervalle de confiance large (voir 4).

## 1. Cible à 48 pas, censure et alignement

Définitions officielles : `length_of_study_time_step` = pas d'opération après la mise en
service du composant ; `in_study_repair = 1` si réparé à ce pas. En validation, le dernier
relevé est **tiré au hasard** parmi tous les relevés du véhicule, et les classes 1 à 4
couvrent les fenêtres 48–24, 24–12, 12–6 et 6–0 pas avant la panne.

**Prouvé**

- Notre cible (réparation à 48 pas au plus) correspond aux classes 1–4 : sur le train, en
  émulant la construction officielle (un relevé uniforme par véhicule), notre étiquette
  coïncide à **100 %** avec la classe officielle là où elle est définie. Taux de positifs
  émulé : 2,76 %, proche des 2,70 % de validation.
- La censure exclut 21,5 % de ces relevés émulés (véhicules non réparés suivis moins de
  48 pas après le relevé). Dans l'émulation, ces véhicules ont été placés en classe 0 : c'est
  **notre choix d'émulation**, pas un fait documenté (correction du 13/12/2026).
  Ce que dit la source (Kharazian et al., arXiv 2401.15199 v1, section 3.2.2, p. 6, et
  table 1) : `validation_labels.csv` compte 5 046 lignes, une par véhicule, chacune avec une
  `class_label` de 0 à 4 pour son dernier relevé (4 910 / 16 / 14 / 30 / 76). La classe 0
  désigne un relevé situé à plus de 48 pas de la panne. La documentation **ne dit pas**
  comment SCANIA étiquette un véhicule non réparé dont le suivi après le relevé tiré dure
  moins de 48 pas. Il faut distinguer : (a) une **étiquette officielle connue**, fournie par
  SCANIA pour chaque véhicule de validation, qui peut reposer sur un suivi plus long que les
  relevés publiés ; (b) une **cible impossible à déterminer** à partir de notre suivi
  d'entraînement (`train_tte.csv`), que nous excluons. Que ces cas officiels soient en classe
  0 est plausible (chaque véhicule a une classe) mais **non documenté** ; ce n'est pas un fait
  établi.
- Aucun relevé de train n'est postérieur à la fin d'étude. Le dernier relevé précède la fin
  d'étude d'une médiane de 1,8 pas pour les réparés (max 260) et 2,2 pas pour les censurés.
- **Répartition des positifs différente.** Émulation uniforme sur le train : classes
  1/2/3/4 = 320/163/84/83 (proportionnelle à la largeur des fenêtres ; la densité de relevés
  avant réparation est à peu près constante, 515 à 643 relevés par pas). Validation
  officielle : 16/14/30/76, donc concentrée près de la panne.

**Hypothèse** : le tirage officiel du dernier relevé n'est pas uniforme (ou la population
diffère). Nos exemples d'entraînement contiennent alors surtout des positifs éloignés de la
panne, alors que la validation évalue surtout des positifs proches. Non vérifiable sans
information supplémentaire de SCANIA ; la limite des fenêtres (bornes incluses ou non) n'est
pas précisée par la documentation, des fenêtres semi-ouvertes ont été supposées.

## 2. Fuites et séparation des véhicules

**Prouvé** (aucune anomalie trouvée)

| Contrôle | Résultat |
|---|---|
| Véhicules communs train / validation officiels | 0 |
| v1 : véhicules d'entraînement ⊂ train officiel ; communs avec validation | oui ; 0 |
| v2 : `fit` ∩ holdout (liste d'IDs de `protocol.json`) ; `fit` ∩ validation | 0 ; 0 |
| Un exemple par véhicule en validation (v1, v2) | oui |
| Colonnes interdites (`length_of_study`, `in_study_repair`, `class_label`, IDs…) dans les modèles | aucune |
| Caractéristiques v1 recalculées depuis les CSV bruts (20 véhicules de validation) | écart maximal 0 |

Les caractéristiques n'utilisent que l'historique jusqu'au relevé (code et tests unitaires).
Le modèle v1 utilise `age` et `history_count` ; le modèle v2 ne les utilise pas.

Limite : l'absence de fuite est démontrée pour les mécanismes vérifiés, pas pour tous les
mécanismes imaginables (par exemple une information de fin d'étude cachée dans les valeurs
anonymisées).

## 3. Distributions et construction des exemples

**Prouvé**

| Médianes | Train v1, y=0 | Train v1, y=1 | Validation, y=0 | Validation, y=1 |
|---|---|---|---|---|
| `age` (pas) | 77 | 153 | 170 | 149 |
| `history_count` | 13 | 33 | 34 | 31,5 |

- Les négatifs d'entraînement v1 sont beaucoup plus « jeunes » que ceux de validation : les
  repères régulièrement espacés incluent le début de vie, et les positifs sont par
  construction proches de la fin d'historique (41 % des positifs v1 sont le dernier relevé
  du véhicule, contre 15 % des négatifs ; v2 : 63 % des positifs sont le dernier repère tiré).
- Pouvoir de classement de la variable seule (valeur brute comme score, sans ajustement) :

| Score | ROC AUC train v1 | ROC AUC validation |
|---|---|---|
| `age` | 0,768 | 0,430 |
| `history_count` | 0,781 | 0,494 |

**Hypothèse à confirmer (raccourci lié à l'âge)** : le modèle v1 apprendrait sur le train
que « véhicule âgé ⇒ risque », relation propre à la construction des exemples qui ne se
transpose pas à la validation. Ce n'est **pas une cause démontrée** : le modèle peut
n'utiliser que peu ces colonnes, et les compteurs cumulatifs anonymisés (croissants avec le
temps d'après la documentation) peuvent porter la même information. Protocole de test en
section 6.

## 4. Classement des risques, seuil et calibration (validation)

| Modèle | AP [IC 95 %] | ROC AUC | Précision top 1 % (50) | top 5 % (252) | top 10 % (505) | top 20 % (1 009) |
|---|---|---|---|---|---|---|
| Hasard | 0,027 | 0,5 | 2,7 % | 2,7 % | 2,7 % | 2,7 % |
| v1 gradient (démonstration) | 0,072 [0,045 ; 0,113] | 0,674 | 16 % (8 TP) | 6,7 % | 6,5 % | 5,5 % (rappel 40 %) |
| v1 logistique | 0,061 | 0,694 | 8 % | 7,5 % | 6,9 % | 6,1 % (rappel 46 %) |
| v2, 31 feuilles (sélection v2) | 0,059 [0,039 ; 0,089] | 0,647 | 6 % | 7,5 % | 5,9 % | 4,9 % |
| v2, 15 feuilles | 0,049 | 0,635 | 10 % | 6,0 % | 5,5 % | 4,9 % |

IC par bootstrap apparié sur les véhicules (1 000 tirages). Différence v1 − v2 :
IC 95 % [−0,014 ; +0,048], qui **contient 0** : la supériorité de v1 sur v2 n'est pas établie.

**Prouvé**

- **Le classement est faible mais réel** : ROC AUC 0,63 à 0,69 ; précision 2 à 6 fois le
  taux de base en tête de liste. Le taux observé croît de 0 % (premier décile de score v1) à
  6,5 % (dernier décile).
- **Pas de gradient net selon la proximité de la panne** : ROC AUC v1 par classe contre la
  classe 0 = 0,67 / 0,63 / 0,66 / 0,69 (classes 1 à 4 ; 14 à 76 positifs, donc imprécis).
- **Les scores ne sont pas des probabilités** (pondération `class_weight="balanced"`) :
  score médian v1 0,66 et logistique 0,97, pour un taux réel de 2,7 % ; dernier décile v1 :
  score moyen 0,89, taux observé 6,5 %. Les seuils 0,93 (v1), 0,99 (logistique) et 0,376 (v2)
  sont donc des rangs déguisés et ne doivent pas être lus comme des probabilités.
- **Le seuil ne crée pas la faiblesse** : au seuil 0,93, v1 signale 35 véhicules (7 vrais
  positifs, précision 20 %, rappel 5 %). Changer le seuil déplace le compromis le long d'un
  classement qui reste faible ; le problème principal est le classement.
- **Écart entraînement / validation** : AP sur ses propres exemples d'entraînement =
  0,677 pour v1 (taux pondéré 3,1 %) et **1,000 pour v2** (taux 2,7 %), contre 0,072 et 0,059
  en validation. Le modèle v2 classe parfaitement ses exemples d'apprentissage.

**Hypothèses** : surapprentissage de v2 (31 feuilles, 180 itérations, sans arrêt précoce) ;
pour v1, l'écart mêle surapprentissage et différence de construction des exemples (une AP
« en échantillon » n'est jamais une mesure de généralisation).

Constat vérifié sur le modèle v1 enregistré : `early_stopping="auto"` s'est **activé**
(plus de 10 000 exemples, `do_early_stopping_ = True`). Le modèle a effectué ses
100 itérations, mais 10 % des lignes ont été retirées de l'apprentissage pour la validation
interne, tirées **par ligne** (des repères d'un même véhicule peuvent se trouver des deux
côtés). Effet sur les performances : inconnu ; à traiter dans une expérience séparée.

## Synthèse

| Question | Verdict |
|---|---|
| Cible à 48 pas et censure | conforme à la définition officielle (prouvé) |
| Fuite ou recouvrement de véhicules | aucun trouvé (prouvé pour les mécanismes vérifiés) |
| Construction des exemples train vs validation | différente : âge des négatifs, répartition des positifs par classe (prouvé) ; effet sur les performances : hypothèse |
| Classement ou seuil | le classement est faible (AUC ≈ 0,65–0,69) ; les scores ne sont pas calibrés ; le seuil n'est pas la cause principale |
| v1 meilleur que v2 | non établi (IC de la différence contient 0) |

## Limites

- 136 positifs de validation : intervalles larges ; classes 1 à 3 très petites (14 à 30).
- Validation officielle utilisée pour toutes les analyses : ces constats orientent les
  prochaines expériences, qui devront être confirmées autrement que sur ce seul ensemble.
- Une seule graine d'émulation ; bornes des fenêtres supposées semi-ouvertes.
- `scania/diagnose.py` a été modifié **après** l'exécution : garde-fou de lecture renforcé
  (voir ci-dessous) et formatage. La logique d'analyse est inchangée ; les résultats n'ont pas
  été recalculés.
- Incident : la première version du garde-fou ne bloquait que les noms `test_*`. Un test
  unitaire qui visait le vrai chemin `data/processed/scania/test.parquet` a ouvert ce fichier ;
  la lecture a échoué au décodage (lecture CSV d'un Parquet), aucune donnée n'a été
  interprétée ni utilisée. Le diagnostic lui-même ne référence aucun fichier de test. Garde-fou
  corrigé (`test*` et `holdout*`) et tests passés sur des fichiers fictifs.

## 6. Protocole de la première comparaison (défini avant toute exécution)

**Question** : retirer les colonnes explicites `age` et `history_count` du modèle v1
change-t-il son classement en validation ? Un seul facteur change.

| Élément | Variante A (référence) | Variante B |
|---|---|---|
| Exemples | `data/processed/scania/train.parquet` (30 821 exemples, poids identiques) | identiques |
| Colonnes | les 422 colonnes du modèle v1 | les mêmes **moins** `age` et `history_count` (420) |
| Modèle | imputation + `HistGradientBoostingClassifier` (100 itérations, 15 feuilles, l2 = 1, `class_weight="balanced"`, `random_state=42`, autres paramètres par défaut, donc arrêt précoce interne actif comme en v1) | identique |

- A est **réentraîné** dans la même exécution (même code, même environnement) ; contrôle :
  ses prédictions de validation doivent égaler celles du modèle v1 enregistré (écart
  maximal annoncé avant exécution : 1e-9). Si ce contrôle échoue, l'écart est expliqué avant
  toute interprétation de A/B, sans modifier les paramètres pour forcer la correspondance.
- La construction des exemples n'est **pas** modifiée (expérience séparée, ultérieure).

**Métriques (validation officielle, 5 046 véhicules, 136 positifs)**

- Principale : AP.
- Secondaires : ROC AUC ; précision et rappel au top 1, 5, 10 et 20 % ; ROC AUC par classe ;
  corrélation de Spearman entre le score et `age` (dépendance à l'âge) ; AP sur les exemples
  d'entraînement (écart en échantillon, indicatif seulement). Aucun seuil n'intervient.

**Règle de comparaison (fixée à l'avance)**

- ΔAP = AP(B) − AP(A), bootstrap apparié sur les véhicules, 1 000 tirages, graine 20261215.
- IC 95 % entièrement > 0 : B meilleur ; entièrement < 0 : B moins bon ; sinon :
  **résultat non concluant**. Un IC qui contient 0 ne prouve **ni l'équivalence de A et B, ni
  que B n'est pas moins bon** : il signifie seulement que l'expérience ne peut pas trancher
  à cette précision. Les bornes de l'IC indiquent l'ampleur des écarts encore compatibles
  avec les données (avec 136 positifs, des écarts d'environ ±0,03 d'AP).
- Lecture pour l'hypothèse du raccourci : elle est **affaiblie** si B est significativement
  moins bon ; elle est **soutenue** seulement si B est significativement meilleur. Si le
  résultat n'est pas concluant, l'hypothèse reste ouverte, quelle que soit l'évolution de la
  corrélation score–âge (indicateur descriptif). Elle ne sera pas « démontrée » par cette
  seule expérience, car les compteurs cumulatifs peuvent porter l'âge implicitement.
- Correction apportée le 13/12/2026, avant l'exécution : la version initiale de cette règle
  qualifiait un IC contenant 0 de « pas de différence détectable » et jugeait l'hypothèse
  « compatible si B n'est pas moins bon », ce qui revenait à lire l'absence de
  significativité comme une non-infériorité.
- Sensibilité (non décisionnelle) : graines 1 à 4 identiques pour A et B, rapportées à part.

**Garde-fous** : validation officielle seule ; ni test officiel ni holdout ; deux threads,
mémoire compatible avec 8 Go ; expérience MLflow distincte (`scania-risk48-age-ablation`),
aucun modèle enregistré ni promu, aucune sélection v1/v2 modifiée ; sorties dans un nouveau
dossier `artifacts/scania-age-ablation/` qui refuse l'écrasement. Exécution seulement après
accord explicite.

## 7. Résultats de la comparaison A/B (exécutée le 13/12/2026)

Exécution selon la section 6, règle d'interprétation corrigée et commitée **avant**
l'exécution (commit `492f236`). Script [`scania/age_ablation.py`](../scania/age_ablation.py),
durée 1 min 52 s, deux threads. Résultats : `artifacts/scania-age-ablation/summary.json`,
copie identique [`reports/scania-age-ablation.json`](../reports/scania-age-ablation.json),
journal `reports/scania-age-ablation.log`. Expérience MLflow `scania-risk48-age-ablation`
(11 runs : 10 ajustements + résumé), base MLflow sauvegardée avant exécution hors du dépôt.
Aucun modèle enregistré ni promu ; registre inchangé (`scania-risk48` v1,
`scania-risk48-v2` v1, aucun alias) ; données, modèles et sélections v1/v2 inchangés
(empreintes vérifiées). Docker n'a pas été démarré.

**Contrôle de reproduction** : A (graine 42) reproduit les prédictions de validation du
modèle v1 enregistré avec un écart maximal de **0** (tolérance 1e-9).

**Résultat principal (graine 42, 5 046 véhicules, 136 positifs)**

| | A (avec `age`, `history_count`) | B (sans) |
|---|---|---|
| AP | 0,0723 | 0,0745 |
| ROC AUC | 0,674 | 0,654 |
| Vrais positifs dans les top 1 / 5 / 10 / 20 % | 8 / 17 / 33 / 55 | 8 / 19 / 33 / 50 |
| Corrélation de Spearman score–`age` | 0,43 | 0,38 |
| AP en échantillon (pondérée, indicatif) | 0,677 | 0,698 |

ΔAP = AP(B) − AP(A) = **+0,0022**, IC 95 % **[−0,0199 ; +0,0239]** (1 000 tirages
appariés) → **non concluant**. Cette expérience ne montre ni que B est meilleur, ni que B est
équivalent à A, ni que B n'est pas moins bon : des écarts d'environ ±0,02 d'AP dans un sens
comme dans l'autre restent compatibles avec les données.

**Sensibilité aux graines (non décisionnelle)** : ΔAP ponctuel = +0,0048, −0,0086,
+0,0058, +0,0046 pour les graines 1 à 4 (signe variable).

| Graines 42, 1, 2, 3, 4 | AP moyenne (écart-type) | min – max | ROC AUC moyenne |
|---|---|---|---|
| A | 0,0642 (0,0076) | 0,0549 – 0,0723 | 0,664 |
| B | 0,0660 (0,0061) | 0,0597 – 0,0745 | 0,657 |

**Constats (prouvés sur ces exécutions)**

- La graine ne change, dans cette configuration, que le tirage interne de l'arrêt précoce
  (10 % des lignes retirées) : elle fait varier l'AP de A de 0,055 à 0,072, soit une
  amplitude **plus grande que l'écart A/B**. La graine 3 s'arrête à 84 itérations.
- L'AP 0,0723 du modèle v1 est la **plus élevée des cinq graines** de A. La graine 42 avait
  été fixée avant l'entraînement initial (pas de sélection sur la graine), mais ce chiffre
  est instable : réentraîné avec une autre graine, le même modèle donne en moyenne 0,064.
- **Sans les colonnes explicites, le score reste corrélé à l'âge** (Spearman 0,38 à 0,51
  pour B, contre 0,43 à 0,52 pour A) : l'information d'âge reste disponible implicitement,
  probablement via les compteurs cumulatifs (hypothèse).

**Lecture pour l'hypothèse du raccourci lié à l'âge** : **ouverte**. Le résultat est non
concluant, et retirer `age`/`history_count` ne retire pas la dépendance du score à l'âge :
cette expérience ne pouvait donc pas, à elle seule, tester l'hypothèse. Un test plus direct
passe par la construction des exemples (expérience séparée), ou par une neutralisation de
l'âge implicite, à définir.

**Limites** : une seule configuration de modèle ; 136 positifs ; validation officielle
utilisée à nouveau (risque de sur-ajustement des choix à cet ensemble) ; métriques par
classe sur 14 à 76 positifs ; l'AP en échantillon n'est pas une mesure de généralisation.

**Conséquences pour la suite (propositions, non exécutées)** : rapporter désormais les
performances sur plusieurs graines (moyenne et dispersion) plutôt qu'une seule ; traiter
l'arrêt précoce interne tiré par ligne dans une expérience séparée ; tester ensuite la
construction des exemples, un seul facteur à la fois.
