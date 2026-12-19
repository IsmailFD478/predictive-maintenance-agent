"""Contrôles hors ligne des garde-fous et de la mesure de recette."""

import pytest

from scripts.scania_quality_windows import allowed_lines
from scripts.scania_windows_probe import summarize
from scripts.scania_windows_setup import main


def test_whitelist_checks_whole_first_field_before_decoding(tmp_path):
    csv = tmp_path / "sample.csv"
    csv.write_bytes(b"id,x\n40,\xff\n4,1\n14,2\n4,3\n")
    assert list(allowed_lines(csv, {b"4"})) == [(b"4", b"1\n"), (b"4", b"3\n")]


def test_latency_counts_and_interpolation():
    assert summarize([]) == {"n": 0}
    assert summarize([100, 10, 20]) == {
        "n": 3,
        "median_ms": 20.0,
        "p95_ms": 92.0,
        "max_ms": 100.0,
    }


def test_setup_preserves_existing_selection(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    selection = tmp_path / "artifacts/scania-team/mlflow/c1/selection.json"
    selection.parent.mkdir(parents=True)
    selection.write_text("{}")
    with pytest.raises(FileExistsError):
        main()
    assert selection.read_text() == "{}"
    assert not (tmp_path / "artifacts/asmaa-win").exists()


def test_setup_does_not_rotate_existing_environment(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "artifacts/asmaa-win"
    folder.mkdir(parents=True)
    env = folder / ".env"
    env.write_text("UNCHANGED")
    with pytest.raises(FileExistsError):
        main()
    assert env.read_text() == "UNCHANGED"
