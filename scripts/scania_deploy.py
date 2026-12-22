"""One-command isolated SCANIA deployment."""

import argparse
import hashlib
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import psutil
import yaml

from scania.import_model import import_model
from scania.replay import demo_fleet, development_fleet, reserved_ids
from scania.restore import local_source
from scripts.scania_deploy_bundle import (
    COUNTS_MARK,
    RUL_META_SHA256,
    STAGE_MARK,
    STAGES,
    install_bundle,
    verified_rul,
)
from scripts.scania_tokens import set_var

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "artifacts/deployment"
PROJECT = "scania-deployment-hind"
IMAGE = "scania-deployment:local"

PORTS = {
    "mosquitto": (11883, 1883),
    "timescaledb": (15433, 5432),
    "grafana": (13000, 3000),
    "mlflow": (15001, 5000),
    "scania-api": (18002, 8000),
}


def run(*args, capture=False, env=None):
    result = subprocess.run(args, check=True, text=True, capture_output=capture, env=env)
    return result.stdout.strip() if capture else None


def stage(label):
    """Annonce le début d'une étape réelle (lue par l'installateur graphique)."""
    print(f"{STAGE_MARK} {STAGES.index(label) + 1}/{len(STAGES)} {label}", flush=True)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(path, algorithm):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def memory_check():
    require(
        psutil.virtual_memory().available > 1536 * 1024**2,
        "Insufficient memory. Stop another stack without deleting its volumes.",
    )


def verify_inputs(vehicle_count=6, seed=7):
    local_source("c1")
    require(
        digest("data/processed/scania-v2/protocol.json", "md5")
        == "3b081a200eec26408c55dc6aecc27010",
        "Invalid protocol",
    )
    require(
        digest("data/processed/scania-demo/manifest.json", "sha256")
        == "1fe65cd4f48640bb71d964415ff1db0da8c13af7b51b060c0fb3eb2665d74173",
        "Invalid demo manifest",
    )
    require(
        digest("data/raw/scania/train_specifications.csv", "sha256")
        == "47cc9a67aee19d5e2ee8620fe8e467490b2125bacc7787ce781ce9f3c1f0c38f",
        "Invalid specifications",
    )
    rows, vehicles = demo_fleet()
    require(
        len(vehicles) == 6 and not ({v["vehicle_id"] for v in vehicles} & reserved_ids()),
        "Invalid demonstration fleet",
    )
    if vehicle_count > 6:
        extra, selected = development_fleet(
            vehicle_count - 6, seed, {v["vehicle_id"] for v in vehicles}
        )
        vehicles += selected
        return len(vehicles), len(rows) + len(extra)
    return len(vehicles), len(rows)


def prepare():
    existing = run(
        "docker",
        "ps",
        "-aq",
        "--filter",
        f"label=com.docker.compose.project={PROJECT}",
        capture=True,
    )

    if not STATE.exists():
        volumes = run(
            "docker",
            "volume",
            "ls",
            "-q",
            "--filter",
            f"label=com.docker.compose.project={PROJECT}",
            capture=True,
        )
        require(not existing and not volumes, "Existing deployment project")

        for port, _ in PORTS.values():
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", port))

        STATE.mkdir(parents=True)
        (STATE / "project.txt").write_text(PROJECT, encoding="utf-8")

        env = Path(".env.example").read_text(encoding="utf8")
        values = {
            "POSTGRES_DB": "scania_deployment",
            "POSTGRES_PASSWORD": secrets.token_hex(24),
            "GRAFANA_ADMIN_PASSWORD": secrets.token_hex(24),
            "POSTGRES_PORT": "15433",
            "MQTT_PORT": "11883",
            "GRAFANA_PORT": "13000",
            "MLFLOW_PORT": "15001",
            "SCANIA_API_PORT": "18002",
            "MLFLOW_TRACKING_URI": "http://127.0.0.1:15001",
        }

        for key, value in values.items():
            env = set_var(env, key, value)

        (STATE / ".env").write_text(env, encoding="utf8")

        subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts/scania_tokens.py"),
                "--approver",
                "RESPONSABLE_MAINTENANCE",
            ],
            cwd=STATE,
            check=True,
        )

    for filename in [".env", ".scania-approver-token"]:
        require((STATE / filename).is_file(), f"Missing {filename}")

    for container in existing.splitlines():
        working_dir = run(
            "docker",
            "inspect",
            "--format",
            '{{index .Config.Labels "com.docker.compose.project.working_dir"}}',
            container,
            capture=True,
        )
        require(
            Path(working_dir).resolve() == ROOT,
            "Another workspace owns this Docker project",
        )

    services = yaml.safe_load(Path("docker-compose.yml").read_text(encoding="utf8"))["services"]

    lines = ["services:"]

    for name, service in services.items():
        changes = []

        if "build" in service:
            changes.append(f"image: {IMAGE}")

        if "env_file" in service:
            changes.append("env_file: !override [./artifacts/deployment/.env]")

        if name in PORTS:
            host, internal = PORTS[name]
            changes.append(f'ports: !override ["127.0.0.1:{host}:{internal}"]')

        if name == "mlflow":
            changes.append('environment: {MLFLOW_SERVER_ENABLE_JOB_EXECUTION: "false"}')
            changes.append("command: " + json.dumps(service["command"] + ["--workers=1"]))

        if changes:
            lines.append(f"  {name}:")
            lines.extend("    " + change for change in changes)

    (STATE / "override.yaml").write_text("\n".join(lines) + "\n", encoding="utf8")


def tolerant_output():
    """MLflow prints emojis that a redirected Windows output (cp1252) cannot encode."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")


def main():
    global PROJECT, IMAGE

    tolerant_output()

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--project", default=PROJECT)
    parser.add_argument("--vehicles", type=int, choices=(6, 26, 100), default=6)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    if not re.fullmatch(r"scania-deployment-[a-z0-9-]+", args.project):
        parser.error("Invalid deployment project name")

    PROJECT = args.project
    revision = run("git", "rev-parse", "--short=12", "HEAD", capture=True)
    dirty = bool(run("git", "status", "--porcelain", capture=True))
    IMAGE = f"scania-deployment:{revision}{'-dirty' if dirty else ''}"

    stage("Fichiers du paquet")
    if args.bundle:
        installed = install_bundle(ROOT, args.bundle.resolve())
        print(f"Verified bundle: {installed} files installed")

    marker = STATE / "project.txt"

    if marker.exists():
        require(marker.read_text().strip() == PROJECT, "Project mismatch")
    elif STATE.exists():
        require(
            PROJECT == "scania-deployment-hind",
            "Existing workspace requires its original project name",
        )

    os.chdir(ROOT)
    stage("Mémoire et entrées")
    memory_check()
    expected_vehicles, expected_readouts = verify_inputs(args.vehicles, args.seed)
    stage("Configuration locale")
    prepare()
    marker.write_text(PROJECT, encoding="utf-8")

    env = dict(os.environ)

    for line in (STATE / ".env").read_text().splitlines():
        if "=" in line and not line.startswith("#"):
            env.pop(line.split("=", 1)[0], None)

    for key in ["COMPOSE_PROJECT_NAME", "COMPOSE_FILE", "COMPOSE_PROFILES"]:
        env.pop(key, None)

    dc = [
        "docker",
        "compose",
        "-p",
        PROJECT,
        "--env-file",
        str(STATE / ".env"),
        "-f",
        "docker-compose.yml",
        "-f",
        str(STATE / "override.yaml"),
    ]

    def compose(*args, capture=False):
        return run(*dc, *args, capture=capture, env=env)

    compose("config", "--quiet")

    # Each registry owns its selection. Preserve selections of other local stacks.
    services = yaml.safe_load(Path("docker-compose.yml").read_text(encoding="utf8"))["services"]
    model_override = STATE / "model.yaml"
    lines = ["services:"]
    for name in ("scania-api", "scania-scorer"):
        mounts = [
            "./artifacts/deployment/c1:/models:ro" if v.endswith(":/models:ro") else v
            for v in services[name]["volumes"]
        ]
        lines.extend([f"  {name}:", "    volumes: !override " + json.dumps(mounts)])
    model_override.write_text("\n".join(lines) + "\n", encoding="utf8")
    dc.extend(["-f", str(model_override)])

    # Dedicated override also works when deployment state predates RUL.
    if verified_rul(ROOT):
        optional = STATE / "rul.yaml"
        optional.write_text(
            yaml.safe_dump(
                {
                    "services": {
                        "scania-api": {
                            "environment": {
                                "SCANIA_RUL_DIR": "/rul",
                                "SCANIA_RUL_META_SHA256": RUL_META_SHA256,
                            },
                            "volumes": ["./artifacts/scania-rul:/rul:ro"],
                        }
                    }
                }
            ),
            encoding="utf8",
        )
        dc.extend(["-f", str(optional)])
    else:
        print("Optional RUL unavailable or invalid; C1 remains available.")

    stage("Image Docker")
    run("docker", "build", "-t", IMAGE, ".", env=env)

    stage("Registre MLflow")
    compose("up", "-d", "--no-build", "--wait", "mlflow")

    memory_check()

    stage("Import du modèle C1")
    import_model(
        local_source("c1"),
        "http://127.0.0.1:15001",
        STATE / "c1",
        "http://mlflow:5000",
    )

    stage("Démarrage des services")
    compose("up", "-d", "--no-build", "--wait", "--wait-timeout", "300")

    memory_check()

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    with opener.open("http://127.0.0.1:18002/health", timeout=15) as response:
        health = json.load(response)

    require(
        health["sha256_verified"] and health["model_name"] == "scania-risk48-c1-final",
        "API model verification failed",
    )

    def counts():
        result = compose(
            "exec",
            "-T",
            "timescaledb",
            "psql",
            "-U",
            "pm_user",
            "-d",
            "scania_deployment",
            "-tA",
            "-c",
            "SELECT (SELECT count(*) FROM scania_vehicles),"
            "(SELECT count(*) FROM scania_readouts),"
            "(SELECT count(*) FROM scania_risk);",
            capture=True,
        )
        return tuple(map(int, result.split("|")))

    stage("Relevés et scores")
    if counts() != (expected_vehicles, expected_readouts, expected_readouts):
        replay_args = ["--development", str(args.vehicles - 6), "--seed", str(args.seed)]
        compose(
            "--profile",
            "replay",
            "run",
            "--rm",
            "--no-deps",
            "scania-replay",
            "python",
            "-m",
            "scania.replay",
            "--speed",
            "0",
            *replay_args,
        )

    deadline = time.monotonic() + 240

    while time.monotonic() < deadline:
        measured = counts()
        print(COUNTS_MARK, *measured, expected_readouts, flush=True)
        if measured == (expected_vehicles, expected_readouts, expected_readouts):
            break
        time.sleep(5)

    require(
        counts() == (expected_vehicles, expected_readouts, expected_readouts),
        f"Incomplete pipeline: {counts()}",
    )

    stage("Contrôles finaux")
    with opener.open("http://127.0.0.1:13000/api/health", timeout=15) as response:
        require(json.load(response)["database"] == "ok", "Grafana unavailable")

    compose("ps")

    print("VEHICLES, READOUTS, SCORES:", counts())
    print("Frontend: http://127.0.0.1:18002/ui")
    print("Grafana:  http://127.0.0.1:13000")
    print("MLflow:   http://127.0.0.1:15001")
    print("SCANIA_DEPLOYMENT_READY")


if __name__ == "__main__":
    main()
