# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import os
import sys
from pathlib import Path

RESOURCE_ROOT = Path(__file__).resolve().parents[2]

IS_INSTALLED = getattr(sys, "frozen", False)

SETTINGS_NAME = (
    "GameStickDatabaseManagerInstalled"
    if IS_INSTALLED else
    "GameStickDatabaseManager"
)


if IS_INSTALLED:

    xdg = Path(
        os.environ.get("XDG_DATA_HOME")
        or str(Path.home() / ".local/share")
    )

    if not xdg.is_absolute():
        xdg = Path.home() / ".local/share"

    DATA_ROOT = (
        xdg / "gamestick-database-manager"
    ).resolve()

else:

    DATA_ROOT = RESOURCE_ROOT

ASSETS = RESOURCE_ROOT / "assets"
TRANSLATIONS = RESOURCE_ROOT / "translations"

WORKSPACE = DATA_ROOT / "workspace"
BACKUPS = DATA_ROOT / "backups"
COLLECTIONS = WORKSPACE / "collections"
IMAGE_TESTS = WORKSPACE / "image_tests"

EXPORT_TEST_DIR = (
    IMAGE_TESTS
    if IS_INSTALLED else
    Path("/media/wiktor/OS/GameStickExportTest")
)

HELPER = Path(
    "/usr/lib/gamestick-manager/card_helper.py"
    if IS_INSTALLED else
    "/usr/local/lib/gamestick-manager/card_helper.py"
)


def initialize_data_dirs():

    for directory in (
        DATA_ROOT,
        WORKSPACE,
        COLLECTIONS,
        WORKSPACE / "export",
        WORKSPACE / "transactions",
        WORKSPACE / "quarantine",
        IMAGE_TESTS,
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
