# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import subprocess
import tempfile

from pathlib import Path
from platform_mapping import PLATFORM_MAPPING


MAX_INVENTORY_SIZE = 8 * 1024**2


def read_rom_inventory(source, profile):

    offset = profile["roms_offset"]

    device = f"/proc/self/fd/{source.fileno()}@@{offset}"

    folders = sorted({
        item[0] for item in PLATFORM_MAPPING.values()
    })

    inventory = {}
    total = 0

    with tempfile.TemporaryDirectory(
        prefix="gamestick_inventory_"
    ) as directory:

        config = Path(directory) / "mtools.conf"
        config.touch(mode=0o600)

        env = {
            "PATH": "/usr/bin:/bin",
            "LC_ALL": "C.UTF-8",
            "HOME": directory,
            "MTOOLSRC": str(config)
        }

        for folder in folders:

            prefix = f"::/roms/{folder}/"

            with tempfile.TemporaryFile(dir=directory) as output:

                result = subprocess.run(
                    [
                        "/usr/bin/prlimit",
                        f"--fsize={MAX_INVENTORY_SIZE}",
                        "--core=0",
                        "--",
                        "/usr/bin/mdir",
                        "-b",
                        "-i",
                        device,
                        prefix
                    ],
                    stdout=output,
                    stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL,
                    pass_fds=(source.fileno(),),
                    env=env,
                    timeout=15
                )

                if result.returncode != 0:
                    raise RuntimeError(
                        f"Blad odczytu katalogu: {folder}"
                    )

                output.seek(0)
                data = output.read(MAX_INVENTORY_SIZE + 1)

            total += len(data)

            if total > MAX_INVENTORY_SIZE:
                raise ValueError("Przekroczono limit inwentarza")

            entries = []

            for line in data.decode("utf-8").splitlines():

                if not line.startswith(prefix):
                    raise ValueError("Nieprawidlowa sciezka ROM")

                name = line[len(prefix):]

                if not name:
                    continue

                name = name.rstrip("/")

                if not name or any(c in name for c in "/\\:\0"):
                    raise ValueError("Nieprawidlowa nazwa pliku")

                entries.append(name)

            inventory[folder] = sorted(
                set(entries),
                key=str.casefold
            )

    return inventory
