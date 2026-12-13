# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from app.core.durable_storage import durable_write

def generate_list_entry(
    rom_filename,
    en_name,
    cn_name=""
):

    if not rom_filename.strip():
        raise ValueError("Pusta nazwa pliku ROM")

    if not en_name.strip():
        raise ValueError("Pusta nazwa gry")

    for value in (rom_filename, en_name, cn_name):
        if any(c in value for c in "\r\n\0<>"):
            raise ValueError("Niedozwolone znaki")

    entry = (
        f"<{rom_filename}> "
        f"<{en_name}> "
        f"<{cn_name}>"
    )

    return entry.encode("utf-8")


def append_list_entry(
    path,
    rom_filename,
    en_name,
    cn_name=""
):
    from pathlib import Path

    path = Path(path).resolve()

    workspace = (
        Path(__file__).resolve().parents[2]
        / "workspace"
    ).resolve()

    if not path.is_relative_to(workspace):
        raise PermissionError(
            "Zapis dozwolony tylko w workspace"
        )

    if not path.is_file():
        raise FileNotFoundError(path)

    entry = generate_list_entry(
        rom_filename,
        en_name,
        cn_name
    )

    original = path.read_bytes()

    prefix = f"<{rom_filename}>".encode("utf-8")

    for line in original.splitlines():
        if line.lower().startswith(prefix.lower()):
            raise ValueError("ROM istnieje juz na liscie")

    separator = b"\r\n" if b"\r\n" in original else b"\n"

    content = original

    if content and not content.endswith(b"\n"):
        content += separator

    content += entry + separator

    durable_write(path, content)

    return entry


def remove_list_entry(path, rom_filename):
    from pathlib import Path

    path = Path(path).resolve()

    workspace = (
        Path(__file__).resolve().parents[2]
        / "workspace"
    ).resolve()

    if not path.is_relative_to(workspace):
        raise PermissionError(
            "Zapis dozwolony tylko w workspace"
        )

    if not path.is_file():
        raise FileNotFoundError(path)

    original = path.read_bytes()
    lines = original.splitlines(keepends=True)

    prefix = f"<{rom_filename}>".encode("utf-8")

    matches = [
        index for index, line in enumerate(lines)
        if line.startswith(prefix)
    ]

    if len(matches) != 1:
        raise ValueError(
            "Brak wpisu lub niejednoznaczny wpis"
        )

    removed = lines.pop(matches[0])
    content = b"".join(lines)

    durable_write(path, content)

    return removed


def rename_list_entry(path, rom_filename, new_name):
    from pathlib import Path
    import re

    path = Path(path).resolve()

    workspace = (
        Path(__file__).resolve().parents[2]
        / "workspace"
    ).resolve()

    if not path.is_relative_to(workspace):
        raise PermissionError(
            "Zapis dozwolony tylko w workspace"
        )

    if not path.is_file():
        raise FileNotFoundError(path)

    new_name = new_name.strip()

    generate_list_entry(rom_filename, new_name)

    if len(new_name.encode("utf-8")) > 168:
        raise ValueError("Nazwa jest za dluga")

    original = path.read_bytes()
    lines = original.splitlines(keepends=True)

    prefix = f"<{rom_filename}>".encode("utf-8")

    matches = [
        index for index, line in enumerate(lines)
        if line.startswith(prefix)
    ]

    if len(matches) != 1:
        raise ValueError(
            "Brak wpisu lub niejednoznaczny wpis"
        )

    index = matches[0]
    old_line = lines[index]

    pattern = (
        rb"(<[^<>\r\n]+>[ \t]+<)"
        rb"([^<>\r\n]*)"
        rb"(>[ \t]+<[^<>\r\n]*>[ \t]*(?:\r\n|\n|\r)?)"
    )

    match = re.fullmatch(pattern, old_line)

    if match is None:
        raise ValueError("Nieprawidlowy format wpisu")

    new_line = (
        match.group(1)
        + new_name.encode("utf-8")
        + match.group(3)
    )

    lines[index] = new_line
    content = b"".join(lines)

    durable_write(path, content)

    return {
        "old_entry": old_line,
        "new_entry": new_line
    }


def prepare_import_list(
    original,
    rom_filename,
    en_name,
    cn_name=""
):

    entry = generate_list_entry(
        rom_filename,
        en_name,
        cn_name
    )

    prefix = f"<{rom_filename}>".encode("utf-8").lower()

    for line in original.splitlines():
        if line.lower().startswith(prefix):
            raise ValueError("Gra istnieje juz na liscie")

    separator = b"\r\n" if b"\r\n" in original else b"\n"

    updated = original

    if updated and not updated.endswith((b"\n", b"\r")):
        updated += separator

    updated += entry + separator

    return updated


def prepare_delete_list(original, rom_filename):

    if (
        not rom_filename
        or rom_filename in (".", "..")
        or any(c in rom_filename for c in "/\\:\r\n\0<>")
    ):
        raise ValueError("Nieprawidlowa nazwa ROM")

    prefix = f"<{rom_filename}>".encode("utf-8")

    lines = original.splitlines(keepends=True)

    matches = [
        index
        for index, line in enumerate(lines)
        if line.startswith(prefix)
    ]

    if len(matches) != 1:
        raise ValueError("Niejednoznaczny wpis na liscie")

    del lines[matches[0]]

    return b"".join(lines)
