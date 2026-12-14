# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from app.core.paths import DATA_ROOT

import json
import re
import hashlib

from pathlib import Path

from app.core.transaction_journal import JOURNAL_DIR
from app.core.platform_mapping import get_platform_mapping

PROJECT = DATA_ROOT
WORKSPACE = (PROJECT / "workspace").resolve()
BACKUPS = PROJECT / "backups" / "delete"
QUARANTINE = WORKSPACE / "quarantine"


def read_delete_transaction(path):

    path = Path(path).absolute()

    if path.is_symlink() or path.resolve() != path:
        raise PermissionError("Nieprawidlowy dziennik")

    if path.parent != JOURNAL_DIR.resolve():
        raise PermissionError("Dziennik poza katalogiem")

    record = json.loads(path.read_text(encoding="utf-8"))

    if (
        record["version"] != 1
        or record["id"] != path.stem
        or record["operation"] != "delete"
        or record["state"] not in (
            "prepared", "applying", "committed"
        )
    ):
        raise RuntimeError("Nieprawidlowy dziennik")

    details = record["details"]

    details.setdefault("on_card", False)

    if type(details["on_card"]) is not bool:
        raise ValueError("Nieprawidlowy stan karty")

    if type(details["game_id"]) is not int:
        raise ValueError("Nieprawidlowy identyfikator")

    if details["game_id"] <= 0:
        raise ValueError("Nieprawidlowy identyfikator")

    if type(details["shared_rom"]) is not bool:
        raise ValueError("Nieprawidlowy stan ROM")

    database = Path(details["database"])
    database_backup = Path(details["database_backup"])
    list_path = Path(details["list_path"])
    list_backup = Path(details["list_backup"])
    source = Path(details["source_rom"])

    paths = [
        database,
        database_backup,
        list_path,
        list_backup,
        source
    ]

    destination = details["quarantined_rom"]

    if details["shared_rom"] or details["on_card"]:

        if destination is not None:
            raise RuntimeError("Niezgodna kwarantanna")

    else:

        if destination is None:
            raise RuntimeError("Brak sciezki kwarantanny")

        destination = Path(destination)
        paths.append(destination)

    for item in paths:

        if item.is_symlink() or item.resolve() != item:
            raise PermissionError("Nieprawidlowa sciezka")

    if not database.is_relative_to(WORKSPACE):
        raise PermissionError("Baza poza workspace")

    if database.name != "game_list.db":
        raise ValueError("Nieprawidlowa baza")

    root = database.parent

    if details["on_card"]:

        if root.parent != WORKSPACE / "collections":
            raise PermissionError("Nieprawidlowa kolekcja")

        if source.exists() or source.is_symlink():
            raise RuntimeError("Nieoczekiwany lokalny ROM")

        if details["rom_sha256"] is not None:
            raise ValueError("Nieprawidlowy SHA256 ROM")

    if root.is_relative_to(QUARANTINE):
        raise PermissionError("Baza w kwarantannie")

    folder, list_file, _ = get_platform_mapping(
        details["category"]
    )

    filename = details["rom_filename"]

    if (
        not filename
        or filename in (".", "..")
        or any(c in filename for c in "/\\:\r\n\0<>")
    ):
        raise ValueError("Nieprawidlowa nazwa ROM")

    if source != root / "roms" / folder / filename:
        raise PermissionError("Niezgodna sciezka ROM")

    if list_path != root / "list_new" / list_file:
        raise PermissionError("Niezgodna lista")

    if list_backup.parent.parent != BACKUPS:
        raise PermissionError("Niezgodny katalog kopii")

    if not re.fullmatch(
        r"[0-9a-f]{32}", list_backup.parent.name
    ):
        raise ValueError("Nieprawidlowy katalog kopii")

    if list_backup.name != list_file:
        raise ValueError("Niezgodna kopia listy")

    if database_backup.parent != list_backup.parent:
        raise PermissionError("Niezgodna kopia bazy")

    if database_backup == list_backup:
        raise ValueError("Konflikt kopii")

    if destination is not None:

        if destination.parent.parent != QUARANTINE:
            raise PermissionError("Niezgodna kwarantanna")

        if not re.fullmatch(
            r"[0-9a-f]{32}", destination.parent.name
        ):
            raise ValueError("Nieprawidlowa kwarantanna")

        if destination.name != filename:
            raise ValueError("Niezgodna nazwa ROM")

        if not destination.parent.is_dir():
            raise FileNotFoundError(destination.parent)

    for item in (
        database, database_backup, list_path, list_backup
    ):

        if not item.is_file():
            raise FileNotFoundError(item)

    for key in (
        "list_sha256", "rom_sha256", "row_sha256"
    ):

        if key == "rom_sha256" and details["on_card"]:
            continue

        if not re.fullmatch(r"[0-9a-f]{64}", details[key]):
            raise ValueError("Nieprawidlowy SHA256")

    original = list_backup.read_bytes()

    if hashlib.sha256(original).hexdigest() != details["list_sha256"]:
        raise RuntimeError("Uszkodzona kopia listy")

    return record


def verify_delete_database_backup(record):

    import sqlite3

    from contextlib import closing

    from app.core.delete_database import (
        get_delete_references
    )

    details = record["details"]

    database_backup = Path(details["database_backup"])

    with closing(sqlite3.connect(
        database_backup.as_uri() + "?mode=ro",
        uri=True
    )) as conn:

        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")

        if conn.execute(
            "PRAGMA integrity_check"
        ).fetchall() != [("ok",)]:
            raise RuntimeError("Uszkodzona kopia SQLite")

        data = get_delete_references(
            conn,
            details["game_id"]
        )

        for key in (
            "game_id",
            "rom_filename",
            "category",
            "shared_rom",
            "row_sha256"
        ):

            if data[key] != details[key]:
                raise RuntimeError(
                    "Niezgodna kopia SQLite: " + key
                )

    return data


def recover_delete_list_states(record):

    from app.core.list_manager import prepare_delete_list

    details = record["details"]

    backup = Path(details["list_backup"])
    list_path = Path(details["list_path"])

    original = backup.read_bytes()

    checksum = hashlib.sha256(original).hexdigest()

    if checksum != details["list_sha256"]:
        raise RuntimeError("Uszkodzona kopia listy")

    updated = prepare_delete_list(
        original,
        details["rom_filename"]
    )

    current = list_path.read_bytes()

    if current not in (original, updated):
        raise RuntimeError("Wykryto dodatkowe zmiany listy")

    return original, updated


def recover_delete_rom_state(record):

    from app.core.rom_manager import file_sha256
    from app.core.quarantine import get_quarantine_state

    details = record["details"]

    source = Path(details["source_rom"])
    checksum = details["rom_sha256"]

    if details.get("on_card", False):

        if source.exists() or source.is_symlink():
            raise RuntimeError("Nieoczekiwany lokalny ROM")

        if details["quarantined_rom"] is not None:
            raise RuntimeError("Niezgodna kwarantanna")

        return "shared"

    if details["shared_rom"]:

        if details["quarantined_rom"] is not None:
            raise RuntimeError("Niezgodna kwarantanna")

        if source.is_symlink() or source.resolve() != source:
            raise PermissionError("Nieprawidlowa sciezka ROM")

        if not source.is_file():
            raise FileNotFoundError(source)

        if file_sha256(source) != checksum:
            raise RuntimeError("Niezgodny SHA256 ROM")

        return "shared"

    destination = Path(details["quarantined_rom"])

    return get_quarantine_state(
        source,
        destination,
        checksum
    )


def validate_delete_recovery_state(
    journal_state,
    database_state,
    list_state,
    rom_state,
    shared_rom
):

    if journal_state not in (
        "prepared", "applying", "committed"
    ):
        raise RuntimeError("Nieznany stan dziennika")

    if database_state not in (
        "rolled_back", "completed"
    ):
        raise RuntimeError("Nieznany stan SQLite")

    if list_state not in ("original", "updated"):
        raise RuntimeError("Nieznany stan listy")

    if shared_rom:

        if rom_state != "shared":
            raise RuntimeError("Niezgodny wspoldzielony ROM")

    elif rom_state not in (
        "original", "linked", "quarantined"
    ):
        raise RuntimeError("Nieznany stan ROM")

    if journal_state == "prepared":

        if (
            database_state != "rolled_back"
            or list_state != "original"
            or rom_state != (
                "shared" if shared_rom else "original"
            )
        ):
            raise RuntimeError("Niezgodny stan prepared")

    if journal_state == "committed":

        if database_state != "completed":
            raise RuntimeError("Niezgodny stan committed")

    if database_state == "completed":

        if list_state != "updated":
            raise RuntimeError("Niezgodna lista po commit")

        if rom_state != (
            "shared" if shared_rom else "quarantined"
        ):
            raise RuntimeError("Niezgodny ROM po commit")

    return database_state


def restore_delete_files(record):

    from app.core.quarantine import restore_quarantined_rom
    from app.core.durable_storage import durable_write

    details = record["details"]

    original, updated = recover_delete_list_states(record)

    rom_state = recover_delete_rom_state(record)

    source = Path(details["source_rom"])
    list_path = Path(details["list_path"])

    if not (details["shared_rom"] or details.get("on_card", False)):

        destination = Path(details["quarantined_rom"])

        if rom_state in ("linked", "quarantined"):

            restore_quarantined_rom(
                source,
                destination,
                details["rom_sha256"]
            )

    if list_path.read_bytes() != original:

        durable_write(list_path, original)

    if list_path.read_bytes() != original:
        raise RuntimeError("Blad przywracania listy")

    expected = (
        "shared" if (
            details["shared_rom"] or details.get("on_card", False)
        ) else "original"
    )

    if recover_delete_rom_state(record) != expected:
        raise RuntimeError("Blad przywracania ROM")

    return "rolled_back"


def recover_delete(path):

    import sqlite3

    from contextlib import closing

    from app.core.delete_database import (
        get_delete_state,
        get_delete_references
    )

    from app.core.durable_storage import sync_directory

    path = Path(path).absolute()

    record = read_delete_transaction(path)

    details = record["details"]

    backup_data = verify_delete_database_backup(record)

    database = Path(details["database"])
    list_path = Path(details["list_path"])

    with closing(sqlite3.connect(
        database.as_uri() + "?mode=rw",
        uri=True
    )) as conn:

        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("BEGIN IMMEDIATE")

        try:

            if conn.execute(
                "PRAGMA integrity_check"
            ).fetchall() != [("ok",)]:
                raise RuntimeError("Uszkodzona baza SQLite")

            database_state = get_delete_state(
                conn,
                details["game_id"],
                details["row_sha256"]
            )

            if database_state == "rolled_back":

                current_data = get_delete_references(
                    conn,
                    details["game_id"]
                )

                if current_data != backup_data:
                    raise RuntimeError(
                        "Niezgodne referencje ROM"
                    )

            else:

                with closing(sqlite3.connect(
                    Path(details["database_backup"]).as_uri()
                    + "?mode=ro",
                    uri=True
                )) as backup_conn:

                    expected = backup_conn.execute("""
                        SELECT game_id, class_type,
                               rom_base_name, suffix
                        FROM tbl_all
                        WHERE game_id != ?
                    """, (details["game_id"],)).fetchall()

                current = conn.execute("""
                    SELECT game_id, class_type,
                           rom_base_name, suffix
                    FROM tbl_all
                """).fetchall()

                from collections import Counter

                if Counter(current) != Counter(expected):
                    raise RuntimeError(
                        "Niezgodne referencje po usunieciu"
                    )

            original, updated = recover_delete_list_states(
                record
            )

            list_state = (
                "original"
                if list_path.read_bytes() == original
                else "updated"
            )

            rom_state = recover_delete_rom_state(record)

            result = validate_delete_recovery_state(
                record["state"],
                database_state,
                list_state,
                rom_state,
                details["shared_rom"] or details["on_card"]
            )

            if result == "rolled_back":

                restore_delete_files(record)

            conn.commit()

        except Exception:

            conn.rollback()
            raise

    path.unlink()
    sync_directory(path.parent)

    return result
