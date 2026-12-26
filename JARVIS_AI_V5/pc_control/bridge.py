"""
Pont entre l'interface Qt de JARVIS AI V5 et le moteur de contrôle du PC.

* Le moteur (planner) tourne dans un QThread, jamais dans le thread graphique.
* Chaque confirmation ou question est envoyée au thread graphique par un signal ;
  le moteur attend la réponse de l'utilisateur. Si l'arrêt d'urgence est déclenché
  pendant l'attente, la confirmation est refusée.
* Rien n'est exécuté tant que l'utilisateur n'a pas activé le mode « Contrôle du PC ».
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, QThread, Signal

from core.logger import get_logger

log = get_logger("pc_bridge")

WAIT_STEP_S = 0.2


@dataclass
class PendingAnswer:
    """Réponse attendue par le moteur ; ``event`` est levé quand l'utilisateur a répondu."""
    event: threading.Event = field(default_factory=threading.Event)
    value: object = None


@dataclass(frozen=True)
class PcStatus:
    """État mesuré au moment de la vérification (aucune valeur de remplacement)."""
    platform_ok: bool
    platform_text: str
    ollama_ok: bool
    ollama_text: str
    model_ok: bool
    model_text: str
    estop_ok: bool
    estop_text: str

    @property
    def ready(self) -> bool:
        return self.platform_ok and self.ollama_ok and self.model_ok


class _RunThread(QThread):
    """Construit le moteur si besoin, puis exécute une instruction."""

    done = Signal(object)      # RunReport
    failed = Signal(str)

    def __init__(self, controller: "PcController", instruction: str) -> None:
        super().__init__(controller)
        self._controller = controller
        self._instruction = instruction

    def run(self) -> None:  # worker thread
        try:
            runtime = self._controller.ensure_runtime()
            report = runtime.agent.run(self._instruction)
            self.done.emit(report)
        except Exception as exc:  # noqa: BLE001 - reported to the user, never hidden
            log.warning("PC run failed: %s", exc)
            self.failed.emit(str(exc) or exc.__class__.__name__)


class _QuickThread(QThread):
    """Exécute une commande directe (sans IA) hors du thread graphique."""

    done = Signal(bool, str)

    def __init__(self, controller: "PcController", command, estop) -> None:
        super().__init__(controller)
        self._command = command
        self._estop = estop

    def run(self) -> None:  # worker thread
        try:
            from pc_control.desktop import Desktop
            ok, detail = self._command.run(Desktop(self._estop))
        except Exception as exc:  # noqa: BLE001 - reported to the user, never hidden
            log.warning("Quick command failed: %s", exc)
            ok, detail = False, str(exc) or exc.__class__.__name__
        self.done.emit(ok, detail)


class PcController(QObject):
    """Objet Qt créé dans le thread graphique ; il pilote le moteur."""

    confirm_requested = Signal(str, object)   # texte de l'action, PendingAnswer
    ask_requested = Signal(str, object)       # question, PendingAnswer
    notify = Signal(str)                      # message court pour la barre d'état
    finished = Signal(object)                 # RunReport
    failed = Signal(str)
    quick_finished = Signal(bool, str)
    status_changed = Signal(object)           # PcStatus ou None

    def __init__(self, settings_loader=None, parent=None) -> None:
        super().__init__(parent)
        self._runtime = None
        self._status: PcStatus | None = None
        self._thread: _RunThread | None = None
        self._settings_loader = settings_loader
        self._lock = threading.Lock()
        self._quick: _QuickThread | None = None
        self._quick_estop = None

    # ------------------------------------------------------------ state
    @property
    def status(self) -> PcStatus | None:
        return self._status

    @property
    def busy(self) -> bool:
        return any(t is not None and t.isRunning() for t in (self._thread, self._quick))

    def ensure_runtime(self):
        """Crée le moteur une seule fois (appelé depuis le thread de travail)."""
        from pc_control.app import build_runtime  # import tardif : dépendances optionnelles

        with self._lock:
            if self._runtime is None:
                settings = self._settings_loader() if self._settings_loader else None
                self._runtime = build_runtime(self._confirm, self._ask, self.notify.emit, settings)
                self._publish_status(self._runtime.status)
            return self._runtime

    def _publish_status(self, st) -> None:
        self._status = PcStatus(st.platform_ok, st.platform_text, st.ollama_ok, st.ollama_text,
                                st.model_ok, st.model_text, st.estop_ok, st.estop_text)
        self.status_changed.emit(self._status)

    # ------------------------------------------------------------ requests
    def run(self, instruction: str) -> bool:
        """Lance une instruction. Renvoie False si une exécution est déjà en cours."""
        if self.busy:
            return False
        thread = _RunThread(self, instruction)
        thread.done.connect(self.finished)
        thread.failed.connect(self.failed)
        thread.finished.connect(self._on_thread_finished)
        self._thread = thread
        thread.start()
        return True

    def run_quick(self, command) -> bool:
        """Exécute une commande directe. Renvoie False si une action est déjà en cours."""
        if self.busy:
            return False
        from pc_control.estop import EmergencyStop
        estop = self._runtime.estop if self._runtime is not None else EmergencyStop()
        estop.reset()
        self._quick_estop = estop
        thread = _QuickThread(self, command, estop)
        thread.done.connect(self.quick_finished)
        self._quick = thread
        thread.start()
        return True

    def wait_quick(self, timeout_ms: int = 4000) -> None:
        if self._quick is not None and self._quick.isRunning():
            self._quick.wait(timeout_ms)

    def _on_thread_finished(self) -> None:
        self._thread = None

    def emergency_stop(self) -> None:
        """Arrêt immédiat : interrompt l'étape en cours et refuse toute confirmation en attente."""
        if self._runtime is not None:
            self._runtime.estop.trigger("Arrêt d'urgence demandé depuis JARVIS")
        if self._quick_estop is not None:
            self._quick_estop.trigger("Arrêt d'urgence demandé depuis JARVIS")
        self.notify.emit("Arrêt d'urgence demandé.")

    def shutdown(self) -> None:
        """Libère le moteur (raccourci global et navigateur)."""
        if self._runtime is not None:
            from pc_control.app import shutdown
            shutdown(self._runtime)
            self._runtime = None
        self._status = None
        self.status_changed.emit(None)

    # ------------------------------------------------------------ callbacks used by the engine
    def _confirm(self, text: str) -> bool:
        pending = PendingAnswer()
        self.confirm_requested.emit(text, pending)
        return self._wait(pending, default=False) is True

    def _ask(self, question: str) -> str:
        pending = PendingAnswer()
        self.ask_requested.emit(question, pending)
        answer = self._wait(pending, default="")
        return answer if isinstance(answer, str) else ""

    def _wait(self, pending: PendingAnswer, default):
        """Attend la réponse ; abandonne (valeur par défaut) si l'arrêt d'urgence est déclenché."""
        while not pending.event.wait(WAIT_STEP_S):
            if self._runtime is not None and self._runtime.estop.triggered:
                return default
        return pending.value

    @staticmethod
    def answer(pending: PendingAnswer, value) -> None:
        """Appelé par l'interface (thread graphique) avec la réponse de l'utilisateur."""
        pending.value = value
        pending.event.set()
