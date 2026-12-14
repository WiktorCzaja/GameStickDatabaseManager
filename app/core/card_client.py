# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from app.core.paths import DATA_ROOT, HELPER as HELPER_PATH

import sqlite3
import json
import struct
import shutil
import subprocess
import sys
import os

from pathlib import Path
from contextlib import closing
from datetime import datetime
from uuid import uuid4
from tempfile import TemporaryDirectory
from app.core.safe_extractor import extract_database
from app.core.collection_workspace import create_collection
from app.core.platform_mapping import PLATFORM_MAPPING
from app.core.system_environment import system_environment

HELPER = str(HELPER_PATH)


def download_database():

    if not sys.platform.startswith("linux"):
        raise RuntimeError("Platforma jeszcze nieobslugiwana")

    if os.geteuid() == 0:
        raise RuntimeError("Nie uruchamiaj programu jako root")

    if not Path(HELPER).is_file():
        raise RuntimeError("Brak modulu systemowego GameStick")

    with TemporaryDirectory(prefix="gamestick_") as directory:

        image = Path(directory) / "data.img"

        packet = Path(directory) / "card_packet.bin"

        with packet.open("xb") as target:

            try:
                result = subprocess.run(
                    [
                        "/usr/bin/prlimit",
                        "--fsize=92278788",
                        "--",
                        "/usr/bin/pkexec",
                        HELPER,
                        "extract-collection"
                    ],
                    stdout=target,
                    stderr=subprocess.PIPE,
                    env=system_environment(),
                    timeout=180
                )

            except subprocess.TimeoutExpired:
                raise RuntimeError(
                    "Przekroczono czas odczytu karty"
                )

        if result.returncode == 126:
            raise RuntimeError("Autoryzacja anulowana")

        if result.returncode == 127:
            raise RuntimeError("Nie uzyskano autoryzacji")

        if result.returncode != 0:

            message = result.stderr.decode(
                "utf-8", errors="replace"
            ).strip()

            raise RuntimeError(
                message or "Blad odczytu karty"
            )

        with packet.open("rb") as source:

            header = source.read(4)

            if len(header) != 4:
                raise ValueError("Niepelny naglowek")

            length = struct.unpack("<I", header)[0]

            if not 0 < length <= 4096:
                raise ValueError("Nieprawidlowe metadane")

            raw_metadata = source.read(length)

            if len(raw_metadata) != length:
                raise ValueError("Niepelne metadane")

            metadata = json.loads(raw_metadata)

            if not isinstance(metadata, dict):
                raise ValueError("Nieprawidlowy format metadanych")

            sizes = metadata.get("lists")

            expected = {
                item[1] for item in PLATFORM_MAPPING.values()
            }

            if not isinstance(sizes, dict) or set(sizes) != expected:
                raise ValueError("Niezgodny zestaw list")

            for size in sizes.values():
                if type(size) is not int or not 0 <= size <= 2097152:
                    raise ValueError("Nieprawidlowy rozmiar listy")

            total = sum(sizes.values())

            if total > 16777216:
                raise ValueError("Przekroczono limit list")

            inventory_size = metadata.get("inventory_size")

            if type(inventory_size) is not int:
                raise ValueError("Brak rozmiaru inwentarza")

            if not 0 < inventory_size <= 8388608:
                raise ValueError("Nieprawidlowy rozmiar inwentarza")

            if packet.stat().st_size != 4 + length + 67108864 + total + inventory_size:
                raise ValueError("Nieprawidlowy rozmiar pakietu")

            with image.open("xb") as target:

                remaining = 67108864

                while remaining:

                    chunk = source.read(min(1048576, remaining))

                    if not chunk:
                        raise IOError("Niepelny obraz EXT3")

                    target.write(chunk)
                    remaining -= len(chunk)

            lists = {}

            for filename in sorted(sizes):

                content = source.read(sizes[filename])

                if len(content) != sizes[filename]:
                    raise IOError("Niepelna lista")

                lists[filename] = content

            inventory_data = source.read(inventory_size)

            if len(inventory_data) != inventory_size:
                raise IOError("Niepelny inwentarz")

            inventory = json.loads(inventory_data)

            folders = {
                item[0] for item in PLATFORM_MAPPING.values()
            }

            if not isinstance(inventory, dict) or set(inventory) != folders:
                raise ValueError("Niezgodne katalogi ROM")

            for entries in inventory.values():

                if not isinstance(entries, list):
                    raise ValueError("Nieprawidlowy inwentarz")

                for name in entries:

                    if not isinstance(name, str) or not name:
                        raise ValueError("Nieprawidlowa nazwa ROM")

                    if name in (".", "..") or any(c in name for c in "/\\:\0"):
                        raise ValueError("Nieprawidlowa sciezka ROM")

            if source.read(1):
                raise ValueError("Nadmiarowe dane pakietu")

        if image.stat().st_size != 67108864:
            raise ValueError("Nieprawidlowy rozmiar obrazu")

        database = extract_database(image)

        data = database.read_bytes()
        ext3_data = image.read_bytes()

    workspace = (
        DATA_ROOT / "workspace"
    )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    destination = workspace / (
        "card_" + timestamp + "_" + uuid4().hex[:8] + ".db"
    )

    expected = [
        "game_id",
        "rom_base_name",
        "suffix",
        "en_name",
        "cn_name",
        "cn_match",
        "class_type",
        "emu_type",
        "img_name"
    ]

    created = False

    try:

        with destination.open("xb") as target:
            created = True
            target.write(data)

        with closing(sqlite3.connect(
            destination.as_uri() + "?mode=ro",
            uri=True
        )) as conn:

            conn.execute("PRAGMA trusted_schema=OFF")

            conn.execute("PRAGMA query_only=ON")

            table = conn.execute(
                "SELECT type FROM sqlite_schema "
                "WHERE name = ?",
                ("tbl_all",)
            ).fetchall()

            if table != [("table",)]:
                raise ValueError("Nieprawidlowy typ tabeli")


            integrity = conn.execute(
                "PRAGMA integrity_check"
            ).fetchall()

            if integrity != [("ok",)]:
                raise ValueError("Uszkodzona baza danych")

            columns = [
                row[1] for row in conn.execute(
                    "PRAGMA table_info(tbl_all)"
                )
            ]

            if columns != expected:
                raise ValueError("Niezgodna struktura bazy")

            count = conn.execute(
                "SELECT COUNT(*) FROM tbl_all"
            ).fetchone()[0]

    except Exception:

        if created:
            destination.unlink(missing_ok=True)

        raise

    try:
        collection = create_collection(
            destination,
            metadata,
            lists,
            inventory,
            ext3_data=ext3_data
        )

        return collection
    finally:
        destination.unlink(missing_ok=True)


def send_physical_export(result, ext3_path, *, allow_dirty_repair=False, allow_unmount=False):

    from app.core.physical_export import build_physical_manifest

    if not sys.platform.startswith("linux"):
        raise RuntimeError("Platforma jeszcze nieobslugiwana")

    if os.geteuid() == 0:
        raise PermissionError("Nie uruchamiaj programu jako root")

    if type(allow_dirty_repair) is not bool:
        raise ValueError("Nieprawidlowa zgoda na naprawe")

    manifest = build_physical_manifest(result, ext3_path)
    manifest["allow_dirty_repair"] = allow_dirty_repair

    if type(allow_unmount) is not bool:
        raise ValueError("Nieprawidlowa zgoda na odmontowanie")

    manifest["allow_unmount"] = allow_unmount
    root = result["root"]

    paths = []

    for item in manifest["added"]:

        folder = PLATFORM_MAPPING[item["category"]][0]

        paths.append(
            root / "roms" / folder / item["filename"]
        )

    for item in manifest["lists"]:

        filename = PLATFORM_MAPPING[item["category"]][1]

        paths.append(root / "list_new" / filename)

    paths.append(Path(ext3_path))

    metadata = json.dumps(
        manifest, ensure_ascii=False
    ).encode("utf-8")

    if not 0 < len(metadata) <= 4194304:
        raise ValueError("Nieprawidlowy rozmiar manifestu")

    with TemporaryDirectory(prefix="gamestick_export_") as directory:

        packet = Path(directory) / "export.bin"

        with packet.open("xb") as target:

            target.write(struct.pack("<I", len(metadata)))
            target.write(metadata)

            items = (
                manifest["added"]
                + manifest["lists"]
                + [manifest["ext3"]]
            )

            for path, item in zip(paths, items):

                import hashlib

                digest = hashlib.sha256()
                remaining = item["size"]

                with path.open("rb") as source:

                    while remaining:

                        chunk = source.read(
                            min(1048576, remaining)
                        )

                        if not chunk:
                            raise IOError("Niepelny plik eksportu")

                        target.write(chunk)
                        digest.update(chunk)
                        remaining -= len(chunk)

                    if source.read(1):
                        raise RuntimeError("Zmieniono rozmiar pliku")

                if digest.hexdigest() != item["sha256"]:
                    raise RuntimeError("Zmieniono dane eksportu")

            target.flush()
            os.fsync(target.fileno())

        with packet.open("rb") as source:

            response = subprocess.run(
                [
                    "/usr/bin/pkexec",
                    HELPER,
                    "export-physical"
                ],
                stdin=source,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=system_environment()
            )

        if response.returncode == 126:
            raise RuntimeError("Autoryzacja anulowana")

        if response.returncode == 127:
            raise RuntimeError("Brak autoryzacji")

        if response.returncode != 0:

            message = response.stderr.decode(
                "utf-8", errors="replace"
            ).strip()

            raise RuntimeError(
                message or "Blad fizycznego eksportu"
            )

        exported = json.loads(response.stdout)

        if exported.get("status") != "OK":
            raise RuntimeError("Eksport nie zostal potwierdzony")

        return exported
