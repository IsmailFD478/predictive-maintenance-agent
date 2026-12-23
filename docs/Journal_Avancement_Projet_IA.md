# Journal d'avancement — Projet d'application intelligente

> Journal de l'équipe 21, d'après le modèle du cours. Première entrée : 23 décembre 2026. Elle couvre tout le projet, car aucune entrée antérieure n'est conservée dans le dépôt. Les dates viennent de l'historique Git, les mesures des rapports cités. Chaque prochain suivi ajoutera une entrée datée sans effacer celle-ci.

## 1. Identification du projet

| Information | Réponse |
|---|---|
| Intitulé du projet | Agent de maintenance prédictive (sujet 21), sur les données SCANIA Component X |
| Groupe / classe | Équipe 21, EMSI, Intelligence artificielle et Data Science |
| Membres | Asmaa EL RHERARI, Ismail FAIDA, Hind HILAL |
| Enseignant encadrant | A. Larhlimi |
| Dépôt du projet | <https://github.com/IsmailFD478/predictive-maintenance-agent> |
| Date de début / échéance | Semaine du 7 décembre 2026 (premier commit le 8) / remise le 26 décembre 2026 |
| Utilisateur cible | Le responsable de maintenance d'un parc de camions, et l'approbateur qui valide les ordres |
| Problème à résoudre | Un atelier ne peut pas examiner tous les camions à la fois. L'application l'aide à choisir ceux qu'il faut inspecter d'abord. |
| Fonction intelligente attendue | Classification supervisée : score de risque de réparation dans les 48 pas de temps suivants, puis proposition d'inspection par un agent à règles |
| Résultat attendu | Classer mieux que le hasard (AP au-dessus de 0,029), signaler environ 10 % des véhicules, noter chaque relevé reçu, ne créer aucun ordre sans accord humain |

## 2. Entrée de suivi — 23 décembre 2026

- **Période couverte :** du 7 au 23 décembre 2026
- **Version ou commit présenté :** logiciel recetté au commit `f19e95c`, dans la [demande de fusion n° 14](https://github.com/IsmailFD478/predictive-maintenance-agent/pull/14), pas encore fusionnée dans `main`
- **État général :** à risque pour la remise du 26 décembre. L'application fonctionne, mais la fusion finale et l'essai sur une copie neuve restent à faire.
- **Objectif prévu pour cette période :** une chaîne complète, du relevé à l'ordre de travail validé par une personne
- **Résultat effectivement obtenu :** six véhicules, 46 relevés et 46 scores dans l'application installée sous Windows 11 ; propositions expliquées ; ordres simulés créés seulement après validation
- **Écart par rapport au planning :** en fin de première semaine, le projet est passé de données synthétiques à des données réelles, à la demande de l'encadrant. La détection d'anomalies a été remplacée par un score supervisé. L'estimation du temps avant réparation est restée expérimentale, et la GMAO est simulée au lieu d'Odoo.

| Semaine de décembre | Travail réalisé | Trace |
|---|---|---|
| Du 7 au 13 | Infrastructure, chaîne synthétique, passage à SCANIA, modèle C1 figé puis évalué | `da3b72b`, `6ddb98c`, `621ee14`, `44b1416` |
| Du 14 au 20 | API, agent, chaîne commune, interface, registre des décisions, lanceur, étude du temps avant réparation | `5a0084d`, `013a423`, `7bdab00`, `dad70a0` |
| Du 21 au 23 | Installateur Windows, corrections, recette finale, rapport | `f897417`, `1d271fd`, `f19e95c` |

### 2.1 Synthèse à présenter en deux minutes

1. **Nous avons terminé :**
   - le modèle C1, évalué une seule fois sur 3 710 véhicules réservés : AP de 0,129, contre 0,029 au hasard ([résultat](../reports/scania-final-evaluation.json)) ;
   - la chaîne complète, avec huit services sains et 46 scores pour 46 relevés ([validation](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/VALIDATION_FINALE_SCANIA.md)) ;
   - la validation humaine, avec des droits séparés pour l'agent et l'approbateur ([exemples de réponses](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/report_assets/api_examples/exemples_api.json)).
2. **Nous pouvons démontrer :** le véhicule 29151 dépasse le seuil, l'agent propose une inspection, son jeton ne permet pas de l'approuver, puis l'approbateur crée l'ordre simulé.
3. **Notre principal blocage est :** la version finale n'est pas encore dans `main`, et l'installation n'a pas été essayée sur un poste vierge.
4. **Avant le prochain suivi, nous livrerons :** une version fusionnée et étiquetée, installée depuis une copie neuve du dépôt.

## 3. Volet A — Développement de l'application intelligente

> Statuts : **Non commencé / En cours / À vérifier / Validé / Bloqué / Non applicable (justifier)**.

| Élément | Travail réalisé et résultat | Statut | Preuve : fichier, commit, test ou mesure | Responsable |
|---|---|---|---|---|
| Besoin et cas d'usage | Entrée : historique d'un véhicule et créneaux de l'atelier. Sortie : score, explication, proposition. Hors périmètre : capteurs en direct, GMAO réelle | Validé | [Brief](PROJET_MAINTENANCE_PREDICTIVE.md), [couverture et limites](INTEGRATION_SCANIA.md) | Les trois |
| Architecture | MQTT, ingestion, TimescaleDB, scoreur, agent LangGraph, API, GMAO simulée, Grafana, MLflow | Validé | [Schéma et choix](INTEGRATION_SCANIA.md), [`docker-compose.yml`](../docker-compose.yml) | Ismail |
| Données | SCANIA Component X v2, licence CC BY 4.0, neuf CSV, 23 550 véhicules dans la partie utilisée, 105 mesures. Cible : réparation dans les 48 pas | Validé | [Manifeste et empreintes](scania-source-manifest.json), [rapport de qualité](SCANIA_QUALITE_DONNEES.md) | Asmaa |
| Préparation des données | 0,296 % de cellules manquantes, aucun doublon. 422 variables calculées sur le passé ; valeurs absentes remplacées par une moyenne apprise sur l'entraînement. Pas de normalisation, inutile pour des arbres | Validé | [`scania/data.py`](../scania/data.py), [`tests/test_scania.py`](../tests/test_scania.py) | Asmaa |
| Séparation des données | Par véhicule : 19 840 pour le développement, en cinq plis, et 3 710 réservés | Validé | [Protocole](SCANIA_PROTOCOLE_CONSOLIDE.md), [plis](../reports/scania-dev-folds-consolidated.csv) | Asmaa |
| Modèle de référence | Régression logistique : AP de 0,109 | Validé | [Résumé des comparaisons](../reports/scania-consolidated-summary.json) | Asmaa |
| Entraînement et comparaison | Trois modèles sur les mêmes plis. C1 retenu : AP de 0,152 | Validé | [Protocole et résultats](SCANIA_PROTOCOLE_CONSOLIDE.md), commit `38cfa9e` | Asmaa |
| Évaluation et erreurs | AP de 0,129 sur les véhicules réservés ; 44 réparations signalées sur 108, pour 403 alertes | Validé | [Bilan scientifique](SCANIA_BILAN.md) | Asmaa |
| Sauvegarde du modèle | Prétraitement et modèle dans un même objet, enregistré dans MLflow et contrôlé par empreinte SHA-256 | Validé | [Métadonnées](../reports/scania-final-c1-metadata.json), [`scania/restore.py`](../scania/restore.py) | Asmaa |
| API et validation | Score, proposition, approbation, refus et registre. Schémas Pydantic stricts, réponses 403, 409 et 422 | Validé | [`scania/api.py`](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/scania/api.py), [exemples de réponses](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/report_assets/api_examples/exemples_api.json) | Asmaa, Hind |
| Logique métier et interface | Graphe de cinq étapes ; parcours en quatre étapes ; registre des décisions | Validé | [`scania/workflow.py`](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/scania/workflow.py), [capture de l'analyse](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/report_assets/screenshots/01_interface/01_04_analyse_c1_shap_rul.png) | Asmaa, Ismail, Hind |
| Tests et documentation | 322 tests unitaires et 9 d'intégration réussis, 1 ignoré ; guides d'installation | Validé | [Validation finale](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/VALIDATION_FINALE_SCANIA.md), [exécution de la CI](https://github.com/IsmailFD478/predictive-maintenance-agent/actions/runs/51199926254) | Les trois |
| Temps avant réparation | Modèle de Cox : ordonne mieux que la référence, mais ne réduit pas l'erreur (0,0180 contre 0,0178). Affiché à titre expérimental, sans effet sur les ordres | À vérifier | [Résultats](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/SCANIA_RUL_RESULTATS.md) | Asmaa |

### 3.1 Expériences et performance du modèle

La métrique est la précision moyenne (AP) ; plus elle est haute, mieux c'est. Les expériences 2 à 5 utilisent la validation croisée à cinq plis par véhicule. **Les populations diffèrent d'une expérience à l'autre : seules les valeurs d'une même ligne se comparent.**

| Expérience / date | Données et découpage | Modèle / paramètres | Métrique de validation | Temps d'entraînement / matériel | Décision justifiée |
|---|---|---|---|---|---|
| EXP-01, 12/12 | 5 000 véhicules d'entraînement ; validation officielle SCANIA | Première version : majorité, régression logistique, gradient boosting | AP : 0,027 ; 0,061 ; 0,072 | Non relevé | [Promotion refusée](SCANIA_RESULTATS_INITIAL.md) : rappel de 5 % seulement. Le protocole a été repris |
| EXP-02, 13/12 | 5 000 véhicules | Gradient boosting avec arrêt précoce, puis sans | AP : 0,1825 ; 0,1831 | Non repris ici | [Écart non concluant](SCANIA_PROTOCOLE_ARRET_PRECOCE.md). Sans arrêt précoce, le résultat ne dépend plus de la graine : version gardée |
| EXP-03, 13/12 | 5 000 véhicules | Deux façons de choisir les instants d'apprentissage (L0, L1) | AP : 0,170 ; 0,151 à 0,159 | 183 s pour 20 ajustements, processeur seul | [Écart non concluant](SCANIA_PROTOCOLE_CONSTRUCTION.md) : L0 conservé |
| EXP-04, 13/12 | 19 839 véhicules, 531 positifs | Régression logistique ; C1 (100 itérations, 15 feuilles) ; R, plus régularisé | AP : 0,109 ; **0,152** ; 0,144 | Par pli, processeur seul, deux threads au plus : 30 à 35 s ; 27 s ; 34 à 37 s | [C1 retenu](SCANIA_PROTOCOLE_CONSOLIDE.md) : meilleur que la régression ; écart avec R non concluant |

Le modèle final a ensuite été entraîné une seule fois sur 122 127 instants de 19 839 véhicules, en 24,8 s ([métadonnées](../reports/scania-final-c1-metadata.json)).

- **Pourquoi cette métrique correspond-elle au besoin ?** L'atelier veut une liste où les véhicules à risque arrivent en tête. Les réparations sont rares, moins de 3 % des cas : ne jamais alerter donnerait environ 97 % d'exactitude sans rien apporter. L'AP évalue la qualité du classement et tient compte des fausses alertes.
- **Quel facteur a été modifié et quel effet a été observé ?** Remplacer la régression logistique par le gradient boosting améliore l'AP de 0,043, avec un intervalle à 97,5 % de [0,022 ; 0,068]. L'arrêt précoce, le choix des instants et la régularisation n'ont pas donné d'effet concluant.
- **Comment avez-vous évité les fuites de données ?** Un véhicule n'est jamais à la fois dans l'apprentissage et l'évaluation. Les variables n'utilisent que les relevés déjà connus à l'instant noté. Le remplacement des valeurs absentes est appris sur l'entraînement seul. Les véhicules réservés n'ont été ouverts qu'après le gel du modèle et du seuil.
- **Quels signes de surapprentissage ou de sous-apprentissage observez-vous ?** Le score sur les données d'entraînement n'est pas rapporté pour C1 : nous ne pouvons donc pas mesurer l'écart entraînement/validation. L'AP passe de 0,152 en développement à 0,129 sur les véhicules réservés, un écart que nous n'avons pas testé statistiquement. L'AP par pli est stable, de 0,146 à 0,162. Le score suit fortement l'âge du véhicule (corrélation de 0,81), ce qui reste un point de vigilance.
- **Comment reproduire l'expérience ?** `uv sync --frozen`, puis les étapes décrites par [`pipelines/scania-final/dvc.yaml`](../pipelines/scania-final/dvc.yaml), avec les CSV dont l'empreinte figure dans le [manifeste](scania-source-manifest.json). Graine 42. Ces étapes sont gelées : l'évaluation sur les véhicules réservés ne doit pas être relancée.
- **Évaluation sur le test final :** réalisée une seule fois, le 13 décembre 2026, avec C1 et le seuil 0,657 figés au commit `621ee14`. Il s'agit de 3 710 véhicules que nous avons réservés, et non du test officiel de SCANIA.

| Mesure sur les véhicules réservés | Résultat |
|---|---|
| Précision moyenne | 0,129, intervalle à 95 % [0,094 ; 0,189] |
| ROC AUC | 0,826 |
| Véhicules signalés | 403, soit 10,86 % |
| Précision au seuil | 10,9 % (44 sur 403) |
| Rappel au seuil | 40,7 % (44 sur 108) |

**Exemple d'erreur :** le véhicule 2745 a été réparé dans les 48 pas, mais son score de 0,619 reste sous le seuil de 0,657. Il est donc classé en surveillance. Il a servi à l'entraînement et illustre seulement le mécanisme.

## 4. Volet B — Déploiement et exploitation

> La cible est un poste local de démonstration. L'application n'est pas mise en service sur un serveur ni dans un atelier.

| Élément | Configuration ou action réalisée | Statut | Preuve vérifiable | Responsable |
|---|---|---|---|---|
| Cible de déploiement | Ordinateur Windows 11 avec Docker Desktop. Essai sur poste vierge non fait | À vérifier | [Recette du 22/12](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/SCANIA_INSTALLER_WINDOWS.md) | Hind |
| Environnement | Python 3.12, bibliothèques verrouillées. Certaines images Docker ne sont pas figées | Validé | [`uv.lock`](../uv.lock), [`.python-version`](../.python-version) | Ismail |
| Construction | Image Docker commune ; installateur Windows construit par GitHub Actions | Validé | [`Dockerfile`](../Dockerfile), [exécution du 22/12](https://github.com/IsmailFD478/predictive-maintenance-agent/actions/runs/51199926107) | Ismail, Hind |
| Configuration et secrets | Mots de passe et jetons générés sur le poste, dans un dossier exclu de Git | Validé | [`.env.example`](../.env.example), [`scripts/scania_deploy.py`](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/scripts/scania_deploy.py) | Asmaa, Ismail, Hind |
| Démarrage du service | Une commande ou l'installateur. Neuf étapes, puis API sur le port 18002. L'API refuse de démarrer sans le bon modèle | Validé | [Capture de l'installation](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/report_assets/screenshots/06_deployment/06_15_windows_installation_reussie.png), [refus sans modèle](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/report_assets/screenshots/06_deployment/06_05_api_refus_sans_modele.png) | Hind |
| Réseau et accès | Adresse locale `127.0.0.1` seulement ; deux jetons distincts. Ni HTTPS ni CORS, sans objet pour un accès local | Validé en local | [Droit refusé](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/report_assets/screenshots/04_decision_center/04_03_droit_refuse.png) | Asmaa, Hind |
| Test de bout en bout | Du choix du véhicule à l'ordre : 19 contrôles sur 19 dans le navigateur, 13 règles métier sur 13 par l'API | Validé | [Validation finale](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/VALIDATION_FINALE_SCANIA.md), [ordre créé](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/report_assets/screenshots/04_decision_center/04_05_ordre_cree.png) | Hind |
| Performance en service | Délai entre publication et score : médiane 7,6 s, 95ᵉ centile 11,4 s. Mesure du 17/12, 46 relevés, un seul passage, 4 processeurs logiques. Débit maximal et charge non mesurés | À vérifier | [Mesures](../reports/scania-windows-validation.json), [conditions](SCANIA_AVANCEMENT_2026-12-17.md) | Asmaa |
| Surveillance | Contrôle de santé par service, tableau Grafana, rejets et notifications enregistrés. Pas d'alerte automatique ni de suivi de la qualité du modèle dans le temps | En cours | [Capture Grafana](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/report_assets/screenshots/05_monitoring/05_03_grafana_parc.png) | Ismail |
| Mise à jour et retour arrière | Relancer le lanceur conserve les données : vérifié. Le retour à une version précédente n'a pas été essayé | En cours | [Persistance après redémarrage](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/report_assets/screenshots/07_validation/07_07_persistance.png) | Hind |

### 4.1 Démonstration de la version disponible

- **Lieu d'exécution :** local, sous Windows 11 avec Docker Desktop
- **Adresse ou procédure d'accès :** suivre le [guide de l'installateur](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/SCANIA_INSTALLER_WINDOWS.md), puis ouvrir `http://127.0.0.1:18002/ui`. Le paquet contenant le modèle et les relevés est transmis à part par l'équipe.
- **Scénario de démonstration**, avec des véhicules réels anonymisés :
  1. Choisir le véhicule 2745 et l'analyser.
  2. Choisir le véhicule 29151, l'analyser et lire les facteurs du score.
  3. Préparer une proposition avec le jeton de l'agent.
  4. Essayer de l'approuver avec ce même jeton.
  5. L'approuver avec le jeton de l'approbateur, puis ouvrir le registre.
- **Résultat attendu :** surveillance pour 2745 ; alerte et proposition pour 29151 ; refus à l'étape 4 ; un seul ordre à l'étape 5
- **Résultat observé :** conforme. Scores de 0,619 et 0,791 pour un seuil de 0,657, refus HTTP 403, ordre simulé `MOCK-…` créé et retrouvé dans le registre
- **Limites connues :** relevés rejoués et non collectés en direct ; GMAO simulée ; six véhicules qui ont servi à l'entraînement, donc une preuve de fonctionnement et non de performance
- **Preuve datée :** captures du 22 décembre 2026 : [analyse](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/report_assets/screenshots/01_interface/01_04_analyse_c1_shap_rul.png), [proposition](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/report_assets/screenshots/04_decision_center/04_02_proposition.png), [ordre créé](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/report_assets/screenshots/04_decision_center/04_05_ordre_cree.png), [registre](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/report_assets/screenshots/04_decision_center/04_06_registre_agenda.png)

## 5. Sécurité et protection des données

| Point de contrôle | Développement : mesure intégrée au code | Déploiement : configuration ou contrôle | Statut / preuve |
|---|---|---|---|
| Validation des entrées | Champs inconnus refusés, 1 à 500 relevés, valeurs finies ; 105 mesures exactes à l'ingestion | Pas de limite de débit ni de plafond de ressources par conteneur | En cours. [`scania_validate.py`](../ingestion/scania_validate.py), [`test_ingestion_scania.py`](../tests/test_ingestion_scania.py) |
| Authentification et droits | Droit de proposer séparé du droit d'approuver ; nom de l'approbateur fixé par le serveur | Jetons créés sur chaque poste | Validé. [Droit refusé](https://github.com/IsmailFD478/predictive-maintenance-agent/blob/ad8fe27/docs/report_assets/screenshots/04_decision_center/04_03_droit_refuse.png) |
| Secrets | Aucun secret dans le code ; le serveur ne garde que l'empreinte des jetons d'approbateur | Fichiers locaux exclus de Git | Validé. [`.gitignore`](../.gitignore), [`scania_tokens.py`](../scripts/scania_tokens.py) |
| Données personnelles | Véhicules anonymes. Seul le nom de l'approbateur est conservé | Durée de conservation et sauvegardes non définies | En cours |
| Modèles et dépendances | Modèle entraîné par l'équipe, versions verrouillées | Empreinte SHA-256 contrôlée avant chaque chargement | Validé. [`scania/api.py`](../scania/api.py), [`uv.lock`](../uv.lock) |
| Journaux | Les jetons ne sont jamais écrits dans les journaux | Journaux lisibles sur le poste ; durée de conservation non définie | En cours |

- **Risque principal restant :** le courtier MQTT accepte les connexions anonymes et MLflow n'a pas d'authentification. Le lanceur limite l'accès au poste, mais un démarrage direct avec `docker compose` ouvre ces ports sur le réseau local.
- **Action corrective, responsable et échéance :** pour la soutenance, utiliser uniquement le lanceur (Hind, 26 décembre). Avant tout usage réel, ajouter une authentification à MQTT et à MLflow ; cette action est hors du périmètre de la remise.

## 6. Contributions individuelles

| Étudiant | Contribution de développement | Contribution de déploiement | Preuve personnelle | Ce qu'il/elle expliquera à l'oral |
|---|---|---|---|---|
| Asmaa EL RHERARI | Audit des données, cible, protocoles, modèle C1, évaluation unique, première API avec agent et GMAO simulée, étude du temps avant réparation | Restauration vérifiée du modèle, recette Windows du 17/12 et mesure du délai | `621ee14`, `44b1416`, `8319eb2`, `dad70a0` ; demandes n° 3, 8 et 12 | Pourquoi l'AP, comment les fuites ont été évitées, ce que C1 permet ou non de conclure |
| Ismail FAIDA | Chaîne synthétique initiale, ingestion contrôlée, scoreur, explication SHAP, service agent | Docker Compose, MQTT, TimescaleDB, Grafana, intégration continue | `da3b72b`, `6ddb98c`, `5a0084d` | Le trajet d'un relevé, du message MQTT au score |
| Hind HILAL | Refonte de l'interface, registre des décisions, règles contre les doublons et les propositions dépassées | Lanceur, installateur Windows, intégration des branches, recette finale du 22/12 | `013a423`, `7bdab00`, `f897417`, `241274f` ; demandes n° 4, 7, 10 et 11 | Le parcours jusqu'à l'ordre, la validation humaine et l'installation |

Des assistants de code (Claude Code et Codex) ont aussi été utilisés. Leurs commits sont visibles dans l'historique Git, et l'équipe reste responsable de l'ensemble.

## 7. Blocages, décisions et demandes d'aide

| Blocage / question | Impact | Tentatives déjà réalisées et résultats | Aide ou décision attendue | Responsable / échéance |
|---|---|---|---|---|
| La version finale n'est pas dans `main` | Le dépôt affiche une version plus ancienne que celle de la démonstration | Demande n° 14 ouverte, contrôles automatiques réussis, sans conflit | Relecture et accord des trois membres | Les trois, 25/12 |
| Installation non essayée sur un poste vierge | Un prérequis oublié pourrait bloquer le jury | Installation réussie le 22/12 sur le poste de Hind, avec l'image Docker déjà en cache | Un second poste pour l'essai | Hind, 25/12 |
| Mémoire insuffisante au lancement | Quatre essais d'installation arrêtés par le contrôle de mémoire | Seuil de 1 536 Mio maintenu ; réussite après libération de mémoire | Aucune ; fermer les autres applications avant la soutenance | Hind, 26/12 |
| Budget de 10 % d'alertes choisi par l'équipe | Six réparations sur dix environ ne sont pas signalées | Autres budgets étudiés en développement : 20 % de véhicules examinés donneraient un rappel de 0,68 et une précision de 0,09 | Question à l'enseignant : cette convention convient-elle, ou faut-il privilégier le rappel ? | Asmaa, prochain suivi |

| Décision prise | Alternatives examinées | Justification | Conséquence sur le projet |
|---|---|---|---|
| Utiliser des données réelles | Données synthétiques | Demande de l'encadrant | La chaîne synthétique reste testée, mais n'alimente plus l'application |
| Prédire une réparation dans les 48 pas | Détection d'anomalies | Aucune période saine n'est identifiée dans les données | Le profil sain a été abandonné |
| Agent à règles, sans LLM | Agent appuyé sur un LLM | Même situation, même action ; décision vérifiable ; aucune donnée envoyée à un tiers | L'agent ne traite que les cas prévus |
| Garder C1 | Régression logistique, variante régularisée | Règle de choix écrite avant les calculs | Modèle et seuil figés |
| Simuler la GMAO | Odoo | Un serveur de plus n'aurait rien prouvé sur la règle d'approbation | Aucun atelier réel ne reçoit les ordres |

## 8. Plan jusqu'au prochain suivi

> Répartition proposée, à confirmer par l'équipe.

| Priorité | Tâche | Volet : développement / déploiement | Responsable | Échéance | Critère de réussite et preuve prévue |
|---|---|---|---|---|---|
| 1 | Relire et fusionner la demande n° 14 | Développement | Les trois | 25/12 | Contrôles réussis sur `main` ; lien de l'exécution |
| 2 | Installer l'application depuis une copie neuve du dépôt | Déploiement | Hind | 25/12 | Huit services sains, 46 relevés, 46 scores ; capture datée |
| 3 | Publier l'étiquette Git de la version rendue | Déploiement | Ismail | 26/12 | Étiquette visible sur GitHub, sur le commit remis |
| 4 | Répéter la démonstration avec les deux véhicules | Déploiement | Les trois | 26/12 | Scénario de la section 4.1 joué sans erreur, chronométré |
| 5 | Relire les chiffres du rapport et de ce journal | Développement | Asmaa | 25/12 | Chaque valeur retrouvée dans le fichier cité |

## 9. Retour de l'enseignant et prise en compte

- **Observations de l'enseignant :** à compléter après le suivi
- **Corrections demandées :** à compléter après le suivi. Demande déjà reçue pendant le projet : utiliser des données réelles et un modèle entraîné par l'équipe.
- **Actions retenues par le groupe :** pour cette demande, passage à SCANIA Component X et entraînement de C1, terminés le 13 décembre
- **Vérification au suivi suivant :** à compléter après le suivi. Pour la demande ci-dessus : réalisé, voir le [bilan scientifique](SCANIA_BILAN.md).

## 10. Vérification avant remise

- [x] La date, les membres et la version présentée sont renseignés.
- [x] Le développement et le déploiement sont distingués.
- [x] Chaque résultat annoncé possède une preuve accessible à l'enseignant.
- [x] Les mesures indiquent leur protocole et leurs conditions.
- [x] Les blocages décrivent les tentatives déjà effectuées.
- [x] Chaque membre a une contribution identifiable.
- [x] Les prochaines tâches ont un responsable, une échéance et un critère de réussite.
- [ ] Les secrets et les données personnelles ont été retirés des preuves. *(aucun secret dans ce journal ; captures liées à relire par l'équipe)*
