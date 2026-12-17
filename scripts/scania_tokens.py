"""Crée les deux jetons locaux de la démonstration SCANIA, sans jamais les afficher.

- ``SCANIA_WRITE_TOKEN`` (droit de proposer, donné à l'agent) : écrit dans ``.env`` ;
- jeton de l'approbateur humain : seule son empreinte SHA-256 va dans ``.env``
  (``SCANIA_APPROVERS=NOM=sha256``) ; le jeton lui-même est écrit dans
  ``.scania-approver-token`` (droits 600, ignoré par Git), à saisir dans ``/ui``.

Les deux droits restent séparés : le jeton de l'agent ne peut jamais valider un OT.
Ne remplace rien d'existant sans ``--rotate``.

Usage : ``uv run python scripts/scania_tokens.py [--approver NOM] [--rotate]``
"""

import argparse
import hashlib
import os
import re
import secrets
from pathlib import Path

ENV = Path(".env")
APPROVER_FILE = Path(".scania-approver-token")


def set_var(text: str, name: str, value: str) -> str:
    line = f"{name}={value}"
    pattern = re.compile(rf"^{name}=.*$", re.M)
    return (
        pattern.sub(line, text) if pattern.search(text) else text.rstrip("\n") + "\n" + line + "\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approver", default="RESPONSABLE_MAINTENANCE")
    parser.add_argument("--rotate", action="store_true", help="remplace les jetons existants")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", args.approver):
        parser.error("Nom d'approbateur : lettres, chiffres, _ . - uniquement")
    if not ENV.exists():
        parser.error(".env absent : lancer `make env` d'abord")
    text = ENV.read_text()
    has = {
        n: bool(re.search(rf"^{n}=.+$", text, re.M))
        for n in ("SCANIA_WRITE_TOKEN", "SCANIA_APPROVERS")
    }
    if all(has.values()) and APPROVER_FILE.exists() and not args.rotate:
        print("Jetons déjà présents (--rotate pour les remplacer).")
        return
    agent = secrets.token_urlsafe(32)
    approver = secrets.token_urlsafe(32)
    if agent == approver:
        raise RuntimeError("Jetons identiques")
    digest = hashlib.sha256(approver.encode()).hexdigest()
    text = set_var(text, "SCANIA_WRITE_TOKEN", agent)
    text = set_var(text, "SCANIA_APPROVERS", f"{args.approver}={digest}")
    ENV.write_text(text)
    fd = os.open(APPROVER_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(approver + "\n")
    print(f"Jetons créés. Approbateur : {args.approver} ; son jeton est dans {APPROVER_FILE}.")
    print("Redémarrer l'API et l'agent pour les prendre en compte : make up")


if __name__ == "__main__":
    main()
