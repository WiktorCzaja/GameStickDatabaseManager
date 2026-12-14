# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import os
import subprocess
from app.core.system_environment import system_environment
import stat

from pathlib import Path

IMAGE_SIZE = 67108864
MAX_DATABASE_SIZE = 67108864


def extract_database(image):

    if os.geteuid() == 0:
        raise RuntimeError("Ekstrakcja jako root jest zabroniona")

    image = Path(image).resolve(strict=True)

    if not image.is_file():
        raise ValueError("Nieprawidlowy plik obrazu")

    if image.stat().st_size != IMAGE_SIZE:
        raise ValueError("Nieprawidlowy rozmiar obrazu")

    database = image.parent / "game_list.db"

    if database.exists() or database.is_symlink():
        raise RuntimeError("Plik docelowy juz istnieje")

    try:
        result = subprocess.run(
            [
                "/usr/bin/prlimit",
                "--as=268435456",
                "--fsize=67108864",
                "--cpu=30",
                "--core=0",
                "--",
                "/usr/sbin/debugfs",
                "-R",
                "dump /res/game_list.db game_list.db",
                image.name
            ],
            cwd=image.parent,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=system_environment(),
            timeout=45
        )

        if result.returncode != 0:
            raise RuntimeError("Blad ekstrakcji debugfs")

        if not database.exists():
            raise RuntimeError("Nie odnaleziono bazy danych")

        info = database.lstat()

        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Nieprawidlowy typ pliku")

        if not 100 <= info.st_size <= MAX_DATABASE_SIZE:
            raise ValueError("Nieprawidlowy rozmiar bazy")

        with database.open("rb") as source:
            if source.read(16) != b"SQLite format 3" + bytes([0]):
                raise ValueError("Nieprawidlowy format SQLite")

        return database

    except Exception:
        database.unlink(missing_ok=True)
        raise
