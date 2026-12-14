# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from app.core.paths import DATA_ROOT

import sqlite3
import subprocess
from app.core.system_environment import system_environment
import shutil

from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
from datetime import datetime
from uuid import uuid4

from app.core.card_detector import detect_card


def extract_database(device):

    card = detect_card(device)

    if card is None:
        raise ValueError("Niezgodna karta GameStick")

    debugfs = shutil.which("debugfs")

    if debugfs is None:
        raise RuntimeError("Brak narzedzia debugfs")

    workspace = (
        DATA_ROOT
        / "workspace"
    ).resolve()

    with TemporaryDirectory(dir=workspace) as directory:

        temporary = Path(directory)
        image = temporary / "data.img"
        database = temporary / "game_list.db"

        with open(device, "rb") as source:
            source.seek(card["data_offset"])

            remaining = card["data_size"]

            with image.open("xb") as target:

                while remaining:
                    data = source.read(
                        min(1048576, remaining)
                    )

                    if not data:
                        raise IOError("Niepelny odczyt karty")

                    target.write(data)
                    remaining -= len(data)

        subprocess.run(
            [
                debugfs,
                "-R",
                "dump /res/game_list.db game_list.db",
                "data.img"
            ],
            cwd=temporary,
            capture_output=True,
            text=True,
            env=system_environment(),
            check=True
        )

        if not database.is_file():
            raise RuntimeError("Nie odnaleziono bazy")

        with closing(sqlite3.connect(
            database.as_uri() + "?mode=ro",
            uri=True
        )) as conn:

            integrity = conn.execute(
                "PRAGMA integrity_check"
            ).fetchall()

            if integrity != [("ok",)]:
                raise RuntimeError("Uszkodzona baza danych")

            columns = [
                row[1] for row in conn.execute(
                    "PRAGMA table_info(tbl_all)"
                )
            ]

            expected = [
                "game_id", "rom_base_name", "suffix",
                "en_name", "cn_name", "cn_match",
                "class_type", "emu_type", "img_name"
            ]

            if columns != expected:
                raise ValueError("Niezgodna struktura bazy")

            count = conn.execute(
                "SELECT COUNT(*) FROM tbl_all"
            ).fetchone()[0]

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S"
        )

        destination = workspace / (
            "card_" + timestamp + "_"
            + uuid4().hex[:8] + ".db"
        )

        with database.open("rb") as source:
            with destination.open("xb") as target:
                shutil.copyfileobj(source, target)

    return {
        "database": destination,
        "games": count,
        "profile": card["profile"]
    }
