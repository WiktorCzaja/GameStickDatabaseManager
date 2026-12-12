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

sys.path.insert(0, "/usr/lib/gamestick-manager")

from card_detector import detect_open_card
from fat32_analyzer import analyze_fat32
from card_list_reader import read_card_lists
from card_rom_inventory import read_rom_inventory
from card_rom_inventory import read_rom_inventory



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



def analyze_card():

    cards = scan_cards()

    if len(cards) != 1:
        raise RuntimeError(
            "Wymagana dokladnie jedna karta GameStick"
        )

    card = cards[0]

    with open(card["device"], "rb", buffering=0) as source:

        if not stat.S_ISBLK(os.fstat(source.fileno()).st_mode):
            raise RuntimeError("Nieprawidlowe urzadzenie")

        if get_disk_sequence(source) != card["diskseq"]:
            raise RuntimeError("Wykryto podmiane nosnika")

        detected = detect_open_card(source, card["device"])

        if detected is None:
            raise RuntimeError("Niezgodna struktura karty")

        if get_disk_sequence(source) != card["diskseq"]:
            raise RuntimeError("Zmiana nosnika")

        usage = analyze_fat32(source, detected)

        if get_disk_sequence(source) != card["diskseq"]:
            raise RuntimeError("Nosnik zmieniony podczas analizy")

        detected.update(usage)
        detected["diskseq"] = card["diskseq"]

    return detected


def extract_image(
    with_analysis=False,
    with_lists=False
):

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

        if with_analysis:

            usage = analyze_fat32(source, detected)

            if get_disk_sequence(source) != card["diskseq"]:
                raise RuntimeError("Nosnik zmieniony podczas analizy")

            detected.update(usage)
            detected["diskseq"] = card["diskseq"]

            if with_lists:

                lists = read_card_lists(source, detected)

                if get_disk_sequence(source) != card["diskseq"]:
                    raise RuntimeError("Nosnik zmieniony podczas odczytu list")

                detected["lists"] = {
                    name: len(data)
                    for name, data in lists.items()
                }



            if with_lists:

                inventory = read_rom_inventory(source, detected)

                if get_disk_sequence(source) != card["diskseq"]:
                    raise RuntimeError("Nosnik zmieniony podczas odczytu inwentarza")

                inventory_data = json.dumps(
                    inventory,
                    ensure_ascii=False
                ).encode("utf-8")

                if len(inventory_data) > 8388608:
                    raise ValueError("Zbyt duzy inwentarz")

                detected["inventory_size"] = len(inventory_data)

            metadata = json.dumps(detected).encode("utf-8")

            if len(metadata) > 4096:
                raise RuntimeError("Zbyt duze metadane")

            sys.stdout.buffer.write(
                struct.pack("<I", len(metadata))
            )

            sys.stdout.buffer.write(metadata)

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

        if with_lists:

            for filename in sorted(lists):
                sys.stdout.buffer.write(lists[filename])



            sys.stdout.buffer.write(inventory_data)

        sys.stdout.buffer.flush()


def main():

    if os.geteuid() != 0:
        sys.exit("Wymagana autoryzacja administratora")

    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    if sys.argv[1:] == ["export-physical"]:

        from card_export_executor import execute_export

        result = execute_export(sys.stdin.buffer)
        print(json.dumps(result))
        return

    signal.alarm(90)

    if sys.argv[1:] == ["scan"]:
        print(json.dumps(scan_cards()))

    elif sys.argv[1:] == ["analyze"]:
        print(json.dumps(analyze_card()))

    elif sys.argv[1:] == ["extract-collection"]:
        extract_image(
            with_analysis=True,
            with_lists=True
        )

    elif sys.argv[1:] == ["extract-with-analysis"]:
        extract_image(with_analysis=True)

    elif sys.argv[1:] == ["extract-image"]:
        extract_image()

    else:
        sys.exit("Niedozwolona operacja")


if __name__ == "__main__":
    main()
