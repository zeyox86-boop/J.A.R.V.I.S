"""
J.A.R.V.I.S. AI V5.0 - Stark Industries Edition
Entry point: ``python main.py``  (also the PyInstaller entry script)
"""
from __future__ import annotations

import sys
import traceback

from core.logger import get_logger

log = get_logger("main")


def main() -> int:
    try:
        from app import run
        return run()
    except Exception:  # noqa: BLE001 - last-resort crash logging
        log.critical("Fatal error:\n%s", traceback.format_exc())
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox
            app = QApplication.instance() or QApplication(sys.argv)
            QMessageBox.critical(None, "J.A.R.V.I.S. AI",
                                 "Une erreur fatale est survenue. Consultez le journal.")
            del app
        except Exception:  # noqa: BLE001
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
