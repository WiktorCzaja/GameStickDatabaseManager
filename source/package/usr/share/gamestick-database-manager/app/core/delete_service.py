# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import sqlite3
from pathlib import Path
from contextlib import closing
from uuid import uuid4

from app.core.editor import GameEditor
from app.core.quarantine import quarantine_rom
from app.core.list_manager import remove_list_entry
from app.core.platform_mapping import get_platform_mapping


from app.core.transaction_lock import transaction_lock
from app.core.transaction_journal import pending_transactions


def delete_game(database_path, root, game_id):

    with transaction_lock():

        if pending_transactions():
            raise RuntimeError(
                "Najpierw odzyskaj przerwane transakcje"
            )

        return _delete_game(
            database_path,
            root,
            game_id
        )


from app.core.delete_database import (
    get_delete_references,
    delete_game_record
)

from app.core.delete_paths import prepare_delete_paths
from app.core.delete_backup import backup_delete_list
from app.core.delete_journal import create_delete_transaction
from app.core.backup import create_backup

from app.core.quarantine import (
    prepare_quarantine_path,
    move_rom_to_quarantine
)

from app.core.rom_manager import file_sha256
from app.core.list_manager import prepare_delete_list
from app.core.durable_storage import durable_write

from app.core.transaction_journal import (
    update_transaction,
    finish_transaction
)


def _delete_game(database_path, root, game_id):

    database = Path(database_path).absolute()

    with closing(sqlite3.connect(
        database.as_uri() + "?mode=rw",
        uri=True
    )) as conn:

        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("BEGIN IMMEDIATE")

        try:

            data = get_delete_references(conn, game_id)

            paths = prepare_delete_paths(
                database, root, data
            )

            source = paths["source_rom"]
            on_card = paths["on_card"]
            list_path = paths["list_path"]

            original = list_path.read_bytes()

            updated = prepare_delete_list(
                original,
                data["rom_filename"]
            )

            checksum = None if on_card else file_sha256(source)

            list_backup = backup_delete_list(list_path)

            if list_backup["path"].read_bytes() != original:
                raise RuntimeError("Niezgodna kopia listy")

            database_backup = create_backup(
                database,
                list_backup["path"].parent
            )

            quarantined = None

            if not on_card and not data["shared_rom"]:
                quarantined = prepare_quarantine_path(source)

            transaction = create_delete_transaction(
                database=database,
                database_backup=database_backup,
                list_path=list_path,
                list_backup=list_backup["path"],
                list_sha256=list_backup["sha256"],
                source_rom=source,
                quarantined_rom=quarantined,
                rom_sha256=checksum,
                game_id=game_id,
                rom_filename=data["rom_filename"],
                category=data["category"],
                shared_rom=data["shared_rom"],
                row_sha256=data["row_sha256"],
                on_card=on_card
            )

            update_transaction(transaction, "applying")

            if quarantined is not None:

                move_rom_to_quarantine(
                    source,
                    quarantined,
                    checksum
                )

            if list_path.read_bytes() != original:
                raise RuntimeError("Zmieniono liste gier")

            durable_write(list_path, updated)

            if list_path.read_bytes() != updated:
                raise RuntimeError("Blad zapisu listy")

            delete_game_record(
                conn,
                game_id,
                data["row_sha256"]
            )

            conn.commit()

        except Exception:

            conn.rollback()
            raise

    update_transaction(transaction, "committed")
    finish_transaction(transaction)

    return {
        "game_id": game_id,
        "rom_filename": data["rom_filename"],
        "shared_rom": data["shared_rom"],
        "on_card": on_card,
        "quarantined_rom": quarantined,
        "list_backup": list_backup["path"],
        "database_backup": database_backup
    }
