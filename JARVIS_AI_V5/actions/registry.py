"""
J.A.R.V.I.S. AI - Command / action manager
==========================================

Only a fixed catalogue of safe, named actions can run. The AI (or the user)
selects an action by name and supplies parameters; nothing is ever passed to
a shell, and no AI-generated code is executed.

Sensitive actions (launching programs, deleting files) require an explicit
confirmation flag supplied by the UI after the user accepted a prompt.
"""
from __future__ import annotations

import os
import subprocess
import sys
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

from config import paths
from core.logger import get_logger
from core.system_monitor import SystemMonitor, format_value

log = get_logger("actions")

# Only these executables may be launched, by name. Windows built-ins.
ALLOWED_PROGRAMS: dict[str, str] = {
    "bloc-notes": "notepad.exe",
    "notepad": "notepad.exe",
    "calculatrice": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "explorateur": "explorer.exe",
    "gestionnaire des taches": "taskmgr.exe",
}

ALLOWED_URL_SCHEMES = ("https", "http")


@dataclass
class ActionResult:
    ok: bool
    message: str
    data: dict | None = None


@dataclass
class ActionSpec:
    name: str
    description: str
    handler: Callable[..., ActionResult]
    sensitive: bool = False


class ActionManager:
    def __init__(self, memory=None) -> None:
        self.memory = memory
        self.monitor = SystemMonitor()
        self._actions: dict[str, ActionSpec] = {}
        self._register_defaults()

    # ------------------------------------------------------------------
    def _register(self, spec: ActionSpec) -> None:
        self._actions[spec.name] = spec

    def _register_defaults(self) -> None:
        self._register(ActionSpec("heure", "Donne l'heure locale", self._time))
        self._register(ActionSpec("date", "Donne la date du jour", self._date))
        self._register(ActionSpec("etat_systeme", "Affiche CPU, RAM, disque (valeurs réelles)",
                                  self._system_status))
        self._register(ActionSpec("ouvrir_url", "Ouvre une adresse http(s) dans le navigateur",
                                  self._open_url, sensitive=True))
        self._register(ActionSpec("lancer_programme",
                                  "Lance un programme de la liste blanche",
                                  self._launch_program, sensitive=True))
        self._register(ActionSpec("creer_note", "Crée une note texte dans les exports",
                                  self._create_note))

    def available(self) -> list[dict]:
        return [{"name": s.name, "description": s.description, "sensitive": s.sensitive}
                for s in self._actions.values()]

    def is_sensitive(self, name: str) -> bool:
        spec = self._actions.get(name)
        return bool(spec and spec.sensitive)

    def run(self, name: str, params: dict | None = None, confirmed: bool = False) -> ActionResult:
        params = params or {}
        spec = self._actions.get(name)
        if spec is None:
            return ActionResult(False, f"Action inconnue : {name}")
        if spec.sensitive and not confirmed:
            return ActionResult(False, f"L'action « {name} » nécessite une confirmation explicite.")
        try:
            result = spec.handler(**params)
        except TypeError as exc:
            result = ActionResult(False, f"Paramètres invalides pour {name} : {exc}")
        except Exception as exc:  # noqa: BLE001 - reported to the user, logged
            log.exception("Action %s failed", name)
            result = ActionResult(False, f"Échec de l'action {name} : {exc}")
        if self.memory is not None:
            try:
                self.memory.log_action(name, repr(sorted(params.keys())), result.ok, result.message)
            except Exception as exc:  # noqa: BLE001
                log.warning("Could not write action log: %s", exc)
        return result

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------
    @staticmethod
    def _time() -> ActionResult:
        now = datetime.now().strftime("%H:%M")
        return ActionResult(True, f"Il est {now}.", {"time": now})

    @staticmethod
    def _date() -> ActionResult:
        now = datetime.now()
        text = now.strftime("%A %d %B %Y")
        return ActionResult(True, f"Nous sommes le {text}.", {"date": now.date().isoformat()})

    def _system_status(self) -> ActionResult:
        snap = self.monitor.snapshot()
        msg = (f"CPU {format_value(snap.cpu_percent)} · "
               f"RAM {format_value(snap.ram_percent)} · "
               f"Disque {format_value(snap.disk_percent)} utilisé")
        return ActionResult(True, msg, {
            "cpu_percent": snap.cpu_percent, "ram_percent": snap.ram_percent,
            "disk_percent": snap.disk_percent})

    @staticmethod
    def _open_url(url: str) -> ActionResult:
        parsed = urlparse(url or "")
        if parsed.scheme not in ALLOWED_URL_SCHEMES or not parsed.netloc:
            return ActionResult(False, "Seules les adresses http(s) valides sont autorisées.")
        opened = webbrowser.open(url, new=2)
        return ActionResult(bool(opened), "Adresse ouverte dans le navigateur."
                            if opened else "Aucun navigateur n'a pu être lancé.")

    @staticmethod
    def _launch_program(program: str) -> ActionResult:
        key = (program or "").strip().lower()
        exe = ALLOWED_PROGRAMS.get(key)
        if exe is None:
            return ActionResult(False, f"Programme non autorisé : {program}")
        if not sys.platform.startswith("win"):
            return ActionResult(False, "Le lancement de programmes est disponible sous Windows uniquement.")
        # Argument list, no shell=True: the executable name is fixed by the allow-list.
        subprocess.Popen([exe], close_fds=True)  # noqa: S603
        return ActionResult(True, f"{exe} lancé.")

    @staticmethod
    def _create_note(title: str, content: str) -> ActionResult:
        safe = "".join(c for c in title if c.isalnum() or c in " _-").strip()[:60] or "note"
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target: Path = paths.get_exports_dir() / f"{stamp}_{safe}.txt"
        target.write_text(content, encoding="utf-8")
        return ActionResult(True, f"Note enregistrée : {target.name}", {"path": str(target)})


def open_logs_folder() -> None:
    """Open the logs folder in the file explorer (Windows) - used by the UI."""
    folder = str(paths.get_logs_dir())
    if sys.platform.startswith("win"):
        os.startfile(folder)  # type: ignore[attr-defined]  # noqa: S606
    else:
        webbrowser.open(Path(folder).as_uri())
