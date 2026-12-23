# Fiche de cadrage du projet

**Cours** : Développement et déploiement d'applications intelligentes **Projet d'agent IA**

> **Note de l'équipe.** Cette fiche a été complétée le 23 décembre 2026, une fois l'essentiel du projet réalisé. Elle décrit donc le projet tel qu'il existe, avec ses résultats et ses écarts, et non une intention de départ. Les dates viennent de l'historique Git. La version finale se trouve dans la [demande de fusion n° 14](https://github.com/IsmailFD478/predictive-maintenance-agent/pull/14), pas encore fusionnée dans `main` à cette date.

---

## 1. Identification du groupe

Le modèle prévoit un binôme ; notre équipe compte trois membres, une colonne a donc été ajoutée.

|  | Membre 1 | Membre 2 | Membre 3 |
| :---- | :---- | :---- | :---- |
| Nom | EL RHERARI | FAIDA | HILAL |
| Prénom | Asmaa | Ismail | Hind |
| Adresse courriel | asmaa.elrherari@emsi-edu.ma | ismail.faida@emsi-edu.ma | hind.hilal@emsi-edu.ma |
| Groupe / Section | Équipe 21, section *(à compléter)* | Équipe 21, section *(à compléter)* | Équipe 21, section *(à compléter)* |

**Établissement** : École Marocaine des Sciences de l'Ingénieur (EMSI), Intelligence artificielle et Data Science
**Encadrant** : A. Larhlimi
**Dépôt** : <https://github.com/IsmailFD478/predictive-maintenance-agent>

---

## 2. Projet choisi

- **Numéro du projet** : 21
- **Intitulé du projet** : Agent de maintenance prédictive
- **Type** : ☐ Informatique (1 à 20)  ☑ Industriel (21 à 40)
- **Catégorie** : Maintenance industrielle

---

## 3. Descriptif proposé

**Problème à résoudre**

Un atelier ne peut pas examiner tous les camions d'un parc à la fois. Intervenir trop tard immobilise un véhicule ; intervenir trop tôt occupe l'atelier pour rien. Le projet aide à choisir les véhicules à inspecter d'abord, à partir des données réelles SCANIA Component X.

**Utilisateurs cibles**

Le responsable de maintenance d'un parc, qui n'est pas spécialiste des données, et l'approbateur habilité à créer un ordre de travail.

**Fonctionnalités principales de l'agent**

1. Attribuer à chaque relevé un score de risque de réparation dans les 48 pas de temps suivants.
2. Expliquer ce score par ses principaux facteurs (SHAP).
3. Proposer une inspection, avec une priorité et un créneau libre de l'atelier.
4. Créer un ordre de travail simulé, uniquement après validation humaine, et conserver la décision.

**Périmètre retenu pour le cours**

| Inclus dans le projet | Exclu du projet (hors périmètre) |
| :---- | :---- |
| Relevés réels rejoués par MQTT | Collecte en direct sur des camions |
| Modèle entraîné par l'équipe | Modèle préentraîné ou modèle de langage |
| Agent LangGraph à règles vérifiables | Décision de maintenance automatique |
| GMAO simulée, avec droits séparés | Connexion à une GMAO réelle (Odoo) |
| Interface web, Grafana, Docker | Hébergement public et tenue en charge |
| Estimation expérimentale du temps avant réparation | Annonce d'une durée de vie fiable ou d'une panne certaine |

---

## 4. Dataset

| Élément | Réponse |
| :---- | :---- |
| Nom du fichier CSV joint ou lien | SCANIA Component X, version 2 : <https://doi.org/10.5878/jvb5-d390>. Fichier principal : `train_operational_readouts.csv`. Trop volumineux pour Git ; la liste des neuf CSV et leurs empreintes SHA-256 sont dans [`scania-source-manifest.json`](scania-source-manifest.json). |
| Source (site, organisme, génération propre) | Données réelles anonymisées publiées par SCANIA, diffusées par le Swedish National Data Service (SND) |
| Taille approximative (lignes, colonnes, Mo) | Neuf CSV, environ 1 650 Mo. Fichier principal : 107 colonnes, environ 1 220 Mo, 23 550 véhicules. Partie utilisée pour le développement : 945 957 relevés de 19 840 véhicules. |
| Licence ou conditions d'utilisation | CC BY 4.0 : réutilisation permise en citant la source |
| Format des données (CSV, JSON, PDF, logs, images) | CSV |

**Description des colonnes ou champs principaux**

| Colonne / Champ | Type | Description | Exemple de valeur |
| :---- | :---- | :---- | :---- |
| `vehicle_id` | Entier | Identifiant anonyme du véhicule | `0` |
| `time_step` | Décimal | Instant du relevé, en pas de temps anonymisés (ce ne sont pas des heures) | `11.2` |
| `171_0`, `666_0`, `427_0`, `837_0`, `309_0`, `835_0`, `370_0`, `100_0` | Décimal | Huit compteurs cumulatifs anonymisés | `171_0 = 167985.0` |
| `167_*`, `272_*`, `291_*`, `158_*`, `459_*`, `397_*` | Décimal | 97 classes appartenant à six histogrammes anonymisés | `167_0 = 4110.0` |
| `length_of_study_time_step` (`train_tte.csv`) | Décimal | Durée de suivi du véhicule, ou instant de la réparation | Valeur en pas de temps |
| `in_study_repair` (`train_tte.csv`) | Binaire | 1 si le composant X a été réparé pendant le suivi, 0 sinon | `1` |

**Cible construite par l'équipe (`target48`)** : un instant est positif si une réparation suit dans les 48 pas, négatif si le suivi se poursuit au moins 48 pas sans réparation, et exclu si le suivi s'arrête avant.

**Si les données sont générées ou simulées, décrivez la méthode :**

Les données du projet ne sont pas générées. Ce sont des relevés réels, simplement **rejoués** dans l'ordre par MQTT pour reproduire une arrivée continue. Le dépôt garde aussi un générateur synthétique (six machines, défauts injectés, graine enregistrée) qui a servi au début du projet. Il reste testé, mais n'alimente ni le modèle ni la démonstration.

---

## 5. Proposition de maquette

### 5.1 Interface et flux d'interaction

**Type d'interface** : ☑ Application web  ☐ Interface en ligne de commande  ☑ API  ☐ Chatbot (Slack, Teams, etc.)  ☑ Tableau de bord  ☐ Autre :

**Écrans ou étapes principales**

| Écran / Étape | Ce que l'utilisateur fait (entrée) | Ce que l'agent renvoie (sortie) |
| :---- | :---- | :---- |
| 1. Véhicule | Choisit un véhicule du parc | Nombre de relevés, premier et dernier instants, valeurs manquantes |
| 2. Analyse | Lance l'analyse | Score, seuil, alerte ou surveillance, principaux facteurs SHAP |
| 3. Proposition | Saisit les disponibilités, la date limite et le jeton de l'agent | Action proposée, priorité, premier créneau compatible, dossier en attente |
| 4. Validation | Saisit son jeton d'approbateur et valide la proposition | Ordre de travail simulé `MOCK-…`, ou refus expliqué |
| 5. Registre des décisions | Filtre et consulte l'historique | Décision, auteur, date et ordre associé |

**Lien ou fichier de la maquette** : captures de l'application, prises pendant le projet. L'interface a évolué depuis.

- Interface web : [`captures/scania-c1-windows.png`](captures/scania-c1-windows.png)
- Tableau de bord Grafana : [`captures/scania-grafana-windows.png`](captures/scania-grafana-windows.png)

![Interface web : véhicule, analyse du risque, proposition et validation](captures/scania-c1-windows.png)

### 5.2 Schéma d'architecture de l'agent

```mermaid
flowchart TD
    CSV[(CSV SCANIA<br/>relevés réels)] --> R[Replay MQTT]
    R --> M[Mosquitto]
    M --> I[Ingestion contrôlée]
    I --> DB[(TimescaleDB<br/>relevés, scores, suivi)]
    ML[MLflow<br/>modèle C1 vérifié] --> S[Scoreur C1 + SHAP]
    DB <--> S
    DB <--> SA[Service agent]
    CAL[Calendrier de l'atelier] --> SA
    SA -->|jeton de l'agent| API[API FastAPI]
    ML --> API
    U[Responsable de maintenance] <--> UI[Interface web]
    UI <--> API
    API --> G[Agent LangGraph<br/>évaluer, expliquer, prioriser,<br/>planifier, préparer]
    G --> P[Proposition en attente]
    P --> V{Validation humaine<br/>jeton de l'approbateur}
    V -->|accord| O[(GMAO simulée SQLite<br/>ordre de travail)]
    V -->|refus| H[Décision conservée<br/>sans ordre]
    DB --> GR[Grafana]
```

**Explication du schéma**

Les relevés réels sont publiés par MQTT, contrôlés par l'ingestion, puis stockés dans TimescaleDB. Le scoreur note chaque nouveau relevé avec le modèle C1, chargé depuis MLflow après contrôle de son empreinte, et enregistre les facteurs SHAP.

Lorsqu'un véhicule passe au-dessus du seuil, le service agent appelle l'API. Celle-ci exécute un graphe LangGraph de cinq étapes, linéaire et sans boucle. L'interface web peut demander la même proposition à la main.

Le schéma ne comporte **ni LLM ni base vectorielle** : l'agent applique des règles écrites dans le code, sur des données numériques. Aucun chemin ne relie directement la proposition à l'ordre de travail. Il faut toujours passer par une personne, dont le jeton est distinct de celui de l'agent.

---

## 6. Technologies et outils

### 6.1 Développement

| Catégorie | Outil ou technologie choisi | Justification du choix |
| :---- | :---- | :---- |
| Langage de programmation | Python 3.12 ; HTML, CSS et JavaScript pour l'interface | Un seul langage pour les données, le modèle, l'agent et l'API ; interface sans ressource externe |
| Framework d'agents (LangChain, LlamaIndex, CrewAI, AutoGen, etc.) | LangGraph | Étapes explicites, tracées et testables une par une ; fonctionne sans LLM |
| Modèle LLM (fournisseur et modèle) | Aucun. Modèle C1 entraîné par l'équipe : `HistGradientBoostingClassifier` de scikit-learn 1.8.0 | Un modèle propre et des données réelles étaient demandés ; données numériques ; aucun coût ni envoi à un tiers |
| Base vectorielle (si RAG) | Non utilisée | Aucun document à rechercher, donc pas de RAG |
| Bibliothèques principales | pandas, NumPy, scikit-learn, SHAP, FastAPI, Pydantic, paho-mqtt, psycopg, MLflow | Préparation, modèle, explication exacte des arbres, validation des entrées, messagerie et suivi des versions |
| Outils de test | pytest, Ruff | Tests unitaires et d'intégration séparés ; style et format contrôlés |
| Gestion de version (Git, plateforme) | Git et GitHub ; DVC et MLflow pour les données et les modèles | Branches et demandes de fusion ; données et modèles tracés hors de Git |

### 6.2 Déploiement

| Catégorie | Outil ou technologie choisi | Justification du choix |
| :---- | :---- | :---- |
| Conteneurisation (Docker, etc.) | Docker et Docker Compose, huit services permanents | Même installation sur chaque poste, contrôle de santé par service |
| Hébergement (cloud, serveur, local) | Local, sur un ordinateur avec Docker Desktop | Aucun coût ; suffisant pour une démonstration ; données gardées sur le poste |
| CI/CD | GitHub Actions : style, tests, paquet Python, configuration Compose et image Docker | Contrôle à chaque envoi et demande de fusion ; le déploiement reste lancé à la main |
| Monitoring et journalisation | Grafana, journaux des services, table des rejets d'ingestion | État du parc lisible sans écran supplémentaire ; chaque rejet garde son motif |
| Gestion des secrets et clés API | Fichiers locaux exclus de Git (dont `.env`), jetons générés sur le poste, empreintes côté serveur | Aucun secret versionné ; droits de l'agent et de l'approbateur séparés |
| Exposition de l'application (API, interface web) | FastAPI et interface `/ui`, sur `127.0.0.1` | Un seul point d'entrée, non exposé au réseau |

---

## 7. Répartition des tâches et calendrier

Dates de décembre 2026, d'après les commits. La dernière ligne va jusqu'à la remise prévue.

| Étape | Responsable | Date de début | Date de fin | Livrable |
| :---- | :---- | :---- | :---- | :---- |
| Cadrage et choix des données | Les trois | 07/12 | 12/12 | [Brief du projet](PROJET_MAINTENANCE_PREDICTIVE.md), puis cette fiche |
| Préparation du dataset | Asmaa (SCANIA), Ismail (chaîne synthétique initiale) | 08/12 | 13/12 | Cible à 48 pas, découpage par véhicule, manifeste des fichiers |
| Développement du cœur de l'agent | Asmaa (modèle C1, première API avec agent), Ismail (service agent, SHAP) | 12/12 | 17/12 | Modèle C1 gelé, graphe LangGraph |
| Intégration des outils et de la mémoire | Ismail (MQTT, TimescaleDB, calendrier), Hind (transactions, cohérence des décisions) | 16/12 | 19/12 | [Chaîne commune](INTEGRATION_SCANIA.md) |
| Interface utilisateur | Asmaa (première page), Hind (refonte et registre des décisions) | 14/12 | 22/12 | Interface `/ui` et [Decision Center](DECISION_CENTER_HIND.md) |
| Tests et évaluation | Les trois | 13/12 | 22/12 | [Évaluation unique de C1](SCANIA_BILAN.md), recette Windows |
| Conteneurisation et déploiement | Ismail (Docker Compose, CI), Hind (lanceur et installateur Windows) | 08/12 | 22/12 | Pile Docker et [guide de déploiement](SCANIA_DEPLOYMENT.md) |
| Documentation et présentation | Les trois | 12/12 | 26/12 | Rapport, guides et soutenance |

---

## 8. Questionnaire de cadrage

### Compréhension du besoin

**Q1. Quel problème concret votre agent résout-il, et comment ce problème est-il traité aujourd'hui sans agent IA ?**

L'agent aide un atelier à décider quels camions inspecter d'abord, alors que ses créneaux sont limités. Sans lui, deux pratiques dominent. La maintenance corrective répare après la panne, avec une immobilisation non prévue. La maintenance préventive suit un calendrier fixe et remplace parfois des pièces encore bonnes. Dans les deux cas, les relevés du véhicule servent peu à la décision : avec 105 mesures par relevé, une personne ne peut pas les comparer à la main sur tout un parc. Notre agent transforme ces relevés en un classement, une explication et une proposition d'inspection.

**Q2. Qui est l'utilisateur final de votre agent, et comment interagit-il avec lui au quotidien ?**

L'utilisateur principal est le responsable de maintenance d'un parc de camions. Il ouvre l'interface web, choisit un véhicule, puis lit son score et les facteurs qui l'expliquent. Si le seuil est dépassé, il examine l'inspection proposée et son créneau. Un approbateur, qui peut être la même personne, valide ensuite avec son propre jeton. L'historique permet de retrouver plus tard qui a décidé et quand. Grafana complète l'interface avec une vue de tout le parc. Cet usage est celui que nous visons : l'application n'a pas été essayée dans un atelier réel.

**Q3. Quelle valeur ajoutée apporte l'agent par rapport à une solution classique (script, règles fixes, recherche manuelle) ?**

Un seuil fixé sur une seule mesure ne tient pas compte des 105 mesures ni de leur évolution. Le modèle C1 combine 422 variables calculées à partir de l'historique. Sur 3 710 véhicules réservés, il classe environ 4,4 fois mieux que le hasard (précision moyenne de 0,129 contre 0,029). En développement, il dépasse aussi une régression logistique (0,152 contre 0,109). L'agent ajoute ce qu'un simple script de score ne fait pas : il explique, cherche un créneau, prépare le dossier et suit la décision. L'apport reste limité, car le modèle manque environ six réparations sur dix. C'est une aide au tri et non une décision automatique.

### Raisonnement et comportement de l'agent

**Q4. Quelles sont les entrées de l'agent et quelles sorties produit-il ? Donnez un exemple complet d'interaction.**

En entrée, l'agent reçoit l'identifiant du véhicule, l'historique de ses relevés, les créneaux de l'atelier et une date limite fixée par une personne. En sortie, il produit une action, un diagnostic, une priorité, un créneau et un dossier en attente de validation.

Exemple obtenu avec le véhicule 29151, qui appartient au jeu de démonstration :

1. **Entrée** : douze relevés, du pas 4,8 au pas 69,8, et un créneau libre le 28 décembre 2026 de 10 h à 11 h.
2. **Évaluation** : le score vaut 0,791 pour un seuil de 0,657. Le véhicule est donc en alerte.
3. **Explication** : les trois premiers facteurs sont l'âge (+0,674), la moyenne récente de `459_9` (+0,301) et la dernière valeur de `837_0` (+0,213).
4. **Proposition** : `INSPECTION_REVIEW`, priorité `NORMAL`, créneau du 28 décembre à 10 h, statut `PENDING_HUMAN_APPROVAL`.
5. **Validation** : l'approbateur accepte avec son jeton, et l'ordre simulé `MOCK-351f166762c615ef` est créé.

Ce véhicule a servi à l'entraînement : l'exemple montre le fonctionnement, pas la performance.

**Q5. Quelles décisions l'agent prend-il de façon autonome, et quels outils externes appelle-t-il pour y parvenir (recherche, base de données, exécution de code, API) ?**

L'agent choisit seul entre trois actions : surveiller, proposer une inspection ou demander une revue des données lorsque le relevé est incomplet. Il fixe aussi la priorité et retient le premier créneau libre avant la date limite. Il s'appuie sur la fonction de score C1, l'explication SHAP, TimescaleDB pour l'historique, le calendrier de l'atelier et l'API de la GMAO simulée. Tous ces outils sont fixés dans le code ; l'agent ne peut pas en appeler d'autres. Il ne peut pas approuver sa propre proposition : l'API répond par un refus (HTTP 403). La cause mécanique et les pièces restent à déterminer par le technicien.

**Q6. Quel type de mémoire votre agent utilise-t-il (contexte de conversation, mémoire à long terme, base vectorielle) et pourquoi ?**

Il n'y a pas de mémoire de conversation, car l'utilisateur ne dialogue pas en langage naturel avec l'agent. Pendant une exécution, l'état du graphe LangGraph transporte le score, le diagnostic, la priorité et le créneau d'une étape à l'autre. La mémoire à long terme repose sur deux bases. TimescaleDB conserve les relevés, les scores et le suivi des propositions, ce qui évite de proposer deux fois la même alerte. SQLite conserve les dossiers et les ordres, avec leur auteur et leur date. Une base vectorielle serait inutile : les données sont numériques et se retrouvent par véhicule et par instant.

### Données

**Q7. Décrivez la qualité de vos données : valeurs manquantes, bruit, déséquilibre, biais potentiels. Quelles étapes de préparation sont prévues ?**

Les valeurs manquantes sont rares : 0,296 % des cellules de développement, dont 77 % environ dans deux histogrammes. Les écarts entre relevés sont irréguliers, et sept baisses inattendues ont été observées sur un compteur cumulatif. Le déséquilibre est fort, avec 2,9 % de positifs dans le jeu réservé. De plus, 18,05 % des instants n'ont pas d'issue connue, car le suivi s'arrête trop tôt. L'âge du véhicule constitue un biais possible, car il est très lié au score.

La préparation suit cinq étapes : contrôle des empreintes SHA-256, découpage par véhicule, construction de la cible en excluant les instants indéterminés, calcul de 422 variables à partir du passé seulement, puis remplacement des valeurs absentes par une moyenne apprise sur l'entraînement. Les fichiers d'origine ne sont jamais modifiés. Le détail figure dans le [rapport de qualité](SCANIA_QUALITE_DONNEES.md).

**Q8. Quelles sont les limites de votre dataset, et comment ces limites influencent-elles les résultats attendus de l'agent ?**

Les capteurs sont anonymisés : l'agent peut nommer les signaux qui ont compté, mais pas une cause mécanique ni une pièce à commander. Les pas de temps le sont aussi, donc 48 pas ne peuvent pas être convertis en heures ou en jours. Les réparations sont rares : le jeu réservé n'en compte que 108, ce qui donne un intervalle de confiance large. Les données concernent un seul composant d'un seul constructeur, et rien ne prouve que le modèle fonctionnerait ailleurs. Enfin, une absence de réparation observée ne prouve pas qu'un véhicule est sain. Pour ces raisons, l'agent affiche un score de risque, et non une probabilité ou une date de panne.

### Architecture et choix techniques

**Q9. Justifiez le choix de votre framework d'agents et de votre modèle LLM. Quelles alternatives avez-vous écartées et pourquoi ?**

Nous avons retenu LangGraph parce que chaque étape est une fonction distincte, tracée et testable. Le brief initial prévoyait un LLM. Nous l'avons écarté : les règles sont peu nombreuses, la même situation doit toujours donner la même action, et aucune donnée ne doit partir chez un tiers. Le raisonnement numérique vient du modèle C1, entraîné par l'équipe.

Autres options écartées : la régression logistique, moins précise en développement ; la détection d'anomalies, qui suppose des périodes saines identifiées, absentes des données ; et Odoo, qui aurait ajouté un serveur sans mieux démontrer la règle d'approbation. En contrepartie, l'agent ne traite que les situations prévues par ses règles.

**Q10. Comment votre architecture gère-t-elle les erreurs (outil indisponible, réponse du LLM incohérente, données manquantes) ?**

- **Service indisponible** : l'ingestion, le scoreur et l'agent échangent par TimescaleDB et reprennent le travail en attente après une interruption. L'arrêt de cette base suspend en revanche toute la chaîne.
- **Modèle absent ou modifié** : l'API refuse de démarrer si le nom, la version, l'empreinte ou le seuil ne correspondent pas. Aucun modèle de remplacement n'est chargé en silence.
- **Réponse incohérente d'un LLM** : ce cas n'existe pas ici. L'équivalent est une explication fausse ; la somme des contributions SHAP est donc vérifiée à chaque calcul.
- **Données manquantes ou invalides** : un message invalide est rejeté et son motif enregistré. Un relevé incomplet mène à une revue des données, pas à une inspection.
- **Aucun créneau libre** : l'agent demande une planification humaine.
- **Proposition dépassée ou expirée** : l'approbation est refusée.

### Déploiement

**Q11. Décrivez l'environnement de déploiement cible. Comment un utilisateur accède-t-il à l'agent une fois déployé ?**

La cible est un ordinateur local avec Docker Desktop ; la recette finale a été faite sous Windows 11. Un lanceur vérifie le paquet privé contenant le modèle et les données de démonstration, génère les secrets, démarre les huit services et attend qu'ils soient sains. L'utilisateur ouvre ensuite <http://127.0.0.1:18002/ui> dans son navigateur. Grafana est disponible sur le port 13000 et MLflow sur le port 15001. Ces adresses ne fonctionnent que sur le poste installé : il n'existe pas d'adresse publique. Un installateur graphique Windows accompagne la version finale.

**Q12. Quels sont les coûts d'exploitation attendus (appels au LLM, hébergement, stockage) et comment comptez-vous les maîtriser ? Que se passe-t-il si le nombre d'utilisateurs augmente ?**

Il n'y a aucun coût d'appel à un LLM. L'hébergement est local et les logiciels utilisés ne demandent aucun abonnement. Les ressources nécessaires sont la mémoire du poste (environ 4 Go libres conseillés) et le stockage (environ 1,65 Go pour les CSV complets, inutiles pour la seule démonstration). Le modèle s'exécute sur le processeur, sans carte graphique.

La tenue en charge n'a pas été mesurée. Si le nombre d'utilisateurs augmentait, la première limite serait probablement SQLite, qui n'accepte qu'une écriture à la fois. Il faudrait déplacer les ordres vers PostgreSQL, multiplier les instances de l'API et du scoreur, puis héberger l'ensemble sur un serveur, avec un coût à estimer à ce moment-là.

### Évaluation

**Q13. Quelles métriques utiliserez-vous pour évaluer votre agent (exactitude, pertinence des réponses, temps de réponse, taux de résolution) et quel est votre critère de réussite ?**

La mesure principale est la précision moyenne (AP), adaptée à un événement rare. L'exactitude serait trompeuse : ne jamais alerter donnerait environ 97 % de bonnes réponses.

| Mesure | Critère | Résultat |
| :---- | :---- | :---- |
| Précision moyenne, 3 710 véhicules réservés | Intervalle entièrement au-dessus du hasard (0,029) | 0,129, IC à 95 % [0,094 ; 0,189] : atteint |
| Part de véhicules signalés | Environ 10 % | 10,86 % (403 véhicules) : atteint |
| Rappel au seuil | Aucun critère fixé | 40,7 % (44 réparations sur 108) |
| Précision au seuil | Aucun critère fixé | 10,9 % (44 alertes sur 403) |
| Relevés notés, six véhicules | Tous | 46 sur 46 : atteint |
| Ordres créés sans accord humain | Zéro | Zéro lors des essais : atteint |
| Délai entre la publication et le score | Aucun critère fixé | Médiane de 7,6 s, 95ᵉ centile de 11,4 s |
| Temps avant réparation (erreur de Brier moyenne) | Inférieure à la référence, 0,0178 | 0,0180 : non atteint, module resté expérimental |

L'évaluation sur les véhicules réservés a eu lieu une seule fois, le 13 décembre 2026, avec un modèle et un seuil figés avant. Elle ne sera pas rejouée.

**Q14. Quels tests prévoyez-vous (tests unitaires, scénarios de bout en bout, jeu de questions de référence) et comment seront-ils automatisés ?**

Les tests unitaires vérifient la cible, les variables, les messages, les droits et les règles de l'agent. Les tests d'intégration utilisent les vrais services MQTT et TimescaleDB. Des scénarios de bout en bout suivent le parcours dans un navigateur, du choix du véhicule à l'ordre de travail. Le jeu de questions de référence est remplacé par les véhicules réservés, car l'agent ne répond pas à des questions.

Lors de la recette du 22 décembre sur la version finale (commit `f19e95c`), 322 tests unitaires et 9 tests d'intégration ont réussi ; un test d'intégration a été ignoré, faute d'un ancien modèle synthétique. GitHub Actions lance le style et les tests unitaires à chaque envoi. Les tests qui demandent les services, les données ou le modèle restent lancés sur un poste, car ces fichiers ne sont pas dans Git.

### Risques

**Q15. Identifiez les principaux risques de votre projet (hallucinations, sécurité, fuite de données, éthique, dépendance aux API externes) et décrivez les mesures prévues pour chacun.**

| Risque | Mesures prises | Ce qui reste |
| :---- | :---- | :---- |
| Hallucinations | Aucun LLM ; règles fixes ; explication calculée et contrôlée | Un facteur SHAP peut être pris à tort pour une cause |
| Mauvaise lecture du score | Mention « score non calibré, ce n'est pas une probabilité » dans l'interface | Le score doit être expliqué aux utilisateurs |
| Réparations manquées et fausses alertes | Validation humaine ; limites publiées avec les résultats | 64 réparations sur 108 non signalées ; environ huit alertes sur neuf sans réparation dans les 48 pas |
| Sécurité | Jetons séparés pour proposer et approuver ; entrées à schéma strict ; ports limités au poste par le lanceur | Le courtier MQTT accepte les connexions anonymes : à fermer avant un usage réel |
| Fuite de données | Véhicules anonymes ; secrets et modèles hors de Git ; aucun envoi à un tiers | Le nom de l'approbateur est conservé : durée de conservation à définir |
| Éthique et responsabilité | Aucun ordre sans personne identifiée ; décision tracée | L'utilisateur pourrait suivre le score sans l'examiner |
| Dépendance aux API externes | Aucune API externe en fonctionnement ; bibliothèques Python verrouillées | Internet est nécessaire à la première installation ; certaines images Docker ne sont pas figées |

---

## 9. Liste de vérification avant de remettre

- [x] Le fichier est nommé selon la convention `NomBinome_ProjetXX.md`
- [ ] Les informations des membres et le groupe sont renseignés *(section à compléter)*
- [ ] Le numéro et l'intitulé du projet correspondent exactement à la liste officielle *(à comparer avec `projets-agents-ia.md`)*
- [x] Le descriptif fait entre 150 et 300 mots et précise le périmètre
- [x] Le dataset est joint (CSV) ou le lien est fonctionnel, avec description des colonnes
- [x] La maquette est incluse (lien ou image) ainsi que le schéma d'architecture
- [x] Les deux tableaux de technologies (développement et déploiement) sont remplis avec justifications
- [x] La répartition des tâches et le calendrier sont complétés
- [x] Les 15 questions ont reçu une réponse détaillée
- [ ] Le document a été relu par tous les membres de l'équipe
