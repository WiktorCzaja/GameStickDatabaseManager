# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from pathlib import Path

from app.core.export_preflight import check_export_preflight
from app.core.export_capacity import check_export_capacity

from app.core.card_exporter import (
    validate_export_image,
    prepare_ext3_database_export,
)

from app.core.fat32_exporter import (
    write_fat32_rom,
    delete_fat32_rom,
    read_fat32_rom_checksum,
    read_fat32_list,
    write_fat32_list,
    check_fat32_filesystem,
)

from app.core.export_rom_validator import validate_export_roms
from app.core.export_list_validator import parse_export_list
from app.core.platform_mapping import PLATFORM_MAPPING


def export_collection(
    full_image,
    fat32_image,
    original_database,
    modified_database,
    workspace_path,
    backup_confirmed=False,
):

    if backup_confirmed is not True:
        raise PermissionError(
            "Wymagane potwierdzenie wykonania kopii karty microSD."
        )

    root = Path(workspace_path).resolve()

    validate_export_image(full_image)

    preflight = check_export_preflight(
        fat32_image,
        original_database,
        modified_database,
        root / "list_new"
    )

    if preflight["status"] != "OK":
        raise RuntimeError("Kontrola przed eksportem nieudana.")

    plan = preflight["plan"]

    capacity = check_export_capacity(
        fat32_image, plan, root
    )

    if capacity["status"] != "OK":
        raise RuntimeError("Brak wolnego miejsca.")

    if not plan["database_changed"]:
        return {
            "status": "NO_CHANGES"
        }

    database = prepare_ext3_database_export(
        full_image,
        modified_database
    )

    added = []
    deleted = []
    updated_lists = []

    for record in capacity["roms"]:

        result = write_fat32_rom(
            fat32_image,
            record["category"],
            record["source"]
        )

        added.append(result)

    for category in plan["affected_categories"]:

        filename = PLATFORM_MAPPING[category][1]

        content = (
            root / "list_new" / filename
        ).read_bytes()

        parse_export_list(content)

        current = read_fat32_list(
            fat32_image, category
        )

        if current["content"] != content:

            result = write_fat32_list(
                fat32_image,
                category,
                content,
                current["sha256"]
            )

            updated_lists.append(result)

    for record in plan["roms"]["deleted"]:

        checksum = read_fat32_rom_checksum(
            fat32_image,
            record["category"],
            record["filename"]
        )

        result = delete_fat32_rom(
            fat32_image,
            record["category"],
            record["filename"],
            checksum["sha256"]
        )

        deleted.append(result)

    filesystem = check_fat32_filesystem(
        fat32_image
    )

    roms = validate_export_roms(
        fat32_image,
        modified_database
    )

    for category, mapping in PLATFORM_MAPPING.items():

        expected = (
            root / "list_new" / mapping[1]
        ).read_bytes()

        actual = read_fat32_list(
            fat32_image, category
        )

        if actual["content"] != expected:
            raise RuntimeError(
                f"Niezgodna lista: {mapping[1]}"
            )

    if roms["status"] != "OK":
        raise RuntimeError("Brak wymaganych ROM.")

    return {
        "database": database,
        "added_roms": added,
        "deleted_roms": deleted,
        "updated_lists": updated_lists,
        "filesystem": filesystem,
        "roms": roms,
        "status": "OK",
    }
