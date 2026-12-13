# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)


def prepare_game_id(conn, data):

    if not conn.in_transaction:
        raise RuntimeError("Brak aktywnej transakcji")

    duplicate = conn.execute("""
        SELECT game_id
        FROM tbl_all
        WHERE rom_base_name = ? COLLATE NOCASE
          AND suffix = ? COLLATE NOCASE
          AND class_type = ?
    """, (
        data["rom_base_name"],
        data["suffix"],
        data["category"]
    )).fetchone()

    if duplicate is not None:
        raise ValueError("Gra istnieje juz w bazie")

    game_id = conn.execute("""
        SELECT COALESCE(MAX(game_id), 0) + 1
        FROM tbl_all
    """).fetchone()[0]

    return game_id


def insert_game_record(conn, game_id, data):

    if not conn.in_transaction:
        raise RuntimeError("Brak aktywnej transakcji")

    if prepare_game_id(conn, data) != game_id:
        raise RuntimeError("Niezgodny identyfikator gry")

    cursor = conn.execute("""
        INSERT INTO tbl_all (
            game_id,
            rom_base_name,
            suffix,
            en_name,
            cn_name,
            cn_match,
            class_type,
            emu_type,
            img_name
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        game_id,
        data["rom_base_name"],
        data["suffix"],
        data["en_name"],
        data["cn_name"],
        "",
        data["category"],
        data["emulator_id"],
        data["img_name"]
    ))

    if cursor.rowcount != 1:
        raise RuntimeError("Blad dodawania gry")

    if conn.execute(
        "PRAGMA integrity_check"
    ).fetchall() != [("ok",)]:
        raise RuntimeError("Blad integralnosci SQLite")

    return game_id


def get_import_state(conn, game_id, data):

    rows = conn.execute("""
        SELECT game_id, rom_base_name, suffix,
               en_name, cn_name, cn_match,
               class_type, emu_type, img_name
        FROM tbl_all
        WHERE game_id = ?
           OR (
               rom_base_name = ? COLLATE NOCASE
               AND suffix = ? COLLATE NOCASE
               AND class_type = ?
           )
    """, (
        game_id,
        data["rom_base_name"],
        data["suffix"],
        data["category"]
    )).fetchall()

    if not rows:
        return "rolled_back"

    expected = (
        game_id,
        data["rom_base_name"],
        data["suffix"],
        data["en_name"],
        data["cn_name"],
        "",
        data["category"],
        data["emulator_id"],
        data["img_name"]
    )

    if rows == [expected]:
        return "completed"

    raise RuntimeError("Niezgodny stan rekordu importu")
