# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from PySide6.QtCore import QSortFilterProxyModel


class GameFilterModel(QSortFilterProxyModel):

    def __init__(self, parent=None):
        super().__init__(parent)

        self.query = ""
        self.category = None

    def set_filters(self, text, category):

        if hasattr(self, "beginFilterChange") and hasattr(self, "endFilterChange"):
            self.beginFilterChange()

        self.query = text.casefold()
        self.category = category

        if hasattr(self, "beginFilterChange") and hasattr(self, "endFilterChange"):
            self.endFilterChange(
                QSortFilterProxyModel.Direction.Rows
            )
        else:
            self.invalidateFilter()

    def filterAcceptsRow(self, source_row, source_parent):

        model = self.sourceModel()

        if model is None:
            return False

        game = model.games[source_row]

        if self.category is not None:
            if game["class_type"] != self.category:
                return False

        return (
            self.query in str(game["en_name"]).casefold()
            or self.query in str(game["rom_base_name"]).casefold()
        )
