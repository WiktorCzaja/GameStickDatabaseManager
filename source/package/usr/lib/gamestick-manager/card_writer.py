# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import os
import stat
import re
import subprocess


def check_loop_filesystem(
    device, *, source=None, card=None,
    allow_dirty_repair=False
):

    if os.geteuid() != 0:
        raise PermissionError(
            "Wymagana autoryzacja administratora"
        )

    if not re.fullmatch(r"/dev/loop[0-9]+", device):
        raise ValueError("Niedozwolone urzadzenie")

    if not stat.S_ISBLK(os.stat(device).st_mode):
        raise ValueError("Wymagane urzadzenie blokowe")

    result = subprocess.run(
        ["/usr/sbin/fsck.fat", "-n", device],
        capture_output=True,
        text=True,
        timeout=120,
        env={
            "PATH": "/usr/sbin:/usr/bin:/bin",
            "LC_ALL": "C"
        }
    )

    if result.returncode == 1 and only_dirty_bit(result, device):

        if not allow_dirty_repair:
            raise RuntimeError(
                "Wykryto Dirty Bit. "
                "Zezwol na jego usuniecie w oknie eksportu."
            )

        repair_dirty_bit(source, card, device)
        return check_loop_filesystem(device)

    if result.returncode != 0:
        raise RuntimeError(
            f"Kontrola FAT32: {result.returncode}\n"
            + result.stdout
            + result.stderr
        )

    return {
        "device": device,
        "verification_code": result.returncode,
        "status": "OK"
    }


def verify_loop_geometry(device, card, readonly=True):

    if os.geteuid() != 0:
        raise PermissionError("Wymagany administrator")

    if not re.fullmatch(r"/dev/loop[0-9]+", device):
        raise ValueError("Niedozwolone urzadzenie")

    import json

    result = subprocess.run(
        [
            "/usr/sbin/losetup",
            "--list",
            "--json",
            "--output",
            "NAME,BACK-FILE,OFFSET,SIZELIMIT,RO",
            device
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=15
    )

    devices = json.loads(result.stdout)["loopdevices"]

    if len(devices) != 1:
        raise RuntimeError("Nieprawidlowe urzadzenie loop")

    loop = devices[0]

    expected = {
        "name": device,
        "back-file": card["device"],
        "offset": card["roms_offset"],
        "sizelimit": card["roms_size"],
        "ro": readonly
    }

    for key, value in expected.items():

        if loop.get(key) != value:
            raise RuntimeError(
                "Niezgodny parametr loop: " + key
            )

    for option, expected_value in (
        ("--getsize64", card["roms_size"]),
        ("--getro", int(readonly)),
        ("--getss", card["bytes_per_sector"])
    ):

        result = subprocess.run(
            ["/usr/sbin/blockdev", option, device],
            capture_output=True,
            text=True,
            check=True,
            timeout=15
        )

        actual = int(result.stdout.strip())

        if actual != expected_value:
            raise RuntimeError(
                "Niezgodny parametr blockdev: " + option
            )

    return {
        "device": device,
        "offset": loop["offset"],
        "size": loop["sizelimit"],
        "readonly": readonly,
        "status": "OK"
    }


def verify_card_sequence(source, card):

    import fcntl
    import struct

    if os.geteuid() != 0:
        raise PermissionError("Wymagany administrator")

    info = os.fstat(source.fileno())

    if not stat.S_ISBLK(info.st_mode):
        raise ValueError("Wymagane urzadzenie blokowe")

    current = os.stat(card["device"])

    if info.st_rdev != current.st_rdev:
        raise RuntimeError("Zmieniono urzadzenie")

    result = fcntl.ioctl(
        source.fileno(),
        0x80081280,
        bytes(8)
    )

    sequence = struct.unpack("=Q", result)[0]

    if sequence != card["diskseq"]:
        raise RuntimeError("Wykryto zmiane nosnika")

    return sequence


from contextlib import contextmanager


@contextmanager
def open_fat32_loop(
    source, card, readonly=True, *,
    allow_dirty_repair=False
):

    if type(allow_dirty_repair) is not bool:
        raise ValueError("Nieprawidlowa zgoda na naprawe")

    if readonly and allow_dirty_repair:
        raise PermissionError("Naprawa wymaga zapisu")

    if type(readonly) is not bool:
        raise ValueError("Nieprawidlowy tryb dostepu")

    if not readonly:
        if os.geteuid() != 0:
            raise PermissionError("Wymagany administrator")

        import fcntl

        flags = fcntl.fcntl(source.fileno(), fcntl.F_GETFL)

        if (flags & os.O_ACCMODE) != os.O_RDWR:
            raise PermissionError("Nosnik nie jest otwarty do zapisu")

    verify_card_sequence(source, card)

    device = None

    try:

        result = subprocess.run(
            [
                "/usr/sbin/losetup",
                "--find",
                "--show",
                *(["--read-only"] if readonly else []),
                "--offset",
                str(card["roms_offset"]),
                "--sizelimit",
                str(card["roms_size"]),
                f"/proc/self/fd/{source.fileno()}"
            ],
            pass_fds=(source.fileno(),),
            capture_output=True,
            text=True,
            check=True,
            timeout=30
        )

        candidate = result.stdout.strip()

        if not re.fullmatch(r"/dev/loop[0-9]+", candidate):
            raise RuntimeError("Nieprawidlowe urzadzenie loop")

        device = candidate

        verify_card_sequence(source, card)

        verify_loop_geometry(
            device,
            card,
            readonly=readonly
        )

        if not readonly:
            verify_writable_loop(device)

        check_loop_filesystem(
            device,
            source=source,
            card=card,
            allow_dirty_repair=allow_dirty_repair
        )

        verify_card_sequence(source, card)

        yield device

        if not readonly:
            verify_card_sequence(source, card)
            verify_loop_geometry(device, card, readonly=False)
            flush_loop_device(device)
            check_loop_filesystem(device)

        verify_card_sequence(source, card)

    finally:

        if device is not None:

            subprocess.run(
                ["/usr/sbin/losetup", "--detach", device],
                capture_output=True,
                text=True,
                check=True,
                timeout=30
            )


def read_loop_list(device, category):

    import tempfile
    from platform_mapping import PLATFORM_MAPPING

    if os.geteuid() != 0:
        raise PermissionError("Wymagany administrator")

    if not re.fullmatch(r"/dev/loop[0-9]+", device):
        raise ValueError("Niedozwolone urzadzenie")

    if not stat.S_ISBLK(os.stat(device).st_mode):
        raise ValueError("Wymagane urzadzenie blokowe")

    if type(category) is not int or category not in PLATFORM_MAPPING:
        raise ValueError("Nieprawidlowa kategoria")

    filename = PLATFORM_MAPPING[category][1]
    target = "::/list_new/" + filename

    with tempfile.TemporaryDirectory(
        prefix="gamestick_list_"
    ) as directory:

        output = tempfile.TemporaryFile(dir=directory)
        try:
            result = subprocess.run(
                [
                    "/usr/bin/prlimit",
                    "--fsize=2097152:2097152",
                    "--core=0:0",
                    "/usr/bin/mtype",
                    "-i",
                    device,
                    target
                ],
                stdout=output,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                timeout=30,
                env={
                    "PATH": "/usr/bin:/bin",
                    "LC_ALL": "C",
                    "HOME": directory,
                    "MTOOLSRC": "/dev/null"
                }
            )
            output.seek(0)
            content = output.read(2097153)
        finally:
            output.close()

    if result.returncode != 0:
        raise RuntimeError("Blad odczytu listy FAT32")

    if len(content) > 2097152:
        raise ValueError("Lista jest zbyt duza")

    import hashlib

    return {
        "category": category,
        "filename": filename,
        "size": len(content),
        "content": content,
        "sha256": hashlib.sha256(
            content
        ).hexdigest(),
        "status": "OK"
    }


def read_verified_loop_list(source, card, device, category, readonly=True):

    verify_card_sequence(source, card)

    verify_loop_geometry(
        device,
        card,
        readonly=readonly
    )

    result = read_loop_list(device, category)

    verify_card_sequence(source, card)

    verify_loop_geometry(
        device,
        card,
        readonly=readonly
    )

    return result


def run_write_mtools(
    source,
    card,
    device,
    operation,
    arguments,
    directory,
    original_sha256=None
):

    if os.geteuid() != 0:
        raise PermissionError("Wymagany administrator")

    if not re.fullmatch(r"/dev/loop[0-9]+", device):
        raise ValueError("Niedozwolone urzadzenie")

    if not stat.S_ISBLK(os.stat(device).st_mode):
        raise ValueError("Wymagane urzadzenie blokowe")

    commands = {
        "copy": "/usr/bin/mcopy",
        "delete": "/usr/bin/mdel"
    }

    if operation not in commands:
        raise ValueError("Niedozwolona operacja")

    validate_write_arguments(operation, arguments)

    directory = verify_private_write_directory(directory)

    if operation == "copy":

        payload = verify_staged_payload(directory)

        target_type = validate_loop_target(arguments[-1])

        if arguments[-1].lower().endswith(".cue"):
            if not 0 < payload["size"] <= 65536:
                raise ValueError("Nieprawidlowy rozmiar CUE")

        if target_type == "rom" and payload["size"] == 0:
            raise ValueError("Pusty plik ROM")

        if target_type == "list" and payload["size"] > 2097152:
            raise ValueError("Lista gier jest zbyt duza")

    verify_card_sequence(source, card)

    verify_loop_geometry(
        device,
        card,
        readonly=False
    )

    verify_writable_loop(device)

    verify_write_target(
        device,
        operation,
        arguments[-1]
    )

    target_type = validate_loop_target(arguments[-1])

    if operation == "delete" or target_type == "list":

        if not isinstance(original_sha256, str):
            raise ValueError("Brak oryginalnej sumy SHA256")

        if not re.fullmatch(r"[0-9a-f]{64}", original_sha256):
            raise ValueError("Nieprawidlowa suma SHA256")

        original = read_loop_checksum(
            device,
            arguments[-1]
        )

        if original["sha256"] != original_sha256:
            raise RuntimeError(
                "Dane na nosniku zostaly zmienione"
            )

    expected = None

    if operation == "copy":
        expected = read_staged_checksum(directory)

    verify_card_sequence(source, card)

    verify_loop_geometry(
        device,
        card,
        readonly=False
    )

    for attempt in range(1, 4):

        result = subprocess.run(
            [
                commands[operation],
                "-i",
                device,
                *arguments
            ],
            cwd=directory,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=300,
            env={
                "PATH": "/usr/bin:/bin",
                "LC_ALL": "C.UTF-8",
                "HOME": str(directory),
                "MTOOLSRC": "/dev/null"
            }
        )

        if result.returncode != 0:
            raise RuntimeError(
                f"Blad zapisu FAT32: {result.returncode}\n"
                + result.stdout
                + result.stderr
            )

        verify_card_sequence(source, card)

        verify_loop_geometry(
            device,
            card,
            readonly=False
        )

        flush_loop_device(device)

        verify_card_sequence(source, card)

        verify_loop_geometry(
            device,
            card,
            readonly=False
        )

        verification = None

        if operation == "copy":

            try:
                verification = verify_written_payload(
                    device,
                    arguments[-1],
                    expected
                )
            except WriteVerificationError as error:
                if attempt == 3:
                    raise RuntimeError(
                        "Zapis nieudany po 3 probach: "
                        + arguments[-1]
                    ) from error

                verify_card_sequence(source, card)
                verify_loop_geometry(
                    device, card, readonly=False
                )
                verify_writable_loop(device)

                if target_type == "rom":
                    verify_write_target(
                        device, "delete", arguments[-1]
                    )

                arguments = [
                    "-o", "payload.bin", arguments[-1]
                ]
                continue

        elif operation == "delete":

            if loop_target_exists(device, arguments[-1]):
                raise RuntimeError("Plik nie zostal usuniety")

        verify_card_sequence(source, card)

        verify_loop_geometry(
            device,
            card,
            readonly=False
        )

        break

    return {
        "verification": verification,
        "attempts": attempt,
        "operation": operation,
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "status": "OK"
    }


def verify_writable_loop(device):

    if os.geteuid() != 0:
        raise PermissionError("Wymagany administrator")

    if not re.fullmatch(r"/dev/loop[0-9]+", device):
        raise ValueError("Niedozwolone urzadzenie")

    if not stat.S_ISBLK(os.stat(device).st_mode):
        raise ValueError("Wymagane urzadzenie blokowe")

    result = subprocess.run(
        [
            "/usr/sbin/blockdev",
            "--getro",
            device
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=15
    )

    if result.stdout.strip() != "0":
        raise PermissionError(
            "Urzadzenie jest tylko do odczytu"
        )

    return True


def validate_fat32_filename(filename):

    if not isinstance(filename, str):
        raise ValueError("Nieprawidlowa nazwa pliku")

    if not filename or filename in (".", ".."):
        raise ValueError("Pusta lub niedozwolona nazwa")

    if any(ord(char) < 32 for char in filename):
        raise ValueError("Niedozwolony znak sterujacy")

    if any(char in filename for char in '/\\:*?"<>|'):
        raise ValueError("Niedozwolony znak w nazwie")

    if filename.endswith((" ", ".")):
        raise ValueError("Nieprawidlowe zakonczenie nazwy")

    if len(filename.encode("utf-16-le")) // 2 > 255:
        raise ValueError("Nazwa pliku jest zbyt dluga")

    reserved = {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{i}" for i in "123456789¹²³"),
        *(f"LPT{i}" for i in "123456789¹²³")
    }

    if filename.split(".")[0].rstrip().upper() in reserved:
        raise ValueError("Zastrzezona nazwa pliku")

    return filename


def build_loop_rom_path(category, filename):

    from platform_mapping import PLATFORM_MAPPING

    if type(category) is not int:
        raise ValueError("Nieprawidlowa kategoria")

    if category not in PLATFORM_MAPPING:
        raise ValueError("Nieznana kategoria")

    filename = validate_fat32_filename(filename)

    formats = (".zip", ".img")

    if category == 7:
        formats += (".cue",)

    if not filename.lower().endswith(formats):
        raise ValueError("Niedozwolony format ROM")

    folder = PLATFORM_MAPPING[category][0]

    return f"::/roms/{folder}/{filename}"


def build_loop_list_path(category):

    from platform_mapping import PLATFORM_MAPPING

    if type(category) is not int:
        raise ValueError("Nieprawidlowa kategoria")

    if category not in PLATFORM_MAPPING:
        raise ValueError("Nieznana kategoria")

    filename = PLATFORM_MAPPING[category][1]

    validate_fat32_filename(filename)

    return f"::/list_new/{filename}"


def validate_loop_target(target):

    from platform_mapping import PLATFORM_MAPPING

    if not isinstance(target, str):
        raise ValueError("Nieprawidlowa sciezka")

    for category in PLATFORM_MAPPING:

        if target == build_loop_list_path(category):
            return "list"

    parts = target.split("/")

    if len(parts) != 4 or parts[:2] != ["::", "roms"]:
        raise ValueError("Niedozwolona sciezka FAT32")

    folder = parts[2]
    filename = parts[3]

    for category, mapping in PLATFORM_MAPPING.items():

        if mapping[0] == folder:

            if target == build_loop_rom_path(category, filename):
                return "rom"

    raise ValueError("Niedozwolony katalog ROM")


def validate_write_arguments(operation, arguments):

    if not isinstance(arguments, (list, tuple)):
        raise ValueError("Nieprawidlowe argumenty")

    if not all(isinstance(arg, str) for arg in arguments):
        raise ValueError("Nieprawidlowy typ argumentu")

    if operation == "delete":

        if len(arguments) != 1:
            raise ValueError("Nieprawidlowe argumenty usuwania")

        if validate_loop_target(arguments[0]) != "rom":
            raise ValueError("Mozna usuwac tylko ROM")

        return True

    if operation == "copy":

        if len(arguments) == 2:
            source, target = arguments

            if validate_loop_target(target) != "rom":
                raise ValueError("Nieprawidlowy cel kopiowania")

        elif len(arguments) == 3 and arguments[0] == "-o":
            _, source, target = arguments

            if validate_loop_target(target) != "list":
                raise ValueError("Nadpisywanie ROM zabronione")

        else:
            raise ValueError("Nieprawidlowe argumenty kopiowania")

        if source != "payload.bin":
            raise ValueError("Niedozwolony plik zrodlowy")

        return True

    raise ValueError("Niedozwolona operacja")


@contextmanager
def private_write_directory():

    import tempfile
    from pathlib import Path

    if os.geteuid() != 0:
        raise PermissionError("Wymagany administrator")

    with tempfile.TemporaryDirectory(
        prefix="gamestick_write_",
        dir="/var/tmp"
    ) as directory:

        path = Path(directory)

        os.chmod(path, 0o700)

        info = path.lstat()

        if not stat.S_ISDIR(info.st_mode):
            raise RuntimeError("Nieprawidlowy katalog")

        if info.st_uid != 0:
            raise PermissionError("Nieprawidlowy wlasciciel")

        if stat.S_IMODE(info.st_mode) != 0o700:
            raise PermissionError("Nieprawidlowe uprawnienia")

        yield path


def verify_staging_capacity(size):

    import shutil

    if type(size) is not int:
        raise ValueError("Nieprawidlowy rozmiar")

    if not 0 <= size <= 4294967295:
        raise ValueError("Przekroczony limit FAT32")

    reserve = 1024 ** 3

    free = shutil.disk_usage("/var/tmp").free

    required = size + reserve

    if free < required:
        raise RuntimeError(
            "Za malo miejsca na plik tymczasowy"
        )

    return {
        "size": size,
        "free": free,
        "reserve": reserve,
        "required": required,
        "remaining": free - size,
        "status": "OK"
    }


@contextmanager
def stage_write_payload(stream, size, expected_sha256):

    import hashlib

    if os.geteuid() != 0:
        raise PermissionError("Wymagany administrator")

    verify_staging_capacity(size)

    if not isinstance(expected_sha256, str):
        raise ValueError("Nieprawidlowa suma SHA256")

    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("Nieprawidlowa suma SHA256")

    with private_write_directory() as directory:

        target = directory / "payload.bin"

        digest = hashlib.sha256()

        remaining = size

        fd = os.open(
            target,
            os.O_WRONLY | os.O_CREAT |
            os.O_EXCL | os.O_NOFOLLOW,
            0o600
        )

        with os.fdopen(fd, "wb") as output:

            while remaining:

                chunk = stream.read(
                    min(1048576, remaining)
                )

                if not chunk:
                    raise RuntimeError(
                        "Niekompletne dane zrodlowe"
                    )

                if len(chunk) > remaining:
                    raise RuntimeError(
                        "Przekroczony rozmiar danych"
                    )

                output.write(chunk)

                digest.update(chunk)

                remaining -= len(chunk)

            output.flush()

            os.fsync(output.fileno())

        if digest.hexdigest() != expected_sha256:
            raise RuntimeError(
                "Niezgodna suma SHA256"
            )

        yield {
            "directory": directory,
            "path": target,
            "size": size,
            "sha256": digest.hexdigest(),
            "status": "OK"
        }


def verify_private_write_directory(directory):

    from pathlib import Path

    if os.geteuid() != 0:
        raise PermissionError("Wymagany administrator")

    path = Path(directory)

    if path.parent != Path("/var/tmp"):
        raise ValueError("Niedozwolona lokalizacja katalogu")

    if not path.name.startswith("gamestick_write_"):
        raise ValueError("Niedozwolona nazwa katalogu")

    if path.resolve() != path:
        raise ValueError("Niedozwolone dowiazanie")

    info = path.lstat()

    if not stat.S_ISDIR(info.st_mode):
        raise ValueError("Wymagany katalog")

    if info.st_uid != 0:
        raise PermissionError("Nieprawidlowy wlasciciel")

    if stat.S_IMODE(info.st_mode) != 0o700:
        raise PermissionError("Nieprawidlowe uprawnienia")

    return path


def verify_staged_payload(directory):

    directory = verify_private_write_directory(directory)

    path = directory / "payload.bin"

    info = path.lstat()

    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Wymagany zwykly plik")

    if info.st_uid != 0:
        raise PermissionError("Nieprawidlowy wlasciciel pliku")

    if stat.S_IMODE(info.st_mode) != 0o600:
        raise PermissionError("Nieprawidlowe uprawnienia pliku")

    if info.st_nlink != 1:
        raise ValueError("Niedozwolone dowiazanie twarde")

    if not 0 <= info.st_size <= 4294967295:
        raise ValueError("Nieprawidlowy rozmiar pliku")

    return {
        "path": path,
        "size": info.st_size,
        "status": "OK"
    }


def flush_loop_device(device):

    verify_writable_loop(device)

    fd = os.open(
        device,
        os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW
    )

    try:

        if not stat.S_ISBLK(os.fstat(fd).st_mode):
            raise ValueError("Wymagane urzadzenie blokowe")

        os.fsync(fd)

    finally:
        os.close(fd)

    return True


def read_loop_directory(device, target):

    if os.geteuid() != 0:
        raise PermissionError("Wymagany administrator")

    if not re.fullmatch(r"/dev/loop[0-9]+", device):
        raise ValueError("Niedozwolone urzadzenie")

    if not stat.S_ISBLK(os.stat(device).st_mode):
        raise ValueError("Wymagane urzadzenie blokowe")

    validate_loop_target(target)

    parent = target.rsplit("/", 1)[0] + "/"

    with private_write_directory() as directory:

        output = directory / "directory.txt"

        with output.open("wb") as stream:

            result = subprocess.run(
                [
                    "/usr/bin/prlimit",
                    "--fsize=8388608:8388608",
                    "--core=0:0",
                    "/usr/bin/mdir",
                    "-a",
                    "-b",
                    "-i",
                    device,
                    parent
                ],
                cwd=directory,
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=subprocess.DEVNULL,
                timeout=30,
                env={
                    "PATH": "/usr/bin:/bin",
                    "LC_ALL": "C.UTF-8",
                    "HOME": str(directory),
                    "MTOOLSRC": "/dev/null"
                }
            )

        if result.returncode != 0:
            raise RuntimeError("Blad odczytu katalogu FAT32")

        if output.stat().st_size >= 8388608:
            raise ValueError("Katalog jest zbyt duzy")

        content = output.read_text(encoding="utf-8")

    entries = []

    for line in content.splitlines():

        if not line.startswith(parent):
            raise RuntimeError(
                "Nieprawidlowa sciezka katalogu"
            )

        name = line[len(parent):]

        is_directory = name.endswith("/")

        if is_directory:
            name = name[:-1]

        validate_fat32_filename(name)

        entries.append({
            "name": name,
            "directory": is_directory
        })

    return entries


def loop_target_exists(device, target):

    if os.geteuid() != 0:
        raise PermissionError("Wymagany administrator")

    if not re.fullmatch(r"/dev/loop[0-9]+", device):
        raise ValueError("Niedozwolone urzadzenie")

    if not stat.S_ISBLK(os.stat(device).st_mode):
        raise ValueError("Wymagane urzadzenie blokowe")

    validate_loop_target(target)

    read_loop_directory(device, target)

    with private_write_directory() as directory:

        output = directory / "result.txt"
        errors = directory / "errors.txt"

        with output.open("wb") as stdout, errors.open("wb") as stderr:

            result = subprocess.run(
                [
                    "/usr/bin/prlimit",
                    "--fsize=8388608:8388608",
                    "--core=0:0",
                    "/usr/bin/mdir",
                    "-a",
                    "-b",
                    "-i",
                    device,
                    target
                ],
                cwd=directory,
                stdin=subprocess.DEVNULL,
                stdout=stdout,
                stderr=stderr,
                timeout=30,
                env={
                    "PATH": "/usr/bin:/bin",
                    "LC_ALL": "C.UTF-8",
                    "HOME": str(directory),
                    "MTOOLSRC": "/dev/null"
                }
            )

        if result.returncode == 0:
            return True

        message = errors.read_text(encoding="utf-8")

        warning = (
            "Could not get geometry of device "
            "(Inappropriate ioctl for device)"
        )

        expected = f'mdir: File "{target}" not found'

        allowed = {
            expected,
            "/usr/bin/" + expected,
            warning + expected,
            warning + "/usr/bin/" + expected
        }

        if result.returncode == 1:
            if message.rstrip("\n") in allowed:
                if output.stat().st_size == 0:
                    return False

        raise RuntimeError(
            "Nie mozna sprawdzic istnienia pliku FAT32"
        )


def verify_write_target(device, operation, target):

    target_type = validate_loop_target(target)

    entries = read_loop_directory(device, target)

    filename = target.rsplit("/", 1)[1]

    matches = [
        entry for entry in entries
        if entry["name"].casefold() == filename.casefold()
    ]

    exists = loop_target_exists(device, target)

    if operation == "copy" and target_type == "rom":

        if exists or matches:
            raise FileExistsError("Konflikt nazwy ROM")

        return True

    if operation == "delete" and target_type != "rom":
        raise ValueError("Niedozwolone usuwanie pliku")

    if operation not in ("copy", "delete"):
        raise ValueError("Niedozwolona operacja")

    if not exists or len(matches) != 1:
        raise RuntimeError("Nie mozna jednoznacznie ustalic pliku")

    entry = matches[0]

    if entry["directory"]:
        raise ValueError("Cel operacji jest katalogiem")

    if entry["name"] != filename:
        raise ValueError("Niezgodna rzeczywista nazwa pliku")

    return True


def read_loop_checksum(device, target):

    import hashlib

    if os.geteuid() != 0:
        raise PermissionError("Wymagany administrator")

    if not re.fullmatch(r"/dev/loop[0-9]+", device):
        raise ValueError("Niedozwolone urzadzenie")

    if not stat.S_ISBLK(os.stat(device).st_mode):
        raise ValueError("Wymagane urzadzenie blokowe")

    target_type = validate_loop_target(target)

    verify_write_target(
        device,
        "delete" if target_type == "rom" else "copy",
        target
    )

    limit = (
        2097152 if target_type == "list"
        else 65536 if target.lower().endswith(".cue")
        else 4294967295
    )

    digest = hashlib.sha256()
    size = 0

    with private_write_directory() as directory:

        process = subprocess.Popen(
            [
                "/usr/bin/timeout",
                "--kill-after=5s",
                "300s",
                "/usr/bin/mtype",
                "-i",
                device,
                target
            ],
            cwd=directory,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={
                "PATH": "/usr/bin:/bin",
                "LC_ALL": "C.UTF-8",
                "HOME": str(directory),
                "MTOOLSRC": "/dev/null"
            }
        )

        try:

            while True:

                chunk = process.stdout.read(1048576)

                if not chunk:
                    break

                size += len(chunk)

                if size > limit:
                    raise ValueError(
                        "Przekroczony rozmiar pliku"
                    )

                digest.update(chunk)

            if process.wait(timeout=10) != 0:
                raise RuntimeError(
                    "Blad odczytu pliku FAT32"
                )

        finally:

            if process.poll() is None:
                process.kill()

            process.stdout.close()
            process.wait()

    return {
        "target": target,
        "size": size,
        "sha256": digest.hexdigest(),
        "status": "OK"
    }


def read_staged_checksum(directory):

    import hashlib

    payload = verify_staged_payload(directory)

    digest = hashlib.sha256()
    size = 0

    with payload["path"].open("rb") as stream:

        while True:

            chunk = stream.read(1048576)

            if not chunk:
                break

            size += len(chunk)

            if size > payload["size"]:
                raise RuntimeError(
                    "Zmieniono rozmiar danych"
                )

            digest.update(chunk)

    if size != payload["size"]:
        raise RuntimeError(
            "Niezgodny rozmiar danych"
        )

    return {
        "size": size,
        "sha256": digest.hexdigest(),
        "status": "OK"
    }


class WriteVerificationError(RuntimeError):
    pass


def verify_written_payload(device, target, expected):

    actual = read_loop_checksum(device, target)

    if actual["size"] != expected["size"]:
        raise WriteVerificationError(
            "Niezgodny rozmiar zapisanego pliku"
        )

    if actual["sha256"] != expected["sha256"]:
        raise WriteVerificationError(
            "Niezgodna suma SHA256 zapisanego pliku"
        )

    return actual


def write_ext3_region(
    source,
    card,
    payload,
    original_sha256,
    expected_sha256
):

    import hashlib

    if os.geteuid() != 0:
        raise PermissionError("Wymagany administrator")

    offset = 486539264
    size = 67108864

    if card["data_offset"] != offset:
        raise ValueError("Nieprawidlowy offset EXT3")

    if card["data_size"] != size:
        raise ValueError("Nieprawidlowy rozmiar EXT3")

    if offset + size > card["roms_offset"]:
        raise ValueError("Przekroczono obszar EXT3")

    if not isinstance(payload, bytes) or len(payload) != size:
        raise ValueError("Nieprawidlowy obraz EXT3")

    if payload[1080:1082] != b"\x53\xef":
        raise ValueError("Brak sygnatury EXT3")

    for checksum in (original_sha256, expected_sha256):
        if not isinstance(checksum, str):
            raise ValueError("Brak sumy SHA256")

        if not re.fullmatch(r"[0-9a-f]{64}", checksum):
            raise ValueError("Nieprawidlowa suma SHA256")

    if hashlib.sha256(payload).hexdigest() != expected_sha256:
        raise RuntimeError("Niezgodny obraz EXT3")

    def read_checksum():

        digest = hashlib.sha256()
        position = 0

        while position < size:

            verify_card_sequence(source, card)

            chunk = os.pread(
                source.fileno(),
                min(1048576, size - position),
                offset + position
            )

            if not chunk:
                raise IOError("Niepelny odczyt EXT3")

            digest.update(chunk)
            position += len(chunk)

        verify_card_sequence(source, card)

        return digest.hexdigest()

    verify_card_sequence(source, card)

    if read_checksum() != original_sha256:
        raise RuntimeError("Oryginalny obszar EXT3 zostal zmieniony")

    for attempt in range(1, 4):

        position = 0

        while position < size:

            verify_card_sequence(source, card)

            chunk = payload[position:position + 1048576]

            written = os.pwrite(
                source.fileno(),
                chunk,
                offset + position
            )

            if written != len(chunk):
                raise IOError("Niepelny zapis EXT3")

            position += written

        os.fsync(source.fileno())

        verify_card_sequence(source, card)

        actual = read_checksum()

        if actual == expected_sha256:
            break

        if attempt == 3:
            raise RuntimeError(
                "Niezgodna suma SHA256 EXT3 po 3 probach"
            )

    return {
        "offset": offset,
        "size": size,
        "sha256": actual,
        "attempts": attempt,
        "status": "OK"
    }


@contextmanager
def open_card_for_write(expected, *, allow_unmount=False):

    import errno

    if type(allow_unmount) is not bool:
        raise ValueError("Nieprawidlowa zgoda na odmontowanie")

    from card_helper import scan_cards
    from card_detector import detect_open_card
    from fat32_analyzer import analyze_fat32

    if os.geteuid() != 0:
        raise PermissionError("Wymagany administrator")

    cards = scan_cards()

    if len(cards) != 1:
        raise RuntimeError(
            "Wymagana dokladnie jedna karta GameStick"
        )

    card = cards[0]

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

    for key in fields:
        if expected[key] != card[key]:
            raise RuntimeError("Niezgodna karta: " + key)

    flags = (
        os.O_RDWR | os.O_EXCL |
        os.O_CLOEXEC | os.O_NOFOLLOW
    )

    try:
        fd = os.open(card["device"], flags)

    except OSError as error:

        if error.errno != errno.EBUSY:
            raise

        if not allow_unmount:
            raise RuntimeError("CARD_BUSY") from None

        unmount_card_partitions(card)

        try:
            fd = os.open(card["device"], flags)
        except OSError as error:
            if error.errno == errno.EBUSY:
                raise RuntimeError("CARD_BUSY") from None
            raise

    with os.fdopen(fd, "r+b", buffering=0) as source:

        verify_card_sequence(source, card)

        detected = detect_open_card(
            source, card["device"]
        )

        if detected is None:
            raise RuntimeError("Niezgodna struktura karty")

        detected["diskseq"] = card["diskseq"]

        for key in fields:
            if detected[key] != expected[key]:
                raise RuntimeError(
                    "Zmieniono parametry karty: " + key
                )

        detected.update(
            analyze_fat32(source, detected)
        )

        verify_card_sequence(source, detected)

        yield source, detected

        os.fsync(source.fileno())

        verify_card_sequence(source, detected)



def only_dirty_bit(result, device):

    lines = [
        line.strip()
        for line in (result.stdout + "\n" + result.stderr).splitlines()
        if line.strip()
    ]

    expected = [
        "There are differences between boot sector and its backup.",
        "This is mostly harmless. Differences: (offset:original/backup)",
        "65:01/00",
        "Not automatically fixing this.",
        "Dirty bit is set. Fs was not properly unmounted and some data may be corrupt.",
        "Automatically removing dirty bit.",
        "Leaving filesystem unchanged."
    ]

    versions = 0
    summaries = 0
    findings = []

    for line in lines:

        if re.fullmatch(r"fsck\.fat \S+ \(\d{4}-\d{2}-\d{2}\)", line):
            versions += 1

        elif re.fullmatch(
            re.escape(device) + r": \d+ files, \d+/\d+ clusters",
            line
        ):
            summaries += 1

        else:
            findings.append(line)

    return (
        versions == 1
        and summaries == 1
        and sorted(findings) == sorted(expected)
    )


def repair_dirty_bit(source, card, device):

    import struct

    if os.geteuid() != 0 or source is None or card is None:
        raise PermissionError("Niedozwolona naprawa")

    verify_card_sequence(source, card)
    verify_loop_geometry(device, card, readonly=False)
    verify_writable_loop(device)

    fd = os.open(
        device, os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW
    )

    try:

        info = os.fstat(fd)

        if (
            not stat.S_ISBLK(info.st_mode)
            or info.st_rdev != os.stat(device).st_rdev
        ):
            raise RuntimeError("Niezgodne urzadzenie LOOP")

        primary = os.pread(fd, 512, 0)

        if len(primary) != 512 or primary[510:512] != b"\x55\xaa":
            raise RuntimeError("Nieprawidlowy sektor FAT32")

        bps = struct.unpack_from("<H", primary, 11)[0]
        reserved = struct.unpack_from("<H", primary, 14)[0]
        fat_count = primary[16]
        fat_size = struct.unpack_from("<I", primary, 36)[0]
        backup_sector = struct.unpack_from("<H", primary, 50)[0]

        if (
            bps != 512
            or fat_count != 2
            or fat_size == 0
            or not 0 < backup_sector < reserved
            or (reserved + fat_count * fat_size) * bps >= card["roms_size"]
        ):
            raise RuntimeError("Niezgodna geometria FAT32")

        backup = os.pread(fd, 512, backup_sector * bps)

        expected = primary[:65] + b"\x00" + primary[66:]

        if (
            primary[65] != 1
            or len(backup) != 512
            or backup != expected
        ):
            raise RuntimeError("Wykryto inne roznice sektora FAT32")

        for index in range(fat_count):

            offset = (reserved + index * fat_size) * bps + 4
            entry = os.pread(fd, 4, offset)

            if len(entry) != 4:
                raise RuntimeError("Niepelny odczyt FAT")

            flags = struct.unpack("<I", entry)[0]

            if flags & 0x0C000000 != 0x0C000000:
                raise RuntimeError("Dodatkowe nieprawidlowosci tablicy FAT")

        verify_card_sequence(source, card)
        verify_loop_geometry(device, card, readonly=False)
        verify_writable_loop(device)

        if os.pread(fd, 512, 0) != primary:
            raise RuntimeError("Zmieniono sektor FAT32")

        if os.pwrite(fd, expected, 0) != 512:
            raise IOError("Niepelny zapis sektora FAT32")

        os.fsync(fd)
        flush_loop_device(device)

        verify_card_sequence(source, card)

        if os.pread(fd, 512, 0) != expected:
            raise RuntimeError("Nieudana naprawa Dirty Bit")

    finally:
        os.close(fd)



def unmount_card_partitions(card):

    import json
    from pathlib import Path

    if os.geteuid() != 0:
        raise PermissionError("Wymagany administrator")

    disk = card["device"]

    if not re.fullmatch(r"/dev/sd[a-z]+", disk):
        raise RuntimeError("CARD_UNMOUNT_FAILED")

    with open(disk, "rb", buffering=0) as source:

        verify_card_sequence(source, card)

        result = subprocess.run(
            [
                "/usr/bin/lsblk",
                "--json", "--paths", "--tree",
                "--output",
                "PATH,TYPE,FSTYPE,MOUNTPOINTS,MAJ:MIN",
                disk
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=15
        )

        devices = json.loads(result.stdout)["blockdevices"]

        if len(devices) != 1:
            raise RuntimeError("CARD_UNMOUNT_FAILED")

        root = devices[0]

        if (
            root["path"] != disk
            or root["type"] != "disk"
            or any(root.get("mountpoints") or [])
        ):
            raise RuntimeError("CARD_UNMOUNT_FAILED")

        sysdisk = (
            Path("/sys/class/block") / Path(disk).name
        ).resolve(strict=True)

        targets = []

        for part in root.get("children", []):

            target = part["path"]

            if (
                part["type"] != "part"
                or part.get("children")
                or not re.fullmatch(re.escape(disk) + r"[0-9]+", target)
            ):
                raise RuntimeError("CARD_UNMOUNT_FAILED")

            mounts = [
                m for m in (part.get("mountpoints") or []) if m
            ]

            if not mounts:
                continue

            if (
                len(mounts) != 1
                or part.get("fstype") != "vfat"
                or not mounts[0].startswith(("/media/", "/run/media/"))
            ):
                raise RuntimeError("CARD_UNMOUNT_FAILED")

            syspart = (
                Path("/sys/class/block") / Path(target).name
            ).resolve(strict=True)

            info = os.stat(target)

            if (
                syspart.parent != sysdisk
                or not stat.S_ISBLK(info.st_mode)
                or f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}"
                    != part["maj:min"]
            ):
                raise RuntimeError("CARD_UNMOUNT_FAILED")

            targets.append((target, info.st_rdev))

        if not targets:
            raise RuntimeError("CARD_BUSY")

        for target, rdev in targets:

            verify_card_sequence(source, card)

            if os.stat(target).st_rdev != rdev:
                raise RuntimeError("CARD_UNMOUNT_FAILED")

            result = subprocess.run(
                ["/usr/bin/umount", "-i", "--", target],
                capture_output=True,
                text=True,
                timeout=30
            )

            if result.returncode != 0:
                raise RuntimeError("CARD_UNMOUNT_FAILED")

            verify_card_sequence(source, card)
