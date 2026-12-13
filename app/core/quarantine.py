# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from pathlib import Path
from datetime import datetime
from uuid import uuid4

from app.core.rom_manager import file_sha256


def quarantine_rom(source):
    source = Path(source).resolve()

    workspace = (
        Path(__file__).resolve().parents[2]
        / "workspace"
    ).resolve()

    if not source.is_relative_to(workspace):
        raise PermissionError(
            "Operacja dozwolona tylko w workspace"
        )

    if not source.is_file():
        raise FileNotFoundError(source)

    quarantine = (workspace / "quarantine").resolve()

    if not quarantine.is_relative_to(workspace):
        raise PermissionError("Nieprawidlowy katalog")

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    directory = quarantine / (
        timestamp + "_" + uuid4().hex[:8]
    )

    directory.mkdir(parents=True, exist_ok=False)

    destination = directory / source.name
    checksum = file_sha256(source)

    try:
        source.rename(destination)

        if file_sha256(destination) != checksum:
            raise RuntimeError("Blad SHA256")

    except Exception:
        if destination.exists() and not source.exists():
            destination.rename(source)

        if not any(directory.iterdir()):
            directory.rmdir()

        raise

    return destination


def prepare_quarantine_path(source):

    import os

    from app.core.durable_storage import sync_directory

    if os.name != "posix":
        raise NotImplementedError("Nieobslugiwana platforma")

    source = Path(source)

    if source.is_symlink():
        raise PermissionError("Dowiazanie symboliczne")

    source = source.resolve()

    workspace = (
        Path(__file__).resolve().parents[2]
        / "workspace"
    ).resolve()

    if not source.is_relative_to(workspace):
        raise PermissionError("ROM poza workspace")

    if not source.is_file():
        raise FileNotFoundError(source)

    quarantine = workspace / "quarantine"

    if quarantine.is_symlink():
        raise PermissionError("Dowiazanie symboliczne")

    quarantine.mkdir(mode=0o700, exist_ok=True)

    if source.is_relative_to(quarantine):
        raise ValueError("ROM jest juz w kwarantannie")

    sync_directory(workspace)

    if source.stat().st_dev != quarantine.stat().st_dev:
        raise RuntimeError("Rozne systemy plikow")

    directory = quarantine / uuid4().hex

    directory.mkdir(mode=0o700, exist_ok=False)

    sync_directory(quarantine)

    destination = directory / source.name

    return destination


def move_rom_to_quarantine(source, destination, checksum):

    import os

    from app.core.durable_storage import (
        sync_directory,
        sync_file
    )

    if os.name != "posix":
        raise NotImplementedError("Nieobslugiwana platforma")

    source = Path(source)
    destination = Path(destination)

    workspace = (
        Path(__file__).resolve().parents[2]
        / "workspace"
    ).resolve()

    quarantine = workspace / "quarantine"

    for path in (source, destination):

        if path.is_symlink() or path.resolve() != path:
            raise PermissionError("Nieprawidlowa sciezka")

        if not path.is_relative_to(workspace):
            raise PermissionError("Plik poza workspace")

    if source.is_relative_to(quarantine):
        raise ValueError("ROM jest juz w kwarantannie")

    if not destination.is_relative_to(quarantine):
        raise PermissionError("Nieprawidlowa kwarantanna")

    if source.name != destination.name:
        raise ValueError("Niezgodna nazwa ROM")

    if not source.is_file():
        raise FileNotFoundError(source)

    if destination.exists():
        raise FileExistsError(destination)

    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)

    if source.stat().st_dev != destination.parent.stat().st_dev:
        raise RuntimeError("Rozne systemy plikow")

    if file_sha256(source) != checksum:
        raise RuntimeError("Niezgodny SHA256 ROM")

    sync_file(source)

    os.link(source, destination)

    sync_directory(destination.parent)

    if file_sha256(destination) != checksum:
        raise RuntimeError("Blad SHA256 kwarantanny")

    source.unlink()

    sync_directory(source.parent)

    return destination


def get_quarantine_state(source, destination, checksum):

    source = Path(source)
    destination = Path(destination)

    for path in (source, destination):

        if path.is_symlink() or path.resolve() != path:
            raise PermissionError("Nieprawidlowa sciezka")

        if path.exists():

            if not path.is_file():
                raise RuntimeError("Nieprawidlowy plik")

            if file_sha256(path) != checksum:
                raise RuntimeError("Niezgodny SHA256 ROM")

    source_exists = source.is_file()
    destination_exists = destination.is_file()

    if source_exists and destination_exists:

        if not source.samefile(destination):
            raise RuntimeError("Rozne pliki ROM")

        return "linked"

    if source_exists:
        return "original"

    if destination_exists:
        return "quarantined"

    raise RuntimeError("Brak ROM w obu lokalizacjach")


def restore_quarantined_rom(source, destination, checksum):

    import os

    from app.core.durable_storage import sync_directory

    if os.name != "posix":
        raise NotImplementedError("Nieobslugiwana platforma")

    source = Path(source)
    destination = Path(destination)

    workspace = (
        Path(__file__).resolve().parents[2]
        / "workspace"
    ).resolve()

    quarantine = workspace / "quarantine"

    if not source.is_relative_to(workspace):
        raise PermissionError("ROM poza workspace")

    if source.is_relative_to(quarantine):
        raise PermissionError("Nieprawidlowe zrodlo")

    if not destination.is_relative_to(quarantine):
        raise PermissionError("Nieprawidlowa kwarantanna")

    if source.name != destination.name:
        raise ValueError("Niezgodna nazwa ROM")

    state = get_quarantine_state(
        source, destination, checksum
    )

    if state == "quarantined":

        os.link(destination, source)

        sync_directory(source.parent)

        if file_sha256(source) != checksum:
            raise RuntimeError("Blad przywracania ROM")

        state = "linked"

    if state == "linked":

        sync_directory(source.parent)

        destination.unlink()

    sync_directory(destination.parent)
    sync_directory(source.parent)

    if get_quarantine_state(
        source, destination, checksum
    ) != "original":
        raise RuntimeError("Blad odzyskiwania ROM")

    return source
