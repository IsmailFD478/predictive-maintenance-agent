"""Install the minimal, verified SCANIA deployment bundle."""

import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile

MANIFEST = "data/processed/scania-demo/manifest.json"
RUL_META = "artifacts/scania-rul/metadata.json"
RUL_MODEL = "artifacts/scania-rul/model.joblib"
# Étapes annoncées par le lanceur et lues par l'installateur graphique.
STAGE_MARK = "SCANIA_STAGE"
COUNTS_MARK = "SCANIA_COUNTS"
STAGES = (
    "Fichiers du paquet",
    "Mémoire et entrées",
    "Configuration locale",
    "Image Docker",
    "Registre MLflow",
    "Import du modèle C1",
    "Démarrage des services",
    "Relevés et scores",
    "Contrôles finaux",
)
RUL_META_SHA256 = "6dc0e29de6e89499fb1ae221b278f269ea6af43707cbd39f6108b894325417d6"


def verified_rul(root: Path) -> bool:
    """Authenticate optional survival files before any deserialization."""
    meta, model = root / RUL_META, root / RUL_MODEL
    if not meta.is_file() or not model.is_file():
        return False
    raw = meta.read_bytes()
    if hashlib.sha256(raw).hexdigest() != RUL_META_SHA256:
        return False
    info = json.loads(raw)
    return (
        info.get("status") == "RESEARCH_ONLY"
        and hashlib.sha256(model.read_bytes()).hexdigest() == info["model_sha256"]
    )


PINNED = {
    "artifacts/scania-final-c1/model.joblib": (
        "sha256",
        "75fa3c5526177009388b403c5057034ae20c4dbebb18400c90f129b2a44e9243",
    ),
    "artifacts/scania-final-c1/metadata.json": (
        "sha256",
        "02518ffcd897d39f33d9bfcaba593c274f3512c64eb1ea148dd6575b6c068af7",
    ),
    MANIFEST: (
        "sha256",
        "1fe65cd4f48640bb71d964415ff1db0da8c13af7b51b060c0fb3eb2665d74173",
    ),
    "data/processed/scania-v2/protocol.json": (
        "md5",
        "3b081a200eec26408c55dc6aecc27010",
    ),
    "data/raw/scania/train_specifications.csv": (
        "sha256",
        "47cc9a67aee19d5e2ee8620fe8e467490b2125bacc7787ce781ce9f3c1f0c38f",
    ),
}


def install_bundle(root: Path, bundle: Path, *, verify_only: bool = False) -> int:
    root = root.resolve()

    with ZipFile(bundle) as archive:
        entries = {}

        for item in archive.infolist():
            name = item.filename.replace("\\", "/")
            if name.endswith("/"):
                continue
            if name in entries:
                raise ValueError(f"Duplicate archive entry: {name}")
            if item.file_size > 8 * 1024**2:
                raise ValueError(f"Oversized archive entry: {name}")
            entries[name] = item

        if sum(i.file_size for i in entries.values()) > 20 * 1024**2:
            raise ValueError("Oversized deployment bundle")

        def verified(name, algorithm, expected):
            if name not in entries:
                raise ValueError(f"Missing deployment bundle entry: {name}")
            data = archive.read(entries[name])
            if hashlib.new(algorithm, data).hexdigest() != expected:
                raise ValueError(f"Checksum mismatch: {name}")
            return data

        manifest = json.loads(verified(MANIFEST, *PINNED[MANIFEST]))
        expected = dict(PINNED)

        for vehicle in manifest["vehicles"]:
            vid = str(vehicle["vehicle_id"])
            if not re.fullmatch(r"[0-9]+", vid):
                raise ValueError("Invalid vehicle identifier")
            expected[f"data/processed/scania-demo/vehicles/{vid}.json"] = (
                "sha256",
                vehicle["payload_sha256"],
            )

        if RUL_META in entries or RUL_MODEL in entries:
            info = json.loads(verified(RUL_META, "sha256", RUL_META_SHA256))
            expected[RUL_META] = ("sha256", RUL_META_SHA256)
            expected[RUL_MODEL] = ("sha256", info["model_sha256"])
        if set(entries) != set(expected):
            raise ValueError("Unexpected deployment bundle contents")

        files = {name: verified(name, *checks) for name, checks in expected.items()}

    pending = []

    for name, data in files.items():
        path = root / name

        if not path.resolve().is_relative_to(root):
            raise ValueError("Archive path outside deployment workspace")

        if path.exists():
            if not path.is_file() or path.read_bytes() != data:
                raise FileExistsError(f"Refusing to overwrite: {path}")
        else:
            pending.append((path, data))

    if verify_only:
        return len(pending)

    for path, data in pending:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)

    return len(pending)
