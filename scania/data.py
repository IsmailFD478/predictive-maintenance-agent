"""Causal features and censor-aware 48-step repair targets for SCANIA Component X."""

from pathlib import Path

import numpy as np
import pandas as pd

HORIZON = 48.0
FORBIDDEN = {
    "vehicle_id",
    "length_of_study_time_step",
    "in_study_repair",
    "class_label",
    "target",
    "remaining",
}


def target48(t: float, end: float, event: int):
    """None means follow-up insufficient. Boundaries: event at exactly 48 is positive."""
    if not np.isfinite(t) or not np.isfinite(end) or t < 0 or end < t or event not in (0, 1):
        raise ValueError("Invalid time/event")
    if event == 1:
        return int(end - t <= HORIZON)
    return 0 if end - t >= HORIZON else None


def features(history: pd.DataFrame) -> dict:
    """Last readout and trailing 5 observations; no centered windows/interpolation."""
    h = history.sort_values("time_step", kind="stable")
    if h.empty or h["time_step"].duplicated().any():
        raise ValueError("Empty history or duplicate time_step")
    times = pd.to_numeric(h["time_step"], errors="raise")
    if not np.isfinite(times).all() or (times < 0).any():
        raise ValueError("Invalid time_step")
    out = {"age": float(times.iloc[-1]), "history_count": float(len(h))}
    tail = h.tail(5)
    cols = sorted(set(h.columns) - FORBIDDEN - {"time_step"})
    values = tail[cols].to_numpy(dtype=float)
    values[~np.isfinite(values)] = np.nan
    count = np.isfinite(values).sum(axis=0)
    mean = np.divide(
        np.nansum(values, axis=0), count, out=np.full(len(cols), np.nan), where=count > 0
    )
    dt = float(times.iloc[-1] - times.iloc[max(0, len(h) - 5)])
    slopes = (values[-1] - values[0]) / dt if dt > 0 else np.full(len(cols), np.nan)
    for j, col in enumerate(cols):
        out[col + "__last"] = values[-1, j]
        out[col + "__mean5"] = mean[j]
        out[col + "__missing5"] = 1 - count[j] / len(values)
        out[col + "__slope5"] = slopes[j]
    return out


def prepare(raw: Path, output: Path, max_vehicles: int = 0):
    """Official split is preserved. Sample by IDs before reading, never by target."""
    output.mkdir(parents=True, exist_ok=True)
    sets = {}
    summary = {}
    for split in ("train", "validation", "test"):
        labels = pd.read_csv(raw / ("train_tte.csv" if split == "train" else f"{split}_labels.csv"))
        if labels.vehicle_id.duplicated().any():
            raise ValueError("Duplicate label vehicle")
        if split != "train" and not labels.class_label.isin(range(5)).all():
            raise ValueError("Invalid class_label")
        if max_vehicles and split == "train":
            labels = labels.sample(n=min(max_vehicles, len(labels)), random_state=42)
        ids = set(labels.vehicle_id)
        sets[split] = ids
        pieces = []
        missing = {}
        total = 0
        for chunk in pd.read_csv(raw / f"{split}_operational_readouts.csv", chunksize=25000):
            c = chunk[chunk.vehicle_id.isin(ids)].copy()
            pieces.append(c)
            total += len(c)
            for k, v in c.isna().sum().items():
                missing[k] = missing.get(k, 0) + int(v)
        frame = pd.concat(pieces, ignore_index=True)
        if frame.duplicated(["vehicle_id", "time_step"]).any():
            raise ValueError("Duplicate readouts require explicit resolution")
        indexed = labels.set_index("vehicle_id")
        rows = []
        excluded = 0
        for number, (vid, h) in enumerate(frame.groupby("vehicle_id", sort=True)):
            if number % 500 == 0:
                print(split, number, "/", len(ids), flush=True)
            h = h.sort_values("time_step").reset_index(drop=True)
            lab = indexed.loc[vid]
            # At most 8 evenly spaced landmark observations per training vehicle.
            candidates = (
                np.unique(np.linspace(0, len(h) - 1, min(8, len(h)), dtype=int))
                if split == "train"
                else [len(h) - 1]
            )
            accepted = []
            for pos in candidates:
                if split == "train":
                    y = target48(
                        float(h.time_step.iloc[pos]),
                        float(lab.length_of_study_time_step),
                        int(lab.in_study_repair),
                    )
                else:
                    y = int(lab.class_label > 0)
                if y is None:
                    excluded += 1
                    continue
                row = features(h.iloc[: pos + 1])
                row.update(vehicle_id=int(vid), time_step=float(h.time_step.iloc[pos]), target=y)
                accepted.append(row)
            for row in accepted:
                row["weight"] = 1 / len(accepted)
                rows.append(row)
        out = pd.DataFrame(rows)
        if out.empty:
            raise ValueError("No eligible data")
        out.to_parquet(output / f"{split}.parquet", index=False)
        summary[split] = {
            "readouts": total,
            "vehicles": len(ids),
            "examples": len(out),
            "positives": int(out.target.sum()),
            "excluded_censored": excluded,
            "missing": missing,
        }
    if any(
        sets[a] & sets[b]
        for a, b in [("train", "test"), ("train", "validation"), ("validation", "test")]
    ):
        raise ValueError("Vehicle overlap across official splits")
    return summary


if __name__ == "__main__":
    import argparse
    import json

    p = argparse.ArgumentParser()
    p.add_argument("--raw", type=Path, default=Path("data/raw/scania"))
    p.add_argument("--out", type=Path, default=Path("data/processed/scania"))
    p.add_argument("--max-vehicles", type=int, default=0)
    a = p.parse_args()
    s = prepare(a.raw, a.out, a.max_vehicles)
    (a.out / "quality.json").write_text(json.dumps(s, indent=2), newline="\n")
