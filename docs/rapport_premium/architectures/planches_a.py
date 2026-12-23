"""Schémas 1 à 6 : vue fonctionnelle, vue technique, données, C1, RUL, agent."""

# ruff: noqa: E501
from engine import BLUE, EDGES, LINE, MIST, NAVY, RED, SLATE, TEAL, Diagram, width


def legend(d, x, y, items, gap=26):
    for kind, label in items:
        col, dash, lw = EDGES[kind]
        d.raw(
            f'<path d="M{x} {y - 5} h34" stroke="{col}" stroke-width="{lw}" stroke-dasharray="{dash}" fill="none" marker-end="url(#full-{col[1:]})"/>'
        )
        d.text(x + 42, y, label, 13.5, 400, SLATE)
        x += 42 + width(label, 13.5) + gap


def fonctionnelle():
    d = Diagram("01_fonctionnelle", 920, 604)
    rows = [
        (
            "1",
            "Observer",
            MIST,
            SLATE,
            [
                (
                    "Relevés des camions",
                    "Données réelles SCANIA, anonymisées, rejouées dans l'ordre",
                    "card",
                ),
                (
                    "Réception et contrôle",
                    "Un relevé invalide est écarté et son motif est journalisé",
                    "card",
                ),
                (
                    "Historique du véhicule",
                    "Chaque relevé accepté rejoint ceux qui le précèdent",
                    "card",
                ),
            ],
        ),
        (
            "2",
            "Comprendre",
            "#E8F0F9",
            BLUE,
            [
                (
                    "Score de risque C1",
                    "Le véhicule doit-il être examiné avant les autres ?",
                    "blue",
                ),
                ("Explication SHAP", "Quelles mesures ont pesé dans ce score ?", "blue"),
                ("Comparaison au seuil", "Surveiller, revoir les données ou inspecter", "blue"),
            ],
        ),
        (
            "3",
            "Décider",
            "#E3F2F0",
            TEAL,
            [
                ("Proposition de l'agent", "Motif, priorité et créneau libre à l'atelier", "teal"),
                ("Décision humaine", "Une personne habilitée approuve ou refuse", "navy"),
                ("Ordre et registre", "Ordre simulé, décision conservée avec son auteur", "teal"),
            ],
        ),
    ]
    y0, hh, gap = 14, 158, 30
    for r, (n, name, bg, col, boxes) in enumerate(rows):
        y = y0 + r * (hh + gap)
        d.zone(10, y, 770, hh, fill=bg, stroke=bg, r=8)
        d.raw(f'<rect x="10" y="{y}" width="6" height="{hh}" rx="2" fill="{col}"/>')
        d.text(32, y + 66, n, 46, 600, col)
        d.text(32, y + 96, name, 17, 600, NAVY)
        for i, (t, s, k) in enumerate(boxes):
            d.box(f"b{r}{i}", 158 + i * 206, y + 22, 182, hh - 44, t, s, k, size=16)
        d.link(f"b{r}0.r", f"b{r}1.l", kind="plain")
        d.link(f"b{r}1.r", f"b{r}2.l", kind="plain")
    d.link("b02.b", "b10.t", kind="plain")
    d.link("b12.b", "b20.t", kind="plain")
    d.box(
        "mon",
        812,
        y0,
        98,
        3 * hh + 2 * gap,
        "Superviser",
        "Grafana montre les relevés, les scores, les alertes et l'état des dossiers",
        "navy",
        icon=None,
        size=15,
    )
    for r in range(3):
        d.link(f"b{r}2.r", (812, y0 + r * (hh + gap) + hh / 2), kind="plain")
    d.text(
        10,
        592,
        "L'agent prépare, la personne décide : aucun ordre n'existe sans approbation.",
        14.5,
        500,
        NAVY,
    )
    return d


def technique():
    d = Diagram("02_technique", 1380, 812)
    d.zone(
        14,
        14,
        1352,
        724,
        "Poste local : projet Docker Compose, ports publiés sur 127.0.0.1",
        "#FBFCFE",
        LINE,
        icon="docker",
    )
    d.box("csv", 40, 76, 190, 86, "Relevés SCANIA", "CSV en lecture seule", "grey", shape="cyl")
    d.box("replay", 40, 226, 190, 84, "Replay", "tâche ponctuelle", "card", icon="python")
    d.box(
        "mqtt", 300, 226, 190, 84, "Mosquitto 2", "courtier MQTT", "card", icon="eclipsemosquitto"
    )
    d.box(
        "ing",
        300,
        392,
        190,
        92,
        "Ingestion",
        "contrôle, puis écriture ou rejet",
        "card",
        icon="python",
    )
    d.box(
        "init",
        300,
        570,
        190,
        84,
        "Initialisation",
        "schéma et migrations, tâche ponctuelle",
        "card",
    )
    d.box(
        "ts",
        590,
        226,
        200,
        330,
        "TimescaleDB",
        "PostgreSQL 17\nrelevés, scores,\npropositions,\nnotifications, rejets",
        "blue",
        icon="timescale",
        shape="cyl",
        size=17,
    )
    d.box("graf", 590, 632, 200, 84, "Grafana 11.6", "tableau du parc", "card", icon="grafana")
    d.box("mlf", 870, 76, 200, 86, "MLflow", "registre du modèle C1", "card", icon="mlflow")
    d.box(
        "sco",
        870,
        226,
        200,
        92,
        "Scoreur",
        "C1 et SHAP, toutes les 5 s",
        "card",
        icon="scikitlearn",
    )
    d.box(
        "age",
        870,
        464,
        200,
        92,
        "Service agent",
        "alertes et suivi, toutes les 10 s",
        "card",
        icon="python",
    )
    d.box(
        "mnt",
        870,
        632,
        200,
        84,
        "Fichiers montés",
        "jeu de démonstration et modèle RUL, lecture seule",
        "grey",
    )
    d.box(
        "ui", 1150, 76, 200, 86, "Navigateur", "/ui et Decision Center", "navy", icon="javascript"
    )
    d.box(
        "api",
        1150,
        226,
        200,
        330,
        "API FastAPI",
        "prédiction C1, RUL,\ngraphe LangGraph,\nrègles d'approbation,\npages web",
        "teal",
        icon="fastapi",
        size=17,
    )
    d.box("gmao", 1150, 626, 200, 96, "GMAO simulée", "SQLite", "blue", icon="sqlite", shape="cyl")
    d.link("csv.b", "replay.t", "", "once")
    d.link("replay.r", "mqtt.l", "QoS 1", "data")
    d.link("mqtt.b", "ing.t", "scania/{id}/readout", "data")
    d.link("ing.r", (590, 438), "SQL", "data")
    d.link("init.r", (690 - 60, 556), "", "once", via=[(630, 612)])
    d.link((790, 252), (870, 252), "à noter", "data")
    d.link((870, 294), (790, 294), "scores", "data")
    d.link((790, 490), (870, 490), "alertes", "data")
    d.link((870, 532), (790, 532), "suivi", "data")
    d.link("ts.b", "graf.t", "SQL, lecture", "data")
    d.link("mlf.b", "sco.t", "C1 au démarrage", "once")
    d.link("mlf.r", (1150, 252), "", "once", via=[(1110, 119), (1110, 252)])
    d.link("age.r", (1150, 510), "HTTP", "api")
    d.link((1150, 392), (790, 392), "lecture du parc et du dernier relevé (SQL)", "data")
    d.link("mnt.r", (1150, 540), "", "once", via=[(1110, 674), (1110, 540)])
    d.link("ui.b", "api.t", "HTTP, JSON", "api", tail="full")
    d.link("api.b", "gmao.t", "transactions", "data", tail="full")
    legend(
        d,
        24,
        776,
        [
            ("data", "Donnée courante"),
            ("api", "Appel HTTP"),
            ("once", "Opération ponctuelle ou chargement au démarrage"),
        ],
    )
    d.text(
        1356,
        776,
        "Grafana lit seulement TimescaleDB ; seule l'API écrit dans la GMAO simulée.",
        13.5,
        500,
        NAVY,
        "end",
    )
    return d


def donnees():
    d = Diagram("03_pipeline_donnees", 920, 850)
    d.box(
        "r", 20, 14, 270, 78, "Relevés opérationnels", "105 mesures par relevé", "blue", shape="cyl"
    )
    d.box(
        "t",
        325,
        14,
        270,
        78,
        "Suivi des réparations",
        "fin de suivi, réparation ou non",
        "blue",
        shape="cyl",
    )
    d.box("s", 630, 14, 270, 78, "Spécifications", "non utilisées par C1", "grey", shape="cyl")
    d.box(
        "split",
        20,
        140,
        575,
        62,
        "Découpage par véhicule, avant toute exploration",
        "23 550 véhicules de la partition d'entraînement officielle",
        "navy",
        r=4,
    )
    d.link("r.b", (155, 140), kind="data")
    d.link("t.b", (460, 140), kind="data")
    # voie du jeu réservé
    d.zone(690, 250, 210, 520, "Jeu réservé", "#FCECEE", RED, dash=True, color="#8E0C21")
    d.box("h1", 706, 296, 178, 92, "3 710 véhicules", "écartés dès la lecture des fichiers", "card")
    d.box(
        "h2", 706, 640, 178, 112, "Une seule lecture", "13 décembre 2026, après le gel de C1", "red"
    )
    d.link("h1.b", "h2.t", "aucun réglage", "stop", dash="6 4")
    d.link("split.r", "h1.t", "", "stop", via=[(795, 171)])
    # développement
    d.zone(20, 250, 640, 580, "Développement : 19 840 véhicules, 945 957 relevés", "#F7FAFD", LINE)
    d.link((260, 202), (260, 250), kind="data")
    d.box(
        "aud",
        40,
        292,
        280,
        92,
        "Audit de qualité",
        "0,296 % de cellules manquantes, aucun doublon ; rien n'est corrigé",
        "card",
    )
    d.box(
        "cib",
        360,
        292,
        280,
        92,
        "Cible à 48 pas",
        "réparation observée, suivi suffisant ou issue inconnue",
        "blue",
    )
    d.link("aud.r", "cib.l", kind="data")
    d.text(40, 420, "Répartition des instants selon la cible", 14, 600, NAVY)
    # barre à l'échelle : 775 256 déterminés, 170 701 indéterminés
    w1 = round(600 * 775256 / 945957)
    d.box("ok", 40, 432, w1, 50, "775 256 instants à issue connue", "", "solidblue", r=2)
    d.box("cen", 40 + w1 + 3, 432, 600 - w1 - 3, 50, "170 701", "", "grey", r=2)
    d.text(640, 500, "issue inconnue, exclus (18,05 %)", 13.5, 400, SLATE, "end")
    d.box(
        "sel",
        40,
        540,
        280,
        92,
        "Choix des instants",
        "au plus 8 par véhicule, poids total égal pour chacun",
        "card",
    )
    d.box(
        "feat",
        360,
        540,
        280,
        92,
        "422 variables",
        "passé du véhicule seulement, jamais le futur",
        "blue",
    )
    d.link((180, 482), "sel.t", kind="data")
    d.link("sel.r", "feat.l", kind="data")
    y = 662
    for i, (a, b) in enumerate(
        [
            ("dernière valeur", "105"),
            ("moyenne sur 5", "105"),
            ("pente sur 5", "105"),
            ("absences sur 5", "105"),
        ]
    ):
        d.box(f"f{i}", 40 + i * 122, y, 117, 58, b, a, "card", size=17, subsize=13.5, r=2)
    d.box("f5", 40 + 4 * 122, y, 112, 58, "2", "âge, relevés", "card", size=17, subsize=13.5, r=2)
    d.link("feat.b", (500, 662), kind="data")
    d.box(
        "mat",
        40,
        756,
        600,
        56,
        "Matrice d'apprentissage : 122 127 instants, dont 4 502 positifs",
        "imputation par la moyenne, apprise sur l'apprentissage seul",
        "navy",
        r=4,
    )
    d.link((340, 720), "mat.t", kind="data")
    return d


def modele():
    d = Diagram("04_pipeline_c1", 920, 800)
    d.zone(
        14,
        14,
        892,
        300,
        "Développement : cinq plis par véhicule, 19 839 véhicules",
        "#F7FAFD",
        LINE,
    )
    # matrice de validation croisée
    for f in range(5):
        for k in range(5):
            on = f == k
            d.raw(
                f'<rect x="{84 + k * 38}" y="{66 + f * 34}" width="34" height="28" rx="3" fill="{BLUE if on else "#DCE7F3"}"/>'
            )
        d.text(76, 85 + f * 34, f"pli {f + 1}", 13.5, 400, SLATE, "end")
    d.nodes["cv"] = (84, 66, 186, 164)
    d.raw(
        f'<rect x="84" y="252" width="16" height="14" rx="2" fill="#DCE7F3"/><rect x="204" y="252" width="16" height="14" rx="2" fill="{BLUE}"/>'
    )
    d.text(105, 264, "apprentissage", 13.5)
    d.text(225, 264, "prédiction", 13.5)
    d.text(84, 292, "Un véhicule n'est jamais des deux côtés.", 13.5, 500, NAVY)
    for i, (n, s, ap, k) in enumerate(
        [
            ("Régression logistique", "référence simple", "AP 0,109", "card"),
            ("C1, gradient boosting", "100 itérations, 15 feuilles", "AP 0,152", "blue"),
            ("Variante régularisée", "200 itérations, 7 feuilles", "AP 0,144", "card"),
        ]
    ):
        y = 58 + i * 64
        d.box(f"m{i}", 330, y, 222, 54, n, s, k, size=14.5, subsize=13.5)
        d.text(566, y + 33, ap, 15, 600, NAVY)
    d.link("cv.r", "m1.l", kind="data")
    d.box(
        "rule",
        672,
        96,
        212,
        106,
        "Règle écrite avant",
        "remplacer C1 seulement si le gain est établi : il ne l'est pas",
        "teal",
    )
    d.link((636, 149), "rule.l", kind="plain")
    d.text(
        372,
        270,
        "Écart entre C1 et la régression logistique :\n0,043, intervalle à 97,5 % [0,022 ; 0,068]",
        13.5,
        500,
        NAVY,
    )
    # gel
    d.zone(14, 352, 440, 206, "Gel, commit 621ee14", "#FFFFFF", NAVY)
    d.box(
        "fin",
        34,
        394,
        190,
        142,
        "Entraînement final",
        "une fois, sur 122 127 instants, avec les réglages fixés",
        "card",
        icon="scikitlearn",
    )
    d.box(
        "thr",
        244,
        394,
        190,
        142,
        "Seuil 0,657",
        "médiane des seuils qui donnent 10 % d'alertes dans chaque pli",
        "card",
    )
    d.link((777, 202), (234, 352), "", "data", via=[(777, 334), (234, 334)])
    # évaluation
    d.zone(
        506,
        352,
        400,
        206,
        "Jeu réservé, ouvert après le gel",
        "#FCECEE",
        RED,
        dash=True,
        color="#8E0C21",
    )
    d.box(
        "ev",
        526,
        394,
        360,
        142,
        "Évaluation unique sur 3 710 véhicules",
        "AP 0,129, intervalle à 95 % [0,094 ; 0,189]\n403 alertes, 44 réparations signalées sur 108\naucun retour vers le modèle ni le seuil",
        "card",
    )
    d.link((454, 465), "ev.l", "", "stop")
    # service
    d.zone(14, 600, 892, 186, "Mise en service", "#F2F8F7", TEAL)
    d.box(
        "ml",
        34,
        642,
        190,
        124,
        "MLflow",
        "version, exécution et empreinte SHA-256",
        "card",
        icon="mlflow",
    )
    d.box(
        "chk",
        258,
        642,
        190,
        124,
        "Chargement vérifié",
        "nom, seuil, 422 colonnes ; un écart arrête le service",
        "card",
    )
    d.box(
        "inf",
        482,
        642,
        190,
        124,
        "Score C1",
        "même fonction pour le scoreur et pour l'API",
        "teal",
        icon="python",
    )
    d.box(
        "sh", 706, 642, 180, 124, "SHAP", "la somme des contributions redonne le score brut", "teal"
    )
    d.link((196, 558), (196, 642), "import vérifié", "once", at=(196, 579))
    d.link("ml.r", "chk.l", kind="once")
    d.link("chk.r", "inf.l", kind="data")
    d.link("inf.r", "sh.l", kind="data")
    return d


def rul():
    d = Diagram("05_pipeline_rul", 920, 700)
    d.box(
        "pop",
        260,
        14,
        400,
        66,
        "19 840 véhicules, deuxième relevé",
        "durée jusqu'à la réparation ou jusqu'à la fin du suivi",
        "blue",
        r=4,
    )
    # frise de censure
    d.zone(14, 104, 892, 150, "Deux issues possibles, traitées différemment", "#FFFFFF", LINE)
    for y, lab, x2, col, end in [
        (160, "Réparation observée", 640, BLUE, "événement"),
        (212, "Suivi interrompu", 500, SLATE, "censure à droite : la durée réelle est plus longue"),
    ]:
        d.text(34, y + 5, lab, 14, 500, NAVY)
        d.raw(
            f'<path d="M200 {y} H{x2}" stroke="{col}" stroke-width="5" stroke-linecap="round"/><circle cx="200" cy="{y}" r="6" fill="#fff" stroke="{col}" stroke-width="3"/>'
        )
        d.raw(
            f'<path d="M{x2 - 7} {y - 7} l14 14 m0 -14 l-14 14" stroke="{RED}" stroke-width="3.5"/>'
            if end == "événement"
            else f'<circle cx="{x2}" cy="{y}" r="7" fill="#fff" stroke="{col}" stroke-width="3"/><path d="M{x2 + 12} {y} h40" stroke="{col}" stroke-width="2" stroke-dasharray="4 4"/>'
        )
        d.text(x2 + (22 if end == "événement" else 62), y + 5, end, 13.5)
    d.text(200, 184, "2e relevé", 13, 400, SLATE, "middle")
    d.link("pop.b", (460, 104), kind="data")
    d.box(
        "tr", 60, 290, 360, 62, "Apprentissage : 15 872 véhicules", "1 528 réparations", "card", r=4
    )
    d.box("va", 500, 290, 360, 62, "Validation : 3 968 véhicules", "376 réparations", "card", r=4)
    d.link((240, 254), "tr.t", kind="data")
    d.link((680, 254), "va.t", kind="data")
    d.box("km", 60, 396, 170, 84, "Kaplan–Meier", "même courbe pour tous", "grey")
    d.box("cox", 250, 396, 170, 84, "Cox régularisé", "courbe propre au véhicule", "blue")
    d.link((145, 352), "km.t", kind="data")
    d.link((335, 352), "cox.t", kind="data")
    d.box(
        "cmp",
        500,
        390,
        360,
        96,
        "Comparaison à 48, 96 et 192 pas",
        "indice C : Cox meilleur (0,687 contre 0,5)\nerreur de Brier : à égalité (0,0180 et 0,0178)",
        "card",
    )
    d.link("va.b", "cmp.t", kind="data")
    d.link("cox.r", "cmp.l", kind="data")
    d.link("km.b", (560, 486), kind="data", via=[(145, 508), (560, 508)])
    d.box(
        "ver",
        500,
        534,
        360,
        52,
        "Supériorité non établie : usage expérimental",
        "",
        "red",
        r=4,
        size=15,
    )
    d.link("cmp.b", "ver.t", kind="plain")
    d.zone(14, 606, 892, 82, "", "#F2F8F7", TEAL)
    d.box(
        "ck",
        30,
        620,
        250,
        54,
        "Empreinte vérifiée",
        "sinon « indisponible »",
        "card",
        size=14.5,
        subsize=13.5,
    )
    d.box(
        "ap",
        330,
        620,
        240,
        54,
        "POST /rul",
        "à partir du deuxième relevé",
        "teal",
        size=14.5,
        subsize=13.5,
    )
    d.box(
        "af",
        620,
        620,
        270,
        54,
        "Affichage « recherche »",
        "sans effet sur C1 ni sur les ordres",
        "teal",
        size=14.5,
        subsize=13.5,
    )
    d.link("ck.r", "ap.l", kind="data")
    d.link("ap.r", "af.l", kind="data")
    d.link("cox.b", "ck.t", "modèle", "once", via=[(335, 560), (155, 560)])
    return d


def agent():
    d = Diagram("06_agent_langgraph", 920, 860)
    d.box(
        "in",
        30,
        14,
        330,
        66,
        "Entrée du graphe",
        "prédiction C1, calendrier de l'atelier, heure",
        "grey",
        r=4,
    )
    d.zone(
        14,
        104,
        892,
        560,
        "Graphe LangGraph : cinq nœuds, un seul chemin, aucun modèle de langage",
        "#F7FAFD",
        LINE,
        icon="langgraph",
    )
    d.text(118, 160, "Nœud", 13.5, 600, SLATE, "middle")
    d.text(236, 160, "Règle appliquée", 13.5, 600, SLATE)
    d.text(636, 160, "Résultat écrit dans l'état", 13.5, 600, SLATE)
    steps = [
        (
            "assess",
            "Données incomplètes, puis score comparé au seuil du modèle chargé",
            "Action : revue des données, surveillance ou inspection",
        ),
        (
            "diagnose",
            "Reprise des contributions SHAP, sans cause mécanique inventée",
            "Facteurs et familles de capteurs",
        ),
        (
            "prioritize",
            "Haute si le score couvre au moins la moitié de l'écart entre le seuil et 1",
            "Priorité : haute, normale ou sans objet",
        ),
        (
            "schedule",
            "Premier créneau libre, futur, assez long et avant l'échéance",
            "Créneau, ou planification humaine requise",
        ),
        (
            "prepare",
            "Assemblage du dossier, pièces et cause laissées au technicien",
            "Brouillon en attente d'une personne",
        ),
    ]
    for i, (n, rule, out) in enumerate(steps):
        y = 176 + i * 96
        d.box(n, 38, y, 160, 60, n, "", "solidblue", r=30, mono=True, size=15.5)
        d.text(236, y + 26, rule, 14.5, 400, NAVY, w=350)
        d.text(636, y + 26, out, 14.5, 400, NAVY, w=250)
        d.raw(
            f'<path d="M210 {y + 30} H226 M598 {y + 30} H624" stroke="{LINE}" stroke-width="1.5"/>'
        )
        if i:
            d.link(f"{steps[i - 1][0]}.b", f"{n}.t", kind="data")
            d.raw(f'<path d="M226 {y - 18} H890" stroke="{LINE}" stroke-width="1"/>')
    d.link((118, 80), "assess.t", kind="data")
    d.text(
        38,
        652,
        "START → assess → … → prepare → END, chaque passage est inscrit dans la trace.",
        13.5,
        500,
        SLATE,
    )
    d.box("o1", 18, 712, 200, 62, "Revue des données", "ni créneau ni ordre", "grey")
    d.box("o2", 250, 712, 200, 62, "Surveillance", "ni créneau ni ordre", "grey")
    d.box("o3", 470, 712, 200, 62, "Inspection proposée", "dossier en attente", "blue")
    d.link((118, 664), "o1.t", kind="plain")
    d.link((350, 664), "o2.t", kind="plain")
    d.link((570, 664), "o3.t", kind="plain")
    d.box(
        "hum", 716, 700, 190, 86, "Personne habilitée", "approuve ou refuse, hors du graphe", "navy"
    )
    d.link("o3.r", "hum.l", kind="human")
    d.text(
        30,
        822,
        "L'agent ne peut pas valider sa propre proposition : l'approbation n'est pas un nœud du graphe et son jeton y est refusé.",
        14,
        500,
        NAVY,
        w=870,
    )
    return d


ALL = [fonctionnelle, technique, donnees, modele, rul, agent]
