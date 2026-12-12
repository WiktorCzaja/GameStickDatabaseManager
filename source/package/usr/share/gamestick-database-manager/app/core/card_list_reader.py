# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import subprocess
import tempfile
from pathlib import Path

from platform_mapping import PLATFORM_MAPPING

MAX_LIST_SIZE = 2 * 1024**2
MAX_TOTAL_SIZE = 16 * 1024**2


def read_card_lists(source, profile):

    offset = profile["roms_offset"]
    device = f"/proc/self/fd/{source.fileno()}@@{offset}"

    filenames = sorted({
        item[1] for item in PLATFORM_MAPPING.values()
    })

    lists = {}
    total = 0

    with tempfile.TemporaryDirectory(
        prefix="gamestick_lists_"
    ) as directory:

        config = Path(directory) / "mtools.conf"
        config.touch(mode=0o600)

        env = {
            "PATH": "/usr/bin:/bin",
            "LC_ALL": "C.UTF-8",
            "HOME": directory,
            "MTOOLSRC": str(config)
        }

        for filename in filenames:

            with tempfile.TemporaryFile(
                dir=directory
            ) as output:

                result = subprocess.run(
                    [
                        "/usr/bin/prlimit",
                        f"--fsize={MAX_LIST_SIZE}",
                        "--core=0",
                        "--",
                        "/usr/bin/mtype",
                        "-i", device,
                        f"::/list_new/{filename}"
                    ],
                    stdout=output,
                    stderr=subprocess.PIPE,
                    stdin=subprocess.DEVNULL,
                    pass_fds=(source.fileno(),),
                    env=env,
                    timeout=10
                )

                if result.returncode != 0:
                    raise RuntimeError(
                        f"Blad odczytu listy: {filename}"
                    )

                output.seek(0)
                data = output.read(MAX_LIST_SIZE + 1)

            if len(data) > MAX_LIST_SIZE:
                raise ValueError("Zbyt duza lista")

            total += len(data)

            if total > MAX_TOTAL_SIZE:
                raise ValueError("Przekroczono limit list")

            lists[filename] = data

    return lists
