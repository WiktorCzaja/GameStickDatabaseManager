# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from app.core.paths import DATA_ROOT

import json
from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone

from app.core.durable_storage import (
    durable_write,
    sync_directory
)


JOURNAL_DIR = (
    DATA_ROOT
    / "workspace"
    / "transactions"
)


def create_transaction(operation, details):

    if operation not in ("rename", "import", "delete"):
        raise ValueError("Nieznana operacja")

    transaction_id = uuid4().hex

    record = {
        "version": 1,
        "id": transaction_id,
        "operation": operation,
        "state": "prepared",
        "created_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "details": details
    }

    path = JOURNAL_DIR / f"{transaction_id}.json"

    durable_write(
        path,
        json.dumps(
            record,
            ensure_ascii=False,
            indent=2
        ).encode("utf-8")
    )

    return path


def pending_transactions():

    return sorted(JOURNAL_DIR.glob("*.json"))


def update_transaction(path, state):

    path = Path(path).resolve()

    if path.parent != JOURNAL_DIR.resolve():
        raise ValueError("Nieprawidlowa sciezka dziennika")

    record = json.loads(path.read_text(encoding="utf-8"))

    transitions = {
        "prepared": ("applying",),
        "applying": ("committed",),
        "committed": ()
    }

    if state not in transitions.get(record["state"], ()):
        raise ValueError("Niedozwolona zmiana stanu")

    record["state"] = state
    record["updated_at"] = datetime.now(
        timezone.utc
    ).isoformat()

    durable_write(
        path,
        json.dumps(
            record,
            ensure_ascii=False,
            indent=2
        ).encode("utf-8")
    )

    return record


def finish_transaction(path):

    path = Path(path).resolve()

    if path.parent != JOURNAL_DIR.resolve():
        raise ValueError("Nieprawidlowa sciezka dziennika")

    record = json.loads(path.read_text(encoding="utf-8"))

    if record["state"] != "committed":
        raise RuntimeError("Transakcja niezakonczona")

    path.unlink()
    sync_directory(path.parent)
