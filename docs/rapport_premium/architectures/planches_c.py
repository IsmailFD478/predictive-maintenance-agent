"""Schémas 13 à 18 et couverture : sécurité, déploiement, installateur, MLOps, CI/CD, contributions."""

# ruff: noqa: E501
from engine import BODY, INK, LINE, MID, MIST, NAVY, RED, TEAL, Diagram, width
from planches_a import head, legend, num

WHITE = "#FFFFFF"


def securite():
    d = Diagram("13_securite_transactions", 800, 1010)
    d.box(
        "ag",
        0,
        0,
        380,
        104,
        "Jeton de l'agent",
        "proposer, relire, annuler ;\nne permet jamais d'approuver",
        "grey",
        icon="p_agent",
        isz=44,
        side=True,
        r=0,
    )
    d.box(
        "hu",
        420,
        0,
        380,
        104,
        "Jeton personnel",
        "approuver, refuser, lire le registre ;\nle serveur n'en garde que l'empreinte",
        "core",
        icon="p_jeton",
        isz=44,
        side=True,
        r=0,
    )
    d.raw(
        f'<path d="M190 104 V146" stroke="{RED}" stroke-width="2"/><path d="M180 146 l20 20 m0 -20 l-20 20" stroke="{RED}" stroke-width="4.5"/>'
    )
    d.text(214, 162, "403 à l'approbation", 15, 600, RED)
    d.box(
        "id",
        420,
        146,
        380,
        62,
        "Identité fixée par le serveur",
        "un nom déclaré différent est refusé",
        "node",
        icon="p_personne",
        isz=34,
        side=True,
        r=0,
    )
    d.link("hu.b", "id.t", kind="human")
    d.box(
        "ts",
        420,
        250,
        380,
        78,
        "Dernier relevé lu dans TimescaleDB",
        "lecture seule, avant la transaction ;\n503 si la base ne répond pas",
        "node",
        icon="timescale",
        isz=44,
        side=True,
        r=0,
    )
    d.link("id.b", "ts.t", kind="human")
    d.text(0, 236, "Deux bases, deux rôles", 16, 600, INK)
    d.text(
        0,
        260,
        "La lecture dans TimescaleDB reste hors de la transaction. Les contrôles et l'écriture se font dans SQLite, sous un même verrou.",
        14.5,
        400,
        BODY,
        w=370,
    )
    d.link("ts.b", (610, 370), kind="human")
    d.raw(
        f'<rect x="0" y="370" width="800" height="520" fill="#fff" stroke="{INK}" stroke-width="2.4"/>'
    )
    d.icon("sqlite", 18, 384, 40)
    d.text(70, 402, "Transaction SQLite", 17, 600, INK)
    d.text(70, 422, "BEGIN IMMEDIATE : un seul écrivain à la fois", 14.5)
    d.icon("p_cadenas", 748, 386, 34)
    d.raw(f'<path d="M18 438 H782" stroke="{INK}" stroke-width="1.4"/>')
    checks = [
        ("Le dossier existe", "404", "sinon, introuvable", RED),
        ("Aucun ordre n'existe encore", "200", "sinon, le même ordre est renvoyé", TEAL),
        ("Le dossier est encore ouvert", "409", "ni rejeté, ni annulé, ni expiré", RED),
        ("Aucun relevé plus récent", "409", "l'état évalué a changé", RED),
        ("Le créneau n'a pas commencé", "409", "sinon, le dossier passe à « expiré »", RED),
        ("Inspection avec un créneau futur", "409", "une surveillance ne s'approuve pas", RED),
        ("Même inspection non approuvée", "409", "pas de doublon", RED),
        ("Une baie est libre", "409", "capacité de l'atelier, 1 par défaut", RED),
    ]
    for i, (t, code, why, col) in enumerate(checks):
        y = 446 + i * 43
        num(d, 34, y + 20, i + 1, 13)
        d.text(60, y + 25, t, 15, 600, INK)
        d.raw(f'<rect x="352" y="{y + 8}" width="46" height="25" fill="{col}"/>')
        d.text(375, y + 26, code, 14.5, 600, WHITE, "middle")
        d.text(414, y + 25, why, 14.5)
        d.raw(f'<path d="M18 {y + 42} H782" stroke="{LINE}" stroke-width="1"/>')
    d.box(
        "ins",
        18,
        808,
        764,
        64,
        "Écrire l'ordre et passer le dossier à « approuvé »",
        "ensemble ou pas du tout",
        "okfill",
        icon="p_ordre",
        isz=36,
        side=True,
        r=0,
    )
    d.link((34, 780), (34, 808), kind="human")
    for i, (t, s) in enumerate(
        [
            ("Idempotence", "huit approbations simultanées,\nun seul ordre"),
            ("Déduplication", "une inspection par relevé\net par véhicule"),
            ("Trace", "auteur et date conservés,\nmême pour un refus"),
        ]
    ):
        x = i * 276
        d.raw(f'<path d="M{x} 916 v78" stroke="{TEAL}" stroke-width="3"/>')
        d.text(x + 14, 934, t, 17, 600, INK)
        d.text(x + 14, 960, s, 14.5)
    return d


def docker():
    d = Diagram("14_deploiement_docker", 800, 1040)
    d.icon("p_poste", 0, 0, 40)
    d.text(52, 18, "Poste Windows 11", 17, 600, INK)
    d.text(52, 38, "ports publiés sur 127.0.0.1 seulement", 14.5)
    d.raw(
        f'<rect x="0" y="92" width="800" height="720" fill="{MIST}" stroke="{INK}" stroke-width="1.8"/>'
    )
    d.icon("docker", 552, 0, 40)
    d.text(604, 18, "Docker Desktop", 17, 600, INK)
    d.text(604, 38, "réseau Compose par défaut", 14.5)
    X, W = [24, 285, 546], 230

    def service(k, c, y, h, name, role, icon, port="", vol="", image=""):
        x = X[c]
        d.box(k, x, y, W, h, "", "", "node", r=0)
        d.icon(icon, x + 14, y + 14, 40)
        d.text(x + 66, y + 30, name, 15, 600, INK, mono=True)
        d.text(x + 66, y + 50, image, 13.5)
        d.text(x + 14, y + 78, role, 14.5, 400, BODY, w=W - 24)
        if vol:
            d.icon("p_volume", x + 13, y + h - 34, 22)
            d.text(x + 42, y + h - 18, vol, 13.5, 400, INK, mono=True)
        if port:
            d.raw(
                f'<path d="M{x + W / 2} {y - 40} V{y}" stroke="{INK}" stroke-width="1.6" marker-end="url(#full-{INK[1:]})" marker-start="url(#full-{INK[1:]})"/>'
            )
            pw = width(port, 14, 600, True) + 16
            d.front.append(
                f'<rect x="{x + W / 2 - pw / 2:.1f}" y="{y - 60}" width="{pw:.1f}" height="24" fill="{INK}"/>'
            )
            d.text(x + W / 2, y - 43, port, 14, 600, WHITE, "middle", mono=True)

    service(
        "gra",
        0,
        142,
        166,
        "grafana",
        "tableau du parc",
        "grafana",
        "13000 → 3000",
        "grafana-data",
        "11.6.0",
    )
    service(
        "api",
        1,
        142,
        166,
        "scania-api",
        "/ui, API, graphe de l'agent, GMAO simulée",
        "fastapi",
        "18002 → 8000",
        "scania-orders",
        "image du projet",
    )
    service(
        "mlf",
        2,
        142,
        166,
        "mlflow",
        "registre du modèle C1",
        "mlflow",
        "15001 → 5000",
        "mlflow-data",
        "image du projet",
    )
    service(
        "ts",
        0,
        372,
        166,
        "timescaledb",
        "relevés, scores, suivi",
        "timescale",
        "",
        "timescale-data",
        "PostgreSQL 17",
    )
    service(
        "age",
        1,
        372,
        166,
        "scania-agent",
        "propose et suit les dossiers, toutes les 10 s",
        "python",
        "",
        "",
        "image du projet",
    )
    service(
        "sco",
        2,
        372,
        166,
        "scania-scorer",
        "calcule C1 et SHAP, toutes les 5 s",
        "scikitlearn",
        "",
        "",
        "image du projet",
    )
    service(
        "ing",
        0,
        610,
        140,
        "ingestion",
        "contrôle chaque relevé, puis écrit ou rejette",
        "python",
        "",
        "",
        "image du projet",
    )
    service(
        "mq",
        1,
        610,
        140,
        "mosquitto",
        "courtier MQTT",
        "eclipsemosquitto",
        "",
        "mosquitto-data",
        "version 2",
    )
    d.box(
        "rep",
        546,
        610,
        230,
        62,
        "scania-replay",
        "46 relevés, puis arrêt",
        "grey",
        mono=True,
        size=15,
        r=0,
    )
    d.box(
        "init",
        546,
        688,
        230,
        62,
        "db-init",
        "schéma SQL, puis arrêt",
        "grey",
        mono=True,
        size=15,
        r=0,
    )
    d.raw(
        f'<path d="M546 610 h230 v62 h-230 z M546 688 h230 v62 h-230 z" fill="none" stroke="{MID}" stroke-width="1.4" stroke-dasharray="6 4"/>'
    )
    # ports sans interface
    d.link("gra.b", "ts.t", "SQL", "plain", bg=MIST)
    d.link(
        "api.b:0.2",
        (220, 372),
        "SQL, lecture",
        "plain",
        via=[(331, 340), (220, 340)],
        at=(276, 340),
        bg=MIST,
    )
    d.link("age.t:0.6", "api.b:0.6", "HTTP", "api", at=(423, 344), bg=MIST)
    d.link("mlf.l", "api.r", kind="once")
    d.link("mlf.b", "sco.t", "modèle C1", "once", bg=MIST)
    d.link("age.l", "ts.r", kind="data", tail="full")
    d.link(
        "sco.b:0.4",
        "ts.b:0.8",
        "SQL",
        "data",
        via=[(638, 562), (208, 562)],
        at=(520, 562),
        bg=MIST,
        tail="full",
    )
    d.link("ing.t:0.4", "ts.b:0.4", "SQL", "data", bg=MIST, at=(116, 582))
    d.link("mq.l", "ing.r", kind="data")
    d.link("rep.l", "mq.r:0.22", kind="once")
    d.link("init.b", "ts.l", "", "once", via=[(661, 784), (12, 784), (12, 455)])
    d.text(330, 779, "schéma et migrations", 14, 400, INK, "middle")
    # montages
    d.text(0, 846, "Montés depuis le poste, en lecture seule", 16, 600, INK)
    d.raw(f'<path d="M0 858 H800" stroke="{INK}" stroke-width="1.4"/>')
    for i, (t, s) in enumerate(
        [
            ("Sélection de C1", "API et scoreur"),
            ("Modèle RUL", "API"),
            ("Démonstration", "API et replay"),
            ("Données SCANIA", "replay"),
        ]
    ):
        d.icon("p_fichier", i * 204, 872, 30)
        d.text(i * 204 + 38, 885, t, 14.5, 600, INK)
        d.text(i * 204 + 38, 904, s, 14.5)
    d.icon("p_cadenas", 0, 930, 30)
    d.text(38, 943, "Secrets créés sur le poste", 14.5, 600, INK)
    d.text(38, 962, "hors de Git, transmis par fichier d'environnement", 14.5)
    d.text(408, 943, "Autres ports publiés sur 127.0.0.1", 14.5, 600, INK)
    d.text(408, 962, "15433 → 5432 (timescaledb), 11883 → 1883 (mosquitto)", 14.5)
    legend(
        d,
        0,
        1018,
        [
            ("data", "donnée"),
            ("api", "HTTP"),
            ("plain", "lecture"),
            ("once", "au démarrage ou ponctuel"),
        ],
    )
    return d


STEPS = [
    ("Fichiers du paquet", "copie si absent"),
    ("Mémoire et entrées", "1 536 Mio libres"),
    ("Configuration locale", "secrets, ports"),
    ("Image Docker", "étiquette = commit"),
    ("Registre MLflow", "attente de santé"),
    ("Import du modèle C1", "empreinte vérifiée"),
    ("Démarrage", "huit services sains"),
    ("Relevés et scores", "seulement les absents"),
    ("Contrôles finaux", "comptages, Grafana"),
]


def installateur():
    d = Diagram("15_installateur_windows", 800, 900)
    # fenêtre : six écrans
    d.raw(
        f'<rect x="0" y="0" width="800" height="256" fill="#fff" stroke="{INK}" stroke-width="1.8"/><path d="M0 0 h800 v34 h-800 z" fill="{INK}"/><path d="M712 17 h12 M738 11 h11 v11 h-11 z M764 11 l12 12 m0 -12 l-12 12" stroke="#fff" stroke-width="1.5" fill="none"/>'
    )
    d.text(16, 23, "SCANIA-Installer.exe", 15, 600, WHITE, mono=True)
    d.raw(f'<path d="M68 84 H732" stroke="{LINE}" stroke-width="3"/>')
    for i, (t, ic) in enumerate(
        [
            ("Accueil", "p_fichier"),
            ("Prérequis", "p_loupe"),
            ("Paquet", "p_colis"),
            ("Installation", "p_volume"),
            ("Services", "p_jauge"),
            ("Fin", "p_ordre"),
        ]
    ):
        x = 68 + i * 132.8
        on = i == 3
        d.raw(
            f'<circle cx="{x}" cy="84" r="27" fill="{INK if on else "#fff"}" stroke="{INK}" stroke-width="1.6"/>'
        )
        d.icon(ic, x - 15, 69, 30, WHITE if on else None)
        d.text(x, 132, t, 15, 600, INK, "middle")
    for x, w, t, s in [
        (24, 230, "Contrôles du poste", "Git, Python, uv, Docker démarré, Compose et dépôt"),
        (
            284,
            240,
            "Contrôle du paquet",
            "liste des fichiers, taille et SHA-256, avant toute copie",
        ),
        (554, 230, "Erreur expliquée", "cause et action en français, détail dans le journal"),
    ]:
        d.raw(f'<path d="M{x} 162 v72" stroke="{TEAL if x < 500 else RED}" stroke-width="3"/>')
        d.text(x + 12, 176, t, 15, 600, INK)
        d.text(x + 12, 198, s, 14.5, 400, BODY, w=w - 14)
    d.link((400, 256), (400, 300), "appelle le lanceur scania_deploy.py", "human", at=(400, 276))
    head(d, 0, 326, "9", "étapes annoncées par le lanceur", 800)
    for i, (t, s) in enumerate(STEPS):
        r, c = divmod(i, 3)
        x, y = c * 274, 352 + r * 92
        d.nodes[f"e{i}"] = (x, y, 250, 70)
        d.raw(
            f'<rect x="{x}" y="{y}" width="250" height="70" fill="{MIST}"/><rect x="{x}" y="{y}" width="4" height="70" fill="{INK}"/>'
        )
        d.text(x + 18, y + 45, str(i + 1), 30, 400, MID)
        d.text(x + 52, y + 30, t, 15.5, 600, INK)
        d.text(x + 52, y + 51, s, 14.5)
        if c:
            d.link(f"e{i - 1}.r", f"e{i}.l", kind="data")
        elif i:
            d.link(f"e{i - 1}.b", f"e{i}.t", kind="data", via=[(673, y - 11), (125, y - 11)])
    d.link("e8.b", (673, 660), "", "data")
    d.box(
        "ok",
        0,
        660,
        800,
        62,
        "SCANIA_DEPLOYMENT_READY",
        "seul ce message du lanceur ouvre l'écran de fin",
        "okfill",
        mono=True,
        r=0,
        size=17,
    )
    for i, (ic, t, s) in enumerate(
        [
            ("p_poste", "Accès", "application, Grafana et MLflow ouverts depuis l'écran de fin"),
            ("p_historique", "Reprise", "même commande ; seuls les relevés absents sont rejoués"),
            ("p_volume", "Arrêt", "les volumes, donc les décisions, sont conservés"),
        ]
    ):
        d.icon(ic, i * 274, 752, 36)
        d.text(i * 274 + 48, 767, t, 16, 600, INK)
        d.text(i * 274 + 48, 789, s, 14.5, 400, BODY, w=196)
    d.raw(f'<path d="M0 850 H800" stroke="{LINE}" stroke-width="1.2"/>')
    d.text(
        0,
        878,
        "Recette du 22 décembre 2026 : neuf étapes réussies en 54 s, image Docker déjà en cache.",
        14.5,
        600,
        INK,
    )
    return d


def mlops():
    d = Diagram("16_mlops_monitoring", 800, 850)
    d.text(0, 20, "Chaîne en place", 18, 600, INK)
    d.text(0, 42, "Chaque score remonte à un modèle, à un code et à des données.", 14.5)
    items = [
        (
            "src",
            0,
            66,
            "Sources",
            "données : manifeste et DVC ; code : Git ; dépendances : uv.lock",
            "dvc",
        ),
        ("exp", 276, 66, "Expérience", "protocole écrit avant, résultats en JSON", "scikitlearn"),
        (
            "reg",
            552,
            66,
            "Registre MLflow",
            "C1, version 1, empreinte SHA-256, usage de recherche",
            "mlflow",
        ),
        (
            "srv",
            552,
            296,
            "Service",
            "refuse de démarrer si le modèle diffère de la sélection",
            "docker",
        ),
        (
            "tra",
            276,
            296,
            "Traces",
            "score, seuil, version, empreinte et facteurs de chaque relevé",
            "timescale",
        ),
        (
            "mon",
            0,
            296,
            "Supervision",
            "scores, alertes, dossiers, notifications, rejets",
            "grafana",
        ),
    ]
    for k, x, y, t, s, ic in items:
        d.box(k, x, y, 248, 170, t, s, "node", icon=ic, isz=54, size=17, r=0)
    d.link("src.r", "exp.l", kind="data")
    d.link("exp.r", "reg.l", kind="data")
    d.link("reg.b", "srv.t", "chargement contrôlé", "once")
    d.link("srv.l", "tra.r", kind="data")
    d.link("tra.l", "mon.r", kind="data")
    d.raw(f'<path d="M0 530 H800" stroke="{RED}" stroke-width="1.8" stroke-dasharray="9 6"/>')
    d.link("mon.b", (124, 612), "", "stop", dash="6 4")
    d.text(800, 562, "Boucle non refermée", 18, 600, RED, "end")
    d.text(800, 584, "Ces trois maillons n'existent pas dans le projet.", 14.5, 400, BODY, "end")
    for i, (k, t, s, ic) in enumerate(
        [
            (
                "x1",
                "Dérive des données",
                "aucun test automatique ; Grafana aide seulement à regarder",
                "p_loupe",
            ),
            (
                "x2",
                "Nouvelles étiquettes",
                "des réparations observées après la mise en service",
                "p_ordre",
            ),
            (
                "x3",
                "Réentraînement",
                "jamais déclenché ; décision et protocole à écrire",
                "p_historique",
            ),
        ]
    ):
        d.box(k, i * 276, 612, 248, 170, t, s, "bare", icon=ic, isz=46, size=16.5, r=0)
        d.raw(
            f'<rect x="{i * 276}" y="612" width="248" height="170" fill="none" stroke="{RED}" stroke-width="1.5" stroke-dasharray="7 5"/>'
        )
        if i:
            d.link(f"x{i}.r", f"x{i + 1}.l", kind="stop", dash="6 4")
    d.text(
        0, 826, "Trait plein : vérifié dans le dépôt. Tirets rouges : à construire.", 14.5, 400, MID
    )
    return d


def cicd():
    d = Diagram("17_ci_cd", 800, 880)

    def lane(y, h, t, s, icon, fill):
        d.raw(
            f'<rect x="0" y="{y}" width="800" height="{h}" fill="{fill}" stroke="{LINE}" stroke-width="1.3"/>'
        )
        d.icon(icon, 18, y + 16, 42)
        d.text(72, y + 34, t, 17, 600, INK)
        d.text(72, y + 54, s, 14.5)

    lane(0, 200, "Équipe", "à la main", "p_personne", WHITE)
    for i, (t, s) in enumerate(
        [
            ("Développement", "branche et tests"),
            ("Commit et envoi", "git push"),
            ("Demande de fusion", "revue par l'équipe"),
        ]
    ):
        d.box(f"a{i}", 18 + i * 264, 88, 236, 88, t, s, "node", r=0)
        if i:
            d.link(f"a{i - 1}.r", f"a{i}.l", kind="human")
    lane(
        258,
        340,
        "GitHub Actions",
        "automatique, à chaque envoi et à chaque demande de fusion",
        "githubactions",
        MIST,
    )
    d.link("a1.b", (400, 258), "déclenche deux processus", "data", at=(400, 228))
    d.link((664, 258), "a2.b", "état affiché", "data", at=(664, 228))
    d.box("ci", 18, 336, 470, 240, "", "", "node", r=0)
    d.text(36, 364, "CI, sous Ubuntu", 16, 600, INK)
    for i, t in enumerate(
        [
            "dépendances verrouillées",
            "ruff, style et format",
            "tests unitaires, pytest",
            "paquet et page /ui",
            "Compose valide",
            "image Docker construite",
        ]
    ):
        y = 382 + i * 31
        d.raw(
            f'<path d="M38 {y + 12} l5 6 l10 -13" fill="none" stroke="{TEAL}" stroke-width="2.6"/>'
        )
        d.text(66, y + 18, t, 15, 400, INK)
        d.raw(f'<path d="M36 {y + 29} H470" stroke="{LINE}" stroke-width="1"/>')
    d.box(
        "wi",
        512,
        336,
        270,
        240,
        "Windows installer",
        "exécutable produit avec PyInstaller, fenêtre ouverte puis fermée, fichier déposé en artefact",
        "node",
        icon="p_poste",
        isz=48,
        r=0,
    )
    lane(656, 200, "Livraison", "à la main, aucun déploiement automatique", "p_colis", WHITE)
    for i, (t, s, k) in enumerate(
        [
            ("Fusion", "accord de l'équipe requis", "core"),
            ("Déploiement", "installateur lancé par une personne", "node"),
            ("Recette", "modèles authentiques, pile isolée pour les refus", "node"),
        ]
    ):
        d.box(f"m{i}", 18 + i * 264, 744, 236, 92, t, s, k, r=0)
        if i:
            d.link(f"m{i - 1}.r", f"m{i}.l", kind="human")
    d.link((136, 598), (136, 656), "", "human")
    d.text(152, 632, "CI réussie et revue faite", 14.5, 600, INK)
    d.text(800, 632, "la CI ne démarre pas les huit services", 14.5, 400, BODY, "end")
    return d


def contributions():
    d = Diagram("18_contributions_hind", 800, 846)
    for x, t in [
        (0, "Ce qui manquait"),
        (232, "Ce qui a été construit"),
        (566, "Preuve principale"),
    ]:
        d.text(x, 22, t, 16, 600, INK)
    d.raw(f'<path d="M0 36 H800" stroke="{INK}" stroke-width="1.8"/>')
    rows = [
        (
            "Des pages techniques séparées",
            "p_poste",
            "Interface unifiée",
            "véhicule, analyse, proposition, approbation, historique",
            "19 contrôles sur 19\ndans le navigateur",
        ),
        (
            "Une décision introuvable après la session",
            "p_registre",
            "Decision Center",
            "registre, sept statuts, fiche, agenda, export",
            "14 tests du registre",
        ),
        (
            "Des approbations tardives ou répétées",
            "p_cadenas",
            "Sécurité transactionnelle",
            "contrôles et ordre dans une même transaction",
            "8 approbations simultanées,\nun seul ordre",
        ),
        (
            "Deux bases pouvant diverger",
            "p_volume",
            "Réconciliation",
            "décisions reportées dans TimescaleDB",
            "accord vérifié pour\nle véhicule 29151",
        ),
        (
            "Une installation longue et fragile",
            "docker",
            "Lanceur de déploiement",
            "secrets locaux, garde mémoire, reprise sans doublon",
            "8 services, 46 relevés, 46 scores",
        ),
        (
            "Un outil réservé aux développeurs",
            "p_colis",
            "Installateur Windows",
            "six écrans, paquet contrôlé, erreurs expliquées",
            "9 étapes sur 9, ordre conservé",
        ),
        (
            "Une version réunie jamais essayée",
            "p_bouclier",
            "Validation de bout en bout",
            "modèles authentiques, défauts corrigés puis testés",
            "322 tests unitaires,\n13 contrôles métier",
        ),
    ]
    for i, (a, ic, t, s, p) in enumerate(rows):
        y = 52 + i * 113
        d.text(0, y + 34, a, 14.5, 400, BODY, w=170)
        d.raw(
            f'<rect x="232" y="{y}" width="300" height="94" fill="{MIST}"/><rect x="232" y="{y}" width="4" height="94" fill="{INK}"/>'
        )
        d.icon(ic, 248, y + 28, 38)
        d.text(300, y + 32, t, 16, 600, INK)
        d.text(300, y + 54, s, 14.5, 400, BODY, w=226)
        d.text(566, y + 40, p, 15, 600, TEAL, w=230)
        d.raw(
            f'<path d="M184 {y + 47} H226" stroke="{MID}" stroke-width="1.4" marker-end="url(#full-{MID[1:]})"/><path d="M536 {y + 47} H558" stroke="{MID}" stroke-width="1.4" marker-end="url(#full-{MID[1:]})"/>'
        )
        if i < 6:
            d.raw(f'<path d="M0 {y + 103.5} H800" stroke="{LINE}" stroke-width="1"/>')
    return d


def couverture():
    """Illustration isométrique du dossier : cinq couches, du relevé à la décision."""
    d = Diagram("00_couverture", 840, 926)
    c, s = 0.866, 0.36

    def iso(x, y, z):
        return 300 + (x - y) * c, 12 + (x + y) * s - z

    def poly(pts, fill, stroke=INK, w=1.3, extra=""):
        d.raw(
            f'<path d="M{" L".join(f"{a:.1f} {b:.1f}" for a, b in pts)} z" fill="{fill}" stroke="{stroke}" stroke-width="{w}" stroke-linejoin="round" {extra}/>'
        )

    def line(pts, stroke=INK, w=1.3, dash=""):
        d.raw(
            f'<path d="M{" L".join(f"{a:.1f} {b:.1f}" for a, b in pts)}" fill="none" stroke="{stroke}" stroke-width="{w}" stroke-dasharray="{dash}" stroke-linejoin="round" stroke-linecap="round"/>'
        )

    S, T = 330, 12

    def slab(z, top="#FFFFFF", side=MIST):
        poly([iso(0, S, z), iso(S, S, z), iso(S, S, z - T), iso(0, S, z - T)], side)
        poly([iso(S, 0, z), iso(S, S, z), iso(S, S, z - T), iso(S, 0, z - T)], "#D9DCE1")
        poly([iso(0, 0, z), iso(S, 0, z), iso(S, S, z), iso(0, S, z)], top)

    def block(x, y, w, dd, z, h, top="#FFFFFF", l_="#EDEFF2", r_="#D9DCE1", st=INK):
        poly(
            [
                iso(x, y + dd, z + h),
                iso(x + w, y + dd, z + h),
                iso(x + w, y + dd, z),
                iso(x, y + dd, z),
            ],
            l_,
            st,
        )
        poly(
            [
                iso(x + w, y, z + h),
                iso(x + w, y + dd, z + h),
                iso(x + w, y + dd, z),
                iso(x + w, y, z),
            ],
            r_,
            st,
        )
        poly(
            [
                iso(x, y, z + h),
                iso(x + w, y, z + h),
                iso(x + w, y + dd, z + h),
                iso(x, y + dd, z + h),
            ],
            top,
            st,
        )

    G = 166
    zs = [-(4 * G - i * G) for i in range(5)]
    corners = [(0, S), (S, 0)]
    # couche 1 : camion au trait et voie de circulation
    z = zs[0]
    slab(z)
    for k in range(5):
        line([iso(20 + k * 66, 300, z), iso(54 + k * 66, 300, z)], MID, 2)
    block(40, 120, 190, 90, z + 16, 78, "#FFFFFF", "#F6F7F8", "#E2E5E9")
    block(236, 124, 56, 82, z + 16, 58, "#FFFFFF", "#F6F7F8", "#E2E5E9")
    poly(
        [
            iso(292, 132, z + 68),
            iso(292, 198, z + 68),
            iso(292, 198, z + 44),
            iso(292, 132, z + 44),
        ],
        "#C3C9D1",
    )
    for x in (70, 104, 190, 262):
        a, b = iso(x, 212, z + 14)
        d.raw(
            f'<ellipse cx="{a:.1f}" cy="{b:.1f}" rx="11" ry="14" fill="{INK}" transform="rotate(-18 {a:.1f} {b:.1f})"/><ellipse cx="{a:.1f}" cy="{b:.1f}" rx="4.5" ry="6" fill="#fff" transform="rotate(-18 {a:.1f} {b:.1f})"/>'
        )
    # couche 2 : base de suivi
    z = zs[1]
    for cx, cy in corners:
        line([iso(cx, cy, zs[0]), iso(cx, cy, z - T)], MID, 1, "3 5")
    slab(z)
    for i, (x, y) in enumerate([(80, 90), (190, 90), (80, 210), (190, 210)]):
        a, b = iso(x + 25, y + 25, z)
        h = [30, 44, 38, 24][i]
        d.raw(
            f'<path d="M{a - 38:.1f} {b - h:.1f} v{h} a38 14 0 0 0 76 0 v{-h}" fill="#EDEFF2" stroke="{INK}" stroke-width="1.3"/><ellipse cx="{a:.1f}" cy="{b - h:.1f}" rx="38" ry="14" fill="#fff" stroke="{INK}" stroke-width="1.3"/>'
        )
    # couche 3 : modèle, arbres figurés par des blocs et leur seuil
    z = zs[2]
    for cx, cy in corners:
        line([iso(cx, cy, zs[1]), iso(cx, cy, z - T)], MID, 1, "3 5")
    slab(z)
    for i in range(5):
        for j in range(5):
            h = [
                8,
                13,
                20,
                12,
                7,
                15,
                27,
                36,
                22,
                10,
                11,
                24,
                48,
                31,
                14,
                8,
                19,
                30,
                41,
                18,
                6,
                10,
                16,
                21,
                9,
            ][i * 5 + j]
            hot = h > 35
            block(
                40 + i * 52,
                40 + j * 52,
                34,
                34,
                z,
                h,
                NAVY if hot else WHITE,
                "#1B3557" if hot else "#EDEFF2",
                "#0B2A4F" if hot else "#D9DCE1",
            )
    # couche 4 : graphe de l'agent
    z = zs[3]
    for cx, cy in corners:
        line([iso(cx, cy, zs[2]), iso(cx, cy, z - T)], MID, 1, "3 5")
    slab(z)
    path = [(40, 165), (102, 165), (165, 165), (228, 165), (290, 165)]
    line([iso(*path[0], z), iso(*path[-1], z)], INK, 2.4)
    for x, y in path:
        a, b = iso(x, y, z)
        d.raw(
            f'<ellipse cx="{a:.1f}" cy="{b:.1f}" rx="23" ry="11" fill="#fff" stroke="{INK}" stroke-width="2.2"/><ellipse cx="{a:.1f}" cy="{b:.1f}" rx="7" ry="3.4" fill="{INK}"/>'
        )
    # couche 5 : décision humaine
    z = zs[4]
    for cx, cy in corners:
        line([iso(cx, cy, zs[3]), iso(cx, cy, z - T)], MID, 1, "3 5")
    slab(z)
    poly([iso(60, 90, z), iso(250, 90, z), iso(250, 250, z), iso(60, 250, z)], MIST, LINE)
    for k in range(3):
        line([iso(84, 122 + k * 32, z), iso(190 - k * 22, 122 + k * 32, z)], MID, 3)
    line([iso(150, 214, z), iso(176, 230, z), iso(226, 168, z)], RED, 7)
    # repères
    for i, (t, sub) in enumerate(
        [
            ("Relevés des camions", "historiques réels, rejoués"),
            ("Base de suivi", "relevés, scores, dossiers"),
            ("Modèle C1", "score et explication"),
            ("Agent déterministe", "cinq étapes fixes"),
            ("Décision humaine", "aucun ordre sans accord"),
        ]
    ):
        a, b = iso(S, 0, zs[i] - T / 2)
        d.raw(
            f'<path d="M{a + 4:.1f} {b:.1f} H{a + 40:.1f}" stroke="{RED if i == 4 else INK}" stroke-width="1.4"/><circle cx="{a + 4:.1f}" cy="{b:.1f}" r="3" fill="{RED if i == 4 else INK}"/>'
        )
        d.text(a + 48 - 6, b - 2, t, 15.5, 600, INK)
        d.text(a + 42, b + 18, sub, 13.5)
    return d


ALL = [securite, docker, installateur, mlops, cicd, contributions, couverture]
