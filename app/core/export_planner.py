# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import sqlite3

from pathlib import Path
from contextlib import closing

from app.core.card_exporter import validate_export_database
from app.core.fat32_exporter import build_fat32_rom_path


def load_export_records(database_path):

    path = Path(database_path).absolute()

    validate_export_database(path)

    records = {}

    with closing(sqlite3.connect(
        path.as_uri() + "?mode=ro",
        uri=True
    )) as conn:

        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")

        conn.row_factory = sqlite3.Row

        rows = conn.execute("""
            SELECT
                game_id,
                rom_base_name,
                suffix,
                en_name,
                cn_name,
                CAST(cn_match AS BLOB) AS cn_match,
                class_type,
                emu_type,
                img_name
            FROM tbl_all
            ORDER BY game_id
        """)

        for row in rows:

            record = dict(row)
            game_id = record["game_id"]

            if type(game_id) is not int or game_id <= 0:
                raise ValueError("Nieprawidlowy identyfikator gry.")

            if game_id in records:
                raise ValueError("Powtorzony identyfikator gry.")

            filename = (
                record["rom_base_name"]
                + record["suffix"]
            )

            record["filename"] = filename

            record["rom_path"] = build_fat32_rom_path(
                record["class_type"],
                filename
            )

            records[game_id] = record

    return records


def compare_export_records(original, modified):

    original_ids = set(original)
    modified_ids = set(modified)

    added = []
    deleted = []
    changed = []

    for game_id in sorted(modified_ids - original_ids):
        added.append(modified[game_id])

    for game_id in sorted(original_ids - modified_ids):
        deleted.append(original[game_id])

    for game_id in sorted(original_ids & modified_ids):

        before = original[game_id]
        after = modified[game_id]

        differences = {
            field: {
                "before": before[field],
                "after": after[field],
            }
            for field in before
            if before[field] != after[field]
        }

        if differences:
            changed.append({
                "game_id": game_id,
                "before": before,
                "after": after,
                "differences": differences,
            })

    return {
        "added": added,
        "deleted": deleted,
        "changed": changed,
        "unchanged": (
            len(original_ids & modified_ids)
            - len(changed)
        ),
    }


def create_export_plan(original_path, modified_path):

    original = load_export_records(original_path)
    modified = load_export_records(modified_path)

    return compare_export_records(original, modified)


def build_rom_references(records):

    references = {}

    for game_id, record in records.items():

        key = record["rom_path"].casefold()

        references.setdefault(key, []).append({
            "game_id": game_id,
            "category": record["class_type"],
            "filename": record["filename"],
            "rom_path": record["rom_path"],
        })

    return references


def compare_rom_references(original, modified):

    before = build_rom_references(original)
    after = build_rom_references(modified)

    added = sorted(set(after) - set(before))
    deleted = sorted(set(before) - set(after))
    retained = sorted(set(before) & set(after))

    return {
        "added": [after[key][0] for key in added],
        "deleted": [before[key][0] for key in deleted],
        "retained": len(retained),
        "shared": [
            references
            for references in after.values()
            if len(references) > 1
        ],
    }


def build_complete_export_plan(
    original_path,
    modified_path
):

    original = load_export_records(original_path)
    modified = load_export_records(modified_path)

    games = compare_export_records(
        original, modified
    )

    roms = compare_rom_references(
        original, modified
    )

    categories = set()

    for record in games["added"]:
        categories.add(record["class_type"])

    for record in games["deleted"]:
        categories.add(record["class_type"])

    for change in games["changed"]:
        categories.add(change["before"]["class_type"])
        categories.add(change["after"]["class_type"])

    return {
        "original_games": len(original),
        "modified_games": len(modified),
        "games": games,
        "roms": roms,
        "affected_categories": sorted(categories),
        "database_changed": bool(
            games["added"]
            or games["deleted"]
            or games["changed"]
        ),
    }
