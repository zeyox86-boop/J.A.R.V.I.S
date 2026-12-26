"""
J.A.R.V.I.S. AI - Qt application entry
======================================
"""
from __future__ import annotations

import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from bootstrap import build_services
from config import paths
from core.logger import get_logger
from interface.main_window import MainWindow

log = get_logger("app")


def run() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("J.A.R.V.I.S. AI")
    app.setApplicationVersion("5.0")
    app.setOrganizationName("JARVIS_AI")
    icon_path = paths.get_icon_path()
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    services = build_services()
    window = MainWindow(services.settings, services.secrets, services.memory,
                        services.actions, services.system_prompt)
    if services.settings.settings.start_maximized:
        window.showMaximized()
    else:
        window.show()
    log.info("J.A.R.V.I.S. AI V5.0 started.")
    return app.exec()
