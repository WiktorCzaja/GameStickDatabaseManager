# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import os
import shutil
import tempfile
import subprocess

from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
DIST = PROJECT / "dist"
VERSION = "1.0-2"
PACKAGE = "gamestick-database-manager"

HELPERS = Path(__file__).resolve().parents[1] / "system"

DIST.mkdir(exist_ok=True)

with tempfile.TemporaryDirectory(
    prefix="gamestick_deb_",
    dir=DIST
) as directory:

    root = Path(directory) / "package"

    appdir = root / "usr/lib" / PACKAGE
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

    # Pakiet PyInstaller

    bundle = DIST / "linux" / PACKAGE

    if not (bundle / PACKAGE).is_file():
        raise RuntimeError("Brak skompilowanej aplikacji.")

    shutil.copytree(
        bundle,
        appdir,
        symlinks=True,
        dirs_exist_ok=True
    )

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

exec /usr/lib/gamestick-database-manager/gamestick-database-manager "$@"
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
        '''GameStick Database Manager - Copyright and licensing information
Upstream-Name: GameStick Database Manager
Upstream-Contact: Wiktor Czaja (wiki)

Copyright: 2026 Wiktor Czaja (wiki)
License: GPL-3+

The above copyright and license apply to the original
GameStick Database Manager application source code.

Bundled third-party components retain their respective
copyrights and licenses. See the licenses directory
for third-party licensing information.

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

    shutil.copy2(PROJECT / "LICENSE", docdir / "LICENSE")
    shutil.copytree(PROJECT / "packaging/licenses", docdir / "licenses")

    # Zaleznosci

    (control / "control").write_text(
        f'''Package: {PACKAGE}
Version: {VERSION}
Architecture: amd64
Section: games
Priority: optional
Maintainer: Wiktor Czaja (wiki) <wiktorc80@gmail.com>
Depends: libc6 (>= 2.35), python3 (>= 3.10), pkexec | policykit-1, polkitd | policykit-1, coreutils, util-linux, mount, dosfstools, mtools, e2fsprogs, libgl1, libegl1, libglib2.0-0t64 | libglib2.0-0, libdbus-1-3, libfontconfig1, libxkbcommon0, libxkbcommon-x11-0, libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libxcb-render-util0, libxcb-image0, libxcb-xkb1, libxcb-shape0, libgtk-3-0t64 | libgtk-3-0
Description: GameStick Database Manager
 Free and open source application for managing GameStick
 microSD game collections, ROM files and game databases.
''',
        encoding="utf-8"
    )

    # Uprawnienia

    for path in root.rglob("*"):

        if path.is_symlink():
            continue

        if appdir in path.parents:
            continue

        path.chmod(0o755 if path.is_dir() else 0o644)

    (appdir / PACKAGE).chmod(0o755)

    launcher.chmod(0o755)
    (helperdir / "card_helper.py").chmod(0o755)

    # Kontrola kodu i pozostalosci po wersji deweloperskiej

    for path in helperdir.glob("*.py"):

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

    output = DIST / f"{PACKAGE}_{VERSION.split("-")[0]}_amd64.deb"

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
