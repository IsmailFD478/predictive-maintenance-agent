"""Génère les figures scientifiques à partir des seuls JSON gelés du dépôt.

Aucun modèle n'est chargé, aucune évaluation n'est relancée. Usage : python build_charts.py
"""

# ruff: noqa: E501, E731
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPORTS = HERE.parents[2] / "reports"


def load(name):
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


summary = load("scania-consolidated-summary.json")
analysis = load("scania-finalization-analysis.json")
final = load("scania-final-evaluation.json")["metrics"]
conf = {c: summary["per_config"][c] for c in ("LR", "C1", "R")}


def fr(value, digits=3):
    return f"{value:.{digits}f}".replace(".", "{,}")


def coords(points):
    return " ".join(f"({x},{y})" for x, y in points)


figs = {}

# 1. Matrice de confusion (évaluation unique) ---------------------------------------
t = final["threshold"]
tp = sum(round(t["recall_by_window"][w] * n) for w, n in t["positives_by_window"].items())
fp, fn = t["alerts"] - tp, final["positives"] - tp
tn = final["vehicles"] - final["positives"] - fp
assert (tp, fp, fn, tn) == (44, 359, 64, 3243)
sp = lambda n: f"{n:,}".replace(",", "\\,")  # noqa: E731
figs["confusion"] = rf"""\begin{{tikzpicture}}
\tikzset{{c/.style={{minimum width=3.5cm,minimum height=1.6cm,align=center,inner sep=2pt}}}}
\node[c,fill=serA,text=white] at (0,0) {{{{\large\bfseries {tp}}}\\[1pt]vrais positifs}};
\node[c,fill=ctx!22,text=navy] at (3.6,0) {{{{\large\bfseries {fn}}}\\[1pt]faux négatifs}};
\node[c,fill=ctx!22,text=navy] at (0,-1.7) {{{{\large\bfseries {fp}}}\\[1pt]faux positifs}};
\node[c,fill=serA,text=white] at (3.6,-1.7) {{{{\large\bfseries {sp(tn)}}}\\[1pt]vrais négatifs}};
\node[val] at (0,1.12) {{alerte}};\node[val] at (3.6,1.12) {{pas d'alerte}};
\node[val,align=right,anchor=east] at (-1.95,0) {{réparation\\sous 48 pas\\({final["positives"]})}};
\node[val,align=right,anchor=east] at (-1.95,-1.7) {{pas de réparation\\sous 48 pas\\({sp(final["vehicles"] - final["positives"])})}};
\end{{tikzpicture}}"""

# 2. Comparaison des modèles, pli par pli --------------------------------------------
names = {"LR": "Régression logistique", "C1": "C1 (retenu)", "R": "Variante régularisée"}
body = ""
for y, c in zip((3, 2, 1), ("LR", "C1", "R"), strict=True):
    folds = [(f["ap"], y) for f in conf[c]["by_fold"].values()]
    color = "serA" if c == "C1" else "ctx"
    body += rf"\addplot[only marks,mark=*,mark size=2pt,draw=white,fill={color}!55] coordinates {{{coords(folds)}}};"
    body += rf"\addplot[only marks,mark=|,mark size=6.5pt,line width=1.8pt,draw={color}] coordinates {{({conf[c]['ap']},{y})}};"
    body += rf"\node[val,anchor=west] at (axis cs:0.172,{y}) {{\textbf{{{fr(conf[c]['ap'])}}}}};"
figs[
    "modeles"
] = rf"""\begin{{tikzpicture}}\begin{{axis}}[width=12.2cm,height=4.3cm,xmin=0,xmax=0.185,ymin=0.4,ymax=3.6,
ytick={{1,2,3}},yticklabels={{{names["R"]},{names["C1"]},{names["LR"]}}},xlabel={{précision moyenne (AP), données de développement}},
ymajorgrids=false,xmajorgrids,xtick={{0,0.05,0.10,0.15}},scaled x ticks=false,xticklabel style={{/pgf/number format/fixed,/pgf/number format/precision=2}},clip=false]
\draw[ctx,dashed] (axis cs:{summary["evaluation"]["rate"]},0.4)--(axis cs:{summary["evaluation"]["rate"]},3.6) node[val,text=slate,anchor=south] {{taux de base}};
{body}\end{{axis}}\end{{tikzpicture}}"""

# 3. Score moyen et fréquence observée par décile -------------------------------------
dev = [(d["mean_score"], d["observed_rate"]) for d in analysis["calibration"]["C1"]["deciles"]]
hold = final["reliability_descriptive"]["deciles"]
key = "observed_rate" if "observed_rate" in hold[0] else "positive_rate"
hold = [(d["mean_score"], d[key]) for d in hold]
figs[
    "fiabilite"
] = rf"""\begin{{tikzpicture}}\begin{{axis}}[width=11.5cm,height=6cm,xmin=0,xmax=0.85,ymin=0,ymax=0.85,
xlabel={{score moyen du décile}},ylabel={{fréquence de réparation observée}},legend pos=north west,legend cell align=left,xmajorgrids]
\addplot[ctx,dashed,forget plot] coordinates {{(0,0) (0.85,0.85)}};
\node[val,text=slate,rotate=27,anchor=south] at (axis cs:0.52,0.52) {{score égal à une probabilité}};
\addplot[serA,line width=1.2pt,mark=*,mark size=2.2pt,mark options={{draw=white}}] coordinates {{{coords(dev)}}};\addlegendentry{{développement (19 839 véhicules)}}
\addplot[serB,line width=1.2pt,mark=square*,mark size=2pt,mark options={{draw=white}}] coordinates {{{coords(hold)}}};\addlegendentry{{évaluation unique (3 710 véhicules)}}
\node[val,anchor=south west] at (axis cs:0.70,0.125) {{{fr(dev[-1][1])}}};
\end{{axis}}\end{{tikzpicture}}"""

# 4. Rappel par fenêtre temporelle ----------------------------------------------------
lab = {"1": "48 à 24 pas", "2": "24 à 12 pas", "3": "12 à 6 pas", "4": "6 à 0 pas"}
rec, pos = t["recall_by_window"], t["positives_by_window"]
ks = sorted(rec, key=lambda k: "".join(ch for ch in k if ch.isdigit()))
pts = [(i + 1, rec[k]) for i, k in enumerate(ks)]
figs[
    "fenetres"
] = rf"""\begin{{tikzpicture}}\begin{{axis}}[width=11.5cm,height=5.6cm,ybar,bar width=1.1cm,ymin=0,ymax=0.7,xmin=0.4,xmax=4.6,
xtick={{1,2,3,4}},xticklabels={{{",".join(lab[str(i)] for i in range(1, 5))}}},ylabel={{part signalée}},xlabel={{distance entre le relevé noté et la réparation}}]
\addplot[fill=serA,draw=none] coordinates {{{coords(pts)}}};
{"".join(rf"\node[val,anchor=south] at (axis cs:{x},{v}) {{{round(v * pos[k])} sur {pos[k]}}};" for (x, v), k in zip(pts, ks, strict=True))}
\end{{axis}}\end{{tikzpicture}}"""

# 5. Points d'opération précision / rappel hors pli ------------------------------------
op = {c: [(b["recall"], b["precision"]) for b in analysis["budgets"][c]] for c in ("LR", "C1")}
shares = [b["alert_share"] for b in analysis["budgets"]["C1"]]
marks = "".join(
    rf"\node[val,anchor=south west] at (axis cs:{r},{p}) {{{str(round(s * 100, 1)).rstrip('0').rstrip('.').replace('.', ',')}\,\%}};"
    for s, (r, p) in zip(shares, op["C1"], strict=True)
)
figs[
    "operation"
] = rf"""\begin{{tikzpicture}}\begin{{axis}}[width=11.5cm,height=5.8cm,xmin=0,xmax=0.89,ymin=0,ymax=0.31,
xlabel={{rappel}},ylabel={{précision}},legend pos=north east,legend cell align=left,xmajorgrids,yticklabel style={{/pgf/number format/fixed}},scaled y ticks=false]
\addplot[serA,line width=0.8pt,densely dotted,mark=*,mark size=2.4pt,mark options={{solid,draw=white}}] coordinates {{{coords(op["C1"])}}};\addlegendentry{{C1}}
\addplot[ctx,line width=0.8pt,densely dotted,mark=square*,mark size=2pt,mark options={{solid,draw=white}}] coordinates {{{coords(op["LR"])}}};\addlegendentry{{régression logistique}}
{marks}\end{{axis}}\end{{tikzpicture}}"""

# 6. Score médian selon la distance à la réparation -------------------------------------
prof = analysis["distance_profile"]
rows = [(p["group"], p["median_score"], p["vehicles"]) for p in prof]
labels = [
    "0 à 6",
    "6 à 12",
    "12 à 24",
    "24 à 48",
    "48 à 96",
    "96 à 192",
    "plus de 192",
    "sans réparation",
]
assert len(rows) == 8, rows
pts6 = [(i + 1, r[1]) for i, r in enumerate(rows)]
figs[
    "distance"
] = rf"""\begin{{tikzpicture}}\begin{{axis}}[width=14cm,height=5.4cm,ybar,bar width=0.95cm,bar shift=0pt,ymin=0,ymax=0.88,xmin=0.4,xmax=8.6,
xtick={{1,...,8}},xticklabels={{{",".join(labels)}}},xticklabel style={{align=center,text width=1.45cm}},ylabel={{score C1 médian}},xlabel={{distance à la réparation, en pas anonymisés}}]
\addplot[fill=serA,draw=none] coordinates {{{coords(pts6[:4])}}};\addplot[fill=ctx,draw=none] coordinates {{{coords(pts6[4:])}}};
\draw[slate,dashed] (axis cs:0.4,0.657)--(axis cs:8.6,0.657) node[val,text=slate,anchor=south east] {{seuil 0,657}};
{"".join(rf"\node[val,anchor=south] at (axis cs:{x},{v}) {{{fr(v, 2)}}};" if x > 4 else rf"\node[val,text=white,anchor=north,yshift=-5pt] at (axis cs:{x},{v}) {{{fr(v, 2)}}};" for x, v in pts6)}
\end{{axis}}\end{{tikzpicture}}"""

# 7. RUL : valeurs publiées dans docs/SCANIA_RUL_RESULTATS.md --------------------------------
km, cox = (
    [(48, 0.00000014), (96, 0.005563), (192, 0.047984)],
    [(48, 0.00001063), (96, 0.006067), (192, 0.047903)],
)
bars = lambda s, o: coords([(i + 1, v) for i, (_, v) in enumerate(s)])  # noqa: E731
figs[
    "rul"
] = rf"""\begin{{tikzpicture}}\begin{{axis}}[width=11.5cm,height=5cm,ybar=2pt,bar width=0.85cm,ymin=0,ymax=0.06,xmin=0.4,xmax=3.6,
xtick={{1,2,3}},xticklabels={{48 pas,96 pas,192 pas}},ylabel={{score de Brier (plus bas = mieux)}},legend pos=north west,legend cell align=left,scaled y ticks=false,yticklabel style={{/pgf/number format/fixed,/pgf/number format/precision=2}},area legend]
\addplot[fill=ctx,draw=none] coordinates {{{bars(km, 0)}}};\addlegendentry{{Kaplan--Meier (référence)}}
\addplot[fill=serA,draw=none] coordinates {{{bars(cox, 0)}}};\addlegendentry{{Cox}}
\node[val,anchor=south] at (axis cs:1,0.0008) {{proches de 0}};
\node[val,anchor=south] at (axis cs:1.83,0.0062) {{0,0056}};\node[val,anchor=south] at (axis cs:2.2,0.0062) {{0,0061}};
\node[val,anchor=south] at (axis cs:2.82,0.048) {{0,0480}};\node[val,anchor=south] at (axis cs:3.2,0.048) {{0,0479}};
\end{{axis}}\end{{tikzpicture}}"""

# 8. Latence de bout en bout : 46 relevés, recette Windows du 17 décembre ------------------
win = load("scania-windows-validation.json")
lat = [(i + 1, ms / 1000, a) for i, ms, a in win["observations_ms"]]
med, p95 = win["all"]["median_ms"] / 1000, win["all"]["p95_ms"] / 1000
figs[
    "latence"
] = rf"""\begin{{tikzpicture}}\begin{{axis}}[width=13.6cm,height=5.4cm,ymin=0,ymax=14.5,xmin=0,xmax=56,xtick={{1,10,20,30,40,46}},
xlabel={{ordre de publication du relevé}},ylabel={{délai jusqu'au score (s)}},legend style={{at={{(0.5,1.03)}},anchor=south,legend columns=2,column sep=6pt}}]
\addplot[only marks,mark=*,mark size=2pt,mark options={{draw=white,fill=serA}}] coordinates {{{coords([(i, round(s, 2)) for i, s, a in lat if not a])}}};\addlegendentry{{relevé sous le seuil}}
\addplot[only marks,mark=square*,mark size=2.2pt,mark options={{draw=white,fill=accent}}] coordinates {{{coords([(i, round(s, 2)) for i, s, a in lat if a])}}};\addlegendentry{{relevé en alerte}}
\draw[navy,line width=0.8pt] (axis cs:0,{med})--(axis cs:47,{med}) node[val,anchor=west] {{médiane {fr(med, 1)}}};
\draw[slate,dashed] (axis cs:0,{p95})--(axis cs:47,{p95}) node[val,text=slate,anchor=west] {{p95 {fr(p95, 1)}}};
\end{{axis}}\end{{tikzpicture}}"""

# 9. Facteurs SHAP de deux véhicules de démonstration ---------------------------------------
demo = json.loads((HERE / "shap_demo.json").read_text(encoding="utf-8"))["vehicules"]
KIND = {"last": "dernière valeur", "mean5": "moyenne sur 5", "slope5": "pente sur 5"}


def factor(name):
    sensor, _, kind = name.partition("__")
    return "âge du véhicule" if name == "age" else sensor.replace("_", r"\_") + ", " + KIND[kind]


panels = ""
for k, v in enumerate(("29151", "2745")):
    f = demo[v]["factors"]
    pts = [(round(x["contribution"], 3), 5 - i) for i, x in enumerate(f)]
    ticks = ",".join("{" + factor(x["feature"]) + "}" for x in reversed(f))
    nodes = "".join(rf"\node[val,anchor=west] at (axis cs:{x},{y}) {{{fr(x, 2)}}};" for x, y in pts)
    panels += rf"""\begin{{axis}}[at={{({k * 7.9}cm,0)}},anchor=south west,width=5.4cm,height=5cm,xbar,bar width=0.34cm,xmin=0,xmax=0.85,ymin=0.4,ymax=5.6,
ytick={{1,2,3,4,5}},yticklabels={{{ticks}}},ymajorgrids=false,xmajorgrids,xtick={{0,0.4,0.8}},title={{Véhicule {v}, score {fr(demo[v]["risk_score"])}}},xlabel={{contribution au score brut (log-odds)}}]
\addplot[fill=serA,draw=none] coordinates {{{coords(pts)}}};{nodes}\end{{axis}}"""
figs["shap"] = rf"\begin{{tikzpicture}}{panels}\end{{tikzpicture}}"

# 10. Valeurs manquantes par famille de capteurs ----------------------------------------------
qual = load("scania-windows-quality.json")
cells = {}
for col, n in qual["missing_by_column"].items():
    fam = col.split("_")[0]
    a, b = cells.get(fam, (0, 0))
    cells[fam] = (a + n, b + 1)
rates = sorted(
    ((100 * a / (b * qual["readouts"]), f, b) for f, (a, b) in cells.items()), reverse=True
)
assert len(rates) == 14
pts = [(i + 1, round(r, 4)) for i, (r, _, _) in enumerate(rates)]
hist, count = (
    [p for p, r in zip(pts, rates, strict=True) if r[2] > 1],
    [p for p, r in zip(pts, rates, strict=True) if r[2] == 1],
)
figs[
    "manquants"
] = rf"""\begin{{tikzpicture}}\begin{{axis}}[width=14cm,height=5cm,ybar,bar width=0.5cm,bar shift=0pt,ymin=0,ymax=1,xmin=0.4,xmax=14.6,
xtick={{1,...,14}},xticklabels={{{",".join(r[1] for r in rates)}}},ylabel={{cellules absentes (\%)}},xlabel={{famille de capteurs (code anonymisé)}},legend pos=north east,legend cell align=left,area legend]
\addplot[fill=serA,draw=none] coordinates {{{coords(hist)}}};\addlegendentry{{histogramme}}
\addplot[fill=ctx,draw=none] coordinates {{{coords(count)}}};\addlegendentry{{compteur}}
{"".join(rf"\node[val,anchor=south] at (axis cs:{x},{y}) {{{fr(y, 2)}}};" for x, y in pts[:9])}
\end{{axis}}\end{{tikzpicture}}"""

# 11. Écarts d'AP et intervalles à 97,5 % (bootstrap apparié par véhicule) ---------------------
cmpa = summary["comparisons"]
rows = [
    ("C1 moins régression logistique", cmpa["C1_minus_LR"], 2, "serA"),
    ("Variante régularisée moins C1", cmpa["R_minus_C1"], 1, "ctx"),
]
body = "".join(
    rf"\draw[{c},line width=1.6pt] (axis cs:{d['ci'][0]},{y})--(axis cs:{d['ci'][1]},{y});\addplot[only marks,mark=*,mark size=2.6pt,mark options={{draw=white,fill={c}}}] coordinates {{({d['point']},{y})}};"
    rf"\node[val,anchor=west] at (axis cs:{d['ci'][1] + 0.002},{y}) {{{fr(d['point'])} [{fr(d['ci'][0])} ; {fr(d['ci'][1])}]}};"
    for _, d, y, c in rows
).replace("-0{,}", "$-$0{,}")
figs[
    "ecarts"
] = rf"""\begin{{tikzpicture}}\begin{{axis}}[width=11.5cm,height=3.7cm,xmin=-0.03,xmax=0.1,ymin=0.4,ymax=2.6,ytick={{1,2}},yticklabels={{{rows[1][0]},{rows[0][0]}}},
ymajorgrids=false,xmajorgrids,xtick={{-0.02,0,0.02,0.04,0.06}},scaled x ticks=false,xticklabel style={{/pgf/number format/fixed,/pgf/number format/precision=2}},xlabel={{écart de précision moyenne}},clip=false]
\draw[navy,dashed] (axis cs:0,0.4)--(axis cs:0,2.6) node[val,anchor=south] {{aucun écart}};
{body}\end{{axis}}\end{{tikzpicture}}"""

# 12. Précision et rappel en développement et sur le jeu réservé, à budget égal -----------------
top = {k: (conf["C1"][k], final[k]) for k in ("top5", "top10", "top20")}
panels = ""
for k, (m, t_, mx) in enumerate((("precision", "Précision", 0.2), ("recall", "Rappel", 0.8))):
    d = [(i + 1, round(top[b][0][m], 3)) for i, b in enumerate(top)]
    h = [(i + 1, round(top[b][1][m], 3)) for i, b in enumerate(top)]
    lab_ = "".join(
        rf"\node[val,anchor=south] at (axis cs:{x - 0.19},{y}) {{{fr(y, 2)}}};" for x, y in d
    ) + "".join(
        rf"\node[val,anchor=south] at (axis cs:{x + 0.19},{y}) {{{fr(y, 2)}}};" for x, y in h
    )
    leg = (
        "legend style={at={(1.12,1.2)},anchor=south,legend columns=2,column sep=6pt},area legend,"
        if k == 0
        else ""
    )
    e1, e2 = (
        (r"\addlegendentry{développement}", r"\addlegendentry{jeu réservé}") if k == 0 else ("", "")
    )
    panels += rf"""\begin{{axis}}[at={{({k * 7.2}cm,0)}},anchor=south west,width=7.2cm,height=4.9cm,ybar=2pt,bar width=0.62cm,ymin=0,ymax={mx},xmin=0.45,xmax=3.55,xtick={{1,2,3}},xticklabels={{5\,\%,10\,\%,20\,\%}},
xlabel={{part du parc examinée}},title={{{t_}}},{leg}scaled y ticks=false,yticklabel style={{/pgf/number format/fixed}}]
\addplot[fill=ctx,draw=none] coordinates {{{coords(d)}}};{e1}\addplot[fill=serA,draw=none] coordinates {{{coords(h)}}};{e2}{lab_}\end{{axis}}"""
figs["generalisation"] = rf"\begin{{tikzpicture}}{panels}\end{{tikzpicture}}"

# Versions compactes, côte à côte dans le corps du rapport (texte à sa taille réelle) ----------
figs["confusion_c"] = (
    figs["confusion"]
    .replace("minimum width=3.5cm", "minimum width=2.55cm")
    .replace("(3.6,", "(2.65,")
    .replace("(-1.95,", "(-1.4,")
    .replace("pas de réparation\\\\sous", "aucune\\\\réparation sous")
)
figs["operation_c"] = figs["operation"].replace(
    "width=11.5cm,height=5.8cm", "width=8.7cm,height=5.6cm"
)


def compile_one(item):
    name, tex = item
    src = HERE / f"fig_{name}.tex"
    src.write_text(
        "\\documentclass[border=3pt]{standalone}\n"
        + "\\input{style_charts.tex}\n\\begin{document}\n"
        + tex
        + "\n\\end{document}\n",
        encoding="utf-8",
    )
    run = subprocess.run(
        ["lualatex", "-interaction=nonstopmode", "-halt-on-error", src.name],
        cwd=HERE,
        capture_output=True,
        text=True,
        check=False,
    )
    if run.returncode:
        return name, [x for x in run.stdout.splitlines() if x.startswith(("!", "l."))]
    subprocess.run(
        ["pdftocairo", "-svg", f"fig_{name}.pdf", f"fig_{name}.svg"], cwd=HERE, check=True
    )
    for ext in ("aux", "log"):
        (HERE / f"fig_{name}.{ext}").unlink(missing_ok=True)
    return name, "ok"


if __name__ == "__main__":
    if sys.argv[1:]:
        figs = {k: v for k, v in figs.items() if k in sys.argv[1:]}
    with ThreadPoolExecutor(1) as pool:
        for result in pool.map(compile_one, figs.items()):
            print(*result)
