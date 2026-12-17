"""Restore the two frozen SCANIA bundles without opening the historical registry."""

import argparse
import json
import sys
from pathlib import Path

from scania import import_model as im

ROOT = Path("artifacts/scania-team")
BASE = "6bc88d36e915073bcce57c85649edb4c760a447a"
V1 = "artifacts/scania"
C1 = "artifacts/scania-final-c1"


def verify(path: Path, expected: str) -> None:
    actual = im.sha256(path)
    if actual != expected:
        raise ValueError(f"{path}: expected {expected}, got {actual}")


def local_source(key: str) -> dict:
    """Use pinned independent references for the files from release 6bc88d3."""
    import sklearn

    if key == "v1":
        folder = V1
        lock = Path("dvc.lock")
        selection = Path(V1, "selection.json")
        verify(selection, "50fb1ca1175c0d027ca19ef1e0b7c33dd12f97aec6cea7649ae93ffe1f80c769")
        historical = Path("artifacts/scania-docker/selection.json")
        verify(historical, "c0af10af13cad4c8894a3722effb4a5cba23358574f5ca2ed7375363563b15ab")
        reference = json.loads(historical.read_bytes())["provenance"]
    elif key == "c1":
        folder = C1
        lock = Path("pipelines/scania-final/dvc.lock")
        selection = Path("config/scania/selection-c1-final.json")
        verify(
            Path(C1, "metadata.json"),
            "02518ffcd897d39f33d9bfcaba593c274f3512c64eb1ea148dd6575b6c068af7",
        )
        reference = json.loads(Path("reports/scania-c1-docker-source-check.json").read_bytes())
    else:
        raise ValueError(key)
    sel = json.loads(selection.read_bytes())
    if sel["status"] != "RESEARCH_ONLY" or sel.get("alias") is not None:
        raise ValueError("Unexpected status or alias")
    for field in ("name", "version", "run_id", "tracking_uri", "artifact_path"):
        if sel[field] != reference["source_" + ("model" if field == "name" else field)]:
            raise ValueError(f"Historical selection mismatch: {field}")
    path = Path(folder, Path(sel["artifact_path"]).name)
    if path.as_posix() != reference["source_file"]:
        raise ValueError("Source path mismatch")
    for field in ("threshold", "n_columns", "model_sha256"):
        expected = reference["source_sha256" if field == "model_sha256" else field]
        if key == "c1" and sel[field] != expected:
            raise ValueError(f"Invalid C1 {field}")
    if sklearn.__version__ != reference[
        "sklearn_pinned"
    ] or sklearn.__version__ != im.pinned_version("scikit-learn"):
        raise ValueError("Unexpected sklearn version")
    verify(path, reference["source_sha256"])
    dvc = im.dvc_check(lock, folder, Path(folder))
    if dvc["dvc_verified"] != "true" or dvc["dvc_lock_md5"] != reference["dvc_lock_md5"]:
        raise ValueError("DVC verification required (install dvc-data)")
    bundle = im.check_bundle(path)
    if (
        bundle["threshold"] != reference["threshold"]
        or len(bundle["columns"]) != reference["n_columns"]
    ):
        raise ValueError("Invalid threshold or column count")
    if key == "c1":
        from scania.final_model import columns_sha

        if (
            columns_sha(bundle["columns"])
            != json.loads(Path(C1, "metadata.json").read_bytes())["columns_sha256"]
        ):
            raise ValueError("C1 feature order mismatch")
    return {**reference, **dvc, "release_commit": BASE, "metrics_copied_from_source": {}}


def main() -> None:
    # MLflow prints Unicode run links even on redirected Windows CP1252 streams.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=["v1", "c1"])
    parser.add_argument("--docker", action="store_true")
    parser.add_argument(
        "--tracking-uri",
        help="registre MLflow commun du projet (ex. http://localhost:5001) ; la sélection "
        "est écrite dans artifacts/scania-team/mlflow/<modèle>/",
    )
    args = parser.parse_args()
    prov = local_source(args.model)
    if args.tracking_uri:
        target, folder, selection_uri = args.tracking_uri, "mlflow", args.tracking_uri
    elif args.docker:
        target, folder, selection_uri = "http://127.0.0.1:5003", "docker", "http://mlflow:5000"
    else:
        target = "sqlite:///" + (ROOT / "registry.db").resolve().as_posix()
        folder, selection_uri = "local", target
    out = ROOT / folder / args.model
    ROOT.mkdir(parents=True, exist_ok=True)
    result = im.import_model(prov, target, out, selection_uri)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
