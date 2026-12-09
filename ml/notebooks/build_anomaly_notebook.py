"""Construit le notebook ``02_detection_anomalies.ipynb`` (comparaison des détecteurs).

Prérequis : ``make anomaly-eval`` (résultats dans ``data/processed/anomaly_eval``).
``make eda-anomaly`` régénère puis exécute le notebook.
"""

from __future__ import annotations

from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).resolve().parent

CELLS: list[tuple[str, str]] = [
    (
        "md",
        """# Détection d'anomalies (jalon 3)

1. Comparaison des détecteurs sur plusieurs graines (vérité terrain connue) ;
2. trajectoires du score avant la panne ;
3. garde-fou contre les fausses alertes : écrêtage avant lissage ;
4. qui explique l'alerte ? Principaux contributeurs par mode de défaillance.""",
    ),
    (
        "code",
        """import json
import os
import sys
from pathlib import Path

ROOT = Path.cwd()
while not (ROOT / "pyproject.toml").exists():
    ROOT = ROOT.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common.config import load_fleet_config
from ml.anomaly.alarm import AlarmPolicy, apply_policy, calibrate
from ml.anomaly.dataset import build_dataset
from ml.anomaly.detectors import make_detector
from ml.anomaly.profile import HealthyProfile

warnings.filterwarnings("ignore")
plt.rcParams.update({"figure.figsize": (13, 4), "axes.grid": True, "grid.alpha": 0.3})
EVAL = Path("data/processed/anomaly_eval")
summary = pd.read_csv(EVAL / "summary.csv")
per_machine = pd.read_csv(EVAL / "per_machine.csv")
best = json.loads((EVAL / "best.json").read_text())
fleet = load_fleet_config("config/fleet.yaml")
print(f"{per_machine.seed.nunique()} graines — configuration retenue : "
      f"{best['detector']} + {best['smoothing']}")""",
    ),
    ("md", "## 1. Comparaison (moyenne sur les graines)"),
    (
        "code",
        """cols = {
    "detection_rate_mean": "Détection (h≥0,05)",
    "detection_rate_strong_mean": "Détection (h≥0,2)",
    "lead_days_median_mean": "Délai médian (j)",
    "false_alarms_per_machine_month_mean": "Fausses alertes / machine / mois",
    "fp_dq_windows_mean": "Alertes sur défaut capteur (fenêtres)",
    "f1_strong_mean": "F1 (h≥0,2)",
}
table = summary.set_index(["detector", "smoothing"])[list(cols)].rename(columns=cols)
table.round(2)""",
    ),
    (
        "code",
        """fig, axes = plt.subplots(1, 3, figsize=(15, 4))
labels = [f"{d}\\n{s}" for d, s in table.index]
for ax, col in zip(axes, ["Détection (h≥0,05)", "Fausses alertes / machine / mois", "F1 (h≥0,2)"],
                   strict=True):
    colors = ["tab:green" if (d, s) == (best["detector"], best["smoothing"]) else "tab:gray"
              for d, s in table.index]
    ax.bar(labels, table[col], color=colors)
    ax.set_title(col)
    ax.tick_params(axis="x", labelsize=7)
axes[1].axhline(1.0, color="red", ls="--", lw=1)
plt.tight_layout()""",
    ),
    (
        "md",
        """## 2. Trajectoires du score (graine 1000)

Score lissé rapporté au seuil (alerte au-dessus de 1). Pointillés orange : début de dérive ;
rouge : panne (souvent après la fin de l'historique).""",
    ),
    (
        "code",
        """def scored(md, detector="zscore", policy=None, seed=0):
    policy = policy or AlarmPolicy(smoothing="ewma")
    f = md.features
    tr, ca, te = (f[f.split == s] for s in ("train", "calibration", "test"))
    prof = HealthyProfile().fit(tr)
    z_tr, ok_tr = prof.transform(tr)
    det = make_detector(detector, seed).fit(z_tr[ok_tr])
    z_ca, ok_ca = prof.transform(ca)
    z_te, ok_te = prof.transform(te)
    raw_ca = np.where(ok_ca, det.score(z_ca), np.nan)
    raw_te = np.where(ok_te, det.score(z_te), np.nan)
    cal = calibrate(raw_ca, policy)
    res = apply_policy(np.concatenate([raw_ca, raw_te]), cal, policy)
    res.index = pd.concat([ca, te]).index
    return res, cal, det, prof, te

data = build_dataset(fleet, 1000)
fig, axes = plt.subplots(len(data), 1, figsize=(13, 2.2 * len(data)), sharex=True)
for ax, md in zip(axes, data.values(), strict=True):
    for name, color in (("zscore", "tab:blue"), ("autoencoder", "tab:purple")):
        res, cal, *_ = scored(md, name)
        ax.plot(res.index, res.smoothed / cal.threshold, lw=0.8, color=color, label=name)
    ax.axhline(1, color="red", lw=0.8)
    if md.drift_onset is not None:
        ax.axvline(md.drift_onset, color="tab:orange", ls="--")
    ax.set_yscale("symlog")
    ax.set_ylabel(md.machine_id, rotation=0, ha="right")
axes[0].legend(loc="upper left", fontsize=8)
plt.tight_layout()""",
    ),
    (
        "md",
        """## 3. Garde-fou : écrêtage avant le lissage

Sur la graine 2026 (celle de la base de démonstration), la semaine de calibration de
COMP-02 était calme : seuil bas, et les fenêtres de fin de chauffe du matin le franchissaient.
L'écrêtage du score à 2 × le seuil avant la moyenne mobile supprime ces fausses alertes
sans retarder la détection d'une dégradation durable.""",
    ),
    (
        "code",
        """demo = build_dataset(fleet, 2026, end=pd.Timestamp("2026-12-08 18:07", tz="UTC"))
md = demo["COMP-02"]
fig, ax = plt.subplots()
for clip, color in ((None, "tab:red"), (2.0, "tab:blue")):
    res, cal, *_ = scored(md, policy=AlarmPolicy(smoothing="ewma", clip_factor=clip))
    ratio = res["decision"] / cal.threshold
    n_alarm = int(res.alarm.sum())
    ax.plot(res.index, ratio, lw=0.8, color=color,
            label=f"écrêtage={clip} — {n_alarm} fenêtres en alerte")
ax.axhline(1, color="k", lw=0.8)
ax.set_title("COMP-02 (saine, capteur de vibration figé à la fin) — score de décision / seuil")
ax.legend(fontsize=8)""",
    ),
    (
        "md",
        """## 4. Qui explique l'alerte ?

À la première alerte de chaque machine en dégradation (graine 1000), les indicateurs qui
pèsent le plus dans le score : ils correspondent à la signature physique du mode.""",
    ),
    (
        "code",
        """rows = []
for md in data.values():
    if md.drift_onset is None:
        continue
    res, cal, det, prof, te = scored(md)
    first = res[(res.alarm) & (res.index >= md.drift_onset)]
    if first.empty:
        continue
    t = first.index[0]
    z, _ = prof.transform(te.loc[[t]])
    contrib = det.contributions(z).iloc[0]
    top = (contrib / contrib.sum()).sort_values(ascending=False).head(3)
    meta_mode = next(m.scenario.failure_mode for m in fleet.machines if m.id == md.machine_id)
    rows.append({"machine": md.machine_id, "mode": meta_mode, "première alerte": t,
                 "jours avant panne": round((md.failure_time - t) / pd.Timedelta(days=1), 1),
                 **{f"n°{i + 1}": f"{k} ({v:.0%})" for i, (k, v) in enumerate(top.items())}})
pd.DataFrame(rows).set_index("machine")""",
    ),
    (
        "md",
        """## Constats

- Le **score z robuste + EWMA** l'emporte : simple, lisible, et c'est lui qui concilie le
  mieux détection, délai et absence de fausses alertes.
- L'**Isolation Forest** isole mal une anomalie portée par un seul indicateur parmi 18 :
  détection plus faible.
- L'**autoencodeur** détecte tout, mais produit environ une fausse alerte par machine et par
  mois : avec 14 jours sains (~900 fenêtres qui se chevauchent), il apprend un profil trop
  serré (kurtosis, écarts-types) et réagit aux petites erreurs de correction de dérive.
  Il gagnerait à disposer de plusieurs semaines de données saines.
- Le **CUSUM** accumule sans oublier : excellent délai mais fausses alertes en série dès
  qu'un capteur est en défaut.
- Les contributeurs donnent déjà une lecture métier (HF → roulement, 1× → balourd,
  température → surchauffe, courant → usure) ; le jalon 5 la formalisera (SHAP).""",
    ),
]


def build() -> nbf.NotebookNode:
    """Assemble le notebook."""
    nb = nbf.v4.new_notebook()
    nb.metadata["kernelspec"] = {
        "name": "python3",
        "display_name": "Python 3",
        "language": "python",
    }
    nb.cells = [
        nbf.v4.new_markdown_cell(src) if kind == "md" else nbf.v4.new_code_cell(src)
        for kind, src in CELLS
    ]
    return nb


if __name__ == "__main__":
    target = HERE / "02_detection_anomalies.ipynb"
    nbf.write(build(), target)
    print(target)
