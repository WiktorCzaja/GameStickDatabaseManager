# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from pathlib import Path

from app.core.rom_validator import validate_rom
from app.core.identifiers import generate_img_name
from app.core.platform_mapping import (
    get_platform_mapping,
    validate_emulator
)


def prepare_import_data(
    rom_path,
    en_name,
    category_id,
    cn_name="",
    emulator_id=None
):

    rom_path = Path(rom_path).resolve()

    validate_rom(rom_path, category_id=category_id)

    base = rom_path.stem
    suffix = rom_path.suffix

    en_name = en_name.strip()
    cn_name = cn_name.strip()

    if not base or not en_name:
        raise ValueError("Pusta nazwa gry")

    if any(c in rom_path.name for c in "/\\:\0"):
        raise ValueError("Nieprawidlowa nazwa ROM")

    for value, limit in (
        (base, 128),
        (suffix, 12),
        (en_name, 168),
        (cn_name, 128)
    ):

        if len(value.encode("utf-8")) > limit:
            raise ValueError("Przekroczono limit bajtow")

        if any(c in value for c in "\r\n\0<>"):
            raise ValueError("Niedozwolone znaki")

    folder, list_file, default_emulator = (
        get_platform_mapping(category_id)
    )

    if emulator_id is None:
        emulator_id = default_emulator

    validate_emulator(category_id, emulator_id)

    return {
        "source": rom_path,
        "rom_filename": rom_path.name,
        "rom_base_name": base,
        "suffix": suffix,
        "en_name": en_name,
        "cn_name": cn_name,
        "category": category_id,
        "emulator_id": emulator_id,
        "rom_folder": folder,
        "list_file": list_file,
        "img_name": generate_img_name(base, suffix)
    }
