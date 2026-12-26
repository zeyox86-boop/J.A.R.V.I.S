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
QLabel#title {{ color: {ARC_BLUE.name()}; font-size: 30px; font-weight: bold; letter-spacing: 6px; }}
QLabel#state {{ color: {ARC_BLUE.name()}; font-size: 18px; font-weight: bold; letter-spacing: 3px; }}
QLabel#panelTitle {{ color: {ARC_BLUE.name()}; font-size: 11px; font-weight: bold; letter-spacing: 1px; }}
QFrame#panel {{
    background-color: rgba(16, 40, 60, 175);
    border: 1px solid rgba(110, 200, 235, 90);
    border-radius: 8px;
}}
QLabel#brand {{ color: #dff8ff; font-size: 30px; font-weight: bold; letter-spacing: 8px; }}
QLabel#chip {{
    background-color: #071520;
    border: 1px solid {BORDER};
    border-radius: 10px;
    padding: 3px 10px;
    color: {TEXT};
    font-size: 11px;
}}
QLabel#chip[tone="ok"] {{ color: {OK_GREEN.name()}; border-color: #1d6b4a; }}
QLabel#chip[tone="warn"] {{ color: {ARC_GOLD.name()}; border-color: #7a5a10; }}
QLabel#chip[tone="off"] {{ color: {ALERT_RED.name()}; border-color: #7a2028; }}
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
QPushButton:checked {{ background-color: #0f3750; border-color: {ARC_BLUE.name()}; }}
QPushButton#mic {{
    border-radius: 45px;
    min-width: 90px; max-width: 90px;
    min-height: 90px; max-height: 90px;
    font-size: 16px; font-weight: bold;
    border: 2px solid {ARC_BLUE.name()};
    background-color: #0b2636;
}}
QPushButton#mic:checked {{ border-color: {OK_GREEN.name()}; color: {OK_GREEN.name()}; }}
QTextEdit, QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background-color: #071520;
    color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 4px;
    selection-background-color: {ARC_BLUE_DIM.name()};
}}
QListWidget, QTableWidget {{
    background-color: #071520;
    color: {TEXT};
    border: 1px solid {BORDER};
    gridline-color: {BORDER};
}}
QHeaderView::section {{ background-color: #0a1622; color: {ARC_BLUE.name()}; border: 1px solid {BORDER}; padding: 4px; }}
QListWidget::item:selected, QTableWidget::item:selected {{ background-color: #0f3750; color: {ARC_BLUE.name()}; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; background: {PANEL_BG}; }}
QGroupBox {{ border: 1px solid {BORDER}; border-radius: 6px; margin-top: 14px; padding-top: 8px; color: {ARC_BLUE.name()}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
QCheckBox {{ color: {TEXT}; spacing: 6px; }}
QStatusBar {{ background: #030810; color: {TEXT_DIM}; border-top: 1px solid {BORDER}; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: #071520; width: 10px; }}
QFrame#panel QTextEdit, QFrame#panel QLineEdit, QFrame#panel QListWidget {{
    background-color: rgba(4, 16, 28, 160);
}}
QPushButton#nav {{ padding: 3px 9px; font-size: 10px; }}
QPushButton#small {{ padding: 5px 8px; font-size: 11px; }}
QScrollBar::handle:vertical {{ background: {ARC_BLUE_DIM.name()}; border-radius: 4px; min-height: 20px; }}
"""
