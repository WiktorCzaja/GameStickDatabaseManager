# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from app.core.paths import EXPORT_TEST_DIR
from app.core.system_environment import system_environment

import os
import stat
import sys
import subprocess
from pathlib import Path

from app.core.card_detector import ROMS_SIZE

EXPORT_DIR = EXPORT_TEST_DIR

FAT32_TEST_IMAGE = EXPORT_DIR / "fat32_write.img"


def validate_fat32_image(image_path):

    if sys.platform != "linux":
        raise NotImplementedError("Wymagany system Linux.")

    if os.geteuid() == 0:
        raise PermissionError("Nie uruchamiaj jako root.")

    path = Path(image_path).absolute()

    if path not in (
        FAT32_TEST_IMAGE,
        EXPORT_DIR / "fat32_gui_test.img",
    ):
        raise ValueError("Dozwolony tylko obraz testowy FAT32.")

    if path.resolve() != path:
        raise ValueError("Niedozwolone dowiazanie.")

    with os.fdopen(
        os.open(path, os.O_RDONLY | os.O_NOFOLLOW),
        "rb"
    ) as source:

        info = os.fstat(source.fileno())

        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Wymagany zwykly plik.")

        if info.st_nlink != 1:
            raise ValueError("Niedozwolone dowiazanie twarde.")

        if info.st_size != ROMS_SIZE:
            raise ValueError("Nieprawidlowy rozmiar FAT32.")

        boot = source.read(512)

        if boot[82:90] != b"FAT32   ":
            raise ValueError("Nieprawidlowa sygnatura FAT32.")

        if boot[510:512] != b"\x55\xaa":
            raise ValueError("Nieprawidlowy sektor rozruchowy.")

    return {
        "path": str(path),
        "size": info.st_size,
        "filesystem": "FAT32",
        "status": "OK",
    }


def check_fat32_filesystem(image_path):

    validation = validate_fat32_image(image_path)

    result = subprocess.run(
        [
            "/usr/sbin/fsck.fat",
            "-n",
            validation["path"],
        ],
        capture_output=True,
        text=True,
        timeout=120,
        env=system_environment({"LC_ALL": "C"})
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"FAT32 CHECK: {result.returncode}\n"
            + result.stdout
            + result.stderr
        )

    return {
        "path": validation["path"],
        "exit_code": result.returncode,
        "details": result.stdout.strip(),
        "status": "OK",
    }


def get_fat32_free_space(image_path):

    import re

    validation = validate_fat32_image(image_path)

    result = subprocess.run(
        [
            "/usr/bin/mdir",
            "-i",
            validation["path"],
            "::/",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        env=system_environment({"LC_ALL": "C"})
    )

    if result.returncode != 0:
        raise RuntimeError(
            result.stdout + result.stderr
        )

    match = re.search(
        r"^\s*([\d, ]+)\s+bytes free\s*$",
        result.stdout,
        re.MULTILINE
    )

    if match is None:
        raise RuntimeError(
            "Nie mozna odczytac wolnego miejsca."
        )

    free_bytes = int(
        match.group(1).replace(",", "").replace(" ", "")
    )

    if not 0 <= free_bytes <= ROMS_SIZE:
        raise ValueError("Nieprawidlowa ilosc wolnego miejsca.")

    return {
        "free_bytes": free_bytes,
        "free_mib": round(free_bytes / 1048576, 2),
        "status": "OK",
    }


def get_fat32_geometry(image_path):

    validation = validate_fat32_image(image_path)

    with open(validation["path"], "rb") as source:
        boot = source.read(512)

    bytes_per_sector = int.from_bytes(
        boot[11:13], "little"
    )

    sectors_per_cluster = boot[13]

    if bytes_per_sector not in (512, 1024, 2048, 4096):
        raise ValueError("Nieprawidlowy rozmiar sektora.")

    if sectors_per_cluster not in (1, 2, 4, 8, 16, 32, 64, 128):
        raise ValueError("Nieprawidlowa liczba sektorow.")

    cluster_size = bytes_per_sector * sectors_per_cluster

    return {
        "bytes_per_sector": bytes_per_sector,
        "sectors_per_cluster": sectors_per_cluster,
        "cluster_size": cluster_size,
        "max_file_size": 4294967295,
        "status": "OK",
    }


def calculate_fat32_allocation(image_path, file_size):

    if type(file_size) is not int:
        raise TypeError("Rozmiar musi byc liczba calkowita.")

    geometry = get_fat32_geometry(image_path)

    if not 0 <= file_size <= geometry["max_file_size"]:
        raise ValueError("Niedozwolony rozmiar pliku FAT32.")

    cluster_size = geometry["cluster_size"]

    clusters = (
        file_size + cluster_size - 1
    ) // cluster_size

    allocated_bytes = clusters * cluster_size

    return {
        "file_size": file_size,
        "clusters": clusters,
        "allocated_bytes": allocated_bytes,
        "unused_bytes": allocated_bytes - file_size,
    }


def check_fat32_capacity(image_path, file_sizes):

    geometry = get_fat32_geometry(image_path)
    free_space = get_fat32_free_space(image_path)

    cluster_size = geometry["cluster_size"]
    required_bytes = 0
    file_count = 0

    for size in file_sizes:

        allocation = calculate_fat32_allocation(
            image_path, size
        )

        required_bytes += allocation["allocated_bytes"]
        file_count += 1

    reserve_bytes = 1048576 + file_count * cluster_size

    total_required = required_bytes + reserve_bytes
    free_bytes = free_space["free_bytes"]

    return {
        "file_count": file_count,
        "required_bytes": required_bytes,
        "reserve_bytes": reserve_bytes,
        "total_required": total_required,
        "free_bytes": free_bytes,
        "remaining_bytes": free_bytes - total_required,
        "can_export": total_required <= free_bytes,
    }


def validate_fat32_filename(filename):

    import re

    if not isinstance(filename, str):
        raise TypeError("Nazwa musi byc tekstem.")

    if not filename or filename in (".", ".."):
        raise ValueError("Nieprawidlowa nazwa pliku.")

    if filename.endswith((" ", ".")):
        raise ValueError("Niedozwolone zakonczenie nazwy.")

    if any(ord(char) < 32 for char in filename):
        raise ValueError("Niedozwolone znaki sterujace.")

    if any(char in filename for char in '<>:"/\\|?*'):
        raise ValueError("Niedozwolone znaki FAT32.")

    if len(filename.encode("utf-16-le")) // 2 > 255:
        raise ValueError("Zbyt dluga nazwa pliku.")

    base = filename.split(".", 1)[0].rstrip().upper()

    if re.fullmatch(
        r"CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]",
        base
    ):
        raise ValueError("Zastrzezona nazwa systemowa.")

    return filename


def build_fat32_rom_path(category, filename):

    from app.core.platform_mapping import PLATFORM_MAPPING

    if type(category) is not int:
        raise TypeError("Nieprawidlowy typ kategorii.")

    if category not in PLATFORM_MAPPING:
        raise ValueError("Nieznana kategoria gry.")

    filename = validate_fat32_filename(filename)

    if Path(filename).suffix.lower() not in (".zip", ".img"):
        raise ValueError("Nieobslugiwany format ROM.")

    rom_folder = PLATFORM_MAPPING[category][0]

    validate_fat32_filename(rom_folder)

    return f"::/roms/{rom_folder}/{filename}"


def build_fat32_list_path(category):

    from app.core.platform_mapping import PLATFORM_MAPPING

    if type(category) is not int:
        raise TypeError("Nieprawidlowy typ kategorii.")

    if category not in PLATFORM_MAPPING:
        raise ValueError("Nieznana kategoria gry.")

    filename = PLATFORM_MAPPING[category][1]

    validate_fat32_filename(filename)

    if Path(filename).suffix.lower() != ".txt":
        raise ValueError("Nieprawidlowy format listy.")

    return f"::/list_new/{filename}"


def fat32_rom_exists(image_path, category, filename):

    validation = validate_fat32_image(image_path)

    rom_path = build_fat32_rom_path(
        category, filename
    )

    result = subprocess.run(
        [
            "/usr/bin/mdir",
            "-i",
            validation["path"],
            rom_path,
        ],
        capture_output=True,
        text=True,
        timeout=30,
        env=system_environment({"LC_ALL": "C"})
    )

    if result.returncode == 0:
        return True

    if (
        result.returncode == 1
        and "not found" in result.stderr.lower()
    ):
        return False

    raise RuntimeError(
        "Blad odczytu FAT32:\n"
        + result.stdout
        + result.stderr
    )


def check_fat32_rom_directory(image_path, category):

    validation = validate_fat32_image(image_path)

    rom_path = build_fat32_rom_path(
        category, "test.zip"
    )

    directory = rom_path.rsplit("/", 1)[0] + "/"

    result = subprocess.run(
        [
            "/usr/bin/mdir",
            "-i",
            validation["path"],
            directory,
        ],
        capture_output=True,
        text=True,
        timeout=30,
        env=system_environment({"LC_ALL": "C"})
    )

    if result.returncode != 0:
        raise RuntimeError(
            "Katalog ROM niedostepny:\n"
            + result.stdout
            + result.stderr
        )

    return {
        "category": category,
        "directory": directory,
        "status": "OK",
    }


from contextlib import contextmanager
from app.core.write_guard import write_guard


@contextmanager
def fat32_export_guard(image_path):

    with write_guard():

        validation = validate_fat32_image(image_path)

        check_fat32_filesystem(image_path)

        yield Path(validation["path"])


def run_fat32_read_tool(image_path, target):

    import tempfile

    validation = validate_fat32_image(image_path)

    allowed_paths = {"::/"}

    for category in range(27):

        allowed_paths.add(
            build_fat32_list_path(category)
        )

        allowed_paths.add(
            build_fat32_rom_path(
                category, "test.zip"
            ).rsplit("/", 1)[0] + "/"
        )

    if target not in allowed_paths:
        raise ValueError("Niedozwolona sciezka FAT32.")

    with tempfile.TemporaryDirectory(
        prefix="gamestick_mtools_"
    ) as directory:

        config = Path(directory) / "mtools.conf"
        config.touch(mode=0o600)

        result = subprocess.run(
            [
                "/usr/bin/mdir",
                "-i",
                validation["path"],
                target,
            ],
            capture_output=True,
            text=True,
            timeout=60,
            stdin=subprocess.DEVNULL,
            env={
                "PATH": "/usr/bin:/bin",
                "LC_ALL": "C",
                "HOME": directory,
                "MTOOLSRC": str(config),
            }
        )

    if result.returncode != 0:
        raise RuntimeError(
            result.stdout + result.stderr
        )

    return result.stdout


def read_fat32_list(image_path, category):

    import hashlib
    import tempfile

    validation = validate_fat32_image(image_path)
    target = build_fat32_list_path(category)

    with tempfile.TemporaryDirectory(
        prefix="gamestick_list_"
    ) as directory:

        config = Path(directory) / "mtools.conf"
        config.touch(mode=0o600)

        destination = Path(directory) / "list.txt"

        result = subprocess.run(
            [
                "/usr/bin/mcopy",
                "-i",
                validation["path"],
                target,
                str(destination),
            ],
            capture_output=True,
            text=True,
            timeout=60,
            stdin=subprocess.DEVNULL,
            env={
                "PATH": "/usr/bin:/bin",
                "LC_ALL": "C",
                "HOME": directory,
                "MTOOLSRC": str(config),
            }
        )

        if result.returncode != 0:
            raise RuntimeError(
                result.stdout + result.stderr
            )

        info = destination.lstat()

        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Nieprawidlowy plik listy.")

        if info.st_size > 16 * 1048576:
            raise ValueError("Lista jest zbyt duza.")

        content = destination.read_bytes()

    return {
        "category": category,
        "target": target,
        "size": len(content),
        "lines": len(content.splitlines()),
        "sha256": hashlib.sha256(content).hexdigest(),
        "content": content,
    }


def write_fat32_list(
    image_path,
    category,
    content,
    expected_sha256
):

    import hashlib
    import tempfile

    if not isinstance(content, bytes):
        raise TypeError("Wymagane dane binarne.")

    if not 0 <= len(content) <= 16 * 1048576:
        raise ValueError("Nieprawidlowy rozmiar listy.")

    target = build_fat32_list_path(category)

    with fat32_export_guard(image_path) as image:

        original = read_fat32_list(image, category)

        if original["sha256"] != expected_sha256:
            raise RuntimeError("Lista zostala zmieniona.")

        capacity = check_fat32_capacity(
            image, [len(content)]
        )

        if not capacity["can_export"]:
            raise RuntimeError("Brak wolnego miejsca.")

        with tempfile.TemporaryDirectory(
            prefix="gamestick_write_list_"
        ) as directory:

            config = Path(directory) / "mtools.conf"
            config.touch(mode=0o600)

            source = Path(directory) / "list.txt"
            source.write_bytes(content)

            result = subprocess.run(
                [
                    "/usr/bin/mcopy",
                    "-o",
                    "-i",
                    str(image),
                    str(source),
                    target,
                ],
                capture_output=True,
                text=True,
                timeout=60,
                stdin=subprocess.DEVNULL,
                env={
                    "PATH": "/usr/bin:/bin",
                    "LC_ALL": "C",
                    "HOME": directory,
                    "MTOOLSRC": str(config),
                }
            )

            if result.returncode != 0:
                raise RuntimeError(
                    result.stdout + result.stderr
                )

        with open(image, "rb") as handle:
            os.fsync(handle.fileno())

        exported = read_fat32_list(image, category)

        checksum = hashlib.sha256(content).hexdigest()

        if exported["sha256"] != checksum:
            raise RuntimeError("Niezgodna suma SHA256.")

        if exported["content"] != content:
            raise RuntimeError("Niezgodna zawartosc listy.")

        check_fat32_filesystem(image)

        return {
            "category": category,
            "target": target,
            "size": len(content),
            "sha256": checksum,
            "status": "OK",
        }


def read_fat32_rom_checksum(image_path, category, filename):

    import hashlib
    import tempfile

    validation = validate_fat32_image(image_path)

    target = build_fat32_rom_path(
        category, filename
    )

    with tempfile.TemporaryDirectory(
        prefix="gamestick_rom_"
    ) as directory:

        config = Path(directory) / "mtools.conf"
        config.touch(mode=0o600)

        checksum = hashlib.sha256()
        total = 0

        with tempfile.TemporaryFile() as errors:

            with subprocess.Popen(
                [
                    "/usr/bin/timeout",
                    "--signal=TERM",
                    "--kill-after=5s",
                    "300s",
                    "/usr/bin/mtype",
                    "-i",
                    validation["path"],
                    target,
                ],
                stdout=subprocess.PIPE,
                stderr=errors,
                stdin=subprocess.DEVNULL,
                env={
                    "PATH": "/usr/bin:/bin",
                    "LC_ALL": "C",
                    "HOME": directory,
                    "MTOOLSRC": str(config),
                }
            ) as process:

                try:
                    while True:
                        chunk = process.stdout.read(1048576)

                        if not chunk:
                            break

                        total += len(chunk)

                        if total > 4294967295:
                            raise ValueError(
                                "Przekroczony limit FAT32."
                            )

                        checksum.update(chunk)

                    code = process.wait(timeout=30)

                except BaseException:
                    process.kill()
                    process.wait()
                    raise

            if code != 0:
                errors.seek(0)
                raise RuntimeError(
                    errors.read(8192).decode(
                        "utf-8", errors="replace"
                    )
                )

    if total == 0:
        raise ValueError("Pusty plik ROM.")

    return {
        "target": target,
        "size": total,
        "sha256": checksum.hexdigest(),
        "status": "OK",
    }


def prepare_fat32_rom_export(
    image_path,
    category,
    source_path
):

    import hashlib

    validate_fat32_image(image_path)

    source = Path(source_path).absolute()

    if source.resolve() != source:
        raise ValueError("Niedozwolone dowiazanie.")

    info = source.lstat()

    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Wymagany zwykly plik ROM.")

    if not 0 < info.st_size <= 4294967295:
        raise ValueError("Nieprawidlowy rozmiar ROM.")

    target = build_fat32_rom_path(
        category, source.name
    )

    check_fat32_rom_directory(
        image_path, category
    )

    if fat32_rom_exists(
        image_path, category, source.name
    ):
        raise FileExistsError(
            "ROM juz istnieje w FAT32."
        )

    capacity = check_fat32_capacity(
        image_path, [info.st_size]
    )

    if not capacity["can_export"]:
        raise RuntimeError("Brak wolnego miejsca.")

    checksum = hashlib.sha256()

    with source.open("rb") as handle:

        while True:
            chunk = handle.read(1048576)

            if not chunk:
                break

            checksum.update(chunk)

    after = source.stat()

    if (
        info.st_size != after.st_size
        or info.st_mtime_ns != after.st_mtime_ns
        or info.st_ino != after.st_ino
        or info.st_dev != after.st_dev
    ):
        raise RuntimeError("Plik ROM zostal zmieniony.")

    return {
        "source": str(source),
        "category": category,
        "filename": source.name,
        "target": target,
        "size": info.st_size,
        "sha256": checksum.hexdigest(),
        "allocated_bytes": capacity["required_bytes"],
        "status": "OK",
    }


def write_fat32_rom(image_path, category, source_path):

    import tempfile
    import shutil

    from app.core.rom_validator import validate_rom
    from app.core.export_staging import stage_export_file

    with fat32_export_guard(image_path) as image:

        prepared = prepare_fat32_rom_export(
            image, category, source_path
        )

        source = Path(prepared["source"])

        if shutil.disk_usage(image.parent).free < (
            prepared["size"] + 16 * 1024 * 1024
        ):
            raise RuntimeError(
                "Brak miejsca na kopie robocza ROM."
            )

        with tempfile.TemporaryDirectory(
            prefix="gamestick_write_rom_",
            dir=image.parent
        ) as directory:

            root = Path(directory)

            staged = root / "rom"
            staged.mkdir(mode=0o700)

            staged_source = staged / prepared["filename"]

            snapshot = stage_export_file(
                source, staged_source
            )

            if (
                snapshot["size"] != prepared["size"]
                or snapshot["sha256"] != prepared["sha256"]
            ):
                raise RuntimeError(
                    "Plik zrodlowy zostal zmieniony."
                )

            validate_rom(staged_source)

            confirmed = prepare_fat32_rom_export(
                image, category, staged_source
            )

            if (
                confirmed["size"] != prepared["size"]
                or confirmed["sha256"] != prepared["sha256"]
                or confirmed["target"] != prepared["target"]
            ):
                raise RuntimeError(
                    "Niezgodna kopia robocza ROM."
                )

            config = root / "mtools.conf"
            config.touch(mode=0o600)

            result = subprocess.run(
                [
                    "/usr/bin/mcopy",
                    "-i",
                    str(image),
                    str(staged_source),
                    prepared["target"],
                ],
                capture_output=True,
                text=True,
                timeout=300,
                stdin=subprocess.DEVNULL,
                env={
                    "PATH": "/usr/bin:/bin",
                    "LC_ALL": "C",
                    "HOME": directory,
                    "MTOOLSRC": str(config),
                }
            )

            if result.returncode != 0:
                raise RuntimeError(
                    result.stdout + result.stderr
                )

        with open(image, "rb") as handle:
            os.fsync(handle.fileno())

        exported = read_fat32_rom_checksum(
            image,
            category,
            prepared["filename"]
        )

        if exported["size"] != prepared["size"]:
            raise RuntimeError("Niezgodny rozmiar ROM.")

        if exported["sha256"] != prepared["sha256"]:
            raise RuntimeError("Niezgodna suma SHA256 ROM.")

        check_fat32_filesystem(image)

        return {
            **prepared,
            "status": "OK",
        }


def delete_fat32_rom(
    image_path,
    category,
    filename,
    expected_sha256
):

    import tempfile

    target = build_fat32_rom_path(
        category, filename
    )

    with fat32_export_guard(image_path) as image:

        check_fat32_rom_directory(
            image, category
        )

        original = read_fat32_rom_checksum(
            image, category, filename
        )

        if original["sha256"] != expected_sha256:
            raise RuntimeError(
                "Niezgodna suma SHA256 ROM."
            )

        with tempfile.TemporaryDirectory(
            prefix="gamestick_delete_rom_"
        ) as directory:

            config = Path(directory) / "mtools.conf"
            config.touch(mode=0o600)

            result = subprocess.run(
                [
                    "/usr/bin/mdel",
                    "-i",
                    str(image),
                    target,
                ],
                capture_output=True,
                text=True,
                timeout=60,
                stdin=subprocess.DEVNULL,
                env={
                    "PATH": "/usr/bin:/bin",
                    "LC_ALL": "C",
                    "HOME": directory,
                    "MTOOLSRC": str(config),
                }
            )

            if result.returncode != 0:
                raise RuntimeError(
                    result.stdout + result.stderr
                )

        with open(image, "rb") as handle:
            os.fsync(handle.fileno())

        if fat32_rom_exists(
            image, category, filename
        ):
            raise RuntimeError("ROM nie zostal usuniety.")

        check_fat32_filesystem(image)

        return {
            "category": category,
            "filename": filename,
            "target": target,
            "deleted_bytes": original["size"],
            "sha256": original["sha256"],
            "status": "OK",
        }
