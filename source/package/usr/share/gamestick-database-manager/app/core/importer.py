from app.core.paths import DATA_ROOT

# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import sqlite3
from pathlib import Path
from contextlib import closing

from app.core.backup import create_backup
from app.core.write_guard import write_guard
from app.core.rom_validator import validate_rom
from app.core.identifiers import generate_img_name
from app.core.platform_mapping import (
    get_platform_mapping,
    validate_emulator
)


class GameImporter:

    def __init__(self, path):
        self.path = Path(path).resolve()

        workspace = (
            DATA_ROOT
            / "workspace"
        ).resolve()

        if not self.path.is_relative_to(workspace):
            raise PermissionError(
                "Import dozwolony tylko w katalogu workspace"
            )

        if not self.path.is_file():
            raise FileNotFoundError(self.path)

    @write_guard()
    def add_game(
        self,
        rom_path,
        en_name,
        category_id,
        cn_name="",
        emulator_id=None
    ):

        rom_path = Path(rom_path)

        validate_rom(rom_path)

        rom_base_name = rom_path.stem
        suffix = rom_path.suffix

        en_name = en_name.strip()
        cn_name = cn_name.strip()

        if not en_name:
            raise ValueError("Nazwa gry nie moze byc pusta")

        for value, limit in (
            (rom_base_name, 128),
            (suffix, 12),
            (en_name, 168),
            (cn_name, 128)
        ):
            if len(value.encode("utf-8")) > limit:
                raise ValueError("Przekroczono limit znakow")

            if any(c in value for c in "\r\n\0<>"):
                raise ValueError("Niedozwolone znaki")

        folder, list_file, default_emulator = (
            get_platform_mapping(category_id)
        )

        if emulator_id is None:
            emulator_id = default_emulator

        validate_emulator(category_id, emulator_id)

        img_name = generate_img_name(
            rom_base_name,
            suffix
        )

        with closing(sqlite3.connect(
            self.path.as_uri() + "?mode=rw",
            uri=True
        )) as conn:

            conn.execute("PRAGMA synchronous=FULL")

            with conn:
                conn.execute("BEGIN IMMEDIATE")

                duplicate = conn.execute("""
                    SELECT game_id
                    FROM tbl_all
                    WHERE rom_base_name = ? COLLATE NOCASE
                      AND suffix = ? COLLATE NOCASE
                      AND class_type = ?
                """, (
                    rom_base_name,
                    suffix,
                    category_id
                )).fetchone()

                if duplicate:
                    raise ValueError(
                        "Gra istnieje juz w bazie"
                    )

                game_id = conn.execute("""
                    SELECT COALESCE(MAX(game_id), 0) + 1
                    FROM tbl_all
                """).fetchone()[0]

                backup = create_backup(self.path)

                conn.execute("""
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
                    rom_base_name,
                    suffix,
                    en_name,
                    cn_name,
                    "",
                    category_id,
                    emulator_id,
                    img_name
                ))

                result = conn.execute(
                    "PRAGMA integrity_check"
                ).fetchone()[0]

                if result != "ok":
                    raise RuntimeError(
                        "Blad integralnosci bazy"
                    )

        return {
            "game_id": game_id,
            "img_name": img_name,
            "rom_folder": folder,
            "list_file": list_file,
            "backup": backup
        }
