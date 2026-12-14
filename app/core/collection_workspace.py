# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from app.core.paths import DATA_ROOT

import json
import shutil

from pathlib import Path
from datetime import datetime
from uuid import uuid4

from app.core.platform_mapping import PLATFORM_MAPPING
from app.core.export_list_validator import validate_export_lists


WORKSPACE = (
    DATA_ROOT
    / "workspace"
    / "collections"
)


def create_collection(
    database, metadata, lists, inventory, ext3_data=None
):

    expected = {
        item[1] for item in PLATFORM_MAPPING.values()
    }

    if set(lists) != expected:
        raise ValueError("Niezgodny zestaw list")

    WORKSPACE.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    root = WORKSPACE / (
        "card_" + timestamp + "_" + uuid4().hex[:8]
    )

    root.mkdir(mode=0o700)

    try:

        if ext3_data is not None:

            if not isinstance(ext3_data, bytes):
                raise ValueError("Nieprawidlowy obraz EXT3")

            if len(ext3_data) != 67108864:
                raise ValueError("Nieprawidlowy rozmiar EXT3")

            if ext3_data[1080:1082] != bytes.fromhex("53ef"):
                raise ValueError("Brak sygnatury EXT3")

            (root / "original_ext3.img").write_bytes(ext3_data)

        shutil.copyfile(database, root / "original.db")
        shutil.copyfile(database, root / "game_list.db")

        (root / "original_lists").mkdir()
        (root / "list_new").mkdir()
        (root / "roms").mkdir()

        for filename, data in lists.items():

            (root / "original_lists" / filename).write_bytes(data)
            (root / "list_new" / filename).write_bytes(data)

        folders = {
            item[0] for item in PLATFORM_MAPPING.values()
        }

        for folder in folders:
            (root / "roms" / folder).mkdir()

        (root / "card.json").write_text(
            json.dumps(metadata, indent=4),
            encoding="utf-8"
        )

        (root / "rom_inventory.json").write_text(
            json.dumps(
                inventory,
                ensure_ascii=False,
                indent=2
            ),
            encoding="utf-8"
        )

        result = validate_export_lists(
            root / "game_list.db",
            root / "list_new"
        )

        if result["status"] != "OK":
            raise ValueError("Listy niezgodne z baza")

        return {
            "root": root,
            "database": root / "game_list.db",
            "original_database": root / "original.db",
            "games": result["games"],
            "card": metadata
        }

    except Exception:
        shutil.rmtree(root)
        raise
