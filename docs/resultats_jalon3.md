# Jalon 3 — Détection d'anomalies : résultats

Évaluation sur **20 graines** (jeux de données synthétiques indépendants, 60 jours × 6 machines),
même chaîne qu'en production : ingestion → prétraitement → indicateurs → profil sain → détecteur
→ logique d'alerte. Reproduire : `make anomaly-eval SEEDS=20` ; notebook : `make eda-anomaly`.

## Protocole

- **Découpage par machine** : jours 0–14 apprentissage du profil sain, 14–21 calibration des
  seuils, 21–60 test. Aucune dérive ne commence avant le jour 25 dans les scénarios.
- **Indicateurs** : fenêtres d'1 h (pas de 10 min) en régime établi ; moyennes et écarts-types
  des 6 mesures, crête, facteur de crête, kurtosis, skewness, rapport HF / 1×.
- **Profil sain** : résidus de contexte (niveaux expliqués par la charge et l'heure), puis scores
  z robustes (médiane, MAD).
- **Vérité** : fenêtre « dégradée » si l'indice de santé moyen h ≥ 0,05 (« franchement
  dégradée » si h ≥ 0,2), « saine » si h = 0.

## Comparaison (moyenne ± écart-type sur 20 graines)

| Détecteur | Lissage | Détection (h≥0,05) | Détection (h≥0,2) | Délai médian (j) | Fausses alertes / machine / mois | Alertes sur défaut capteur | dont COMP-02 figé | F1 (h≥0,05) | F1 (h≥0,2) |
|---|---|---|---|---|---|---|---|---|---|
| autoencodeur | cusum | 100% ± 0% | 100% ± 0% | 17.3 ± 2.5 | 2.27 ± 1.09 | 644.8 ± 627.6 | 179.8 ± 297.8 | 0.67 ± 0.13 | 0.41 ± 0.18 |
| autoencodeur | ewma | 100% ± 0% | 100% ± 0% | 16.3 ± 2.1 | 0.20 ± 0.34 | 31.1 ± 98.4 | 25.2 ± 78.6 | 0.89 ± 0.16 | 0.79 ± 0.30 |
| autoencodeur | aucun | 99% ± 6% | 98% ± 7% | 16.4 ± 2.4 | 1.06 ± 1.92 | 37.4 ± 84.4 | 34.6 ± 84.3 | 0.88 ± 0.15 | 0.77 ± 0.29 |
| Isolation Forest | cusum | 100% ± 0% | 100% ± 0% | 17.0 ± 2.6 | 1.31 ± 0.70 | 149.4 ± 202.8 | 38.4 ± 82.0 | 0.84 ± 0.16 | 0.68 ± 0.28 |
| Isolation Forest | ewma | 84% ± 15% | 87% ± 18% | 15.7 ± 4.4 | 0.06 ± 0.10 | 11.0 ± 48.3 | 10.8 ± 48.3 | 0.80 ± 0.13 | 0.79 ± 0.24 |
| Isolation Forest | aucun | 75% ± 18% | 75% ± 22% | 17.2 ± 8.0 | 0.05 ± 0.10 | 1.4 ± 4.2 | 0.7 ± 2.9 | 0.67 ± 0.21 | 0.70 ± 0.25 |
| score z | cusum | 100% ± 0% | 100% ± 0% | 17.7 ± 2.7 | 1.54 ± 0.73 | 1800.9 ± 1422.9 | 596.1 ± 835.2 | 0.54 ± 0.10 | 0.28 ± 0.12 |
| **score z** | **ewma** | **94% ± 11%** | **100% ± 0%** | **15.4 ± 2.2** | **0.03 ± 0.06** | **0.2 ± 0.9** | **0.0 ± 0.0** | **0.93 ± 0.06** | **0.93 ± 0.16** |
| score z | aucun | 91% ± 12% | 97% ± 9% | 15.2 ± 2.2 | 0.10 ± 0.16 | 10.8 ± 37.6 | 9.1 ± 37.7 | 0.92 ± 0.06 | 0.93 ± 0.15 |

## Configuration retenue : score z robuste + EWMA

Règle de choix (priorités d'exploitation, dans l'ordre) : détecter toutes les machines
franchement dégradées ; aucune alerte « machine » sur le capteur défaillant ; le moins de
fausses alertes ; puis détection précoce, F1, délai.

| Objectif | Résultat |
|---|---|
| 100 % des machines franchement dégradées (h ≥ 0,2) détectées | ✅ 100 % |
| 100 % des dégradations naissantes (h ≥ 0,05) détectées | ❌ 94 % — les cas manqués sont surtout des surchauffes de MOTOR-01 encore naissantes à la fin de l'historique, détectées dès que h atteint 0,2 |
| Délai d'anticipation médian ≥ 3 jours | ✅ 15,4 jours |
| Moins d'une fausse alerte par machine et par mois | ✅ 0,03 |
| Aucune alerte « machine » sur le capteur figé (COMP-02) | ✅ 0 |
| F1 ≥ 0,8 (fenêtres franchement dégradées) | ✅ 0,93 |

Sur la base de démonstration (graine 2026) : aucune fausse alerte machine, les 4 machines en
dégradation détectées 1 à 4 jours après le début de dérive (12 à 49 jours avant la panne), et
les principaux contributeurs correspondent au mode : haute fréquence → roulement (PUMP-01),
température → surchauffe (MOTOR-01), 1× → balourd (MOTOR-02).

## Ce que la mise au point a appris

1. **Démarrage à froid du lissage** : une EWMA qui repart de zéro sur une fenêtre de début de
   matinée garde une valeur haute pendant des heures. Le lissage tourne en continu, de la
   calibration au test, comme en production.
2. **Correction de dérive partielle** : ne corriger la dérive de calibration qu'au-delà du seuil
   d'alerte laissait un reste qui déclenchait des alertes machine. La correction s'applique dès
   qu'elle dépasse le bruit ; le signalement reste au seuil.
3. **Écrêtage avant lissage** : 10 graines ne suffisaient pas — la graine de démonstration avait
   une semaine de calibration calme, donc un seuil bas que les fenêtres de fin de chauffe
   franchissaient (2,2 fausses alertes / mois). Plafonner le score à 2 × le seuil avant l'EWMA
   supprime ces alertes sans retarder une dégradation durable. D'où l'évaluation sur 20 graines.
4. **Essais écartés, mesures à l'appui** : chauffe de 2 h, écart-type sur différences, variable
   de contexte de chauffe, masquage des capteurs en correction de dérive — tous ont dégradé
   soit les fausses alertes, soit la détection.

## Limites

- **Isolation Forest** : une anomalie portée par un seul indicateur parmi 18 est mal isolée
  (la plupart des arbres ne coupent jamais sur cet indicateur).
- **Autoencodeur** : détecte tout, mais avec 7 fois plus de fausses alertes que le score z et
  des alertes pendant les défauts capteur. Avec 14 jours sains (~900 fenêtres qui se
  chevauchent), son profil est trop serré ; il gagnerait à plusieurs semaines de données saines.
- **CUSUM** : excellent délai, mais il cumule sans oublier : alertes en série dès qu'un capteur
  est en défaut.
- **Latence capteur → alerte** : non mesurée de bout en bout sur flux réel (l'historique de
  démonstration est rejoué). Bornes mesurées par composant : ingestion < 1 s (lots d'1 s),
  passage du scorer 1,5 s pour 6 machines ; avec un passage toutes les 5 min et des fenêtres au
  pas de 10 min, une nouvelle mesure est prise en compte en **15 min au pire (≈ 8 min en
  moyenne)**. Une alerte demande en plus plusieurs fenêtres anormales (persistance).
- Données synthétiques : la séparation dégradation / défaut capteur s'appuie sur les mêmes
  hypothèses physiques que le générateur ; à valider sur données réelles.
