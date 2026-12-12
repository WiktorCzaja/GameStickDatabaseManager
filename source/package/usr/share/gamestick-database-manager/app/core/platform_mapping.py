# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

PLATFORM_MAPPING = {
    0:  ("mame", "mame.txt", 4),
    1:  ("nes", "fc.txt", 0),
    2:  ("gb", "gb.txt", 1),
    3:  ("gba", "gba.txt", 1),
    4:  ("gbc", "gbc.txt", 1),
    5:  ("md", "md.txt", 2),
    6:  ("sfc", "sfc.txt", 3),
    7:  ("ps1", "ps1.txt", 5),
    8:  ("atari", "atari.txt", 6),
    9:  ("mame", "neogeo.txt", 4),
    10: ("mame", "CPS1.txt", 4),
    11: ("mame", "CPS2.txt", 4),
    12: ("mame", "CPS3.txt", 4),
    13: ("mame", "PGM.txt", 4),
    14: ("mame", "Misce.txt", 4),
    15: ("mame", "Galax.txt", 4),
    16: ("mame", "GX.txt", 4),
    17: ("mame", "SYS.txt", 4),
    18: ("32x", "32x.txt", 16),
    19: ("sg1000", "sg1000.txt", 16),
    20: ("gg", "gg.txt", 16),
    21: ("pico", "pico.txt", 16),
    22: ("sms", "sms.txt", 16),
    23: ("ws", "ws.txt", 17),
    24: ("col", "col.txt", 18),
    25: ("ngp", "ngp.txt", 19),
    26: ("pce", "pce.txt", 20),
}


def get_platform_mapping(category_id):
    if category_id not in PLATFORM_MAPPING:
        raise ValueError("Nieznana platforma")

    return PLATFORM_MAPPING[category_id]


def get_allowed_emulators(category_id):
    _, _, default_emulator = get_platform_mapping(category_id)

    if category_id in (0, 12):
        return (4, 8)

    return (default_emulator,)


def validate_emulator(category_id, emulator_id):
    if emulator_id not in get_allowed_emulators(category_id):
        raise ValueError(
            "Emulator niezgodny z wybrana platforma"
        )

    return emulator_id
