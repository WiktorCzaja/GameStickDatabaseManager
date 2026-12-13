# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import os
import shutil
import tempfile
import subprocess

from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
DIST = PROJECT / "dist"
VERSION = "1.0"
PACKAGE = "gamestick-database-manager"

HELPERS = Path("/usr/local/lib/gamestick-manager")

DIST.mkdir(exist_ok=True)

with tempfile.TemporaryDirectory(
    prefix="gamestick_deb_",
    dir=DIST
) as directory:

    root = Path(directory) / "package"

    appdir = root / "usr/share" / PACKAGE
    helperdir = root / "usr/lib/gamestick-manager"
    control = root / "DEBIAN"
    bindir = root / "usr/bin"
    desktopdir = root / "usr/share/applications"
    icondir = root / "usr/share/icons/hicolor/256x256/apps"
    docdir = root / "usr/share/doc" / PACKAGE
    policydir = root / "usr/share/polkit-1/actions"

    for path in (
        appdir, helperdir, control,
        bindir, desktopdir, icondir, docdir,
        policydir
    ):
        path.mkdir(parents=True, exist_ok=True)

    # Kopia programu

    shutil.copy2(PROJECT / "main.py", appdir)

    for name in ("app", "assets", "translations"):
        shutil.copytree(
            PROJECT / name,
            appdir / name,
            ignore=shutil.ignore_patterns(
                "__pycache__", "*.pyc"
            )
        )

    # Osobny katalog danych uzytkownika

    (appdir / "app/core/paths.py").write_text(
        '''# SPDX-License-Identifier: GPL-3.0-or-later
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
''',
        encoding="utf-8"
    )

    def add_paths_import(text):
        return (
            "from app.core.paths import DATA_ROOT\n\n"
            + text
        )

    # Zmiana sciezek w kopii instalacyjnej

    for path in (appdir / "app/core").glob("*.py"):

        text = path.read_text(encoding="utf-8")
        old = text

        text = text.replace(
            "Path(__file__).resolve().parents[2]",
            "DATA_ROOT"
        )

        if path.name == "backup.py":

            text = text.replace(
                '''(
            Path.home()
            / "GameStickDatabaseManager"
            / "backups"
        )''',
                '(DATA_ROOT / "backups")'
            )

        text = text.replace(
            '''Path(
    "/media/wiktor/OS/GameStickExportTest/export_test.img"
)''',
            '(DATA_ROOT / "workspace/image_tests/export_test.img")'
        )

        text = text.replace(
            '''Path(
    "/media/wiktor/OS/GameStickExportTest"
)''',
            '(DATA_ROOT / "workspace/image_tests")'
        )

        text = text.replace(
            "/usr/local/lib/gamestick-manager/",
            "/usr/lib/gamestick-manager/"
        )

        if text != old:

            if "DATA_ROOT" in text:
                text = add_paths_import(text)

            path.write_text(text, encoding="utf-8")

    # Glowne okno: zasoby pozostaja w katalogu programu

    path = appdir / "app/gui/main_window.py"

    text = path.read_text(encoding="utf-8")

    text = text.replace(
        '''Path(__file__).resolve().parents[2]
            / "workspace"''',
        '''DATA_ROOT
            / "workspace"'''
    )

    text = add_paths_import(text)

    path.write_text(text, encoding="utf-8")

    # Osobne ustawienia wersji instalacyjnej

    for path in (appdir / "app/gui").glob("*.py"):

        text = path.read_text(encoding="utf-8")

        text = text.replace(
            '"GameStickDatabaseManager"',
            '"GameStickDatabaseManagerInstalled"'
        )

        path.write_text(text, encoding="utf-8")

    # Inicjalizacja katalogow przed odzyskiwaniem

    path = appdir / "main.py"

    text = path.read_text(encoding="utf-8")

    text = (
        "from app.core.paths import initialize_data_dirs\n\n"
        + text
    )

    old = "        results = recover_pending_transactions()"

    assert old in text

    text = text.replace(
        old,
        """        initialize_data_dirs()
        results = recover_pending_transactions()""",
        1
    )

    path.write_text(text, encoding="utf-8")

    # Moduly administracyjne

    for name in (
        "card_detector.py",
        "card_export_executor.py",
        "card_helper.py",
        "card_list_reader.py",
        "card_rom_inventory.py",
        "card_writer.py",
        "fat32_analyzer.py",
        "platform_mapping.py"
    ):

        source = HELPERS / name

        text = source.read_text(encoding="utf-8")

        text = text.replace(
            "/usr/local/lib/gamestick-manager",
            "/usr/lib/gamestick-manager"
        )

        target = helperdir / name

        target.write_text(text, encoding="utf-8")

    # Polecenie uruchamiajace

    launcher = bindir / PACKAGE

    launcher.write_text(
        '''#!/bin/sh
if [ "$(id -u)" -eq 0 ]; then
    echo "Run GameStick Database Manager as a regular user."
    exit 1
fi

exec /usr/bin/python3 /usr/share/gamestick-database-manager/main.py "$@"
''',
        encoding="utf-8"
    )

    # Skrot w menu aplikacji

    (desktopdir / f"{PACKAGE}.desktop").write_text(
        '''[Desktop Entry]
Type=Application
Name=GameStick Database Manager
Comment=Manage GameStick microSD game collections
Comment[pl]=Zarządzanie kolekcją gier GameStick
Exec=gamestick-database-manager
Icon=gamestick-database-manager
Terminal=false
Categories=Game;Utility;
StartupNotify=true
''',
        encoding="utf-8"
    )

    shutil.copy2(
        PROJECT / "assets/icon.png",
        icondir / f"{PACKAGE}.png"
    )

    # Autoryzacja administratora

    (policydir / f"{PACKAGE}.policy").write_text(
        '''<?xml version="1.0" encoding="UTF-8"?>
<policyconfig>
    <vendor>Wiktor Czaja (wiki)</vendor>

    <action id="pl.wiktorczaja.gamestick.manage-card">

        <description>Access GameStick microSD card</description>
        <description xml:lang="pl">Dostęp do karty microSD GameStick</description>

        <message>Administrator authentication is required to access the GameStick card.</message>
        <message xml:lang="pl">Dostęp do karty GameStick wymaga autoryzacji administratora.</message>

        <defaults>
            <allow_any>no</allow_any>
            <allow_inactive>no</allow_inactive>
            <allow_active>auth_admin</allow_active>
        </defaults>

        <annotate key="org.freedesktop.policykit.exec.path">/usr/lib/gamestick-manager/card_helper.py</annotate>

    </action>
</policyconfig>
''',
        encoding="utf-8"
    )

    # Licencja i autor

    (docdir / "copyright").write_text(
        '''Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: GameStick Database Manager
Upstream-Contact: Wiktor Czaja (wiki)

Files: *
Copyright: 2026 Wiktor Czaja (wiki)
License: GPL-3+

License: GPL-3+
 This program is free software: you can redistribute it and/or
 modify it under the terms of the GNU General Public License
 as published by the Free Software Foundation, either version 3
 of the License, or (at your option) any later version.
 .
 On Debian systems, the complete license text is available
 in /usr/share/common-licenses/GPL-3.
''',
        encoding="utf-8"
    )

    # Zaleznosci

    (control / "control").write_text(
        f'''Package: {PACKAGE}
Version: {VERSION}
Architecture: all
Section: games
Priority: optional
Maintainer: Wiktor Czaja (wiki) <wiktorc80@gmail.com>
Depends: python3 (>= 3.11), python3-pyside6.qtcore, python3-pyside6.qtgui, python3-pyside6.qtwidgets, qt6-translations-l10n, pkexec, polkitd, util-linux, mount, dosfstools, mtools, e2fsprogs
Description: GameStick Database Manager
 Free and open source application for managing GameStick
 microSD game collections, ROM files and game databases.
''',
        encoding="utf-8"
    )

    # Uprawnienia

    for path in root.rglob("*"):
        path.chmod(0o755 if path.is_dir() else 0o644)

    launcher.chmod(0o755)
    (helperdir / "card_helper.py").chmod(0o755)

    # Kontrola kodu i pozostalosci po wersji deweloperskiej

    for path in root.rglob("*.py"):

        text = path.read_text(encoding="utf-8")
        compile(text, str(path), "exec")

        for forbidden in (
            "/media/wiktor/",
            "/home/wiktor/",
            "/usr/local/lib/gamestick-manager"
        ):
            if forbidden in text:
                raise RuntimeError(
                    f"Pozostala sciezka deweloperska: {path}"
                )

    # Budowa DEB

    output = DIST / f"{PACKAGE}_{VERSION}_all.deb"

    subprocess.run(
        [
            "dpkg-deb",
            "--root-owner-group",
            "--build",
            str(root),
            str(output)
        ],
        check=True
    )

    print()
    print("Budowanie instalatora: OK")
    print(output)
