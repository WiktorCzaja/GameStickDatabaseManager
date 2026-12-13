# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import os
import hashlib
import shutil
from pathlib import Path

from app.core.durable_storage import sync_directory
from app.core.rom_validator import validate_rom
from app.core.platform_mapping import get_platform_mapping


def file_sha256(path):
    digest = hashlib.sha256()

    with open(path, "rb") as file:
        while chunk := file.read(1024 * 1024):
            digest.update(chunk)

    return digest.hexdigest()


def copy_rom(source, root, category_id):
    source = Path(source).resolve()
    root = Path(root).resolve()

    workspace = (
        Path(__file__).resolve().parents[2]
        / "workspace"
    ).resolve()

    if not root.is_relative_to(workspace):
        raise PermissionError(
            "Zapis dozwolony tylko w workspace"
        )

    validate_rom(source)

    folder, _, _ = get_platform_mapping(category_id)

    destination_dir = (root / "roms" / folder).resolve()

    if not destination_dir.is_relative_to(root):
        raise PermissionError("Nieprawidlowy katalog ROM")

    destination_dir.mkdir(parents=True, exist_ok=True)
    sync_directory(destination_dir.parent)
    sync_directory(root)

    destination = destination_dir / source.name

    for existing in destination_dir.iterdir():
        if existing.name.casefold() == source.name.casefold():
            raise FileExistsError("ROM juz istnieje")

    if shutil.disk_usage(destination_dir).free < source.stat().st_size:
        raise OSError("Brak wolnego miejsca")

    checksum = file_sha256(source)
    created = False

    try:
        with source.open("rb") as src:
            with destination.open("xb") as dst:
                created = True
                shutil.copyfileobj(src, dst)
                dst.flush()
                os.fsync(dst.fileno())

        sync_directory(destination_dir)

        if file_sha256(destination) != checksum:
            raise RuntimeError("Blad sumy kontrolnej SHA256")

    except Exception:
        if created:
            destination.unlink(missing_ok=True)
            sync_directory(destination_dir)
        raise

    return destination


def stage_rom(source, temporary):

    source = Path(source).resolve()
    temporary = Path(temporary)

    workspace = (
        Path(__file__).resolve().parents[2]
        / "workspace"
    ).resolve()

    if not temporary.parent.resolve().is_relative_to(workspace):
        raise PermissionError("Zapis poza workspace")

    validate_rom(source)

    if not temporary.name.startswith(".import_"):
        raise ValueError("Nieprawidlowa nazwa tymczasowa")

    if shutil.disk_usage(temporary.parent).free < source.stat().st_size:
        raise OSError("Brak wolnego miejsca")

    checksum = file_sha256(source)
    created = False

    try:
        with source.open("rb") as src:
            with temporary.open("xb") as dst:
                created = True
                shutil.copyfileobj(src, dst)
                dst.flush()
                os.fsync(dst.fileno())

        sync_directory(temporary.parent)

        if file_sha256(temporary) != checksum:
            raise RuntimeError("Blad SHA256")

    except Exception:
        if created:
            temporary.unlink(missing_ok=True)
            sync_directory(temporary.parent)
        raise

    return checksum


def publish_rom(temporary, destination, checksum):

    temporary = Path(temporary)
    destination = Path(destination)

    workspace = (
        Path(__file__).resolve().parents[2]
        / "workspace"
    ).resolve()

    if os.name != "posix":
        raise NotImplementedError("Wymagany system POSIX")

    if temporary.parent.resolve() != destination.parent.resolve():
        raise ValueError("Rozne katalogi ROM")

    if not destination.parent.resolve().is_relative_to(workspace):
        raise PermissionError("Zapis poza workspace")

    if not temporary.name.startswith(".import_"):
        raise ValueError("Nieprawidlowy plik tymczasowy")

    if temporary.is_symlink() or not temporary.is_file():
        raise ValueError("Nieprawidlowy ROM")

    if file_sha256(temporary) != checksum:
        raise RuntimeError("Niezgodna suma SHA256")

    for existing in destination.parent.iterdir():
        if existing.name.casefold() == destination.name.casefold():
            raise FileExistsError("ROM juz istnieje")

    os.link(temporary, destination)
    sync_directory(destination.parent)

    temporary.unlink()
    sync_directory(destination.parent)

    return destination
