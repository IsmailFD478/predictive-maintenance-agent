# Modifications apportées au rapport

- Version à remettre : `docs/rapport_premium/Rapport_SCANIA_FINAL_PREMIUM.pdf` (80 pages).
- Dossier d'architecture : `docs/rapport_premium/Architecture_SCANIA_PREMIUM.pdf` (17 schémas, 19 pages).
- Rapport d'origine conservé : `docs/rapport_premium/original/Rapport_SCANIA_final.pdf` (19 pages).
- La version précédente (`Rapport_SCANIA_FINAL_SOUTENANCE`, 52 pages) reste dans l'historique Git, au commit `788b7ea`.

## Refonte du 23 décembre

### Structure

- Huit chapitres, une introduction, une conclusion et quatre annexes. Chaque chapitre commence sur une nouvelle page avec une courte présentation.
- Remerciements, résumé, abstract, table des matières, liste des figures et liste des tableaux : une page propre à chacun.
- Résultats scientifiques, tests logiciels, recette et limites dans des sections distinctes du chapitre 7.
- Bibliographie de 24 références, avec citations cliquables.

### Schémas

- Dix-huit schémas redessinés à partir du code : fonctionnel, technique, données, C1, RUL, LangGraph, BPMN 2.0, quatre vues UML ou de données, Decision Center, transactions, Docker, installateur, MLOps, CI et contributions.
- Pour chacun, un PDF vectoriel, un SVG et une source `.drawio`. S'y ajoutent un `.bpmn` et quatre `.puml`.
- Sources : `docs/rapport_premium/architectures`. Régénération par `build.py`.

### Graphiques

- Douze graphiques, tracés depuis les résultats enregistrés. Cinq sont nouveaux : valeurs manquantes, écarts entre modèles, développement et jeu réservé, facteurs SHAP, délai entre relevé et score.
- Une seule palette, contrôlée pour les daltonismes courants.

### Texte

- Rédaction reprise en entier : phrases plus directes, vocabulaire constant, transitions entre chapitres, abstract réécrit.
- Sept fiches pour les contributions de Hind HILAL : problème, difficulté, solution, composants, preuves, résultat, valeur ajoutée. Les apports d'Asmaa EL RHERARI et d'Ismail FAIDA ont leur propre section.

### Correction de fond

- La capture `04_03_droit_refuse.png` était mal légendée. Elle montre un jeton **d'approbateur** refusé pour **proposer**, et non le jeton de l'agent refusé pour approuver. Les deux refus ont été contrôlés dans le même parcours. La légende, le texte et le manifeste des captures sont corrigés.

## Inchangé

Code de l'application, modèle C1, seuil, métriques, jeu réservé et résultats RUL. Aucun entraînement, aucune évaluation et aucune campagne de tests n'ont été relancés pour cette refonte.

## Écarts avec la demande

- La courbe ROC, la courbe précision-rappel complète et la distribution des scores exigent des données par véhicule absentes du dépôt. Le rapport montre les points d'opération, les déciles et les médianes publiés.
- Trois captures demandées n'ont pas de fichier dédié : idempotence, filtrage, pagination et export. Ces points ont été vérifiés par test ou dans le navigateur (`docs/report_assets/SCREENSHOTS_MANIFEST.json`).

## Compilation

`sh docs/rapport_premium/build.sh` (TeX Live ou MiKTeX avec LuaLaTeX, biber et latexmk). Polices Inter, JetBrains Mono et Linux Libertine sous licence OFL, incluses. Pictogrammes simple-icons sous licence CC0.
