# Modifications apportées au rapport

- Version à remettre : `docs/rapport_premium/Rapport_SCANIA_FINAL.pdf` (66 pages, références terminées page 17).
- Dossier d'architecture : `docs/rapport_premium/Architecture_SCANIA_PREMIUM.pdf` (17 schémas, 25 pages).
- Rapport d'origine conservé : `docs/rapport_premium/original/Rapport_SCANIA_final.pdf` (19 pages).
- Versions précédentes dans l'historique Git : 80 pages au commit `9152405`, 52 pages au commit `788b7ea`.

## Passage au modèle du professeur

- Le corps suit les dix sections demandées et tient en 17 pages, références comprises.
- Les captures, les résultats détaillés, les preuves, huit schémas et les contributions sont en annexe.
- Ajouts : cahier des charges avec statut et preuve, alternatives écartées, parcours d'une requête, extraits de code, cinq erreurs réelles, semaines prévues et réalisées, difficultés, réponses réelles de l'API.
- Remerciements, abstract et listes de figures et de tableaux retirés : le modèle ne les demande pas.

## Présentation

- Titres anthracite, texte gris foncé, fond blanc, filets fins. Le rouge, le bleu marine et le vert servent à quelques repères.
- Polices IBM Plex Sans, IBM Plex Mono et Linux Libertine, sous licence libre et incluses.
- Une page de séparation ouvre chaque annexe et chaque partie du dossier. Le corps n'en a pas, à cause de la limite de 20 pages.

## Schémas

- Les dix-sept schémas ont été redessinés et agrandis. S'y ajoutent une vue générale, un graphe d'agent compact, une couverture et les contributions, soit 21 fichiers `.drawio`, `.svg` et `.pdf`, un `.bpmn` et quatre `.puml`.
- LangGraph est un graphe orienté. La séquence UML distingue succès et échec. Le modèle de données porte ses cardinalités.
- Régénération : `docs/rapport_premium/architectures/build.py`.

## Corrections de fond

- « Paquet authentique » est devenu « contenu conforme aux empreintes attendues » : une empreinte SHA-256 ne prouve pas l'identité de l'expéditeur.
- La lecture dans TimescaleDB est décrite avant la transaction SQLite, et non dedans.

## Inchangé

Code de l'application, modèle C1, seuil, métriques, jeu réservé et résultats RUL. Aucun entraînement, aucune évaluation et aucune campagne de tests n'ont été relancés.

## Écarts avec la demande

- La courbe ROC, la courbe précision-rappel complète et la distribution des scores exigent des données par véhicule absentes du dépôt.
- Les éléments attendus de l'équipe sont listés dans `docs/CONFORMITE_TEMPLATE_PROFESSEUR.md`.

## Compilation

`sh docs/rapport_premium/build.sh` (TeX Live ou MiKTeX avec LuaLaTeX, biber et latexmk).
