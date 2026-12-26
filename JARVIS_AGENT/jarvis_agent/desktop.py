"""
Contrôle de la souris, du clavier et des fenêtres.

Chaque méthode :
1. vérifie l'arrêt d'urgence avant d'agir ;
2. effectue l'action réelle (pyautogui / API Windows) ;
3. laisse le planificateur vérifier le résultat (écran modifié, fenêtre présente…).
"""
from __future__ import annotations

import sys
import time

from .estop import EmergencyStop
from .logger import get_logger
from .vision import PlatformError, find_window

log = get_logger("desktop")

_WM_CLOSE = 0x0010
_SW_RESTORE = 9


class Desktop:
    def __init__(self, estop: EmergencyStop, pause_s: float = 0.15) -> None:
        self.estop = estop
        self.pause_s = pause_s
        self._pag = None

    # ------------------------------------------------------------ internals
    def _gui(self):
        """Importe pyautogui à la demande (il exige une session graphique)."""
        if self._pag is None:
            try:
                import pyautogui  # type: ignore
            except Exception as exc:  # noqa: BLE001
                raise PlatformError(f"pyautogui indisponible : {exc}") from exc
            pyautogui.FAILSAFE = True   # souris dans un coin = arrêt
            pyautogui.PAUSE = 0.05
            self._pag = pyautogui
        return self._pag

    def _before_input(self) -> None:
        self.estop.raise_if_set()

    # ------------------------------------------------------------ souris
    def click(self, x: int, y: int, button: str = "left", double: bool = False) -> None:
        self._before_input()
        pag = self._gui()
        width, height = pag.size()
        if not (0 <= x < width and 0 <= y < height):
            raise ValueError(f"Coordonnées ({x}, {y}) hors de l'écran {width}x{height}.")
        pag.click(x=x, y=y, button=button, clicks=2 if double else 1, interval=0.12)
        log.info("click %s,%s %s double=%s", x, y, button, double)
        time.sleep(self.pause_s)

    # ------------------------------------------------------------ clavier
    def type_text(self, text: str) -> None:
        """
        Écrit du texte, accents compris, via le presse-papiers (Ctrl+V).
        Repli sans presse-papiers : saisie caractère par caractère, uniquement pour l'ASCII.
        """
        self._before_input()
        pag = self._gui()
        try:
            import pyperclip  # type: ignore
            pyperclip.copy(text)
            pag.hotkey("ctrl", "v")
        except Exception as exc:  # noqa: BLE001 - no clipboard mechanism on this system
            if not text.isascii():
                raise PlatformError(f"Presse-papiers indisponible, texte accentué non saisissable ({exc}).")
            log.warning("Clipboard unavailable, typing ASCII directly: %s", exc)
            pag.write(text, interval=0.02)
        time.sleep(self.pause_s)

    def press(self, key: str) -> None:
        self._before_input()
        self._gui().press(key)
        time.sleep(self.pause_s)

    def hotkey(self, keys: list[str]) -> None:
        self._before_input()
        self._gui().hotkey(*keys)
        time.sleep(self.pause_s)

    # ------------------------------------------------------------ fenêtres
    def focus_window(self, title: str) -> bool:
        """Met au premier plan la première fenêtre dont le titre contient ``title``."""
        self._before_input()
        if sys.platform != "win32":
            raise PlatformError("Gestion des fenêtres disponible uniquement sous Windows.")
        import ctypes
        win = find_window(title)
        if win is None:
            return False
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.ShowWindow(win.hwnd, _SW_RESTORE)
        user32.SetForegroundWindow(win.hwnd)
        time.sleep(self.pause_s + 0.3)
        return True

    def close_window(self, title: str) -> bool:
        """Demande proprement la fermeture (WM_CLOSE) : Windows peut encore demander de sauver."""
        self._before_input()
        if sys.platform != "win32":
            raise PlatformError("Gestion des fenêtres disponible uniquement sous Windows.")
        import ctypes
        win = find_window(title)
        if win is None:
            return False
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.PostMessageW(win.hwnd, _WM_CLOSE, 0, 0)
        time.sleep(self.pause_s + 0.3)
        return True
