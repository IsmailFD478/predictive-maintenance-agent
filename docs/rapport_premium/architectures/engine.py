"""Petit moteur de schémas : une description, trois sorties (.drawio éditable, .svg, .pdf).

Le moteur contrôle aussi chaque schéma : texte trop long, blocs superposés, connecteur qui
traverse un bloc, étiquette posée sur un bloc. Échelle : 1 px = 0,5 pt une fois imprimé.
"""

# ruff: noqa: E501
import re
from functools import cache
from html import escape
from pathlib import Path

from PIL import ImageFont

HERE = Path(__file__).resolve().parent
FONTS = HERE.parent / "fonts"
INK, BODY, NAVY, TEAL, RED = "#17212B", "#374151", "#041E42", "#0F766E", "#C8102E"
MIST, LINE, MID = "#F3F4F6", "#C9CDD3", "#6B7280"
SLATE = BODY
KINDS = {  # fond, contour, titre, texte
    "card": ("#FFFFFF", "#8A919C", INK, BODY),
    "grey": (MIST, LINE, INK, BODY),
    "core": (NAVY, NAVY, "#FFFFFF", "#E5E7EB"),
    "key": ("#FFFFFF", NAVY, INK, BODY),
    "ok": ("#EEF5F4", TEAL, INK, BODY),
    "okfill": (TEAL, TEAL, "#FFFFFF", "#E6F2F0"),
    "red": ("#FFFFFF", RED, INK, BODY),
    "node": ("#FFFFFF", INK, INK, BODY),
    "bare": ("none", "none", INK, BODY),
}
EDGES = {  # couleur, tirets, largeur
    "data": (BODY, "", 1.5),
    "api": (TEAL, "", 1.7),
    "once": (MID, "6 4", 1.4),
    "human": (INK, "", 2.0),
    "stop": (RED, "", 1.6),
    "plain": (MID, "", 1.4),
    "dep": (BODY, "6 4", 1.3),
}
FILES = {
    400: "IBMPlexSans-Regular.otf",
    500: "IBMPlexSans-Medium.otf",
    600: "IBMPlexSans-SemiBold.otf",
}
ITALIC = "IBMPlexSans-Italic.otf"
MONO = {400: "IBMPlexMono-Regular.otf", 600: "IBMPlexMono-SemiBold.otf"}


@cache
def font(size, weight, mono=False):
    return ImageFont.truetype(
        str(FONTS / (MONO[600 if weight >= 600 else 400] if mono else FILES[weight])),
        int(size * 10),
    )


def width(text, size, weight=400, mono=False):
    return font(size, weight, mono).getlength(text) / 10


def wrap(text, size, weight, limit, mono=False):
    out = []
    text = re.sub(r" ([;:?!»])", "\u00a0\\1", text).replace("« ", "«\u00a0")
    for para in text.split("\n"):
        line = ""
        for word in para.split(" "):
            trial = f"{line} {word}".strip()
            if line and width(trial, size, weight, mono) > limit:
                out.append(line)
                line = word
            else:
                line = trial
        out.append(line)
    return out


@cache
def icon_paths(name):
    svg = (HERE / "icons" / f"{name}.svg").read_text(encoding="utf-8")
    side = float(re.search(r'viewBox="0 0 ([\d.]+)', svg).group(1))
    return side, re.sub(r"<\?xml.*?\?>|</?svg.*?>", "", svg, flags=re.S)


class Diagram:
    def __init__(self, name, w, h):
        self.name, self.w, self.h = name, w, h
        self.nodes, self.back, self.front, self.links, self.labels = {}, [], [], [], []
        self.cells, self.problems, self.extra, self.allow = [], [], {}, []
        self.n = 1

    # --- primitives ---------------------------------------------------------------
    def _id(self, name=None):
        self.n += 1
        return name or f"c{self.n}"

    def cell(self, value, x, y, w, h, style, name=None):
        key = self._id(name)
        self.cells.append(
            f'<mxCell id="{key}" value="{escape(value, quote=True)}" style="{style}" vertex="1" parent="1">'
            f'<mxGeometry x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" as="geometry"/></mxCell>'
        )
        return key

    def _t(self, x, y, text, size, weight, color, anchor="middle", mono=False, italic=False):
        fam = "PlexMono" if mono else "Plex"
        extra = ' font-style="italic"' if italic else ""
        return f'<text x="{x:.1f}" y="{y:.1f}" font-family="{fam}" font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="{anchor}"{extra}>{escape(text)}</text>'

    def text(
        self,
        x,
        y,
        s,
        size=14.5,
        weight=400,
        color=SLATE,
        anchor="start",
        mono=False,
        italic=False,
        w=None,
    ):
        lines = wrap(s, size, weight, w, mono) if w else s.split("\n")
        for i, line in enumerate(lines):
            self.front.append(
                self._t(x, y + i * size * 1.28, line, size, weight, color, anchor, mono, italic)
            )
        tw = max(width(line, size, weight, mono) for line in lines)
        x0 = {"start": x, "middle": x - tw / 2, "end": x - tw}[anchor]
        if x0 < 0 or x0 + tw > self.w:
            self.problems.append(f"texte hors cadre : {s[:40]}")
        align = {"start": "left", "middle": "center", "end": "right"}[anchor]
        self.cell(
            "<br>".join(lines),
            x0,
            y - size,
            tw + 4,
            len(lines) * size * 1.28 + 4,
            f"text;html=1;align={align};verticalAlign=top;spacing=0;fontFamily={'IBM Plex Mono' if mono else 'IBM Plex Sans'};fontSize={size};fontColor={color};fontStyle={1 if weight >= 600 else 0};",
        )
        return (x0, y - size, tw, len(lines) * size * 1.28)

    def zone(
        self,
        x,
        y,
        w,
        h,
        title="",
        fill=MIST,
        stroke=LINE,
        dash=False,
        color=INK,
        icon=None,
        r=3,
        size=15,
        isz=24,
    ):
        d = ' stroke-dasharray="7 5"' if dash else ""
        self.back.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="1.3"{d}/>'
        )
        self.cell(
            "",
            x,
            y,
            w,
            h,
            f"rounded=1;arcSize=3;html=1;fillColor={fill};strokeColor={stroke};dashed={int(dash)};",
        )
        if title:
            dx = 12
            if icon:
                self.icon(icon, x + 12, y + 8, isz)
                dx = 20 + isz
            self.text(x + dx, y + (8 + isz / 2 + 5 if icon else 24), title, size, 600, color)

    def icon(self, name, x, y, size, color=None):
        side, body = icon_paths(name)
        if color:
            body = body.replace("#17212B", color)
        self.front.append(
            f'<g transform="translate({x:.1f} {y:.1f}) scale({size / side:.4f})">{body}</g>'
        )
        self.cell(
            "",
            x,
            y,
            size,
            size,
            f"shape=image;html=1;aspect=fixed;image={(HERE / 'icons' / name).name}.svg;",
        )

    def box(
        self,
        key,
        x,
        y,
        w,
        h,
        title,
        sub="",
        kind="card",
        icon=None,
        r=3,
        size=16,
        subsize=14.5,
        mono=False,
        shape="rect",
        stereo="",
        top=False,
        bw=1.2,
        isz=30,
        side=None,
    ):
        fill, stroke, tc, sc = KINDS[kind]
        self.nodes[key] = (x, y, w, h)
        if shape == "rect":
            self.back.append(
                f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{bw}"/>'
            )
            style = f"rounded={int(r > 0)};arcSize=8;"
        elif shape == "cyl":
            e = 9
            self.back.append(
                f'<path d="M{x} {y + e} a{w / 2} {e} 0 0 1 {w} 0 v{h - 2 * e} a{w / 2} {e} 0 0 1 {-w} 0 z" fill="{fill}" stroke="{stroke}" stroke-width="{bw}"/><path d="M{x} {y + e} a{w / 2} {e} 0 0 0 {w} 0" fill="none" stroke="{stroke}" stroke-width="{bw}"/>'
            )
            style = "shape=cylinder3;boundedLbl=1;size=9;"
        elif shape == "ellipse":
            self.back.append(
                f'<ellipse cx="{x + w / 2}" cy="{y + h / 2}" rx="{w / 2}" ry="{h / 2}" fill="{fill}" stroke="{stroke}" stroke-width="{bw}"/>'
            )
            style = "ellipse;"
        elif shape == "node3d":  # nœud de déploiement UML
            e = 10
            self.back.append(
                f'<path d="M{x} {y} l{e} {-e} h{w} l{-e} {e} z" fill="#FFFFFF" stroke="{stroke}" stroke-width="{bw}"/><path d="M{x + w} {y} l{e} {-e} v{h} l{-e} {e} z" fill="{stroke}" fill-opacity=".25" stroke="{stroke}" stroke-width="{bw}"/><rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="{bw}"/>'
            )
            style = "shape=cube;size=10;direction=south;"
        elif shape == "chev":
            e = 16
            self.back.append(
                f'<path d="M{x} {y} h{w - e} l{e} {h / 2} l{-e} {h / 2} h{-(w - e)} l{e} {-h / 2} z" fill="{fill}" stroke="{stroke}" stroke-width="{bw}"/>'
            )
            style = "shape=step;perimeter=stepPerimeter;size=16;fixedSize=1;"
        elif shape == "circle":  # événement BPMN ou pseudo-état UML
            self.back.append(
                f'<circle cx="{x + w / 2}" cy="{y + h / 2}" r="{w / 2}" fill="{fill}" stroke="{stroke}" stroke-width="{bw}"/>'
            )
            style = "ellipse;"
        elif shape == "diamond":
            self.back.append(
                f'<path d="M{x + w / 2} {y} L{x + w} {y + h / 2} L{x + w / 2} {y + h} L{x} {y + h / 2} z" fill="{fill}" stroke="{stroke}" stroke-width="{bw}"/>'
            )
            style = "rhombus;"
        isz = isz if icon else 0
        inner = (
            w
            - 18
            - (w * 0.18 if shape == "ellipse" else 0)
            - (26 if shape == "chev" else 0)
            - (w * 0.4 if shape == "diamond" else 0)
        )
        left = icon and (h < 84 if side is None else side)
        avail = inner - (isz + 8 if left else 0)
        tl = wrap(title, size, 600, avail, mono) if title else []
        sl = wrap(sub, subsize, 400, avail) if sub else []
        for line, s, wt, m in [(t, size, 600, mono) for t in tl] + [
            (t, subsize, 400, False) for t in sl
        ]:
            if width(line, s, wt, m) > avail + 1:
                self.problems.append(f"texte trop large dans {key} : {line}")
        th = (
            (15 if stereo else 0)
            + len(tl) * size * 1.22
            + (3 if tl and sl else 0)
            + len(sl) * subsize * 1.24
            + (isz + 5 if icon and not left else 0)
        )
        if th > h - 6 - (12 if shape == "cyl" else 0):
            self.problems.append(f"texte trop haut dans {key} : {th:.0f} > {h}")
        cy = y + (h - th) / 2 + (4 if shape == "cyl" else 0) if not top else y + 9
        cx = x + w / 2 + ((isz + 8) / 2 if left else 0) + (5 if shape == "chev" else 0)
        if icon and left:
            tw = max(
                [width(t, size, 600, mono) for t in tl] + [width(t, subsize) for t in sl] or [0]
            )
            white = "#FFFFFF" if fill in (NAVY, TEAL) else None
            self.icon(
                icon,
                cx - tw / 2 - isz - 8,
                y + h / 2 - isz / 2 + (4 if shape == "cyl" else 0),
                isz,
                white,
            )
        elif icon:
            self.icon(
                icon, x + w / 2 - isz / 2, cy, isz, "#FFFFFF" if fill in (NAVY, TEAL) else None
            )
            cy += isz + 5
        if stereo:
            self.front.append(self._t(cx, cy + 11, f"«{stereo}»", 13, 400, sc))
            cy += 15
        for t in tl:
            self.front.append(self._t(cx, cy + size * 0.95, t, size, 600, tc, mono=mono))
            cy += size * 1.22
        cy += 3 if tl and sl else 0
        for t in sl:
            self.front.append(self._t(cx, cy + subsize * 0.95, t, subsize, 400, sc))
            cy += subsize * 1.24
        st = f"«{stereo}»<br>" if stereo else ""
        value = (
            st
            + "<br>".join(f"<b>{escape(t)}</b>" for t in tl)
            + (
                "<br>"
                + "<br>".join(
                    f'<font color="{sc}" style="font-size:{subsize}px">{escape(t)}</font>'
                    for t in sl
                )
                if sl
                else ""
            )
        )
        self.cell(
            value,
            x,
            y,
            w,
            h,
            f"{style}whiteSpace=wrap;html=1;fillColor={fill};strokeColor={stroke};fontColor={tc};fontFamily=IBM Plex Sans;fontSize={size};",
            key,
        )
        return key

    def anchor(self, ref):
        """'id.r' ou 'id.r:0.3' (côté l, r, t, b et fraction) ou couple de coordonnées."""
        if not isinstance(ref, str):
            return ref, None, None
        key, side = ref.split(".", 1)
        side, _, f = side.partition(":")
        f = float(f or 0.5)
        x, y, w, h = self.nodes[key]
        p = {
            "l": (x, y + h * f),
            "r": (x + w, y + h * f),
            "t": (x + w * f, y),
            "b": (x + w * f, y + h),
        }[side]
        return p, side, key

    def link(
        self,
        a,
        b,
        label="",
        kind="data",
        via=None,
        at=None,
        head="full",
        tail=None,
        dash=None,
        lw=None,
        bg="#FFFFFF",
        size=14,
        color=None,
        lab_w=None,
        cross=(),
    ):
        (p, sa, ka), (q, sb, kb) = self.anchor(a), self.anchor(b)
        col, pattern, lwd = EDGES[kind]
        col, lwd = color or col, lw or lwd
        pattern = pattern if dash is None else dash
        if via is None:
            via = []
            if abs(p[0] - q[0]) > 0.6 and abs(p[1] - q[1]) > 0.6:
                ha, hb = sa in ("l", "r", None), sb in ("l", "r", None)
                if ha and hb:
                    m = (p[0] + q[0]) / 2
                    via = [(m, p[1]), (m, q[1])]
                elif not ha and not hb:
                    m = (p[1] + q[1]) / 2
                    via = [(p[0], m), (q[0], m)]
                else:
                    via = [(q[0], p[1])] if ha else [(p[0], q[1])]
        pts = [p, *via, q]
        d = f"M{p[0]:.1f} {p[1]:.1f}"
        for i in range(1, len(pts) - 1):
            a0, b0, c0 = pts[i - 1], pts[i], pts[i + 1]
            la = max(abs(a0[0] - b0[0]) + abs(a0[1] - b0[1]), 0.01)
            lc = max(abs(c0[0] - b0[0]) + abs(c0[1] - b0[1]), 0.01)
            r = min(6, la / 2, lc / 2)
            u = (b0[0] + (a0[0] - b0[0]) * r / la, b0[1] + (a0[1] - b0[1]) * r / la)
            v = (b0[0] + (c0[0] - b0[0]) * r / lc, b0[1] + (c0[1] - b0[1]) * r / lc)
            d += f" L{u[0]:.1f} {u[1]:.1f} Q{b0[0]:.1f} {b0[1]:.1f} {v[0]:.1f} {v[1]:.1f}"
        d += f" L{q[0]:.1f} {q[1]:.1f}"
        da = f' stroke-dasharray="{pattern}"' if pattern else ""
        m = f' marker-end="url(#{head}-{col[1:]})"' if head else ""
        m += f' marker-start="url(#{tail}-{col[1:]})"' if tail else ""
        self.links.append(
            (
                pts,
                ka,
                kb,
                f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{lwd}"{da}{m}/>',
                set(cross),
            )
        )
        heads = {
            "full": "block;endFill=1",
            "open": "open;endFill=0",
            None: "none",
            "many": "ERmany;endFill=0",
            "one": "ERone;endFill=0",
            "zmany": "ERzeroToMany;endFill=0",
            "zone": "ERzeroToOne;endFill=0",
        }
        frac = ""
        for (px, py), k, n in ((p, ka, "exit"), (q, kb, "entry")):
            if k:
                x, y, w, h = self.nodes[k]
                frac += f"{n}X={(px - x) / w:.3f};{n}Y={(py - y) / h:.3f};{n}Dx=0;{n}Dy=0;"
        src = f' source="{ka}"' if ka else ""
        dst = f' target="{kb}"' if kb else ""
        arr = "".join(f'<mxPoint x="{x:g}" y="{y:g}"/>' for x, y in via)
        ends = (
            ""
            if ka and kb
            else "".join(
                f'<mxPoint x="{x:g}" y="{y:g}" as="{n}"/>'
                for (x, y), k, n in ((p, ka, "sourcePoint"), (q, kb, "targetPoint"))
                if not k
            )
        )
        self.cells.append(
            f'<mxCell id="{self._id()}" value="{escape(label.replace(chr(10), "<br>"), quote=True)}" style="edgeStyle=none;rounded=1;html=1;strokeColor={col};strokeWidth={lwd};dashed={int(bool(pattern))};endArrow={heads[head]};startArrow={heads.get(tail, "none")};{frac}fontFamily=IBM Plex Sans;fontSize={size};fontColor={SLATE};labelBackgroundColor=#FFFFFF;" edge="1" parent="1"{src}{dst}>'
            f'<mxGeometry relative="1" as="geometry">{ends}<Array as="points">{arr}</Array></mxGeometry></mxCell>'
        )
        if label:
            if at is None:
                seg = max(
                    zip(pts, pts[1:], strict=False),
                    key=lambda s: abs(s[0][0] - s[1][0]) * 1.4 + abs(s[0][1] - s[1][1]),
                )
                at = ((seg[0][0] + seg[1][0]) / 2, (seg[0][1] + seg[1][1]) / 2)
            lines = wrap(label, size, 400, lab_w) if lab_w else label.split("\n")
            tw = max(width(line, size) for line in lines) + 8
            hh = len(lines) * size * 1.2 + 3
            x0, y0 = at[0] - tw / 2, at[1] - hh / 2
            self.labels.append((x0, y0, tw, hh, label, (ka, kb)))
            self.front.append(
                f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{tw:.1f}" height="{hh:.1f}" rx="3" fill="{bg}"/>'
            )
            for i, line in enumerate(lines):
                self.front.append(
                    self._t(at[0], y0 + size * 1.02 + i * size * 1.2, line, size, 400, INK)
                )

    def raw(self, svg):
        self.back.append(svg)

    # --- formes spécialisées --------------------------------------------------------
    def actor(self, key, x, y, title, w=110):
        """Acteur UML ; (x, y) = haut de la tête."""
        s = INK
        self.back.append(
            f'<g fill="none" stroke="{s}" stroke-width="2"><circle cx="{x}" cy="{y + 11}" r="10" fill="#fff"/><path d="M{x} {y + 21} v26 M{x - 18} {y + 31} h36 M{x} {y + 47} l-15 22 M{x} {y + 47} l15 22"/></g>'
        )
        lines = title.split("\n")
        for i, line in enumerate(lines):
            self.front.append(self._t(x, y + 88 + i * 17, line, 15, 600, INK))
        self.nodes[key] = (x - 24, y, 48, 72)
        self.cell(
            title.replace("\n", "<br>"),
            x - 18,
            y,
            36,
            70,
            f"shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top;html=1;strokeColor={s};fontFamily=IBM Plex Sans;fontSize=14;fontStyle=1;",
            key,
        )

    def table(self, key, x, y, w, name, rows, color=INK, note="", rh=21):
        """Entité ERD : rows = (clé, colonne, type)."""
        h = 29 + rh * len(rows) + (22 if note else 0) + 5
        self.nodes[key] = (x, y, w, h)
        self.back.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4" fill="#fff" stroke="{color}" stroke-width="1.4"/><path d="M{x} {y + 27} v-23 q0 -4 4 -4 h{w - 8} q4 0 4 4 v23 z" fill="{color}"/>'
        )
        self.front.append(self._t(x + w / 2, y + 19, name, 14.5, 400, "#FFFFFF", mono=True))
        for i, (k, col, typ) in enumerate(rows):
            yy = y + 29 + rh * i + 15
            if k:
                self.front.append(self._t(x + 8, yy, k, 12.5, 600, RED if k == "PK" else TEAL))
            self.front.append(self._t(x + 38, yy, col, 13.5, 400, INK, "start", True))
            self.front.append(self._t(x + w - 8, yy, typ, 13, 400, SLATE, "end"))
            if 38 + width(col, 13.5, 400, True) + width(typ, 13) + 12 > w:
                self.problems.append(f"ligne trop large dans {key} : {col}")
        # les libellés PK / UQ sont ancrés à gauche
        self.front = [
            f.replace(f'x="{x + 8:.1f}"', f'x="{x + 8:.1f}" style="text-anchor:start"')
            if (">PK<" in f or ">UQ<" in f) and "style=" not in f
            else f
            for f in self.front
        ]
        if note:
            self.front.append(
                self._t(x + 8, y + h - 10, note, 13, 400, SLATE, "start", italic=True)
            )
            if width(note, 13) > w - 12:
                self.problems.append(f"note trop large dans {key}")
        body = "".join(
            f"<tr><td>{k}</td><td>{c}</td><td align=right>{t}</td></tr>" for k, c, t in rows
        )
        self.cell(
            f"<b>{name}</b><hr><table width=100%>{body}</table>{note}",
            x,
            y,
            w,
            h,
            f"verticalAlign=top;align=left;overflow=fill;html=1;whiteSpace=wrap;strokeColor={color};fillColor=#FFFFFF;fontFamily=IBM Plex Sans;fontSize=13;",
            key,
        )

    # --- contrôles et sorties -----------------------------------------------------------
    def check(self):
        items = list(self.nodes.items())
        for i, (a, (x, y, w, h)) in enumerate(items):
            if x < 0 or y < 0 or x + w > self.w or y + h > self.h:
                self.problems.append(f"{a} hors cadre")
            for b, (u, v, s, t) in items[i + 1 :]:
                if (
                    {a, b} not in self.allow
                    and x < u + s - 1
                    and u < x + w - 1
                    and y < v + t - 1
                    and v < y + h - 1
                ):
                    self.problems.append(f"blocs superposés : {a} / {b}")
        for pts, ka, kb, _, cross in self.links:
            for (x1, y1), (x2, y2) in zip(pts, pts[1:], strict=False):
                for k, (x, y, w, h) in items:
                    if k in cross or {ka, k} in self.allow or {kb, k} in self.allow:
                        continue
                    m = 3 if k not in (ka, kb) else -3
                    steps = int(max(abs(x2 - x1), abs(y2 - y1)) / 4) + 1
                    if any(
                        x - m < x1 + (x2 - x1) * s / steps < x + w + m
                        and y - m < y1 + (y2 - y1) * s / steps < y + h + m
                        for s in range(1, steps)
                    ):
                        self.problems.append(f"lien {ka}->{kb} traverse {k}")
                        break
        for i, (x, y, w, h, s, own) in enumerate(self.labels):
            if x < 0 or y < 0 or x + w > self.w or y + h > self.h:
                self.problems.append(f"étiquette hors cadre : {s}")
            for k, (u, v, a, b) in items:
                if x < u + a and u < x + w and y < v + b and v < y + h:
                    self.problems.append(f"étiquette « {s} » sur {k}")
            for u, v, a, b, t, _ in self.labels[i + 1 :]:
                if x < u + a and u < x + w and y < v + b and v < y + h:
                    self.problems.append(f"étiquettes superposées : {s} / {t}")
            for pts, ka, kb, _, _ in self.links:
                if (ka, kb) == own:
                    continue
                for (x1, y1), (x2, y2) in zip(pts, pts[1:], strict=False):
                    steps = int(max(abs(x2 - x1), abs(y2 - y1)) / 4) + 1
                    if any(
                        x < x1 + (x2 - x1) * q / steps < x + w
                        and y < y1 + (y2 - y1) * q / steps < y + h
                        for q in range(steps + 1)
                    ):
                        self.problems.append(f"étiquette « {s} » coupe {ka}->{kb}")
                        break
        return sorted(set(self.problems))

    def svg(self):
        colors = sorted({c for c, _, _ in EDGES.values()} | {INK, NAVY, TEAL, RED, BODY, MID})
        marks = ""
        for c in colors:
            k = c[1:]
            m = 'markerUnits="userSpaceOnUse" orient="auto-start-reverse"'
            marks += f'<marker id="full-{k}" viewBox="0 0 10 10" refX="9.4" refY="5" markerWidth="10.5" markerHeight="10.5" {m}><path d="M0 .8 L10 5 L0 9.2 z" fill="{c}"/></marker>'
            marks += f'<marker id="open-{k}" viewBox="0 0 10 10" refX="9.4" refY="5" markerWidth="12" markerHeight="12" {m}><path d="M1 1 L9.4 5 L1 9" fill="none" stroke="{c}" stroke-width="1.5"/></marker>'
            marks += f'<marker id="many-{k}" viewBox="0 0 14 14" refX="13" refY="7" markerWidth="14" markerHeight="14" {m}><path d="M1 7 L13 1 M1 7 L13 13 M1 7 H13" fill="none" stroke="{c}" stroke-width="1.4"/></marker>'
            marks += f'<marker id="zmany-{k}" viewBox="0 0 24 14" refX="23" refY="7" markerWidth="24" markerHeight="14" {m}><path d="M11 7 L23 1 M11 7 L23 13 M11 7 H23" fill="none" stroke="{c}" stroke-width="1.4"/><circle cx="6.5" cy="7" r="4" fill="#fff" stroke="{c}" stroke-width="1.4"/></marker>'
            marks += f'<marker id="one-{k}" viewBox="0 0 14 14" refX="13" refY="7" markerWidth="14" markerHeight="14" {m}><path d="M5 2 V12 M9 2 V12 M0 7 H13" fill="none" stroke="{c}" stroke-width="1.4"/></marker>'
            marks += f'<marker id="zone-{k}" viewBox="0 0 24 14" refX="23" refY="7" markerWidth="24" markerHeight="14" {m}><path d="M16 2 V12 M11 7 H23" fill="none" stroke="{c}" stroke-width="1.4"/><circle cx="6.5" cy="7" r="4" fill="#fff" stroke="{c}" stroke-width="1.4"/></marker>'
        body = (
            "\n".join(self.back)
            + "\n"
            + "\n".join(x[3] for x in self.links)
            + "\n"
            + "\n".join(self.front)
        )
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="-1.5 -1.5 {self.w + 3} {self.h + 3}"><defs>{marks}</defs><rect x="-2" y="-2" width="{self.w + 4}" height="{self.h + 4}" fill="#fff"/>{body}</svg>'

    def drawio(self):
        import base64

        cells = "".join(self.cells)
        for f in (HERE / "icons").glob("*.svg"):
            data = base64.b64encode(f.read_bytes()).decode()
            cells = cells.replace(f"image={f.name};", f"image=data:image/svg+xml,{data};")
        return (
            f'<mxfile host="local"><diagram id="{self.name}" name="{self.name}"><mxGraphModel dx="1200" dy="800" grid="1" gridSize="10" page="1" pageWidth="{self.w}" pageHeight="{self.h}" background="#FFFFFF"><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
            f"{cells}</root></mxGraphModel></diagram></mxfile>"
        )


def truetype():
    """IBM Plex en TrueType : Edge incorpore les OpenType CFF en Type 3, mal rendus par les lecteurs."""
    import tempfile

    from fontTools.pens.cu2quPen import Cu2QuPen
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.ttLib import TTFont, newTable

    folder = Path(tempfile.gettempdir()) / "scania-plex-ttf2"
    folder.mkdir(exist_ok=True)
    for f in (*FILES.values(), *MONO.values(), ITALIC):
        target = (folder / f).with_suffix(".ttf")
        if target.exists():
            continue
        font_ = TTFont(FONTS / f)
        order, source, glyphs = font_.getGlyphOrder(), font_.getGlyphSet(), {}
        for name in order:
            pen = TTGlyphPen(source)
            source[name].draw(Cu2QuPen(pen, 1.0, reverse_direction=True))
            glyphs[name] = pen.glyph()
        font_["loca"] = newTable("loca")
        font_["glyf"] = glyf = newTable("glyf")
        glyf.glyphOrder, glyf.glyphs = order, glyphs
        for (
            g
        ) in glyphs.values():  # xMin requis : sinon l'approche gauche de chaque lettre est perdue
            g.recalcBounds(glyf)
        font_["hmtx"].metrics = {
            n: (a, getattr(glyphs[n], "xMin", 0) or 0)
            for n, (a, _) in font_["hmtx"].metrics.items()
        }
        m = font_["maxp"]
        m.tableVersion, m.maxZones, m.maxTwilightPoints, m.maxStorage = 0x00010000, 1, 0, 0
        m.maxFunctionDefs = m.maxInstructionDefs = m.maxStackElements = m.maxSizeOfInstructions = 0
        m.maxComponentElements = max(
            (len(g.components) if hasattr(g, "components") else 0) for g in glyphs.values()
        )
        for t in ("CFF ", "VORG"):
            if t in font_:
                del font_[t]
        font_["post"].formatType = 2.0
        font_["post"].extraNames, font_["post"].mapping, font_["post"].glyphOrder = [], {}, order
        font_.sfntVersion = "\000\001\000\000"
        font_.save(target)
    return folder


def render(diagrams, out):
    """Écrit .svg et .drawio, puis imprime les .pdf vectoriels avec le navigateur Edge local."""
    from playwright.sync_api import sync_playwright

    out.mkdir(exist_ok=True)
    ttf = truetype()
    rules = [("Plex", w, "normal", f) for w, f in FILES.items()] + [("Plex", 400, "italic", ITALIC)]
    rules += [("PlexMono", w, "normal", f) for w, f in MONO.items()]
    faces = "".join(
        f"@font-face{{font-family:{n};font-weight:{w};font-style:{st};src:url('{(ttf / f).with_suffix('.ttf').as_uri()}')}}"
        for n, w, st, f in rules
    )
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page()
        for d in diagrams:
            svg = d.svg()
            (out / f"{d.name}.svg").write_text(svg, encoding="utf-8")
            (out / f"{d.name}.drawio").write_text(d.drawio(), encoding="utf-8")
            for ext, body in d.extra.items():
                (out / f"{d.name}{ext}").write_text(body, encoding="utf-8")
            tmp = out / f"_{d.name}.html"
            tmp.write_text(
                f"<!doctype html><meta charset=utf-8><style>{faces}@page{{size:{d.w}px {d.h}px;margin:0}}html,body{{margin:0;padding:0}}svg{{display:block}}</style>{svg}",
                encoding="utf-8",
            )
            page.goto(tmp.as_uri())
            page.evaluate("document.fonts.ready.then(()=>1)")
            page.pdf(
                path=str(out / f"{d.name}.pdf"),
                width=f"{d.w}px",
                height=f"{d.h}px",
                print_background=True,
                page_ranges="1",
            )
            tmp.unlink()
        browser.close()
