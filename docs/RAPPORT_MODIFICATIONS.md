# Modifications apportées au rapport

Rapport d'origine conservé : `docs/rapport_premium/original/Rapport_SCANIA_final.pdf` (19 pages). Nouvelle version : `docs/rapport_premium/Rapport_SCANIA_FINAL_SOUTENANCE.pdf`.

## Mise à jour du 23 décembre

- Recette Windows avec C1 et RUL authentiques : chiffres, tableaux, limites et conclusion actualisés.
- 26 captures authentiques ajoutées, 13 captures dépassées retirées.
- Deux schémas ajoutés : états d'un dossier et pipeline RUL. Le dossier d'architecture compte dix planches.
- Tableau des défauts trouvés et corrigés pendant la recette, fiche de contribution associée.
- Filière : Intelligence artificielle et Data Science.

## Version de soutenance (22 décembre, avant la recette Windows)

- Capture de l'ancienne interface (17 décembre) retirée du rapport.
- Section installateur réécrite autour de la nouvelle interface. Le refus d'une archive étrangère passe dans la section sécurité.
- Preuve avant et après de la correction des créneaux, tests actualisés, synthèse visuelle de la valeur.

## Structure

- Ordre des membres : Hind HILAL, Asmaa EL RHERARI, Ismail FAIDA, sur la page de garde, dans les contributions et dans les métadonnées.
- Parties ajoutées : remerciements, abstract, listes des figures et des tableaux, étude des solutions, monitoring et MLOps, analyse critique, valeur ajoutée, dix annexes.
- Sous-section « Contributions de Hind HILAL : industrialisation, expérience utilisateur et fiabilité opérationnelle », avec sept fiches problème, solution, implémentation, validation, valeur.

## Contenu

- Huit schémas vectoriels redessinés à partir du code. Sept figures scientifiques générées depuis les JSON gelés par `figures/build_charts.py`.
- Captures du 22 décembre. Toutes ont été refaites sous Windows, sauf les tables TimescaleDB, le refus de l'API sans modèle et le test des créneaux.
- Nouvelle campagne de tests, séparée des campagnes antérieures.
- Défaut des créneaux, sa correction, et la règle d'une proposition par épisode.
- Tableau qui distingue valeur démontrée et bénéfices potentiels, sans gain chiffré.

## Inchangé

Modèle C1, seuil, métriques, jeu réservé et résultats RUL. Aucun entraînement ni évaluation n'a été relancé.

## Écarts avec la demande

- La courbe ROC, la courbe précision-rappel complète et la distribution des scores exigent des données par véhicule absentes du dépôt. Elles sont remplacées par des points d'opération, des déciles et des médianes, publiés dans les rapports gelés.
- Trois captures demandées n'ont pas de fichier dédié (idempotence, filtrage, pagination et export) ; ces points ont été vérifiés par test ou dans le navigateur. La liste complète figure dans `docs/report_assets/SCREENSHOTS_MANIFEST.json`.

## Compilation

`sh docs/rapport_premium/build.sh` (TeX Live avec LuaLaTeX, biber et latexmk). Polices Inter, JetBrains Mono et Linux Libertine sous licence OFL, incluses. Pictogrammes simple-icons sous licence CC0.
