# SPDX-License-Identifier: GPL-3.0-or-later
# Autor: Wiktor Czaja (wiki)

from app.core.paths import SETTINGS_NAME


DARK_THEME = """
QWidget {
    background-color: #111827;
    color: #e5e7eb;
    font-size: 13px;
}

QMainWindow {
    background-color: #111827;
}

QMenuBar, QMenu {
    background-color: #1f2937;
    color: #e5e7eb;
}

QMenuBar::item:selected, QMenu::item:selected {
    background-color: #2563eb;
}

QMenu::item {
    padding: 8px 24px;
}

QPushButton {
    background-color: #2563eb;
    color: #ffffff;
    border: 1px solid #3b82f6;
    border-radius: 6px;
    padding: 8px 12px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #3b82f6;
}

QPushButton:pressed {
    background-color: #1d4ed8;
}

QPushButton:disabled {
    background-color: #273244;
    color: #8491a5;
    border-color: #374151;
}

QLineEdit, QComboBox, QSpinBox, QTextEdit {
    background-color: #1f2937;
    color: #f3f4f6;
    border: 1px solid #4b5563;
    border-radius: 6px;
    padding: 7px;
    selection-background-color: #2563eb;
}

QLineEdit:focus, QComboBox:focus {
    border: 1px solid #60a5fa;
}

QComboBox QAbstractItemView {
    background-color: #1f2937;
    color: #e5e7eb;
    selection-background-color: #2563eb;
}

QTabWidget::pane {
    border: 1px solid #374151;
    border-radius: 6px;
}

QTabBar::tab {
    background-color: #1f2937;
    color: #9ca3af;
    padding: 10px 20px;
    border: 1px solid #374151;
}

QTabBar::tab:selected {
    background-color: #2563eb;
    color: #ffffff;
}

QTabBar::tab:hover:!selected {
    background-color: #374151;
}

QTableView, QTableWidget, QListWidget {
    background-color: #111827;
    alternate-background-color: #1f2937;
    color: #e5e7eb;
    gridline-color: #374151;
    border: 1px solid #374151;
    border-radius: 6px;
    selection-background-color: #2563eb;
    selection-color: #ffffff;
}

QHeaderView::section {
    background-color: #374151;
    color: #f3f4f6;
    padding: 8px;
    border: 0px;
    border-right: 1px solid #4b5563;
    font-weight: bold;
}

QGroupBox {
    background-color: #1f2937;
    border: 1px solid #374151;
    border-radius: 8px;
    margin-top: 16px;
    padding: 12px;
    font-weight: bold;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 6px;
    color: #93c5fd;
}

QScrollBar:vertical {
    background-color: #111827;
    width: 12px;
    margin: 0px;
}

QScrollBar:horizontal {
    background-color: #111827;
    height: 12px;
    margin: 0px;
}

QScrollBar::handle {
    background-color: #4b5563;
    border-radius: 5px;
    min-height: 24px;
    min-width: 24px;
}

QScrollBar::handle:hover {
    background-color: #6b7280;
}

QScrollBar::add-line, QScrollBar::sub-line {
    width: 0px;
    height: 0px;
}

QStatusBar {
    background-color: #1f2937;
    color: #9ca3af;
}

QProgressBar {
    background-color: #1f2937;
    border: 1px solid #374151;
    border-radius: 6px;
    text-align: center;
    min-height: 20px;
}

QProgressBar::chunk {
    background-color: #2563eb;
    border-radius: 5px;
}

QToolTip {
    background-color: #374151;
    color: #ffffff;
    border: 1px solid #60a5fa;
    padding: 5px;
}
"""


def apply_theme(app):

    app.setStyle("Fusion")
    app.setStyleSheet(DARK_THEME)


DARK_THEME += """
QLabel {
    background-color: transparent;
}

QPushButton[role="success"] {
    background-color: #15803d;
    border-color: #22c55e;
}

QPushButton[role="success"]:hover {
    background-color: #16a34a;
}

QPushButton[role="danger"] {
    background-color: #b91c1c;
    border-color: #ef4444;
}

QPushButton[role="danger"]:hover {
    background-color: #dc2626;
}

QPushButton[role="secondary"] {
    background-color: #374151;
    border-color: #4b5563;
}

QPushButton[role="secondary"]:hover {
    background-color: #4b5563;
}

QPushButton[role="success"]:disabled,
QPushButton[role="danger"]:disabled,
QPushButton[role="secondary"]:disabled {
    background-color: #273244;
    color: #8491a5;
    border-color: #374151;
}

QStatusBar QLabel {
    color: #cbd5e1;
}
"""


LIGHT_THEME = DARK_THEME

for dark, light in (
    ("#111827", "#f1f5f9"),
    ("#1f2937", "#ffffff"),
    ("#e5e7eb", "#1e293b"),
    ("#f3f4f6", "#0f172a"),
    ("#374151", "#cbd5e1"),
    ("#4b5563", "#94a3b8"),
    ("#9ca3af", "#475569"),
    ("#93c5fd", "#1d4ed8"),
    ("#273244", "#e2e8f0"),
    ("#8491a5", "#64748b")
):
    LIGHT_THEME = LIGHT_THEME.replace(dark, light)

LIGHT_THEME += """
QPushButton[role="secondary"] {
    background-color: #475569;
    color: #ffffff;
}

QPushButton[role="secondary"]:hover {
    background-color: #64748b;
}

QStatusBar QLabel {
    color: #475569;
}

QToolTip {
    background-color: #334155;
    color: #ffffff;
}
"""


def apply_theme(app, mode=None):

    from PySide6.QtCore import QSettings

    settings = QSettings(
        "Wiki",
        SETTINGS_NAME
    )

    if mode is None:
        mode = settings.value("theme", "dark")

    if mode not in ("dark", "light"):
        mode = "dark"

    app.setStyle("Fusion")

    app.setStyleSheet(
        DARK_THEME if mode == "dark"
        else LIGHT_THEME
    )

    settings.setValue("theme", mode)


DARK_THEME += """
QProgressBar[role="platform"] {
    background-color: #374151;
    border: 1px solid #4b5563;
    border-radius: 4px;
    min-height: 16px;
}

QProgressBar[role="platform"]::chunk {
    background-color: #2099ce;
    border-radius: 3px;
}
"""

LIGHT_THEME += """
QProgressBar[role="platform"] {
    background-color: #e2e8f0;
    border: 1px solid #cbd5e1;
    border-radius: 4px;
    min-height: 16px;
}

QProgressBar[role="platform"]::chunk {
    background-color: #0284c7;
    border-radius: 3px;
}
"""
