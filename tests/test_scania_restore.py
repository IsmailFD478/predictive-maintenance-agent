"""Checks independent of private data and registries."""

import json
from pathlib import Path

import pytest

from scania import restore


def test_tampered_v1_selection_fails_before_load(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = Path(restore.V1)
    folder.mkdir(parents=True)
    (folder / "selection.json").write_text("{}")
    monkeypatch.setattr(restore.im, "check_bundle", lambda _: pytest.fail("deserialized"))
    with pytest.raises(ValueError, match="selection.json"):
        restore.local_source("v1")


def test_c1_requires_matching_historical_run(tmp_path, monkeypatch):
    sel = json.loads(Path("config/scania/selection-c1-final.json").read_bytes())
    reference = Path("reports/scania-c1-docker-source-check.json").read_bytes()
    monkeypatch.chdir(tmp_path)
    Path("config/scania").mkdir(parents=True)
    Path("reports").mkdir()
    Path("reports/scania-c1-docker-source-check.json").write_bytes(reference)
    sel["run_id"] = "other"
    Path("config/scania/selection-c1-final.json").write_text(json.dumps(sel))
    monkeypatch.setattr(restore, "verify", lambda *_: None)
    monkeypatch.setattr(restore.im, "check_bundle", lambda _: pytest.fail("deserialized"))
    with pytest.raises(ValueError, match="run_id"):
        restore.local_source("c1")
