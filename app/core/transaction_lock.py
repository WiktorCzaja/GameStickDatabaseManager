# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from app.core.paths import DATA_ROOT

import os

from pathlib import Path
from contextlib import contextmanager


LOCK_PATH = (
    DATA_ROOT
    / "workspace"
    / "transactions"
    / "transaction.lock"
)


@contextmanager
def transaction_lock():

    if os.name != "posix":
        raise NotImplementedError(
            "Platforma jeszcze nieobslugiwana"
        )

    import fcntl

    with LOCK_PATH.open("a+b") as lock:

        try:
            fcntl.flock(
                lock.fileno(),
                fcntl.LOCK_EX | fcntl.LOCK_NB
            )

        except BlockingIOError:
            raise RuntimeError(
                "Inna transakcja jest w toku"
            ) from None

        try:
            yield

        finally:
            fcntl.flock(
                lock.fileno(),
                fcntl.LOCK_UN
            )
