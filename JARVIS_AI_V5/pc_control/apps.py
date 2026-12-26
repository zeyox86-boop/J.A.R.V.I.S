"""
Ouverture des applications.

* Applications Windows connues : lancées directement (sans shell, liste d'arguments fixe).
* Toute autre application installée (Chrome, Discord, WhatsApp…) : recherche Windows
  (touche Windows, nom, Entrée). Cela ouvre ce que l'utilisateur voit dans son menu Démarrer.
* Dans les deux cas, l'ouverture n'est considérée comme réussie que si une fenêtre
  au nom de l'application apparaît réellement.
"""
from __future__ import annotations

import subprocess
import sys
import time

from .desktop import Desktop
from .logger import get_logger
from .security import check_app
from .vision import find_window

log = get_logger("apps")

KNOWN_EXECUTABLES = {
    "bloc-notes": "notepad.exe",
    "bloc notes": "notepad.exe",
    "notepad": "notepad.exe",
    "explorateur": "explorer.exe",
    "explorateur windows": "explorer.exe",
    "explorer": "explorer.exe",
    "calculatrice": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
}

# Words expected in the window title once the application is open.
EXPECTED_TITLES = {
    "notepad.exe": "bloc-notes",
    "explorer.exe": "",
    "calc.exe": "calculatrice",
    "mspaint.exe": "paint",
}


def open_application(desktop: Desktop, name: str, timeout_s: float = 8.0) -> tuple[bool, str]:
    """Ouvre l'application ``name``. Retourne (vérifié, détail)."""
    check_app(name)
    key = name.strip().lower()
    exe = KNOWN_EXECUTABLES.get(key)
    if exe is not None and sys.platform == "win32":
        try:
            subprocess.Popen([exe])          # liste d'arguments fixe, pas de shell
            method = f"lancement de {exe}"
        except OSError as exc:
            log.warning("Direct launch failed (%s), using Windows search", exc)
            exe = None
    else:
        exe = None

    if exe is None:
        desktop.press("win")
        time.sleep(0.8)
        desktop.type_text(name)
        time.sleep(1.5)
        desktop.press("enter")
        method = "recherche Windows"

    expected = (EXPECTED_TITLES.get(exe or "", "") or key).lower()
    if not expected:
        return False, f"« {name} » : aucun titre de fenêtre à vérifier."
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        desktop.estop.raise_if_set()
        if find_window(expected) is not None:
            return True, f"« {name} » ouvert ({method}) : fenêtre détectée."
        time.sleep(0.5)
    return False, f"« {name} » : aucune fenêtre correspondante après {timeout_s:.0f} s ({method})."
