"""Installer guards that must work before a private package is written."""

import hashlib
import json
import re
import sys
import time
from pathlib import Path
from zipfile import ZipFile

import pytest
import yaml

from scripts import scania_deploy_bundle as bundles
from scripts import scania_installer as installer

ROOT = Path(__file__).resolve().parents[1]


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


def feed(*lines):
    progress = installer.Progress()
    for line in lines:
        progress.feed(line)
    return progress


def test_progress_only_moves_with_launcher_output():
    total = len(bundles.STAGES)
    assert feed().fraction == 0
    assert feed("texte quelconque", "SCANIA_STAGED 9/9 x").fraction == 0
    build = feed("SCANIA_STAGE 4/9 Image Docker", "#9 [4/16] RUN uv sync --frozen")
    assert build.fraction == pytest.approx((3 + 3 / 16) / total)
    build.feed("#5 [2/16] WORKDIR /app")  # sortie tardive : la barre ne recule pas
    assert build.fraction == pytest.approx((3 + 3 / 16) / total)
    scores = feed("SCANIA_STAGE 8/9 Relevés et scores", "SCANIA_COUNTS 6 46 23 46")
    assert scores.fraction == pytest.approx(7.5 / total)
    assert scores.note == "46 relevés et 23 scores sur 46"
    last = feed("SCANIA_STAGE 9/9 Contrôles finaux", "VEHICLES, READOUTS, SCORES: (6, 46, 46)")
    assert last.counts == (6, 46, 46)
    assert last.fraction < 1 and not last.ready
    last.feed(installer.READY)
    assert last.ready and last.fraction == 1


def test_started_services_are_counted_once():
    progress = feed("SCANIA_STAGE 7/9 Démarrage des services")
    for _ in range(2):
        progress.feed(" Container projet-mlflow-1  Healthy")
    assert progress.within == pytest.approx(1 / 8)


def test_launcher_announces_every_stage_in_order(capsys):
    source = (ROOT / "scripts/scania_deploy.py").read_text(encoding="utf-8")
    assert tuple(re.findall(r'^\s+stage\("([^"]+)"\)', source, re.M)) == bundles.STAGES
    from scripts import scania_deploy

    scania_deploy.stage("Image Docker")
    assert capsys.readouterr().out == "SCANIA_STAGE 4/9 Image Docker\n"


@pytest.mark.parametrize(
    ("raw", "title"),
    [
        ("Missing deployment bundle entry: data/x.json", "Paquet non reconnu"),
        ("ValueError: Checksum mismatch: model.joblib", "Empreinte incorrecte"),
        ("File is not a zip file", "Archive illisible"),
        ("FileExistsError: Refusing to overwrite: C:\\DAI\\x.json", "Fichier différent"),
        ("RuntimeError: Insufficient memory. Stop another stack", "Mémoire insuffisante"),
        ("OSError: [WinError 10048] Only one usage", "Port déjà utilisé"),
        ("RuntimeError: Incomplete pipeline: (6, 46, 12)", "Traitement incomplet"),
        ("error during connect: docker_engine", "Docker ne répond pas"),
        ("inconnu\nValueError: cas imprévu\n", "L'opération n'a pas abouti"),
    ],
)
def test_errors_are_explained_in_french(raw, title):
    failure = installer.explain(raw)
    assert failure.title.startswith(title)
    assert failure.message and failure.advice
    assert "{x}" not in failure.message
    assert failure.detail == raw


def test_service_table_matches_compose_and_docker_output():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    permanent = {
        name
        for name, service in compose["services"].items()
        if "profiles" not in service and "healthcheck" in service
    }
    assert set(installer.SERVICES) == permanent
    rows = [
        {
            "Service": "scania-api",
            "State": "running",
            "Health": "healthy",
            "Status": "Up 2 minutes (healthy)",
            "Publishers": [{"PublishedPort": 18002}, {"PublishedPort": 0}],
        },
        {"Service": "grafana", "State": "running", "Health": "starting", "Status": "Up"},
        {"Service": "mlflow", "State": "exited", "Health": "", "Status": "Exited (1)"},
        {"Service": "db-init", "State": "exited", "Health": "", "Status": "Exited (0)"},
    ]
    by_line = installer.parse_services("\n".join(map(json.dumps, rows)))
    assert by_line == installer.parse_services(json.dumps(rows))
    states = {s.name: s for s in by_line}
    assert states["scania-api"].state == "healthy" and states["scania-api"].port == "18002"
    assert states["grafana"].state == "starting"
    assert states["mlflow"].state == "stopped"
    assert states["mosquitto"].state == "absent"
    assert "db-init" not in states


def test_failed_command_reports_code_and_real_output(tmp_path):
    lines = []
    script = "print('Relevés'); raise RuntimeError('Insufficient memory. x')"
    with pytest.raises(installer.CommandError, match=r"code 1.*Mémoire insuffisante"):
        installer.run_command([sys.executable, "-c", script], tmp_path, lines.append)
    assert "Relevés" in lines


def test_missing_tools_are_reported_with_a_remedy(tmp_path, monkeypatch):
    monkeypatch.setattr(installer.shutil, "which", lambda _name: None)
    checks = list(installer.iter_checks(tmp_path))
    assert [c.key for c in checks] == [key for key, _ in installer.CHECKS]
    assert not any(c.ok for c in checks)
    assert "uv.lock" in checks[-1].hint
    assert len(installer.check_prerequisites(tmp_path)) == len(checks)


@pytest.fixture
def window(tmp_path, monkeypatch):
    ui = pytest.importorskip("scripts.scania_installer_ui")
    import tkinter

    # Windows refuses a window from time to time: only a repeated refusal means "no screen".
    for _ in range(5):
        try:
            tkinter.Tk().destroy()
            break
        except tkinter.TclError:
            time.sleep(0.2)
    else:
        pytest.skip("aucun écran")
    monkeypatch.setattr(ui.core, "iter_checks", lambda _root: iter(()))
    window = ui.Installer(tmp_path)
    yield window, ui
    window.destroy()


def settle(window):
    deadline = time.monotonic() + 10
    window.update()
    while window.busy and time.monotonic() < deadline:
        window.update()
        time.sleep(0.01)
    assert not window.busy


def test_window_refuses_foreign_package_and_blocks_next_step(window, tmp_path):
    window, ui = window
    package = tmp_path / "autre.zip"
    with ZipFile(package, "w") as archive:
        archive.writestr("a.txt", "x")
    window.show(ui.PACKAGE)
    window.bundle_path.set(str(package))
    window.verify_package()
    settle(window)
    assert window.package is None
    assert window.next_button.instate(["disabled"])


def test_window_survives_display_errors(window, monkeypatch):
    window, ui = window

    def refuse(**_kwargs):
        raise ui.tk.TclError("image refusée")

    window.images.pop("running", None)
    monkeypatch.setattr(ui.tk, "PhotoImage", refuse)
    assert window.image("running") == ""
    assert "running" not in window.images  # retried at the next display

    show, calls = window._show_progress, []

    def broken_once():
        calls.append(1)
        if len(calls) == 2:
            raise ui.tk.TclError("affichage refusé")
        show()

    monkeypatch.setattr(window, "_show_progress", broken_once)
    monkeypatch.setattr(window, "report_callback_exception", lambda *_a: None)
    monkeypatch.setattr(
        ui.core, "restart", lambda _root, log: [log("SCANIA_STAGE 9/9 Contrôles")] * 3
    )
    window.restart_services()
    settle(window)
    assert len(calls) >= 2 and window.failure is not None


def test_window_success_requires_the_ready_line(window, monkeypatch):
    window, ui = window
    monkeypatch.setattr(ui.core, "restart", lambda _root, log: log("SCANIA_STAGE 9/9 Contrôles"))
    window.restart_services()
    settle(window)
    assert window.failure is not None and not window.progress.ready
    assert window.bar.cget("value") < 1
