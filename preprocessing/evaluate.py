"""Évaluation de la chaîne ingestion + prétraitement contre la vérité terrain d'un run.

Rejoue hors ligne le journal des messages (``corrupted.parquet``) à travers **le même code**
que le service d'ingestion (``ingestion.validate.process``), nettoie chaque machine
(``preprocessing.clean``), puis compare au fichier ``labels.parquet`` et à ``clean.parquet``.

Métriques :

- ingestion : doublons ignorés, horodatages aberrants rejetés, valeurs impossibles retirées ;
- détection par type de défaut (points des 4 capteurs principaux) : précision et rappel ;
- détection par événement (capteur figé, déconnecté, dérive) : rappel et délai ;
- taux de fausses alertes sur les points sains ;
- erreur d'imputation (MAE) et erreur résiduelle après correction de dérive.

Usage : ``uv run python -m preprocessing.evaluate --latest`` (ou ``--run data/raw/<run_id>``)
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from common.config import FleetConfig, load_fleet_config
from common.settings import get_settings
from ingestion.validate import ClockGuard, process, topic_for
from preprocessing.clean import (
    DRIFT,
    MISSING,
    OK,
    OUT_OF_BOUNDS,
    SPIKE,
    STUCK,
    CleaningConfig,
    clean_machine,
)
from simulator.stream import latest_run, to_payload

log = logging.getLogger(__name__)
MAIN_SENSORS = ("vibration_rms", "temperature_c", "current_a", "rpm")
# défaut injecté → code attendu du détecteur
EXPECTED_FLAG = {
    "spike": SPIKE,
    "impossible": OUT_OF_BOUNDS,
    "stuck": STUCK,
    "calib_drift": DRIFT,
    "dropout": MISSING,
    "missing": MISSING,
    "clock_skew": MISSING,  # message rejeté → point absent
}
DETECTORS = (SPIKE, OUT_OF_BOUNDS, STUCK, DRIFT)
DETECTOR_DEFECT = {
    SPIKE: "spike",
    OUT_OF_BOUNDS: "impossible",
    STUCK: "stuck",
    DRIFT: "calib_drift",
}


def offline_ingestion(
    messages: pd.DataFrame, fleet: FleetConfig
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """Applique les règles de l'ingestion au journal de messages.

    Returns:
        lignes acceptées (dédoublonnées), valeurs retirées (out_of_bounds), compteurs.
    """
    clock = ClockGuard()
    now = messages["emitted_at"].max().to_pydatetime() + timedelta(minutes=1)
    lines = {m.id: m.line for m in fleet.machines}
    rows: list[dict[str, Any]] = []
    oob: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    for record in messages.to_dict("records"):
        machine = str(record["machine_id"])
        topic = topic_for(fleet.site, lines[machine], machine)
        accepted, rejections = process(topic, to_payload(record), fleet, clock, now)
        for r in rejections:
            counts[r.reason] = counts.get(r.reason, 0) + 1
            if r.reason == "out_of_bounds":
                oob.append(
                    {"machine_id": machine, "time": r.msg_time, **dict.fromkeys(r.detail, True)}
                )
        if accepted is not None:
            rows.append(accepted.row)
    accepted_df = pd.DataFrame(rows)
    before = len(accepted_df)
    accepted_df = accepted_df.drop_duplicates(["machine_id", "time"], keep="first")
    counts["duplicates_dropped"] = before - len(accepted_df)
    accepted_df["time"] = pd.to_datetime(accepted_df["time"], utc=True)
    oob_df = pd.DataFrame(oob)
    if not oob_df.empty:
        oob_df["time"] = pd.to_datetime(oob_df["time"], utc=True)
    return accepted_df, oob_df, counts


def truth_masks(
    labels: pd.DataFrame, machine_id: str, grid: pd.DatetimeIndex
) -> dict[str, dict[str, np.ndarray]]:
    """Masques de vérité terrain : défaut → capteur → booléens sur la grille."""
    masks: dict[str, dict[str, np.ndarray]] = {
        d: {s: np.zeros(len(grid), dtype=bool) for s in MAIN_SENSORS} for d in EXPECTED_FLAG
    }
    for lab in labels[labels["machine_id"] == machine_id].itertuples():
        if lab.defect == "duplicate":
            continue
        i0, i1 = grid.searchsorted(lab.start), grid.searchsorted(lab.end, side="right")
        sensors = MAIN_SENSORS if pd.isna(lab.sensor) else (lab.sensor,)
        for s in sensors:
            masks[lab.defect][s][i0:i1] = True
    return masks


def drift_detectable(
    labels: pd.DataFrame,
    machine_id: str,
    grid: pd.DatetimeIndex,
    cfg: CleaningConfig,
    nominal: dict[str, float],
) -> dict[str, np.ndarray]:
    """Points de dérive dont le décalage vrai dépasse le seuil de détection."""
    out = {s: np.zeros(len(grid), dtype=bool) for s in MAIN_SENSORS}
    drifts = labels[(labels["machine_id"] == machine_id) & (labels["defect"] == "calib_drift")]
    for lab in drifts.itertuples():
        detail = json.loads(lab.detail)
        i0 = grid.searchsorted(lab.start)
        k = np.arange(len(grid) - i0)
        offset = abs(detail["offset"]) * np.minimum(k / detail["ramp_points"], 1.0)
        threshold = (
            cfg.drift_threshold_temperature_c
            if lab.sensor == "temperature_c"
            else cfg.drift_threshold_current_fraction * nominal["current_a"]
        )
        out[lab.sensor][i0:] |= offset > threshold
    return out


def _ratio(num: float, den: float) -> float | None:
    return None if den == 0 else round(num / den, 4)


def evaluate_run(run_dir: Path, fleet: FleetConfig, cfg: CleaningConfig | None = None) -> dict:
    """Évalue un run ``fleet`` ; retourne le rapport (dictionnaire sérialisable)."""
    cfg = cfg or CleaningConfig()
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    cfg = CleaningConfig(**{**cfg.__dict__, "period_s": meta["sampling_period_s"]})
    clean = pd.read_parquet(run_dir / "clean.parquet")
    messages = pd.read_parquet(run_dir / "corrupted.parquet")
    labels = pd.read_parquet(run_dir / "labels.parquet")

    log.info("Ingestion hors ligne de %d messages…", len(messages))
    accepted, oob, ingest_counts = offline_ingestion(messages, fleet)
    n_labels = labels["defect"].value_counts().to_dict()

    tp = dict.fromkeys(DETECTORS, 0)
    flagged = dict.fromkeys(DETECTORS, 0)
    labelled = dict.fromkeys(EXPECTED_FLAG, 0)
    caught = dict.fromkeys(EXPECTED_FLAG, 0)
    drift_detectable_n = drift_detectable_caught = 0
    healthy_points = false_alarms = 0
    imputation_err: dict[str, list[float]] = {s: [] for s in MAIN_SENSORS}
    drift_err_before: list[float] = []
    drift_err_after: list[float] = []
    residual: dict[str, list[float]] = {s: [] for s in MAIN_SENSORS}
    events: list[dict[str, Any]] = []

    for machine in meta["machines"]:
        mid = machine["machine_id"]
        truth = clean[clean["machine_id"] == mid].set_index("time")
        grid = pd.DatetimeIndex(truth.index)
        nominal = machine["nominal"]
        m_oob = None
        if not oob.empty:
            m_oob = oob[oob["machine_id"] == mid].drop(columns="machine_id").groupby("time").any()
        result = clean_machine(
            accepted[accepted["machine_id"] == mid].drop(columns="machine_id"),
            nominal,
            cfg,
            out_of_bounds=m_oob,
            grid=grid,
        ).data
        masks = truth_masks(labels, mid, grid)
        detectable = drift_detectable(labels, mid, grid, cfg, nominal)

        for s in MAIN_SENSORS:
            flag = result[f"{s}_flag"].to_numpy()
            any_label = np.any([masks[d][s] for d in masks], axis=0)
            for det in DETECTORS:
                is_det = flag == det
                flagged[det] += int(is_det.sum())
                tp[det] += int((is_det & masks[DETECTOR_DEFECT[det]][s]).sum())
            for defect, expected in EXPECTED_FLAG.items():
                m = masks[defect][s]
                labelled[defect] += int(m.sum())
                caught[defect] += int((m & (flag == expected)).sum())
            drift_detectable_n += int(detectable[s].sum())
            drift_detectable_caught += int((detectable[s] & (flag == DRIFT)).sum())
            healthy = ~any_label
            healthy_points += int(healthy.sum())
            false_alarms += int((healthy & (flag != OK)).sum())

            # erreur d'imputation : points interpolés vs valeur vraie
            imputed = result[f"{s}_imputed"].to_numpy() & ~masks["calib_drift"][s]
            err = np.abs(result[s].to_numpy()[imputed] - truth[s].to_numpy()[imputed])
            imputation_err[s].extend((err / nominal[s]).tolist())
            ok = (flag == OK) & ~any_label
            residual[s].extend((result[s].to_numpy()[ok] - truth[s].to_numpy()[ok]).tolist())

            drifted = masks["calib_drift"][s] & (flag == DRIFT)
            if drifted.any():
                raw = accepted[accepted["machine_id"] == mid].set_index("time")[s]
                raw = raw.reindex(grid).to_numpy()[drifted]
                true_v = truth[s].to_numpy()[drifted]
                fixed = result[s].to_numpy()[drifted]
                drift_err_before.extend(np.abs(raw - true_v)[~np.isnan(raw)].tolist())
                drift_err_after.extend(np.abs(fixed - true_v)[~np.isnan(fixed)].tolist())

        for lab in labels[
            (labels["machine_id"] == mid)
            & labels["defect"].isin(["stuck", "dropout", "calib_drift"])
        ].itertuples():
            i0, i1 = grid.searchsorted(lab.start), grid.searchsorted(lab.end, side="right")
            flag = result[f"{lab.sensor}_flag"].to_numpy()[i0:i1]
            hit = np.flatnonzero(flag == EXPECTED_FLAG[lab.defect])
            delay_h = None if hit.size == 0 else round(hit[0] * cfg.period_s / 3600, 1)
            events.append(
                {
                    "machine_id": mid,
                    "defect": lab.defect,
                    "sensor": lab.sensor,
                    "source": lab.source,
                    "start": str(lab.start),
                    "detected": bool(hit.size),
                    "delay_hours": delay_h,
                }
            )

    detection = {
        DETECTOR_DEFECT[det]: {
            "precision": _ratio(tp[det], flagged[det]),
            "recall": _ratio(caught[DETECTOR_DEFECT[det]], labelled[DETECTOR_DEFECT[det]]),
            "labelled_points": labelled[DETECTOR_DEFECT[det]],
            "flagged_points": flagged[det],
        }
        for det in DETECTORS
    }
    detection["calib_drift"]["recall_detectable"] = _ratio(
        drift_detectable_caught, drift_detectable_n
    )
    for defect in ("missing", "dropout", "clock_skew"):
        detection[defect] = {
            "recall": _ratio(caught[defect], labelled[defect]),
            "labelled_points": labelled[defect],
        }
    events_df = pd.DataFrame(events)
    event_summary = {}
    if not events_df.empty:
        for defect, grp in events_df.groupby("defect"):
            event_summary[defect] = {
                "events": len(grp),
                "detected": int(grp["detected"].sum()),
                "median_delay_hours": (
                    None if not grp["detected"].any() else float(grp["delay_hours"].median())
                ),
            }

    def _mae(values: list[float]) -> float | None:
        return None if not values else round(float(np.mean(values)), 4)

    return {
        "run_id": meta["run_id"],
        "seed": meta["seed"],
        "messages": len(messages),
        "ingestion": {
            "duplicates": {
                "labelled": n_labels.get("duplicate", 0),
                "dropped": ingest_counts.get("duplicates_dropped", 0),
            },
            "clock_skew": {
                "labelled": n_labels.get("clock_skew", 0),
                "rejected": sum(
                    ingest_counts.get(k, 0)
                    for k in ("clock_future", "clock_backward", "clock_jump")
                ),
            },
            "impossible_values": {
                "labelled": n_labels.get("impossible", 0),
                "removed": int(oob.drop(columns=["machine_id", "time"]).sum().sum())
                if not oob.empty
                else 0,
            },
            "rejections": ingest_counts,
        },
        "detection": detection,
        "events": event_summary,
        "false_alarm_rate": _ratio(false_alarms, healthy_points),
        "imputation_mae_pct_nominal": {
            s: None if (v := _mae(imputation_err[s])) is None else round(100 * v, 2)
            for s in MAIN_SENSORS
        },
        "imputed_points": {s: len(imputation_err[s]) for s in MAIN_SENSORS},
        "residual_rmse_ok_points": {
            s: round(float(np.sqrt(np.mean(np.square(residual[s])))), 4) if residual[s] else None
            for s in MAIN_SENSORS
        },
        "drift_correction_mae": {"before": _mae(drift_err_before), "after": _mae(drift_err_after)},
        "event_details": events,
    }


def to_markdown(report: dict) -> str:
    """Résumé lisible du rapport."""

    def pct(v: float | None) -> str:
        return "—" if v is None else f"{100 * v:.1f} %"

    ing = report["ingestion"]
    lines = [
        f"# Évaluation du prétraitement — run `{report['run_id']}` (graine {report['seed']})",
        "",
        f"{report['messages']:,} messages rejoués.".replace(",", " "),
        "",
        "## Ingestion",
        "",
        "| Défaut | Injectés | Traités |",
        "|---|---|---|",
        f"| Doublons | {ing['duplicates']['labelled']} | {ing['duplicates']['dropped']} ignorés |",
        f"| Horodatages aberrants | {ing['clock_skew']['labelled']} | "
        f"{ing['clock_skew']['rejected']} rejetés |",
        f"| Valeurs impossibles | {ing['impossible_values']['labelled']} | "
        f"{ing['impossible_values']['removed']} retirées |",
        "",
        "## Détection par point (4 capteurs principaux)",
        "",
        "| Défaut | Précision | Rappel | Points étiquetés |",
        "|---|---|---|---|",
    ]
    for defect, d in report["detection"].items():
        lines.append(
            f"| {defect} | {pct(d.get('precision'))} | {pct(d['recall'])} "
            f"| {d['labelled_points']} |"
        )
    drift = report["detection"]["calib_drift"]
    lines += [
        "",
        f"Dérive : rappel sur la partie détectable (décalage > seuil) = "
        f"{pct(drift['recall_detectable'])}.",
        "",
        "## Détection par événement",
        "",
        "| Défaut | Événements | Détectés | Délai médian (h) |",
        "|---|---|---|---|",
    ]
    for defect, e in report["events"].items():
        delay = "—" if e["median_delay_hours"] is None else e["median_delay_hours"]
        lines.append(f"| {defect} | {e['events']} | {e['detected']} | {delay} |")
    lines += [
        "",
        "## Qualité de la série nettoyée",
        "",
        f"- Taux de fausses alertes (points sains signalés) : {pct(report['false_alarm_rate'])}",
        "- Erreur d'imputation (MAE, % du nominal) : "
        + ", ".join(f"{s} {v} %" for s, v in report["imputation_mae_pct_nominal"].items()),
        f"- Correction de dérive (MAE) : avant {report['drift_correction_mae']['before']}, "
        f"après {report['drift_correction_mae']['after']}",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> dict:
    """Point d'entrée CLI."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Évalue le prétraitement d'un run.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--run", type=Path)
    source.add_argument("--latest", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("data/processed"))
    args = parser.parse_args(argv)
    run_dir = latest_run(Path("data/raw")) if args.latest else args.run
    fleet = load_fleet_config(get_settings().fleet_config)
    report = evaluate_run(run_dir, fleet)
    out_dir = args.out / report["run_id"]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "preprocessing_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
    )
    markdown = to_markdown(report)
    (out_dir / "preprocessing_report.md").write_text(markdown, encoding="utf-8")
    print(markdown)
    log.info("Rapport écrit dans %s", out_dir)
    return report


if __name__ == "__main__":
    main()
