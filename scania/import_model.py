"""Import the existing, versioned v1 model into another MLflow registry (e.g. Docker).

No retraining and no new metric: the exact ``.joblib`` registered on Windows is copied,
checked by SHA-256 before and after the transfer, and documented with its provenance.

* ``check``  : read-only checks on the source (local registry, DVC lock, file hash).
* ``import`` : copies the file into the destination registry, verifies the download,
  then writes a Docker selection. Idempotent; never assigns an alias; RESEARCH_ONLY.

The source registry is only read. The destination must differ from the source.
"""

from __future__ import annotations

import os

os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"
os.environ["DO_NOT_TRACK"] = "1"
os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"
import argparse
import hashlib
import json
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import joblib

EXPERIMENT = "scania-risk48-docker-import"
PROTECTED_OUT = (
    "artifacts/scania",
    "artifacts/scania-v2",
    "artifacts/scania-ablation",
    "artifacts/scania-final-c1",
)
REQUIRED_KEYS = {"model", "columns", "threshold"}


def sha256(path: Path) -> str:
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def normalize_uri(uri: str) -> str:
    """Comparable form of a tracking URI (absolute path for SQLite, lower-case otherwise)."""
    if uri.startswith("sqlite:///"):
        return "sqlite:///" + Path(uri[len("sqlite:///") :]).resolve().as_posix().lower()
    return uri.rstrip("/").lower()


def pinned_version(package: str, lock: Path = Path("scania/requirements.lock")) -> str | None:
    if not lock.exists():
        return None
    for line in lock.read_text().splitlines():
        if line.lower().startswith(package.lower() + "=="):
            return line.split("==", 1)[1].strip()
    return None


def dvc_check(lock: Path, out: str, folder: Path) -> dict:
    """Compare the DVC lock hash of ``out`` with the folder on disk (if dvc_data exists)."""
    import yaml

    stages = yaml.safe_load(lock.read_text())["stages"].values()
    expected = next((o["md5"] for s in stages for o in s.get("outs", []) if o["path"] == out), None)
    if expected is None:
        raise ValueError(f"{out} is not an output of {lock}")
    try:
        from dvc_data.hashfile.hash_info import HashInfo
        from dvc_data.hashfile.meta import Meta
        from dvc_data.hashfile.tree import Tree
    except ImportError:
        return {"dvc_lock_md5": expected, "dvc_verified": "dvc_data_unavailable"}
    tree = Tree()
    for f in sorted(p for p in folder.iterdir() if p.is_file()):
        digest = hashlib.md5(f.read_bytes()).hexdigest()
        tree.add((f.name,), Meta(size=f.stat().st_size), HashInfo("md5", digest))
    tree.digest()
    actual = tree.hash_info.value
    if actual != expected:
        raise ValueError(f"DVC mismatch for {out}: lock {expected}, disk {actual}")
    return {"dvc_lock_md5": expected, "dvc_verified": "true"}


def git_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def download(uri: str, run_id: str, artifact_path: str, folder: str) -> Path:
    import mlflow

    return Path(
        mlflow.artifacts.download_artifacts(
            run_id=run_id, artifact_path=artifact_path, dst_path=folder, tracking_uri=uri
        )
    )


def check_bundle(path: Path) -> dict:
    bundle = joblib.load(path)
    if not isinstance(bundle, dict) or not set(bundle) >= REQUIRED_KEYS:
        raise ValueError("Unexpected model bundle")
    return bundle


def source_provenance(
    selection_path: Path,
    source_dir: Path,
    dvc_lock: Path | None = None,
    lock_out: str = "artifacts/scania",
) -> dict:
    """Read-only checks of the source model. Raises on any inconsistency."""
    from mlflow import MlflowClient

    sel = json.loads(Path(selection_path).read_text())
    uri = sel["tracking_uri"]
    client = MlflowClient(tracking_uri=uri)
    version = client.get_model_version(sel["name"], str(sel["version"]))
    if version.run_id != sel["run_id"]:
        raise ValueError("Source registry version does not point to the selected run")
    local = Path(source_dir) / Path(sel["artifact_path"]).name
    digest = sha256(local)
    with tempfile.TemporaryDirectory() as tmp:
        registered = download(uri, sel["run_id"], sel["artifact_path"], tmp)
        if sha256(registered) != digest:
            raise ValueError("Local file differs from the registered source artifact")
    bundle = check_bundle(local)
    metrics = client.get_run(sel["run_id"]).data.metrics
    import sklearn

    prov = {
        "source_tracking_uri": uri,
        "source_model": sel["name"],
        "source_version": str(sel["version"]),
        "source_run_id": sel["run_id"],
        "source_artifact_path": sel["artifact_path"],
        "source_file": local.as_posix(),
        "source_sha256": digest,
        "source_bytes": local.stat().st_size,
        "threshold": float(bundle["threshold"]),
        "n_columns": len(bundle["columns"]),
        "sklearn_runtime": sklearn.__version__,
        "sklearn_pinned": pinned_version("scikit-learn"),
        "git_commit": git_commit(),
        # Recorded on the source run; copied as-is, never recomputed here.
        "metrics_copied_from_source": {
            k: v for k, v in sorted(metrics.items()) if k.startswith("validation_")
        },
    }
    if prov["sklearn_pinned"] and prov["sklearn_pinned"] != prov["sklearn_runtime"]:
        raise ValueError("scikit-learn differs from the pinned version used by Docker")
    if dvc_lock is not None:
        prov.update(dvc_check(Path(dvc_lock), lock_out, Path(source_dir)))
    return prov


def _tags(prov: dict) -> dict[str, str]:
    tags = {
        k: str(v) for k, v in prov.items() if k != "metrics_copied_from_source" and v is not None
    }
    tags.update(
        {
            "copied_source_metric." + k: repr(v)
            for k, v in prov["metrics_copied_from_source"].items()
        }
    )
    tags.update(
        {
            "status": "RESEARCH_ONLY",
            "import_kind": "copy_of_existing_model_no_retraining",
            "metrics_computed_during_import": "none",
        }
    )
    return tags


def _find_verified(client, name: str, digest: str):
    for v in client.search_model_versions(f"name='{name}'"):
        if v.tags.get("source_sha256") == digest and v.tags.get("import_verified") == "true":
            return v
    return None


def import_model(
    prov: dict,
    target_uri: str,
    out_dir: Path,
    selection_uri: str,
    replace_selection: bool = False,
) -> dict:
    """Copy the checked source model into ``target_uri`` and write a selection for it."""
    from mlflow import MlflowClient
    from mlflow.exceptions import MlflowException

    from scania.train import load_version

    if normalize_uri(target_uri) == normalize_uri(prov["source_tracking_uri"]):
        raise ValueError("Destination registry must differ from the read-only source")
    out_dir = Path(out_dir)
    if out_dir.resolve() in {Path(p).resolve() for p in PROTECTED_OUT}:
        raise ValueError(f"Refusing to write a selection into {out_dir}")
    selection_file = out_dir / "selection.json"
    previous = json.loads(selection_file.read_text()) if selection_file.exists() else None
    if (
        previous is not None
        and not replace_selection
        and previous.get("provenance", {}).get("source_sha256") != prov["source_sha256"]
    ):
        raise FileExistsError(f"{selection_file} exists for another model; see --replace-selection")

    name = prov["source_model"]
    fname = Path(prov["source_artifact_path"]).name
    client = MlflowClient(tracking_uri=target_uri)
    version = _find_verified(client, name, prov["source_sha256"])
    reused = version is not None
    if not reused:
        experiment = client.get_experiment_by_name(EXPERIMENT)
        exp_id = experiment.experiment_id if experiment else client.create_experiment(EXPERIMENT)
        tags = _tags(prov)
        run = client.create_run(exp_id, run_name="import-" + prov["source_run_id"], tags=tags)
        client.log_artifact(run.info.run_id, prov["source_file"], artifact_path="model")
        client.set_terminated(run.info.run_id)
        try:
            client.get_registered_model(name)
        except MlflowException:
            client.create_registered_model(name, tags={"status": "RESEARCH_ONLY"})
        version = client.create_model_version(
            name, source=f"runs:/{run.info.run_id}/model", run_id=run.info.run_id, tags=tags
        )
    number = str(version.version)  # whatever the destination registry returned

    with tempfile.TemporaryDirectory() as tmp:
        copy = download(target_uri, version.run_id, "model/" + fname, tmp)
        if sha256(copy) != prov["source_sha256"]:
            client.set_model_version_tag(name, number, "import_verified", "false")
            raise ValueError("Downloaded artifact hash differs from the source")
    bundle = load_version(
        {
            "name": name,
            "version": number,
            "run_id": version.run_id,
            "artifact_path": "model/" + fname,
            "tracking_uri": target_uri,
        }
    )
    if (
        float(bundle["threshold"]) != prov["threshold"]
        or len(bundle["columns"]) != prov["n_columns"]
    ):
        raise ValueError("Loaded bundle differs from the source")
    client.set_model_version_tag(name, number, "import_verified", "true")

    selection = {
        "name": name,
        "version": number,
        "run_id": version.run_id,
        "artifact_path": "model/" + fname,
        "tracking_uri": selection_uri,
        "status": "RESEARCH_ONLY",
        "alias": None,
        "provenance": {k: v for k, v in prov.items() if k != "metrics_copied_from_source"},
        "metrics_copied_from_source": prov["metrics_copied_from_source"],
        "metrics_computed_during_import": None,
        "import_verified_sha256": prov["source_sha256"],
    }
    comparable = {k: v for k, v in (previous or {}).items() if k != "imported_at"}
    if previous is not None and comparable == selection:
        return {**previous, "reused_version": reused, "selection_unchanged": True}
    if previous is not None and not replace_selection:
        raise FileExistsError(f"{selection_file} differs; rerun with --replace-selection")
    selection["imported_at"] = datetime.now(UTC).isoformat()
    out_dir.mkdir(parents=True, exist_ok=True)
    if previous is not None:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        selection_file.replace(out_dir / f"selection.previous-{stamp}.json")
    tmp_file = out_dir / "selection.json.tmp"
    tmp_file.write_text(json.dumps(selection, indent=2), newline="\n")
    tmp_file.replace(selection_file)
    return {**selection, "reused_version": reused, "selection_unchanged": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=["check", "import"])
    parser.add_argument(
        "--source-selection", type=Path, default=Path("artifacts/scania/selection.json")
    )
    parser.add_argument("--source-dir", type=Path, default=Path("artifacts/scania"))
    parser.add_argument("--dvc-lock", type=Path, default=Path("dvc.lock"))
    parser.add_argument(
        "--lock-out", default="artifacts/scania", help="DVC output holding the source model"
    )
    parser.add_argument("--target-uri", default="http://localhost:5003")
    parser.add_argument("--selection-uri", default="http://mlflow:5000")
    parser.add_argument("--out", type=Path, default=Path("artifacts/scania-docker"))
    parser.add_argument("--replace-selection", action="store_true")
    args = parser.parse_args()
    provenance = source_provenance(
        args.source_selection, args.source_dir, args.dvc_lock, args.lock_out
    )
    if args.step == "check":
        print(json.dumps(provenance, indent=2))
    else:
        result = import_model(
            provenance, args.target_uri, args.out, args.selection_uri, args.replace_selection
        )
        print(json.dumps(result, indent=2))
