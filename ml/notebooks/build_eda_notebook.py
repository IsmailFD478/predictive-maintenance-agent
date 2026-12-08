"""Construit (et exécute) le notebook d'exploration ``01_eda_donnees_synthetiques.ipynb``.

Le notebook est généré par script pour rester relisible en revue de code (les cellules
sont ici) ; ``make eda`` le régénère et l'exécute sur le run le plus récent.
"""

from __future__ import annotations

from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).resolve().parent

CELLS: list[tuple[str, str]] = [
    (
        "md",
        """# Exploration des données synthétiques (jalon 2)

Ce notebook examine un run produit par `simulator.generate` :

1. le parc et les scénarios (dates de dérive et de panne) ;
2. le comportement sain et les signatures de dégradation par mode de défaillance ;
3. les défauts de qualité de données injectés ;
4. l'effet du prétraitement (avant / après) et son évaluation contre les labels.""",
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

import matplotlib.pyplot as plt
import pandas as pd

from common.config import load_fleet_config
from preprocessing.clean import clean_machine
from preprocessing.evaluate import evaluate_run, offline_ingestion
from simulator.stream import latest_run

plt.rcParams.update({"figure.figsize": (13, 4), "axes.grid": True, "grid.alpha": 0.3})
RUN = latest_run(Path("data/raw"))
fleet = load_fleet_config("config/fleet.yaml")
meta = json.loads((RUN / "meta.json").read_text())
clean = pd.read_parquet(RUN / "clean.parquet")
messages = pd.read_parquet(RUN / "corrupted.parquet")
labels = pd.read_parquet(RUN / "labels.parquet")
print(f"Run {meta['run_id']} — graine {meta['seed']} — {meta['start']} → {meta['end']}")
print(f"{len(clean):,} mesures vraies, {len(messages):,} messages diffusés,",
      f"{len(labels):,} défauts")""",
    ),
    ("md", "## 1. Parc et scénarios"),
    (
        "code",
        """machines = pd.DataFrame(meta["machines"])[
    ["machine_id", "type", "line", "scenario", "failure_mode", "drift_onset", "failure_time"]
]
machines""",
    ),
    (
        "md",
        """## 2. Comportement sain et dégradation

Moyennes horaires en marche. Les lignes verticales marquent le début de dérive (pointillés)
et la fin de l'historique ; la panne est dans le futur (la RUL est positive à la fin).""",
    ),
    (
        "code",
        """def hourly_running(mid):
    d = clean[(clean.machine_id == mid) & clean.running].set_index("time")
    return d.resample("1h").mean(numeric_only=True)

sensors = ["vibration_rms", "temperature_c", "current_a", "vib_1x", "vib_hf"]
fig, axes = plt.subplots(len(sensors), 1, figsize=(13, 13), sharex=True)
for m in meta["machines"]:
    h = hourly_running(m["machine_id"])
    for ax, s in zip(axes, sensors, strict=True):
        ax.plot(h.index, h[s], lw=0.8, label=m["machine_id"])
for ax, s in zip(axes, sensors, strict=True):
    ax.set_ylabel(s)
axes[0].legend(ncol=6, fontsize=8)
fig.suptitle("Moyennes horaires (machine en marche) — vérité terrain")
plt.tight_layout()""",
    ),
    (
        "md",
        """### Signatures par mode de défaillance

Rapport « fin d'historique / première semaine » par capteur : chaque mode a sa signature
(roulement → HF, balourd → 1×, surchauffe → température, usure → courant).""",
    ),
    (
        "code",
        """rows = []
for m in meta["machines"]:
    h = hourly_running(m["machine_id"])
    first, last = h.iloc[: 24 * 7].mean(), h.iloc[-24 * 2 :].mean()
    rows.append({"machine": m["machine_id"], "mode": m["failure_mode"] or "sain",
                 **{s: round(last[s] / first[s], 2) for s in sensors}})
pd.DataFrame(rows).set_index("machine")""",
    ),
    (
        "md",
        """## 3. Défauts de qualité de données

Nombre de défauts injectés et exemples (série diffusée en rouge, vérité en gris).""",
    ),
    (
        "code",
        """labels.groupby(["defect", "source"]).agg(
    evenements=("n_points", "size"), points=("n_points", "sum")
)""",
    ),
    (
        "code",
        """sent = messages.drop_duplicates(["machine_id", "emitted_at"]).set_index("emitted_at")

def show(label, pad_min=90, sensor=None):
    sensor = sensor or (label.sensor if isinstance(label.sensor, str) else "vibration_rms")
    t0 = label.start - pd.Timedelta(minutes=pad_min)
    t1 = label.end + pd.Timedelta(minutes=pad_min)
    truth = clean[clean.machine_id == label.machine_id].set_index("time")[sensor][t0:t1]
    raw = sent[sent.machine_id == label.machine_id][sensor][t0:t1]
    fig, ax = plt.subplots(figsize=(13, 2.6))
    ax.plot(truth.index, truth, color="0.6", lw=2, label="vérité")
    ax.plot(raw.index, raw, ".-", color="tab:red", ms=3, lw=0.6, label="diffusé")
    ax.axvspan(label.start, label.end, color="tab:orange", alpha=0.15)
    ax.set_title(f"{label.defect} — {label.machine_id} / {sensor} ({label.source})")
    ax.legend(loc="upper right", fontsize=8)

for defect in ["spike", "impossible", "stuck", "dropout", "missing"]:
    sub = labels[labels.defect == defect]
    if defect == "stuck" and (sub.source == "scenario").any():
        sub = sub[sub.source == "scenario"]
    if not sub.empty:
        show(sub.iloc[0], pad_min=600 if defect == "stuck" else 90)""",
    ),
    (
        "md",
        """## 4. Prétraitement : avant / après

Ingestion rejouée hors ligne (même code que le service), puis nettoyage. Exemple d'une
dérive de calibration : le décalage est estimé pendant les arrêts longs puis retranché.""",
    ),
    (
        "code",
        """accepted, oob, counts = offline_ingestion(messages, fleet)
drifts = labels[labels.defect == "calib_drift"]
if drifts.empty:
    print("Pas de dérive de calibration dans ce run.")
else:
    lab = drifts.iloc[0]
    m = next(x for x in meta["machines"] if x["machine_id"] == lab.machine_id)
    truth = clean[clean.machine_id == lab.machine_id].set_index("time")
    res = clean_machine(accepted[accepted.machine_id == lab.machine_id].drop(columns="machine_id"),
                        m["nominal"], grid=truth.index)
    s = lab.sensor
    raw = accepted[accepted.machine_id == lab.machine_id].set_index("time")[s]
    fig, ax = plt.subplots(figsize=(13, 4))
    ax.plot(raw.index, raw, color="tab:red", lw=0.4, alpha=0.6, label="reçu (dérive)")
    ax.plot(res.data.index, res.data[s], color="tab:blue", lw=0.4, alpha=0.6, label="nettoyé")
    ax.plot(truth.index, truth[s], color="k", lw=0.3, alpha=0.5, label="vérité")
    readings = res.drift_offsets[s]
    ax2 = ax.twinx()
    ax2.plot(readings.index, readings, "o-", color="tab:green", ms=3, label="décalage estimé")
    ax2.set_ylabel("décalage estimé")
    ax.set_ylim(truth[s].quantile(0.001) - 5, truth[s].quantile(0.999) + 5)  # pics hors cadre
    ax.axvline(lab.start, color="tab:orange", ls="--")
    ax.set_title(f"Dérive de calibration — {lab.machine_id} / {s}")
    ax.legend(loc="upper left", fontsize=8); ax2.legend(loc="lower right", fontsize=8)""",
    ),
    (
        "md",
        "### Évaluation contre les labels (voir aussi `make evaluate`)",
    ),
    (
        "code",
        """report = evaluate_run(RUN, fleet)
pd.DataFrame(report["detection"]).T[["precision", "recall", "labelled_points"]]""",
    ),
    (
        "code",
        """print("Fausses alertes sur points sains :", report["false_alarm_rate"])
print("Erreur d'imputation (% du nominal) :", report["imputation_mae_pct_nominal"])
print("Correction de dérive (MAE avant → après) :", report["drift_correction_mae"])
pd.DataFrame(report["event_details"])""",
    ),
    (
        "md",
        """## Constats

- Les défauts **au niveau du message** (doublons, horodatages aberrants, valeurs
  impossibles) sont traités à 100 % par l'ingestion : règles déterministes.
- **Capteur figé** et **déconnecté** : détection exacte, sans délai.
- **Pics** : rappel ≈ 100 %, précision ≈ 90 %. Une partie des « faux pics » sont de vrais
  chocs sur un roulement dégradé : ambiguïté réelle entre aberration et signal utile, à
  garder en tête pour la détection d'anomalies (jalon 3) — on peut détecter sur la série brute.
- **Dérive de calibration** : détectée grâce au contrôle du zéro pendant les arrêts
  longs ; elle n'est visible qu'une fois le décalage au-dessus du seuil (délai de l'ordre
  du jour). En usine réelle, la référence ambiante viendrait d'un capteur dédié.""",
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
    target = HERE / "01_eda_donnees_synthetiques.ipynb"
    nbf.write(build(), target)
    print(target)
