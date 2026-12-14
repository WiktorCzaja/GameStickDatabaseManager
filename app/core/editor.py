# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from app.core.paths import DATA_ROOT

import sqlite3
from pathlib import Path
from contextlib import closing

from app.core.backup import create_backup
from app.core.write_guard import write_guard


class GameEditor:

    def __init__(self, path):
        self.path = Path(path).resolve()

        workspace = (
            DATA_ROOT
            / "workspace"
        ).resolve()

        if not self.path.is_relative_to(workspace):
            raise PermissionError(
                "Edycja dozwolona tylko w katalogu workspace"
            )

        if not self.path.is_file():
            raise FileNotFoundError(self.path)

    @write_guard()
    def rename_game(self, game_id, new_name):

        new_name = new_name.strip()

        if not new_name:
            raise ValueError("Nazwa nie moze byc pusta")

        if len(new_name.encode("utf-8")) > 168:
            raise ValueError("Nazwa jest za dluga")

        if any(c in new_name for c in "\r\n\0<>"):
            raise ValueError("Niedozwolone znaki w nazwie")

        backup = create_backup(self.path)

        with closing(sqlite3.connect(
            self.path.as_uri() + "?mode=rw",
            uri=True
        )) as conn:

            with conn:
                cursor = conn.execute("""
                    UPDATE tbl_all
                    SET en_name = ?
                    WHERE game_id = ?
                """, (new_name, game_id))

                if cursor.rowcount != 1:
                    raise ValueError(
                        "Nieprawidlowy identyfikator gry"
                    )

                result = conn.execute(
                    "PRAGMA integrity_check"
                ).fetchone()[0]

                if result != "ok":
                    raise RuntimeError(
                        "Blad integralnosci bazy"
                    )

        return backup


    @write_guard()
    def delete_game(self, game_id):

        with closing(sqlite3.connect(
            self.path.as_uri() + "?mode=rw",
            uri=True
        )) as conn:

            with conn:
                conn.execute("BEGIN IMMEDIATE")

                count = conn.execute("""
                    SELECT COUNT(*)
                    FROM tbl_all
                    WHERE game_id = ?
                """, (game_id,)).fetchone()[0]

                if count != 1:
                    raise ValueError(
                        "Nieprawidlowy identyfikator gry"
                    )

                backup = create_backup(self.path)

                cursor = conn.execute("""
                    DELETE FROM tbl_all
                    WHERE game_id = ?
                """, (game_id,))

                if cursor.rowcount != 1:
                    raise RuntimeError(
                        "Blad usuwania rekordu"
                    )

                result = conn.execute(
                    "PRAGMA integrity_check"
                ).fetchone()[0]

                if result != "ok":
                    raise RuntimeError(
                        "Blad integralnosci bazy"
                    )

        return backup
