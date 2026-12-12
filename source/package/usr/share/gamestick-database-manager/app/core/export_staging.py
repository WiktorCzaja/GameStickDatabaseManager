# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import os
import stat
import hashlib

from pathlib import Path


def stage_export_file(source_path, destination_path):

    source = Path(source_path).absolute()
    destination = Path(destination_path).absolute()

    if source.resolve() != source:
        raise ValueError("Niedozwolona sciezka zrodlowa")

    if destination.resolve() != destination:
        raise ValueError("Niedozwolona sciezka docelowa")

    if destination.exists():
        raise FileExistsError(destination)

    checksum = hashlib.sha256()
    total = 0
    created = False

    try:

        with os.fdopen(
            os.open(source, os.O_RDONLY | os.O_NOFOLLOW),
            "rb"
        ) as input_file:

            before = os.fstat(input_file.fileno())

            if not stat.S_ISREG(before.st_mode):
                raise ValueError("Nieprawidlowy plik zrodlowy")

            with destination.open("xb") as output_file:

                created = True

                while chunk := input_file.read(1024 * 1024):

                    output_file.write(chunk)
                    checksum.update(chunk)
                    total += len(chunk)

                output_file.flush()
                os.fsync(output_file.fileno())

            after = os.fstat(input_file.fileno())

            if (
                before.st_size != after.st_size
                or before.st_mtime_ns != after.st_mtime_ns
                or before.st_ctime_ns != after.st_ctime_ns
                or total != before.st_size
            ):
                raise RuntimeError(
                    "Plik zrodlowy zostal zmieniony"
                )

        with destination.open("rb") as handle:
            verified = hashlib.file_digest(
                handle, "sha256"
            ).hexdigest()

        if verified != checksum.hexdigest():
            raise RuntimeError("Niezgodna suma SHA256")

        return {
            "source": str(source),
            "destination": str(destination),
            "size": total,
            "sha256": verified,
            "status": "OK",
        }

    except BaseException:

        if created:
            destination.unlink(missing_ok=True)

        raise
