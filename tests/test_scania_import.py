"""Import of an existing model between two temporary MLflow registries (never the real ones)."""

import json
from pathlib import Path

import joblib
import mlflow
import numpy as np
import pytest
from mlflow import MlflowClient
from sklearn.dummy import DummyClassifier

import scania.import_model as im


@pytest.fixture
def env(tmp_path, monkeypatch):
    from mlflow.telemetry.utils import is_telemetry_disabled

    assert is_telemetry_disabled()
    monkeypatch.chdir(tmp_path)  # default artifact roots stay inside tmp_path
    previous = mlflow.get_tracking_uri()
    src_uri = "sqlite:///" + (tmp_path / "source.db").as_posix()
    dst_uri = "sqlite:///" + (tmp_path / "docker.db").as_posix()
    source_dir = tmp_path / "artifacts" / "scania"
    source_dir.mkdir(parents=True)
    model = DummyClassifier(strategy="prior").fit(np.zeros((4, 1)), [0, 1, 0, 0])
    bundle = {"model": model, "columns": ["s__last"], "threshold": 0.93}
    joblib.dump(bundle, source_dir / "gradient.joblib")
    client = MlflowClient(tracking_uri=src_uri)
    exp = client.create_experiment("scania-risk48")
    run = client.create_run(exp)
    client.log_artifact(run.info.run_id, str(source_dir / "gradient.joblib"), "model")
    client.log_metric(run.info.run_id, "validation_average_precision", 0.0723)
    client.log_metric(run.info.run_id, "test_average_precision", 0.05)
    client.set_terminated(run.info.run_id)
    client.create_registered_model("scania-risk48")
    v = client.create_model_version(
        "scania-risk48", f"runs:/{run.info.run_id}/model", run.info.run_id
    )
    selection = {
        "name": "scania-risk48",
        "version": str(v.version),
        "run_id": run.info.run_id,
        "artifact_path": "model/gradient.joblib",
        "tracking_uri": src_uri,
    }
    (source_dir / "selection.json").write_text(json.dumps(selection))
    yield {
        "src": src_uri,
        "dst": dst_uri,
        "source_dir": source_dir,
        "out": tmp_path / "artifacts" / "scania-docker",
        "selection": source_dir / "selection.json",
    }
    mlflow.set_tracking_uri(previous)


def snapshot(folder: Path) -> dict:
    return {p.name: im.sha256(p) for p in folder.iterdir()}


def test_check_is_read_only_and_detects_tampering(env):
    before = snapshot(env["source_dir"])
    prov = im.source_provenance(env["selection"], env["source_dir"])
    assert prov["source_sha256"] == before["gradient.joblib"]
    assert prov["metrics_copied_from_source"] == {"validation_average_precision": 0.0723}
    assert snapshot(env["source_dir"]) == before
    with (env["source_dir"] / "gradient.joblib").open("ab") as f:
        f.write(b"tampered")
    with pytest.raises(ValueError, match="differs from the registered"):
        im.source_provenance(env["selection"], env["source_dir"])


def test_import_uses_returned_version_is_idempotent_and_has_no_alias(env):
    dst = MlflowClient(tracking_uri=env["dst"])
    # An unrelated earlier version: the import must not assume version 1.
    exp = dst.create_experiment("other")
    other = dst.create_run(exp)
    dst.create_registered_model("scania-risk48")
    dst.create_model_version("scania-risk48", f"runs:/{other.info.run_id}/x", other.info.run_id)
    before = snapshot(env["source_dir"])
    prov = im.source_provenance(env["selection"], env["source_dir"])

    first = im.import_model(prov, env["dst"], env["out"], "http://mlflow:5000")
    assert first["version"] == "2" and not first["reused_version"]
    sel = json.loads((env["out"] / "selection.json").read_text())
    assert sel["tracking_uri"] == "http://mlflow:5000"
    assert sel["status"] == "RESEARCH_ONLY" and sel["alias"] is None
    assert sel["provenance"]["source_run_id"] == json.loads(env["selection"].read_text())["run_id"]
    assert sel["metrics_copied_from_source"] == {"validation_average_precision": 0.0723}
    assert sel["metrics_computed_during_import"] is None
    version = dst.get_model_version("scania-risk48", "2")
    assert version.tags["import_verified"] == "true"
    assert version.tags["metrics_computed_during_import"] == "none"
    assert dst.get_run(version.run_id).data.metrics == {}
    assert dst.get_registered_model("scania-risk48").aliases == {}

    again = im.import_model(prov, env["dst"], env["out"], "http://mlflow:5000")
    assert again["reused_version"] and again["selection_unchanged"]
    assert len(dst.search_model_versions("name='scania-risk48'")) == 2
    assert snapshot(env["source_dir"]) == before
    src = MlflowClient(tracking_uri=env["src"])
    assert len(src.search_model_versions("name='scania-risk48'")) == 1


def test_refuses_same_registry_and_protected_output(env):
    prov = im.source_provenance(env["selection"], env["source_dir"])
    with pytest.raises(ValueError, match="differ"):
        im.import_model(prov, env["src"], env["out"], "http://mlflow:5000")
    with pytest.raises(ValueError, match="Refusing"):
        im.import_model(prov, env["dst"], Path("artifacts/scania"), "http://mlflow:5000")


def test_hash_mismatch_after_download_writes_no_selection(env, monkeypatch, tmp_path):
    prov = im.source_provenance(env["selection"], env["source_dir"])
    fake = tmp_path / "fake.joblib"
    fake.write_bytes(b"not the model")
    real = im.download
    monkeypatch.setattr(
        im, "download", lambda uri, *a: fake if uri == env["dst"] else real(uri, *a)
    )
    with pytest.raises(ValueError, match="hash differs"):
        im.import_model(prov, env["dst"], env["out"], "http://mlflow:5000")
    assert not (env["out"] / "selection.json").exists()
    v = MlflowClient(tracking_uri=env["dst"]).get_model_version("scania-risk48", "1")
    assert v.tags["import_verified"] == "false"


def test_existing_docker_selection_needs_explicit_replacement(env):
    prov = im.source_provenance(env["selection"], env["source_dir"])
    env["out"].mkdir(parents=True)
    other = {"name": "x", "provenance": {"source_sha256": "other"}}
    (env["out"] / "selection.json").write_text(json.dumps(other))
    with pytest.raises(FileExistsError):
        im.import_model(prov, env["dst"], env["out"], "http://mlflow:5000")
    assert json.loads((env["out"] / "selection.json").read_text()) == other
    im.import_model(prov, env["dst"], env["out"], "http://mlflow:5000", replace_selection=True)
    kept = list(env["out"].glob("selection.previous-*.json"))
    assert len(kept) == 1 and json.loads(kept[0].read_text()) == other


def test_final_c1_folder_is_protected(env):
    prov = im.source_provenance(env["selection"], env["source_dir"])
    with pytest.raises(ValueError, match="Refusing"):
        im.import_model(prov, env["dst"], Path("artifacts/scania-final-c1"), "http://mlflow:5000")


def test_dvc_check_uses_the_named_lock_output(env, tmp_path):
    """C1 import: the source folder is checked against its own DVC output, not V1's."""
    import yaml

    pytest.importorskip("dvc_data")
    lock = tmp_path / "dvc.lock"

    def write(md5):
        out = {"path": "artifacts/scania-final-c1", "md5": md5}
        lock.write_text(yaml.safe_dump({"schema": "2.0", "stages": {"s": {"outs": [out]}}}))

    write("0" * 32 + ".dir")
    with pytest.raises(ValueError, match="DVC mismatch") as e:
        im.source_provenance(env["selection"], env["source_dir"], lock, "artifacts/scania-final-c1")
    actual = str(e.value).rsplit("disk ", 1)[1]
    write(actual)
    prov = im.source_provenance(
        env["selection"], env["source_dir"], lock, "artifacts/scania-final-c1"
    )
    assert prov["dvc_verified"] == "true" and prov["dvc_lock_md5"] == actual
    with pytest.raises(ValueError, match="not an output"):
        im.source_provenance(env["selection"], env["source_dir"], lock)  # default V1 output


def test_cli_exposes_lock_out():
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    r = subprocess.run(
        [sys.executable, "-m", "scania.import_model", "--help"],
        capture_output=True,
        text=True,
        cwd=root,
        check=True,
    )
    assert "--lock-out" in r.stdout
