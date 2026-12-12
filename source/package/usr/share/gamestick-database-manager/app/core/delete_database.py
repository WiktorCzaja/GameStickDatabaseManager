# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import hashlib
import json


def get_delete_record(conn, game_id):

    rows = conn.execute("""
        SELECT game_id,
               hex(CAST(rom_base_name AS BLOB)),
               hex(CAST(suffix AS BLOB)),
               hex(CAST(en_name AS BLOB)),
               hex(CAST(cn_name AS BLOB)),
               hex(CAST(cn_match AS BLOB)),
               class_type,
               emu_type,
               hex(CAST(img_name AS BLOB))
        FROM tbl_all
        WHERE game_id = ?
    """, (game_id,)).fetchall()

    if len(rows) > 1:
        raise RuntimeError("Niejednoznaczny rekord gry")

    if not rows:
        return None

    return rows[0]


def delete_record_sha256(record):

    if record is None:
        raise ValueError("Brak rekordu gry")

    data = json.dumps(
        record,
        ensure_ascii=True,
        separators=(",", ":")
    ).encode("utf-8")

    return hashlib.sha256(data).hexdigest()


def get_delete_state(conn, game_id, checksum):

    record = get_delete_record(conn, game_id)

    if record is None:
        return "completed"

    if delete_record_sha256(record) != checksum:
        raise RuntimeError("Niezgodny rekord gry")

    return "rolled_back"


def delete_game_record(conn, game_id, checksum):

    if not conn.in_transaction:
        raise RuntimeError("Brak aktywnej transakcji")

    record = get_delete_record(conn, game_id)

    if record is None:
        raise ValueError("Brak rekordu gry")

    if delete_record_sha256(record) != checksum:
        raise RuntimeError("Niezgodny SHA256 rekordu")

    cursor = conn.execute("""
        DELETE FROM tbl_all
        WHERE game_id = ?
    """, (game_id,))

    if cursor.rowcount != 1:
        raise RuntimeError("Blad usuwania rekordu")

    if get_delete_record(conn, game_id) is not None:
        raise RuntimeError("Rekord nadal istnieje")

    if conn.execute(
        "PRAGMA integrity_check"
    ).fetchall() != [("ok",)]:
        raise RuntimeError("Blad integralnosci SQLite")

    return game_id


def get_delete_references(conn, game_id):

    from app.core.platform_mapping import get_platform_mapping

    record = get_delete_record(conn, game_id)

    if record is None:
        raise ValueError("Brak rekordu gry")

    base = bytes.fromhex(record[1]).decode("utf-8")
    suffix = bytes.fromhex(record[2]).decode("utf-8")
    category = record[6]

    folder, list_file, _ = get_platform_mapping(category)

    references = []

    filename_key = (base + suffix).casefold()

    rows = conn.execute("""
        SELECT game_id, class_type,
               rom_base_name, suffix
        FROM tbl_all
    """)

    for other_id, other_category, other_base, other_suffix in rows:

        other_filename = other_base + other_suffix

        if other_filename.casefold() == filename_key:
            references.append(
                (other_id, other_category)
            )

    shared = False

    for other_id, other_category in references:

        if other_id == game_id:
            continue

        other_folder, _, _ = get_platform_mapping(
            other_category
        )

        if other_category == category:
            raise RuntimeError("Niejednoznaczny wpis gry")

        if other_folder == folder:
            shared = True

    return {
        "game_id": game_id,
        "rom_filename": base + suffix,
        "category": category,
        "rom_folder": folder,
        "list_file": list_file,
        "shared_rom": shared,
        "row_sha256": delete_record_sha256(record)
    }
