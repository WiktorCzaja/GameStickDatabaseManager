# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import shutil
import tempfile
import subprocess

from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "package"
DIST = ROOT / "dist"

DIST.mkdir(exist_ok=True)

with tempfile.TemporaryDirectory() as directory:

    target = Path(directory) / "package"

    shutil.copytree(
        SOURCE,
        target,
        ignore=shutil.ignore_patterns(
            "__pycache__", "*.pyc"
        )
    )

    for path in target.rglob("*"):
        path.chmod(0o755 if path.is_dir() else 0o644)

    (
        target / "usr/bin/gamestick-database-manager"
    ).chmod(0o755)

    (
        target / "usr/lib/gamestick-manager/card_helper.py"
    ).chmod(0o755)

    for path in target.rglob("*.py"):
        compile(path.read_text(encoding="utf-8"), str(path), "exec")

    output = DIST / "gamestick-database-manager_1.0_all.deb"

    subprocess.run(
        [
            "dpkg-deb",
            "--root-owner-group",
            "--build",
            str(target),
            str(output)
        ],
        check=True
    )

    print("Budowanie instalatora: OK")
    print(output)
