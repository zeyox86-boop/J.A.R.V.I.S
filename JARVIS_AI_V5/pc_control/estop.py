"""
Arrêt d'urgence.

* Un drapeau partagé est vérifié avant CHAQUE action souris/clavier et entre les étapes.
* Un raccourci clavier global (par défaut Ctrl+Alt+X) déclenche l'arrêt même si
  la fenêtre de l'agent n'a pas le focus (nécessite pynput).
* pyautogui.FAILSAFE : placer la souris dans un coin de l'écran arrête aussi l'agent.
"""
from __future__ import annotations

import threading

from .logger import get_logger

log = get_logger("estop")


class EmergencyStopped(RuntimeError):
    """Levée dès que l'arrêt d'urgence est déclenché."""


class EmergencyStop:
    def __init__(self) -> None:
        self._event = threading.Event()
        self._listener = None
        self.reason = ""

    @property
    def triggered(self) -> bool:
        return self._event.is_set()

    def trigger(self, reason: str = "Arrêt demandé par l'utilisateur") -> None:
        if not self._event.is_set():
            log.warning("Emergency stop: %s", reason)
        self.reason = reason
        self._event.set()

    def reset(self) -> None:
        self._event.clear()
        self.reason = ""

    def raise_if_set(self) -> None:
        if self._event.is_set():
            raise EmergencyStopped(self.reason or "Arrêt d'urgence")

    def start_hotkey(self, hotkey: str) -> tuple[bool, str]:
        """Enregistre le raccourci global. Retourne (succès, message)."""
        try:
            from pynput import keyboard  # type: ignore
        except Exception as exc:  # noqa: BLE001 - pynput needs a desktop session
            return False, f"Raccourci d'arrêt global indisponible ({exc.__class__.__name__})."
        try:
            self._listener = keyboard.GlobalHotKeys({hotkey: self.trigger})
            self._listener.daemon = True
            self._listener.start()
        except Exception as exc:  # noqa: BLE001
            return False, f"Raccourci d'arrêt non enregistré : {exc}"
        return True, f"Arrêt d'urgence : {hotkey}"

    def stop_hotkey(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:  # noqa: BLE001
                pass
            self._listener = None
