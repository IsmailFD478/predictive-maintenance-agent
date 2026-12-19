# Démonstration et soutenance SCANIA

**Préparation du 17 décembre 2026 · Asmaa EL RHERARI, Ismail FAIDA, Hind HILAL**

Durées et répartition proposées à l'équipe, à ajuster au temps accordé par le jury.
Aucune vidéo n'a été enregistrée pour ce livrable.

## Scénario commenté de quatre minutes

| Temps | À montrer | À dire et à contrôler |
|---|---|---|
| 0:00–0:30 | /health et registre MLflow | C1 a été entraîné par le groupe. Nom, version, seuil, SHA vérifié et statut de recherche. Aucun entraînement en direct. |
| 0:30–1:15 | Replay du parc vierge et Grafana | Montrer l'arrivée des relevés puis les scores. Le pas est anonymisé. La latence est mesurée sur l'ordinateur. Expliquer la temporisation du scorer. |
| 1:15–2:00 | /ui, 2745 puis 29151 | Le premier score final est sous le seuil. Le second le franchit. Lire deux contributions SHAP de signe différent si présentes, sans leur attribuer de grandeur physique. |
| 2:00–2:45 | Proposition et créneau futur | Distinguer le suivi automatique Grafana et le brouillon manuel /ui. Choisir un créneau de démonstration libre, fournir le rôle agent hors champ. Montrer l'attente et l'absence d'ordre. |
| 2:45–3:30 | Refus puis approbation | Montrer le refus du rôle agent. Le responsable décide et saisit son jeton hors champ. Contrôler l'identifiant de l'ordre simulé et son statut. Présenter le test de répétition par API. |
| 3:30–4:00 | Rapport et limites | Séparer latence, conformité des champs, classement scientifique et décision métier. Une proposition ne démontre pas une panne. |

Pour l'épisode automatique, montrer la ligne de suivi correspondant exactement au
brouillon de l'agent. Ne jamais attribuer à sa ligne un ordre manuel différent.
En cas d'indisponibilité, présenter les captures datées comme preuves antérieures et
annoncer clairement la partie non exécutée en direct.

## Checklist d'enregistrement

- [ ] Relire le [guide Windows](SCANIA_WINDOWS.md), identifier la branche et le commit.
- [ ] Vérifier la réserve de mémoire, les services, le jeu de six véhicules et le SHA C1.
- [ ] Isoler un projet de démonstration distinct. Préserver les bases et créneaux existants.
- [ ] Choisir un créneau futur. Répartir proposition et approbation entre deux personnes.
- [ ] Couper les notifications personnelles. Fermer les onglets privés et fichiers secrets.
- [ ] Vérifier le micro, la lisibilité, les unités et la présence de RESEARCH_ONLY.
- [ ] Suspendre la capture pour les identifiants, jetons, presse-papiers et connexions.
- [ ] Montrer la différence entre le seuil figé et un score, puis le refus et l'approbation.
- [ ] Relire le montage image par image près des transitions et supprimer toute exposition.
- [ ] Arrêter les seuls services de démonstration. Vérifier accès et son avant partage autorisé.

## Plan proposé pour dix minutes

1. **Hind · 2 min.** Question de maintenance, exigence de données réelles, source,
   anonymisation, suivi insuffisant et intérêt de découper par véhicule.
2. **Ismail · 2 min.** Architecture commune, contrôle MQTT, stockage, registre et
   synchronisation des propositions. Pourquoi une alerte n'est pas encore un ordre.
3. **Asmaa · 2 min.** C1, compromis du seuil, SHAP, contrôles qualité et méthode de mesure.
4. **Équipe · 3 min.** Version courte du scénario, du relevé au visa humain.
5. **Équipe · 1 min.** Limites et décision demandée au professeur sur les modèles futurs.

**Question probable.** Pourquoi 11 propositions sur 26 véhicules alors que le budget
de démonstration était de 10 % ? Le replay observe des séries de longueurs différentes,
avec plusieurs occasions de franchissement. Le protocole figé choisit un instant par
véhicule. La présence d'un brouillon ne fournit aucune étiquette de vérité terrain.
Aucune précision ni fréquence de fausses alertes ne découle de ce rapport.
