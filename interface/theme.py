"""
J.A.R.V.I.S. AI - Stark HUD theme (colours, fonts, stylesheet)
"""
from __future__ import annotations

from PySide6.QtGui import QColor

ARC_BLUE = QColor(0, 200, 255)
ARC_BLUE_DIM = QColor(0, 120, 170)
ARC_GOLD = QColor(255, 176, 0)
ALERT_RED = QColor(255, 60, 70)
OK_GREEN = QColor(60, 255, 160)
BG_DARK = "#050b14"
PANEL_BG = "#0a1622"
TEXT = "#bfefff"
TEXT_DIM = "#5f8ca3"
BORDER = "#12405a"

FONT_FAMILY = "Consolas, 'Segoe UI', 'DejaVu Sans Mono', monospace"

STYLESHEET = f"""
QMainWindow, QWidget#root {{
    background-color: {BG_DARK};
    color: {TEXT};
    font-family: {FONT_FAMILY};
}}
QLabel {{ color: {TEXT}; }}
QLabel[role="title"] {{ color: {ARC_BLUE.name()}; font-size: 20px; font-weight: bold; letter-spacing: 2px; }}
QLabel[role="section"] {{ color: {ARC_BLUE.name()}; font-size: 13px; font-weight: bold; }}
QLabel[role="dim"] {{ color: {TEXT_DIM}; font-size: 11px; }}
QLabel[role="value"] {{ color: {ARC_BLUE.name()}; font-size: 16px; font-weight: bold; }}
QFrame[role="panel"] {{
    background-color: {PANEL_BG};
    border: 1px solid {BORDER};
    border-radius: 6px;
}}
QPushButton {{
    background-color: #0b2636;
    color: {ARC_BLUE.name()};
    border: 1px solid {ARC_BLUE_DIM.name()};
    border-radius: 4px;
    padding: 6px 14px;
}}
QPushButton:hover {{ background-color: #0f3750; border-color: {ARC_BLUE.name()}; }}
QPushButton:pressed {{ background-color: #082030; }}
QPushButton:disabled {{ color: {TEXT_DIM}; border-color: {BORDER}; }}
QPushButton[role="danger"] {{ color: {ALERT_RED.name()}; border-color: #7a2028; }}
QTextEdit, QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background-color: #071520;
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 4px;
    selection-background-color: {ARC_BLUE_DIM.name()};
}}
QListWidget {{
    background-color: #071520;
    color: {TEXT};
    border: 1px solid {BORDER};
}}
QListWidget::item:selected {{ background-color: #0f3750; color: {ARC_BLUE.name()}; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; background: {PANEL_BG}; }}
QTabBar::tab {{
    background: #071520; color: {TEXT_DIM}; padding: 8px 16px; border: 1px solid {BORDER};
}}
QTabBar::tab:selected {{ color: {ARC_BLUE.name()}; border-bottom: 2px solid {ARC_BLUE.name()}; }}
QCheckBox {{ color: {TEXT}; spacing: 6px; }}
QStatusBar {{ background: #030810; color: {TEXT_DIM}; border-top: 1px solid {BORDER}; }}
QScrollBar:vertical {{ background: #071520; width: 10px; }}
QScrollBar::handle:vertical {{ background: {ARC_BLUE_DIM.name()}; border-radius: 4px; min-height: 20px; }}
"""
