# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import json
import subprocess
from app.core.system_environment import system_environment

from app.core.card_detector import detect_card


def scan_cards():

    result = subprocess.run(
        [
            "lsblk",
            "--json",
            "--bytes",
            "--nodeps",
            "--output",
            "PATH,SIZE,TYPE,TRAN,RM"
        ],
        capture_output=True,
        text=True,
        env=system_environment(),
        check=True
    )

    devices = json.loads(result.stdout)
    cards = []

    for device in devices["blockdevices"]:

        if device["type"] != "disk":
            continue

        if device["tran"] != "usb":
            continue

        if not device["rm"]:
            continue

        if int(device["size"] or 0) < 7818182656:
            continue

        try:
            detected = detect_card(device["path"])

            if detected is not None:
                detected["capacity"] = int(device["size"])
                cards.append(detected)

        except PermissionError:
            raise PermissionError(
                "Brak uprawnien do odczytu "
                + device["path"]
            )

        except OSError:
            continue

    return cards
