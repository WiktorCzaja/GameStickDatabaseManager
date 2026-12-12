# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import os
from pathlib import Path

xdg = Path(os.environ.get("XDG_DATA_HOME") or
           str(Path.home() / ".local/share"))

if not xdg.is_absolute():
    xdg = Path.home() / ".local/share"

DATA_ROOT = (xdg / "gamestick-database-manager").resolve()

WORKSPACE = DATA_ROOT / "workspace"
BACKUPS = DATA_ROOT / "backups"


def initialize_data_dirs():

    for directory in (
        DATA_ROOT,
        WORKSPACE,
        WORKSPACE / "export",
        WORKSPACE / "collections",
        WORKSPACE / "transactions",
        WORKSPACE / "quarantine",
        BACKUPS,
        BACKUPS / "import",
        BACKUPS / "delete",
        BACKUPS / "rename"
    ):
        directory.mkdir(
            mode=0o700,
            parents=True,
            exist_ok=True
        )
