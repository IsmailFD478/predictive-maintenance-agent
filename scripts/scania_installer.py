"""Windows GUI for the existing, locked SCANIA deployment launcher."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections import deque
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from zipfile import ZipFile

from scripts.scania_deploy_bundle import (
    COUNTS_MARK,
    MANIFEST,
    RUL_META,
    RUL_MODEL,
    STAGE_MARK,
    STAGES,
    install_bundle,
)

PROJECT = "scania-deployment-final-integrated"
URLS = {
    "SCANIA": "http://127.0.0.1:18002/ui",
    "Grafana": "http://127.0.0.1:13000",
    "MLflow": "http://127.0.0.1:15001",
}


def default_root() -> Path:
    candidates = [Path.cwd(), Path(sys.executable).resolve().parent]
    if not getattr(sys, "frozen", False):
        candidates.insert(0, Path(__file__).resolve().parents[1])
    return next((p for p in candidates if (p / "uv.lock").is_file()), candidates[0])


@dataclass
class Check:
    """Résultat d'un contrôle réellement exécuté sur le poste."""

    key: str
    label: str
    ok: bool
    detail: str
    hint: str = ""
    url: str = ""


# Une application fenêtrée ne doit pas ouvrir une console par commande lancée.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _probe(command: list[str], timeout: int = 20) -> str | None:
    """Première ligne renvoyée par la commande, ou None si elle échoue."""
    try:
        result = subprocess.run(
            command,
            check=True,
            capture_output=True,
            timeout=timeout,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return None
    lines = (result.stdout or result.stderr).strip().splitlines()
    return lines[0].strip() if lines else ""


CHECKS = (
    ("python", "Python 3.12 ou plus récent"),
    ("uv", "Gestionnaire uv"),
    ("git", "Git"),
    ("docker", "Moteur Docker Desktop"),
    ("compose", "Docker Compose v2"),
    ("project", "Dossier du projet"),
)


def iter_checks(root: Path) -> Iterator[Check]:
    """Exécute les contrôles un par un, dans l'ordre de CHECKS."""
    labels = dict(CHECKS)
    script = "import sys; print(sys.version.split()[0]); assert sys.version_info >= (3, 12)"
    url = "https://www.python.org/downloads/windows/"
    if not shutil.which("python"):
        found, hint = None, f"python absent. Installer Python 3.12+ : {url}"
    else:
        found = _probe(["python", "-c", script], 10)
        hint = "Python 3.12 ou plus récent est requis par pyproject.toml."
    yield Check("python", labels["python"], found is not None, found or "Non trouvé", hint, url)

    for key, name, url in (
        ("uv", "uv", "https://docs.astral.sh/uv/getting-started/installation/"),
        ("git", "Git", "https://git-scm.com/download/win"),
    ):
        found = _probe([key, "--version"]) if shutil.which(key) else None
        hint = f"{key} absent. Installer {name} : {url}"
        yield Check(key, labels[key], found is not None, found or "Non trouvé", hint, url)

    url = "https://www.docker.com/products/docker-desktop/"
    if not shutil.which("docker"):
        hint = f"docker absent. Installer et démarrer Docker Desktop : {url}"
        yield Check("docker", labels["docker"], False, "Non trouvé", hint, url)
        yield Check("compose", labels["compose"], False, "Non trouvé", "", url)
    else:
        found = _probe(["docker", "info", "--format", "{{.ServerVersion}}"])
        hint = "Démarrer Docker Desktop et autoriser l'accès au moteur Docker."
        detail = f"Moteur {found}" if found else "Moteur arrêté"
        yield Check("docker", labels["docker"], bool(found), detail, hint)
        found = _probe(["docker", "compose", "version", "--short"])
        hint = "Installer Docker Compose v2 avec Docker Desktop."
        yield Check("compose", labels["compose"], bool(found), found or "Non trouvé", hint, url)

    missing = [
        name
        for name in ("uv.lock", "docker-compose.yml", "scripts/scania_deploy.py")
        if not (root / name).is_file()
    ]
    hint = f"Dépôt incomplet : {', '.join(missing)} absent de {root}" if missing else ""
    detail = "Dossier incomplet" if missing else "Fichiers du projet présents"
    yield Check("project", labels["project"], not missing, detail, hint)


def check_prerequisites(root: Path) -> list[str]:
    return [c.hint or f"{c.label} : {c.detail}" for c in iter_checks(root) if not c.ok]


def verify_package(root: Path, bundle: Path) -> str:
    if not bundle.is_file():
        raise FileNotFoundError(f"Package privé introuvable : {bundle}")
    install_bundle(root, bundle, verify_only=True)
    with ZipFile(bundle) as archive:
        names = set(archive.namelist())
    if (RUL_META in names) != (RUL_MODEL in names):
        raise ValueError("Package RUL incomplet")
    return "C1 + RUL" if RUL_META in names else "C1 (6 véhicules)"


def describe_package(root: Path, bundle: Path) -> dict:
    """Vérifie le paquet puis décrit son contenu réel, sans rien écrire."""
    kind = verify_package(root, bundle)
    with ZipFile(bundle) as archive:
        files = [i for i in archive.infolist() if not i.filename.endswith("/")]
        names = {i.filename.replace("\\", "/"): i.filename for i in files}
        manifest = json.loads(archive.read(names[MANIFEST]))
    with bundle.open("rb") as stream:
        sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
    return {
        "kind": kind,
        "files": len(files),
        "vehicles": len(manifest["vehicles"]),
        "size": bundle.stat().st_size,
        "sha256": sha256,
    }


def is_installed(root: Path) -> bool:
    try:
        compose_command(root)
    except (OSError, RuntimeError):
        return False
    return True


def deployment_command(root: Path, bundle: Path | None = None) -> list[str]:
    command = [
        "uv",
        "run",
        "--frozen",
        "python",
        "-m",
        "scripts.scania_deploy",
        "--vehicles",
        "6",
        "--project",
        PROJECT,
    ]
    if bundle:
        command += ["--bundle", str(bundle.resolve())]
    return command


def compose_command(root: Path) -> list[str]:
    state = root / "artifacts/deployment"
    marker = state / "project.txt"
    if not marker.is_file() or marker.read_text(encoding="utf-8").strip() != PROJECT:
        raise RuntimeError("Aucun déploiement de cet installateur dans ce dépôt")
    command = [
        "docker",
        "compose",
        "-p",
        PROJECT,
        "--env-file",
        str(state / ".env"),
        "-f",
        "docker-compose.yml",
        "-f",
        str(state / "override.yaml"),
        "-f",
        str(state / "model.yaml"),
    ]
    if (state / "rul.yaml").is_file():
        command += ["-f", str(state / "rul.yaml")]
    return command


def run_command(command: list[str], root: Path, log) -> None:
    env = os.environ.copy()
    # Le journal et la progression suivent la commande en direct, accents compris.
    env.update(PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    tail = deque(maxlen=60)
    for name in ("COMPOSE_PROJECT_NAME", "COMPOSE_FILE", "COMPOSE_PROFILES"):
        env.pop(name, None)
    log("$ " + subprocess.list2cmdline(command))
    with subprocess.Popen(
        command,
        cwd=root,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=NO_WINDOW,
    ) as process:
        assert process.stdout is not None
        for line in process.stdout:
            tail.append(line.rstrip())
            log(tail[-1])
        if process.wait():
            raise CommandError(process.returncode, list(tail))


class CommandError(RuntimeError):
    def __init__(self, code: int, tail: list[str]):
        self.tail = tail
        failure = explain("\n".join(tail))
        super().__init__(f"Commande échouée (code {code}). {failure.title}. {failure.message}")


@dataclass
class Failure:
    title: str
    message: str
    advice: str
    detail: str = ""


# Motif technique -> (titre, explication, action). Le premier motif trouvé l'emporte.
FAILURES = (
    (
        r"Missing deployment bundle entry: (?P<x>.+)",
        "Paquet non reconnu",
        "Ce fichier n'est pas le paquet SCANIA authentique : {x} est absent. Rien n'a été écrit.",
        "Choisir l'archive transmise par l'équipe, sans la décompresser ni la modifier.",
    ),
    (
        r"Checksum mismatch: (?P<x>.+)",
        "Empreinte incorrecte",
        "Le contenu de {x} diffère de la version validée. Rien n'a été écrit.",
        "Demander de nouveau le paquet à l'équipe : le fichier est modifié ou endommagé.",
    ),
    (
        r"Package RUL incomplet",
        "Paquet RUL incomplet",
        "Le modèle RUL et ses métadonnées doivent être présents ensemble.",
        "Utiliser le paquet C1 + RUL complet, ou le paquet C1 seul.",
    ),
    (
        r"Unexpected deployment bundle contents|Duplicate archive entry|Oversized"
        r"|Invalid vehicle identifier|outside deployment workspace",
        "Contenu inattendu",
        "L'archive ne contient pas exactement les fichiers prévus. Rien n'a été écrit.",
        "Utiliser l'archive d'origine, sans y ajouter ni retirer de fichier.",
    ),
    (
        r"File is not a zip file|Bad magic number|Truncated file|Bad CRC",
        "Archive illisible",
        "Le fichier choisi n'est pas une archive ZIP valide.",
        "Vérifier que le téléchargement ou la copie s'est terminé.",
    ),
    (
        r"Package privé introuvable : (?P<x>.+)",
        "Paquet introuvable",
        "Aucun fichier à cet emplacement : {x}",
        "Choisir le paquet avec le bouton Parcourir.",
    ),
    (
        r"Refusing to overwrite: (?P<x>.+)",
        "Fichier différent déjà présent",
        "Le projet contient déjà une autre version de {x}. Elle n'a pas été remplacée.",
        "Sauvegarder puis déplacer ce fichier, ou installer dans un dossier de projet neuf.",
    ),
    (
        r"Insufficient memory",
        "Mémoire insuffisante",
        "Il faut plus de 1 536 Mio de mémoire disponible.",
        "Fermer des applications ou arrêter d'autres conteneurs, sans supprimer leurs volumes.",
    ),
    (
        r"WinError 10048|WinError 10013|Address already in use|port is already allocated"
        r"|Only one usage of each socket|Ports are not available",
        "Port déjà utilisé",
        "Un des ports 11883, 13000, 15001, 15433 ou 18002 est occupé par un autre programme.",
        "Arrêter ce programme, puis relancer l'installation.",
    ),
    (
        r"Existing deployment project|Another workspace owns|Project mismatch"
        r"|Existing workspace requires",
        "Installation existante ailleurs",
        "Une autre installation SCANIA utilise déjà ce nom de projet Docker.",
        "Reprendre l'installation depuis son dossier d'origine. Ne pas supprimer ses volumes.",
    ),
    (
        r"No such file or directory: '(?P<x>(?:artifacts|data)[^']+)'",
        "Fichier du paquet absent",
        "{x} est introuvable dans le dossier du projet.",
        "Reprendre l'étape Paquet et relancer l'installation avec le paquet authentique.",
    ),
    (
        r"Invalid (?:protocol|demo manifest|specifications|demonstration fleet)",
        "Données de démonstration non conformes",
        "Un fichier de données ne correspond pas à la version validée.",
        "Repartir d'un dossier de projet neuf et du paquet authentique.",
    ),
    (
        r"Incomplete pipeline: (?P<x>.+)",
        "Traitement incomplet",
        "Véhicules, relevés et scores obtenus : {x}. Le total attendu n'est pas atteint.",
        "Consulter l'état des services, puis relancer. Les relevés déjà reçus sont conservés.",
    ),
    (
        r"API model verification failed",
        "Modèle non reconnu",
        "L'API n'a pas confirmé l'identité du modèle C1.",
        "Consulter le journal et relancer avec le paquet authentique.",
    ),
    (
        r"Aucun déploiement de cet installateur",
        "Aucune installation trouvée",
        "Ce dossier ne contient pas d'installation SCANIA réalisée avec ce programme.",
        "Choisir le bon dossier, ou lancer une installation.",
    ),
    (
        r"Cannot connect to the Docker daemon|error during connect|docker daemon is not running"
        r"|Démarrer Docker Desktop",
        "Docker ne répond pas",
        "Le moteur Docker est arrêté ou inaccessible.",
        "Ouvrir Docker Desktop, attendre son démarrage complet, puis réessayer.",
    ),
    (
        r"no space left on device|There is not enough space on the disk",
        "Espace disque insuffisant",
        "Le disque est plein.",
        "Libérer de l'espace, puis relancer l'installation.",
    ),
    (
        r"failed to resolve source metadata|TLS handshake|no such host|Could not resolve host"
        r"|Failed to fetch|failed to download",
        "Téléchargement impossible",
        "Une dépendance n'a pas pu être téléchargée.",
        "Vérifier la connexion Internet, puis relancer : les étapes terminées sont réutilisées.",
    ),
    (
        r"is unhealthy|Grafana unavailable|dependency failed to start",
        "Service défaillant",
        "Un service Docker n'a pas démarré correctement.",
        "Ouvrir l'état des services pour identifier lequel, puis relancer.",
    ),
)


def explain(text: str) -> Failure:
    """Traduit une erreur technique en message français, en gardant le texte d'origine."""
    for pattern, title, message, advice in FAILURES:
        if match := re.search(pattern, text):
            values = {k: v.strip() for k, v in match.groupdict().items()}
            return Failure(title, message.format(**values), advice, text)
    last = next((x.strip() for x in reversed(text.splitlines()) if x.strip()), "")
    return Failure(
        "L'opération n'a pas abouti",
        last or "Aucun détail n'a été renvoyé.",
        "Consulter le journal, qui contient la sortie complète.",
        text,
    )


BUILD_STEP = re.compile(r"^#\d+ \[(?:[\w.-]+ +)?(\d+)/(\d+)\]")
HEALTHY = re.compile(r"Container (\S+)\s+Healthy")
SUMMARY = re.compile(r"VEHICLES, READOUTS, SCORES: \((\d+), (\d+), (\d+)\)")
READY = "SCANIA_DEPLOYMENT_READY"


@dataclass
class Progress:
    """Avancement déduit uniquement de ce que le lanceur a réellement annoncé."""

    stage: int = 0  # étape en cours, de 1 à len(STAGES)
    within: float = 0.0  # part mesurée de l'étape en cours
    note: str = ""
    counts: tuple[int, int, int] | None = None
    ready: bool = False
    _healthy: set[str] = field(default_factory=set)

    @property
    def fraction(self) -> float:
        if self.ready:
            return 1.0
        return (max(self.stage - 1, 0) + self.within) / len(STAGES)

    def feed(self, line: str) -> None:
        name = STAGES[self.stage - 1] if self.stage else ""
        if line.startswith(STAGE_MARK + " "):
            self.stage = int(line.split()[1].split("/")[0])
            self.within, self.note = 0.0, ""
        elif name == "Image Docker" and (match := BUILD_STEP.match(line)):
            step, total = map(int, match.groups())
            if (step - 1) / total >= self.within:
                self.within = (step - 1) / total
                self.note = f"couche {step} sur {total}"
        elif name == "Démarrage des services" and (match := HEALTHY.search(line)):
            self._healthy.add(match[1])
            self.within = min(len(self._healthy) / len(SERVICES), 1.0)
            self.note = f"{len(self._healthy)} services sains"
        elif line.startswith(COUNTS_MARK + " "):
            _, readouts, scores, expected = map(int, line.split()[1:])
            self.within = min(scores / expected, 1.0) if expected else 0.0
            self.note = f"{readouts} relevés et {scores} scores sur {expected}"
        elif match := SUMMARY.search(line):
            self.counts = tuple(map(int, match.groups()))
        elif line.strip() == READY:
            self.ready = True
            self.note = ""


SERVICES = {
    "mosquitto": "Messagerie MQTT",
    "timescaledb": "Base de séries temporelles",
    "ingestion": "Contrôle des relevés",
    "mlflow": "Registre du modèle",
    "scania-api": "API et interface web",
    "scania-scorer": "Score C1 et SHAP",
    "scania-agent": "Agent de maintenance",
    "grafana": "Supervision",
}


@dataclass
class ServiceState:
    name: str
    role: str
    state: str  # healthy, starting, unhealthy, stopped, absent
    detail: str
    port: str


def parse_services(output: str) -> list[ServiceState]:
    """Lit `docker compose ps --all --format json` (un objet par ligne ou une liste)."""
    output = output.strip()
    rows = (
        json.loads(output)
        if output.startswith("[")
        else [json.loads(line) for line in output.splitlines() if line.startswith("{")]
    )
    found = {row["Service"]: row for row in rows}
    states = []
    for name, role in SERVICES.items():
        row = found.get(name)
        if row is None:
            states.append(ServiceState(name, role, "absent", "Non créé", ""))
            continue
        health = row.get("Health") or ""
        if row.get("State") == "running":
            state = health if health in ("healthy", "unhealthy") else "starting"
        else:
            state = "stopped"
        ports = {str(p["PublishedPort"]) for p in row.get("Publishers") or []} - {"0"}
        states.append(
            ServiceState(name, role, state, row.get("Status", ""), ", ".join(sorted(ports)))
        )
    return states


def service_health(root: Path) -> list[ServiceState]:
    result = subprocess.run(
        compose_command(root) + ["ps", "--all", "--format", "json"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        creationflags=NO_WINDOW,
    )
    if result.returncode:
        raise CommandError(result.returncode, result.stderr.splitlines())
    return parse_services(result.stdout)


def install(root: Path, bundle: Path, log) -> None:
    errors = check_prerequisites(root)
    if errors:
        raise RuntimeError("\n".join(errors))
    log("Intégrité vérifiée : " + verify_package(root, bundle))
    run_command(deployment_command(root, bundle), root, log)


def restart(root: Path, log) -> None:
    errors = check_prerequisites(root)
    if errors:
        raise RuntimeError("\n".join(errors))
    compose_command(root)
    run_command(deployment_command(root), root, log)


def stop(root: Path, log) -> None:
    run_command(compose_command(root) + ["stop"], root, log)
    log("Services arrêtés. Volumes et données conservés.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=default_root())
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--prerequisites", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--restart", action="store_true")
    parser.add_argument("--smoke-gui", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    if args.prerequisites:
        errors = check_prerequisites(root)
        print("\n".join(errors) if errors else "Prerequisites OK")
        if errors:
            raise SystemExit(1)
    elif args.verify:
        if not args.bundle:
            parser.error("--verify requires --bundle")
        print(verify_package(root, args.bundle))
    elif args.install:
        if not args.bundle:
            parser.error("--install requires --bundle")
        install(root, args.bundle, print)
    elif args.stop:
        stop(root, print)
    elif args.restart:
        restart(root, print)
    else:
        try:
            from scripts.scania_installer_ui import Installer
        except ImportError as exc:
            parser.error(f"Interface graphique indisponible, Tkinter est nécessaire ({exc})")
        window = Installer(root, args.bundle)
        if args.smoke_gui:
            window.after(500, window.destroy)
        window.mainloop()
        if args.smoke_gui:
            print("GUI OK")


if __name__ == "__main__":
    main()
