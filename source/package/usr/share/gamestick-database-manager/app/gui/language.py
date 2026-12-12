# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from pathlib import Path

from PySide6.QtCore import (
    QSettings,
    QTranslator,
    QLibraryInfo
)


def language_settings():

    return QSettings(
        "Wiki",
        "GameStickDatabaseManagerInstalled"
    )


def get_language():

    language = language_settings().value(
        "language", "pl"
    )

    return language if language in ("pl", "en") else "pl"


def set_language(language):

    if language not in ("pl", "en"):
        raise ValueError("Unsupported language")

    settings = language_settings()
    settings.setValue("language", language)
    settings.sync()


def apply_language(app):

    language = get_language()

    directory = (
        Path(__file__).resolve().parents[2]
        / "translations"
    )

    app.translators = []

    qt_translator = QTranslator(app)

    if qt_translator.load(
        "qtbase_" + language,
        QLibraryInfo.path(
            QLibraryInfo.LibraryPath.TranslationsPath
        )
    ):
        app.installTranslator(qt_translator)
        app.translators.append(qt_translator)

    if language == "en":

        translator = QTranslator(app)

        if translator.load(
            str(directory / "gamestick_en.qm")
        ):
            app.installTranslator(translator)
            app.translators.append(translator)

    return language
