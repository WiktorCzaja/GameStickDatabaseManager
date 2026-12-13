# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QPushButton, QLabel,
    QLineEdit, QTableView,
    QFileDialog, QMessageBox, QHeaderView,
    QAbstractItemView, QComboBox
)

from app.core.database import GameDatabase
from app.core.backup import create_backup
from app.core.editor import GameEditor
from app.core.rename_service import rename_game
from app.core.import_service import import_game
from app.core.delete_service import delete_game
from app.gui.import_dialog import ImportDialog
from app.gui.card_worker import CardWorker
from app.gui.card_dashboard import CardDashboard
from PySide6.QtWidgets import QTabWidget
from app.gui.export_warning import ExportWarning
from app.gui.export_worker import ExportWorker
from PySide6.QtWidgets import QProgressBar
from app.gui.game_table_model import GameTableModel
from app.gui.game_filter_model import GameFilterModel
from PySide6.QtCore import Qt, QSettings, QByteArray
from PySide6.QtGui import QActionGroup
from app.gui.language import get_language, set_language
import sys
from pathlib import Path
from PySide6.QtWidgets import QInputDialog
from app.core.platforms import CATEGORIES, category_name


class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle(
            "GameStick Database Manager 1.0"
        )
        self.resize(1100, 700)

        self.games = []
        self.db = None
        self.card_worker = None
        self.export_worker = None

        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)

        central = QWidget()
        self.tabs.addTab(central, self.tr('Menedżer gier'))

        self.dashboard = CardDashboard()
        self.tabs.addTab(self.dashboard, self.tr('Analiza karty'))

        self.dashboard.update_card({}, [])

        layout = QVBoxLayout(central)
        toolbar = QHBoxLayout()

        self.open_button = QPushButton(self.tr('Otwórz bazę'))
        self.open_button.clicked.connect(self.open_database)

        self.search = QLineEdit()
        self.search.setPlaceholderText(self.tr('Szukaj gry...'))
        from PySide6.QtCore import QTimer

        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(300)

        self.search_timer.timeout.connect(
            lambda: self.filter_games(self.search.text())
        )

        self.search.textChanged.connect(
            lambda: self.search_timer.start()
        )

        toolbar.addWidget(self.open_button)

        self.card_button = QPushButton(self.tr('Wczytaj z karty GameStick'))
        self.card_button.clicked.connect(self.load_card_database)
        self.card_button.setEnabled(sys.platform.startswith("linux"))
        toolbar.addWidget(self.card_button)

        self.edit_button = QPushButton(self.tr('Edytuj grę'))
        self.edit_button.clicked.connect(self.edit_game)
        toolbar.addWidget(self.edit_button)

        self.import_button = QPushButton(self.tr('Importuj grę'))
        self.import_button.clicked.connect(self.import_new_game)
        toolbar.addWidget(self.import_button)

        self.delete_button = QPushButton(self.tr('Usuń grę'))
        self.delete_button.clicked.connect(self.delete_selected_game)
        toolbar.addWidget(self.delete_button)


        self.platform = QComboBox()
        self.platform.addItem(self.tr('Wszystkie platformy'), None)

        for category, name in sorted(
            CATEGORIES.items(), key=lambda item: item[1]
        ):
            self.platform.addItem(name, category)

        self.platform.currentIndexChanged.connect(
            lambda: self.filter_games(self.search.text())
        )



        layout.addLayout(toolbar)

        export_toolbar = QHBoxLayout()

        self.export_button = QPushButton(self.tr('Eksportuj kolekcję'))
        self.export_button.clicked.connect(self.export_games)
        self.export_button.setEnabled(
            sys.platform.startswith("linux")
        )

        toolbar.addWidget(self.export_button)
        toolbar.addStretch()

        self.search.setClearButtonEnabled(True)
        self.search.setMinimumHeight(36)
        self.platform.setMinimumHeight(36)
        self.platform.setMinimumWidth(220)

        export_toolbar.addWidget(self.search, 1)
        export_toolbar.addWidget(self.platform)


        layout.addLayout(export_toolbar)

        self.export_progress = QProgressBar()
        self.export_progress.setRange(0, 100)
        self.export_progress.setValue(0)
        self.export_progress.hide()

        layout.addWidget(self.export_progress)

        self.info = QLabel(self.tr('Nie otwarto bazy danych'))
        layout.addWidget(self.info)

        self.table = QTableView()

        self.table_model = GameTableModel(self)
        self.filter_model = GameFilterModel(self)

        self.filter_model.setSourceModel(self.table_model)
        self.table.setModel(self.filter_model)

        self.loaded_games = self.games

        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )

        header.setMinimumSectionSize(45)

        for column, width in enumerate(
            (65, 380, 330, 100, 160)
        ):
            header.resizeSection(column, width)

        layout.addWidget(self.table)

        self.statusBar().showMessage(
            self.tr('Autor: Wiktor Czaja (wiki) | GPL v3')
        )

        self.configure_appearance()
        self.create_menu()
        self.restore_window_settings()

    def window_settings(self):

        return QSettings(
            "GameStickDatabaseManager",
            "WindowSettings"
        )

    def restore_window_settings(self):

        settings = self.window_settings()

        geometry = settings.value("geometry")

        if isinstance(geometry, QByteArray):
            self.restoreGeometry(geometry)

        header_state = settings.value("table_header")

        if isinstance(header_state, QByteArray):
            self.table.horizontalHeader().restoreState(
                header_state
            )

        tab = settings.value("active_tab", 0, type=int)

        if 0 <= tab < self.tabs.count():
            self.tabs.setCurrentIndex(tab)

    def save_window_settings(self):

        settings = self.window_settings()

        settings.setValue(
            "geometry", self.saveGeometry()
        )

        settings.setValue(
            "table_header",
            self.table.horizontalHeader().saveState()
        )

        settings.setValue(
            "active_tab", self.tabs.currentIndex()
        )

        settings.sync()

    def configure_appearance(self):

        from PySide6.QtWidgets import QStyle
        from PySide6.QtCore import QSize

        style = self.style()
        icons = QStyle.StandardPixmap

        buttons = (
            (self.open_button, icons.SP_DialogOpenButton),
            (self.card_button, icons.SP_DriveHDIcon),
            (self.edit_button, icons.SP_FileDialogDetailedView),
            (self.import_button, icons.SP_DialogApplyButton),
            (self.delete_button, icons.SP_TrashIcon),
            (self.export_button, icons.SP_DialogSaveButton)
        )

        for button, icon in buttons:

            button.setIcon(style.standardIcon(icon))
            button.setIconSize(QSize(18, 18))
            button.setMinimumHeight(36)

        self.import_button.setProperty("role", "success")
        self.delete_button.setProperty("role", "danger")
        self.edit_button.setProperty("role", "secondary")

        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setShowGrid(False)

        self.tabs.setIconSize(QSize(18, 18))

        self.tabs.setTabIcon(
            0, style.standardIcon(icons.SP_FileDialogListView)
        )

        self.tabs.setTabIcon(
            1, style.standardIcon(icons.SP_DriveHDIcon)
        )

        self.info.setStyleSheet(
            "font-weight: bold; padding: 5px;"
        )


    def create_menu(self):
        menu = self.menuBar()

        file_menu = menu.addMenu(self.tr('Plik'))
        file_menu.addAction(self.tr('Otwórz bazę'), self.open_database)
        file_menu.addAction(self.tr('Zamknij bazę'), self.close_database)
        file_menu.addSeparator()
        file_menu.addAction(self.tr('Zakończ'), self.close)

        tools = menu.addMenu(self.tr('Narzędzia'))
        tools.addAction(self.tr('Sprawdź integralność'), self.check_database)
        tools.addAction(self.tr('Statystyki gier'), self.show_statistics)
        tools.addSeparator()
        tools.addAction(
            self.tr('Utwórz kopię bezpieczeństwa'),
            self.backup_database
        )

        view_menu = menu.addMenu(self.tr('Widok'))

        view_menu.addAction(
            self.tr('Motyw ciemny'),
            lambda: self.change_theme("dark")
        )

        view_menu.addAction(
            self.tr('Motyw jasny'),
            lambda: self.change_theme("light")
        )

        language_menu = menu.addMenu(self.tr("Język"))

        self.language_group = QActionGroup(self)
        self.language_group.setExclusive(True)

        for code, name in (
            ("pl", "Polski"),
            ("en", "English")
        ):
            action = language_menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(code == get_language())
            self.language_group.addAction(action)

            action.triggered.connect(
                lambda checked, lang=code:
                self.change_language(lang)
            )

        help_menu = menu.addMenu(self.tr('Pomoc'))
        help_menu.addAction(self.tr('O programie'), self.show_about)

    def change_language(self, language):

        if language == get_language():
            return

        set_language(language)

        QMessageBox.information(
            self,
            self.tr("Zmiana języka"),
            self.tr(
                "Uruchom ponownie program, "
                "aby zastosować nowy język."
            )
        )

    def change_theme(self, mode):

        from PySide6.QtWidgets import QApplication
        from app.gui.theme import apply_theme

        apply_theme(QApplication.instance(), mode)

    def close_database(self):
        self.db = None
        self.games = []
        self.search.clear()
        self.platform.setCurrentIndex(0)
        self.table_model.set_games([])
        self.loaded_games = self.games
        self.search_timer.stop()
        self.info.setText(self.tr('Nie otwarto bazy danych'))
        self.dashboard.update_card({}, [])

    def check_database(self):
        if self.db is None:
            QMessageBox.warning(self, self.tr('Uwaga'), self.tr('Otwórz bazę danych'))
            return

        try:
            result = self.db.integrity_check()
            QMessageBox.information(
                self, self.tr('Integralność bazy'), result
            )
        except Exception as error:
            QMessageBox.critical(self, self.tr('Błąd'), str(error))

    def show_statistics(self):
        if self.db is None:
            QMessageBox.warning(self, self.tr('Uwaga'), self.tr('Otwórz bazę danych'))
            return

        counts = {}

        for game in self.games:
            category = game["class_type"]
            counts[category] = counts.get(category, 0) + 1

        lines = [
            f"{category_name(category)}: {count}"
            for category, count in sorted(counts.items())
        ]

        lines.append(self.tr("Razem: {}").format(len(self.games)))

        QMessageBox.information(
            self, self.tr('Statystyki gier'), "\n".join(lines)
        )

    def show_about(self):

        from PySide6.QtWidgets import QDialog, QDialogButtonBox
        from PySide6.QtGui import QPixmap, QIcon

        assets = Path(__file__).resolve().parents[2] / "assets"

        dialog = QDialog(self)
        dialog.setWindowTitle(self.tr('O programie'))
        dialog.setWindowIcon(QIcon(str(assets / "icon.png")))
        dialog.setFixedWidth(520)

        layout = QVBoxLayout(dialog)
        layout.setSpacing(15)

        logo = QLabel()
        pixmap = QPixmap(str(assets / "logo.png"))

        if not pixmap.isNull():
            logo.setPixmap(
                pixmap.scaled(
                    460, 390,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
            )

        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(logo)

        info = QLabel(
            self.tr('<h2>GameStick Database Manager 1.0</h2><p>Darmowy menedżer kolekcji gier GameStick.</p><p><b>Autor:</b> Wiktor Czaja (wiki)<br><b>Licencja:</b> GNU GPL v3 lub nowsza<br><b>Platformy:</b> Windows i Linux</p><p>Free and Open Source Software</p>')
        )

        info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info.setWordWrap(True)
        layout.addWidget(info)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
        )

        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)

        dialog.exec()

    def open_database(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            self.tr('Otwórz bazę GameStick'),
            "",
            self.tr('Bazy SQLite (*.db);;Wszystkie pliki (*)')
        )

        if not path:
            return

        try:
            db = GameDatabase(path)

            if db.integrity_check() != "ok":
                raise ValueError(self.tr('Baza jest uszkodzona'))

            self.games = db.get_games()
            self.db = db
            self.filter_games(self.search.text())
            self.dashboard.update_card({}, self.games)

        except Exception as error:
            QMessageBox.critical(
                self, self.tr('Błąd'), str(error)
            )

    def filter_games(self, text):

        if self.loaded_games is not self.games:
            self.table_model.set_games(self.games)
            self.loaded_games = self.games

        self.filter_model.set_filters(
            text,
            self.platform.currentData()
        )

        self.info.setText(
            self.tr("Wyświetlono: {} / {} gier").format(self.filter_model.rowCount(), len(self.games))
        )

    def selected_game(self):

        rows = self.table.selectionModel().selectedRows()

        if not rows:
            return None

        index = self.filter_model.mapToSource(rows[0])

        if not index.isValid():
            return None

        return self.table_model.games[index.row()]

    def backup_database(self):
        if self.db is None:
            QMessageBox.warning(
                self, self.tr('Uwaga'), self.tr('Otwórz bazę danych')
            )
            return

        try:
            destination = create_backup(self.db.path)

            QMessageBox.information(
                self,
                self.tr('Kopia bezpieczeństwa'),
                self.tr('Kopia została utworzona poprawnie.')
                + chr(10) + chr(10)
                + str(destination)
            )

        except Exception as error:
            QMessageBox.critical(
                self, self.tr('Błąd kopii'), str(error)
            )

    def get_collection_root(self):

        if self.db is None:
            return None

        workspace = (
            Path(__file__).resolve().parents[2]
            / "workspace"
        ).resolve()

        database = Path(self.db.path).resolve()
        root = database.parent

        if database.name != "game_list.db":
            return None

        if root == workspace / "import_test":
            return root

        if root.parent != workspace / "collections":
            return None

        if not (root / "original.db").is_file():
            return None

        if not (root / "card.json").is_file():
            return None

        for folder in ("list_new", "original_lists", "roms"):

            path = root / folder

            if not path.is_dir() or path.is_symlink():
                return None

        return root


    def edit_game(self):
        if self.db is None:
            QMessageBox.warning(
                self, self.tr('Uwaga'), self.tr('Otwórz bazę danych')
            )
            return

        game = self.selected_game()

        if game is None:
            QMessageBox.warning(
                self, self.tr('Uwaga'), self.tr('Wybierz grę z tabeli')
            )
            return

        try:
            editor = GameEditor(self.db.path)

            game_id = int(game["game_id"])
            old_name = str(game["en_name"])

            new_name, accepted = QInputDialog.getText(
                self,
                self.tr('Edycja gry'),
                self.tr('Nowa nazwa gry:'),
                text=old_name
            )

            if not accepted:
                return

            new_name = new_name.strip()

            if new_name == old_name:
                return

            collection_root = self.get_collection_root()

            if collection_root is not None:

                result = rename_game(
                    editor.path,
                    collection_root,
                    game_id,
                    new_name
                )

                backup = (
                    str(result["database_backup"])
                    + chr(10) + chr(10)
                    + self.tr('Kopia listy gier:')
                    + chr(10)
                    + str(result["list_backup"])
                )

            else:
                backup = editor.rename_game(
                    game_id,
                    new_name
                )

            self.games = self.db.get_games()
            self.dashboard.update_games(self.games)

            self.filter_games(self.search.text())

            QMessageBox.information(
                self,
                self.tr('Edycja zakończona'),
                self.tr('Nazwa gry została zmieniona.')
                + chr(10) + chr(10)
                + self.tr('Kopia bezpieczeństwa:')
                + chr(10) + str(backup)
            )

        except Exception as error:
            QMessageBox.critical(
                self, self.tr('Błąd edycji'), str(error)
            )


    def import_new_game(self):
        if self.db is None:
            QMessageBox.warning(
                self, self.tr('Uwaga'), self.tr('Otwórz bazę danych')
            )
            return

        collection_root = self.get_collection_root()

        if collection_root is None:
            QMessageBox.warning(
                self,
                self.tr('Uwaga'),
                self.tr('Wczytaj karte GameStick lub kolekcje testowa')
            )
            return

        dialog = ImportDialog(self)

        if not dialog.exec():
            return

        try:
            result = import_game(
                database_path=self.db.path,
                root=collection_root,
                **dialog.get_data()
            )

        except Exception as error:
            QMessageBox.critical(
                self, self.tr('Błąd importu'), str(error)
            )
            return

        QMessageBox.information(
            self,
            self.tr('Import zakończony'),
            self.tr('Gra została dodana poprawnie.')
            + chr(10)
            + self.tr('ID gry: ') + str(result["game_id"])
            + chr(10) + chr(10)
            + self.tr('Kopia bezpieczeństwa:')
            + chr(10)
            + str(result["backup"])
        )

        try:
            self.games = self.db.get_games()
            self.dashboard.update_games(self.games)
            self.filter_games(self.search.text())

        except Exception as error:
            QMessageBox.warning(
                self,
                self.tr('Odświeżanie tabeli'),
                self.tr('Import zapisany. Otwórz ponownie bazę.')
                + chr(10) + str(error)
            )


    def delete_selected_game(self):
        if self.db is None:
            QMessageBox.warning(
                self, self.tr('Uwaga'), self.tr('Otwórz bazę danych')
            )
            return

        collection_root = self.get_collection_root()

        if collection_root is None:
            QMessageBox.warning(
                self,
                self.tr('Uwaga'),
                self.tr('Wczytaj kartę GameStick lub kolekcję testową')
            )
            return

        game = self.selected_game()

        if game is None:
            QMessageBox.warning(
                self, self.tr('Uwaga'), self.tr('Wybierz grę z tabeli')
            )
            return

        game_id = int(game["game_id"])
        game_name = str(game["en_name"])

        answer = QMessageBox.question(
            self,
            self.tr('Potwierdzenie usunięcia'),
            self.tr('Czy usunąć grę:')
            + chr(10) + game_name
            + chr(10) + chr(10)
            + self.tr('Zmiana zostanie zapisana w kolekcji roboczej.')
            + chr(10)
            + self.tr('Karta microSD pozostanie bez zmian.'),
            QMessageBox.StandardButton.Yes |
            QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            result = delete_game(
                self.db.path,
                collection_root,
                game_id
            )

        except Exception as error:
            QMessageBox.critical(
                self, self.tr('Błąd usuwania'), str(error)
            )
            return

        if result["shared_rom"]:
            message = self.tr('Współdzielony ROM został zachowany.')

        elif result["on_card"]:
            message = (
                self.tr('Gra została oznaczona do usunięcia.')
                + chr(10)
                + self.tr('ROM pozostanie na karcie do czasu eksportu.')
            )

        else:
            message = (
                self.tr('ROM przeniesiono do kwarantanny:')
                + chr(10)
                + str(result["quarantined_rom"])
            )

        QMessageBox.information(
            self,
            self.tr('Usuwanie zakończone'),
            self.tr('Gra została usunięta poprawnie.')
            + chr(10) + chr(10)
            + message
            + chr(10) + chr(10)
            + self.tr('Kopia bezpieczeństwa:')
            + chr(10)
            + str(result["database_backup"])
        )

        try:
            self.games = self.db.get_games()
            self.dashboard.update_games(self.games)
            self.filter_games(self.search.text())

        except Exception as error:
            QMessageBox.warning(
                self,
                self.tr('Odświeżanie tabeli'),
                self.tr('Usunięcie zapisane. Otwórz ponownie bazę.')
                + chr(10) + str(error)
            )


    def load_card_database(self):

        if self.card_worker is not None:
            return

        self.card_worker = CardWorker(self)

        self.card_worker.completed.connect(
            self.card_database_loaded
        )

        self.card_worker.failed.connect(
            self.card_database_failed
        )

        self.card_worker.finished.connect(
            self.card_worker_finished
        )

        self.card_button.setEnabled(False)
        self.open_button.setEnabled(False)
        self.edit_button.setEnabled(False)
        self.import_button.setEnabled(False)
        self.delete_button.setEnabled(False)
        self.menuBar().setEnabled(False)

        self.statusBar().showMessage(
            self.tr('Pobieranie bazy z karty GameStick...')
        )

        self.card_worker.start()

    def card_database_loaded(self, result):

        try:
            db = GameDatabase(result["database"])
            games = db.get_games()

            if len(games) != result["games"]:
                raise ValueError(self.tr('Niezgodna liczba gier'))

            self.db = db
            self.games = games

            self.search_timer.stop()
            self.search.blockSignals(True)
            self.platform.blockSignals(True)

            try:
                self.search.clear()
                self.platform.setCurrentIndex(0)
            finally:
                self.search.blockSignals(False)
                self.platform.blockSignals(False)

            self.filter_games("")

            self.dashboard.update_card(
                result["card"], games
            )

            self.tabs.setCurrentWidget(self.dashboard)

            QMessageBox.information(
                self,
                self.tr('Karta GameStick'),
                self.tr('Baza została pobrana poprawnie.')
                + chr(10)
                + self.tr('Liczba gier: ') + str(len(games))
                + chr(10) + chr(10)
                + self.tr('Lokalna kopia bazy:')
                + chr(10) + str(result["database"])
            )

        except Exception as error:
            self.card_database_failed(str(error))

    def card_database_failed(self, message):

        QMessageBox.warning(
            self,
            self.tr('Odczyt karty GameStick'),
            message
        )

    def card_worker_finished(self):

        worker = self.card_worker
        self.card_worker = None

        if worker is not None:
            worker.deleteLater()

        self.card_button.setEnabled(
            sys.platform.startswith("linux")
        )

        self.open_button.setEnabled(True)
        self.edit_button.setEnabled(True)
        self.import_button.setEnabled(True)
        self.delete_button.setEnabled(True)
        self.menuBar().setEnabled(True)

        self.statusBar().showMessage(
            self.tr('Autor: Wiktor Czaja (wiki) | GPL v3')
        )

    def export_games(self):

        if self.card_worker is not None:
            return

        if self.export_worker is not None:
            return

        if self.db is None:
            QMessageBox.warning(
                self, self.tr('Uwaga'), self.tr('Otwórz bazę danych')
            )
            return

        collections = (
            Path(__file__).resolve().parents[2]
            / "workspace" / "collections"
        ).resolve()

        database = Path(self.db.path).resolve()

        if (
            database.name != "game_list.db"
            or database.parent.parent != collections
            or not (database.parent / "original_ext3.img").is_file()
        ):
            QMessageBox.warning(
                self,
                self.tr("Uwaga"),
                self.tr("Pobierz aktualną bazę z karty microSD.")
            )
            return

        dialog = ExportWarning(self)

        if not dialog.exec():
            return

        self.export_worker = ExportWorker(
            self.db.path,
            self,
            allow_dirty_repair=dialog.allow_dirty_repair.isChecked(),
            allow_unmount=dialog.allow_unmount.isChecked()
        )

        self.export_worker.progress.connect(
            self.update_export_progress
        )

        self.export_worker.completed.connect(
            self.export_completed
        )

        self.export_worker.failed.connect(
            self.export_failed
        )

        self.export_worker.finished.connect(
            self.export_finished
        )

        self.set_export_busy(True)
        self.export_progress.setValue(0)
        self.export_progress.show()

        self.export_worker.start()

    def set_export_busy(self, busy):

        for button in (
            self.open_button,
            self.card_button,
            self.edit_button,
            self.import_button,
            self.delete_button,
            self.export_button,
        ):
            button.setEnabled(not busy)

        self.menuBar().setEnabled(not busy)

        if not busy:
            self.card_button.setEnabled(
                sys.platform.startswith("linux")
            )
            self.export_button.setEnabled(
                sys.platform.startswith("linux")
            )

    def update_export_progress(self, value, message):

        self.export_progress.setValue(value)
        self.statusBar().showMessage(message)

    def export_completed(self, result):

        if result["status"] == "NO_CHANGES":
            QMessageBox.information(
                self, self.tr('Eksport'),
                self.tr('Brak zmian do wyeksportowania.')
            )
            return

        self.export_progress.setValue(100)

        message = (
            self.tr("Zapis karty microSD zakończony poprawnie.")
            + chr(10) * 2
            + self.tr("Dodane ROM: ")
            + str(result["added"])
            + chr(10)
            + self.tr("Usunięte ROM: ")
            + str(result["deleted"])
            + chr(10)
            + self.tr("Zaktualizowane listy: ")
            + str(result["lists"])
            + chr(10) * 2
            + self.tr(
                "Przed kolejną edycją pobierz aktualną bazę z karty."
            )
        )

        QMessageBox.information(
            self, self.tr("Eksport zakończony"), message
        )

    def export_failed(self, message):

        QMessageBox.critical(
            self,
            self.tr("Błąd eksportu"),
            message + chr(10) * 2
            + self.tr(
                "Jeżeli zapis został rozpoczęty, karta może "
                "zawierać niekompletne dane. "
                "Nie ponawiaj eksportu bez sprawdzenia karty."
            )
        )

    def export_finished(self):

        worker = self.export_worker
        self.export_worker = None

        if worker is not None:
            worker.deleteLater()

        self.set_export_busy(False)
        self.export_progress.hide()

        self.statusBar().showMessage(
            self.tr('Autor: Wiktor Czaja (wiki) | GPL v3')
        )

    def closeEvent(self, event):

        if (self.card_worker is not None or
                self.export_worker is not None):
            event.ignore()
            return

        self.save_window_settings()

        super().closeEvent(event)
