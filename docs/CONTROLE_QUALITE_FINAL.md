# Contrôle qualité final

23 décembre 2026. Contrôle des deux PDF, après leur dernière compilation.

| | Rapport | Dossier d'architecture |
|---|---|---|
| Fichier | `Rapport_SCANIA_FINAL.pdf` | `Architecture_SCANIA_PREMIUM.pdf` |
| Pages | 66, A4 | 25, A4 |
| Fin des références | page 17, limite de 20 | sans objet |
| Références non résolues | 0 | 0 |
| Polices non intégrées, polices Type 3 | 0, 0 | 0, 0 |
| Débordements | 1, de 1 point (0,35 mm), invisible | 0 |

## Contrôle visuel

Toutes les pages ont été regardées en image. Défauts trouvés et corrigés pendant cette dernière relecture :

| Défaut | Correction |
|---|---|
| Titre de la section 6 seul en bas de page | Titre gardé avec son texte |
| Tableaux 4 et 5 au milieu de la liste du parcours | Liste placée après les tableaux |
| Phrase coupée par le tableau 14 | Phrase déplacée avant le tableau |
| Tableau 15 rejeté à la page suivante, grand blanc | Tableau resserré, sur la page de son texte |
| Quatre références seules sur une page | Toutes les références sur la page 17 |
| Demi-page vide dans l'annexe E | Captures regroupées |
| Logo Docker peu reconnaissable | Remplacé par la baleine officielle |

Il reste des pages peu remplies : résumé, pages de séparation, tableau 20, dernière page. Elles sont voulues, ou tiennent à la fin d'une annexe.

## Cohérence des chiffres

- Les valeurs de C1 correspondent à `reports/scania-final-evaluation.json` : AP 0,129 [0,094 ; 0,189], ROC AUC 0,826, 403 alertes, précision 10,9 %, rappel 40,7 %, Brier 0,126.
- Les graphiques sont tracés par `figures/build_charts.py` à partir des résultats enregistrés.
- Les 322 tests unitaires, les 9 tests d'intégration réussis, les 19 contrôles du navigateur et les 13 contrôles métier viennent de la campagne du 22 décembre, au commit `f19e95c`.
- Les nombres de commits viennent de `git shortlog -sn --no-merges 9152405`.

## Exactitude technique

- Chaque schéma indique le fichier du dépôt dont il est tiré.
- La lecture dans TimescaleDB est séparée de la transaction SQLite : textes, séquence, sécurité.
- L'empreinte SHA-256 est présentée comme un contrôle de contenu, jamais comme une preuve d'origine. L'écran de l'installateur emploie encore les mots « Vérifier l'authenticité » et « Paquet authentique ». La capture est réelle et n'a pas été retouchée ; la légende et l'annexe A précisent la portée du contrôle.
- Le score n'est jamais présenté comme une probabilité, ni les pas comme des heures.
- Le jeu réservé est présenté comme interne au projet, et non comme le test officiel de SCANIA.

## Ce qui n'a pas été refait

Aucun entraînement, aucune évaluation et aucune campagne de tests n'ont été relancés. Le code de l'application n'a pas changé. Seuls les scripts de documentation ont été modifiés ; `ruff check` et `ruff format --check` réussissent sur tout le dépôt.

## Limites

- Pas d'impression papier : la lisibilité A4 a été jugée sur des images des pages.
- Les fichiers `.drawio` et `.bpmn` ont été contrôlés comme XML valides. Ils n'ont pas été ouverts dans leurs éditeurs.
- Les éléments à fournir par l'équipe sont dans `CONFORMITE_TEMPLATE_PROFESSEUR.md`.
