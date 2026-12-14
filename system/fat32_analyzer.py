# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import struct
import time


def analyze_fat32(card, profile):

    start = time.monotonic()

    offset = profile["roms_offset"]
    size = profile["roms_size"]

    card.seek(offset)
    boot = card.read(512)

    if len(boot) != 512:
        raise IOError("Niepelny odczyt FAT32")

    if boot[82:90] != b"FAT32   ":
        raise ValueError("Niezgodny system plikow")

    if boot[510:512] != b"\x55\xaa":
        raise ValueError("Nieprawidlowa sygnatura FAT32")

    bps = struct.unpack_from("<H", boot, 11)[0]
    spc = boot[13]
    reserved = struct.unpack_from("<H", boot, 14)[0]
    fats = boot[16]
    fat_size = struct.unpack_from("<I", boot, 36)[0]
    flags = struct.unpack_from("<H", boot, 40)[0]

    sectors = struct.unpack_from("<H", boot, 19)[0]

    if sectors == 0:
        sectors = struct.unpack_from("<I", boot, 32)[0]

    if bps != 512:
        raise ValueError("Nieobslugiwany rozmiar sektora")

    if spc not in (1, 2, 4, 8, 16, 32, 64, 128):
        raise ValueError("Nieprawidlowy rozmiar klastra")

    if reserved < 1 or fats not in (1, 2) or fat_size < 1:
        raise ValueError("Nieprawidlowa geometria FAT32")

    if sectors * bps != size:
        raise ValueError("Niezgodny rozmiar FAT32")

    data_sectors = sectors - reserved - fats * fat_size

    if data_sectors <= 0:
        raise ValueError("Nieprawidlowy obszar danych")

    clusters = data_sectors // spc

    if not 65525 <= clusters <= 0x0FFFFFEE:
        raise ValueError("Nieprawidlowa liczba klastrow")

    active = (flags & 15) if flags & 128 else 0

    if active >= fats:
        raise ValueError("Nieprawidlowa aktywna FAT")

    if (clusters + 2) * 4 > fat_size * bps:
        raise ValueError("Nieprawidlowa wielkosc FAT")

    fat_offset = (
        offset + (reserved + active * fat_size) * bps
    )

    if fat_offset + fat_size * bps > offset + size:
        raise ValueError("Tablica FAT poza obszarem danych")

    card.seek(fat_offset + 8)

    remaining = clusters
    free = 0

    while remaining:

        count = min(remaining, 262144)
        data = card.read(count * 4)

        if len(data) != count * 4:
            raise IOError("Niepelny odczyt tablicy FAT")

        free += sum(
            1 for (value,) in struct.iter_unpack("<I", data)
            if (value & 0x0FFFFFFF) == 0
        )

        remaining -= count

    cluster_size = bps * spc
    total_bytes = clusters * cluster_size
    free_bytes = free * cluster_size
    used_bytes = total_bytes - free_bytes

    return {
        "total_clusters": clusters,
        "free_clusters": free,
        "total_bytes": total_bytes,
        "used_bytes": used_bytes,
        "free_bytes": free_bytes,
        "usage_percent": round(
            100 * used_bytes / total_bytes, 2
        ),
        "analysis_seconds": round(
            time.monotonic() - start, 2
        )
    }
