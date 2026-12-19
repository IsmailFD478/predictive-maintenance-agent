# Protocole de recette Windows · 17 décembre 2026

Asmaa EL RHERARI, avant diffusion, sur l'intégration d'Ismail FAIDA (5a0084d).
Projet Compose neuf, services communs, aucun reset, base GMAO simulée dédiée.
Conserver au moins 1,5 Gio disponibles. Les services externes à cette recette restent en place.

## Latence technique

- Un passage des six véhicules figés vérifiés par SHA-256 et liste positive des plis
  de développement. Tous les relevés, premier compris. Aucun filtrage des retards.
- Ordre croissant du pas puis du véhicule. Publication MQTT QoS 1 au plus à 5 messages
  par seconde, acquittement attendu. Les intervalles SCANIA ne règlent pas la cadence.
- Clé unique (vehicle_id, time_step) dans le projet vide, sélection C1 vérifiée.
  Horloge monotone perf_counter_ns du même processus Windows juste avant publish et
  après retour de la première requête SQL voyant le score validé et son booléen alert.
  Interrogation indépendante toutes les 50 ms environ, transaction autocommit.
- Inclut client, broker, ingestion, TimescaleDB, attente du scorer (5 s), calcul C1 et
  SHAP, écriture, observation SQL et ordonnancement. Exclut démarrage, notifications,
  agent et décision humaine. Borne supérieure observée, pas une anticipation de panne.
- Population publiée, reçue, notée, alertée, non observée à 180 s après la dernière
  publication. Médiane, p95 linéaire et maximum en ms, tous les scores puis alertes
  seules. Rapporter la cadence effective, versions, mémoire et concurrence.

## Conformité technique des ordres

Examiner toutes les propositions d'inspection planifiables de l'agent après stabilisation
du parc (cycle de 10 s), avant tout autre test d'intégration. Approbation simulée par
le rôle humain de test distinct. Pour chaque brouillon, exiger simultanément :

1. Même véhicule, instant, nom, version et score C1 que le score enregistré, à 1e-12 près.
2. Alerte au seuil figé 0.657407128264385, données suffisantes, action INSPECTION_REVIEW.
3. Créneau futur de 60 minutes dans le calendrier Europe/Paris, délai de sept jours,
   sans chevauchement pour l'unique baie.
4. Aucun ordre avant approbation, refus 403 sans jeton, avec faux jeton, mauvais rôle
   ou nom usurpé. Tester aussi les refus de proposition.
5. Ordre OPEN attribué à REVUE_DEMO, horodaté, second appel identique, un seul ordre
   par brouillon, suivi APPROVED et référence concordante dans TimescaleDB.

Numérateur = ordres satisfaisant tous les contrôles, dénominateur = ordres examinés.
Afficher aussi brouillons sans ordre et refus. Sans ordre, taux non calculable.
Ce test ne mesure ni efficacité industrielle, ni justesse mécanique, ni pièces disponibles.
Les véhicules ont servi au développement. Aucun accès au holdout.
