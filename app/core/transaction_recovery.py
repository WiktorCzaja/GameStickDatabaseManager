# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from app.core.paths import DATA_ROOT

import json

from app.core.import_recovery import recover_import
from app.core.delete_recovery import recover_delete
import sqlite3

from pathlib import Path
from contextlib import closing

from app.core.durable_storage import (
    durable_write,
    sync_directory
)

from app.core.transaction_lock import transaction_lock

from app.core.transaction_journal import (
    JOURNAL_DIR,
    pending_transactions
)

from app.core.list_manager import generate_list_entry
from app.core.platform_mapping import get_platform_mapping


PROJECT = DATA_ROOT
WORKSPACE = (PROJECT / "workspace").resolve()
BACKUPS = (PROJECT / "backups" / "rename").resolve()


def recover_rename(path):

    if path.is_symlink():
        raise PermissionError("Dowiazanie symboliczne")

    path = path.resolve()

    if path.parent != JOURNAL_DIR.resolve():
        raise PermissionError("Nieprawidlowy dziennik")

    record = json.loads(path.read_text(encoding="utf-8"))

    if (
        record["version"] != 1
        or record["id"] != path.stem
        or record["operation"] != "rename"
        or record["state"] not in (
            "prepared", "applying", "committed"
        )
    ):
        raise RuntimeError("Nieprawidlowy dziennik")

    details = record["details"]

    database = Path(details["database"]).resolve()
    list_path = Path(details["list_path"]).resolve()
    list_backup = Path(details["list_backup"]).resolve()

    if not database.is_relative_to(WORKSPACE):
        raise PermissionError("Baza poza workspace")

    if database.name != "game_list.db":
        raise ValueError("Nieprawidlowa baza")

    _, list_file, _ = get_platform_mapping(
        details["category"]
    )

    expected_path = (
        database.parent / "list_new" / list_file
    )

    if list_path != expected_path:
        raise PermissionError("Nieprawidlowa lista")

    if not list_backup.is_relative_to(BACKUPS):
        raise PermissionError("Nieprawidlowa kopia")

    if list_backup.name != list_file:
        raise ValueError("Niezgodna kopia listy")

    original = list_backup.read_bytes()

    with closing(sqlite3.connect(
        database.as_uri() + "?mode=rw",
        uri=True
    )) as conn:

        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("BEGIN IMMEDIATE")

        if conn.execute(
            "PRAGMA integrity_check"
        ).fetchall() != [("ok",)]:
            raise RuntimeError("Uszkodzona baza")

        rows = conn.execute("""
            SELECT rom_base_name, suffix,
                   en_name, cn_name, class_type
            FROM tbl_all
            WHERE game_id = ?
        """, (details["game_id"],)).fetchall()

        if len(rows) != 1:
            raise RuntimeError("Nie znaleziono gry")

        base, suffix, name, cn_name, category = rows[0]

        filename = base + suffix

        if (
            filename != details["rom_filename"]
            or category != details["category"]
        ):
            raise RuntimeError("Niezgodna gra")

        old_entry = generate_list_entry(
            filename,
            details["old_name"],
            cn_name or ""
        )

        new_entry = generate_list_entry(
            filename,
            details["new_name"],
            cn_name or ""
        )

        prefix = f"<{filename}>".encode("utf-8")

        matches = [
            line for line in original.splitlines()
            if line.startswith(prefix)
        ]

        if matches != [old_entry]:
            raise RuntimeError("Niezgodna kopia listy")

        updated = original.replace(
            old_entry, new_entry, 1
        )

        if name == details["old_name"]:
            expected = original
            result = "rolled_back"

        elif name == details["new_name"]:
            expected = updated
            result = "completed"

        else:
            raise RuntimeError("Nieoczekiwana nazwa gry")

        if list_path.read_bytes() not in (
            original, updated
        ):
            raise RuntimeError(
                "Wykryto dodatkowe zmiany listy"
            )

        durable_write(list_path, expected)

        if list_path.read_bytes() != expected:
            raise RuntimeError("Blad odzyskiwania")

        conn.commit()

    path.unlink()
    sync_directory(path.parent)

    return result


def recover_pending_transactions():

    results = []

    with transaction_lock():

        for path in pending_transactions():
            if path.is_symlink():
                raise PermissionError("Dowiazanie symboliczne")

            record = json.loads(
                path.read_text(encoding="utf-8")
            )

            operation = record["operation"]

            if operation == "rename":
                result = recover_rename(path)

            elif operation == "import":
                result = recover_import(path)

            elif operation == "delete":
                result = recover_delete(path)

            else:
                raise RuntimeError(
                    "Nieobslugiwana transakcja"
                )

            results.append({
                "transaction": path.stem,
                "result": result
            })

    return results
