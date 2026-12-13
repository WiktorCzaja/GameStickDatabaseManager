# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import sqlite3
from pathlib import Path


class GameDatabase:

    def __init__(self, path):
        self.path = Path(path).resolve()

        if not self.path.is_file():
            raise FileNotFoundError(self.path)

    def connect(self):
        return sqlite3.connect(
            self.path.as_uri() + "?mode=ro",
            uri=True
        )

    def integrity_check(self):
        with self.connect() as conn:
            return conn.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

    def count_games(self):
        with self.connect() as conn:
            return conn.execute(
                "SELECT COUNT(*) FROM tbl_all"
            ).fetchone()[0]

    def get_games(self):
        with self.connect() as conn:
            conn.row_factory = sqlite3.Row

            return conn.execute("""
                SELECT game_id,
                       rom_base_name,
                       suffix,
                       en_name,
                       cn_name,
                       class_type,
                       emu_type,
                       img_name
                FROM tbl_all
                ORDER BY game_id
            """).fetchall()

    def get_platforms(self):
        with self.connect() as conn:
            return conn.execute("""
                SELECT emu_type, COUNT(*)
                FROM tbl_all
                GROUP BY emu_type
                ORDER BY emu_type
            """).fetchall()
