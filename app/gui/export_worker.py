# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from pathlib import Path

from PySide6.QtCore import QThread, Signal

from app.core.physical_export import (
    prepare_physical_export,
    verify_export_inventory
)

from app.core.card_exporter import (
    prepare_physical_ext3_export
)

from app.core.card_client import send_physical_export


class ExportWorker(QThread):

    completed = Signal(object)
    failed = Signal(str)
    progress = Signal(int, str)

    def __init__(self, database_path, parent=None, *, allow_dirty_repair=False, allow_unmount=False):
        super().__init__(parent)
        self.database_path = Path(database_path).resolve()
        self.allow_dirty_repair = allow_dirty_repair
        self.allow_unmount = allow_unmount

    def run(self):

        ext3_path = None

        try:

            root = self.database_path.parent

            if self.database_path.name != "game_list.db":
                raise ValueError(
                    self.tr("Nieprawidłowa baza kolekcji.")
                )

            self.progress.emit(
                10,
                self.tr("Przygotowywanie planu eksportu...")
            )

            result = prepare_physical_export(root)

            if result["status"] == "NO_CHANGES":
                self.completed.emit(result)
                return

            verify_export_inventory(result)

            original_ext3 = root / "original_ext3.img"

            if not original_ext3.is_file():
                raise RuntimeError(
                    self.tr(
                        "Pobierz ponownie bazę z karty microSD."
                    )
                )

            self.progress.emit(
                25,
                self.tr("Przygotowywanie obrazu EXT3...")
            )

            database = prepare_physical_ext3_export(
                original_ext3,
                root / "original.db",
                self.database_path
            )

            ext3_path = Path(database["path"])

            self.progress.emit(
                40,
                self.tr(
                    "Zapisywanie karty microSD. "
                    "Nie odłączaj karty!"
                )
            )

            exported = send_physical_export(
                result, ext3_path,
                allow_dirty_repair=self.allow_dirty_repair,
                allow_unmount=self.allow_unmount
            )

            self.progress.emit(
                100,
                self.tr("Eksport zakończony.")
            )

            self.completed.emit(exported)

        except Exception as error:

            message = str(error)
            lines = message.strip().splitlines()
            last = lines[-1] if lines else ""
            last = last.removeprefix("RuntimeError: ")

            if last == "CARD_BUSY":
                message = self.tr(
                    "Karta jest zamontowana lub zajęta. Zamknij programy korzystające z karty i zezwól na odmontowanie."
                )

            elif last == "CARD_UNMOUNT_FAILED":
                message = self.tr(
                    "Nie można bezpiecznie odmontować karty microSD."
                )

            elif last == "Oryginalny EXT3 zostal zmieniony":
                message = self.tr(
                    "Kolekcja jest nieaktualna. Pobierz ponownie bazę z karty microSD."
                )

            self.failed.emit(message)

        finally:

            if ext3_path is not None:
                ext3_path.unlink(missing_ok=True)
