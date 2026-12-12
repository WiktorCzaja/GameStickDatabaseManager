from app.core.paths import DATA_ROOT

# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import hashlib

from pathlib import Path
from uuid import uuid4

from app.core.durable_storage import (
    durable_write,
    sync_directory
)

PROJECT = DATA_ROOT
WORKSPACE = (PROJECT / "workspace").resolve()
BACKUPS = PROJECT / "backups" / "delete"


def backup_delete_list(list_path):

    import os

    if os.name != "posix":
        raise NotImplementedError("Nieobslugiwana platforma")

    list_path = Path(list_path)

    if list_path.is_symlink():
        raise PermissionError("Dowiazanie symboliczne")

    list_path = list_path.resolve()

    if not list_path.is_relative_to(WORKSPACE):
        raise PermissionError("Lista poza workspace")

    if not list_path.is_file():
        raise FileNotFoundError(list_path)

    if BACKUPS.resolve() != BACKUPS:
        raise PermissionError("Nieprawidlowy katalog kopii")

    original = list_path.read_bytes()
    checksum = hashlib.sha256(original).hexdigest()

    directory = BACKUPS / uuid4().hex

    directory.mkdir(mode=0o700)

    sync_directory(BACKUPS)
    sync_directory(BACKUPS.parent)

    destination = directory / list_path.name

    durable_write(destination, original)

    if destination.read_bytes() != original:
        raise RuntimeError("Blad kopii listy")

    return {
        "path": destination,
        "sha256": checksum
    }
