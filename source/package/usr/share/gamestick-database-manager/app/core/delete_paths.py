from app.core.paths import DATA_ROOT

# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import json
from pathlib import Path

from app.core.platform_mapping import get_platform_mapping

PROJECT = DATA_ROOT
WORKSPACE = (PROJECT / "workspace").resolve()


def prepare_delete_paths(database, root, data):

    root = Path(root).absolute()
    database = Path(database).absolute()

    if root.resolve() != root:
        raise PermissionError("Nieprawidlowa sciezka kolekcji")

    if not root.is_relative_to(WORKSPACE):
        raise PermissionError("Kolekcja poza workspace")

    if root.is_relative_to(WORKSPACE / "quarantine"):
        raise PermissionError("Kolekcja w kwarantannie")

    if database != root / "game_list.db":
        raise ValueError("Baza nie nalezy do kolekcji")

    filename = data["rom_filename"]

    if (
        not filename
        or filename in (".", "..")
        or any(c in filename for c in "/\\:\r\n\0<>")
    ):
        raise ValueError("Nieprawidlowa nazwa ROM")

    folder, list_file, _ = get_platform_mapping(
        data["category"]
    )

    source_rom = root / "roms" / folder / filename
    list_path = root / "list_new" / list_file

    for path in (database, source_rom, list_path):

        if path.is_symlink() or path.resolve() != path:
            raise PermissionError("Nieprawidlowa sciezka")

        if not path.is_relative_to(root):
            raise PermissionError("Plik poza kolekcja")

        if path == source_rom and not path.exists():
            continue

        if not path.is_file():
            raise FileNotFoundError(path)

    on_card = False

    if not source_rom.is_file():

        if root.parent != WORKSPACE / "collections":
            raise FileNotFoundError(source_rom)

        inventory_path = root / "rom_inventory.json"

        if not inventory_path.is_file() or inventory_path.is_symlink():
            raise ValueError("Brak inwentarza karty")

        if inventory_path.stat().st_size > 16777216:
            raise ValueError("Zbyt duzy inwentarz")

        inventory = json.loads(
            inventory_path.read_text(encoding="utf-8")
        )

        entries = inventory.get(folder)

        if not isinstance(entries, list):
            raise ValueError("Nieprawidlowy inwentarz")

        if any(not isinstance(name, str) for name in entries):
            raise ValueError("Nieprawidlowe nazwy ROM")

        if filename.casefold() not in {
            name.casefold() for name in entries
        }:
            raise FileNotFoundError(source_rom)

        on_card = True

    return {
        "database": database,
        "root": root,
        "source_rom": source_rom,
        "on_card": on_card,
        "list_path": list_path
    }
