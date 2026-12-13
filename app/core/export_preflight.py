# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from app.core.export_planner import (
    build_complete_export_plan,
)

from app.core.export_list_validator import (
    validate_export_lists,
)

from app.core.export_rom_validator import (
    validate_export_roms,
)

from app.core.fat32_exporter import (
    check_fat32_filesystem,
    get_fat32_free_space,
)

from app.core.write_guard import write_guard


def check_export_preflight(
    image_path,
    original_database,
    modified_database,
    list_directory
):

    with write_guard():

        filesystem = check_fat32_filesystem(
            image_path
        )

        plan = build_complete_export_plan(
            original_database,
            modified_database
        )

        lists = validate_export_lists(
            modified_database,
            list_directory
        )

        roms = validate_export_roms(
            image_path,
            original_database
        )

        capacity = get_fat32_free_space(
            image_path
        )

        ready = (
            filesystem["status"] == "OK"
            and lists["status"] == "OK"
            and roms["status"] == "OK"
        )

        return {
            "filesystem": filesystem,
            "plan": plan,
            "lists": lists,
            "roms": roms,
            "capacity": capacity,
            "status": "OK" if ready else "ERROR",
        }
