"""Install the two pinned deliveries without overwriting existing files."""

import argparse
import hashlib
import shutil
import tempfile
import zipfile
from pathlib import Path

ARCHIVES = {
    "SCANIA-A-modeles-demo.zip": "4d38e8a01198e1286557c53d58a87691081aa04fe69dfc3d01961bafd2e5ba1a",
    "SCANIA-B-CSV-V2.zip": "c6290dc775fd9d04563fbbeb21671bdc710dfc27e43c6c3bac32e2ebe7dae60a",
}


def verify(path: Path, expected: str) -> None:
    with path.open("rb") as f:
        actual = hashlib.file_digest(f, "sha256").hexdigest()
    if actual != expected:
        raise ValueError(f"{path}: expected {expected}, got {actual}")


def install(folder: Path, name: str, digest: str) -> None:
    archive = folder / name
    verify(archive, digest)
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(archive) as z:
        # Only unpack releases authenticated by the hashes in this checkout.
        z.extractall(tmp)
        sizes = dict(
            line.split("\t")[::-1] for line in z.read("TAILLES.tsv").decode().splitlines()[1:]
        )
        pending = []
        for line in z.read("SHA256SUMS").decode().splitlines():
            expected, filename = line.split("  ", 1)
            src, dest = Path(tmp, filename), Path(filename)
            verify(src, expected)
            if src.stat().st_size != int(sizes[filename]):
                raise ValueError(filename)
            if not filename.startswith(("data/raw/scania/", "data/processed/", "artifacts/")):
                continue  # Git supplies the other references, possibly with CRLF.
            if not dest.resolve().is_relative_to(Path.cwd()):
                raise ValueError(f"Outside repository: {dest}")
            if dest.exists():
                verify(dest, expected)
            else:
                pending.append((src, dest, expected))
        for src, dest, expected in pending:
            dest.parent.mkdir(parents=True, exist_ok=True)
            with src.open("rb") as source, dest.open("xb") as target:
                shutil.copyfileobj(source, target)
            verify(dest, expected)
        print(f"{name}: OK, {len(pending)} files installed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--demo-only", action="store_true")
    args = parser.parse_args()
    if not Path("config/scania/selection-c1-final.json").is_file():
        parser.error("Run from the repository root")
    for name, digest in ARCHIVES.items():
        install(args.folder, name, digest)
        if args.demo_only:
            break
