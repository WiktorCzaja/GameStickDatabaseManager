# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from PySide6.QtCore import QThread, Signal
from app.core.card_client import download_database


class CardWorker(QThread):

    completed = Signal(object)
    failed = Signal(str)

    def run(self):

        try:
            result = download_database()
            self.completed.emit(result)

        except Exception as error:
            self.failed.emit(str(error))
