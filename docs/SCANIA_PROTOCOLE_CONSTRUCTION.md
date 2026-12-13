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
ensemble d'évaluation diffère aussi de la validation officielle : les relevés censurés
proches de la fin d'étude y sont exclus (la validation officielle les compte en classe 0),
et sa répartition des positifs suit un tirage uniforme, dont le diagnostic a montré qu'il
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
- 5 000 véhicules seulement, environ 100 positifs attendus par pli d'évaluation : précision
  limitée.
- L1 change à la fois la position des instants et la présence systématique du dernier
  relevé ; ces deux aspects ne sont pas séparés.
- La population d'évaluation diffère de la validation officielle (section 5) ; aucune
  conclusion sur la validation officielle n'est tirée de cette expérience.
- Une seule famille de modèles et un seul jeu de caractéristiques (v1).
