"""Comparaison des détecteurs d'anomalies sur plusieurs graines (vérité terrain connue).

Pour chaque graine, chaque machine et chaque détecteur : profil + détecteur appris sur
``train``, seuil calibré sur ``calibration``, alertes évaluées sur ``test``. Chaque lissage
(none / ewma / cusum) réutilise les mêmes scores bruts.

Vérité par fenêtre : **dégradée** si l'indice de santé moyen h ≥ 0,05, **saine** si h = 0 ;
la zone 0 < h < 0,05 (début de dérive invisible) est exclue des métriques par fenêtre.

Métriques :

- précision / rappel / F1 par fenêtre (h ≥ 0,05) et F1 « franchement dégradé » (h ≥ 0,2) ;
- **détection** : une machine dont la dégradation est observable (h ≥ 0,05 en test) est
  détectée si une alerte démarre après le début de dérive ;
- **délai d'anticipation** : panne − première alerte valide (jours) ;
- **fausses alertes** : alertes démarrées sur période saine, par machine et par mois ;
- alertes « machine » pendant un **défaut capteur** (ex. capteur figé de COMP-02).

Usage : ``uv run python -m ml.anomaly.evaluate --seeds 10``
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from common.config import load_fleet_config
from common.settings import get_settings
from ml.anomaly.alarm import AlarmPolicy, alarm_events, apply_policy, calibrate
from ml.anomaly.dataset import MachineData, build_dataset
from ml.anomaly.detectors import make_detector
from ml.anomaly.profile import HealthyProfile

log = logging.getLogger(__name__)
DEGRADED_H = 0.05
STRONG_H = 0.2
DETECTORS = ("zscore", "iforest", "autoencoder")
SMOOTHINGS = ("none", "ewma", "cusum")
OUT_DIR = Path("data/processed/anomaly_eval")


def machine_metrics(md: MachineData, result: pd.DataFrame, test: pd.DataFrame) -> dict[str, Any]:
    """Métriques d'une machine sur la période de test."""
    alarm = result["alarm"].to_numpy()
    h = test["h"].to_numpy()
    degraded, strong, healthy = h >= DEGRADED_H, h >= STRONG_H, h == 0
    dq = (test["dq_issue"] != "").to_numpy()
    out: dict[str, Any] = {
        "machine_id": md.machine_id,
        "tp": int((alarm & degraded).sum()),
        "fp": int((alarm & healthy).sum()),
        "fn": int((~alarm & degraded).sum()),
        "tp_strong": int((alarm & strong).sum()),
        "fn_strong": int((~alarm & strong).sum()),
        "fp_dq_windows": int((alarm & healthy & dq).sum()),
        # scénario « capteur défaillant » de fleet.yaml (COMP-02) : aucune alerte machine tolérée
        "fp_sensor_fault_windows": int((alarm & dq).sum()) if md.sensor_fault else 0,
        "observable": bool(degraded.any()),
        "observable_strong": bool(strong.any()),
    }
    events = alarm_events(pd.DatetimeIndex(test.index), alarm)
    onset = md.drift_onset
    out["false_alarm_events"] = sum(1 for s, _ in events if onset is None or s < onset)
    # Détection : alerte active à un instant postérieur au début de dérive (y compris une
    # alerte déjà ouverte : c'est ce que voit l'exploitant). Délai mesuré depuis cet instant.
    after = alarm & np.asarray(test.index >= onset) if onset is not None else np.zeros_like(alarm)
    first = test.index[after.argmax()] if after.any() else None
    out["detected"] = bool(out["observable"] and first is not None)
    out["detected_strong"] = bool(out["observable_strong"] and first is not None)
    out["lead_days"] = (
        (md.failure_time - first) / pd.Timedelta(days=1)
        if out["detected"] and md.failure_time is not None and first is not None
        else None
    )
    test_start, test_end = test.index.min(), test.index.max()
    healthy_end = min(onset, test_end) if onset is not None else test_end
    out["healthy_days"] = max((healthy_end - test_start) / pd.Timedelta(days=1), 0.0)
    return out


def evaluate_seed(
    data: dict[str, MachineData],
    seed: int,
    detectors: tuple[str, ...],
    policies: dict[str, AlarmPolicy],
) -> list[dict[str, Any]]:
    """Évalue toutes les combinaisons détecteur × lissage pour une graine."""
    rows = []
    for md in data.values():
        f = md.features
        train, calib, test = (f[f["split"] == s] for s in ("train", "calibration", "test"))
        profile = HealthyProfile().fit(train)
        z_train, ok_train = profile.transform(train)
        z_cal, ok_cal = profile.transform(calib)
        z_test, ok_test = profile.transform(test)
        for det_name in detectors:
            t0 = time.perf_counter()
            det = make_detector(det_name, seed).fit(z_train[ok_train])
            raw_cal = np.where(ok_cal, det.score(z_cal), np.nan)
            raw_test = np.where(ok_test, det.score(z_test), np.nan)
            fit_s = time.perf_counter() - t0
            for pol_name, policy in policies.items():
                cal = calibrate(raw_cal, policy)
                # lissage continu de la calibration au test (pas de démarrage à froid),
                # comme en production ; seules les fenêtres de test sont évaluées
                both = apply_policy(np.concatenate([raw_cal, raw_test]), cal, policy)
                result = both.iloc[len(raw_cal) :].reset_index(drop=True)
                metrics = machine_metrics(md, result, test)
                rows.append(
                    {"seed": seed, "detector": det_name, "smoothing": pol_name, **metrics,
                     "fit_seconds": round(fit_s, 2)}
                )  # fmt: skip
    return rows


def _f1(tp: float, fp: float, fn: float) -> tuple[float, float, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def aggregate(rows: pd.DataFrame) -> pd.DataFrame:
    """Agrège par configuration : moyenne ± écart-type sur les graines."""
    per_seed = []
    for (det, smo, seed), g in rows.groupby(["detector", "smoothing", "seed"]):
        p, r, f1 = _f1(g["tp"].sum(), g["fp"].sum(), g["fn"].sum())
        _, _, f1_strong = _f1(g["tp_strong"].sum(), g["fp"].sum(), g["fn_strong"].sum())
        obs = g[g["observable"]]
        per_seed.append(
            {
                "detector": det,
                "smoothing": smo,
                "seed": seed,
                "precision": p,
                "recall": r,
                "f1": f1,
                "f1_strong": f1_strong,
                "detection_rate": obs["detected"].mean() if len(obs) else np.nan,
                "detection_rate_strong": (
                    g[g["observable_strong"]]["detected_strong"].mean()
                    if g["observable_strong"].any()
                    else np.nan
                ),
                "lead_days_median": obs["lead_days"].median(),
                "false_alarms_per_machine_month": g["false_alarm_events"].sum()
                / max(g["healthy_days"].sum() / 30.0, 1e-9),
                "fp_dq_windows": g["fp_dq_windows"].sum(),
                "fp_sensor_fault_windows": g["fp_sensor_fault_windows"].sum(),
            }
        )
    ps = pd.DataFrame(per_seed)
    metrics = [c for c in ps.columns if c not in ("detector", "smoothing", "seed")]
    agg = ps.groupby(["detector", "smoothing"])[metrics].agg(["mean", "std"])
    agg.columns = [f"{m}_{s}" for m, s in agg.columns]
    return agg.reset_index()


OBJECTIVE_LABELS = {
    "detection_strong_100pct": "100 % des machines franchement dégradées (h ≥ 0,2) détectées",
    "detection_early_100pct": "100 % des dégradations naissantes (h ≥ 0,05) détectées",
    "lead_ge_3_days": "délai d'anticipation médian ≥ 3 jours",
    "false_alarms_lt_1_per_month": "moins d'une fausse alerte par machine et par mois",
    "no_alarm_on_sensor_fault_scenario": "aucune alerte machine sur le capteur figé (COMP-02)",
    "f1_strong_ge_0_8": "F1 ≥ 0,8 sur les fenêtres franchement dégradées",
}


def meets_objectives(row: pd.Series) -> dict[str, bool]:
    """Critères de fin du jalon 3 (moyennes sur les graines)."""
    return {
        "detection_strong_100pct": row["detection_rate_strong_mean"] >= 0.999,
        "detection_early_100pct": row["detection_rate_mean"] >= 0.999,
        "lead_ge_3_days": row["lead_days_median_mean"] >= 3.0,
        "false_alarms_lt_1_per_month": row["false_alarms_per_machine_month_mean"] < 1.0,
        "no_alarm_on_sensor_fault_scenario": row["fp_sensor_fault_windows_mean"] == 0,
        "f1_strong_ge_0_8": row["f1_strong_mean"] >= 0.8,
    }


def to_markdown(agg: pd.DataFrame, best: pd.Series, n_seeds: int) -> str:
    """Tableau comparatif lisible."""

    def pm(row: pd.Series, m: str, fmt: str = "{:.2f}") -> str:
        mean, std = row[f"{m}_mean"], row[f"{m}_std"]
        if pd.isna(mean):
            return "—"
        return f"{fmt.format(mean)} ± {fmt.format(0 if pd.isna(std) else std)}"

    lines = [
        f"# Détection d'anomalies — comparaison sur {n_seeds} graines",
        "",
        "| Détecteur | Lissage | Détection (h≥0,05) | Détection (h≥0,2) | Délai médian (j) "
        "| Fausses alertes / machine / mois | Alertes sur défaut capteur | dont COMP-02 figé "
        "| F1 (h≥0,05) | F1 (h≥0,2) |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for _, r in agg.sort_values(["detector", "smoothing"]).iterrows():
        lines.append(
            f"| {r['detector']} | {r['smoothing']} | {pm(r, 'detection_rate', '{:.0%}')} "
            f"| {pm(r, 'detection_rate_strong', '{:.0%}')} "
            f"| {pm(r, 'lead_days_median', '{:.1f}')} "
            f"| {pm(r, 'false_alarms_per_machine_month')} | {pm(r, 'fp_dq_windows', '{:.1f}')} "
            f"| {pm(r, 'fp_sensor_fault_windows', '{:.1f}')} "
            f"| {pm(r, 'f1')} | {pm(r, 'f1_strong')} |"
        )
    checks = meets_objectives(best)
    lines += [
        "",
        f"**Configuration retenue : {best['detector']} + {best['smoothing']}**",
        "",
        *[f"- {'✅' if ok else '❌'} {OBJECTIVE_LABELS[name]}" for name, ok in checks.items()],
        "",
        "Choix : d'abord détecter toutes les machines franchement dégradées, puis aucune alerte "
        "sur le capteur défaillant, puis le moins de fausses alertes, puis la détection précoce.",
        "",
    ]
    return "\n".join(lines)


def choose_best(agg: pd.DataFrame) -> pd.Series:
    """Meilleure configuration selon les priorités d'exploitation (ordre lexicographique).

    1. détecter toutes les machines franchement dégradées ;
    2. aucune alerte machine sur le scénario de capteur défaillant ;
    3. le moins de fausses alertes ;
    4. puis détection précoce, F1 et délai.
    """
    scored = agg.copy()
    scored["strong_ok"] = scored["detection_rate_strong_mean"] >= 0.999
    scored["sensor_ok"] = scored["fp_sensor_fault_windows_mean"] == 0
    scored = scored.sort_values(
        ["strong_ok", "sensor_ok", "false_alarms_per_machine_month_mean",
         "detection_rate_mean", "f1_strong_mean", "lead_days_median_mean"],
        ascending=[False, False, True, False, False, False],
    )  # fmt: skip
    return scored.iloc[0]


def run(
    seeds: list[int],
    detectors: tuple[str, ...] = DETECTORS,
    base_policy: AlarmPolicy | None = None,
    out_dir: Path = OUT_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    """Évaluation complète ; écrit le rapport et retourne (lignes, agrégat, meilleure)."""
    base_policy = base_policy or AlarmPolicy()
    policies = {s: replace(base_policy, smoothing=s) for s in SMOOTHINGS}
    fleet = load_fleet_config(get_settings().fleet_config)
    rows: list[dict[str, Any]] = []
    for seed in seeds:
        t0 = time.perf_counter()
        data = build_dataset(fleet, seed)
        rows.extend(evaluate_seed(data, seed, detectors, policies))
        log.info("graine %d évaluée en %.0f s", seed, time.perf_counter() - t0)
    frame = pd.DataFrame(rows)
    agg = aggregate(frame)
    best = choose_best(agg)
    out_dir.mkdir(parents=True, exist_ok=True)
    frame.to_csv(out_dir / "per_machine.csv", index=False)
    agg.to_csv(out_dir / "summary.csv", index=False)
    markdown = to_markdown(agg, best, len(seeds))
    (out_dir / "report.md").write_text(markdown, encoding="utf-8")
    (out_dir / "best.json").write_text(
        json.dumps(
            {"detector": best["detector"], "smoothing": best["smoothing"],
             "policy": replace(base_policy, smoothing=best["smoothing"]).to_dict(),
             "seeds": seeds, "objectives": meets_objectives(best)},
            indent=2, default=str,
        ),
        encoding="utf-8",
    )  # fmt: skip
    print(markdown)
    return frame, agg, best


def main(argv: list[str] | None = None) -> None:
    """Point d'entrée CLI."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Compare les détecteurs d'anomalies.")
    parser.add_argument("--seeds", type=int, default=10, help="nombre de graines (1000, 1001…)")
    parser.add_argument("--first-seed", type=int, default=1000)
    parser.add_argument("--detectors", default=",".join(DETECTORS))
    args = parser.parse_args(argv)
    seeds = list(range(args.first_seed, args.first_seed + args.seeds))
    run(seeds, tuple(args.detectors.split(",")))


if __name__ == "__main__":
    main()
