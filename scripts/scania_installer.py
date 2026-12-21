"""Windows GUI for the existing, locked SCANIA deployment launcher."""

import argparse
import os
import queue
import shutil
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path
from zipfile import ZipFile

from scripts.scania_deploy_bundle import RUL_META, RUL_MODEL, install_bundle

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ImportError:  # GUI is exercised on Windows; Linux CI still tests the guards.
    tk = None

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


def check_prerequisites(root: Path) -> list[str]:
    errors = []
    for name, hint in (
        ("python", "Installer Python 3.12+ : https://www.python.org/downloads/windows/"),
        ("uv", "Installer uv : https://docs.astral.sh/uv/getting-started/installation/"),
        ("git", "Installer Git : https://git-scm.com/download/win"),
        (
            "docker",
            "Installer et démarrer Docker Desktop : https://www.docker.com/products/docker-desktop/",
        ),
    ):
        if not shutil.which(name):
            errors.append(f"{name} absent. {hint}")
    if shutil.which("docker"):
        for command, hint in (
            (
                ["docker", "info", "--format", "{{.ServerVersion}}"],
                "Démarrer Docker Desktop et autoriser l'accès au moteur Docker.",
            ),
            (["docker", "compose", "version"], "Installer Docker Compose v2 avec Docker Desktop."),
        ):
            try:
                subprocess.run(command, check=True, capture_output=True, timeout=20)
            except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
                errors.append(hint)
    if shutil.which("python"):
        try:
            subprocess.run(
                ["python", "-c", "import sys; assert sys.version_info >= (3, 12)"],
                check=True,
                capture_output=True,
                timeout=10,
            )
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
            errors.append("Python 3.12 ou plus récent est requis par pyproject.toml.")
    for name in ("uv.lock", "docker-compose.yml", "scripts/scania_deploy.py"):
        if not (root / name).is_file():
            errors.append(f"Dépôt incomplet : {name} absent de {root}")
    return errors


def verify_package(root: Path, bundle: Path) -> str:
    if not bundle.is_file():
        raise FileNotFoundError(f"Package privé introuvable : {bundle}")
    install_bundle(root, bundle, verify_only=True)
    with ZipFile(bundle) as archive:
        names = set(archive.namelist())
    if (RUL_META in names) != (RUL_MODEL in names):
        raise ValueError("Package RUL incomplet")
    return "C1 + RUL" if RUL_META in names else "C1 (6 véhicules)"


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
    ) as process:
        assert process.stdout is not None
        for line in process.stdout:
            log(line.rstrip())
        if process.wait():
            raise RuntimeError(
                f"Commande échouée (code {process.returncode}). Voir le journal ci-dessus."
            )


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


class Installer(tk.Tk if tk else object):
    def __init__(self, root: Path, bundle: Path | None = None):
        super().__init__()
        self.title("SCANIA · Installation Windows")
        self.geometry("820x610")
        self.minsize(700, 500)
        self.configure(bg="#edf4f9")
        self.root_path = tk.StringVar(value=str(root))
        self.bundle_path = tk.StringVar(value=str(bundle or ""))
        self.status = tk.StringVar(value="Prêt")
        self.events = queue.Queue()
        self.busy = False
        self._layout()
        self.after(100, self._drain)

    def _layout(self) -> None:
        head = tk.Frame(self, bg="#061c31", padx=20, pady=18)
        head.pack(fill="x")
        tk.Label(
            head,
            text="SCANIA  |  MAINTENANCE INTELLIGENCE",
            bg="#061c31",
            fg="white",
            font=("Segoe UI", 17, "bold"),
        ).pack(anchor="w")
        tk.Label(
            head,
            text="Déploiement local · C1 ou C1 + RUL · GMAO simulée",
            bg="#061c31",
            fg="#42c9e9",
            font=("Segoe UI", 10),
        ).pack(anchor="w")

        body = ttk.Frame(self, padding=18)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Dépôt source (avec uv.lock)").grid(row=0, column=0, sticky="w")
        ttk.Entry(body, textvariable=self.root_path).grid(
            row=1, column=0, sticky="ew", pady=(3, 12)
        )
        ttk.Button(body, text="Parcourir", command=self._choose_root).grid(
            row=1, column=1, padx=(8, 0)
        )
        ttk.Label(body, text="Package privé vérifié (.zip)").grid(row=2, column=0, sticky="w")
        ttk.Entry(body, textvariable=self.bundle_path).grid(
            row=3, column=0, sticky="ew", pady=(3, 12)
        )
        ttk.Button(body, text="Parcourir", command=self._choose_bundle).grid(
            row=3, column=1, padx=(8, 0)
        )

        actions = ttk.Frame(body)
        actions.grid(row=4, column=0, columnspan=2, sticky="w", pady=(0, 12))
        for label, action in (
            ("Vérifier prérequis", self._check),
            ("Vérifier package", self._verify),
            ("Installer / réinstaller", self._install),
            ("Arrêter", self._stop),
            ("Redémarrer", self._restart),
        ):
            ttk.Button(actions, text=label, command=action).pack(side="left", padx=(0, 7))
        links = ttk.Frame(body)
        links.grid(row=5, column=0, columnspan=2, sticky="w", pady=(0, 12))
        for label, url in URLS.items():
            ttk.Button(
                links, text="Ouvrir " + label, command=lambda target=url: webbrowser.open(target)
            ).pack(side="left", padx=(0, 7))
        ttk.Label(body, textvariable=self.status).grid(row=6, column=0, columnspan=2, sticky="w")
        self.progress = ttk.Progressbar(body, mode="indeterminate")
        self.progress.grid(row=7, column=0, columnspan=2, sticky="ew", pady=7)
        self.output = tk.Text(
            body,
            height=15,
            wrap="word",
            state="disabled",
            bg="#ffffff",
            fg="#102a44",
            font=("Consolas", 9),
        )
        self.output.grid(row=8, column=0, columnspan=2, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(8, weight=1)

    def _choose_root(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.root_path.get())
        if selected:
            self.root_path.set(selected)

    def _choose_bundle(self) -> None:
        selected = filedialog.askopenfilename(filetypes=[("ZIP", "*.zip")])
        if selected:
            self.bundle_path.set(selected)

    def _log(self, line: str) -> None:
        self.events.put(("log", line))

    def _work(self, label, operation) -> None:
        if self.busy:
            return
        self.busy = True
        self.status.set(label)
        self.progress.start(12)

        def worker():
            try:
                operation(Path(self.root_path.get()).resolve(), self._log)
                self.events.put(("done", label + " : terminé"))
            except Exception as exc:
                self.events.put(("error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _drain(self) -> None:
        while not self.events.empty():
            kind, message = self.events.get()
            if kind == "log":
                self.output.configure(state="normal")
                self.output.insert("end", message + "\n")
                self.output.see("end")
                self.output.configure(state="disabled")
            else:
                self.busy = False
                self.progress.stop()
                self.status.set(message)
                if kind == "error":
                    messagebox.showerror("SCANIA", message)
        self.after(100, self._drain)

    def _check(self) -> None:
        def action(root, log):
            errors = check_prerequisites(root)
            if errors:
                raise RuntimeError("\n".join(errors))
            log("Python, uv, Git, Docker Desktop, Compose et dépôt : prêts.")

        self._work("Vérification des prérequis", action)

    def _verify(self) -> None:
        bundle = Path(self.bundle_path.get())
        self._work(
            "Vérification du package",
            lambda root, log: log("Intégrité vérifiée : " + verify_package(root, bundle)),
        )

    def _install(self) -> None:
        bundle = Path(self.bundle_path.get())
        self._work("Installation en cours", lambda root, log: install(root, bundle, log))

    def _stop(self) -> None:
        self._work("Arrêt en cours", stop)

    def _restart(self) -> None:
        self._work("Redémarrage en cours", restart)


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
        if tk is None:
            parser.error("Tkinter est nécessaire pour l'interface graphique Windows")
        window = Installer(root, args.bundle)
        if args.smoke_gui:
            window.after(500, window.destroy)
        window.mainloop()
        if args.smoke_gui:
            print("GUI OK")


if __name__ == "__main__":
    main()
