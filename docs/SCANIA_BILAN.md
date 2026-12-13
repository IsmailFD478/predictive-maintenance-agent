# SCANIA Component X : bilan scientifique (13/12/2026)

**Statut** : C1 et son seuil figé (0,657407128264385) constituent une **version expérimentale
RESEARCH_ONLY**. Ils ne sont retouchés sur aucun résultat du holdout. Le modèle V1 reste le
modèle de démonstration déployé jusqu'à la décision d'intégration
([`SCANIA_PLAN_INTEGRATION.md`](SCANIA_PLAN_INTEGRATION.md)).

## 1. Question et données

- **Tâche** : estimer, à un instant de relevé, si le composant X d'un véhicule sera réparé
  dans les 48 pas de temps anonymisés suivants (`target48`). Un véhicule non réparé pendant le
  suivi est négatif s'il reste au moins 48 pas de suivi ; sinon, sa cible est indéterminable
  et l'instant est exclu.
- **Données** : SCANIA Component X (DOI 10.5878/jvb5-d390), 9 CSV officiels conservés
  intacts et vérifiés par SHA-256 à chaque étape. Le groupe entraîne ses propres modèles
  scikit-learn, sans modèle préentraîné ni LLM.
- **Unités** : les pas de temps sont anonymisés ; ils ne sont pas des heures.

## 2. Chronologie des résultats

| Étape | Données d'évaluation | Résultat principal | Document |
|---|---|---|---|
| V1 (gradient boosting, 5 000 véhicules) | validation officielle | AP 0,072 ; rappel 5 % au seuil 0,93 ; promotion refusée | [`SCANIA_RESULTATS_INITIAL.md`](SCANIA_RESULTATS_INITIAL.md) |
| V1 | test officiel (**consulté**) | AP 0,055 | idem |
| V2 (caractéristiques différentes) | validation officielle | AP 0,059 : pas mieux que V1 | [`README_SCANIA_V2.md`](../README_SCANIA_V2.md) |
| Ablation par familles | validation officielle | exploratoire, AP 1,3 à 2,2 fois le taux de base | [`SCANIA_ABLATION.md`](SCANIA_ABLATION.md) |
| Arrêt précoce (C0 vs C1) | développement hors pli | Δ AP +0,0007, non concluant ; C1 déterministe | [`SCANIA_PROTOCOLE_ARRET_PRECOCE.md`](SCANIA_PROTOCOLE_ARRET_PRECOCE.md) |
| Instants d'apprentissage (L0 vs L1) | développement, 5 000 véhicules | Δ AP −0,015, non concluant ; L0 conservé | [`SCANIA_PROTOCOLE_CONSTRUCTION.md`](SCANIA_PROTOCOLE_CONSTRUCTION.md) |
| Comparaison consolidée LR / C1 / R | développement hors pli, 19 839 véhicules | AP 0,109 / **0,152** / 0,144 ; R − C1 non concluant ; C1 − LR > 0 (IC 97,5 % [+0,022 ; +0,068]) | [`SCANIA_PROTOCOLE_CONSOLIDE.md`](SCANIA_PROTOCOLE_CONSOLIDE.md) |
| Analyse de finalisation | développement hors pli | seuil au budget de 10 % ; scores non calibrés | [`SCANIA_FINALISATION.md`](SCANIA_FINALISATION.md) |
| **Évaluation finale unique de C1** | **holdout réservé, 3 710 véhicules** | **AP 0,129 (IC 95 % [0,094 ; 0,189])** | [`SCANIA_GEL_EVALUATION_FINALE.md`](SCANIA_GEL_EVALUATION_FINALE.md) |

Les AP de la validation officielle (étiquettes SCANIA, dernier relevé) et celles du
développement et du holdout (notre cible, un instant évaluable tiré par véhicule) ne portent
pas sur la même population : **elles ne sont pas comparables entre elles**.

## 3. Résultat final (holdout réservé, évalué une seule fois)

Candidat C1 entraîné une fois sur 122 127 exemples de 19 839 véhicules de développement.
Modèle SHA-256 `75fa3c55…a2a44e9243`.

- **Population** : 3 710 véhicules réservés, aucune exclusion, 108 positifs (2,91 %).
- **Classement** : AP 0,129, IC à 95 % [0,094 ; 0,189], soit environ 4,4 fois le taux de positifs
  (0,029) ; ROC AUC 0,826.
- **Au seuil figé** : 403 alertes (10,86 % des véhicules) ; précision 0,109 ; rappel 0,407.

| | Positif réel | Négatif réel |
|---|---|---|
| Alerte | 44 | 359 |
| Pas d'alerte | 64 | 3 243 |

- **Rappel par fenêtre avant la réparation** : 0,40 (48–24 pas, 19/47) ; 0,30 (24–12, 8/27) ;
  0,50 (12–6, 8/16) ; 0,50 (6–0, 9/18).
- **Scores** : score moyen 0,253 pour un taux observé de 0,029. Ce sont des scores de risque,
  pas des probabilités.

## 4. Ce qui est établi, ce qui reste une hypothèse

**Établi (dans les limites de la section 5)** :

- C1 classe les véhicules du holdout nettement mieux qu'au hasard (IC de l'AP entièrement
  au-dessus du taux de positifs).
- Sur le développement, le gradient boosting C1 fait mieux que la régression logistique
  (comparaison corrigée pour deux tests).
- C1 est déterministe (graine sans effet, vérifié).
- Au seuil figé, environ 1 alerte sur 9 correspond à une réparation dans les 48 pas, et
  environ 4 réparations sur 10 sont signalées.

**Non établi** :

- Aucune supériorité de R sur C1, ni de L1 sur L0, ni de l'arrêt précoce : résultats non
  concluants, qui ne prouvent pas non plus l'équivalence.
- L'écart entre le développement (AP 0,152) et le holdout (0,129) n'a pas été testé ; aucune
  conclusion n'en est tirée.

**Hypothèses** (non testées) :

- Une part du signal est liée à l'âge du véhicule (corrélation score–âge 0,81 en
  développement ; faux positifs plus âgés).
- Beaucoup de fausses alertes sont « trop précoces » (véhicules réparés 48 à 96 pas plus
  tard).

## 5. Limites

- **Précision statistique** : 108 positifs dans le holdout ; intervalle large ; métriques par
  fenêtre et par âge descriptives.
- **Population** : un instant évaluable par véhicule, tiré une fois. Les résultats ne
  décrivent pas directement une surveillance à chaque relevé, ni le taux d'alertes d'un parc
  réel.
- **Cible** : la nôtre, dérivée du suivi du train officiel ; instants indéterminables exclus.
- **Seuil** : 10 % d'alertes est une convention de démonstration, ni une exigence du
  professeur ni une capacité métier validée. Le coût relatif des fausses alertes et des pannes
  manquées est inconnu. La proportion d'alertes sur de nouvelles données n'est pas garantie
  (10,86 % sur le holdout).
- **Performance absolue** : environ 59 % des réparations du holdout ne sont pas signalées au
  seuil figé. Le modèle peut aider à prioriser des inspections, sans pouvoir décider seul.
- **Réutilisation des données** : la validation officielle, le test officiel (V1) et
  maintenant le holdout ont été consultés. Aucune de ces données ne peut plus fournir
  d'estimation indépendante d'un modèle qui serait choisi ou réglé à partir d'elles.
- **Calibration** : non faite. La pondération des classes peut contribuer à la surestimation
  des scores, sans que sa responsabilité exclusive soit démontrée.

## 6. Conséquences pour l'application

- Afficher un **« score de risque »**, le seuil, la décision « inspection proposée » soumise
  à **validation humaine**, et les limites ci-dessus.
- Ne jamais présenter le score comme une probabilité de panne, ni comme une durée de vie
  restante.
- Démonstrations et tests sur des véhicules de développement uniquement ; le holdout n'est
  plus utilisé pour régler le système.
