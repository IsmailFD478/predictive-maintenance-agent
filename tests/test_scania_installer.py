"""Installer guards that must work before a private package is written."""

import hashlib
import json
from zipfile import ZipFile

import pytest

from scripts import scania_deploy_bundle as bundles
from scripts import scania_installer as installer


def test_verify_before_write_and_preserve_existing(tmp_path, monkeypatch):
    manifest = json.dumps(
        {"vehicles": [{"vehicle_id": 42, "payload_sha256": hashlib.sha256(b"row").hexdigest()}]}
    ).encode()
    monkeypatch.setattr(
        bundles,
        "PINNED",
        {bundles.MANIFEST: ("sha256", hashlib.sha256(manifest).hexdigest())},
    )
    package = tmp_path / "private.zip"
    with ZipFile(package, "w") as archive:
        archive.writestr(bundles.MANIFEST, manifest)
        archive.writestr("data/processed/scania-demo/vehicles/42.json", b"row")
    root = tmp_path / "checkout"
    assert installer.verify_package(root, package) == "C1 (6 véhicules)"
    assert not root.exists()
    assert bundles.install_bundle(root, package) == 2
    assert bundles.install_bundle(root, package) == 0
    target = root / "data/processed/scania-demo/vehicles/42.json"
    target.write_bytes(b"other")
    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        installer.verify_package(root, package)
    assert target.read_bytes() == b"other"


def test_invalid_bundle_rejected_without_writing(tmp_path):
    package = tmp_path / "invalid.zip"
    with ZipFile(package, "w") as archive:
        archive.writestr("../escape", b"bad")
    root = tmp_path / "checkout"
    with pytest.raises(ValueError, match="Missing deployment bundle entry"):
        installer.verify_package(root, package)
    assert not root.exists()


def test_compose_only_controls_its_own_project(tmp_path):
    with pytest.raises(RuntimeError, match="Aucun déploiement"):
        installer.compose_command(tmp_path)
    state = tmp_path / "artifacts/deployment"
    state.mkdir(parents=True)
    (state / "project.txt").write_text("some-other-stack")
    with pytest.raises(RuntimeError, match="Aucun déploiement"):
        installer.compose_command(tmp_path)
    (state / "project.txt").write_text(installer.PROJECT)
    command = installer.compose_command(tmp_path)
    assert command[:4] == ["docker", "compose", "-p", installer.PROJECT]
    assert "down" not in command
    assert "-v" not in command


def test_launcher_keeps_locked_dependencies_and_explicit_project(tmp_path):
    command = installer.deployment_command(tmp_path, tmp_path / "private.zip")
    assert command[:3] == ["uv", "run", "--frozen"]
    assert command[command.index("--project") + 1] == installer.PROJECT
    assert command[command.index("--bundle") + 1] == str((tmp_path / "private.zip").resolve())
