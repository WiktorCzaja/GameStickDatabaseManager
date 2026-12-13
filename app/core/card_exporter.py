# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import os
import stat
from pathlib import Path

from app.core.card_detector import (
    detect_open_card,
    DATA_OFFSET,
    DATA_SIZE,
    ROMS_OFFSET,
    ROMS_SIZE,
)

TEST_IMAGE = Path(
    "/media/wiktor/OS/GameStickExportTest/export_test.img"
)


def validate_export_image(image_path):

    if os.name != "posix":
        raise NotImplementedError(
            "Eksport dostępny obecnie tylko w systemie Linux."
        )

    path = Path(image_path).absolute()

    if path != TEST_IMAGE:
        raise ValueError(
            "Dozwolony jest wyłącznie obraz testowy."
        )

    if path.resolve() != path:
        raise ValueError(
            "Dowiązania symboliczne są niedozwolone."
        )

    with path.open("rb") as image:

        info = os.fstat(image.fileno())

        if not stat.S_ISREG(info.st_mode):
            raise ValueError(
                "Wymagany jest zwykły plik obrazu."
            )

        if info.st_size != 62534975488:
            raise ValueError(
                "Nieprawidłowy rozmiar obrazu testowego."
            )

        profile = detect_open_card(image, path)

        if profile is None:
            raise ValueError(
                "Nie rozpoznano obrazu GameStick."
            )

        if DATA_OFFSET + DATA_SIZE > info.st_size:
            raise ValueError("Obszar EXT3 poza obrazem.")

        if ROMS_OFFSET + ROMS_SIZE > info.st_size:
            raise ValueError("Obszar FAT32 poza obrazem.")

        if DATA_OFFSET + DATA_SIZE > ROMS_OFFSET:
            raise ValueError("Obszary danych nakładają się.")

    return profile


def validate_export_database(database_path):

    import sqlite3
    from contextlib import closing

    workspace = Path(__file__).resolve().parents[2] / "workspace"
    path = Path(database_path).absolute()

    if path.resolve() != path:
        raise ValueError("Niedozwolone dowiazanie.")

    if not path.is_relative_to(workspace):
        raise ValueError("Baza poza katalogiem workspace.")

    if not path.is_file():
        raise ValueError("Nie znaleziono bazy danych.")

    with closing(sqlite3.connect(
        path.as_uri() + "?mode=ro", uri=True
    )) as conn:

        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")

        if conn.execute(
            "PRAGMA integrity_check"
        ).fetchall() != [("ok",)]:
            raise ValueError("Uszkodzona baza danych.")

        columns = [
            row[1] for row in conn.execute(
                "PRAGMA table_info(tbl_all)"
            )
        ]

        expected = [
            "game_id",
            "rom_base_name",
            "suffix",
            "en_name",
            "cn_name",
            "cn_match",
            "class_type",
            "emu_type",
            "img_name",
        ]

        if columns != expected:
            raise ValueError("Nieprawidlowa struktura bazy.")

        count = conn.execute(
            "SELECT COUNT(*) FROM tbl_all"
        ).fetchone()[0]

        duplicates = conn.execute(
            "SELECT game_id FROM tbl_all "
            "GROUP BY game_id HAVING COUNT(*) > 1"
        ).fetchall()

        if duplicates:
            raise ValueError("Powtorzone identyfikatory gier.")

    return {
        "database": str(path),
        "games": count,
        "size": path.stat().st_size,
    }


def extract_export_data(image_path):

    import hashlib
    import tempfile
    from app.core.durable_storage import sync_directory

    validate_export_image(image_path)

    workspace = Path(__file__).resolve().parents[2] / "workspace"
    export_dir = workspace / "export"

    if export_dir.resolve() != export_dir:
        raise ValueError("Nieprawidlowy katalog eksportu.")

    export_dir.mkdir(mode=0o700, exist_ok=True)

    digest = hashlib.sha256()
    destination = None

    try:
        fd = os.open(
            image_path,
            os.O_RDONLY | os.O_NOFOLLOW
        )

        with os.fdopen(fd, "rb") as source:

            info = os.fstat(source.fileno())

            if not stat.S_ISREG(info.st_mode):
                raise ValueError("Nieprawidlowy plik obrazu.")

            if info.st_size != 62534975488:
                raise ValueError("Nieprawidlowy rozmiar obrazu.")

            if detect_open_card(source, Path(image_path)) is None:
                raise ValueError("Nie rozpoznano obrazu.")

            source.seek(DATA_OFFSET)

            with tempfile.NamedTemporaryFile(
                dir=export_dir,
                prefix="ext3_",
                suffix=".img",
                delete=False
            ) as output:

                destination = Path(output.name)
                remaining = DATA_SIZE

                while remaining:
                    block = source.read(
                        min(1048576, remaining)
                    )

                    if not block:
                        raise IOError("Niepelny odczyt EXT3.")

                    output.write(block)
                    digest.update(block)
                    remaining -= len(block)

                output.flush()
                os.fsync(output.fileno())

            current = os.fstat(source.fileno())

            if (
                current.st_size != info.st_size
                or current.st_mtime_ns != info.st_mtime_ns
                or current.st_ctime_ns != info.st_ctime_ns
            ):
                raise IOError("Obraz zmienil sie podczas odczytu.")

        if destination.stat().st_size != DATA_SIZE:
            raise IOError("Nieprawidlowy rozmiar EXT3.")

        with destination.open("rb") as extracted:
            checksum = hashlib.file_digest(
                extracted, "sha256"
            ).hexdigest()

        if checksum != digest.hexdigest():
            raise IOError("Niezgodna suma kontrolna EXT3.")

        sync_directory(export_dir)

        return {
            "path": str(destination),
            "size": DATA_SIZE,
            "sha256": checksum,
        }

    except Exception:
        if destination is not None:
            destination.unlink(missing_ok=True)
            sync_directory(export_dir)
        raise


def prepare_ext3_filesystem(image_path):

    import subprocess
    import sys
    from app.core.durable_storage import sync_file

    if sys.platform != "linux":
        raise NotImplementedError("Wymagany system Linux.")

    export_dir = (
        Path(__file__).resolve().parents[2]
        / "workspace" / "export"
    )

    path = Path(image_path).absolute()

    if path.resolve() != path:
        raise ValueError("Niedozwolone dowiazanie.")

    if path.parent != export_dir:
        raise ValueError("Plik poza katalogiem eksportu.")

    if not path.name.startswith("ext3_"):
        raise ValueError("Niedozwolona nazwa obrazu.")

    if path.suffix != ".img":
        raise ValueError("Nieprawidlowe rozszerzenie.")

    info = path.stat()

    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Wymagany zwykly plik.")

    if info.st_nlink != 1:
        raise ValueError("Niedozwolone dowiazanie twarde.")

    if info.st_size != DATA_SIZE:
        raise ValueError("Nieprawidlowy rozmiar EXT3.")

    with path.open("rb") as source:
        source.seek(1024 + 56)

        if source.read(2) != b"\x53\xef":
            raise ValueError("Nieprawidlowa sygnatura EXT.")

    result = subprocess.run(
        ["/usr/sbin/e2fsck", "-p", str(path)],
        capture_output=True,
        text=True,
        timeout=120,
        env={**os.environ, "LC_ALL": "C"}
    )

    if result.returncode not in (0, 1):
        raise RuntimeError(
            f"E2FSCK: {result.returncode}\n"
            f"{result.stdout}\n{result.stderr}"
        )

    sync_file(path)

    verification = subprocess.run(
        ["/usr/sbin/e2fsck", "-fn", str(path)],
        capture_output=True,
        text=True,
        timeout=120,
        env={**os.environ, "LC_ALL": "C"}
    )

    if verification.returncode != 0:
        raise RuntimeError(
            "Kontrola EXT3 nie powiodla sie.\n"
            + verification.stdout
            + verification.stderr
        )

    return {
        "path": str(path),
        "repair_code": result.returncode,
        "verification_code": verification.returncode,
        "status": "OK",
    }


def run_export_debugfs(image_path, command, writable=False):

    import subprocess
    import sys

    if sys.platform != "linux":
        raise NotImplementedError("Wymagany system Linux.")

    if os.geteuid() == 0:
        raise PermissionError("Nie uruchamiaj eksportu jako root.")

    export_dir = (
        Path(__file__).resolve().parents[2]
        / "workspace" / "export"
    )

    path = Path(image_path).absolute()

    if path.resolve() != path or path.parent != export_dir:
        raise ValueError("Niedozwolona sciezka obrazu.")

    if not path.name.startswith("ext3_"):
        raise ValueError("Niedozwolona nazwa obrazu.")

    if path.suffix != ".img":
        raise ValueError("Nieprawidlowe rozszerzenie.")

    info = path.stat()

    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_size != DATA_SIZE
    ):
        raise ValueError("Nieprawidlowy obraz EXT3.")

    with path.open("rb") as source:
        source.seek(1080)
        if source.read(2) != b"\x53\xef":
            raise ValueError("Nieprawidlowa sygnatura EXT.")

    allowed = {
        "stat /res/game_list.db",
        "ls -l /res",
    }

    if writable or command not in allowed:
        raise ValueError("Niedozwolone polecenie debugfs.")

    result = subprocess.run(
        ["/usr/sbin/debugfs", "-R", command, str(path)],
        capture_output=True,
        text=True,
        timeout=120,
        env={
            **os.environ,
            "LC_ALL": "C",
            "DEBUGFS_PAGER": "cat",
        }
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr)

    if not result.stdout.strip():
        raise RuntimeError(
            "Brak wyniku debugfs: " + result.stderr
        )

    return result.stdout


def validate_ext3_database_metadata(image_path, expected_size):

    import re

    if type(expected_size) is not int:
        raise ValueError("Nieprawidlowy typ rozmiaru.")

    if not 100 <= expected_size <= DATA_SIZE:
        raise ValueError("Nieprawidlowy rozmiar bazy.")

    output = run_export_debugfs(
        image_path,
        "stat /res/game_list.db"
    )

    patterns = {
        "type": r"\bType:\s+(\w+)",
        "mode": r"\bMode:\s+([0-7]+)",
        "uid": r"\bUser:\s+(\d+)",
        "gid": r"\bGroup:\s+(\d+)",
        "size": r"\bSize:\s+(\d+)",
        "links": r"\bLinks:\s+(\d+)",
    }

    metadata = {}

    for key, pattern in patterns.items():
        match = re.search(pattern, output)

        if match is None:
            raise RuntimeError(
                f"Brak metadanych: {key}"
            )

        metadata[key] = match.group(1)

    expected = {
        "type": "regular",
        "mode": "0644",
        "uid": "0",
        "gid": "0",
        "size": str(expected_size),
        "links": "1",
    }

    for key, value in expected.items():
        if metadata[key] != value:
            raise ValueError(
                f"Nieprawidlowe metadane {key}: "
                f"{metadata[key]}, oczekiwano {value}"
            )

    return metadata


def extract_ext3_database(image_path, expected_size):

    import hashlib
    import subprocess
    import tempfile

    validate_ext3_database_metadata(
        image_path, expected_size
    )

    path = Path(image_path).absolute()

    with tempfile.TemporaryDirectory(
        prefix="verify_db_",
        dir=path.parent
    ) as directory:

        destination = Path(directory) / "game_list.db"

        result = subprocess.run(
            [
                "/usr/sbin/debugfs",
                "-R",
                "dump /res/game_list.db game_list.db",
                str(path),
            ],
            cwd=directory,
            capture_output=True,
            text=True,
            timeout=120,
            env={
                **os.environ,
                "LC_ALL": "C",
                "DEBUGFS_PAGER": "cat",
            }
        )

        if result.returncode != 0:
            raise RuntimeError(result.stderr)

        if destination.is_symlink():
            raise ValueError("Niedozwolone dowiazanie.")

        if not destination.is_file():
            raise RuntimeError("Nie odczytano bazy.")

        if destination.stat().st_size != expected_size:
            raise ValueError("Niezgodny rozmiar bazy.")

        validation = validate_export_database(destination)

        with destination.open("rb") as source:
            checksum = hashlib.file_digest(
                source, "sha256"
            ).hexdigest()

        return {
            "games": validation["games"],
            "size": expected_size,
            "sha256": checksum,
        }


def _write_ext3_database(target, validation, original=None):

    import hashlib
    import subprocess
    import tempfile

    from app.core.durable_storage import sync_file, sync_directory

    database = Path(validation["database"])

    def verify_original():

        if original is None:
            return

        checked = validate_export_database(original)
        original_path = Path(checked["database"])

        with original_path.open("rb") as source:
            expected = hashlib.file_digest(
                source, "sha256"
            ).hexdigest()

        actual = extract_ext3_database(
            target, checked["size"]
        )

        if actual["sha256"] != expected:
            raise RuntimeError(
                "Oryginalna baza EXT3 jest niezgodna."
            )

        if actual["games"] != checked["games"]:
            raise RuntimeError(
                "Niezgodna liczba oryginalnych gier."
            )

    try:
        verify_original()

        prepare_ext3_filesystem(target)

        verify_original()

        with tempfile.TemporaryDirectory(
            prefix="export_db_",
            dir=target.parent
        ) as directory:

            staged = Path(directory) / "game_list.db"

            import sqlite3
            from contextlib import closing

            with closing(sqlite3.connect(
                database.as_uri() + "?mode=ro", uri=True
            )) as src:
                src.execute("PRAGMA trusted_schema=OFF")

                with closing(sqlite3.connect(staged)) as dst:
                    src.backup(dst)

            checked = validate_export_database(staged)

            if checked["games"] != validation["games"]:
                raise RuntimeError("Zmienila sie liczba gier.")

            with staged.open("rb") as source:
                checksum = hashlib.file_digest(
                    source, "sha256"
                ).hexdigest()

            commands = [
                "rm /res/game_list.db",
                "write game_list.db /res/game_list.db",
            ]

            for command in commands:

                result = subprocess.run(
                    [
                        "/usr/sbin/debugfs",
                        "-w",
                        "-R",
                        command,
                        str(target),
                    ],
                    cwd=directory,
                    capture_output=True,
                    text=True,
                    timeout=120,
                    env={
                        **os.environ,
                        "LC_ALL": "C",
                        "DEBUGFS_PAGER": "cat",
                    }
                )

                if result.returncode != 0:
                    raise RuntimeError(
                        result.stdout + result.stderr
                    )

            sync_file(target)

            verification = subprocess.run(
                ["/usr/sbin/e2fsck", "-fn", str(target)],
                capture_output=True,
                text=True,
                timeout=120,
                env={**os.environ, "LC_ALL": "C"}
            )

            if verification.returncode != 0:
                raise RuntimeError(
                    verification.stdout + verification.stderr
                )

            exported = extract_ext3_database(
                target, checked["size"]
            )

            if exported["sha256"] != checksum:
                raise RuntimeError("Niezgodna suma SHA256.")

            if exported["games"] != checked["games"]:
                raise RuntimeError("Niezgodna liczba gier.")

        sync_directory(target.parent)

        return {
            "path": str(target),
            "games": exported["games"],
            "database_size": exported["size"],
            "database_sha256": exported["sha256"],
            "status": "OK",
        }

    except Exception:
        target.unlink(missing_ok=True)
        sync_directory(target.parent)
        raise


def prepare_ext3_database_export(image_path, database_path):

    import sys

    from app.core.write_guard import write_guard

    if sys.platform != "linux" or os.geteuid() == 0:
        raise PermissionError("Wymagany Linux bez uprawnien root.")

    with write_guard():

        validation = validate_export_database(database_path)

        extracted = extract_export_data(image_path)
        target = Path(extracted["path"])

        return _write_ext3_database(target, validation)


def prepare_physical_ext3_export(
    image_path, original_database, database_path
):

    import sys
    import shutil
    import tempfile

    from app.core.write_guard import write_guard
    from app.core.durable_storage import sync_file, sync_directory

    if sys.platform != "linux" or os.geteuid() == 0:
        raise PermissionError("Wymagany Linux bez uprawnien root.")

    export_dir = (
        Path(__file__).resolve().parents[2]
        / "workspace" / "export"
    )

    source = Path(image_path).absolute()

    if source.resolve() != source:
        raise ValueError("Niedozwolone dowiazanie.")

    collections_dir = export_dir.parent / "collections"

    if source.parent != export_dir:

        if (
            source.parent.parent != collections_dir
            or source.name != "original_ext3.img"
        ):
            raise ValueError("Niedozwolony katalog obrazu.")

        if Path(original_database).absolute() != source.parent / "original.db":
            raise ValueError("Niezgodna oryginalna baza.")

        if Path(database_path).absolute() != source.parent / "game_list.db":
            raise ValueError("Niezgodna zmodyfikowana baza.")

    info = source.stat()

    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Wymagany zwykly plik.")

    if info.st_nlink != 1:
        raise ValueError("Niedozwolone dowiazanie twarde.")

    if info.st_size != DATA_SIZE:
        raise ValueError("Nieprawidlowy rozmiar EXT3.")

    with write_guard():

        validation = validate_export_database(database_path)
        validate_export_database(original_database)

        fd, name = tempfile.mkstemp(
            prefix="ext3_physical_",
            suffix=".img",
            dir=export_dir
        )

        target = Path(name)
        os.close(fd)

        try:
            shutil.copyfile(source, target)

            sync_file(target)

            return _write_ext3_database(
                target,
                validation,
                original=original_database
            )

        except Exception:
            target.unlink(missing_ok=True)
            sync_directory(export_dir)
            raise
