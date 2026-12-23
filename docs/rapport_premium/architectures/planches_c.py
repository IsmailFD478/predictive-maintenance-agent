"""Schémas 13 à 18 : sécurité, déploiement, installateur, MLOps, CI/CD, contributions."""

# ruff: noqa: E501
from engine import BLUE, LINE, NAVY, RED, SLATE, TEAL, Diagram
from planches_a import legend


def securite():
    d = Diagram("13_securite_transactions", 920, 800)
    d.box(
        "ag",
        14,
        14,
        420,
        92,
        "Jeton de l'agent",
        "proposer, relire les dossiers, annuler\nne permet pas d'approuver : 403",
        "grey",
    )
    d.box(
        "hu",
        486,
        14,
        420,
        92,
        "Jeton personnel de l'approbateur",
        "approuver, refuser, consulter le registre\nle serveur ne garde que son empreinte SHA-256",
        "navy",
    )
    d.raw(
        f'<path d="M224 106 V150" stroke="{RED}" stroke-width="1.8"/><path d="M214 150 l20 20 m0 -20 l-20 20" stroke="{RED}" stroke-width="4"/>'
    )
    d.text(246, 166, "refusé à l'approbation", 14, 600, "#8E0C21")
    d.box(
        "id",
        486,
        140,
        420,
        60,
        "Identité fixée par le serveur",
        "un nom déclaré différent est refusé",
        "card",
        size=15,
    )
    d.link("hu.b", "id.t", kind="human")
    d.box(
        "ts",
        14,
        208,
        300,
        62,
        "TimescaleDB",
        "dernier relevé du véhicule, sinon 503",
        "blue",
        size=14.5,
        r=4,
    )
    d.link((696, 200), (696, 296), "", "human")
    d.link("ts.r", (640, 296), "", "data", via=[(640, 239)])
    d.zone(
        14,
        296,
        892,
        372,
        "Une seule transaction SQLite, BEGIN IMMEDIATE",
        "#F7FAFD",
        BLUE,
        icon="sqlite",
    )
    checks = [
        ("Le dossier existe", "404", RED),
        ("Un ordre existe déjà : le renvoyer", "200", TEAL),
        ("Le dossier n'est ni rejeté, ni annulé, ni expiré", "409", RED),
        ("Aucun relevé plus récent n'est arrivé", "409", RED),
        ("Le créneau n'a pas commencé", "409", RED),
        ("Inspection demandée, avec un créneau futur", "409", RED),
        ("La même inspection n'est pas déjà approuvée", "409", RED),
        ("La baie est libre sur ce créneau", "409", RED),
    ]
    for i, (t, code, col) in enumerate(checks):
        x, y = 34 + (i // 4) * 436, 340 + (i % 4) * 60
        k = d.box(f"c{i}", x, y, 416, 48, "", "", "card", r=4)
        d.nodes.pop(k)
        d.raw(f'<circle cx="{x + 24}" cy="{y + 24}" r="13" fill="{NAVY}"/>')
        d.text(x + 24, y + 29, str(i + 1), 14.5, 600, "#fff", "middle")
        d.text(x + 46, y + 29, t, 14, 400, NAVY)
        d.raw(f'<rect x="{x + 372}" y="{y + 13}" width="36" height="22" rx="4" fill="{col}"/>')
        d.text(x + 390, y + 29, code, 13, 600, "#fff", "middle")
    for x in (242, 678):
        for i in range(3):
            d.raw(
                f'<path d="M{x} {388 + i * 60} v11" stroke="{SLATE}" stroke-width="1.6" marker-end="url(#full-475569)"/>'
            )
    d.raw(
        f'<path d="M450 544 h10 V364 h9" fill="none" stroke="{SLATE}" stroke-width="1.6" marker-end="url(#full-475569)"/>'
    )
    d.box(
        "ins",
        34,
        594,
        852,
        56,
        "Écriture de l'ordre et passage du dossier à « approuvé », ensemble ou pas du tout",
        "",
        "teal",
        r=4,
        size=15,
    )
    d.link((678, 568), (678, 594), kind="human")
    d.box(
        "r1",
        14,
        708,
        280,
        78,
        "Idempotence",
        "huit approbations simultanées, un seul ordre",
        "card",
    )
    d.box(
        "r2",
        320,
        708,
        280,
        78,
        "Déduplication",
        "une inspection par relevé et par véhicule",
        "card",
    )
    d.box(
        "r3", 626, 708, 280, 78, "Trace", "auteur et date gardés, y compris pour un refus", "card"
    )
    for x, k in ((154, "r1"), (460, "r2"), (766, "r3")):
        d.link((x, 668), f"{k}.t", kind="plain")
    return d


def docker():
    d = Diagram("14_deploiement_docker", 1380, 850)
    d.raw(
        f'<path d="M14 26 l12 -12 h1340 l-12 12 z" fill="#fff" stroke="{NAVY}" stroke-width="1.4"/><path d="M1354 26 l12 -12 v776 l-12 12 z" fill="{NAVY}" fill-opacity=".18" stroke="{NAVY}" stroke-width="1.4"/><rect x="14" y="26" width="1340" height="776" fill="#FBFCFE" stroke="{NAVY}" stroke-width="1.6"/>'
    )
    d.text(
        28,
        48,
        "«device» Poste Windows 11, services accessibles sur 127.0.0.1 seulement",
        15,
        600,
        NAVY,
    )
    d.box("nav", 470, 62, 420, 50, "Navigateur", "", "navy", r=4, size=15)
    d.zone(286, 168, 1050, 616, "", "#F3F7FC", BLUE)
    d.icon("docker", 312, 574, 30)
    d.text(352, 588, "«execution environment»", 13.5)
    d.text(352, 608, "Docker Desktop", 15, 600, NAVY)
    d.text(352, 628, "réseau par défaut\ndu projet Compose", 13.5)
    names = [
        ("api", 0, 0, "scania-api", "fastapi", "/ui, API, graphe, GMAO", "18002 → 8000", "teal"),
        ("graf", 1, 0, "grafana", "grafana", "tableau du parc", "13000 → 3000", "card"),
        ("mlf", 2, 0, "mlflow", "mlflow", "registre de C1", "15001 → 5000", "card"),
        ("sco", 3, 0, "scania-scorer", "scikitlearn", "C1 et SHAP", "aucun port", "card"),
        ("age", 0, 1, "scania-agent", "python", "propositions, suivi", "aucun port", "card"),
        ("ts", 1, 1, "timescaledb", "timescale", "PostgreSQL 17", "15433 → 5432", "blue"),
        ("ing", 2, 1, "ingestion", "python", "contrôle des relevés", "aucun port", "card"),
        ("mq", 3, 1, "mosquitto", "eclipsemosquitto", "courtier MQTT", "11883 → 1883", "card"),
    ]
    for k, c, r, t, ic, sub, port, kind in names:
        d.box(
            k,
            310 + c * 258,
            216 + r * 206,
            216,
            112,
            t,
            f"{sub}\n{port}",
            kind,
            icon=ic,
            shape="node3d",
            mono=True,
            size=15,
            subsize=13.5,
        )
    # communications
    d.link("graf.b", "ts.t", "SQL", "data")
    d.link("age.t", "api.b", "HTTP", "api")
    d.link(
        "api.r:0.75",
        "ts.t:0.2",
        "SQL",
        "data",
        via=[(547, 300), (547, 374), (611, 374)],
        at=(547, 340),
    )
    d.link("age.r", "ts.l", "", "data")
    d.text(552, 408, "SQL", 13.5, 400, NAVY, "middle")
    d.link("ing.l", "ts.r", "", "data")
    d.text(806, 408, "SQL", 13.5, 400, NAVY, "middle")
    d.link("mq.l", "ing.r", "", "data")
    d.text(1064, 408, "MQTT", 13.5, 400, NAVY, "middle")
    d.link("mlf.r", "sco.l", "C1", "once")
    d.link("sco.b", "ts.t:0.8", "SQL", "data", via=[(1192, 384), (741, 384)], at=(940, 384))
    d.link("mlf.t", "api.t:0.7", "C1", "once", via=[(934, 200), (461, 200)], at=(810, 200))
    d.link((520, 112), (400, 206), "", "api", via=[(520, 142), (400, 142)])
    d.link((650, 112), (650, 206), "", "api")
    d.link((840, 112), (960, 206), "", "api", via=[(840, 142), (960, 142)])
    d.text(664, 146, "HTTP", 13.5, 400, NAVY)
    # tâches ponctuelles
    d.box(
        "init",
        568,
        580,
        216,
        66,
        "db-init",
        "schéma, puis arrêt",
        "node",
        mono=True,
        size=14.5,
        subsize=13.5,
    )
    d.box(
        "rep",
        1084,
        580,
        216,
        66,
        "scania-replay",
        "46 relevés, puis arrêt",
        "node",
        mono=True,
        size=14.5,
        subsize=13.5,
    )
    d.link("init.t", "ts.b", "SQL", "once")
    d.link("rep.t", "mq.b", "MQTT", "once")
    # volumes
    d.text(
        310, 690, "Volumes nommés, conservés après un arrêt ou une réinstallation", 14, 600, NAVY
    )
    for i, (v, own) in enumerate(
        [
            ("scania-orders", "scania-api"),
            ("timescale-data", "timescaledb"),
            ("mlflow-data", "mlflow"),
            ("grafana-data", "grafana"),
            ("mosquitto-data", "mosquitto"),
        ]
    ):
        d.box(
            f"v{i}",
            310 + i * 203,
            702,
            186,
            70,
            v,
            own,
            "grey",
            shape="cyl",
            mono=True,
            size=14,
            subsize=13.5,
        )
    # fichiers du poste
    d.zone(30, 168, 236, 616, "Fichiers du poste", "#FFFFFF", LINE)
    d.text(42, 212, "montés en lecture seule", 13.5)
    for i, (t, s) in enumerate(
        [
            ("Sélection de C1", "scania-api, scania-scorer"),
            ("Modèle RUL", "scania-api"),
            ("Jeu de démonstration", "scania-api, scania-replay"),
            ("Données SCANIA", "scania-replay"),
        ]
    ):
        d.box(f"p{i}", 44, 230 + i * 92, 208, 76, t, s, "grey", size=14.5, subsize=13, r=3)
    d.box(
        "sec",
        44,
        620,
        208,
        148,
        "Configuration locale",
        "mots de passe et jetons créés sur le poste, hors de Git, transmis par fichier d'environnement",
        "card",
        size=14.5,
        subsize=13.5,
        r=3,
    )
    legend(
        d,
        24,
        834,
        [("data", "Donnée"), ("api", "HTTP"), ("once", "Au démarrage ou tâche ponctuelle")],
    )
    d.text(
        1354,
        834,
        "Huit services permanents, deux tâches ponctuelles, cinq volumes.",
        13.5,
        500,
        NAVY,
        "end",
    )
    return d


def installateur():
    d = Diagram("15_installateur_windows", 920, 830)
    d.text(14, 28, "Six écrans", 15.5, 600, NAVY)
    for i, t in enumerate(["Accueil", "Prérequis", "Paquet", "Installation", "Services", "Fin"]):
        d.box(
            f"s{i}",
            14 + i * 149,
            42,
            146,
            56,
            f"{i + 1}. {t}",
            "",
            "navy" if i == 3 else "blue",
            shape="chev",
            size=14.5,
        )
    d.box(
        "pre",
        14,
        140,
        280,
        100,
        "Contrôles préalables",
        "Git, Python, uv, Docker démarré, Compose, dépôt",
        "card",
    )
    d.box(
        "paq",
        320,
        140,
        280,
        100,
        "Authenticité du paquet",
        "liste exacte des fichiers, taille et SHA-256, avant toute copie",
        "card",
    )
    d.box(
        "ref",
        626,
        140,
        280,
        100,
        "Refus expliqué",
        "cause et action en français, texte d'origine dans le journal",
        "red",
    )
    d.link("pre.r", "paq.l", kind="data")
    d.link("paq.r", "ref.l", kind="stop")
    d.link((236, 98), (236, 140), kind="plain", via=[])
    d.link((385, 98), (385, 140), kind="plain", via=[])
    d.zone(
        14,
        284,
        892,
        336,
        "Neuf étapes annoncées par le lanceur, progression réelle",
        "#F7FAFD",
        BLUE,
    )
    d.link((460, 240), (460, 284), "paquet reconnu", "data")
    st = [
        ("Fichiers du paquet", "copie si absent"),
        ("Mémoire et entrées", "1 536 Mio libres"),
        ("Configuration locale", "secrets, ports"),
        ("Image Docker", "étiquette = commit"),
        ("Registre MLflow", "attente de santé"),
        ("Import du modèle C1", "empreinte vérifiée"),
        ("Démarrage des services", "huit services sains"),
        ("Relevés et scores", "relevés absents"),
        ("Contrôles finaux", "comptages, Grafana"),
    ]
    for i, (t, s) in enumerate(st):
        r, c = divmod(i, 3)
        x, y = 36 + c * 288, 326 + r * 96
        d.box(f"e{i}", x, y, 264, 74, "", "", "card", r=4)
        d.raw(f'<rect x="{x}" y="{y}" width="46" height="74" rx="4" fill="{BLUE}"/>')
        d.text(x + 23, y + 45, str(i + 1), 22, 600, "#fff", "middle")
        d.text(x + 58, y + 33, t, 15, 600, NAVY)
        d.text(x + 58, y + 55, s, 14, 400, SLATE)
        if c:
            d.link(f"e{i - 1}.r", f"e{i}.l", kind="data")
        elif i:
            d.link(
                f"e{i - 1}.b",
                f"e{i}.t",
                kind="data",
                via=[(x + 132 + 576, y - 11), (x + 132, y - 11)],
            )
    d.box(
        "ok",
        14,
        664,
        280,
        92,
        "SCANIA_DEPLOYMENT_READY",
        "seul ce message ouvre l'écran de fin",
        "teal",
        mono=True,
        size=14.5,
    )
    d.box(
        "acc",
        320,
        664,
        280,
        92,
        "Accès",
        "application, Grafana et MLflow ouverts depuis l'écran de fin",
        "teal",
    )
    d.box(
        "rep",
        626,
        664,
        280,
        92,
        "Arrêt et reprise",
        "volumes conservés, seuls les relevés absents sont rejoués",
        "card",
    )
    d.link((154, 620), "ok.t", kind="data")
    d.link("ok.r", "acc.l", kind="data")
    d.link("acc.r", "rep.l", kind="once")
    d.link("rep.t", (766, 620), "même commande", "once")
    d.text(
        14,
        800,
        "Recette du 22 décembre 2026 : neuf étapes réussies en 54 s, l'image Docker étant déjà en cache.",
        14,
        500,
        NAVY,
    )
    return d


def mlops():
    d = Diagram("16_mlops_monitoring", 920, 640)
    d.box(
        "src",
        14,
        60,
        250,
        118,
        "Sources identifiées",
        "données : manifeste, DVC\ncode et protocoles : Git\ndépendances : uv.lock",
        "card",
        icon="dvc",
    )
    d.box(
        "exp",
        335,
        60,
        250,
        118,
        "Expérience",
        "protocole écrit avant, résultats enregistrés en JSON",
        "card",
        icon="scikitlearn",
    )
    d.box(
        "reg",
        656,
        60,
        250,
        118,
        "Registre MLflow",
        "C1, version 1, empreinte SHA-256, usage de recherche",
        "blue",
        icon="mlflow",
    )
    d.box(
        "srv",
        656,
        268,
        250,
        118,
        "Service",
        "chargement refusé si un élément diffère de la sélection",
        "teal",
        icon="docker",
    )
    d.box(
        "tra",
        335,
        268,
        250,
        118,
        "Traces",
        "score, seuil, version, empreinte et facteurs de chaque relevé",
        "blue",
        icon="timescale",
    )
    d.box(
        "mon",
        14,
        268,
        250,
        118,
        "Supervision",
        "scores, alertes, dossiers, notifications, rejets",
        "card",
        icon="grafana",
    )
    d.text(
        14,
        36,
        "Chaîne en place : chaque score remonte à un modèle, à un code et à des données",
        15.5,
        600,
        NAVY,
    )
    d.link("src.r", "exp.l", kind="data")
    d.link("exp.r", "reg.l", kind="data")
    d.link("reg.b", "srv.t", "chargement au démarrage", "once")
    d.link("srv.l", "tra.r", kind="data")
    d.link("tra.l", "mon.r", kind="data")
    d.zone(
        14,
        446,
        892,
        180,
        "Maillon absent : la boucle n'est pas refermée automatiquement",
        "#FFFFFF",
        RED,
        dash=True,
        color="#8E0C21",
    )
    d.box(
        "x1",
        34,
        490,
        262,
        116,
        "Dérive des données",
        "aucun test statistique automatique ; Grafana aide seulement à regarder",
        "red",
        size=15,
    )
    d.box(
        "x2",
        329,
        490,
        262,
        116,
        "Nouvelles étiquettes",
        "il faudrait des réparations observées après la mise en service",
        "red",
        size=15,
    )
    d.box(
        "x3",
        624,
        490,
        262,
        116,
        "Réentraînement",
        "jamais déclenché par le système, décision et protocole à écrire",
        "red",
        size=15,
    )
    d.link("x1.r", "x2.l", kind="stop", dash="6 4")
    d.link("x2.r", "x3.l", kind="stop", dash="6 4")
    d.link("mon.b", (139, 446), "à construire", "stop", dash="6 4")
    return d


def cicd():
    d = Diagram("17_ci_cd", 920, 700)
    d.zone(14, 14, 892, 150, "Équipe", "#FFFFFF", NAVY)
    for i, (t, s) in enumerate(
        [
            ("Développement", "branche et tests"),
            ("Commit et envoi", "git push"),
            ("Demande de fusion", "revue par l'équipe"),
        ]
    ):
        d.box(f"a{i}", 34 + i * 296, 56, 260, 84, t, s, "navy" if i == 2 else "card")
    d.link("a0.r", "a1.l", kind="human")
    d.link("a1.r", "a2.l", kind="human")
    d.zone(
        14,
        220,
        892,
        238,
        "GitHub Actions, déclenché par chaque envoi : automatique",
        "#E8F0F9",
        BLUE,
        icon="githubactions",
    )
    d.box("ci", 34, 264, 520, 174, "CI, Ubuntu", "", "card", top=True, r=4)
    for i, t in enumerate(
        [
            "dépendances verrouillées",
            "ruff, style et format",
            "pytest",
            "paquet et page /ui",
            "Compose valide",
            "image Docker construite",
        ]
    ):
        c, r = i % 2, i // 2
        d.raw(
            f'<rect x="{50 + c * 248}" y="{300 + r * 44}" width="240" height="36" rx="4" fill="#F1F5F9"/><path d="M{62 + c * 248} {318 + r * 44} l5 6 l10 -12" fill="none" stroke="{TEAL}" stroke-width="2.4"/>'
        )
        d.text(84 + c * 248, 323 + r * 44, t, 14, 400, NAVY)
    d.box(
        "wi",
        584,
        264,
        302,
        174,
        "Windows installer",
        "exécutable construit avec PyInstaller, fenêtre ouverte brièvement, fichier déposé en artefact",
        "card",
        r=4,
    )
    d.link("a1.b", (460, 220), "deux processus", "data")
    d.link((756, 220), "a2.b", "résultat affiché", "data")
    d.zone(14, 514, 892, 172, "Décisions et essais faits à la main", "#FFFFFF", NAVY, dash=True)
    for i, (t, s, k) in enumerate(
        [
            ("Fusion", "accord de l'équipe requis", "navy"),
            ("Déploiement", "installateur lancé par une personne", "card"),
            ("Recette", "modèles authentiques, pile isolée pour les refus", "card"),
        ]
    ):
        d.box(f"m{i}", 34 + i * 296, 558, 260, 108, t, s, k)
    d.link("m0.r", "m1.l", kind="human")
    d.link("m1.r", "m2.l", kind="human")
    d.link((282, 458), (282, 558), "", "human")
    d.text(296, 494, "CI réussie et revue faite", 13.5, 400, NAVY)
    d.text(
        886,
        494,
        "La CI ne déploie rien et ne démarre pas les huit services.",
        13.5,
        500,
        NAVY,
        "end",
    )
    return d


def contributions():
    d = Diagram("18_contributions_hind", 920, 800)
    cols = [
        (14, 210, "Ce qui manquait"),
        (250, 270, "Ce qui a été construit"),
        (546, 190, "Preuve principale"),
        (762, 144, "Pour l'atelier"),
    ]
    for x, w, t in cols:
        d.text(x + w / 2, 26, t, 15, 600, NAVY, "middle")
    rows = [
        (
            "Des pages techniques séparées",
            "Parcours unifié",
            "véhicule, analyse, proposition, approbation, historique",
            "19 contrôles sur 19 dans le navigateur",
            "suivre un cas sans changer d'outil",
            BLUE,
        ),
        (
            "Une décision introuvable après la session",
            "Decision Center",
            "registre, sept statuts, fiche, agenda, export",
            "14 tests du registre",
            "savoir qui a décidé, et pourquoi",
            TEAL,
        ),
        (
            "Des approbations tardives ou répétées",
            "Transitions sûres",
            "contrôles et ordre dans une transaction, déduplication",
            "8 approbations simultanées, 1 ordre",
            "pas d'intervention en double",
            TEAL,
        ),
        (
            "Deux bases pouvant diverger",
            "Réconciliation",
            "décisions reportées dans TimescaleDB, parc réel lu",
            "accord vérifié pour le véhicule 29151",
            "le même état partout",
            TEAL,
        ),
        (
            "Une installation longue et fragile",
            "Lanceur de déploiement",
            "secrets locaux, garde mémoire, reprise sans doublon",
            "8 services, 46 relevés, 46 scores",
            "reprendre après une coupure",
            BLUE,
        ),
        (
            "Un outil réservé aux développeurs",
            "Installateur Windows",
            "six écrans, paquet vérifié, erreurs expliquées",
            "9 étapes sur 9, ordre conservé",
            "installer sans connaître Docker",
            BLUE,
        ),
        (
            "Une version réunie jamais essayée",
            "Recette et corrections",
            "modèles authentiques, défauts corrigés puis testés",
            "322 tests unitaires, 13 contrôles métier",
            "la version remise est celle essayée",
            NAVY,
        ),
    ]
    for i, (a, t, s, p, v, col) in enumerate(rows):
        y = 42 + i * 106
        d.box(f"g{i}", 14, y, 210, 90, "", a, "grey", r=4, subsize=14.5)
        d.box(f"b{i}", 250, y, 270, 90, t, s, "card", r=4, bw=1.4)
        d.raw(f'<rect x="250" y="{y}" width="6" height="90" rx="2" fill="{col}"/>')
        d.box(f"p{i}", 546, y, 190, 90, "", p, "blue", r=4, subsize=14.5)
        d.box(f"v{i}", 762, y, 144, 90, "", v, "teal", r=4, subsize=14.5)
        d.link(f"g{i}.r", f"b{i}.l", kind="plain")
        d.link(f"b{i}.r", f"p{i}.l", kind="plain")
        d.link(f"p{i}.r", f"v{i}.l", kind="plain")
    return d


ALL = [securite, docker, installateur, mlops, cicd, contributions]
