# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import sqlite3
from pathlib import Path
from datetime import datetime
from contextlib import closing
from uuid import uuid4

from app.core.durable_storage import (
    sync_file,
    sync_directory
)


def create_backup(database_path, backup_dir=None):

    source = Path(database_path).resolve()

    if not source.is_file():
        raise FileNotFoundError(source)

    if backup_dir is None:
        backup_dir = (
            Path.home()
            / "GameStickDatabaseManager"
            / "backups"
        )

    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    destination = backup_dir / (
        f"{source.stem}_{timestamp}_{uuid4().hex[:8]}.db"
    )

    try:
        with closing(sqlite3.connect(
            source.as_uri() + "?mode=ro",
            uri=True
        )) as src:

            with closing(sqlite3.connect(destination)) as dst:

                src.backup(dst)

                result = dst.execute(
                    "PRAGMA integrity_check"
                ).fetchone()[0]

                if result != "ok":
                    raise RuntimeError(
                        "Kopia bazy jest uszkodzona"
                    )

                dst.commit()

        sync_file(destination)
        sync_directory(destination.parent)

    except Exception:
        destination.unlink(missing_ok=True)
        raise

    return destination
