"""Schémas 0 à 6 : vue globale, fonctions, technique, données, C1, RUL, agent."""

# ruff: noqa: E501
from engine import BODY, EDGES, INK, LINE, MID, MIST, NAVY, RED, TEAL, Diagram, width

PALE = "#FAFAFB"


def legend(d, x, y, items, gap=26):
    for kind, label in items:
        col, dash, lw = EDGES[kind]
        d.raw(
            f'<path d="M{x} {y - 5} h34" stroke="{col}" stroke-width="{lw}" stroke-dasharray="{dash}" fill="none" marker-end="url(#full-{col[1:]})"/>'
        )
        d.text(x + 42, y, label, 14)
        x += 42 + width(label, 14) + gap


def pict(d, cx, cy, icon, r=30, fill="#FFFFFF", stroke=INK, size=None, key=None):
    """Pictogramme dans un disque ; sert aussi d'ancre de connecteur."""
    size = size or r * 1.15
    d.raw(
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>'
    )
    d.icon(
        icon,
        cx - size / 2,
        cy - size / 2,
        size,
        "#FFFFFF" if fill in (NAVY, TEAL, INK, RED) else None,
    )
    if key:
        d.nodes[key] = (cx - r, cy - r, 2 * r, 2 * r)


def num(d, cx, cy, n, r=13, fill=INK, size=14.5):
    d.raw(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}"/>')
    d.text(cx, cy + size * 0.35, str(n), size, 600, "#FFFFFF", "middle")


def head(d, x, y, n, title, w, color=INK):
    """Titre d'étape de pipeline : numéro, intitulé, filet."""
    d.text(x, y, n, 26, 400, MID)
    d.text(x + 26, y - 2, title, 17, 600, color)
    d.raw(f'<path d="M{x} {y + 10} h{w}" stroke="{LINE}" stroke-width="1.2"/>')


def globale():
    d = Diagram("00_vue_globale", 800, 392)
    d.box("csv", 8, 14, 112, 104, "Relevés", "CSV rejoués", icon="p_camion", isz=38, kind="grey")
    d.box("mq", 158, 14, 120, 104, "Mosquitto", "MQTT", icon="eclipsemosquitto", isz=36)
    d.box("ing", 316, 14, 112, 104, "Ingestion", "contrôle", icon="python", isz=36)
    d.box(
        "ts",
        472,
        14,
        132,
        250,
        "TimescaleDB",
        "relevés, scores, suivi des dossiers",
        icon="timescale",
        isz=44,
        shape="cyl",
        kind="node",
    )
    d.box("sco", 662, 14, 130, 104, "Scoreur", "C1 et SHAP", icon="scikitlearn", isz=36)
    d.box("gra", 662, 146, 130, 104, "Grafana", "supervision", icon="grafana", isz=36)
    d.box("ag", 662, 278, 130, 104, "Service agent", "alertes, suivi", icon="p_agent", isz=36)
    d.box("nav", 8, 156, 112, 108, "Navigateur", "/ui, décision humaine", icon="p_personne", isz=32)
    d.box("api", 158, 156, 270, 108, "", "", kind="node", bw=1.8)
    for i, (ic, t) in enumerate([("fastapi", "FastAPI"), ("langgraph", "LangGraph")]):
        d.icon(ic, 190 + i * 128, 168, 32)
        d.text(206 + i * 128, 217, t, 14.5, 600, INK, "middle")
    d.text(293, 247, "score, RUL, agent, règles", 14.5, 400, BODY, "middle")
    d.box("ml", 8, 302, 112, 80, "MLflow", "modèle C1", icon="mlflow", isz=26, side=False)
    d.box("sq", 158, 302, 200, 80, "GMAO simulée", "SQLite", icon="sqlite", isz=30, shape="cyl")
    d.link("csv.r", "mq.l")
    d.link("mq.r", "ing.l")
    d.link("ing.r", (472, 66))
    d.link((604, 66), "sco.l", tail="full")
    d.link("gra.l", (604, 198), kind="plain")
    d.link("nav.r", "api.l", kind="api", tail="full")
    d.link("api.r", (472, 210), kind="plain")
    d.link("api.b:0.37", "sq.t:0.5", kind="human", tail="full", via=[(258, 283)])
    d.link("ml.r", "api.l:0.85", kind="once", via=[(139, 342), (139, 248)])
    d.link(
        "ag.t:0.5", (604, 236), kind="plain", tail="full", via=[(727, 264), (633, 264), (633, 236)]
    )
    d.link("ag.l", "api.b:0.85", "propositions (HTTP)", kind="api", at=(528, 330))
    return d


def fonctionnelle():
    d = Diagram("01_fonctionnelle", 800, 846)
    rows = [
        (
            "1",
            "Observer",
            [
                (
                    "p_camion",
                    "Relevés des camions",
                    "données réelles SCANIA, anonymisées puis rejouées",
                ),
                ("p_filtre", "Contrôle", "un relevé invalide est écarté, son motif est journalisé"),
                (
                    "p_historique",
                    "Historique",
                    "chaque relevé accepté rejoint ceux qui le précèdent",
                ),
            ],
        ),
        (
            "2",
            "Comprendre",
            [
                ("p_jauge", "Score C1", "quel véhicule examiner avant les autres ?"),
                ("p_facteurs", "Explication SHAP", "quelles mesures ont pesé dans ce score ?"),
                ("p_seuil", "Seuil", "surveiller, revoir les données ou inspecter"),
            ],
        ),
        (
            "3",
            "Décider",
            [
                ("p_agent", "Proposition", "motif, priorité et créneau libre à l'atelier"),
                ("p_personne", "Décision humaine", "une personne habilitée approuve ou refuse"),
                ("p_ordre", "Ordre et registre", "ordre simulé, décision gardée avec son auteur"),
            ],
        ),
    ]
    for r, (n, name, items) in enumerate(rows):
        y = 16 + r * 236
        d.raw(f'<rect x="0" y="{y}" width="800" height="196" fill="{MIST}"/>')
        d.raw(f'<rect x="0" y="{y}" width="4" height="196" fill="{INK}"/>')
        d.text(24, y + 92, n, 70, 400, MID)
        d.text(24, y + 128, name, 21, 600, INK)
        for i, (ic, t, s) in enumerate(items):
            cx = 262 + i * 206
            human = ic == "p_personne"
            pict(
                d,
                cx,
                y + 54,
                ic,
                38,
                NAVY if human else "#FFFFFF",
                NAVY if human else INK,
                46,
                f"p{r}{i}",
            )
            d.text(cx, y + 120, t, 16.5, 600, INK, "middle")
            d.text(cx, y + 142, s, 14.5, 400, BODY, "middle", w=184)
            if i:
                d.link(f"p{r}{i - 1}.r", f"p{r}{i}.l", kind="human" if r == 2 else "data")
        if r:
            d.link((468, y - 40), (468, y), kind="data")
    y = 724
    d.raw(
        f'<rect x=".7" y="{y}" width="798.6" height="108" fill="#fff" stroke="{LINE}" stroke-width="1.4"/>'
    )
    d.icon("grafana", 28, y + 24, 58)
    d.text(112, y + 44, "Superviser", 21, 600, INK)
    d.text(
        112,
        y + 70,
        "Grafana montre les relevés, les scores, les alertes et l'état des dossiers. Il lit ces données sans intervenir dans le parcours.",
        14.5,
        400,
        BODY,
        w=660,
    )
    d.link((468, 684), (468, 724), kind="once")
    return d


def technique():
    d = Diagram("02_technique", 800, 884)
    for y, h, t in [
        (14, 146, "Présentation"),
        (208, 204, "Application"),
        (460, 188, "Données et modèles"),
        (696, 146, "Acquisition"),
    ]:
        d.raw(f'<rect x="0" y="{y}" width="800" height="{h}" fill="{MIST}"/>')
        d.front.append(
            f'<text transform="translate(18 {y + h / 2}) rotate(-90)" font-family="Plex" font-size="14.5" font-weight="600" fill="{MID}" text-anchor="middle">{t}</text>'
        )
    d.box(
        "nav",
        40,
        30,
        290,
        114,
        "Navigateur",
        "page /ui et Decision Center",
        icon="javascript",
        isz=48,
        size=17,
    )
    d.box(
        "gra",
        500,
        30,
        284,
        114,
        "Grafana 11.6",
        "tableau du parc, lecture seule",
        icon="grafana",
        isz=48,
        size=17,
    )
    d.box("api", 40, 224, 290, 172, "", "", kind="node", bw=2)
    for i, (ic, t) in enumerate(
        [("fastapi", "FastAPI"), ("langgraph", "LangGraph"), ("python", "Python 3.12")]
    ):
        d.icon(ic, 66 + i * 92, 240, 42)
        d.text(87 + i * 92, 302, t, 14.5, 600, INK, "middle")
    d.text(
        185,
        330,
        "score C1 et RUL à la demande,\ngraphe de l'agent, règles\nd'approbation, pages web",
        14.5,
        400,
        BODY,
        "middle",
    )
    d.box(
        "age",
        382,
        224,
        150,
        172,
        "Service agent",
        "alertes et suivi, toutes les 10 s",
        icon="p_agent",
        isz=48,
    )
    d.box(
        "sco",
        614,
        224,
        170,
        172,
        "Scoreur",
        "C1 et SHAP pour chaque relevé, toutes les 5 s",
        icon="scikitlearn",
        isz=48,
    )
    d.box(
        "sq",
        40,
        478,
        190,
        152,
        "GMAO simulée",
        "SQLite : dossiers et ordres",
        icon="sqlite",
        isz=46,
        shape="cyl",
        kind="node",
    )
    d.box(
        "ts",
        316,
        478,
        250,
        152,
        "TimescaleDB",
        "PostgreSQL 17 : relevés, scores, copie des dossiers",
        icon="timescale",
        isz=46,
        shape="cyl",
        kind="node",
    )
    d.box("ml", 640, 478, 144, 152, "MLflow", "registre du modèle C1", icon="mlflow", isz=46)
    d.box("csv", 40, 712, 158, 114, "Relevés SCANIA", "fichiers CSV", icon="p_camion", isz=44)
    d.box("rep", 234, 712, 152, 114, "Replay", "tâche ponctuelle", icon="python", isz=40)
    d.box("mq", 440, 712, 152, 114, "Mosquitto 2", "courtier MQTT", icon="eclipsemosquitto", isz=40)
    d.box("ing", 632, 712, 152, 114, "Ingestion", "contrôle ou rejet", icon="python", isz=40)
    d.link("nav.b", "api.t", "HTTP, JSON", "api", tail="full")
    d.link(
        (573, 144), (548, 478), "SQL, lecture", "plain", via=[(573, 446), (548, 446)], at=(573, 184)
    )
    d.link("age.l", "api.r", "HTTP", "api")
    d.link((135, 396), "sq.t", "transactions", "human", tail="full")
    d.link((290, 396), (340, 478), "", "plain", via=[(290, 436), (340, 436)])
    d.link("age.b", (457, 478), "alertes, suivi", "data", tail="full")
    d.link(
        (640, 396), (566, 500), "", "data", tail="full", via=[(640, 460), (600, 460), (600, 500)]
    )
    d.link("ml.t", (712, 396), "chargement", "once")
    d.link("csv.r", "rep.l", kind="once")
    d.link("rep.r", "mq.l", kind="data")
    d.link("mq.r", "ing.l", kind="data")
    d.link(
        "ing.t",
        (441, 630),
        "relevés acceptés ou rejets, SQL",
        "data",
        via=[(708, 672), (441, 672)],
        at=(575, 672),
    )
    legend(
        d,
        0,
        872,
        [
            ("data", "donnée"),
            ("api", "appel HTTP"),
            ("human", "écriture transactionnelle"),
            ("plain", "lecture"),
            ("once", "ponctuel"),
        ],
        20,
    )
    return d


def donnees():
    d = Diagram("03_pipeline_donnees", 800, 872)
    head(d, 0, 30, "1", "Sources, conservées intactes", 800)
    for i, (k, t, s) in enumerate(
        [
            ("r", "Relevés opérationnels", "105 mesures par relevé"),
            ("t", "Suivi des réparations", "fin de suivi, réparation ou non"),
            ("s", "Spécifications", "non utilisées par C1"),
        ]
    ):
        d.box(
            k,
            i * 272,
            54,
            256,
            84,
            t,
            s,
            "grey" if k == "s" else "node",
            shape="cyl",
        )
    head(d, 0, 196, "2", "Découpage par véhicule, avant toute exploration", 800)
    n = round(800 * 19840 / 23550)
    d.box("dev", 0, 220, n - 3, 50, "19 840 véhicules de développement", "", "grey", r=0)
    d.box("hold", n, 220, 800 - n, 50, "3 710", "", "red", r=0, bw=1.8)
    d.link("r.b", (128, 162), kind="data")
    d.link("t.b", (400, 162), kind="data")
    # couloir réservé
    d.raw(
        f'<path d="M688 270 V792" stroke="{RED}" stroke-width="1.8" stroke-dasharray="7 5" marker-end="url(#full-C8102E)"/>'
    )
    d.raw(
        '<rect x="600" y="330" width="200" height="118" fill="#fff"/><rect x="600" y="560" width="200" height="60" fill="#fff"/>'
    )
    d.icon("p_cadenas", 604, 334, 34, RED)
    d.text(648, 346, "Jeu réservé", 16, 600, RED)
    d.text(648, 368, "écarté dès la lecture des fichiers", 14.5, 400, BODY, w=150)
    d.text(604, 418, "Aucun réglage n'a utilisé ces véhicules.", 14.5, 400, BODY, w=190)
    d.text(608, 582, "ouvert une seule fois,\naprès le gel de C1", 14.5, 600, INK)
    d.box("ev", 604, 794, 196, 64, "Évaluation unique", "13 décembre 2026", "red", bw=1.8)
    # développement
    W = 570
    head(d, 0, 324, "3", "Audit : 945 957 relevés", W)
    for i, (a, b) in enumerate(
        [("0,296 %", "cellules manquantes"), ("0", "doublon"), ("0", "valeur corrigée")]
    ):
        d.text(i * 200, 368, a, 24, 600, INK)
        d.text(i * 200, 389, b, 14.5)
    head(d, 0, 438, "4", "Cible à 48 pas : l'issue est-elle connue ?", W)
    w1 = round(W * 775256 / 945957)
    d.box("ok", 0, 460, w1 - 2, 46, "775 256 instants à issue connue", "", "core", r=0)
    d.box("cen", w1, 460, W - w1, 46, "18,05 %", "", "grey", r=0)
    d.text(W, 526, "170 701 instants à issue inconnue, exclus", 14.5, 400, BODY, "end")
    head(d, 0, 572, "5", "422 variables, tirées du passé seulement", W)
    for i, (a, b) in enumerate(
        [
            ("105", "dernières valeurs"),
            ("105", "moyennes sur 5 relevés"),
            ("105", "pentes sur 5 relevés"),
            ("105", "parts de manquants"),
            ("2", "âge, nombre de relevés"),
        ]
    ):
        d.text(i * 116, 616, a, 24, 600, INK)
        d.text(i * 116, 637, b, 14, 400, BODY, w=106)
    head(d, 0, 706, "6", "Choix des instants et imputation", W)
    d.text(
        0,
        738,
        "au plus 8 instants par véhicule, poids total égal pour chacun ; moyennes de remplacement apprises sur l'apprentissage seul",
        14.5,
        400,
        BODY,
        w=W - 10,
    )
    d.box(
        "mat",
        0,
        794,
        W,
        64,
        "Matrice d'apprentissage : 122 127 instants",
        "dont 4 502 positifs, 19 839 véhicules",
        "core",
        r=0,
        size=17,
    )
    d.link((285, 762), "mat.t", kind="data")
    d.link("mat.r", "ev.l", kind="stop", dash="6 4")
    return d


def modele():
    d = Diagram("04_pipeline_c1", 800, 878)
    head(d, 0, 30, "1", "Comparer, sur cinq plis par véhicule", 800)
    for f in range(5):
        for k in range(5):
            on = f == k
            d.raw(
                f'<rect x="{46 + k * 36}" y="{58 + f * 32}" width="33" height="27" fill="{INK if on else "#E2E5E9"}"/>'
            )
        d.text(38, 77 + f * 32, f"pli {f + 1}", 14, 400, BODY, "end")
    d.raw(
        f'<rect x="0" y="232" width="15" height="13" fill="#E2E5E9"/><rect x="118" y="232" width="15" height="13" fill="{INK}"/>'
    )
    d.text(21, 244, "apprentissage", 14)
    d.text(139, 244, "prédiction", 14)
    # barres d'AP à l'échelle, valeurs de la validation croisée
    d.text(270, 72, "Précision moyenne (AP) en développement", 14.5, 600, INK)
    for i, (n, s, ap, k) in enumerate(
        [
            ("C1, gradient boosting", "100 itérations, 15 feuilles", 0.152, NAVY),
            ("Variante régularisée", "200 itérations, 7 feuilles", 0.144, "#A9B0BA"),
            ("Régression logistique", "référence simple", 0.109, "#A9B0BA"),
        ]
    ):
        y = 90 + i * 50
        d.text(270, y + 15, n, 14.5, 600, INK)
        d.text(270, y + 33, s, 14)
        d.raw(f'<rect x="476" y="{y + 6}" width="{round(ap * 1650)}" height="24" fill="{k}"/>')
        d.text(484 + ap * 1650, y + 24, f"{ap:.3f}".replace(".", ","), 16, 600, INK)
    d.text(
        270,
        258,
        "Écart entre C1 et la régression : 0,043, intervalle à 97,5 % [0,022 ; 0,068]",
        14.5,
        400,
        BODY,
    )
    d.text(
        0,
        290,
        "Règle écrite avant l'expérience : ne remplacer C1 que si le gain est établi. Il ne l'est pas.",
        14.5,
        600,
        INK,
    )
    d.link((400, 304), (400, 338), kind="data")
    head(d, 0, 366, "2", "Figer, commit 621ee14", 800)
    d.box(
        "fin",
        0,
        392,
        388,
        92,
        "Entraînement final",
        "une seule fois, sur 122 127 instants, avec les réglages fixés",
        icon="scikitlearn",
        isz=50,
        side=True,
    )
    d.box(
        "thr",
        412,
        392,
        388,
        92,
        "Seuil 0,657",
        "médiane des seuils qui donnent 10 % d'alertes dans chaque pli",
        icon="p_seuil",
        isz=46,
        side=True,
    )
    d.link((400, 494), (400, 528), kind="stop")
    head(d, 0, 556, "3", "Évaluer une seule fois, sur 3 710 véhicules réservés", 800, RED)
    for i, (a, b) in enumerate(
        [
            ("0,129", "AP, intervalle à 95 %\n[0,094 ; 0,189]"),
            ("403", "véhicules signalés,\nsoit 10,86 % du jeu"),
            ("44 sur 108", "réparations signalées\nà l'avance"),
            ("aucun", "retour vers le modèle\nni vers le seuil"),
        ]
    ):
        d.raw(f'<path d="M{i * 204} 584 v70" stroke="{RED}" stroke-width="2"/>')
        d.text(i * 204 + 12, 604, a, 24, 600, INK)
        d.text(i * 204 + 12, 628, b, 14.5)
    d.link((400, 664), (400, 698), kind="data")
    head(d, 0, 726, "4", "Servir la version figée", 800)
    for i, (k, t, s, ic) in enumerate(
        [
            ("ml", "MLflow", "version et SHA-256", "mlflow"),
            ("chk", "Contrôle", "un écart arrête le service", "p_bouclier"),
            ("inf", "Score C1", "même calcul pour l'API et le scoreur", "p_jauge"),
            ("sh", "SHAP", "la somme redonne le score brut", "p_facteurs"),
        ]
    ):
        d.box(k, i * 206, 750, 182, 122, t, s, icon=ic, isz=38)
        if i:
            d.link(f"{['ml', 'chk', 'inf'][i - 1]}.r", f"{k}.l", kind="data")
    return d


def rul():
    d = Diagram("05_pipeline_rul", 800, 846)
    head(d, 0, 30, "1", "Partir du deuxième relevé, avec ou sans issue observée", 800)
    d.text(
        0,
        64,
        "19 840 véhicules de développement. Durée jusqu'à la réparation ou jusqu'à la fin du suivi.",
        14.5,
    )
    for y, lab, x2, col, ev, note in [
        (108, "Réparation observée", 620, INK, True, "événement"),
        (158, "Suivi interrompu", 470, MID, False, "censure : durée réelle plus longue"),
    ]:
        d.text(0, y + 5, lab, 14.5, 600, INK)
        d.raw(
            f'<path d="M190 {y} H{x2}" stroke="{col}" stroke-width="6"/><circle cx="190" cy="{y}" r="7" fill="#fff" stroke="{col}" stroke-width="3"/>'
        )
        d.raw(
            f'<path d="M{x2 - 8} {y - 8} l16 16 m0 -16 l-16 16" stroke="{RED}" stroke-width="4"/>'
            if ev
            else f'<circle cx="{x2}" cy="{y}" r="8" fill="#fff" stroke="{col}" stroke-width="3"/><path d="M{x2 + 14} {y} h40" stroke="{col}" stroke-width="2" stroke-dasharray="4 4"/>'
        )
        d.text(x2 + (22 if ev else 64), y + 5, note, 14.5)
    d.text(190, 136, "2e relevé", 14, 400, BODY, "middle")
    head(d, 0, 222, "2", "Séparer les véhicules, puis apprendre", 800)
    a = round(800 * 15872 / 19840)
    d.box(
        "tr",
        0,
        246,
        a - 3,
        60,
        "Apprentissage : 15 872 véhicules",
        "1 528 réparations",
        "grey",
        r=0,
    )
    d.box("va", a, 246, 800 - a, 60, "3 968", "376 réparations", "node", r=0)
    d.box("km", 0, 356, 250, 150, "", "", r=0)
    d.box("cox", 280, 356, 280, 150, "", "", "node", r=0, bw=1.8)
    # allures schématiques, sans échelle
    d.raw(
        f'<path d="M24 392 h40 v8 h44 v10 h40 v12 h34 v10 h40" fill="none" stroke="{MID}" stroke-width="2.6"/>'
        f'<path d="M304 390 h50 v6 h60 v8 h60 v8 h62" fill="none" stroke="{MID}" stroke-width="2"/>'
        f'<path d="M304 390 h34 v16 h50 v14 h50 v14 h40 v6 h58" fill="none" stroke="{NAVY}" stroke-width="2.6"/>'
    )
    d.text(125, 466, "Kaplan–Meier", 16, 600, INK, "middle")
    d.text(125, 488, "même courbe pour tous", 14.5, 400, BODY, "middle")
    d.text(420, 466, "Cox régularisé", 16, 600, INK, "middle")
    d.text(420, 488, "une courbe par véhicule", 14.5, 400, BODY, "middle")
    d.link((125, 306), "km.t", kind="data")
    d.link((420, 306), "cox.t", kind="data")
    d.text(578, 420, "Allures\nschématiques,\nsans échelle.", 14, 400, MID, italic=True)
    head(d, 0, 562, "3", "Comparer sur les véhicules de validation", 800)
    d.link((720, 306), (720, 536), kind="data")
    for i, (t, x, y_, better) in enumerate(
        [
            (
                "Indice C de Uno, à 192 pas",
                "Cox 0,687",
                "référence 0,5",
                "Cox ordonne mieux les véhicules.",
            ),
            (
                "Score de Brier moyen",
                "Cox 0,0180",
                "Kaplan–Meier 0,0178",
                "L'erreur de prédiction ne baisse pas.",
            ),
        ]
    ):
        X = i * 410
        d.raw(f'<path d="M{X} 584 v78" stroke="{INK if i == 0 else RED}" stroke-width="2"/>')
        d.text(X + 14, 598, t, 14.5)
        d.text(X + 14, 624, x, 20, 600, INK)
        d.text(X + 14 + width(x, 20, 600) + 14, 624, y_, 14.5)
        d.text(X + 14, 652, better, 14.5, 600, INK)
    head(d, 0, 706, "4", "Montrer sans décider : usage expérimental", 800, RED)
    for i, (k, t, s, ic) in enumerate(
        [
            ("ck", "Empreinte vérifiée", "sinon « indisponible »", "p_bouclier"),
            ("ap", "POST /rul", "survie à 48, 96 et 192 pas", "fastapi"),
            ("af", "Affichage « recherche »", "sans effet sur C1 ni sur les ordres", "p_poste"),
        ]
    ):
        d.box(k, i * 274, 732, 250, 106, t, s, icon=ic, isz=36)
        if i:
            d.link(f"{['ck', 'ap'][i - 1]}.r", f"{k}.l", kind="data")
    return d


NODES = [
    (
        "assess",
        "Données incomplètes ? Sinon, score comparé au seuil du modèle.",
        "decision",
        "action",
    ),
    (
        "diagnose",
        "Reprend les facteurs SHAP, sans inventer de cause mécanique.",
        "diagnosis",
        "facteurs",
    ),
    (
        "prioritize",
        "Haute si le score couvre la moitié de l'écart entre le seuil et 1.",
        "priority",
        "haute, normale",
    ),
    (
        "schedule",
        "Premier créneau libre, futur, assez long et avant l'échéance.",
        "plan",
        "créneau ou report",
    ),
    (
        "prepare",
        "Assemble le dossier ; cause et pièces reviennent au technicien.",
        "draft",
        "brouillon",
    ),
]


def agent():
    d = Diagram("06_agent_langgraph", 800, 884)
    d.icon("langgraph", 0, 4, 40)
    d.text(52, 22, "Graphe compilé", 17, 600, INK)
    d.text(52, 42, "cinq nœuds, un chemin", 14.5)
    d.zone(540, 0, 260, 700, "", MIST, LINE)
    d.text(560, 28, "État partagé", 17, 600, INK)
    d.text(560, 48, "dictionnaire typé, lu et complété", 14.5)
    d.text(560, 84, "prediction, constraints, now", 13, 600, INK, mono=True)
    d.text(560, 104, "entrées : score, calendrier, heure", 14.5)
    d.raw(f'<path d="M560 118 h220" stroke="{LINE}" stroke-width="1.4"/>')
    d.raw(f'<circle cx="95" cy="84" r="13" fill="{INK}"/>')
    d.nodes["START"] = (82, 71, 26, 26)
    d.text(122, 89, "START", 14, 600, INK, mono=True)
    prev = "START"
    for i, (n, rule, key, what) in enumerate(NODES):
        y = 134 + i * 108
        d.box(n, 10, y, 170, 54, n, "", "node", r=27, mono=True, size=16.5, bw=2)
        d.link(f"{prev}.b", f"{n}.t", kind="human")
        prev = n
        d.box(f"k{i}", 560, y, 220, 54, key, what, "card", mono=True, r=0)
        d.link(f"{n}.r", f"k{i}.l", kind="once")
        d.text(204, y + 50, rule, 14.5, 400, BODY, w=326)
    d.raw(
        f'<circle cx="95" cy="686" r="14" fill="#fff" stroke="{INK}" stroke-width="2"/><circle cx="95" cy="686" r="8" fill="{INK}"/>'
    )
    d.nodes["END"] = (81, 672, 28, 28)
    d.link("prepare.b", "END.t", kind="human")
    d.text(122, 691, "END", 14, 600, INK, mono=True)
    d.text(204, 691, "Chaque nœud ajoute aussi son passage à trace.", 14.5)
    d.raw(
        f'<path d="M0 730 H800" stroke="{RED}" stroke-width="1.8" stroke-dasharray="9 6"/><rect x="236" y="718" width="328" height="24" fill="#fff"/>'
    )
    d.text(400, 736, "limite du graphe : l'agent s'arrête ici", 15, 600, RED, "middle")
    for i, (k, t, s, ic, kd) in enumerate(
        [
            ("o1", "Revue des données", "ni créneau ni ordre", "p_loupe", "grey"),
            ("o2", "Surveillance", "ni créneau ni ordre", "p_jauge", "grey"),
            ("o3", "Inspection proposée", "dossier en attente", "p_calendrier", "node"),
        ]
    ):
        d.box(k, i * 190, 762, 176, 112, t, s, kd, icon=ic, isz=36)
    d.box(
        "hum",
        606,
        762,
        194,
        112,
        "Personne habilitée",
        "approuve ou refuse avec son jeton",
        "core",
        icon="p_personne",
        isz=36,
    )
    d.link("o3.r", "hum.l", kind="human")
    return d


def agent_court():
    d = Diagram("06b_agent_compact", 800, 214)
    d.raw(f'<circle cx="12" cy="52" r="11" fill="{INK}"/>')
    d.nodes["START"] = (1, 41, 22, 22)
    d.text(1, 86, "START", 13, 600, INK, mono=True)
    prev = "START"
    rules = [
        "données complètes ? score et seuil",
        "facteurs SHAP, sans cause inventée",
        "haute ou normale, selon l'écart",
        "premier créneau libre et futur",
        "dossier en attente",
    ]
    for i, (n, *_rest) in enumerate(NODES):
        x = 50 + i * 124
        d.box(n, x, 30, 104, 44, n, "", "node", r=22, mono=True, size=14, bw=1.8)
        d.link(f"{prev}.r", f"{n}.l", kind="human")
        d.text(x + 52, 98, rules[i], 14, 400, BODY, "middle", w=114)
        prev = n
    d.raw(
        f'<circle cx="684" cy="52" r="12" fill="#fff" stroke="{INK}" stroke-width="2"/><circle cx="684" cy="52" r="7" fill="{INK}"/>'
    )
    d.nodes["END"] = (672, 40, 24, 24)
    d.link("prepare.r", "END.l", kind="human")
    d.text(684, 86, "END", 13, 600, INK, "middle", mono=True)
    d.raw(f'<path d="M712 8 V206" stroke="{RED}" stroke-width="1.8" stroke-dasharray="8 5"/>')
    pict(d, 762, 52, "p_personne", 26, NAVY, NAVY, 30, "hum")
    d.text(760, 98, "décision humaine", 14, 600, INK, "middle", w=78)
    d.link("END.r", "hum.l", kind="human")
    d.raw(
        f'<path d="M50 160 H694 M50 154 v12 M694 154 v12" stroke="{LINE}" stroke-width="1.4" fill="none"/>'
    )
    d.text(
        372,
        188,
        "État partagé : prediction, constraints, now → decision, diagnosis, priority, plan, draft, trace",
        14,
        400,
        BODY,
        "middle",
    )
    return d


ALL = [globale, fonctionnelle, technique, donnees, modele, rul, agent, agent_court]
