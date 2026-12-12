# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import struct
import os

SECTOR_SIZE = 512

DATA_OFFSET = 486539264
DATA_SIZE = 67108864

ROMS_OFFSET = 2004877312

# Zgodność ze starszymi modułami programu.
ROMS_SIZE = 5813305344


def detect_open_card(card, device):

    card.seek(0, os.SEEK_END)
    card_size = card.tell()
    card.seek(0)

    mbr = card.read(512)

    if len(mbr) != 512:
        return None

    if mbr[510:512] != b"\x55\xaa":
        return None

    partitions = []

    for i in range(4):
        offset = 446 + i * 16
        entry = mbr[offset:offset + 16]

        partition_type = entry[4]
        start, sectors = struct.unpack_from(
            "<II", entry, 8
        )

        if partition_type:
            partitions.append(
                (partition_type, start, sectors)
            )

    if len(partitions) != 2:
        return None

    if partitions[0] != (0x0C, 2048, 16384):
        return None

    ptype, start, sectors = partitions[1]

    if ptype != 0x83 or start != 18432:
        return None

    partition_end = (start + sectors) * SECTOR_SIZE

    if partition_end > card_size:
        return None

    if partition_end <= ROMS_OFFSET:
        return None

    if DATA_OFFSET + DATA_SIZE > ROMS_OFFSET:
        return None

    card.seek(DATA_OFFSET + 1024 + 56)

    if card.read(2) != b"\x53\xef":
        return None

    card.seek(ROMS_OFFSET)
    boot = card.read(512)

    if len(boot) != 512:
        return None

    if boot[82:90] != b"FAT32   ":
        return None

    if boot[510:512] != b"\x55\xaa":
        return None

    bps = struct.unpack_from("<H", boot, 11)[0]
    spc = boot[13]

    if bps != 512:
        return None

    if spc not in (1, 2, 4, 8, 16, 32, 64, 128):
        return None

    total_sectors = struct.unpack_from(
        "<H", boot, 19
    )[0]

    if total_sectors == 0:
        total_sectors = struct.unpack_from(
            "<I", boot, 32
        )[0]

    roms_size = total_sectors * bps

    if roms_size <= 0:
        return None

    if ROMS_OFFSET + roms_size > partition_end:
        return None

    maximum_roms_size = card_size - ROMS_OFFSET

    unused_bytes = maximum_roms_size - roms_size

    return {
        "device": str(device),
        "profile": "HiSilicon Hi3798Mv100",
        "card_size": card_size,
        "card_size_gib": round(card_size / 1024**3, 2),
        "data_offset": DATA_OFFSET,
        "data_size": DATA_SIZE,
        "roms_offset": ROMS_OFFSET,
        "roms_size": roms_size,
        "roms_size_gib": round(roms_size / 1024**3, 2),
        "partition_end": partition_end,
        "maximum_roms_size": maximum_roms_size,
        "unused_bytes": unused_bytes,
        "bytes_per_sector": bps,
        "sectors_per_cluster": spc,
        "cluster_size": bps * spc,
        "expansion_available": unused_bytes >= 1024**2
    }


def detect_card(device):

    with open(device, "rb") as card:
        return detect_open_card(card, device)
