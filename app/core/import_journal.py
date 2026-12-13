# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from pathlib import Path

from app.core.transaction_journal import create_transaction


def create_import_transaction(
    database,
    list_path,
    list_backup,
    list_sha256,
    temporary_rom,
    destination_rom,
    rom_sha256,
    game_id,
    en_name,
    cn_name,
    category_id,
    emulator_id
):

    details = {
        "database": str(Path(database).resolve()),
        "list_path": str(Path(list_path).resolve()),
        "list_backup": str(Path(list_backup).resolve()),
        "list_sha256": list_sha256,
        "temporary_rom": str(Path(temporary_rom).resolve()),
        "destination_rom": str(Path(destination_rom).resolve()),
        "rom_sha256": rom_sha256,
        "game_id": game_id,
        "rom_filename": Path(destination_rom).name,
        "en_name": en_name,
        "cn_name": cn_name,
        "category": category_id,
        "emulator_id": emulator_id
    }

    return create_transaction("import", details)
