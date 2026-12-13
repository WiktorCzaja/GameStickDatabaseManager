# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import hashlib


def generate_img_name(rom_base_name, suffix):
    filename = rom_base_name + suffix

    return hashlib.md5(
        filename.encode("utf-8")
    ).hexdigest()
