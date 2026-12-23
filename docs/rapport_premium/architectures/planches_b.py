"""Schémas 7 à 12 : BPMN, cas d'utilisation, séquence, états, données, Decision Center."""

# ruff: noqa: E501
from xml.sax.saxutils import quoteattr

from engine import BLUE, LINE, NAVY, RED, SLATE, TEAL, Diagram, width


class Bpmn:
    """Dessine et décrit en même temps : le fichier .bpmn garde les coordonnées du schéma."""

    def __init__(self, d, process):
        self.d, self.process, self.nodes, self.flows, self.lanes = d, process, [], [], []

    def lane(self, key, y, h, title, fill):
        d = self.d
        d.raw(
            f'<rect x="14" y="{y}" width="{d.w - 28}" height="{h}" fill="{fill}" stroke="{LINE}" stroke-width="1.2"/><rect x="14" y="{y}" width="38" height="{h}" fill="{NAVY}"/>'
        )
        lines = title.split("\n")
        for i, t in enumerate(lines):
            x = 38 + (i - (len(lines) - 1) / 2) * 17
            d.front.append(
                f'<text transform="translate({x:.0f} {y + h / 2}) rotate(-90)" font-family="Inter" font-size="14" font-weight="600" fill="#fff" text-anchor="middle">{t}</text>'
            )
        d.cell(
            title.replace("\n", " "),
            14,
            y,
            d.w - 28,
            h,
            f"swimlane;horizontal=0;startSize=38;html=1;fillColor={NAVY};fontColor=#FFFFFF;swimlaneFillColor={fill};strokeColor={LINE};",
        )
        self.lanes.append((key, y, h, title.replace("\n", " ")))

    def task(self, key, x, y, w, h, title, kind="card", tag="task"):
        self.d.box(key, x, y, w, h, title, "", kind, r=8, size=14.5)
        self.nodes.append((tag, key, title, x, y, w, h, ""))

    def gate(self, key, cx, cy, title, tx, ty, anchor="middle"):
        self.d.box(key, cx - 24, cy - 24, 48, 48, "", "", "node", shape="diamond", bw=1.8)
        self.d.raw(
            f'<path d="M{cx - 8} {cy - 8} l16 16 m0 -16 l-16 16" stroke="{NAVY}" stroke-width="3"/>'
        )
        self.d.text(tx, ty, title, 14, 600, NAVY, anchor)
        self.nodes.append(
            ("exclusiveGateway", key, title.replace("\n", " "), cx - 24, cy - 24, 48, 48, "")
        )

    def event(self, key, cx, cy, title, tx, ty, anchor="start", tag="endEvent", icon="", host=""):
        r = 14
        end = tag == "endEvent"
        bw = 3.4 if end else 1.6
        self.d.box(key, cx - r, cy - r, 2 * r, 2 * r, "", "", "node", shape="circle", bw=bw)
        if host:
            self.d.allow.append({key, host})
            self.d.raw(
                f'<circle cx="{cx}" cy="{cy}" r="{r - 3.5}" fill="none" stroke="{SLATE}" stroke-width="1.2"/>'
            )
        if icon == "message":
            self.d.raw(
                f'<path d="M{cx - 7} {cy - 5} h14 v10 h-14 z l7 6 l7 -6" fill="none" stroke="{NAVY}" stroke-width="1.4"/>'
            )
        if icon == "timer":
            self.d.raw(
                f'<circle cx="{cx}" cy="{cy}" r="7" fill="none" stroke="{NAVY}" stroke-width="1.3"/><path d="M{cx} {cy - 5} V{cy} H{cx + 4}" fill="none" stroke="{NAVY}" stroke-width="1.3"/>'
            )
        if title:
            self.d.text(tx, ty, title, 13.5, 400, SLATE, anchor)
        self.nodes.append(
            (tag, key, title.replace("\n", " "), cx - r, cy - r, 2 * r, 2 * r, f"{icon}|{host}")
        )

    def flow(self, a, b, label="", via=None, at=None, bg="#FFFFFF", ids=None):
        self.d.link(a, b, label, "plain", via=via, at=at, bg=bg)
        ends = ids or (a.rsplit(".", 1)[0], b.rsplit(".", 1)[0])
        self.flows.append((*ends, label, self.d.links[-1][0]))

    def xml(self):
        q = quoteattr
        inc, out = {}, {}
        for i, (a, b, _, _) in enumerate(self.flows):
            out.setdefault(a, []).append(f"f{i}")
            inc.setdefault(b, []).append(f"f{i}")
        body = "<bpmn:laneSet id='lanes'>"
        for k, y, h, t in self.lanes:
            refs = "".join(
                f"<bpmn:flowNodeRef>{n[1]}</bpmn:flowNodeRef>"
                for n in self.nodes
                if y <= n[4] + n[6] / 2 < y + h
            )
            body += f"<bpmn:lane id={q(k)} name={q(t)}>{refs}</bpmn:lane>"
        body += "</bpmn:laneSet>"
        di = f"<bpmndi:BPMNShape id='pool_di' bpmnElement='pool' isHorizontal='true'><dc:Bounds x='-16' y='{self.lanes[0][1]}' width='{self.d.w - 14 + 16}' height='{sum(x[2] for x in self.lanes)}'/></bpmndi:BPMNShape>"
        for k, y, h, _ in self.lanes:
            di += f"<bpmndi:BPMNShape id='{k}_di' bpmnElement='{k}' isHorizontal='true'><dc:Bounds x='14' y='{y}' width='{self.d.w - 28}' height='{h}'/></bpmndi:BPMNShape>"
        for tag, k, t, x, y, w, h, extra in self.nodes:
            icon, _, host = extra.partition("|")
            at = f" attachedToRef='{host}'" if host else ""
            defs = {
                "message": f"<bpmn:messageEventDefinition id='{k}_def'/>",
                "timer": f"<bpmn:timerEventDefinition id='{k}_def'/>",
            }.get(icon, "")
            links = "".join(
                f"<bpmn:incoming>{f}</bpmn:incoming>" for f in inc.get(k, [])
            ) + "".join(f"<bpmn:outgoing>{f}</bpmn:outgoing>" for f in out.get(k, []))
            body += f"<bpmn:{tag} id='{k}' name={q(t)}{at}>{links}{defs}</bpmn:{tag}>"
            di += f"<bpmndi:BPMNShape id='{k}_di' bpmnElement='{k}'><dc:Bounds x='{x}' y='{y}' width='{w}' height='{h}'/></bpmndi:BPMNShape>"
        for i, (a, b, t, pts) in enumerate(self.flows):
            body += f"<bpmn:sequenceFlow id='f{i}' name={q(t)} sourceRef='{a}' targetRef='{b}'/>"
            di += (
                f"<bpmndi:BPMNEdge id='f{i}_di' bpmnElement='f{i}'>"
                + "".join(f"<di:waypoint x='{x}' y='{y}'/>" for x, y in pts)
                + "</bpmndi:BPMNEdge>"
            )
        return (
            "<?xml version='1.0' encoding='UTF-8'?>\n<bpmn:definitions xmlns:bpmn='http://www.omg.org/spec/BPMN/20100524/MODEL' xmlns:bpmndi='http://www.omg.org/spec/BPMN/20100524/DI' xmlns:dc='http://www.omg.org/spec/DD/20100524/DC' xmlns:di='http://www.omg.org/spec/DD/20100524/DI' id='defs' targetNamespace='http://bpmn.io/schema/bpmn'>"
            f"<bpmn:collaboration id='collab'><bpmn:participant id='pool' name={q(self.process)} processRef='proc'/></bpmn:collaboration><bpmn:process id='proc' name={q(self.process)} isExecutable='false'>{body}</bpmn:process>"
            f"<bpmndi:BPMNDiagram id='dia'><bpmndi:BPMNPlane id='plane' bpmnElement='collab'>{di}</bpmndi:BPMNPlane></bpmndi:BPMNDiagram></bpmn:definitions>"
        )


def bpmn():
    d = Diagram("07_bpmn_metier", 1380, 846)
    b = Bpmn(d, "Du relevé à la décision de maintenance")
    b.lane("l1", 14, 116, "Système de\nprédiction", "#FFFFFF")
    b.lane("l2", 130, 206, "Agent\nintelligent", "#F7FAFD")
    b.lane("l3", 336, 186, "Responsable\nmaintenance", "#FFFFFF")
    b.lane("l4", 522, 192, "GMAO\nsimulée", "#F7FAFD")
    b.lane("l5", 714, 116, "Atelier\n(simulé)", "#FFFFFF")
    b.event("s", 100, 72, "relevé reçu", 100, 104, "middle", "startEvent", "message")
    b.task(
        "score",
        150,
        42,
        180,
        60,
        "Calculer le score C1 et ses facteurs SHAP",
        "blue",
        "serviceTask",
    )
    b.gate("g1", 240, 190, "Données\ncomplètes ?", 206, 178, "end")
    b.task("rev", 150, 254, 180, 58, "Demander une revue des relevés", "grey")
    b.event("e1", 372, 283, "", 0, 0)
    b.gate("g2", 500, 190, "Score au moins\négal au seuil ?", 466, 152, "end")
    b.task("mon", 410, 254, 180, 58, "Recommander la surveillance", "grey")
    b.event("e2", 632, 283, "", 0, 0)
    b.task(
        "prep", 660, 160, 200, 60, "Fixer la priorité et chercher un créneau", "teal", "serviceTask"
    )
    b.task("reg", 660, 580, 200, 58, "Enregistrer le dossier en attente", "blue", "serviceTask")
    b.task(
        "exam",
        930,
        392,
        190,
        66,
        "Examiner le motif, les facteurs et le créneau",
        "navy",
        "userTask",
    )
    b.event("t1", 974, 458, "créneau\nexpiré", 954, 484, "end", "boundaryEvent", "timer", "exam")
    b.event(
        "t2",
        1052,
        458,
        "relevé plus\nrécent",
        1070,
        484,
        "start",
        "boundaryEvent",
        "message",
        "exam",
    )
    b.task(
        "clo", 920, 590, 200, 58, "Clore le dossier et libérer le créneau", "grey", "serviceTask"
    )
    b.event("e3", 1020, 688, "rejeté, expiré ou annulé", 1042, 693, "start")
    b.gate("g3", 1172, 425, "Décision ?", 1172, 388)
    b.task("ord", 1184, 540, 172, 58, "Contrôler, puis créer l'ordre", "blue", "serviceTask")
    b.gate("g4", 1270, 650, "Contrôles réussis ?", 1238, 668, "end")
    b.event("e4", 1338, 650, "refus\n409", 1338, 684, "middle")
    b.task("ins", 1172, 744, 184, 58, "Réserver le créneau d'inspection", "teal")
    b.event("e5", 1122, 773, "ordre simulé ouvert", 1098, 778, "end")
    b.flow("s.r", "score.l")
    b.flow("score.b", "g1.t")
    b.flow("g1.b", "rev.t", "non", at=(262, 232), bg="#F7FAFD")
    b.flow("rev.r", "e1.l")
    b.flow("g1.r", "g2.l", "oui", bg="#F7FAFD")
    b.flow("g2.b", "mon.t", "non", at=(522, 232), bg="#F7FAFD")
    b.flow("mon.r", "e2.l")
    b.flow("g2.r", "prep.l", "oui", bg="#F7FAFD")
    b.flow("prep.b", "reg.t")
    b.flow("reg.r", "exam.l", via=[(884, 609), (884, 425)])
    b.flow("t1.b", (974, 590), ids=("t1", "clo"))
    b.flow("t2.b", (1052, 590), ids=("t2", "clo"))
    b.flow("clo.b", "e3.t")
    b.flow("exam.r", "g3.l")
    b.flow("g3.b", "clo.r", "refuse", via=[(1172, 619)], at=(1172, 500))
    b.flow("g3.r", "ord.t", "approuve", via=[(1270, 425)], at=(1270, 480))
    b.flow("ord.b", "g4.t")
    b.flow("g4.r", "e4.l", "non", at=(1308, 634), bg="#F7FAFD")
    b.flow("g4.b", (1270, 744), "oui", at=(1290, 704), bg="#F7FAFD", ids=("g4", "ins"))
    b.flow("ins.l", "e5.r")
    d.text(1356, 44, "Notation BPMN 2.0", 13.5, 600, NAVY, "end")
    d.text(
        1356,
        64,
        "Une seule proposition par épisode d'alerte ; un véhicule surveillé est noté de nouveau au relevé suivant.",
        13.5,
        400,
        SLATE,
        "end",
    )
    d.extra[".bpmn"] = b.xml()
    return d


def cas():
    d = Diagram("08_uml_cas_utilisation", 920, 716)
    d.raw(
        f'<rect x="188" y="12" width="544" height="692" rx="4" fill="#FBFCFE" stroke="{NAVY}" stroke-width="1.6"/>'
    )
    d.text(460, 38, "Application de maintenance SCANIA", 15.5, 600, NAVY, "middle")
    d.actor("resp", 92, 166, "Responsable\nde maintenance")
    d.actor("appr", 92, 392, "Approbateur\nhabilité")
    d.actor("expl", 92, 580, "Exploitant\ndu poste")
    d.actor("agent", 826, 220, "Service agent\n«système»")

    def uc(k, x, y, t, kind="blue"):
        d.box(k, x, y, 214, 54, t, "", kind, shape="ellipse", size=14.5)

    uc("flotte", 204, 58, "Consulter la flotte")
    uc("ana", 204, 132, "Analyser un véhicule")
    uc("prop", 204, 206, "Préparer une proposition")
    uc("graf", 204, 280, "Suivre le parc dans Grafana")
    uc("app", 204, 366, "Approuver une proposition", "teal")
    uc("ref", 204, 446, "Refuser une proposition", "teal")
    uc("reg", 204, 526, "Consulter le registre", "teal")
    uc("inst", 204, 636, "Installer et redémarrer", "grey")
    uc("rul", 502, 132, "Estimer la RUL")
    uc("sync", 502, 280, "Suivre l'état des dossiers")
    uc("ordre", 502, 366, "Créer l'ordre simulé", "node")
    uc("jet", 502, 446, "Vérifier le jeton personnel", "node")
    uc("csv", 502, 526, "Exporter la page en CSV", "node")
    uc("paq", 502, 636, "Vérifier le paquet", "node")

    def assoc(a, b):
        d.link(a, b, kind="plain", via=[], head=None)

    assoc((118, 190), "flotte.l")
    assoc((118, 198), "ana.l")
    assoc((118, 208), "prop.l")
    assoc((118, 220), "graf.l")
    assoc((118, 418), "app.l")
    assoc((118, 428), "ref.l")
    assoc((118, 440), "reg.l")
    assoc((118, 614), "inst.l")
    assoc("prop.r", (800, 250))
    assoc("sync.r", (800, 262))
    # généralisation : l'approbateur est un responsable qui dispose d'un jeton personnel
    d.raw(
        f'<path d="M92 384 V308" stroke="{SLATE}" stroke-width="1.5"/><path d="M92 294 l-9 15 h18 z" fill="#fff" stroke="{SLATE}" stroke-width="1.5"/>'
    )

    def dep(a, b, t="", x=460, y=0):
        d.link(a, b, "", "dep", via=[], head="open")
        if t:
            d.text(x, y, t, 13, 400, NAVY, "middle")

    dep("rul.l", "ana.r", "«extend»", y=150)
    dep("app.r", "ordre.l", "«include»", y=384)
    dep((398, 409), (522, 456))
    dep("ref.r", "jet.l", "«include»", y=490)
    dep((398, 536), (522, 490))
    dep("csv.l", "reg.r", "«extend»", y=572)
    dep("inst.r", "paq.l", "«include»", y=654)
    return d


def sequence():
    d = Diagram("09_uml_sequence", 920, 1276)
    xs = {"R": 66, "U": 216, "A": 376, "G": 536, "S": 696, "T": 848}
    heads = {
        "R": ("Responsable", ""),
        "U": ("Interface /ui", "navigateur"),
        "A": ("API", "FastAPI"),
        "G": ("GMAO simulée", "SQLite"),
        "S": ("Service agent", ""),
        "T": ("TimescaleDB", ""),
    }
    kinds = {"R": "navy", "U": "card", "A": "teal", "G": "blue", "S": "card", "T": "blue"}
    for k, (t, s) in heads.items():
        d.box(f"h{k}", xs[k] - 62, 10, 124, 50, t, s, kinds[k], size=14, subsize=13, r=4)
        d.raw(
            f'<path d="M{xs[k]} 60 V1262" stroke="{SLATE}" stroke-width="1.1" stroke-dasharray="5 5"/>'
        )

    def frame(y, h, tag, cond, x=10, w=900, color=NAVY, fill="none"):
        d.raw(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{color}" stroke-width="1.3"/><path d="M{x} {y} h52 v14 l-9 9 h-43 z" fill="{color}"/>'
        )
        d.front.append(d._t(x + 23, y + 17, tag, 13.5, 600, "#fff"))
        d.front.append(
            f'<rect x="{x + 58}" y="{y + 3}" width="{width(cond, 13.5, 500) + 8}" height="19" fill="#fff"/>'
        )
        d.text(x + 62, y + 18, cond, 13.5, 500, NAVY)

    def bar(k, y1, y2):
        d.raw(
            f'<rect x="{xs[k] - 5}" y="{y1}" width="10" height="{y2 - y1}" fill="#fff" stroke="{NAVY}" stroke-width="1.2"/>'
        )

    def msg(y, a, b, t, ret=False, color=None):
        s = 1 if xs[b] > xs[a] else -1
        c = color or (SLATE if ret else NAVY)
        d.raw(
            f'<path d="M{xs[a] + 5 * s} {y} H{xs[b] - 6 * s}" stroke="{c}" stroke-width="1.5" fill="none" stroke-dasharray="{"6 4" if ret else ""}" marker-end="url(#{"open" if ret else "full"}-{c[1:]})"/>'
        )
        m = (xs[a] + xs[b]) / 2
        tw = width(t, 13.5)
        if abs(xs[a] - xs[b]) - 18 < tw and abs(xs[a] - xs[b]) < 200:
            d.problems.append(f"message trop long : {t}")
        d.front.append(
            f'<rect x="{m - tw / 2 - 3}" y="{y - 18}" width="{tw + 6}" height="16" fill="#fff"/>'
        )
        d.text(m, y - 6, t, 13.5, 400, NAVY if not ret else SLATE, "middle")

    frame(76, 266, "loop", "[service agent, toutes les 10 secondes]")
    bar("S", 118, 330)
    bar("A", 186, 292)
    msg(130, "S", "T", "alertes à traiter ?")
    msg(158, "T", "S", "historique, créneaux", True)
    msg(190, "S", "A", "POST /agent/proposals, jeton de l'agent")
    d.raw(
        f'<path d="M381 206 h26 v16 h-20" fill="none" stroke="{NAVY}" stroke-width="1.5" marker-end="url(#full-102A43)"/>'
    )
    d.front.append('<rect x="412" y="206" width="236" height="17" fill="#fff"/>')
    d.text(414, 219, "score recalculé, graphe LangGraph", 13.5, 400, NAVY)
    msg(252, "A", "G", "dossier en attente")
    msg(284, "A", "S", "identifiant du dossier", True)
    msg(318, "S", "T", "suivi, notification")
    # consultation
    msg(378, "R", "U", "choisit un véhicule")
    bar("U", 374, 536)
    bar("A", 400, 520)
    msg(408, "U", "A", "GET /fleet/vehicles")
    msg(436, "A", "T", "relevés et scores enregistrés")
    msg(464, "T", "A", "historique du véhicule", True)
    msg(490, "U", "A", "POST /predict, /rul")
    msg(516, "A", "U", "score, SHAP, RUL", True)
    msg(542, "U", "R", "analyse affichée", True)
    msg(578, "R", "U", "jeton, décision")
    # alternative
    frame(600, 426, "alt", "[approuve]", color=TEAL)
    bar("U", 574, 1010)
    bar("A", 640, 868)
    msg(648, "U", "A", "POST …/approve")
    msg(676, "A", "T", "un relevé plus récent existe-t-il ?")
    msg(702, "T", "A", "dernier pas enregistré", True)
    bar("G", 726, 862)
    msg(734, "A", "G", "BEGIN IMMEDIATE")
    d.raw(
        f'<path d="M541 748 h26 v16 h-20" fill="none" stroke="{NAVY}" stroke-width="1.5" marker-end="url(#full-102A43)"/>'
    )
    d.front.append('<rect x="572" y="748" width="118" height="17" fill="#fff"/>')
    d.text(574, 761, "huit contrôles", 13.5, 400, NAVY)
    frame(778, 62, "opt", "[échec]", x=196, w=372, color=RED)
    msg(828, "A", "U", "409, sans ordre", True, RED)
    msg(828, "G", "A", "motif du refus", True, RED)
    msg(864, "G", "A", "ordre MOCK-…", True)
    msg(864, "A", "U", "200, ordre créé", True)
    d.raw(f'<path d="M10 890 H910" stroke="{TEAL}" stroke-width="1.3" stroke-dasharray="7 5"/>')
    d.front.append('<rect x="68" y="894" width="66" height="19" fill="#fff"/>')
    d.text(72, 909, "[refuse]", 13.5, 500, NAVY)
    bar("A", 932, 1004)
    msg(940, "U", "A", "POST …/reject")
    msg(970, "A", "G", "clos, auteur, date")
    msg(1000, "A", "U", "200, rejeté", True)
    # suivi asynchrone
    frame(1044, 102, "loop", "[service agent, passage suivant]")
    msg(1088, "S", "A", "GET /gmao-mock/drafts")
    msg(1112, "A", "S", "dossiers et ordres", True)
    msg(1134, "S", "T", "état, notification")
    # registre
    msg(1182, "R", "U", "ouvre le registre")
    msg(1206, "U", "A", "GET …/decisions")
    msg(1206, "A", "G", "lecture seule")
    msg(1238, "A", "U", "dossiers, statuts", True)
    msg(1238, "U", "R", "historique", True)
    return d


def etats():
    d = Diagram("10_uml_etats", 920, 640)
    d.raw(f'<circle cx="60" cy="60" r="10" fill="{NAVY}"/>')
    d.nodes["ini"] = (50, 50, 20, 20)
    d.box("ch", 180, 36, 48, 48, "", "", "node", shape="diamond", bw=1.8)
    d.link("ini.r", "ch.l", "enregistrer", "plain", at=(124, 60))
    d.box(
        "mon",
        384,
        20,
        250,
        80,
        "Surveillance ou revue",
        "statut affiché, sans créneau ni approbation possible",
        "grey",
        r=16,
    )
    d.link("ch.r", "mon.l", "", "plain")
    d.text(302, 50, "[pas d'inspection]", 13.5, 400, NAVY, "middle")
    d.zone(110, 160, 420, 330, "", "#F7FAFD", BLUE, r=16)
    d.nodes["pend"] = (110, 160, 420, 330)
    d.text(320, 190, "En attente d'une décision", 17, 600, NAVY, "middle")
    d.text(320, 211, "PENDING_HUMAN_APPROVAL", 13.5, 400, SLATE, "middle", mono=True)
    d.raw(f'<path d="M110 226 H530" stroke="{BLUE}" stroke-width="1.2"/>')
    for i, t in enumerate(
        [
            "entrée / créneau réservé dans le calendrier",
            "même inspection demandée [créneau futur] / dossier existant renvoyé",
            "approbation [un contrôle échoue] / 409, le dossier reste en attente",
            "sortie sans approbation / créneau libéré",
        ]
    ):
        d.text(130, 254 + i * 44, t, 14, 400, NAVY, w=385)
    d.text(130, 446, "Transitions internes et effets, selon scania/workflow.py", 13.5, 400, SLATE)
    d.link("ch.b", (204, 160), "[inspection]", "plain")
    outs = [
        ("rej", 160, "Rejetée", "REJECTED", "refus confirmé"),
        ("can", 256, "Annulée", "CANCELLED", "relevé plus récent"),
        ("exp", 352, "Expirée", "EXPIRED", "début du créneau"),
    ]
    for k, y, t, code, ev in outs:
        d.box(k, 700, y, 170, 66, t, "", "card", r=16)
        d.front.append(d._t(785, y + 55, code, 13, 400, SLATE, mono=True))
        d.link((530, y + 33), f"{k}.l", ev, "plain")
    d.box("app", 210, 556, 220, 66, "Approuvée", "", "teal", r=16)
    d.front.append(d._t(320, 611, "APPROVED", 13, 400, SLATE, mono=True))
    d.link((320, 490), "app.t", "approbation [huit contrôles réussis] / ordre créé", "human")
    d.raw(
        f'<path d="M430 604 q56 6 52 -14 q-4 -20 -46 -14" fill="none" stroke="{SLATE}" stroke-width="1.5" marker-end="url(#full-475569)"/>'
    )
    d.text(492, 594, "approbation répétée / même ordre", 13.5, 400, NAVY)
    d.raw(
        f'<circle cx="785" cy="590" r="13" fill="#fff" stroke="{NAVY}" stroke-width="1.6"/><circle cx="785" cy="590" r="8" fill="{NAVY}"/>'
    )
    d.nodes["fin"] = (772, 577, 26, 26)
    d.raw(
        f'<path d="M870 193 H896 V460 M870 289 H896 M870 385 H896 M896 440 V590 H802" fill="none" stroke="{SLATE}" stroke-width="1.5" marker-end="url(#full-475569)"/>'
    )
    d.text(785, 628, "état final, jamais rouvert", 13.5, 400, SLATE, "middle")
    # cadre approuvé : pas de lien vers l'état final, l'ordre reste ouvert dans la GMAO simulée
    d.front = [
        f.replace('text-anchor="start"', 'text-anchor="middle"')
        if (">REJECTED<" in f or ">CANCELLED<" in f or ">EXPIRED<" in f or ">APPROVED<" in f)
        else f
        for f in d.front
    ]
    return d


def erd():
    d = Diagram("11_erd", 1380, 786)
    d.zone(14, 14, 958, 716, "TimescaleDB, base opérationnelle", "#F7FAFD", BLUE, icon="timescale")
    d.zone(1000, 14, 366, 500, "SQLite, GMAO simulée", "#F2F8F7", TEAL, icon="sqlite")
    d.table(
        "veh",
        34,
        62,
        276,
        "scania_vehicles",
        [
            ("PK", "vehicle_id", "integer"),
            ("", "source", "text"),
            ("", "category", "text"),
            ("", "specifications", "jsonb"),
            ("", "registered_at", "timestamptz"),
        ],
    )
    d.table(
        "rea",
        34,
        290,
        276,
        "scania_readouts",
        [
            ("PK", "vehicle_id", "integer"),
            ("PK", "time_step", "double"),
            ("", "received_at", "timestamptz"),
            ("", "missing", "integer"),
            ("", "sensor_values", "jsonb"),
        ],
        note="time_step ≥ 0 (CHECK)",
    )
    d.table(
        "rejt",
        34,
        530,
        276,
        "ingestion_rejects",
        [
            ("", "received_at", "timestamptz"),
            ("", "machine_id", "text"),
            ("", "topic", "text"),
            ("", "reason", "text"),
            ("", "detail", "jsonb"),
        ],
        color=SLATE,
        note="journal des relevés refusés",
    )
    d.table(
        "ris",
        366,
        62,
        276,
        "scania_risk",
        [
            ("PK", "vehicle_id", "integer"),
            ("PK", "time_step", "double"),
            ("PK", "model_name", "text"),
            ("PK", "model_version", "text"),
            ("", "risk_score", "double"),
            ("", "threshold", "double"),
            ("", "alert", "boolean"),
            ("", "data_incomplete", "boolean"),
            ("", "readouts_used", "integer"),
            ("", "model_sha256", "text"),
            ("", "factors", "jsonb"),
            ("", "families", "jsonb"),
            ("", "scored_at", "timestamptz"),
        ],
        note="un score par relevé et par modèle",
    )
    d.table(
        "prop",
        698,
        62,
        256,
        "scania_proposals",
        [
            ("PK", "draft_id", "text"),
            ("", "vehicle_id", "integer"),
            ("", "time_step", "double"),
            ("", "action", "text"),
            ("", "priority", "text"),
            ("", "risk_score", "double"),
            ("", "slot_start", "timestamptz"),
            ("", "slot_end", "timestamptz"),
            ("", "plan_status", "text"),
            ("", "status", "text"),
            ("", "order_id", "text"),
            ("", "approver", "text"),
            ("", "approved_at", "timestamptz"),
            ("", "diagnosis", "jsonb"),
            ("", "trace", "jsonb"),
            ("", "created_at", "timestamptz"),
        ],
        note="copie de suivi, lue par Grafana",
    )
    d.table(
        "not",
        698,
        530,
        256,
        "notifications",
        [
            ("PK", "id", "bigserial"),
            ("", "created_at", "timestamptz"),
            ("", "channel", "text"),
            ("", "subject", "text"),
            ("", "message", "text"),
            ("", "ref", "text"),
        ],
    )
    d.box(
        "vue",
        366,
        530,
        276,
        90,
        "scania_fleet_status",
        "vue SQL : dernier score et dernière proposition de chaque véhicule",
        "grey",
        mono=True,
        size=14.5,
    )
    d.table(
        "dra",
        1030,
        90,
        306,
        "drafts",
        [("PK", "id", "text"), ("", "payload", "text (JSON)")],
        color=TEAL,
        note="id = SHA-256 du contenu proposé",
    )
    d.table(
        "ord",
        1030,
        300,
        306,
        "orders",
        [
            ("PK", "id", "text"),
            ("UQ", "draft_id", "text"),
            ("", "approver", "text"),
            ("", "approved_at", "text"),
            ("", "payload", "text (JSON)"),
        ],
        color=TEAL,
        note="id = « MOCK- » et 16 caractères du dossier",
    )

    def rel(a, b, tail, head, label="", **k):
        d.link(a, b, label, "dep", tail=tail, head=head, **k)

    rel("veh.b", "rea.t", "one", "zmany", "décrit")
    rel((310, 330), (366, 330), "one", "zmany")
    rel((642, 104), (698, 104), "one", "zmany")
    rel("prop.b", "not.t", "one", "zmany", "ref")
    rel((954, 124), (1030, 124), "one", "one")
    rel("dra.b", "ord.t", "one", "zone", "draft_id")
    d.box("n1", 1000, 526, 366, 204, "", "", "card", r=4)
    d.text(1018, 552, "Lecture des relations", 15, 600, NAVY)
    d.text(
        1018,
        574,
        "Tirets : relations logiques, portées par des identifiants communs. Aucune clé étrangère n'est déclarée dans le schéma SQL.",
        13.5,
        400,
        SLATE,
        w=336,
    )
    d.text(
        1018,
        634,
        "La seule contrainte physique entre dossier et ordre est l'unicité de orders.draft_id : un dossier a au plus un ordre.",
        13.5,
        400,
        SLATE,
        w=336,
    )
    d.text(
        1018,
        694,
        "Entre les deux bases, le service agent recopie l'état des dossiers. SQLite fait foi pour les décisions.",
        13.5,
        400,
        SLATE,
        w=336,
    )
    d.raw(
        f'<path d="M24 762 h40" stroke="{SLATE}" stroke-width="1.5" marker-end="url(#one-475569)"/><path d="M150 762 h48" stroke="{SLATE}" stroke-width="1.5" marker-end="url(#zmany-475569)"/><path d="M330 762 h48" stroke="{SLATE}" stroke-width="1.5" marker-end="url(#zone-475569)"/>'
    )
    d.text(74, 767, "un", 13.5)
    d.text(208, 767, "zéro ou plusieurs", 13.5)
    d.text(388, 767, "zéro ou un", 13.5)
    d.text(500, 767, "PK : clé primaire    UQ : contrainte d'unicité", 13.5)
    return d


def decision_center():
    d = Diagram("12_decision_center", 920, 790)
    # maquette de la page
    d.zone(14, 14, 892, 262, "", "#FFFFFF", NAVY, r=8)
    d.raw(
        f'<path d="M14 50 V22 q0 -8 8 -8 H898 q8 0 8 8 V50 z" fill="{NAVY}"/><circle cx="34" cy="32" r="5" fill="#fff" opacity=".5"/><circle cx="51" cy="32" r="5" fill="#fff" opacity=".5"/><circle cx="68" cy="32" r="5" fill="#fff" opacity=".5"/>'
    )
    d.text(88, 37, "Décisions et historique, page /ui dans le navigateur", 14.5, 600, "#FFFFFF")
    d.box(
        "fil",
        30,
        66,
        190,
        90,
        "Filtres",
        "véhicule, sept statuts, page de 1 à 100 dossiers",
        "blue",
        size=15,
    )
    d.box(
        "csv",
        30,
        170,
        190,
        90,
        "Export CSV",
        "page affichée seulement, fait par le navigateur",
        "blue",
        size=15,
    )
    d.box(
        "tab",
        236,
        66,
        330,
        194,
        "Registre",
        "du plus récent au plus ancien\n\nvéhicule, action, priorité, score, statut,\nordre, approbateur, créneau",
        "blue",
        size=15,
    )
    d.box(
        "fic",
        582,
        66,
        308,
        90,
        "Fiche d'un dossier",
        "score, seuil, facteurs, proposition, ordre, approbateur, date",
        "blue",
        size=15,
    )
    d.box(
        "agd",
        582,
        170,
        308,
        90,
        "Agenda de l'atelier",
        "créneaux des dossiers en attente et approuvés",
        "blue",
        size=15,
    )
    # contrôle d'accès
    d.box(
        "gate",
        14,
        322,
        892,
        54,
        "Contrôle d'accès : jeton personnel d'un approbateur, comparé par son empreinte",
        "",
        "navy",
        r=4,
        size=15,
    )
    d.link((200, 276), (200, 322), "GET /decision-center/decisions", "api", at=(200, 299))
    d.link((736, 276), (736, 322), "GET /decision-center/decisions/{key}", "api", at=(736, 299))
    d.text(460, 304, "sinon 403", 13.5, 600, "#8E0C21", "middle")
    # logique
    d.zone(14, 408, 560, 206, "Statut calculé en SQL, premier cas vrai", "#F2F8F7", TEAL)
    rules = [
        ("un ordre existe", "Approuvée"),
        ("dossier rejeté, annulé ou expiré", "ce statut"),
        ("action de surveillance", "Surveillance"),
        ("action de revue des données", "Revue des données"),
        ("sinon", "En attente"),
    ]
    for i, (a, b) in enumerate(rules):
        y = 446 + i * 32
        d.raw(f'<circle cx="42" cy="{y + 12}" r="11" fill="{TEAL}"/>')
        d.text(42, y + 17, str(i + 1), 13.5, 600, "#FFFFFF", "middle")
        d.text(64, y + 17, a, 14, 400, NAVY)
        d.text(554, y + 17, b, 14, 600, NAVY, "end")
        d.raw(
            f'<path d="M{70 + width(a, 14)} {y + 13} H{546 - width(b, 14, 600)}" stroke="{LINE}" stroke-width="1.2" stroke-dasharray="2 5"/>'
        )
    d.link((294, 376), (294, 408), kind="api")
    d.zone(596, 408, 310, 206, "Ce que le registre apporte", "#FFFFFF", LINE)
    for i, t in enumerate(
        [
            "Retrouver une décision sans connaître son identifiant",
            "Relier un ordre à son score, à son motif et à son auteur",
            "Voir les refus et les expirations, pas seulement les ordres",
        ]
    ):
        d.raw(f'<rect x="612" y="{450 + i * 54}" width="5" height="38" fill="{TEAL}"/>')
        d.text(628, 465 + i * 54, t, 14, 400, NAVY, w=266)
    # sources
    d.box("dra", 60, 668, 210, 78, "drafts", "dossiers et motifs", "blue", shape="cyl", mono=True)
    d.box("ord", 310, 668, 210, 78, "orders", "ordres simulés", "blue", shape="cyl", mono=True)
    d.link((165, 614), "dra.t", "lecture seule", "data", tail=None)
    d.link((415, 614), "ord.t", "LEFT JOIN", "data")
    d.text(60, 772, "GMAO simulée, SQLite", 13.5, 500, SLATE)
    d.box(
        "w",
        596,
        668,
        310,
        78,
        "Aucune écriture",
        "la consultation ne crée ni ne modifie aucun dossier ; un test le vérifie",
        "card",
    )
    return d


ALL = [bpmn, cas, sequence, etats, erd, decision_center]
