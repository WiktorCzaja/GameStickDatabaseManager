# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from contextlib import contextmanager

from app.core.transaction_lock import transaction_lock
from app.core.transaction_journal import pending_transactions


@contextmanager
def write_guard():

    with transaction_lock():

        if pending_transactions():
            raise RuntimeError(
                "Wykryto niezakończoną transakcję. "
                "Najpierw wykonaj odzyskiwanie danych."
            )

        yield
