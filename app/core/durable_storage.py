# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def sync_directory(directory):
    directory = Path(directory)

    if os.name == "nt":
        raise NotImplementedError(
            "Windows directory sync not implemented"
        )

    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)

    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def durable_write(path, content):
    path = Path(path)
    temporary = None

    try:
        with NamedTemporaryFile(
            dir=path.parent,
            prefix=".transaction_",
            delete=False
        ) as f:

            temporary = Path(f.name)

            f.write(content)
            f.flush()
            os.fsync(f.fileno())

        os.replace(temporary, path)
        sync_directory(path.parent)

    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def sync_file(path):

    path = Path(path)

    with path.open("rb") as f:
        os.fsync(f.fileno())
