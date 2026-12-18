# Qualité des données SCANIA Component X V2

**Asmaa EL RHERARI · 17 décembre 2026 · Développement uniquement**

Sur 99 325 485 cellules de mesure, 293 746 sont manquantes (0,296 %).
Cette moyenne masque une concentration sur les histogrammes 459 et 291
(226 031 cellules, 76,95 % des absences) et un véhicule dont 26,84 % des cellules
manquent. Aucun relevé source n'a été corrigé, complété ou retiré de l'audit.

## Population et méthode

Le [manifeste consolidé](../reports/scania-consolidated-manifest.json), le
[protocole](SCANIA_PROTOCOLE_CONSOLIDE.md) et `data/processed/scania-dev-consolidated/quality.json`
donnent la population de référence. La liste positive `folds.csv` de cette préparation,
vérifiée par SHA-256 avant lecture, contient 19 840 identifiants autorisés sur les
23 550 du train. Les 3 710 réservés sont hors périmètre. Le script filtre par premier
champ avant de décoder les mesures ou le suivi de chaque ligne de
`train_operational_readouts.csv` et `train_tte.csv`. Aucune validation officielle,
aucun test officiel ni fichier de holdout n'intervient.

Le contrôle retrouve 945 957 relevés, tous les véhicules et 105 colonnes de mesure.
Le dénominateur exclut identifiant, pas de temps, spécifications et cible.
Reproduction sur le poste disposant déjà de la préparation figée avec
`uv run --frozen python scripts/scania_quality_windows.py`. Ne pas reconstruire
la préparation sur un poste qui ne l'a pas. Le [JSON agrégé](../reports/scania-windows-quality.json)
contient les 105 décomptes, les quantiles et les dénominateurs par compteur.

## Valeurs absentes

Un champ vide, NA ou NaN numérique est compté manquant. Un zéro est une valeur.
Pour chaque famille, le taux est le nombre de cellules absentes divisé par
945 957 × nombre de colonnes. Une classe d'histogramme est une colonne.

| Famille | Colonnes | Cellules absentes | Taux |
|---|---:|---:|---:|
| 171 | 1 | 0 | 0,0000 % |
| 666 | 1 | 33 | 0,0035 % |
| 427 | 1 | 5283 | 0,5585 % |
| 837 | 1 | 31 | 0,0033 % |
| 309 | 1 | 29 | 0,0031 % |
| 835 | 1 | 34 | 0,0036 % |
| 370 | 1 | 5278 | 0,5580 % |
| 100 | 1 | 5279 | 0,5581 % |
| 167 | 10 | 24000 | 0,2537 % |
| 272 | 10 | 4530 | 0,0479 % |
| 291 | 11 | 89551 | 0,8606 % |
| 158 | 10 | 5290 | 0,0559 % |
| 459 | 20 | 136480 | 0,7214 % |
| 397 | 36 | 17928 | 0,0526 % |

- 18 649 / 945 957 relevés ont au moins une absence (1,97 %).
- 5 826 / 19 840 véhicules sont concernés (29,36 %). Deux ont au moins une
  colonne entièrement absente sur leur historique.
- Pour chaque véhicule, diviser ses absences par 105 × ses relevés. Chaque véhicule
  pèse ensuite une fois. Minimum, Q1 et médiane sont nuls. Q3 vaut 0,0893 %,
  p95 1,4286 %, maximum 26,84 %. Quantiles par interpolation linéaire.

## Chronologie et compteurs

Aucun surplus de ligne identique et aucune répétition de la clé (véhicule, pas).
Aucun recul du temps dans l'ordre source. Les 926 117 écarts consécutifs internes
aux véhicules ont un minimum de 0,2 pas, Q1 de 1,6, médiane de 4,4, Q3 de 6,2,
p95 de 12,2 et maximum de 387,8. Les 19 840 véhicules ont au moins deux écarts
et tous ont au moins deux valeurs d'écart distinctes après arrondi à neuf décimales.
Cette irrégularité observée ne démontre ni perte réseau ni défaut d'horloge.

La [documentation des auteurs, p. 3](https://doris.snd.se/api/file/2024-34/1/documentation?filePath=Scania_component_X_PdM.pdf#page=3)
identifie huit compteurs numériques cumulatifs. Les 97 classes des histogrammes
167, 272, 291, 158, 459 et 397 sont exclues du contrôle de décroissance.
Comparer deux valeurs finies immédiatement consécutives du même compteur et du même
véhicule, à pas strictement croissant, sans franchir une absence.

| Compteur | Paires comparables | Baisses |
|---|---:|---:|
| 171_0 | 926 117 | 7 |
| 666_0 | 926 052 | 0 |
| 427_0 | 918 944 | 0 |
| 837_0 | 926 056 | 0 |
| 309_0 | 926 061 | 0 |
| 835_0 | 926 051 | 0 |
| 370_0 | 918 953 | 0 |
| 100_0 | 918 951 | 0 |

Sept baisses sur 7 387 185 comparaisons concernent sept véhicules distincts.
Une remise à zéro ou une rupture de mesure serait possible. L'anonymisation
empêche d'attribuer une cause, une pièce, une unité ou une dérive de calibration.

## Suivi à 48 pas

Pour chaque relevé, appliquer la règle de [target48](../scania/data.py).
Si une réparation est observée, le relevé est positif lorsque la distance à la
réparation est ≤ 48, négatif au-delà. Sans réparation, il est négatif si le suivi
restant est ≥ 48. En deçà, la cible est indéterminée.

**170 701 / 945 957 instants (18,05 %) sont censurés** pour cette cible.
17 670 véhicules ont au moins un tel instant. Un seul n'a aucun instant évaluable.
Les 775 256 instants documentés ne sont pas des exemples indépendants.
Le protocole consolidé retient un instant par véhicule évaluable, soit 19 839
instants et 531 positifs d'après le rapport antérieur. Aucun nouveau score prédictif
n'a été évalué ici. Les pas anonymisés ne mesurent pas des heures.
