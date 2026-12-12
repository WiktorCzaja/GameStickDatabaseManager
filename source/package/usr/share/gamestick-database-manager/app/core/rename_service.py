from app.core.paths import DATA_ROOT

# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import sqlite3

from pathlib import Path
from contextlib import closing
from app.core.durable_storage import durable_write, sync_directory
from uuid import uuid4

from app.core.editor import GameEditor
from app.core.transaction_lock import transaction_lock
from app.core.transaction_journal import (
    pending_transactions,
    create_transaction,
    update_transaction,
    finish_transaction
)
from app.core.backup import create_backup
from app.core.list_manager import rename_list_entry
from app.core.list_manager import generate_list_entry
from app.core.platform_mapping import get_platform_mapping


def restore_list(path, content):
    durable_write(path, content)


def rename_game(database_path, root, game_id, new_name):

    with transaction_lock():

        if pending_transactions():
            raise RuntimeError(
                "Wykryto niedokonczona transakcje"
            )

        return _rename_game(
            database_path, root, game_id, new_name
        )


def _rename_game(database_path, root, game_id, new_name):

    root = Path(root).resolve()
    editor = GameEditor(database_path)

    workspace = (
        DATA_ROOT
        / "workspace"
    ).resolve()

    if not root.is_relative_to(workspace):
        raise PermissionError("Operacja tylko w workspace")

    if editor.path != root / "game_list.db":
        raise ValueError("Baza nie nalezy do kolekcji")

    new_name = new_name.strip()

    if not new_name:
        raise ValueError("Pusta nazwa gry")

    if len(new_name.encode("utf-8")) > 168:
        raise ValueError("Nazwa jest za dluga")

    if any(c in new_name for c in "\r\n\0<>"):
        raise ValueError("Niedozwolone znaki")

    list_changed = False
    transaction_path = None

    with closing(sqlite3.connect(
        editor.path.as_uri() + "?mode=rw",
        uri=True
    )) as conn:

        try:
            conn.execute("PRAGMA synchronous=FULL")
            conn.execute("BEGIN IMMEDIATE")

            rows = conn.execute("""
                SELECT rom_base_name, suffix,
                       en_name, cn_name, class_type
                FROM tbl_all
                WHERE game_id = ?
            """, (game_id,)).fetchall()

            if len(rows) != 1:
                raise ValueError(
                    "Nieprawidlowy identyfikator gry"
                )

            base, suffix, old_name, cn_name, category = rows[0]

            filename = base + suffix

            if (
                Path(filename).name != filename
                or any(c in filename for c in "/\\:\0")
                or filename in ("", ".", "..")
            ):
                raise ValueError("Nieprawidlowa nazwa ROM")

            _, list_file, _ = get_platform_mapping(category)

            list_path = root / "list_new" / list_file

            if not list_path.resolve().is_relative_to(root):
                raise PermissionError("Nieprawidlowa sciezka")

            if list_path.is_symlink():
                raise PermissionError("Dowiazanie symboliczne")

            if not list_path.is_file():
                raise FileNotFoundError(list_path)

            original_list = list_path.read_bytes()

            expected_entry = generate_list_entry(
                filename,
                old_name,
                cn_name or ""
            )

            prefix = f"<{filename}>".encode("utf-8")

            matches = [
                line for line in original_list.splitlines()
                if line.startswith(prefix)
            ]

            if matches != [expected_entry]:
                raise ValueError(
                    "Niezgodnosc bazy i listy gier"
                )

            backup_dir = (
                workspace.parent
                / "backups"
                / "rename"
                / uuid4().hex
            )

            backup_dir.mkdir(parents=True, exist_ok=False)

            list_backup = backup_dir / list_file
            durable_write(list_backup, original_list)
            sync_directory(backup_dir.parent)
            sync_directory(backup_dir.parent.parent)

            database_backup = create_backup(
                editor.path,
                backup_dir
            )

            transaction_path = create_transaction(
                "rename",
                {
                    "database": str(editor.path),
                    "list_path": str(list_path),
                    "database_backup": str(database_backup),
                    "list_backup": str(list_backup),
                    "game_id": game_id,
                    "rom_filename": filename,
                    "category": category,
                    "old_name": old_name,
                    "new_name": new_name
                }
            )

            update_transaction(
                transaction_path,
                "applying"
            )

            cursor = conn.execute("""
                UPDATE tbl_all
                SET en_name = ?
                WHERE game_id = ?
            """, (new_name, game_id))

            if cursor.rowcount != 1:
                raise RuntimeError("Blad aktualizacji bazy")

            list_changed = True

            result = rename_list_entry(
                list_path,
                filename,
                new_name
            )

            expected_new = generate_list_entry(
                filename,
                new_name,
                cn_name or ""
            )

            if result["new_entry"].rstrip(b"\r\n") != expected_new:
                raise RuntimeError("Blad aktualizacji listy")

            updated_list = list_path.read_bytes()

            if updated_list != original_list.replace(
                result["old_entry"],
                result["new_entry"],
                1
            ):
                raise RuntimeError("Niezgodna zawartosc listy")

            integrity = conn.execute(
                "PRAGMA integrity_check"
            ).fetchall()

            if integrity != [("ok",)]:
                raise RuntimeError("Blad integralnosci bazy")

            conn.commit()

        except Exception:
            try:
                conn.rollback()
            finally:
                if list_changed and transaction_path is None:
                    restore_list(list_path, original_list)

            raise

    if transaction_path is not None:
        update_transaction(
            transaction_path,
            "committed"
        )

        finish_transaction(transaction_path)

    return {
        "game_id": game_id,
        "rom_filename": filename,
        "old_name": old_name,
        "new_name": new_name,
        "list_backup": list_backup,
        "database_backup": database_backup
    }
