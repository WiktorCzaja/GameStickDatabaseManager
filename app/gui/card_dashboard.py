# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from collections import Counter

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QFormLayout,
    QLabel, QGroupBox, QProgressBar
)

from PySide6.QtWidgets import (
    QScrollArea, QHBoxLayout
)

from PySide6.QtCore import Qt

from app.core.platforms import category_name


class CardDashboard(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)

        layout = QVBoxLayout(self)

        title = QLabel(self.tr('Analiza karty GameStick'))
        title.setStyleSheet(
            "font-size: 22px; font-weight: bold;"
        )
        layout.addWidget(title)

        group = QGroupBox(self.tr('Informacje o karcie'))
        form = QFormLayout(group)
        form.setVerticalSpacing(8)
        form.setHorizontalSpacing(24)
        form.setContentsMargins(16, 20, 16, 16)

        self.fields = {}

        for key, name in [
            ("device", self.tr('Urządzenie')),
            ("profile", self.tr('Profil konsoli')),
            ("capacity", self.tr('Pojemność karty')),
            ("fat32", self.tr('Rozmiar FAT32')),
            ("used", self.tr('Zajęte miejsce')),
            ("free", self.tr('Wolne miejsce')),
            ("unused", self.tr('Nieprzydzielona przestrzeń')),
            ("expansion", self.tr('Możliwość powiększenia')),
            ("games", self.tr('Liczba gier')),
            ("platforms", self.tr('Liczba platform'))
        ]:
            label = QLabel(self.tr('Brak danych'))
            label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            self.fields[key] = label
            form.addRow(name + ":", label)

        layout.addWidget(group)

        self.storage = QProgressBar()
        self.storage.setRange(0, 100)
        self.storage.setMinimumHeight(28)
        self.storage.setFormat(self.tr('Wykorzystanie FAT32: %p%'))
        self.storage.hide()
        layout.addWidget(self.storage)

        chart_group = QGroupBox(
            self.tr('Liczba gier według platform')
        )
        chart_layout = QVBoxLayout(chart_group)

        self.chart_scroll = QScrollArea()
        self.chart_scroll.setWidgetResizable(True)
        self.chart_scroll.setMinimumHeight(250)

        chart_layout.addWidget(self.chart_scroll)
        layout.addWidget(chart_group, 1)

    def format_size(self, value):
        if value is None:
            return self.tr('Brak danych')

        if value < 1024**2:
            return f"{value / 1024:.2f} KiB"

        return f"{value / 1024**3:.2f} GiB"

    def update_card(self, card, games):

        card = card or {}

        for label in self.fields.values():
            label.setText(self.tr('Brak danych'))

        self.storage.hide()

        self.fields["device"].setText(
            str(card.get("device", self.tr('Brak danych')))
        )

        self.fields["profile"].setText(
            str(card.get("profile", self.tr('Brak danych')))
        )

        self.fields["capacity"].setText(
            self.format_size(card.get("card_size"))
        )

        self.fields["fat32"].setText(
            self.format_size(card.get("roms_size"))
        )

        self.fields["unused"].setText(
            self.format_size(card.get("unused_bytes"))
        )

        if "expansion_available" in card:
            self.fields["expansion"].setText(
                self.tr('Tak') if card["expansion_available"]
                else self.tr('Nie')
            )

        used = card.get("used_bytes")
        free = card.get("free_bytes")

        self.fields["used"].setText(
            self.format_size(used)
        )

        self.fields["free"].setText(
            self.format_size(free)
        )

        if used is not None and free is not None:
            total = used + free

            if total > 0:
                self.storage.setValue(
                    round(100 * used / total)
                )
                self.storage.show()

        self.update_games(games)

    def update_games(self, games):

        counts = Counter(
            game["class_type"] for game in games
        )

        self.fields["games"].setText(str(len(games)))
        self.fields["platforms"].setText(str(len(counts)))

        self.update_chart(counts)

    def update_chart(self, counts):

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setSpacing(6)

        maximum = max(counts.values(), default=1)

        ordered = sorted(
            counts.items(),
            key=lambda item: item[1],
            reverse=True
        )

        for category, count in ordered:

            row = QHBoxLayout()

            name = QLabel(category_name(category))
            name.setFixedWidth(190)

            bar = QProgressBar()
            bar.setRange(0, maximum)
            bar.setValue(count)
            bar.setTextVisible(False)
            bar.setFixedHeight(18)
            bar.setProperty("role", "platform")

            number = QLabel(str(count))
            number.setFixedWidth(55)
            number.setAlignment(
                Qt.AlignmentFlag.AlignRight |
                Qt.AlignmentFlag.AlignVCenter
            )

            row.addWidget(name)
            row.addWidget(bar, 1)
            row.addWidget(number)

            layout.addLayout(row)

        layout.addStretch()

        self.chart_scroll.setWidget(content)
