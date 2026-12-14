# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from app.core.paths import DATA_ROOT

from pathlib import Path
from uuid import uuid4


WORKSPACE = (
    DATA_ROOT
    / "workspace"
).resolve()


def prepare_import_paths(database, root, data):

    root = Path(root).resolve()
    database = Path(database)

    if not root.is_relative_to(WORKSPACE):
        raise PermissionError("Kolekcja poza workspace")

    if database.is_symlink():
        raise PermissionError("Dowiazanie symboliczne")

    database = database.resolve()

    if database != root / "game_list.db":
        raise ValueError("Baza nie nalezy do kolekcji")

    if not database.is_file():
        raise FileNotFoundError(database)

    list_path = root / "list_new" / data["list_file"]
    rom_dir = root / "roms" / data["rom_folder"]

    for path in (list_path, rom_dir):

        if path.resolve() != path:
            raise PermissionError("Niezgodna sciezka")

    if not list_path.is_file():
        raise FileNotFoundError(list_path)

    if not rom_dir.is_dir():
        raise FileNotFoundError(rom_dir)

    filename = data["rom_filename"]

    if (
        not filename
        or filename in (".", "..")
        or any(c in filename for c in "/\\:\0")
    ):
        raise ValueError("Nieprawidlowa nazwa ROM")

    destination = rom_dir / filename

    for existing in rom_dir.iterdir():

        if existing.name.casefold() == destination.name.casefold():
            raise FileExistsError("ROM juz istnieje")

    temporary = rom_dir / f".import_{uuid4().hex}.part"

    if temporary.exists() or temporary.is_symlink():
        raise FileExistsError(temporary)

    return {
        "database": database,
        "list_path": list_path,
        "rom_dir": rom_dir,
        "destination_rom": destination,
        "temporary_rom": temporary
    }
