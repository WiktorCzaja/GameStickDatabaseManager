# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import sqlite3

from pathlib import Path
from contextlib import closing

from app.core.import_validation import prepare_import_data
from app.core.import_paths import prepare_import_paths
from app.core.import_inventory import check_inventory_conflict
from app.core.import_backup import backup_import_list
from app.core.import_journal import create_import_transaction

from app.core.import_database import (
    prepare_game_id,
    insert_game_record,
    get_import_state
)

from app.core.rom_manager import (
    stage_rom,
    publish_rom,
    file_sha256
)

from app.core.list_manager import prepare_import_list
from app.core.backup import create_backup

from app.core.durable_storage import (
    durable_write,
    sync_directory
)

from app.core.transaction_journal import (
    update_transaction,
    finish_transaction
)

from app.core.transaction_lock import transaction_lock
from app.core.transaction_journal import pending_transactions

from app.core.importer import GameImporter
from app.core.rom_manager import copy_rom
from app.core.list_manager import append_list_entry
from app.core.platform_mapping import get_platform_mapping


def import_game(
    database_path,
    root,
    rom_path,
    en_name,
    category_id,
    cn_name="",
    emulator_id=None
):

    with transaction_lock():

        if pending_transactions():
            raise RuntimeError(
                "Wykryto niedokonczona transakcje"
            )

        return _import_game(
            database_path,
            root,
            rom_path,
            en_name,
            category_id,
            cn_name,
            emulator_id
        )


def _import_game(
    database_path,
    root,
    rom_path,
    en_name,
    category_id,
    cn_name="",
    emulator_id=None
):

    data = prepare_import_data(
        rom_path,
        en_name,
        category_id,
        cn_name,
        emulator_id
    )

    check_inventory_conflict(root, data)

    paths = prepare_import_paths(
        database_path,
        root,
        data
    )

    database = paths["database"]
    list_path = paths["list_path"]
    temporary = paths["temporary_rom"]
    destination = paths["destination_rom"]

    with closing(sqlite3.connect(
        database.as_uri() + "?mode=rw",
        uri=True
    )) as conn:

        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("BEGIN IMMEDIATE")

        try:
            game_id = prepare_game_id(conn, data)

            original = list_path.read_bytes()

            updated = prepare_import_list(
                original,
                data["rom_filename"],
                data["en_name"],
                data["cn_name"]
            )

            list_backup = backup_import_list(list_path)

            if list_backup["path"].read_bytes() != original:
                raise RuntimeError("Niezgodna kopia listy")

            database_backup = create_backup(
                database,
                list_backup["path"].parent
            )

            checksum = file_sha256(data["source"])

            transaction = create_import_transaction(
                database=database,
                list_path=list_path,
                list_backup=list_backup["path"],
                list_sha256=list_backup["sha256"],
                temporary_rom=temporary,
                destination_rom=destination,
                rom_sha256=checksum,
                game_id=game_id,
                en_name=data["en_name"],
                cn_name=data["cn_name"],
                category_id=data["category"],
                emulator_id=data["emulator_id"]
            )

            update_transaction(transaction, "applying")

            staged_checksum = stage_rom(
                data["source"],
                temporary
            )

            if staged_checksum != checksum:
                raise RuntimeError("Zmieniono zrodlowy ROM")

            publish_rom(
                temporary,
                destination,
                checksum
            )

            if list_path.read_bytes() != original:
                raise RuntimeError("Zmieniono liste gier")

            durable_write(list_path, updated)

            if list_path.read_bytes() != updated:
                raise RuntimeError("Blad zapisu listy")

            insert_game_record(conn, game_id, data)

            conn.commit()

        except Exception:
            conn.rollback()
            raise

    update_transaction(transaction, "committed")
    finish_transaction(transaction)

    return {
        "game_id": game_id,
        "img_name": data["img_name"],
        "rom_folder": data["rom_folder"],
        "list_file": data["list_file"],
        "backup": database_backup,
        "list_backup": list_backup["path"],
        "rom_path": destination,
        "list_path": list_path
    }
