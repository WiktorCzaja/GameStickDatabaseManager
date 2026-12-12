# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel,
    QCheckBox, QDialogButtonBox
)


class ExportWarning(QDialog):

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setWindowTitle(self.tr('Ważna informacja'))
        self.setMinimumWidth(580)

        layout = QVBoxLayout(self)

        title = QLabel(
            self.tr('<h2>UWAGA! WAŻNA INFORMACJA</h2>')
        )
        layout.addWidget(title)

        message = QLabel(
            self.tr('Wszystkie operacje wykonywane za pomocą programu GameStick Database Manager użytkownik wykonuje na własną odpowiedzialność.\n\nPrzed rozpoczęciem korzystania z programu należy obowiązkowo wykonać pełną kopię zapasową karty microSD.\n\nNieprawidłowe wykonanie operacji, przerwanie zapisu lub odłączenie karty może spowodować utratę danych albo uniemożliwić uruchomienie konsoli.\n\nProgram jest udostępniany bez gwarancji, zgodnie z licencją GNU GPL v3 lub nowszą.')
        )

        message.setWordWrap(True)
        layout.addWidget(message)

        self.confirmation = QCheckBox(
            self.tr('Potwierdzam wykonanie kopii zapasowej karty microSD, rozumiem ryzyko i akceptuję warunki.')
        )

        layout.addWidget(self.confirmation)

        self.allow_dirty_repair = QCheckBox(
            self.tr("Zezwalam na usunięcie znacznika Dirty Bit.")
        )
        self.allow_dirty_repair.setChecked(False)
        layout.addWidget(self.allow_dirty_repair)

        explanation = QLabel(
            self.tr("Tylko jeśli kontrola FAT32 nie wykryje innych błędów.")
        )
        explanation.setWordWrap(True)
        layout.addWidget(explanation)

        self.allow_unmount = QCheckBox(
            self.tr("Zezwalam na odmontowanie partycji karty microSD przed zapisem.")
        )
        self.allow_unmount.setChecked(False)
        layout.addWidget(self.allow_unmount)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel
        )

        accept = buttons.button(
            QDialogButtonBox.StandardButton.Ok
        )

        accept.setText(self.tr('Akceptuję'))
        accept.setEnabled(False)

        buttons.button(
            QDialogButtonBox.StandardButton.Cancel
        ).setText(self.tr('Anuluj'))

        self.confirmation.toggled.connect(
            accept.setEnabled
        )

        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout.addWidget(buttons)
