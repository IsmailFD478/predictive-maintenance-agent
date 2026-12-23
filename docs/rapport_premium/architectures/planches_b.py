"""Schémas 7 à 12 : BPMN, cas d'utilisation, séquence, états, données, Decision Center."""

# ruff: noqa: E501
from xml.sax.saxutils import quoteattr

from engine import BODY, INK, LINE, MID, MIST, RED, TEAL, Diagram, width
from planches_a import num

WHITE = "#FFFFFF"


class Bpmn:
    """Dessine et décrit en même temps : le fichier .bpmn garde les coordonnées du schéma."""

    def __init__(self, d, process):
        self.d, self.process, self.nodes, self.flows, self.lanes = d, process, [], [], []

    def lane(self, key, y, h, title, fill):
        d = self.d
        d.raw(
            f'<rect x="0" y="{y}" width="{d.w}" height="{h}" fill="{fill}" stroke="{INK}" stroke-width="1.3"/><rect x="0" y="{y}" width="42" height="{h}" fill="#fff" stroke="{INK}" stroke-width="1.3"/>'
        )
        lines = title.split("\n")
        for i, t in enumerate(lines):
            x = 26 + (i - (len(lines) - 1) / 2) * 17
            d.front.append(
                f'<text transform="translate({x:.0f} {y + h / 2}) rotate(-90)" font-family="Plex" font-size="15" font-weight="600" fill="{INK}" text-anchor="middle">{t}</text>'
            )
        d.cell(
            title.replace("\n", " "),
            0,
            y,
            d.w,
            h,
            f"swimlane;horizontal=0;startSize=38;html=1;fillColor=#FFFFFF;fontColor={INK};swimlaneFillColor={fill};strokeColor={INK};",
        )
        self.lanes.append((key, y, h, title.replace("\n", " ")))

    def task(self, key, x, y, w, h, title, kind="card", tag="task"):
        self.d.box(key, x, y, w, h, title, "", kind, r=9, size=15, bw=1.5)
        if tag == "userTask":  # marqueur BPMN de tâche humaine
            self.d.icon("p_personne", x + 5, y + 4, 15)
        elif tag == "serviceTask":  # marqueur BPMN de tâche de service
            self.d.raw(
                f'<g fill="none" stroke="{INK}"><circle cx="{x + 12}" cy="{y + 12}" r="4.6" stroke-width="2.4" stroke-dasharray="2.2 1.4"/><circle cx="{x + 12}" cy="{y + 12}" r="1.6"/></g>'
            )
        self.nodes.append((tag, key, title, x, y, w, h, ""))

    def gate(self, key, cx, cy, title, tx, ty, anchor="middle"):
        self.d.box(key, cx - 24, cy - 24, 48, 48, "", "", "node", shape="diamond", bw=1.8)
        self.d.raw(
            f'<path d="M{cx - 8} {cy - 8} l16 16 m0 -16 l-16 16" stroke="{INK}" stroke-width="3"/>'
        )
        self.d.text(tx, ty, title, 14.5, 600, INK, anchor)
        self.nodes.append(
            ("exclusiveGateway", key, title.replace("\n", " "), cx - 24, cy - 24, 48, 48, "")
        )

    def event(self, key, cx, cy, title, tx, ty, anchor="start", tag="endEvent", icon="", host=""):
        r = 15
        end = tag == "endEvent"
        bw = 3.4 if end else 1.8
        kd = "red" if end else "ok" if tag == "startEvent" else "node"
        self.d.box(key, cx - r, cy - r, 2 * r, 2 * r, "", "", kd, shape="circle", bw=bw)
        if host:
            self.d.allow.append({key, host})
            self.d.raw(
                f'<circle cx="{cx}" cy="{cy}" r="{r - 3.5}" fill="none" stroke="{BODY}" stroke-width="1.2"/>'
            )
        if icon == "message":
            self.d.raw(
                f'<path d="M{cx - 7} {cy - 5} h14 v10 h-14 z l7 6 l7 -6" fill="none" stroke="{INK}" stroke-width="1.4"/>'
            )
        if icon == "timer":
            self.d.raw(
                f'<circle cx="{cx}" cy="{cy}" r="7" fill="none" stroke="{INK}" stroke-width="1.3"/><path d="M{cx} {cy - 5} V{cy} H{cx + 4}" fill="none" stroke="{INK}" stroke-width="1.3"/>'
            )
        if title:
            self.d.text(tx, ty, title, 14, 400, BODY, anchor)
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
        di = f"<bpmndi:BPMNShape id='pool_di' bpmnElement='pool' isHorizontal='true'><dc:Bounds x='-30' y='{self.lanes[0][1]}' width='{self.d.w + 30}' height='{sum(x[2] for x in self.lanes)}'/></bpmndi:BPMNShape>"
        for k, y, h, _ in self.lanes:
            di += f"<bpmndi:BPMNShape id='{k}_di' bpmnElement='{k}' isHorizontal='true'><dc:Bounds x='0' y='{y}' width='{self.d.w}' height='{h}'/></bpmndi:BPMNShape>"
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
    d = Diagram("07_bpmn_metier", 800, 884)
    b = Bpmn(d, "Du relevé à la décision de maintenance")
    b.lane("l1", 0, 116, "Prédiction", WHITE)
    b.lane("l2", 116, 236, "Agent", MIST)
    b.lane("l3", 352, 178, "Responsable\nmaintenance", WHITE)
    b.lane("l4", 530, 226, "GMAO\nsimulée", MIST)
    b.lane("l5", 756, 128, "Atelier\n(simulé)", WHITE)
    # prédiction
    b.event("s", 84, 52, "relevé reçu", 84, 90, "middle", "startEvent", "message")
    b.task(
        "score", 150, 22, 210, 60, "Calculer le score C1\net ses facteurs", "card", "serviceTask"
    )
    # agent
    b.gate("g1", 255, 186, "Données\ncomplètes ?", 222, 172, "end")
    b.task("rev", 150, 276, 210, 60, "Demander une revue\ndes relevés", "card", "serviceTask")
    b.event("e1", 84, 306, "", 0, 0)
    b.gate("g2", 480, 186, "Score au moins\négal au seuil ?", 480, 134, "middle")
    b.task("mon", 380, 276, 200, 60, "Recommander\nla surveillance", "card", "serviceTask")
    b.event("e2", 618, 306, "", 0, 0)
    b.task(
        "prep", 620, 152, 172, 68, "Fixer la priorité,\nchercher un créneau", "card", "serviceTask"
    )
    # GMAO et responsable
    b.task("reg", 620, 546, 172, 62, "Enregistrer\nle dossier en attente", "card", "serviceTask")
    b.task(
        "exam",
        420,
        376,
        190,
        72,
        "Examiner le motif,\nles facteurs, le créneau",
        "card",
        "userTask",
    )
    b.event("t1", 480, 448, "créneau\nexpiré", 460, 478, "end", "boundaryEvent", "timer", "exam")
    b.event(
        "t2", 570, 448, "relevé plus\nrécent", 590, 478, "start", "boundaryEvent", "message", "exam"
    )
    b.gate("g3", 292, 412, "Décision ?", 292, 376, "middle")
    b.task("clo", 430, 578, 180, 62, "Clore le dossier,\nlibérer le créneau", "card", "serviceTask")
    b.event("e3", 520, 706, "rejeté, expiré ou annulé", 544, 711, "start")
    b.task("ord", 62, 546, 172, 62, "Contrôler,\npuis créer l'ordre", "card", "serviceTask")
    b.gate("g4", 148, 688, "Contrôles\nréussis ?", 180, 658, "start")
    b.event("e4", 330, 688, "refus 409,\nsans ordre", 352, 684, "start")
    b.task("ins", 62, 788, 172, 62, "Réserver le créneau\nd'inspection", "card")
    b.event("e5", 300, 819, "ordre simulé ouvert", 324, 824, "start")
    b.flow("s.r", "score.l")
    b.flow("score.b", "g1.t")
    b.flow("g1.b", "rev.t", "non", at=(276, 242), bg=MIST)
    b.flow("rev.l", "e1.r")
    b.flow("g1.r", "g2.l", "oui", bg=MIST)
    b.flow("g2.b", "mon.t", "non", at=(501, 242), bg=MIST)
    b.flow("mon.r", "e2.l")
    b.flow("g2.r", "prep.l", "oui", bg=MIST)
    b.flow("prep.b", "reg.t")
    b.flow("reg.t:0.25", "exam.r", via=[(663, 412)])
    b.flow("exam.l", "g3.r")
    b.flow("t1.b", (480, 578), ids=("t1", "clo"))
    b.flow("t2.b", (570, 578), ids=("t2", "clo"))
    b.flow("clo.b", "e3.t")
    b.flow("g3.b", "clo.l", "refuse", via=[(292, 609)], at=(292, 500))
    b.flow("g3.l", "ord.t", "approuve", via=[(148, 412)], at=(148, 484))
    b.flow("ord.b", "g4.t")
    b.flow("g4.r", "e4.l", "non", at=(270, 688), bg=MIST)
    b.flow("g4.b", "ins.t", "oui", at=(170, 736), bg=MIST)
    b.flow("ins.r", "e5.l")
    d.text(792, 24, "Notation BPMN 2.0", 14, 600, MID, "end")
    d.extra[".bpmn"] = b.xml()
    return d


def cas():
    d = Diagram("08_uml_cas_utilisation", 800, 860)
    d.raw(
        f'<rect x="150" y="0" width="520" height="860" fill="#fff" stroke="{INK}" stroke-width="1.5"/>'
    )
    d.text(410, 28, "Application de maintenance SCANIA", 17, 600, INK, "middle")
    d.actor("resp", 52, 160, "Responsable\nmaintenance")
    d.actor("appr", 52, 440, "Approbateur\nhabilité")
    d.actor("expl", 52, 716, "Exploitant\ndu poste")
    d.actor("agent", 738, 252, "Service\nagent")

    def uc(k, x, y, t, kind="node"):
        d.box(k, x, y, 208, 64, t, "", kind, shape="ellipse", size=15)

    uc("flotte", 172, 56, "Consulter la flotte")
    uc("ana", 172, 146, "Analyser un véhicule")
    uc("prop", 172, 236, "Préparer une proposition")
    uc("graf", 172, 326, "Suivre le parc dans Grafana")
    uc("app", 172, 440, "Approuver une proposition", "ok")
    uc("ref", 172, 530, "Refuser une proposition", "ok")
    uc("reg", 172, 620, "Consulter le registre", "ok")
    uc("inst", 172, 752, "Installer et redémarrer")
    uc("rul", 446, 146, "Estimer la RUL")
    uc("sync", 446, 326, "Suivre l'état des dossiers")
    uc("ordre", 446, 440, "Créer l'ordre simulé")
    uc("jet", 446, 530, "Vérifier le jeton personnel")
    uc("csv", 446, 620, "Exporter la page en CSV")
    uc("paq", 446, 752, "Contrôler le paquet")

    def assoc(a, b):
        d.link(a, b, kind="plain", via=[], head=None, cross=("resp", "appr", "expl"))

    assoc((80, 186), "flotte.l")
    assoc((80, 194), "ana.l")
    assoc((80, 202), "prop.l")
    assoc((80, 210), "graf.l")
    assoc((80, 464), "app.l")
    assoc((80, 474), "ref.l")
    assoc((80, 484), "reg.l")
    assoc((80, 756), "inst.l")
    assoc("prop.r", (712, 280))
    assoc("sync.r:0.5", (712, 300))
    # généralisation : l'approbateur est un responsable qui dispose d'un jeton personnel
    d.raw(
        f'<path d="M52 432 V292" stroke="{INK}" stroke-width="1.5"/><path d="M52 276 l-9 16 h18 z" fill="#fff" stroke="{INK}" stroke-width="1.5"/>'
    )

    def dep(a, b, t="", x=413, y=0):
        d.link(a, b, "", "dep", via=[], head="open")
        if t:
            d.text(x, y, t, 13.5, 400, INK, "middle")

    dep("rul.l", "ana.r", "«extend»", y=168)
    dep("app.r", "ordre.l", "«include»", y=462)
    d.link((362, 492), (466, 543), "", "dep", via=[], head="open", cross=("app", "jet"))
    dep("ref.r", "jet.l", "«include»", y=582)
    d.link((362, 632), (466, 581), "", "dep", via=[], head="open", cross=("reg", "jet"))
    dep("csv.l", "reg.r", "«extend»", y=674)
    dep("inst.r", "paq.l", "«include»", y=774)
    d.text(410, 846, "En vert : jeton personnel de l'approbateur exigé", 14.5, 400, BODY, "middle")
    return d


def sequence():
    d = Diagram("09_uml_sequence", 800, 1150)
    xs = {"R": 52, "U": 186, "A": 340, "G": 498, "T": 640, "S": 750}
    heads = {
        "R": ("Personne", "responsable", 104),
        "U": ("Page /ui", "navigateur", 104),
        "A": ("API", "FastAPI", 104),
        "G": ("GMAO", "SQLite", 104),
        "T": ("Timescale", "PostgreSQL", 104),
        "S": ("Agent", "service", 90),
    }
    for k, (t, s, w) in heads.items():
        d.box(f"h{k}", xs[k] - w / 2, 0, w, 50, t, s, "node", size=15, subsize=13.5, r=0)
        d.raw(
            f'<path d="M{xs[k]} 50 V1144" stroke="{MID}" stroke-width="1.1" stroke-dasharray="5 5"/>'
        )

    def frame(y, h, tag, cond, x=0, w=800, tint=None, els=()):
        if tint:
            d.back.insert(0, f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{tint}"/>')
        d.raw(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="none" stroke="{INK}" stroke-width="1.4"/><path d="M{x} {y} h46 v13 l-9 9 h-37 z" fill="#fff" stroke="{INK}" stroke-width="1.4"/>'
        )
        d.front.append(d._t(x + 20, y + 16, tag, 14, 600, INK))
        guard(x + 54, y + 17, cond, tint)
        for ey, c in els:
            d.raw(
                f'<path d="M{x} {ey} h{w}" stroke="{INK}" stroke-width="1.3" stroke-dasharray="8 5"/>'
            )
            guard(x + 10, ey + 19, c, tint)

    def guard(x, y, t, tint):
        d.front.append(
            f'<rect x="{x - 3}" y="{y - 14}" width="{width(t, 14, 600) + 6}" height="18" fill="{tint or "#fff"}"/>'
        )
        d.text(x, y, t, 14, 600, INK)

    def bar(k, y1, y2):
        d.raw(
            f'<rect x="{xs[k] - 5}" y="{y1}" width="10" height="{y2 - y1}" fill="#fff" stroke="{INK}" stroke-width="1.2"/>'
        )

    def msg(y, a, b, t, ret=False, color=None, bg="#fff"):
        s = 1 if xs[b] > xs[a] else -1
        c = color or (BODY if ret else INK)
        d.raw(
            f'<path d="M{xs[a] + 5 * s} {y} H{xs[b] - 6 * s}" stroke="{c}" stroke-width="1.5" fill="none" stroke-dasharray="{"6 4" if ret else ""}" marker-end="url(#{"open" if ret else "full"}-{c[1:]})"/>'
        )
        m, tw = (xs[a] + xs[b]) / 2, width(t, 14)
        if abs(xs[a] - xs[b]) - 14 < tw:
            d.problems.append(f"message trop long : {t}")
        d.front.append(
            f'<rect x="{m - tw / 2 - 2}" y="{y - 18}" width="{tw + 4}" height="15" fill="{bg}"/>'
        )
        d.text(m, y - 6, t, 14, 400, INK, "middle")

    def own(y, k, t, bg="#fff"):
        x = xs[k] + 5
        d.raw(
            f'<path d="M{x} {y} h22 v14 h-16" fill="none" stroke="{INK}" stroke-width="1.5" marker-end="url(#full-{INK[1:]})"/>'
        )
        d.front.append(
            f'<rect x="{x + 28}" y="{y - 2}" width="{width(t, 14) + 6}" height="18" fill="{bg}"/>'
        )
        d.text(x + 31, y + 12, t, 14, 400, INK)

    g1, g2, bad = "#FAFAFB", "#EEF5F4", "#FCF1F2"
    frame(66, 220, "loop", "[service agent, toutes les 10 s]", tint=g1)
    bar("S", 108, 276)
    bar("A", 144, 248)
    msg(116, "S", "T", "alertes ?", bg=g1)
    msg(140, "T", "S", "historique", True, bg=g1)
    msg(168, "S", "A", "POST /agent/proposals, jeton de l'agent", bg=g1)
    own(180, "A", "score, puis graphe LangGraph", g1)
    msg(220, "A", "G", "dossier en attente", bg=g1)
    msg(244, "A", "S", "identifiant du dossier", True, bg=g1)
    msg(272, "S", "T", "suivi", bg=g1)
    msg(312, "R", "U", "choisit un cas")
    bar("U", 306, 452)
    bar("A", 332, 446)
    msg(340, "U", "A", "GET /fleet/vehicles")
    msg(366, "A", "T", "relevés et scores enregistrés")
    msg(390, "T", "A", "historique du véhicule", True)
    msg(416, "U", "A", "POST /predict, /rul")
    msg(442, "A", "U", "score, SHAP, RUL", True)
    msg(464, "U", "R", "analyse", True)
    msg(494, "R", "U", "jeton, décision")
    # approbation ou refus
    frame(
        510,
        456,
        "alt",
        "[la personne approuve]",
        els=[(862, "[la personne refuse]")],
    )
    bar("U", 540, 958)
    bar("A", 540, 850)
    msg(552, "U", "A", "POST …/approve")
    msg(578, "A", "G", "lit le dossier")
    msg(604, "A", "T", "un relevé plus récent existe-t-il ?")
    msg(628, "T", "A", "dernier pas enregistré", True)
    bar("G", 646, 844)
    msg(654, "A", "G", "BEGIN IMMEDIATE")
    own(664, "G", "huit contrôles")
    frame(
        692,
        158,
        "alt",
        "[tous réussis]",
        x=112,
        w=560,
        tint=g2,
        els=[(774, "[un contrôle échoue]")],
    )
    d.back.insert(1, f'<rect x="112" y="774" width="560" height="76" fill="{bad}"/>')
    msg(730, "A", "G", "INSERT, COMMIT", bg=g2)
    msg(760, "A", "U", "200, ordre MOCK-…", True, TEAL, bg=g2)
    d.text(512, 736, "un seul ordre,\nmême répété", 14, 400, BODY)
    msg(824, "G", "A", "motif du refus", True, RED, bg=bad)
    msg(824, "A", "U", "409, aucun ordre", True, RED, bg=bad)
    d.text(512, 812, "créneau passé :\ndossier expiré", 14, 400, BODY)
    bar("A", 888, 958)
    msg(898, "U", "A", "POST …/reject")
    msg(924, "A", "G", "clos, auteur, date")
    msg(950, "A", "U", "200, rejeté", True)
    frame(980, 102, "loop", "[agent, passage suivant]", x=290, w=510, tint=g1)
    msg(1022, "S", "A", "GET /gmao-mock/drafts", bg=g1)
    msg(1046, "A", "S", "dossiers et ordres", True, bg=g1)
    msg(1070, "S", "T", "état", bg=g1)
    msg(1108, "R", "U", "ouvre le registre")
    msg(1108, "U", "A", "GET …/decisions")
    msg(1108, "A", "G", "lecture seule")
    msg(1136, "A", "U", "dossiers, statuts", True)
    msg(1136, "U", "R", "historique", True)
    return d


def etats():
    d = Diagram("10_uml_etats", 800, 760)
    k100 = f"url(#full-{INK[1:]})"
    d.raw(f'<circle cx="20" cy="60" r="12" fill="{INK}"/>')
    d.nodes["ini"] = (8, 48, 24, 24)
    d.box("ch", 160, 34, 52, 52, "", "", "node", shape="diamond", bw=1.8)
    d.link("ini.r", "ch.l", "enregistrer", "human", at=(96, 60))
    d.box(
        "mon",
        440,
        16,
        360,
        88,
        "Surveillance ou revue des données",
        "statut affiché, sans créneau ni approbation possible",
        "node",
        r=18,
        size=17,
    )
    d.link("ch.r", "mon.l", "[pas d'inspection]", "human", at=(326, 60))
    d.box("pend", 0, 176, 480, 344, "", "", "node", r=18, bw=2.2)
    d.text(240, 210, "En attente d'une décision", 19, 600, INK, "middle")
    d.text(240, 232, "PENDING_HUMAN_APPROVAL", 14, 400, BODY, "middle", mono=True)
    d.raw(f'<path d="M0 248 H480" stroke="{INK}" stroke-width="1.4"/>')
    for y, a, b in [
        (278, "entrée", "créneau réservé dans le calendrier"),
        (322, "même inspection demandée", "le dossier existant est renvoyé"),
        (
            366,
            "approbation [un contrôle échoue]",
            "409, le dossier reste en attente, sauf créneau déjà commencé : il expire",
        ),
        (430, "agent, toutes les 10 s", "les créneaux passés sont clos"),
        (474, "sortie sans approbation", "créneau libéré"),
    ]:
        d.text(22, y, a, 14.5, 600, INK)
        d.text(22, y + 19, "/ " + b, 14.5, 400, BODY, w=440)
    d.link("ch.b", (186, 176), "[inspection]", "human")
    for k, y, t, code, ev in [
        ("rej", 190, "Rejetée", "REJECTED", "refus confirmé"),
        ("can", 304, "Annulée", "CANCELLED", "relevé plus récent"),
        ("exp", 418, "Expirée", "EXPIRED", "créneau commencé"),
    ]:
        d.box(k, 634, y, 136, 72, "", "", "node", r=18)
        d.text(702, y + 32, t, 17, 600, INK, "middle")
        d.text(702, y + 54, code, 13.5, 400, BODY, "middle", mono=True)
        d.link((480, y + 36), f"{k}.l", ev, "human", at=(553, y + 22))
    d.box("app", 120, 640, 240, 84, "", "", "okfill", r=18)
    d.text(240, 674, "Approuvée", 19, 600, WHITE, "middle")
    d.text(240, 698, "APPROVED", 14, 400, WHITE, "middle", mono=True)
    d.link(
        (240, 520),
        "app.t",
        "approbation [huit contrôles réussis]\n/ un ordre simulé créé",
        "human",
        at=(240, 580),
        size=14.5,
    )
    d.raw(
        f'<path d="M360 700 q58 6 54 -18 q-4 -20 -48 -16" fill="none" stroke="{INK}" stroke-width="1.6" marker-end="{k100}"/>'
    )
    d.text(426, 676, "approbation répétée\n/ même ordre renvoyé", 14.5, 400, BODY)
    d.raw(
        f'<circle cx="702" cy="640" r="15" fill="#fff" stroke="{INK}" stroke-width="2"/><circle cx="702" cy="640" r="9" fill="{INK}"/>'
        f'<path d="M770 226 H792 V640 M770 340 H792 M770 454 H792 M792 600 V640 H719" fill="none" stroke="{INK}" stroke-width="1.6" marker-end="{k100}"/>'
    )
    d.text(702, 680, "dossier clos,\njamais rouvert", 14.5, 400, BODY, "middle")
    d.text(0, 754, "Notation UML : événement [condition] / effet", 14, 400, MID)
    return d


def erd():
    d = Diagram("11_erd", 800, 1010)
    T = "timestamptz"
    d.icon("timescale", 0, 0, 38)
    d.text(48, 18, "TimescaleDB", 17, 600, INK)
    d.text(48, 37, "base opérationnelle, lue par Grafana et par l'API", 14.5)
    d.table(
        "veh",
        0,
        60,
        234,
        "scania_vehicles",
        [
            ("PK", "vehicle_id", "integer"),
            ("", "source", "text"),
            ("", "category", "text"),
            ("", "specifications", "jsonb"),
            ("", "registered_at", T),
        ],
    )
    d.table(
        "rea",
        0,
        270,
        234,
        "scania_readouts",
        [
            ("PK", "vehicle_id", "integer"),
            ("PK", "time_step", "double"),
            ("", "received_at", T),
            ("", "missing", "integer"),
            ("", "sensor_values", "jsonb"),
        ],
        note="time_step ≥ 0",
    )
    d.table(
        "rejt",
        0,
        474,
        234,
        "ingestion_rejects",
        [
            ("", "received_at", T),
            ("", "machine_id", "text"),
            ("", "topic", "text"),
            ("", "reason", "text"),
            ("", "detail", "jsonb"),
        ],
        color=MID,
        note="journal des refus",
    )
    d.table(
        "ris",
        271,
        60,
        234,
        "scania_risk",
        [
            ("PK", "vehicle_id", "integer"),
            ("PK", "time_step", "double"),
            ("PK", "model_name", "text"),
            ("PK", "model_version", "text"),
            ("", "risk_score", "double"),
            ("", "threshold", "double"),
            ("", "alert", "boolean"),
            ("", "data_incomplete", "bool"),
            ("", "readouts_used", "integer"),
            ("", "model_sha256", "text"),
            ("", "factors", "jsonb"),
            ("", "families", "jsonb"),
            ("", "scored_at", T),
        ],
        note="un score par relevé et par modèle",
    )
    d.box(
        "vue",
        271,
        508,
        238,
        112,
        "scania_fleet_status",
        "vue SQL : dernier score et dernière proposition de chaque véhicule",
        "grey",
        mono=True,
        size=15,
        r=0,
    )
    d.table(
        "prop",
        542,
        60,
        234,
        "scania_proposals",
        [
            ("PK", "draft_id", "text"),
            ("", "vehicle_id", "integer"),
            ("", "time_step", "double"),
            ("", "action", "text"),
            ("", "priority", "text"),
            ("", "risk_score", "double"),
            ("", "slot_start", T),
            ("", "slot_end", T),
            ("", "plan_status", "text"),
            ("", "status", "text"),
            ("", "order_id", "text"),
            ("", "approver", "text"),
            ("", "approved_at", T),
            ("", "diagnosis", "jsonb"),
            ("", "trace", "jsonb"),
            ("", "created_at", T),
        ],
        note="copie de suivi des dossiers",
    )
    d.table(
        "not",
        542,
        508,
        234,
        "notifications",
        [
            ("PK", "id", "bigserial"),
            ("", "created_at", T),
            ("", "channel", "text"),
            ("", "subject", "text"),
            ("", "message", "text"),
            ("", "ref", "text"),
        ],
    )
    d.raw(f'<path d="M0 700 H800" stroke="{RED}" stroke-width="1.6" stroke-dasharray="9 6"/>')
    d.icon("sqlite", 0, 720, 38)
    d.text(48, 738, "SQLite, GMAO simulée", 17, 600, INK)
    d.text(48, 757, "fait foi pour les décisions, écrite par la seule API", 14.5)
    d.table(
        "dra",
        542,
        780,
        234,
        "drafts",
        [("PK", "id", "text"), ("", "payload", "text, JSON")],
        note="id = SHA-256 du contenu",
    )
    d.table(
        "ord",
        271,
        780,
        234,
        "orders",
        [
            ("PK", "id", "text"),
            ("UQ", "draft_id", "text"),
            ("", "approver", "text"),
            ("", "approved_at", "text"),
            ("", "payload", "text, JSON"),
        ],
        note="id = MOCK-…",
    )

    def rel(a, b, tail, head, **k):
        d.link(a, b, "", "dep", tail=tail, head=head, **k)

    rel("veh.b", "rea.t", "one", "zmany")
    rel((234, 312), (271, 312), "one", "zmany")
    rel((505, 104), (542, 104), "one", "zmany")
    rel("prop.b", "not.t", "one", "zmany")
    rel("dra.l:0.45", (505, 822), "one", "zone")
    d.link((776, 92), (776, 792), "", "once", via=[(792, 92), (792, 792)], tail="one", head="one")
    d.text(780, 690, "copie faite par le service agent", 14, 400, INK, "end")
    d.text(0, 806, "Lire les relations", 15, 600, INK)
    d.text(
        0,
        828,
        "Relations logiques, portées par des identifiants communs. Aucune clé étrangère n'est déclarée.",
        14.5,
        400,
        BODY,
        w=250,
    )
    d.text(
        0,
        910,
        "Seule contrainte entre dossier et ordre : orders.draft_id est unique. Un dossier a donc au plus un ordre.",
        14.5,
        400,
        BODY,
        w=250,
    )
    b = BODY[1:]
    for x, m, w, t in [
        (0, "one", 34, "un"),
        (90, "zone", 44, "zéro ou un"),
        (240, "zmany", 44, "zéro ou plusieurs"),
    ]:
        d.raw(
            f'<path d="M{x} 990 h{w}" stroke="{BODY}" stroke-width="1.5" marker-end="url(#{m}-{b})"/>'
        )
        d.text(x + w + 10, 995, t, 14)
    d.text(800, 995, "PK clé primaire, UQ unicité", 14, 400, BODY, "end")
    return d


def decision_center():
    d = Diagram("12_decision_center", 800, 880)
    # maquette filaire de la page, sans donnée
    d.raw(
        f'<rect x="0" y="0" width="800" height="330" rx="8" fill="#fff" stroke="{INK}" stroke-width="1.8"/><path d="M0 40 V8 q0 -8 8 -8 H792 q8 0 8 8 V40 z" fill="{INK}"/>'
        + "".join(f'<circle cx="{20 + i * 18}" cy="20" r="5" fill="#8A919C"/>' for i in range(3))
    )
    d.text(84, 26, "Décisions et historique", 16, 600, WHITE)
    d.text(784, 26, "schéma de la page, sans données", 14, 400, "#D1D5DB", "end")
    d.icon("p_filtre", 20, 58, 26)
    d.text(54, 78, "Filtres", 16, 600, INK)
    d.text(20, 104, "véhicule, statut, page de 1 à 100 dossiers", 14.5, 400, BODY, w=170)
    d.icon("p_fichier", 20, 210, 26)
    d.text(54, 230, "Export CSV", 16, 600, INK)
    d.text(20, 256, "page affichée seulement, préparée par le navigateur", 14.5, 400, BODY, w=170)
    d.raw(f'<path d="M206 40 V330 M520 40 V330 M520 186 H800" stroke="{LINE}" stroke-width="1.4"/>')
    d.icon("p_registre", 224, 58, 26)
    d.text(258, 78, "Registre", 16, 600, INK)
    for i, t in enumerate(
        ["véhicule et action", "priorité et score", "statut", "ordre", "approbateur", "créneau"]
    ):
        y = 96 + i * 36
        d.raw(
            f'<path d="M224 {y + 26} H502" stroke="{LINE}" stroke-width="1.2"/><rect x="392" y="{y + 7}" width="{[96, 60, 84, 72, 90, 66][i]}" height="9" fill="#E2E5E9"/>'
        )
        d.text(224, y + 16, t, 14.5)
    d.icon("p_ordre", 538, 58, 26)
    d.text(572, 78, "Fiche d'un dossier", 16, 600, INK)
    d.text(
        538,
        104,
        "score, seuil, facteurs, proposition, ordre, approbateur et date",
        14.5,
        400,
        BODY,
        w=246,
    )
    d.icon("p_calendrier", 538, 204, 26)
    d.text(572, 224, "Agenda de l'atelier", 16, 600, INK)
    d.text(
        538,
        250,
        "créneaux des dossiers en attente et des dossiers approuvés",
        14.5,
        400,
        BODY,
        w=246,
    )
    # accès
    d.link((200, 330), (200, 396), "GET /decision-center/decisions", "api", at=(200, 360))
    d.link((620, 330), (620, 396), "GET /decision-center/decisions/{key}", "api", at=(620, 360))
    d.box(
        "gate",
        0,
        396,
        800,
        62,
        "Jeton personnel d'un approbateur",
        "comparé par son empreinte ; sinon 403. Réponse jamais mise en cache (no-store).",
        "core",
        icon="p_jeton",
        isz=34,
        side=True,
        r=0,
    )
    # statut
    d.link((250, 458), (250, 494), kind="api")
    d.text(0, 516, "Statut calculé en SQL : le premier cas vrai l'emporte", 16, 600, INK)
    d.raw(f'<path d="M0 528 H500" stroke="{INK}" stroke-width="1.5"/>')
    for i, (a, b) in enumerate(
        [
            ("un ordre existe", "Approuvée"),
            ("rejeté, annulé ou expiré", "Rejetée, annulée, expirée"),
            ("action de surveillance", "Surveillance"),
            ("action de revue des données", "Revue des données"),
            ("sinon", "En attente"),
        ]
    ):
        y = 536 + i * 36
        num(d, 14, y + 16, i + 1, 12, TEAL, 14)
        d.text(38, y + 21, a, 14.5)
        d.text(500, y + 21, b, 14.5, 600, INK, "end")
        d.raw(f'<path d="M0 {y + 35} H500" stroke="{LINE}" stroke-width="1"/>')
    d.text(540, 516, "Ce que le registre apporte", 16, 600, INK)
    d.raw(f'<path d="M540 528 H800" stroke="{INK}" stroke-width="1.5"/>')
    for i, (ic, t) in enumerate(
        [
            ("p_loupe", "retrouver une décision sans son identifiant"),
            ("p_personne", "relier un ordre à son score et à son auteur"),
            ("p_historique", "voir aussi les refus et les expirations"),
        ]
    ):
        d.icon(ic, 540, 542 + i * 60, 28)
        d.text(580, 554 + i * 60, t, 14.5, 400, BODY, w=216)
    # sources
    d.box(
        "dra",
        60,
        780,
        240,
        92,
        "drafts",
        "contenu du dossier et état",
        "node",
        shape="cyl",
        mono=True,
    )
    d.box(
        "ord",
        400,
        780,
        240,
        92,
        "orders",
        "ordre, approbateur, date",
        "node",
        shape="cyl",
        mono=True,
    )
    d.link("dra.t", (180, 720), kind="plain")
    d.link("ord.t", (420, 720), kind="plain", via=[(520, 750), (420, 750)])
    d.link("dra.r", "ord.l", "LEFT JOIN", "once", head=None)
    d.icon("sqlite", 672, 790, 34)
    d.text(714, 804, "SQLite,\nouverte en\nlecture seule", 14.5)
    return d


ALL = [bpmn, cas, sequence, etats, erd, decision_center]
