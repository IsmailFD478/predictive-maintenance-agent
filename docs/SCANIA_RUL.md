# Temps avant réparation du composant X · RESEARCH_ONLY

## Protocole fixé avant ajustement

- Liste positive des 19 840 véhicules de développement par SHA-256 de folds.csv.
  Filtrer sur le premier champ avant de décoder les mesures ou le suivi.
  Un instant par véhicule, deuxième relevé chronologique depuis le début du suivi.
  Exclure les historiques trop courts et les durées non positives.
  Durée = fin de suivi moins ce pas. Réparation observée = événement,
  sinon censure à droite. Aucune conversion des pas anonymisés.
- Tirage par véhicule sur identifiants triés, 80/20, graine 42.
  Âge au deuxième relevé et 105 dernières valeurs comme dans features.
  Imputation médiane, standardisation puis Cox L2 alpha 100, Breslow.
  Ajustements sur apprentissage seul, aucun tuning. Référence Kaplan-Meier marginale.
- Horizons 48, 96, 192 et 384 si au moins 10 % encore suivis dans
  l'apprentissage et survie de censure supérieure à 0,1. Limiter les courbes
  au dernier horizon retenu. Pour le calcul IPCW, tronquer administrativement les
  suivis au-delà du dernier horizon juste après celui-ci dans le support du train.
  Comparer C de Uno tronqué (plus haut) et moyenne des Brier IPCW (plus basse).
  Supériorité descriptive seulement si les deux s'améliorent.
- Hypothèses de censure indépendante et risques proportionnels non garanties.
  Quantiles 25/50/75 au premier franchissement dans le support, sinon null.
  Aucun intervalle de confiance ou garantie de couverture. Réparation observée,
  aucune preuve de date physique de panne. Aucune influence sur les ordres ou C1.
