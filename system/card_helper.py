#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import sys
import os
import json
import subprocess
import fcntl
import struct
import stat
import signal

sys.path.insert(0, "/usr/local/lib/gamestick-manager")

from card_detector import detect_open_card



def get_disk_sequence(device):

    result = fcntl.ioctl(
        device.fileno(),
        0x80081280,
        bytes(8)
    )

    return struct.unpack("=Q", result)[0]


def scan_cards():

    result = subprocess.run(
        [
            "/usr/bin/lsblk",
            "--json",
            "--bytes",
            "--nodeps",
            "--output",
            "PATH,SIZE,TYPE,TRAN,RM"
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=15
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
            with open(device["path"], "rb", buffering=0) as source:

                sequence = get_disk_sequence(source)

                card = detect_open_card(source, device["path"])

                if get_disk_sequence(source) != sequence:
                    continue

                if card is not None:
                    card["diskseq"] = sequence
                    card["capacity"] = int(device["size"])
                    cards.append(card)

        except OSError:
            continue

    return cards



def extract_image():

    cards = scan_cards()

    if len(cards) != 1:
        sys.exit("Wymagana dokladnie jedna karta GameStick")

    card = cards[0]

    if card["data_offset"] != 486539264:
        raise RuntimeError("Nieprawidlowy offset danych")

    if card["data_size"] != 67108864:
        raise RuntimeError("Nieprawidlowy rozmiar danych")

    with open(card["device"], "rb", buffering=0) as source:

        if not stat.S_ISBLK(os.fstat(source.fileno()).st_mode):
            raise RuntimeError("Nieprawidlowe urzadzenie blokowe")

        if get_disk_sequence(source) != card["diskseq"]:
            raise RuntimeError("Wykryto podmiane nosnika")

        detected = detect_open_card(source, card["device"])

        if detected is None:
            raise RuntimeError("Niezgodna struktura karty")

        if get_disk_sequence(source) != card["diskseq"]:
            raise RuntimeError("Zmiana nosnika")

        source.seek(card["data_offset"])
        remaining = card["data_size"]

        while remaining:

            data = source.read(min(1048576, remaining))

            if not data:
                raise IOError("Niepelny odczyt karty")

            if get_disk_sequence(source) != card["diskseq"]:
                raise RuntimeError("Nosnik zmieniony podczas odczytu")

            sys.stdout.buffer.write(data)
            remaining -= len(data)

        if get_disk_sequence(source) != card["diskseq"]:
            raise RuntimeError("Nosnik zmieniony podczas odczytu")

        sys.stdout.buffer.flush()


def main():

    if os.geteuid() != 0:
        sys.exit("Wymagana autoryzacja administratora")

    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.alarm(90)

    if sys.argv[1:] == ["scan"]:
        print(json.dumps(scan_cards()))

    elif sys.argv[1:] == ["extract-image"]:
        extract_image()

    else:
        sys.exit("Niedozwolona operacja")


if __name__ == "__main__":
    main()
