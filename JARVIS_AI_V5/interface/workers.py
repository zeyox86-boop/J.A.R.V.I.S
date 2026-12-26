"""
J.A.R.V.I.S. AI - Background workers
====================================

All network, database and voice work runs on QThread workers. The GUI thread
only receives signals, so the HUD never freezes.
"""
from __future__ import annotations

from PySide6.QtCore import QObject, QThread, Signal

from core.logger import get_logger

log = get_logger("workers")


class FunctionWorker(QThread):
    """Runs a callable on a worker thread and reports its result or error."""

    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *args, parent: QObject | None = None, **kwargs):
        super().__init__(parent)
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self) -> None:  # executed in the worker thread
        try:
            result = self._fn(*self._args, **self._kwargs)
        except Exception as exc:  # noqa: BLE001 - shown to the user
            log.warning("Worker error: %s", exc)
            self.failed.emit(str(exc))
            return
        self.succeeded.emit(result)


class ChatStreamWorker(QThread):
    """Streams an assistant answer chunk by chunk."""

    chunk = Signal(str)
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, assistant, text: str, parent: QObject | None = None):
        super().__init__(parent)
        self._assistant = assistant
        self._text = text
        self._stop = False

    def request_stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        collected: list[str] = []
        try:
            for piece in self._assistant.ask_stream(self._text):
                collected.append(piece)
                self.chunk.emit(piece)
                if self._stop:
                    break
            self.finished_ok.emit("".join(collected))
        except Exception as exc:  # noqa: BLE001
            log.warning("Chat stream error: %s", exc)
            self.failed.emit(str(exc))


class PollingWorker(QThread):
    """Repeatedly calls ``fn`` every ``interval_ms`` and emits the real result."""

    value = Signal(object)

    def __init__(self, fn, interval_ms: int = 1000, parent: QObject | None = None):
        super().__init__(parent)
        self._fn = fn
        self._interval = interval_ms / 1000.0
        self._running = True

    def stop(self) -> None:
        self._running = False

    def run(self) -> None:
        import time
        while self._running:
            try:
                self.value.emit(self._fn())
            except Exception as exc:  # noqa: BLE001
                log.debug("Polling error: %s", exc)
            time.sleep(self._interval)
