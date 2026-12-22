# Modifications apportées au rapport

Rapport d'origine conservé : `docs/rapport_premium/original/Rapport_SCANIA_final.pdf` (19 pages). Nouvelle version : `docs/rapport_premium/Rapport_SCANIA_final_premium.pdf` (41 pages).

## Structure

- Ordre des membres : Hind HILAL, Asmaa EL RHERARI, Ismail FAIDA, sur la page de garde, dans les contributions et dans les métadonnées.
- Parties ajoutées : remerciements, abstract, listes des figures et des tableaux, étude des solutions, monitoring et MLOps, analyse critique, valeur ajoutée, dix annexes.
- Sous-section « Contributions de Hind HILAL : industrialisation, expérience utilisateur et fiabilité opérationnelle », avec sept fiches problème, solution, implémentation, validation, valeur.

## Contenu

- Huit schémas vectoriels redessinés à partir du code. Sept figures scientifiques générées depuis les JSON gelés par `figures/build_charts.py`.
- Captures du 22 décembre. Les deux captures du 17 décembre restent, avec leur date : l'analyse en annexe, Grafana dans le corps car le tableau n'a pas changé.
- Nouvelle campagne de tests, séparée des campagnes antérieures.
- Défaut des créneaux, sa correction, et la règle d'une proposition par épisode.
- Tableau qui distingue valeur démontrée et bénéfices potentiels, sans gain chiffré.

## Inchangé

Modèle C1, seuil, métriques, jeu réservé et résultats RUL. Aucun entraînement ni évaluation n'a été relancé.

## Écarts avec la demande

- La courbe ROC, la courbe précision-rappel complète et la distribution des scores exigent des données par véhicule absentes du dépôt. Elles sont remplacées par des points d'opération, des déciles et des médianes, publiés dans les rapports gelés.
- Les captures qui exigent le modèle C1 n'ont pas été produites. Leur liste figure dans `docs/report_assets/SCREENSHOTS_MANIFEST.json`.

## Compilation

`sh docs/rapport_premium/build.sh` (TeX Live avec LuaLaTeX, biber et latexmk). Polices Inter, JetBrains Mono et Linux Libertine sous licence OFL, incluses. Pictogrammes simple-icons sous licence CC0.
