# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import os
import re
import json
import struct
import hashlib
import shutil

from contextlib import ExitStack

from card_writer import (
    open_card_for_write,
    open_fat32_loop,
    build_loop_rom_path,
    build_loop_list_path,
    verify_write_target,
    verify_card_sequence,
    verify_loop_geometry,
    read_loop_checksum,
    loop_target_exists,
    stage_write_payload,
    run_write_mtools,
    write_ext3_region
)


def read_exact(stream, size):

    data = stream.read(size)

    if len(data) != size:
        raise IOError("Niekompletne dane eksportu")

    return data


def validate_checksum(value):

    if not isinstance(value, str):
        raise ValueError("Brak SHA256")

    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("Nieprawidlowa suma SHA256")


def validate_payload(item, minimum, maximum):

    size = item["size"]

    if type(size) is not int:
        raise ValueError("Nieprawidlowy rozmiar")

    if not minimum <= size <= maximum:
        raise ValueError("Przekroczony limit rozmiaru")

    validate_checksum(item["sha256"])


def execute_export(stream):

    if os.geteuid() != 0:
        raise PermissionError("Wymagany administrator")

    length = struct.unpack(
        "<I", read_exact(stream, 4)
    )[0]

    if not 0 < length <= 4194304:
        raise ValueError("Nieprawidlowy manifest")

    manifest = json.loads(read_exact(stream, length))

    if manifest["version"] != 1:
        raise ValueError("Nieobslugiwana wersja eksportu")

    allow_dirty_repair = manifest.get(
        "allow_dirty_repair", False
    )

    if type(allow_dirty_repair) is not bool:
        raise ValueError("Nieprawidlowa zgoda na naprawe")

    allow_unmount = manifest.get("allow_unmount", False)

    if type(allow_unmount) is not bool:
        raise ValueError("Nieprawidlowa zgoda na odmontowanie")

    added = manifest["added"]
    deleted = manifest["deleted"]
    lists = manifest["lists"]
    ext3 = manifest["ext3"]

    if len(added) + len(deleted) > 40000:
        raise ValueError("Zbyt wiele operacji")

    if len(lists) > 27:
        raise ValueError("Zbyt wiele list")

    targets = set()

    for item in added + deleted:

        target = build_loop_rom_path(
            item["category"], item["filename"]
        )

        if not target.lower().endswith((".zip", ".img")):
            raise ValueError("Niedozwolony format ROM")

        if target.casefold() in targets:
            raise ValueError("Powtorzony ROM")

        targets.add(target.casefold())
        item["target"] = target

    for item in added:
        validate_payload(item, 1, 4294967295)

    for item in lists:

        validate_payload(item, 0, 2097152)
        validate_checksum(item["original_sha256"])

        target = build_loop_list_path(item["category"])

        if target.casefold() in targets:
            raise ValueError("Powtorzona lista")

        targets.add(target.casefold())
        item["target"] = target

    validate_payload(ext3, 67108864, 67108864)
    validate_checksum(ext3["original_sha256"])

    total = sum(
        item["size"] for item in added + lists
    ) + ext3["size"]

    if shutil.disk_usage("/var/tmp").free < total + 1073741824:
        raise RuntimeError("Za malo miejsca tymczasowego")

    with ExitStack() as stack:

        # Wszystkie dane przygotowujemy przed zapisem.
        for item in added + lists + [ext3]:

            item["staged"] = stack.enter_context(
                stage_write_payload(
                    stream,
                    item["size"],
                    item["sha256"]
                )
            )

        if stream.read(1):
            raise ValueError("Nadmiarowe dane eksportu")

        payload = ext3["staged"]["path"].read_bytes()

        if payload[1080:1082] != bytes.fromhex("53ef"):
            raise ValueError("Brak sygnatury EXT3")

        with open_card_for_write(
            manifest["card"],
            allow_unmount=allow_unmount
        ) as (source, card):

            cluster = card["cluster_size"]

            required = sum(
                ((item["size"] + cluster - 1) // cluster)
                * cluster
                for item in added + lists
            )

            required += 1048576
            required += len(added + lists) * cluster

            if required > card["free_bytes"]:
                raise RuntimeError("Za malo miejsca na karcie")

            # Kontrola oryginalnego obszaru EXT3.
            digest = hashlib.sha256()

            for position in range(0, 67108864, 1048576):

                verify_card_sequence(source, card)

                chunk = os.pread(
                    source.fileno(),
                    1048576,
                    card["data_offset"] + position
                )

                if len(chunk) != 1048576:
                    raise IOError("Niepelny odczyt EXT3")

                digest.update(chunk)

            if digest.hexdigest() != ext3["original_sha256"]:
                raise RuntimeError("Oryginalny EXT3 zostal zmieniony")

            with open_fat32_loop(
                source, card, readonly=False,
                allow_dirty_repair=allow_dirty_repair
            ) as device:

                # Kontrola celow przed pierwszym zapisem.
                for item in added:

                    verify_write_target(
                        device, "copy", item["target"]
                    )

                for item in lists:

                    verify_write_target(
                        device, "copy", item["target"]
                    )

                    actual = read_loop_checksum(
                        device, item["target"]
                    )

                    if actual["sha256"] != item["original_sha256"]:
                        raise RuntimeError("Zmieniono liste gier")

                for item in deleted:

                    verify_write_target(
                        device, "delete", item["target"]
                    )

                    actual = read_loop_checksum(
                        device, item["target"]
                    )

                    item["original_sha256"] = actual["sha256"]

                # Zapis nowych ROM.
                for item in added:

                    run_write_mtools(
                        source, card, device,
                        "copy",
                        ["payload.bin", item["target"]],
                        item["staged"]["directory"]
                    )

                # Aktualizacja list.
                for item in lists:

                    run_write_mtools(
                        source, card, device,
                        "copy",
                        ["-o", "payload.bin", item["target"]],
                        item["staged"]["directory"],
                        item["original_sha256"]
                    )

            # Zapis EXT3 po zamknieciu FAT32.
            write_ext3_region(
                source,
                card,
                payload,
                ext3["original_sha256"],
                ext3["sha256"]
            )

            # Usuwanie niepotrzebnych ROM.
            with open_fat32_loop(
                source, card, readonly=False
            ) as device:

                for item in deleted:

                    run_write_mtools(
                        source, card, device,
                        "delete",
                        [item["target"]],
                        ext3["staged"]["directory"],
                        item["original_sha256"]
                    )

            os.fsync(source.fileno())

            # Koncowa kontrola zapisanych plikow.
            with open_fat32_loop(
                source, card, readonly=True
            ) as device:

                for item in added + lists:

                    verify_card_sequence(source, card)
                    verify_loop_geometry(
                        device, card, readonly=True
                    )

                    actual = read_loop_checksum(
                        device, item["target"]
                    )

                    if (
                        actual["size"] != item["size"]
                        or actual["sha256"] != item["sha256"]
                    ):
                        raise RuntimeError(
                            "Blad koncowej weryfikacji: "
                            + item["target"]
                        )

                for item in deleted:

                    verify_card_sequence(source, card)

                    verify_loop_geometry(
                        device, card, readonly=True
                    )

                    if loop_target_exists(
                        device, item["target"]
                    ):
                        raise RuntimeError(
                            "ROM nie zostal usuniety: "
                            + item["target"]
                        )

            # Koncowa kontrola obszaru EXT3.
            digest = hashlib.sha256()
            remaining = card["data_size"]
            offset = card["data_offset"]

            while remaining:

                verify_card_sequence(source, card)

                chunk = os.pread(
                    source.fileno(),
                    min(1048576, remaining),
                    offset
                )

                if not chunk:
                    raise IOError(
                        "Niepelny odczyt koncowy EXT3"
                    )

                digest.update(chunk)
                offset += len(chunk)
                remaining -= len(chunk)

            if digest.hexdigest() != ext3["sha256"]:
                raise RuntimeError(
                    "Blad koncowej weryfikacji EXT3"
                )

            verify_card_sequence(source, card)

    return {
        "added": len(added),
        "deleted": len(deleted),
        "lists": len(lists),
        "status": "OK"
    }
