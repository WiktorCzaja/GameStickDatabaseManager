# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from pathlib import Path

from app.core.fat32_exporter import (
    check_fat32_capacity,
    prepare_fat32_rom_export,
)

from app.core.platform_mapping import PLATFORM_MAPPING
from app.core.rom_validator import validate_rom


def check_export_capacity(
    image_path,
    plan,
    workspace_path
):

    root = Path(workspace_path).resolve()

    sizes = []
    roms = []
    lists = []

    for record in plan["roms"]["added"]:

        category = record["category"]
        folder = PLATFORM_MAPPING[category][0]

        source = (
            root / "roms" / folder
            / record["filename"]
        )

        prepared = prepare_fat32_rom_export(
            image_path, category, source
        )

        validate_rom(source)

        sizes.append(prepared["size"])
        roms.append(prepared)

    for category in plan["affected_categories"]:

        filename = PLATFORM_MAPPING[category][1]

        path = root / "list_new" / filename

        if not path.is_file():
            raise FileNotFoundError(path)

        size = path.stat().st_size

        sizes.append(size)

        lists.append({
            "category": category,
            "filename": filename,
            "size": size,
        })

    capacity = check_fat32_capacity(
        image_path, sizes
    )

    return {
        "roms": roms,
        "lists": lists,
        "capacity": capacity,
        "status": (
            "OK"
            if capacity["can_export"]
            else "ERROR"
        ),
    }
