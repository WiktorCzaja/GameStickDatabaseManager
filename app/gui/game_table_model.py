# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    Qt
)

from app.core.platforms import category_name


class GameTableModel(QAbstractTableModel):

    HEADERS = (
        "ID",
        "Nazwa gry",
        "Plik ROM",
        "Emulator",
        "Kategoria"
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self.games = []

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.games)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.HEADERS)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):

        if not index.isValid():
            return None

        if role != Qt.ItemDataRole.DisplayRole:
            return None

        game = self.games[index.row()]

        values = (
            game["game_id"],
            game["en_name"],
            str(game["rom_base_name"]) + str(game["suffix"]),
            game["emu_type"],
            category_name(game["class_type"])
        )

        return values[index.column()]

    def headerData(
        self,
        section,
        orientation,
        role=Qt.ItemDataRole.DisplayRole
    ):

        if role != Qt.ItemDataRole.DisplayRole:
            return None

        if orientation == Qt.Orientation.Horizontal:
            if 0 <= section < len(self.HEADERS):
                return self.tr(self.HEADERS[section])

        return None

    def set_games(self, games):

        self.beginResetModel()

        try:
            self.games = list(games)
        finally:
            self.endResetModel()
