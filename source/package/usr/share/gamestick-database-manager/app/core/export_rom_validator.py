# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import subprocess
import tempfile

from pathlib import Path

from app.core.export_planner import (
    load_export_records,
    build_rom_references,
)

from app.core.fat32_exporter import (
    validate_fat32_image,
)

from app.core.platform_mapping import PLATFORM_MAPPING


def read_fat32_rom_inventory(image_path):

    validation = validate_fat32_image(image_path)

    folders = sorted({
        mapping[0]
        for mapping in PLATFORM_MAPPING.values()
    })

    inventory = {}

    with tempfile.TemporaryDirectory(
        prefix="gamestick_inventory_"
    ) as directory:

        config = Path(directory) / "mtools.conf"
        config.touch(mode=0o600)

        for folder in folders:

            target = f"::/roms/{folder}/"

            result = subprocess.run(
                [
                    "/usr/bin/mdir",
                    "-b",
                    "-i",
                    validation["path"],
                    target,
                ],
                capture_output=True,
                timeout=60,
                stdin=subprocess.DEVNULL,
                env={
                    "PATH": "/usr/bin:/bin",
                    "LC_ALL": "C.UTF-8",
                    "HOME": directory,
                    "MTOOLSRC": str(config),
                }
            )

            if result.returncode != 0:
                raise RuntimeError(
                    result.stderr.decode(
                        "utf-8", errors="replace"
                    )
                )

            for line in result.stdout.decode(
                "utf-8"
            ).splitlines():

                if not line.startswith(target):
                    raise ValueError(
                        f"Nieprawidlowa sciezka: {line}"
                    )

                filename = line[len(target):]

                if "/" in filename or "\\" in filename:
                    continue

                if Path(filename).suffix.lower() not in (
                    ".zip", ".img"
                ):
                    continue

                key = line.casefold()

                if key in inventory:
                    raise ValueError(
                        f"Niejednoznaczna sciezka: {line}"
                    )

                inventory[key] = line

    return inventory


def validate_export_roms(image_path, database_path):

    records = load_export_records(database_path)

    references = build_rom_references(records)

    inventory = read_fat32_rom_inventory(image_path)

    missing = sorted(
        set(references) - set(inventory)
    )

    unreferenced = sorted(
        set(inventory) - set(references)
    )

    return {
        "games": len(records),
        "required_roms": len(references),
        "available_roms": len(inventory),
        "missing": [
            references[key][0]["rom_path"]
            for key in missing
        ],
        "unreferenced": [
            inventory[key]
            for key in unreferenced
        ],
        "status": "OK" if not missing else "ERROR",
    }
