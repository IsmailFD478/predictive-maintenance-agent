"""Applique les migrations SQL idempotentes de ``db/migrations`` (ordre alphabétique).

``db/init/01_schema.sql`` crée le schéma de base au premier démarrage du conteneur ;
les fichiers de ``db/migrations`` le font évoluer et sont rejouables sans risque.

Usage : ``uv run python -m db.migrate``
"""

from __future__ import annotations

import logging
from pathlib import Path

import psycopg

from common.settings import get_settings

log = logging.getLogger(__name__)
MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def migrate(conn: psycopg.Connection) -> list[str]:
    """Exécute chaque migration dans une transaction ; retourne les fichiers appliqués."""
    applied = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        with conn.transaction():
            conn.execute(path.read_text(encoding="utf-8"))  # type: ignore[arg-type]
        applied.append(path.name)
        log.info("Migration appliquée : %s", path.name)
    return applied


def main() -> None:
    """Point d'entrée CLI."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    with psycopg.connect(get_settings().postgres_dsn, autocommit=True) as conn:
        migrate(conn)


if __name__ == "__main__":
    main()
