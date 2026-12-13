"""Download the pinned official dataset, atomically; verify archived checksums when supplied."""

import argparse
import hashlib
import json
import shutil
import urllib.request
from pathlib import Path

NAMES = [
    f"{s}_{t}.csv"
    for s in ("train", "validation", "test")
    for t in ("operational_readouts", "specifications")
] + ["train_tte.csv", "validation_labels.csv", "test_labels.csv"]


def download(root: Path, manifest: Path):
    root.mkdir(parents=True, exist_ok=True)
    expected = (
        {r["file"]: r["sha256"] for r in json.loads(manifest.read_text())["files"]}
        if manifest.exists()
        else {}
    )
    rows = []
    for name in NAMES:
        p = root / name
        if not p.exists():
            part = p.with_suffix(".csv.part")
            with (
                urllib.request.urlopen(
                    "https://api.researchdata.se/dataset/2024-34/2/file/data/" + name, timeout=180
                ) as source,
                part.open("wb") as target,
            ):
                shutil.copyfileobj(source, target)
            part.replace(p)
        with p.open("rb") as f:
            sha = hashlib.file_digest(f, "sha256").hexdigest()
        if name in expected and sha != expected[name]:
            raise ValueError("Checksum mismatch: " + name)
        rows.append({"file": name, "sha256": sha, "bytes": p.stat().st_size})
        print(name, sha, flush=True)
    (root / "manifest.json").write_text(
        json.dumps(
            {"doi": "10.5878/jvb5-d390", "version": 2, "license": "CC BY 4.0", "files": rows},
            indent=2,
        ),
        newline="\n",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=Path("data/raw/scania"))
    p.add_argument("--manifest", type=Path, default=Path("docs/scania-source-manifest.json"))
    a = p.parse_args()
    download(a.out, a.manifest)
