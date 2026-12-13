# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import os
import stat
import hashlib

from pathlib import Path

from app.core.card_detector import (
    DATA_OFFSET,
    DATA_SIZE,
    ROMS_OFFSET,
    ROMS_SIZE,
)

from app.core.card_exporter import (
    validate_export_image,
    extract_ext3_database,
)

from app.core.fat32_exporter import (
    validate_fat32_image,
    check_fat32_filesystem,
)

from app.core.write_guard import write_guard


def write_image_region(target, source, offset, size):

    source = Path(source).absolute()

    if source.resolve() != source:
        raise ValueError("Nieprawidlowa sciezka obrazu.")

    checksum = hashlib.sha256()

    with source.open("rb") as handle:

        info = os.fstat(handle.fileno())

        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Nieprawidlowy plik obrazu.")

        if info.st_size != size:
            raise ValueError("Nieprawidlowy rozmiar obrazu.")

        target.seek(offset)

        remaining = size

        while remaining:

            chunk = handle.read(
                min(4 * 1024 * 1024, remaining)
            )

            if not chunk:
                raise RuntimeError("Niepelny obraz zrodlowy.")

            target.write(chunk)
            checksum.update(chunk)
            remaining -= len(chunk)

    target.flush()
    os.fsync(target.fileno())

    target.seek(offset)

    verification = hashlib.sha256()
    remaining = size

    while remaining:

        chunk = target.read(
            min(4 * 1024 * 1024, remaining)
        )

        if not chunk:
            raise RuntimeError("Niepelny odczyt obrazu.")

        verification.update(chunk)
        remaining -= len(chunk)

    if checksum.digest() != verification.digest():
        raise RuntimeError("Niezgodna suma SHA256.")

    return {
        "offset": offset,
        "size": size,
        "sha256": verification.hexdigest(),
        "status": "OK",
    }


def assemble_export_image(
    full_image,
    ext3_image,
    fat32_image,
    database_size,
    database_sha256,
    backup_confirmed=False,
):

    if backup_confirmed is not True:
        raise PermissionError(
            "Wymagana kopia zapasowa karty microSD."
        )

    with write_guard():

        validate_export_image(full_image)
        validate_fat32_image(fat32_image)
        check_fat32_filesystem(fat32_image)

        database = extract_ext3_database(
            ext3_image, database_size
        )

        if database["sha256"] != database_sha256:
            raise RuntimeError("Niezgodna baza SQLite.")

        if Path(ext3_image).stat().st_size != DATA_SIZE:
            raise ValueError("Nieprawidlowy rozmiar EXT3.")

        if Path(fat32_image).stat().st_size != ROMS_SIZE:
            raise ValueError("Nieprawidlowy rozmiar FAT32.")

        with os.fdopen(
            os.open(
                full_image,
                os.O_RDWR | os.O_NOFOLLOW
            ),
            "r+b"
        ) as target:

            info = os.fstat(target.fileno())

            if not stat.S_ISREG(info.st_mode):
                raise ValueError(
                    "Dozwolony jest tylko plik obrazu."
                )

            if info.st_size != 62534975488:
                raise ValueError(
                    "Nieprawidlowy rozmiar pelnego obrazu."
                )

            fat32 = write_image_region(
                target,
                fat32_image,
                ROMS_OFFSET,
                ROMS_SIZE
            )

            ext3 = write_image_region(
                target,
                ext3_image,
                DATA_OFFSET,
                DATA_SIZE
            )

        validate_export_image(full_image)

        return {
            "image": str(full_image),
            "fat32": fat32,
            "ext3": ext3,
            "status": "OK",
        }
