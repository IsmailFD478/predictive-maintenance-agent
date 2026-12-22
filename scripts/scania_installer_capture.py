"""Parcourt réellement l'installateur graphique et capture chaque étape.

Aucune image n'est composée : la fenêtre du programme est copiée à l'écran, après
l'action correspondante. Une étape qui échoue est capturée telle quelle et arrête le parcours.

    uv run --frozen python -m scripts.scania_installer_capture --bundle C:\\chemin\\paquet.zip
"""

import argparse
import hashlib
import json
import platform
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile

from PIL import ImageGrab

from scripts import scania_installer as core
from scripts import scania_installer_ui as ui


class Tour:
    def __init__(self, root: Path, out: Path):
        self.out = out
        self.shots: list[dict] = []
        self.window = ui.Installer(root)
        self.window.attributes("-topmost", True)
        self.commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True
        ).stdout.strip()
        out.mkdir(parents=True, exist_ok=True)

    def wait(self, condition, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.window.update()
            if condition():
                return True
            time.sleep(0.03)
        return False

    def settle(self, seconds: float = 1.2) -> None:
        self.wait(lambda: False, seconds)

    def shot(self, name: str, scenario: str) -> None:
        self.settle()
        w = self.window
        left, top = w.winfo_rootx(), w.winfo_rooty()
        box = (left, top, left + w.winfo_width(), top + w.winfo_height())
        path = self.out / f"{len(self.shots) + 1:02d}_{name}.png"
        ImageGrab.grab(bbox=box).save(path)
        self.shots.append(
            {
                "file": path.name,
                "scenario": scenario,
                "status_line": w.status.cget("text"),
                "captured_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
        print("capture", path.name, "|", w.status.cget("text"), flush=True)

    def idle(self, timeout: float) -> bool:
        return self.wait(lambda: not self.window.busy, timeout)

    def run(self, bundle: Path | None, services: bool) -> bool:
        w = self.window
        self.shot("accueil", "Accueil et choix du dossier du projet")
        if services:
            w.show(ui.SERVICES)
            self.idle(90)
            self.shot("services_docker", "État des services lu dans Docker")
            return True
        w.show(ui.PREREQUISITES)
        self.idle(120)
        self.shot("prerequis", "Contrôle réel des prérequis du poste")
        if not w.checks_ok:
            return False

        with tempfile.TemporaryDirectory() as folder:
            foreign = Path(folder) / "archive-etrangere.zip"
            with ZipFile(foreign, "w") as archive:
                archive.writestr("lisez-moi.txt", "Archive de test sans rapport avec SCANIA.")
            w.show(ui.PACKAGE)
            w.bundle_path.set(str(foreign))
            w.verify_package()
            self.idle(60)
            self.shot("paquet_refuse", "Archive étrangère au projet, refusée avant toute écriture")
        if w.package is not None or bundle is None:
            return False

        w.bundle_path.set(str(bundle))
        w.verify_package()
        self.idle(60)
        self.shot("paquet_authentique", "Vérification du paquet privé de l'équipe")
        if w.package is None:
            return False

        w.start_install()
        for stage, name in ((4, "image"), (7, "services"), (8, "scores")):
            if self.wait(lambda s=stage: w.progress.stage >= s or not w.busy, 5400) and w.busy:
                self.shot(f"progression_{name}", f"Installation en cours, étape {stage}")
        self.idle(5400)
        self.shot("installation", "Fin de l'installation, journal du lanceur")
        if not w.progress.ready:
            return False
        w.show(ui.SERVICES)
        self.idle(90)
        self.shot("services", "État des huit services lu dans Docker")
        w.show(ui.DONE)
        self.shot("termine", "Écran final, comptages annoncés par le lanceur")
        return True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=core.default_root())
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--out", type=Path, default=Path("artifacts/captures-installateur"))
    parser.add_argument("--services", action="store_true", help="capturer seulement les services")
    args = parser.parse_args()
    root = args.root.resolve()
    tour = Tour(root, args.out.resolve())
    success = tour.run(args.bundle.resolve() if args.bundle else None, args.services)
    log = tour.window.output.get("1.0", "end").strip()
    tour.window.destroy()
    report = {
        "commit": tour.commit,
        "platform": platform.platform(),
        "python": platform.python_version(),
        "completed": success,
        "counts": tour.window.progress.counts,
        "captures": tour.shots,
    }
    text = json.dumps(report, ensure_ascii=False, indent=2)
    (tour.out / "captures.json").write_text(text, encoding="utf-8")
    if log:
        (tour.out / "journal.txt").write_text(log + "\n", encoding="utf-8")
    print("PARCOURS COMPLET" if success else "PARCOURS INTERROMPU", tour.out)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
