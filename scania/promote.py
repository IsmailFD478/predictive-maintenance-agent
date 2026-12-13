"""Validation gate for an experimental candidate. Never reads test metrics."""

import argparse
import json
from pathlib import Path


def decision(scores: list[dict], selected: dict, min_recall: float, min_precision: float) -> dict:
    candidate = next(s for s in scores if s["run_id"] == selected["run_id"])
    baseline = next(s for s in scores if s["algorithm"] == "majority")
    reasons = []
    if candidate["recall"] < min_recall:
        reasons.append("recall_below_requirement")
    if candidate["precision"] < min_precision:
        reasons.append("precision_below_requirement")
    if candidate["cost_per_vehicle"] >= baseline["cost_per_vehicle"]:
        reasons.append("does_not_improve_majority_cost")
    return {
        "accepted": not reasons,
        "reasons": reasons,
        "alias": "validation-qualified",
        "scope": "RESEARCH_ONLY",
        "min_recall": min_recall,
        "min_precision": min_precision,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--min-recall", type=float, default=0.8)
    p.add_argument("--min-precision", type=float, default=0.2)
    a = p.parse_args()
    root = Path("artifacts/scania")
    s = json.loads((root / "selection.json").read_text())
    d = decision(
        json.loads((root / "validation.json").read_text()), s, a.min_recall, a.min_precision
    )
    import mlflow

    mlflow.set_tracking_uri(s["tracking_uri"])
    client = mlflow.MlflowClient()
    if d["accepted"]:
        client.set_registered_model_alias(s["name"], d["alias"], s["version"])
    client.set_model_version_tag(s["name"], s["version"], "validation_gate", json.dumps(d))
    Path("reports").mkdir(exist_ok=True)
    Path("reports/scania-promotion.json").write_text(json.dumps(d, indent=2), newline="\n")
    print(json.dumps(d, indent=2))


if __name__ == "__main__":
    main()
