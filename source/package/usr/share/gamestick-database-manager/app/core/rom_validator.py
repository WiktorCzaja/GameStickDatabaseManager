# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from pathlib import Path
import zipfile


def get_allowed_rom_suffixes(category_id):

    from app.core.platform_mapping import get_platform_mapping

    get_platform_mapping(category_id)

    if category_id == 7:
        return (".img",)

    return (".zip",)


def validate_rom(path, category_id=None):
    path = Path(path)

    if not path.is_file():
        raise FileNotFoundError(path)

    if path.stat().st_size == 0:
        raise ValueError("Plik ROM jest pusty")

    suffix = path.suffix.lower()

    if suffix not in (".zip", ".img"):
        raise ValueError("Nieobslugiwany format ROM")

    if category_id is not None:
        if suffix not in get_allowed_rom_suffixes(category_id):
            raise ValueError("Format ROM niezgodny z platforma")

    if suffix == ".zip":
        if not zipfile.is_zipfile(path):
            raise ValueError("Nieprawidlowe archiwum ZIP")

        with zipfile.ZipFile(path) as archive:
            files = [
                item for item in archive.infolist()
                if not item.is_dir()
                and item.file_size > 0
            ]

            if not files:
                raise ValueError("Archiwum ZIP jest puste")

            if any(item.flag_bits & 1
                   for item in archive.infolist()):
                raise ValueError("Archiwum jest zaszyfrowane")

            damaged = archive.testzip()

            if damaged is not None:
                raise ValueError(
                    f"Uszkodzony plik w ZIP: {damaged}"
                )

    return True
