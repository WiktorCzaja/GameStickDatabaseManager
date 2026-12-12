# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from pathlib import Path

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout,
    QFormLayout, QLineEdit, QPushButton,
    QComboBox, QFileDialog, QMessageBox,
    QLabel, QDialogButtonBox
)

from app.core.platforms import CATEGORIES
from app.core.rom_validator import get_allowed_rom_suffixes
from app.core.platform_mapping import get_allowed_emulators


class ImportDialog(QDialog):

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setWindowTitle(self.tr('Importowanie nowej gry'))
        self.resize(650, 320)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.platform = QComboBox()

        for category, name in sorted(
            CATEGORIES.items(),
            key=lambda item: item[1]
        ):
            self.platform.addItem(name, category)

        form.addRow(self.tr('Platforma:'), self.platform)

        self.format_info = QLabel()
        self.format_info.setWordWrap(True)

        form.addRow(
            self.tr("Format ROM:"),
            self.format_info
        )

        self.rom_path = QLineEdit()
        self.rom_path.setReadOnly(True)

        browse = QPushButton(self.tr('Przeglądaj'))
        browse.clicked.connect(self.select_rom)

        rom_layout = QHBoxLayout()
        rom_layout.addWidget(self.rom_path)
        rom_layout.addWidget(browse)

        form.addRow(self.tr('Plik ROM:'), rom_layout)

        self.en_name = QLineEdit()
        self.en_name.setMaxLength(168)
        form.addRow(self.tr('Nazwa gry:'), self.en_name)

        self.cn_name = QLineEdit()
        self.cn_name.setMaxLength(128)
        form.addRow(self.tr('Nazwa chińska:'), self.cn_name)

        self.emulator = QComboBox()
        form.addRow(self.tr('Emulator:'), self.emulator)

        self.platform.currentIndexChanged.connect(
            self.update_emulators
        )

        self.update_emulators()

        layout.addLayout(form)

        layout.addWidget(QLabel(
            self.tr('Nazwa chińska jest opcjonalna.')
        ))

        layout.addWidget(QLabel(
            self.tr('Kopia bezpieczeństwa bazy zostanie utworzona automatycznie.')
        ))

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel
        )

        buttons.button(
            QDialogButtonBox.StandardButton.Ok
        ).setText(self.tr('Importuj grę'))

        buttons.button(
            QDialogButtonBox.StandardButton.Cancel
        ).setText(self.tr('Anuluj'))

        buttons.accepted.connect(self.validate_form)
        buttons.rejected.connect(self.reject)

        layout.addWidget(buttons)

    def select_rom(self):

        category = self.platform.currentData()

        if category == 7:
            file_filter = self.tr("Pliki ROM (*.img *.IMG)")
        else:
            file_filter = self.tr("Pliki ROM (*.zip *.ZIP)")

        path, _ = QFileDialog.getOpenFileName(
            self,
            self.tr('Wybierz plik ROM'),
            "",
            file_filter
        )

        if path:
            self.rom_path.setText(path)
            self.en_name.setText(Path(path).stem)

    def update_emulators(self):
        self.emulator.clear()

        category = self.platform.currentData()

        if category == 7:
            self.format_info.setText(
                self.tr("IMG (.img). Obraz płyty PlayStation.")
            )
        else:
            self.format_info.setText(
                self.tr("ZIP (.zip). Archiwum gry dla wybranej platformy.")
            )

        for emulator in get_allowed_emulators(category):
            self.emulator.addItem(
                str(emulator), emulator
            )

    def validate_form(self):
        if not Path(self.rom_path.text()).is_file():
            QMessageBox.warning(
                self, self.tr('Uwaga'), self.tr('Wybierz plik ROM')
            )
            return

        allowed = get_allowed_rom_suffixes(
            self.platform.currentData()
        )

        suffix = Path(self.rom_path.text()).suffix.lower()

        if suffix not in allowed:
            QMessageBox.warning(
                self,
                self.tr("Uwaga"),
                self.tr(
                    "Dozwolony format ROM dla wybranej platformy: {}"
                ).format(", ".join(allowed))
            )
            return

        if not self.en_name.text().strip():
            QMessageBox.warning(
                self, self.tr('Uwaga'), self.tr('Podaj nazwę gry')
            )
            return

        self.accept()

    def get_data(self):
        return {
            "rom_path": self.rom_path.text(),
            "en_name": self.en_name.text().strip(),
            "cn_name": self.cn_name.text().strip(),
            "category_id": self.platform.currentData(),
            "emulator_id": self.emulator.currentData()
        }
