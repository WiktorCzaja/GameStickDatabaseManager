# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

import sys
import time
from app.core.paths import ASSETS, initialize_data_dirs
from PySide6.QtGui import QIcon, QPixmap, QColor
from PySide6.QtCore import Qt, QCoreApplication
from PySide6.QtWidgets import QSplashScreen

from PySide6.QtWidgets import QApplication, QMessageBox
from app.gui.main_window import MainWindow
from app.gui.theme import apply_theme
from app.gui.language import apply_language

from app.core.transaction_recovery import (
    recover_pending_transactions
)


def main():

    import os

    if sys.platform.startswith("linux") and os.geteuid() == 0:
        print(
            "Run GameStick Database Manager as a regular user.",
            file=sys.stderr
        )
        sys.exit(1)


    app = QApplication(sys.argv)
    app.setApplicationName("GameStick Database Manager")
    app.setApplicationVersion("1.0")
    assets = ASSETS
    app.setWindowIcon(QIcon(str(assets / "icon.png")))

    apply_language(app)
    apply_theme(app)

    pixmap = QPixmap(str(assets / "logo.png"))
    splash = None

    if not pixmap.isNull():

        pixmap = pixmap.scaled(
            560, 470,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )

        splash = QSplashScreen(pixmap)
        splash.show()
        splash_started = time.monotonic()

    def startup_message(message):

        if splash is not None:
            splash.showMessage(
                message,
                Qt.AlignmentFlag.AlignBottom |
                Qt.AlignmentFlag.AlignHCenter,
                QColor("#FFFFFF")
            )
            app.processEvents()

    startup_message(QCoreApplication.translate("Startup", 'Sprawdzanie spójności danych...'))

    try:
        initialize_data_dirs()
        results = recover_pending_transactions()

    except Exception as error:

        if splash is not None:
            splash.close()

        QMessageBox.critical(
            None,
            QCoreApplication.translate("Startup", 'Blad odzyskiwania danych'),
            QCoreApplication.translate("Startup", 'Nie mozna bezpiecznie uruchomic programu.\n\n{}\n\nDziennik transakcji zostal zachowany do diagnostyki.').format(error)
        )

        sys.exit(1)

    if results:

        if splash is not None:
            splash.hide()

        QMessageBox.information(
            None,
            QCoreApplication.translate("Startup", 'Odzyskiwanie danych'),
            QCoreApplication.translate("Startup", 'Przywrocono spojnosc kolekcji.\n\nLiczba odzyskanych transakcji: {}').format(len(results))
        )

    if splash is not None:
        splash.show()

    startup_message(QCoreApplication.translate("Startup", 'Ładowanie interfejsu...'))

    window = MainWindow()

    startup_message(QCoreApplication.translate("Startup", 'Program gotowy'))

    if splash is not None:
        while time.monotonic() - splash_started < 5:
            app.processEvents()
            time.sleep(0.02)

    window.show()

    if splash is not None:
        splash.finish(window)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
