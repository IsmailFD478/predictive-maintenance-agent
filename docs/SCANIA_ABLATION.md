# SCANIA v2 — ablation par familles de caractéristiques (13 décembre 2026)

## Protocole (fixé avant les entraînements)

Commande : `python -m scania.ablation` (code `scania/ablation.py`, tests
`tests/test_scania_ablation.py`). Exécution Windows, 2 threads, environ 5 minutes.

- Données : `data/processed/scania-v2/fit.parquet` (4 977 véhicules, 15 849 exemples,
  544 positifs) et `validation.parquet` (validation officielle, 5 046 véhicules,
  136 positifs). **Ni `holdout.parquet` ni le test officiel ne sont lus** (vérifié par test).
- Même algorithme et mêmes paramètres pour toutes les variantes : `scania.v2.fit_pipeline`,
  HistGradientBoosting, 31 feuilles (candidat v2 retenu), 180 itérations, sans arrêt
  précoce, `random_state=42`, mêmes pondérations (chaque véhicule pèse 1).
  Seules les colonnes changent.
- Familles : `base` (âge, longueur d'historique, toujours présente), `level`
  (`loglast`, `logmean5`), `missing` (`missing5`), `rate` (`lograte`, `negative_delta`),
  `histogram` (`fraction`, `fraction_change`, `entropy`, `bin_index_mean`), `specs`.
- Variantes : complète ; retrait d'une famille (5) ; noyau `base+level+missing` ;
  noyau plus `rate`, `histogram` ou `specs`. Dix variantes au total, donc neuf
  comparaisons avec la variante complète.
- Mesures sur validation : average precision (AP), ROC AUC, et précision/rappel/TP/FP/FN
  pour les 5 % et 20 % de véhicules les plus à risque. **Ces budgets d'alerte sont des
  conventions d'analyse**, pas des seuils exigés par le professeur.
- Intervalles à 95 % : 1 000 rééchantillonnages appariés des véhicules de validation
  (graine 20261213) ; différence d'AP par rapport à la variante complète.
- Sorties : `artifacts/scania-ablation/` (`protocol.json`, `results.json`, `results.csv`,
  `validation_predictions.parquet`), suivi par DVC comme sortie de l'étape `ablation` de
  `pipelines/scania-v2/dvc.yaml` (enregistrée par `dvc commit` après l'exécution, sans
  relance) ; les fichiers eux-mêmes ne sont pas dans Git.
- **Suivi des expériences MLflow enrichi** : expérience distincte `scania-risk48-v2-ablation`,
  11 runs (10 variantes + 1 run de résumé portant `protocol.json` et `results.json`).
- **Registre des modèles MLflow inchangé** : aucun modèle sauvegardé, enregistré, aliasé
  ou promu ; `scania-risk48` v1 et `scania-risk48-v2` v1 restent les seules versions.
  Données, modèles et sélections v1/v2 inchangés (empreintes vérifiées avant/après).

## Résultats (validation officielle)

| Variante | Nb var. | AP | IC 95 % AP | ΔAP ponctuel | Moyenne Δ bootstrap | IC 95 % Δ | Top 5 % TP/FP | Top 20 % TP/FP (rappel) |
|---|---:|---:|---|---:|---:|---|---|---|
| complète | 741 | 0,05920 | 0,039–0,092 | — | — | — | 19/234 | 49/961 (36,0 %) |
| sans `level` | 531 | 0,05466 | 0,038–0,080 | −0,00454 | −0,00510 | −0,0268 ; +0,0152 | 18/235 | 42/968 (30,9 %) |
| sans `missing` | 636 | 0,05920 | identique | 0 | 0 | prédictions identiques | 19/234 | 49/961 (36,0 %) |
| sans `rate` | 531 | 0,05913 | 0,044–0,089 | −0,00007 | +0,00115 | −0,0183 ; +0,0195 | 21/232 | 50/960 (36,8 %) |
| sans `histogram` | 535 | 0,03984 | 0,031–0,054 | −0,01937 | −0,02003 | −0,0427 ; −0,0018 | 15/238 | 43/967 (31,6 %) |
| sans `specs` | 733 | 0,04647 | 0,035–0,070 | −0,01273 | −0,01213 | −0,0288 ; +0,0015 | 14/239 | 43/967 (31,6 %) |
| noyau | 317 | 0,03531 | 0,028–0,047 | −0,02390 | −0,02458 | −0,0527 ; −0,0049 | 8/245 | 38/972 (27,9 %) |
| noyau + `rate` | 527 | 0,04118 | 0,030–0,063 | −0,01803 | −0,01729 | −0,0428 ; +0,0074 | 11/242 | 33/977 (24,3 %) |
| noyau + `histogram` | 523 | 0,04427 | 0,035–0,062 | −0,01493 | −0,01524 | −0,0338 ; −0,0007 | 12/241 | 49/961 (36,0 %) |
| noyau + `specs` | 325 | 0,03702 | 0,029–0,052 | −0,02218 | −0,02239 | −0,0504 ; −0,0004 | 10/243 | 31/979 (22,8 %) |

**Lecture des deltas.** « ΔAP ponctuel » est la différence d'AP sur la validation complète.
Le champ `delta_vs_full` de `results.json` / `results.csv` est la **moyenne des différences
sur les 1 000 rééchantillonnages**, pas la différence ponctuelle ; les deux peuvent différer,
voire changer de signe quand l'écart est minime. Exemple : « sans `rate` » a une AP de
0,059131 contre 0,059202 (différence ponctuelle −0,00007), mais une moyenne bootstrap de
+0,00115 ; dans les deux cas l'écart est négligeable devant l'intervalle (−0,018 ; +0,019).

Taux de base : 2,7 % (AP d'un score aléatoire ≈ 0,027). ROC AUC entre 0,606 (noyau) et
0,670 (sans `rate`) ; 0,647 pour la variante complète. La variante complète reproduit
exactement l'AP du candidat v2 enregistré (0,0592).

## Interprétation (exploratoire)

Ces résultats sont **exploratoires** : neuf comparaisons sur une même validation de
136 positifs, intervalles non corrigés pour les comparaisons multiples. Recalculés à partir
des prédictions enregistrées (mêmes rééchantillonnages, sans nouvel entraînement) au niveau
de Bonferroni 0,05/9, **tous les intervalles incluent zéro** (sans histogrammes :
−0,053 ; +0,003 ; noyau : −0,062 ; +0,0005). Aucun effet n'est donc établi au sens
confirmatoire.

- **Histogrammes** : signal le plus net de cette comparaison. Leur retrait fait baisser l'AP
  de 0,019 (intervalle non corrigé excluant 0 de peu, 1,2 % des rééchantillonnages en faveur
  du retrait). À traiter comme une hypothèse à confirmer, pas comme un résultat acquis.
- **Spécifications** : apport **incertain**. Leur retrait fait baisser l'AP de 0,013, mais
  l'intervalle inclut zéro (−0,029 ; +0,0015).
- **Niveaux** : effet faible et incertain une fois histogrammes et spécifications présents.
- **Taux et remises à zéro (`rate`)** : aucun gain mesurable ; leur retrait donne une AP
  équivalente et une ROC AUC plus élevée. Candidat à simplification, à confirmer.
- **Valeurs manquantes (`missing5`)** : prédictions strictement identiques avec ou sans.
  Dans `fit.parquet`, au plus 2,8 % des exemples ont une valeur non nulle par colonne ;
  le modèle ne les utilise pas.
- Le noyau seul (0,035) est nettement inférieur au gradient boosting v1 (0,0723) alors
  qu'il en est proche par les familles. Les familles de caractéristiques n'expliquent donc
  pas à elles seules la baisse v1 → v2 ; hypothèses **non testées ici** : construction des
  exemples (4 repères aléatoires contre 8 réguliers, 544 contre 1 251 positifs),
  transformation log, pente remplacée par `lograte`, paramètres du modèle.

## Limites

- Toutes les AP restent faibles (environ 1,3 à 2,2 fois le taux de base) ; aucune
  variante n'est utilisable pour piloter une maintenance.
- Une seule validation (136 positifs) : intervalles larges ; neuf comparaisons sans
  correction pour comparaisons multiples. Les intervalles ne reflètent que l'échantillonnage
  des véhicules de validation, pas la variabilité de l'apprentissage (modèle déterministe).
- Chaque comparaison sur validation l'utilise davantage pour la sélection : toute variante
  retenue devra être confirmée une seule fois sur `holdout.parquet`, après verrouillage.
- Le pic mémoire n'a pas été mesuré de façon fiable (la mesure PowerShell a échoué) ;
  l'exécution a abouti sur la machine de 8 Go.
- Les résultats ont été enregistrés dans DVC par `dvc commit` après une exécution directe :
  cela trace les fichiers produits, sans prouver qu'une ré-exécution les reproduirait.
  Une ré-exécution ajouterait de nouveaux runs MLflow ; le suivi MLflow reste un état externe.
