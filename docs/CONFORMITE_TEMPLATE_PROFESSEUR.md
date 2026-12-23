# Conformité au modèle du professeur

Document contrôlé : `docs/rapport_premium/Rapport_SCANIA_FINAL.pdf`, 66 pages, 23 décembre 2026.
Les pages sont celles imprimées en bas du document ; la couverture n'est pas numérotée.

**Bilan : tout est couvert, sauf quatre éléments que seule l'équipe peut fournir** (dernière section).

## Règles générales

| Consigne | État | Où, comment |
|---|---|---|
| Corps de 20 pages au plus, hors couverture et annexes | Conforme | Les références se terminent page 17 |
| Dix sections dans l'ordre demandé | Conforme | Pages 3 à 16 |
| Résumé de 10 lignes au plus | Conforme | 9 lignes, page 1 |
| Quatre à six mots-clés | Conforme | 6 mots-clés, page 1 |
| Table des matières | Conforme | Page 2 |
| Figures et tableaux légendés et cités dans le texte | Conforme | 52 figures, 31 tableaux, 20 blocs de code |
| Références appelées dans le texte | Conforme | 33 entrées, toutes citées |
| Aucune consigne ni champ à remplir dans le PDF | Conforme | Recherche dans le texte extrait |
| Titres noirs, fond blanc, sans encadrés bleus | Conforme | Vérifié page par page |

## Contenu demandé

| Section | Élément | Page |
|---|---|---|
| Couverture | Logo EMSI, établissement, module, titre, année, équipe 21, sujet 21, membres et rôles, encadrant, date, dépôt | Couverture |
| 1 Introduction | Sujet, problème, utilisateur cible | 3 |
| | Scénario en cinq étapes | 3 |
| | Objectifs mesurables, cible et résultat | 3, tableau 1 |
| 2 Cahier des charges | Exigences fonctionnelles : priorité, statut, preuve | 4, tableau 2 |
| | Exigences non fonctionnelles | 4, tableau 3 |
| | Évolution du périmètre | 4 et 5 |
| 3 Architecture | Architecture générale et rôle des composants | 5, figure 1 |
| | Technologies et versions | 6, tableau 4 |
| | Alternatives écartées : quatre | 6, tableau 5 |
| | Parcours réel d'une requête | 6 |
| 4 Données et modèle | Jeu de données, licence, volumes | 6 et 7, tableau 6 |
| | Prétraitement | 7 |
| | Choix et réglages de C1, RUL expérimentale | 7, tableau 7 |
| | Agent, outils et garde-fous | 7 et 8, figure 2, tableau 8 |
| 5 Réalisation | Arborescence du dépôt | 8 |
| | Routes principales | 9, tableau 9 |
| | Une capture authentique de l'écran principal | 9, figure 3 |
| | Trois extraits de code de 15 lignes au plus | 10 |
| 6 Tests et qualité | Stratégie et résultats | 11, tableaux 10 et 11 |
| | GitHub Actions et liens vers deux exécutions réussies | 11 |
| 7 Évaluation | Protocole | 12 |
| | Métriques : définition, cible, résultat | 12, tableau 12 |
| | Commandes | 12 |
| | Cinq erreurs réelles analysées | 13, tableau 14 |
| | Limites | 13 |
| 8 Sécurité et déploiement | Validation des entrées | 14 |
| | Détournement de l'agent, avec deux essais réels | 14 |
| | Secrets et données personnelles | 14 |
| | Services, ports, volumes, contrôles de santé | 14, tableau 15 |
| 9 Gestion de projet | Trois semaines, prévu et réalisé | 15, tableau 16 |
| | Contributions, avec preuves Git | 15 et 16, tableau 17 |
| | Difficultés et solutions | 16, tableau 18 |
| 10 Conclusion | Bilan et trois perspectives | 16 |
| Références | 33 entrées | 17 |
| Annexe A | Installation et exécution, PowerShell | 19 à 21 |
| Annexe B | Endpoints et réponses réelles | 23 à 25 |
| Annexe C | Captures authentiques | 27 à 37 |
| Annexes D à G | Résultats, preuves, architectures, contributions | 39 à 64 |
| Dernière page | Membres de l'équipe | 65 |

## Consignes adaptées au projet

- **Modèle de langage et injection de consignes.** L'agent est un graphe LangGraph déterministe, sans LLM. La section 8.2 traite le risque équivalent : une requête qui tenterait de franchir une étape réservée à une personne.
- **Commande de reproduction des métriques.** Les commandes relisent le résultat enregistré et retracent la figure 4. Elles ne refont pas l'évaluation : le jeu réservé ne devait servir qu'une fois, et le programme refuse un second passage.
- **Typage statique.** Non utilisé. Le tableau 11 le dit.

## Interprétations à confirmer par l'équipe

- Le brief ne fixe pas de priorités. Le classement MVP ou Bonus du tableau 2 est déduit de son contenu.
- Le brief ordonne neuf jalons sans les dater. Leur répartition sur trois semaines, dans le tableau 16, est déduite de cet ordre. La colonne « Réalisé » vient des dates Git.

## À fournir par l'équipe

| Élément | Ce que le PDF affiche aujourd'hui | Comment l'ajouter |
|---|---|---|
| Photo de l'équipe, avec l'accord des trois membres | Noms et rôles, sans photo | Déposer `figures/photo-equipe.jpg` et remplir `\NomsPhoto` |
| Parts individuelles, total 100 % | Le texte dit qu'elles relèvent d'un accord entre les membres | Remplir `\PartHind`, `\PartAsmaa` et `\PartIsmail` |
| Tag Git de la version rendue | Le commit `f19e95c` ; aucun tag n'existe | Publier le tag, puis remplir `\TagVersion` |
| Fiche de cadrage et fiches de suivi hebdomadaires | Le texte dit qu'elles ne sont pas dans le dépôt, et cite les commits | Les verser au dépôt et les citer page 15 |

Les champs se trouvent dans `docs/rapport_premium/parametres.tex`. Il faut ensuite recompiler.
