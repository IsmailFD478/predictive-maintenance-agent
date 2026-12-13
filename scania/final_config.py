"""Frozen settings of the final evaluation of the C1 candidate.

Fixed before the final training and before any reading of the reserved vehicles; see
docs/SCANIA_GEL_EVALUATION_FINALE.md. Changing a value here after the final training or the
holdout preparation invalidates the final evaluation.
"""

from __future__ import annotations

from pathlib import Path

CANDIDATE = "C1"
SEED = 42  # no effect on C1 (early_stopping=False), recorded for provenance

# Decision threshold: median over the five fold models of the 0.90 quantile
# (numpy default, linear) of their out-of-fold C1 scores, i.e. a 10 % alert budget on the
# development data. Source: reports/scania-finalization-analysis.json,
# fold_thresholds["0.1"]["median"]. A target on development data, not a guaranteed share.
ALERT_BUDGET_DEV = 0.10
THRESHOLD = 0.657407128264385
FINALIZATION_REPORT = Path("reports/scania-finalization-analysis.json")

# Observation rule of the reserved vehicles: same as the development evaluation set
# (scania.construction.select_eval, one evaluable instant drawn per vehicle).
EVAL_SEED = 20261221

# Final metrics.
BOOTSTRAP = 2000
BOOTSTRAP_SEED = 20261223
CI = (2.5, 97.5)  # single estimate, no comparison
TOP = (0.05, 0.10, 0.20)

PREP = Path("data/processed/scania-dev-consolidated")
V2_PROTOCOL = Path("data/processed/scania-v2/protocol.json")
MODEL_DIR = Path("artifacts/scania-final-c1")
HOLDOUT_V1 = Path("data/processed/scania-holdout-v1")
DEV_CHECK = Path("reports/scania-holdout-v1-dev-check.json")
FINAL_REPORT = Path("reports/scania-final-evaluation.json")
FREEZE_DOC = Path("docs/SCANIA_GEL_EVALUATION_FINALE.md")
