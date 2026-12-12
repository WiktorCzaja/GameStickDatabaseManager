from app.core.paths import DATA_ROOT

# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import json
import re
import hashlib

from pathlib import Path

from app.core.transaction_journal import JOURNAL_DIR
from app.core.platform_mapping import (
    get_platform_mapping,
    validate_emulator
)


PROJECT = DATA_ROOT
WORKSPACE = (PROJECT / "workspace").resolve()
BACKUPS = (PROJECT / "backups" / "import").resolve()


def read_import_transaction(path):

    path = Path(path)

    if path.is_symlink():
        raise PermissionError("Dowiazanie symboliczne")

    path = path.resolve()

    if path.parent != JOURNAL_DIR.resolve():
        raise PermissionError("Nieprawidlowy dziennik")

    record = json.loads(path.read_text(encoding="utf-8"))

    if (
        record["version"] != 1
        or record["id"] != path.stem
        or record["operation"] != "import"
        or record["state"] not in (
            "prepared", "applying", "committed"
        )
    ):
        raise RuntimeError("Nieprawidlowy dziennik importu")

    details = record["details"]

    database = Path(details["database"])
    list_path = Path(details["list_path"])
    list_backup = Path(details["list_backup"])
    temporary = Path(details["temporary_rom"])
    destination = Path(details["destination_rom"])

    for item in (
        database, list_path, list_backup,
        temporary, destination
    ):
        if item.is_symlink() or item.resolve() != item:
            raise PermissionError("Niezgodna sciezka")

    if not database.is_relative_to(WORKSPACE):
        raise PermissionError("Baza poza workspace")

    if database.name != "game_list.db":
        raise ValueError("Nieprawidlowa baza")

    root = database.parent

    folder, list_file, _ = get_platform_mapping(
        details["category"]
    )

    validate_emulator(
        details["category"],
        details["emulator_id"]
    )

    filename = details["rom_filename"]

    if (
        not filename
        or filename in (".", "..")
        or any(c in filename for c in "/\\:\0\r\n<>")
    ):
        raise ValueError("Nieprawidlowa nazwa ROM")

    if list_path != root / "list_new" / list_file:
        raise PermissionError("Niezgodna lista")

    rom_dir = root / "roms" / folder

    if destination != rom_dir / filename:
        raise PermissionError("Niezgodny ROM")

    if temporary.parent != rom_dir:
        raise PermissionError("Niezgodny katalog ROM")

    if not re.fullmatch(
        r"\.import_[0-9a-f]{32}\.part",
        temporary.name
    ):
        raise ValueError("Niezgodny plik tymczasowy")

    if not list_backup.is_relative_to(BACKUPS):
        raise PermissionError("Niezgodna kopia listy")

    if list_backup.name != list_file:
        raise ValueError("Niezgodna nazwa kopii")

    for key in ("rom_sha256", "list_sha256"):
        if not re.fullmatch(r"[0-9a-f]{64}", details[key]):
            raise ValueError("Nieprawidlowy SHA256")

    original = list_backup.read_bytes()

    if hashlib.sha256(original).hexdigest() != details["list_sha256"]:
        raise RuntimeError("Uszkodzona kopia listy")

    return record


def recover_list_states(record):

    from app.core.list_manager import prepare_import_list

    details = record["details"]

    backup = Path(details["list_backup"])
    list_path = Path(details["list_path"])

    original = backup.read_bytes()

    if hashlib.sha256(original).hexdigest() != details["list_sha256"]:
        raise RuntimeError("Uszkodzona kopia listy")

    updated = prepare_import_list(
        original,
        details["rom_filename"],
        details["en_name"],
        details["cn_name"]
    )

    current = list_path.read_bytes()

    if current not in (original, updated):
        raise RuntimeError("Wykryto dodatkowe zmiany listy")

    return original, updated


def recover_rom_states(record):

    from app.core.rom_manager import file_sha256

    details = record["details"]

    temporary = Path(details["temporary_rom"])
    destination = Path(details["destination_rom"])
    checksum = details["rom_sha256"]

    for path in (temporary, destination):

        if path.is_symlink():
            raise PermissionError("Dowiazanie symboliczne")

        if path.exists() and not path.is_file():
            raise RuntimeError("Nieprawidlowy plik ROM")

    temporary_exists = temporary.is_file()
    destination_exists = destination.is_file()

    temporary_valid = (
        temporary_exists
        and file_sha256(temporary) == checksum
    )

    destination_valid = (
        destination_exists
        and file_sha256(destination) == checksum
    )

    if destination_exists and not destination_valid:
        raise RuntimeError("Niezgodny docelowy ROM")

    if temporary_exists and destination_exists:
        if not temporary.samefile(destination):
            raise RuntimeError("Niezgodne pliki ROM")

    return {
        "temporary_exists": temporary_exists,
        "temporary_valid": temporary_valid,
        "destination_exists": destination_exists,
        "destination_valid": destination_valid
    }


def recover_import(path):

    import sqlite3

    from contextlib import closing

    from app.core.import_database import get_import_state
    from app.core.identifiers import generate_img_name
    from app.core.durable_storage import (
        durable_write,
        sync_directory
    )

    record = read_import_transaction(path)
    details = record["details"]

    database = Path(details["database"])
    list_path = Path(details["list_path"])
    temporary = Path(details["temporary_rom"])
    destination = Path(details["destination_rom"])

    filename = Path(details["rom_filename"])

    data = {
        "rom_base_name": filename.stem,
        "suffix": filename.suffix,
        "en_name": details["en_name"],
        "cn_name": details["cn_name"],
        "category": details["category"],
        "emulator_id": details["emulator_id"],
        "img_name": generate_img_name(
            filename.stem,
            filename.suffix
        )
    }

    with closing(sqlite3.connect(
        database.as_uri() + "?mode=rw",
        uri=True
    )) as conn:

        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("BEGIN IMMEDIATE")

        if conn.execute(
            "PRAGMA integrity_check"
        ).fetchall() != [("ok",)]:
            raise RuntimeError("Uszkodzona baza")

        state = get_import_state(
            conn,
            details["game_id"],
            data
        )

        original, updated = recover_list_states(record)
        rom = recover_rom_states(record)

        if record["state"] == "prepared":

            if (
                state != "rolled_back"
                or rom["temporary_exists"]
                or rom["destination_exists"]
                or list_path.read_bytes() != original
            ):
                raise RuntimeError("Niezgodny stan prepared")

        if record["state"] == "committed":
            if state != "completed":
                raise RuntimeError("Niezgodny stan committed")

        if state == "completed":

            if not rom["destination_valid"]:
                raise RuntimeError("Brak poprawnego ROM")

            durable_write(list_path, updated)

            if rom["temporary_exists"]:
                temporary.unlink()

            sync_directory(destination.parent)

            expected = updated

        elif state == "rolled_back":

            durable_write(list_path, original)

            if rom["destination_exists"]:
                destination.unlink()

            if rom["temporary_exists"]:
                temporary.unlink()

            sync_directory(destination.parent)

            expected = original

        else:
            raise RuntimeError("Nieznany stan importu")

        if list_path.read_bytes() != expected:
            raise RuntimeError("Blad odzyskiwania listy")

        conn.commit()

    path = Path(path)
    path.unlink()
    sync_directory(path.parent)

    return state
