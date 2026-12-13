# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

CATEGORIES = {
    0: "Arcade (MAME)",
    1: "Nintendo NES / Famicom",
    2: "Game Boy",
    3: "Game Boy Advance",
    4: "Game Boy Color",
    5: "Sega Mega Drive",
    6: "Super Nintendo",
    7: "PlayStation",
    8: "Atari",
    9: "Neo Geo",
    10: "Capcom CPS1",
    11: "Capcom CPS2",
    12: "Capcom CPS3",
    13: "IGS PGM",
    14: "Miscellaneous",
    15: "Galax",
    16: "GX",
    17: "SYS",
    18: "Sega 32X",
    19: "Sega SG-1000",
    20: "Sega Game Gear",
    21: "Sega Pico",
    22: "Sega Master System",
    23: "WonderSwan",
    24: "ColecoVision",
    25: "Neo Geo Pocket",
    26: "PC Engine",
}


def category_name(category_id):
    return CATEGORIES.get(
        category_id,
        f"Nieznana kategoria ({category_id})"
    )
