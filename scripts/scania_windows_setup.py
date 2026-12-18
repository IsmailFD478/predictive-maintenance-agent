"""Préparer une seule recette locale sans réutiliser les secrets de l'équipe."""

import json
import secrets
import subprocess
import sys
from pathlib import Path

import yaml

from scripts.scania_tokens import set_var


def main() -> None:
    folder = Path("artifacts/asmaa-win")
    if Path("artifacts/scania-team/mlflow/c1/selection.json").exists():
        raise FileExistsError("Sélection commune existante : utiliser un clone distinct.")
    folder.mkdir(parents=True, exist_ok=False)
    env = Path(".env.example").read_text(encoding="utf8")
    for k in ["POSTGRES_PASSWORD", "GRAFANA_ADMIN_PASSWORD"]:
        env = set_var(env, k, secrets.token_hex(24))
    for k, v in {
        "POSTGRES_DB": "asmaa_validation",
        "POSTGRES_HOST": "127.0.0.1",
        "MQTT_HOST": "127.0.0.1",
        "MLFLOW_TRACKING_URI": "http://127.0.0.1:5001",
    }.items():
        env = set_var(env, k, v)
    (folder / ".env").write_text(env, encoding="utf8")
    subprocess.run(
        [
            sys.executable,
            "-X",
            "utf8",
            str(Path("scripts/scania_tokens.py").resolve()),
            "--approver",
            "REVUE_DEMO",
        ],
        cwd=folder,
        check=True,
    )
    services = yaml.safe_load(Path("docker-compose.yml").read_text(encoding="utf8"))["services"]
    lines = ["services:"]
    for name, service in services.items():
        changes = []
        if "build" in service:
            changes.append("image: asmaa-validation:5a0084d")
        if "env_file" in service:
            changes.append("env_file: !override [./artifacts/asmaa-win/.env]")
        if name == "mlflow":
            changes.extend(
                [
                    'environment: {MLFLOW_SERVER_ENABLE_JOB_EXECUTION: "false"}',
                    "command: " + json.dumps(service["command"] + ["--workers=1"]),
                ]
            )
        ports = {
            "mlflow": "5001:5000",
            "timescaledb": "5433:5432",
            "grafana": "3000:3000",
            "mosquitto": "1883:1883",
        }
        if name in ports:
            changes.append(f'ports: !override ["127.0.0.1:{ports[name]}"]')
        if changes:
            lines.append(f"  {name}:")
            lines.extend("    " + change for change in changes)
    (folder / "override.yaml").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
