# SCANIA — protocole : sélection des instants d'observation pour l'apprentissage

Rédigé le 13/12/2026, **avant toute exécution** (aucune préparation ni aucun entraînement
lancés). Suite de [SCANIA_DIAGNOSTIC.md](SCANIA_DIAGNOSTIC.md) (section 3) et de
[SCANIA_PROTOCOLE_ARRET_PRECOCE.md](SCANIA_PROTOCOLE_ARRET_PRECOCE.md) (section 8).

**Question** : la règle qui choisit les instants d'observation des véhicules d'apprentissage
change-t-elle le classement des risques, évalué sur des exemples identiques et fixés à
l'avance ? **Un seul facteur varie** : cette règle de sélection.

## 1. Ce qui reste identique

| Élément | Valeur |
|---|---|
| Véhicules | les 5 000 véhicules v1 (train officiel, 0 véhicule du holdout réservé, contrôle refait à l'exécution) |
| Plis | les 5 plis par véhicule de `reports/scania-dev-folds-v1.csv` (1 000 véhicules chacun) |
| Caractéristiques | `scania.data.features` (422 colonnes v1), calculées sur l'historique **strictement limité** à l'instant observé (`h.iloc[: pos + 1]`) |
| Cible et censure | `scania.data.target48` : réparé → 1 si la réparation survient dans les 48 pas, sinon 0 ; non réparé → 0 si au moins 48 pas de suivi restent, sinon **exclu** |
| Poids | 1 / (nombre d'instants retenus du véhicule) : chaque véhicule compte 1 |
| Modèle | **C1** : imputation + gradient boosting v1, `early_stopping=False`, 100 itérations ; déterministe, la graine du modèle n'a pas d'effet (vérifié) |

C1 est la **référence expérimentale** retenue pour sa stabilité. Le modèle v1 déployé
(`scania-risk48` v1) n'est ni remplacé ni modifié.

## 2. Ce qui varie : sélection des instants d'apprentissage

| Règle | Instants retenus par véhicule d'apprentissage |
|---|---|
| **L0** (v1 actuelle) | au plus 8 instants **régulièrement espacés** sur l'historique, le premier et le **dernier** relevé inclus (`np.linspace`, règle de `scania/data.py`) |
| **L1** | au plus 8 instants **tirés uniformément** sans remise parmi tous les relevés du véhicule, sans forcer le dernier |

Dans les deux règles, la sélection a lieu **avant** l'exclusion par censure, comme en v1 ;
le plafond de 8 instants est le même. Graines de tirage de L1, fixées : **1, 2, 3**. Tirage
reproductible par véhicule (`default_rng([graine, vehicle_id])`).

**Contrôle préalable** : L0 reconstruit doit être **identique** à
`data/processed/scania/train.parquet` (mêmes lignes, valeurs égales, NaN aux mêmes places).
En cas d'écart, l'expérience s'arrête et l'écart est expliqué avant toute comparaison.

## 3. Exemples d'évaluation (fixés avant tout apprentissage)

- **Un instant par véhicule**, tiré uniformément parmi les relevés dont la cible est
  **évaluable** (non exclue par la censure), graine **20261218**. Un véhicule sans instant
  évaluable est écarté (effectif rapporté).
- Cible : `target48`, la même règle que pour l'apprentissage. **Aucune étiquette de la
  validation officielle n'est lue ni utilisée**, ni pour construire, ni pour pondérer.
- L'ensemble est construit et enregistré (fichier et SHA-256) **avant** le premier
  ajustement ; L0 et L1 sont évalués sur ces **mêmes** exemples.
- Évaluation **hors pli** : l'exemple d'évaluation d'un véhicule du pli f est prédit par un
  modèle appris sur les quatre autres plis uniquement. Aucun instant d'un véhicule évalué
  ne sert à l'apprentissage du modèle qui l'évalue.

## 4. Métriques, règle et budget (fixés à l'avance)

- **Principale** : AP sur les exemples d'évaluation (une ligne par véhicule, non pondérée).
- **Secondaires** : ROC AUC ; précision et rappel au top 1, 5, 10 et 20 % ; ROC AUC des
  positifs par fenêtre d'écart à la réparation (48–24, 24–12, 12–6, 6–0 pas, calculée
  depuis `train_tte.csv`) contre les négatifs ; corrélation de Spearman score–âge ;
  effectifs et taux de positifs de chaque ensemble d'apprentissage et d'évaluation.
- **Règle** : Δ = moyenne sur les graines L1 de [AP(L1, s) − AP(L0)]. IC 95 % par bootstrap
  des véhicules (1 000 tirages, graine **20261219**, même tirage pour toutes les graines).
  IC entièrement > 0 : L1 meilleur ; entièrement < 0 : L1 moins bon ; sinon **non
  concluant** (ni équivalence ni non-infériorité). La variabilité entre graines L1 est
  rapportée à part, à titre descriptif ; les graines partagent les mêmes véhicules et ne
  sont pas des observations indépendantes. Tous les résultats sont rapportés, sans choisir
  de graine.
- **Budget** : 20 ajustements (L0 : 5 plis ; L1 : 3 graines × 5 plis), deux threads.
  Caractéristiques calculées une seule fois pour l'union des instants nécessaires
  (au plus 8 × 4 + 1 = 33 par véhicule, en pratique moins). **Durée et mémoire non
  mesurées** ; elles seront mesurées et rapportées. Arrêt prévu si la mémoire approche 6 Go.
- **Aucun contrôle sur la validation officielle** à cette étape.

## 5. Comparabilité des chiffres

Les AP ne sont comparables que sur une même population construite de la même façon :

| Population | Unités | Positifs | Taux |
|---|---|---|---|
| Exemples hors pli de l'expérience précédente (construction v1, AP ≈ 0,18) | 30 821 exemples de 5 000 véhicules (jusqu'à 8 par véhicule, pondérés) | 1 251 | 4,06 % brut ; 3,14 % pondéré |
| Validation officielle (AP ≈ 0,07) | 5 046 véhicules, un dernier relevé tiré par SCANIA | 136 | 2,70 % |
| Exemples d'évaluation de ce protocole | ≤ 5 000 véhicules, un instant évaluable chacun | à rapporter | à rapporter |

Une AP dépend du taux de positifs et de la répartition des cas (distance à la panne, âge).
L'écart 0,18 / 0,07 n'est donc **pas** une mesure directe de dégradation. Le nouvel
ensemble d'évaluation diffère aussi de la validation officielle : les relevés dont la cible
est indéterminable à partir de notre suivi d'entraînement (non réparés, moins de 48 pas de
suivi restant) y sont exclus, alors que chaque véhicule de validation officielle porte une
étiquette connue de SCANIA (correction du 13/12/2026 : la version précédente affirmait sans
source que la validation « compte ces cas en classe 0 », voir
[SCANIA_DIAGNOSTIC.md](SCANIA_DIAGNOSTIC.md), section 1). Sa répartition des positifs suit un tirage uniforme, dont le diagnostic a montré qu'il
ne reproduit pas celle de la validation officielle. Les résultats valent pour cette
population de développement.

## 6. Fichiers lus et créés

**Lus (lecture seule)** : `data/raw/scania/train_operational_readouts.csv` (par blocs,
filtré sur les 5 000 véhicules) ; `data/raw/scania/train_tte.csv` ;
`data/processed/scania-v2/protocol.json` (liste d'IDs réservés, holdout non lu) ;
`reports/scania-dev-folds-v1.csv` ; `data/processed/scania/train.parquet` (contrôle de L0).
**Jamais lus** : validation officielle, test officiel, holdout.

**Créés**, uniquement dans de **nouveaux dossiers** qui refusent l'écrasement :
- `data/processed/scania-construction/` : instants retenus par règle et par graine, exemples
  d'évaluation, caractéristiques calculées, `manifest.json` (règles, graines, SHA-256 de
  chaque fichier et des sources) et `quality.json` (effectifs, exclusions, taux) ;
- `artifacts/scania-construction/` : résultats et prédictions hors pli ;
- copies des résumés dans `reports/` ; expérience MLflow `scania-risk48-construction`
  (base sauvegardée avant exécution ; registre non modifié ; aucun modèle enregistré).

**Non modifiés** : `data/raw/`, `data/processed/scania/`, `data/processed/scania-v2/`, les
modèles et sélections v1/v2, l'API, Docker.

## 7. Limites

- Un seul ensemble d'évaluation (un tirage) et un seul découpage en plis.
- 5 000 véhicules seulement, une observation chacun : **156 positifs** au total, de 25 à 43
  par pli (mesuré, section 8 ; l'estimation initiale d'environ 100 par pli était fausse, elle
  confondait véhicules ayant un exemple positif et exemples d'évaluation positifs) :
  précision faible.
- L1 change à la fois la position des instants et la présence systématique du dernier
  relevé ; ces deux aspects ne sont pas séparés.
- La population d'évaluation diffère de la validation officielle (section 5) ; aucune
  conclusion sur la validation officielle n'est tirée de cette expérience.
- Une seule famille de modèles et un seul jeu de caractéristiques (v1).

## 8. Préparation et contrôles préalables (exécutés le 13/12/2026, aucun ajustement)

Commande : `python -m scania.construction` ([`scania/construction.py`](../scania/construction.py)).
Mesuré : 195 s, pic de mémoire 1 707 Mo. Sorties dans `data/processed/scania-construction/`
(non versionnées, ignorées par Git) ; copies des résumés :
[`reports/scania-construction-quality.json`](../reports/scania-construction-quality.json),
[`reports/scania-construction-manifest.json`](../reports/scania-construction-manifest.json),
[`reports/scania-construction-l0_check.json`](../reports/scania-construction-l0_check.json),
journal `reports/scania-construction-preparation.log`.

**Précision de mise en œuvre** : le tirage de l'instant d'évaluation utilise, comme L1, un
générateur par véhicule `default_rng([20261218, vehicle_id])` ; le tirage d'un véhicule ne
dépend donc pas des autres.

**Contrôles**

| Contrôle | Résultat |
|---|---|
| 9 CSV officiels, SHA-256 contre le manifeste de référence, avant et après | 9/9 et 9/9 |
| Fichiers existants (données préparées, modèles, sélections ; 33 empreintes) | inchangés |
| L0 reconstruit contre `data/processed/scania/train.parquet` | **identique** : 30 821 lignes, mêmes colonnes dans le même ordre, 0 valeur différente, 0 NaN déplacé |
| Historiques limités à l'instant (pour les 92 695 lignes de caractéristiques : `age` = instant et `history_count` = position + 1) | vérifié |
| Plis : un pli par véhicule, identique pour toutes les variantes et l'évaluation | vérifié (5 000 véhicules, 5 plis de 1 000) |
| Véhicule évalué présent dans l'apprentissage de son propre modèle (toutes variantes, tous plis) | 0 |
| Véhicules hors train officiel ou dans le holdout réservé | 0 |

**Exemples d'évaluation figés avant tout ajustement** : `evaluation.parquet`, SHA-256
`5eda4be4f4e8fb495e5a20e738cb880027483fb53c957eca860ea11ebb1db190`.

| | Véhicules | Positifs | Taux |
|---|---|---|---|
| Total | 5 000 (0 exclu : chaque véhicule a au moins un instant évaluable) | 156 | 3,12 % |
| Pli 0 / 1 / 2 / 3 / 4 | 1 000 chacun | 25 / 33 / 28 / 27 / 43 | 2,5 / 3,3 / 2,8 / 2,7 / 4,3 % |

Positifs par écart à la réparation : 48–24 pas : 52 ; 24–12 : 43 ; 12–6 : 25 ; 6–0 : 36.
34 instants d'évaluation sont le dernier relevé du véhicule ; âge médian 83,5 pas.

**Ensembles d'apprentissage (toutes les observations, avant découpage en plis)**

| Règle | Exemples | Véhicules | Positifs (taux brut ; pondéré) | Véhicules avec positif | Instants censurés exclus | Véhicules dont le dernier relevé est retenu | Positifs 48–24 / 24–12 / 12–6 / 6–0 |
|---|---|---|---|---|---|---|---|
| L0 | 30 821 | 5 000 | 1 251 (4,06 % ; 3,14 %) | 513 | 8 969 | 575 | 529 / 180 / 62 / 480 |
| L1, graine 1 | 31 434 | 4 999 | 1 190 (3,79 % ; 2,98 %) | 455 | 8 356 | 157 | 596 / 280 / 138 / 176 |
| L1, graine 2 | 31 507 | 4 997 | 1 221 (3,88 % ; 3,06 %) | 461 | 8 283 | 151 | 570 / 301 / 147 / 203 |
| L1, graine 3 | 31 367 | 4 999 | 1 232 (3,93 % ; 3,09 %) | 466 | 8 423 | 153 | 591 / 282 / 162 / 197 |

Constats (prouvés, descriptifs) : L1 retient le dernier relevé environ 4 fois moins souvent
que L0 ; il a moins de positifs très proches de la réparation (6–0 pas) et plus aux distances
intermédiaires ; 1 à 3 véhicules n'ont aucun instant d'apprentissage retenu sous L1 (tous
censurés) ; le nombre de véhicules ayant au moins un positif baisse de 47 à 58 (513 sous L0, 455 à 466 sous L1).

**Comparabilité** : l'ensemble d'évaluation a un taux de positifs de 3,12 %, contre 3,14 %
(pondéré) pour les exemples hors pli de l'expérience précédente et 2,70 % pour la validation
officielle ; ses positifs se répartissent 33 / 28 / 16 / 23 % sur les quatre fenêtres, contre
12 / 10 / 22 / 56 % en validation officielle (diagnostic). Les AP de ces trois populations ne
sont pas directement comparables.
