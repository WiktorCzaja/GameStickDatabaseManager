from app.core.paths import DATA_ROOT

# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import json

from pathlib import Path

from app.core.export_planner import (
    build_complete_export_plan
)

from app.core.export_list_validator import (
    validate_export_lists
)


WORKSPACE = (
    DATA_ROOT
    / "workspace" / "collections"
).resolve()


def prepare_physical_export(workspace_path):

    root = Path(workspace_path).absolute()

    if root.resolve() != root:
        raise PermissionError("Niedozwolona sciezka")

    if root.parent != WORKSPACE:
        raise PermissionError("Nieprawidlowa kolekcja")

    for name in (
        "original.db",
        "game_list.db",
        "card.json",
        "rom_inventory.json"
    ):
        path = root / name

        if path.is_symlink() or not path.is_file():
            raise ValueError("Brak poprawnego pliku: " + name)

    card = json.loads(
        (root / "card.json").read_text(encoding="utf-8")
    )

    plan = build_complete_export_plan(
        root / "original.db",
        root / "game_list.db"
    )

    for database, directory in (
        ("original.db", "original_lists"),
        ("game_list.db", "list_new")
    ):
        validation = validate_export_lists(
            root / database,
            root / directory
        )

        if validation["status"] != "OK":
            raise RuntimeError("Niezgodne listy: " + directory)

    companions = []

    return {
        "companions": companions,
        "root": root,
        "card": card,
        "plan": plan,
        "status": (
            "OK" if plan["database_changed"]
            else "NO_CHANGES"
        )
    }


def verify_card_identity(expected, current):

    fields = (
        "device",
        "diskseq",
        "profile",
        "card_size",
        "data_offset",
        "data_size",
        "roms_offset",
        "roms_size",
        "partition_end",
        "cluster_size"
    )

    for field in fields:

        if field not in expected or field not in current:
            raise RuntimeError(
                "Brak parametru karty: " + field
            )

        if expected[field] != current[field]:
            raise RuntimeError(
                "Niezgodna karta: " + field
            )

    return True


def verify_export_inventory(result):

    from app.core.platform_mapping import PLATFORM_MAPPING
    from app.core.export_planner import (
        load_export_records,
        build_rom_references
    )

    root = result["root"]
    plan = result["plan"]

    inventory = json.loads(
        (root / "rom_inventory.json").read_text(
            encoding="utf-8"
        )
    )

    folders = {
        item[0] for item in PLATFORM_MAPPING.values()
    }

    if set(inventory) != folders:
        raise ValueError("Niezgodne katalogi ROM")

    available = {
        f"::/roms/{folder}/{name}".casefold()
        for folder, names in inventory.items()
        for name in names
    }

    original = build_rom_references(
        load_export_records(root / "original.db")
    )

    modified = build_rom_references(
        load_export_records(root / "game_list.db")
    )

    missing = set(original) - available

    if missing:
        raise RuntimeError(
            "Brak oryginalnych ROM: " + str(len(missing))
        )

    added = set(modified) - set(original)
    deleted = set(original) - set(modified)

    if added & available:
        raise RuntimeError("Konflikt nazw nowych ROM")

    if not deleted <= available:
        raise RuntimeError("Brak ROM do usuniecia")

    remaining = (available | added) - deleted

    if not set(modified) <= remaining:
        raise RuntimeError("Niekompletny zestaw ROM")

    return {
        "available": len(available),
        "required_before": len(original),
        "required_after": len(modified),
        "added": len(added),
        "deleted": len(deleted),
        "status": "OK"
    }


def verify_physical_capacity(result, current):

    from app.core.platform_mapping import PLATFORM_MAPPING
    from app.core.rom_validator import validate_rom

    verify_card_identity(result["card"], current)

    root = result["root"]
    plan = result["plan"]

    cluster = current["cluster_size"]
    free = current["free_bytes"]

    if type(cluster) is not int or cluster <= 0:
        raise ValueError("Nieprawidlowy rozmiar klastra")

    if type(free) is not int or not 0 <= free <= current["roms_size"]:
        raise ValueError("Nieprawidlowa wolna przestrzen")

    sizes = []

    for record in plan["roms"]["added"]:

        folder = PLATFORM_MAPPING[record["category"]][0]

        source = (
            root / "roms" / folder / record["filename"]
        )

        if source.resolve() != source or not source.is_file():
            raise ValueError("Nieprawidlowy plik ROM")

        size = source.stat().st_size

        if not 0 < size <= 4294967295:
            raise ValueError("Nieprawidlowy rozmiar ROM")

        validate_rom(source)
        sizes.append(size)

    for category in plan["affected_categories"]:

        filename = PLATFORM_MAPPING[category][1]
        source = root / "list_new" / filename

        if source.resolve() != source or not source.is_file():
            raise ValueError("Nieprawidlowa lista")

        sizes.append(source.stat().st_size)

    for companion in result["companions"]:
        sizes.append(companion["size"])

    required = sum(
        ((size + cluster - 1) // cluster) * cluster
        for size in sizes
    )

    reserve = 1048576 + len(sizes) * cluster
    total = required + reserve

    return {
        "cluster_size": cluster,
        "free_bytes": free,
        "required_bytes": required,
        "reserve_bytes": reserve,
        "total_required": total,
        "remaining_bytes": free - total,
        "status": "OK" if total <= free else "ERROR"
    }


def prepare_cue_export(result):

    import hashlib
    import re

    root = result["root"]
    plan = result["plan"]

    inventory = json.loads(
        (root / "rom_inventory.json").read_text(
            encoding="utf-8"
        )
    )

    existing = {
        name.casefold()
        for name in inventory["ps1"]
    }

    companions = []

    for record in plan["roms"]["added"]:

        if record["category"] != 7:
            continue

        filename = record["filename"]

        if not filename.lower().endswith(".img"):
            continue

        img = root / "roms" / "ps1" / filename
        cue = img.with_suffix(".cue")

        if not cue.exists() and not cue.is_symlink():
            continue

        if cue.resolve() != cue or not cue.is_file():
            raise ValueError("Nieprawidlowa sciezka CUE")

        if cue.name.casefold() in existing:
            raise FileExistsError("Konflikt nazwy CUE")

        if not 0 < cue.stat().st_size <= 65536:
            raise ValueError("Nieprawidlowy rozmiar CUE")

        content = cue.read_bytes()
        text = content.decode("utf-8")

        files = re.findall(
            r'^\s*FILE\s+"([^"]+)"\s+BINARY\s*$',
            text, re.MULTILINE
        )

        if files != [img.name]:
            raise ValueError("Niezgodne powiazanie CUE")

        companions.append({
            "category": 7,
            "filename": cue.name,
            "rom_path": f"::/roms/ps1/{cue.name}",
            "source": str(cue),
            "size": len(content),
            "sha256": hashlib.sha256(content).hexdigest()
        })

        existing.add(cue.name.casefold())

    return companions


def build_physical_manifest(result, ext3_path):

    import hashlib

    from app.core.platform_mapping import PLATFORM_MAPPING

    root = result["root"]
    plan = result["plan"]

    def describe(path):

        path = Path(path).absolute()

        if path.resolve() != path or not path.is_file():
            raise ValueError("Nieprawidlowy plik: " + str(path))

        digest = hashlib.sha256()

        with path.open("rb") as source:
            while chunk := source.read(1048576):
                digest.update(chunk)

        return {
            "size": path.stat().st_size,
            "sha256": digest.hexdigest()
        }

    added = []
    deleted = []
    lists = []

    for record in plan["roms"]["added"]:

        category = record["category"]
        filename = record["filename"]
        folder = PLATFORM_MAPPING[category][0]

        source = root / "roms" / folder / filename

        added.append({
            "category": category,
            "filename": filename,
            **describe(source)
        })

    for record in plan["roms"]["deleted"]:

        deleted.append({
            "category": record["category"],
            "filename": record["filename"]
        })

    for category in plan["affected_categories"]:

        filename = PLATFORM_MAPPING[category][1]

        original = describe(
            root / "original_lists" / filename
        )

        modified = describe(
            root / "list_new" / filename
        )

        if original != modified:

            lists.append({
                "category": category,
                "original_sha256": original["sha256"],
                **modified
            })

    original_ext3 = describe(
        root / "original_ext3.img"
    )

    modified_ext3 = describe(ext3_path)

    if (
        original_ext3["size"] != 67108864
        or modified_ext3["size"] != 67108864
    ):
        raise ValueError("Nieprawidlowy rozmiar EXT3")

    return {
        "version": 1,
        "card": result["card"],
        "added": added,
        "deleted": deleted,
        "lists": lists,
        "ext3": {
            "original_sha256": original_ext3["sha256"],
            **modified_ext3
        }
    }
