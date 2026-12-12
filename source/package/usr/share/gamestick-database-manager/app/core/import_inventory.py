from app.core.paths import DATA_ROOT

# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import json

from pathlib import Path
from app.core.platform_mapping import PLATFORM_MAPPING


def check_inventory_conflict(root, data):

    root = Path(root).resolve()

    workspace = (
        DATA_ROOT
        / "workspace"
    ).resolve()

    if root == workspace / "import_test":
        return

    if root.parent != workspace / "collections":
        raise ValueError("Nieznany katalog kolekcji")

    path = root / "rom_inventory.json"

    if not path.is_file() or path.is_symlink():
        raise ValueError(
            "Brak inwentarza. Wczytaj ponownie karte."
        )

    if path.stat().st_size > 16777216:
        raise ValueError("Zbyt duzy inwentarz")

    inventory = json.loads(
        path.read_text(encoding="utf-8")
    )

    expected = {
        item[0] for item in PLATFORM_MAPPING.values()
    }

    if not isinstance(inventory, dict) or set(inventory) != expected:
        raise ValueError("Nieprawidlowy inwentarz")

    folder = data["rom_folder"]
    filename = data["rom_filename"]

    entries = inventory[folder]

    if not isinstance(entries, list):
        raise ValueError("Nieprawidlowy katalog ROM")

    if any(not isinstance(name, str) for name in entries):
        raise ValueError("Nieprawidlowe nazwy ROM")

    existing = {
        name.casefold() for name in entries
    }

    if filename.casefold() in existing:
        raise FileExistsError(
            f"Plik istnieje juz na karcie: {filename}"
        )
