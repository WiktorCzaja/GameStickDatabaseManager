# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from pathlib import Path

from app.core.transaction_journal import create_transaction


def create_delete_transaction(
    database,
    database_backup,
    list_path,
    list_backup,
    list_sha256,
    source_rom,
    quarantined_rom,
    rom_sha256,
    game_id,
    rom_filename,
    category,
    shared_rom,
    row_sha256,
    on_card=False
):

    details = {
        "database": str(Path(database).resolve()),
        "database_backup": str(
            Path(database_backup).resolve()
        ),
        "list_path": str(Path(list_path).resolve()),
        "list_backup": str(Path(list_backup).resolve()),
        "list_sha256": list_sha256,
        "source_rom": str(Path(source_rom).resolve()),
        "quarantined_rom": (
            str(Path(quarantined_rom).resolve())
            if quarantined_rom is not None
            else None
        ),
        "rom_sha256": rom_sha256,
        "game_id": game_id,
        "rom_filename": rom_filename,
        "category": category,
        "shared_rom": shared_rom,
        "on_card": on_card,
        "row_sha256": row_sha256
    }

    return create_transaction("delete", details)
