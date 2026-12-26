"""
J.A.R.V.I.S. AI - Wake word ("Jarvis")
======================================

Listens to the microphone in short passes and transcribes each one with the
same SpeechRecognition engine as the voice command. When a pass contains the
word "Jarvis", the listener stops and emits ``detected`` with whatever was said
after the wake word (possibly empty).

Limits, stated plainly:
* Detection goes through the online Google Web Speech engine, so it needs an
  internet connection and has a delay of about one to two seconds.
* It is keyword spotting on full transcripts, not an offline wake-word engine.
"""
from __future__ import annotations

import re
import time

from PySide6.QtCore import QThread, Signal

from core.logger import get_logger
from voice import prosody as _prosody

log = get_logger("wake")

try:  # pragma: no cover - depends on installed packages
    import speech_recognition as sr  # type: ignore
except Exception:  # noqa: BLE001
    sr = None  # type: ignore

# "jervis" and "jarvi" are frequent mis-transcriptions of the same name.
_WAKE_RE = re.compile(r"\b(?:jarvis|jervis|jarvi)\b", re.IGNORECASE)


def wake_command(text: str) -> str | None:
    """
    Return the command spoken after the wake word, with its accents kept
    ("" when nothing follows), or None when the wake word is absent.
    """
    match = _WAKE_RE.search(text)
    if match is None:
        return None
    return text[match.end():].strip(" \t,.:;!?-…")


class WakeWordListener(QThread):
    """Background thread that waits for the wake word, then stops itself."""

    detected = Signal(str)   # command spoken after "Jarvis" (may be empty)
    status = Signal(str)     # human-readable state for the status bar
    failed = Signal(str)     # fatal: the listener cannot run (no mic, no lib)

    PASS_TIMEOUT_S = 4       # wait for speech at most this long per pass
    PHRASE_LIMIT_S = 4       # longest single pass recorded
    RETRY_DELAY_S = 5        # back-off after a network error

    def __init__(self, language: str = "fr-FR", parent=None) -> None:
        super().__init__(parent)
        self.language = language
        self._stop = False
        self.last_prosody = None  # Prosody of the phrase that held the wake word

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:  # executed in the worker thread
        if sr is None:
            self.failed.emit("SpeechRecognition n'est pas installé.")
            return
        recognizer = sr.Recognizer()
        try:
            with sr.Microphone() as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
                self.status.emit("Écoute du mot « Jarvis »…")
                while not self._stop:
                    try:
                        audio = recognizer.listen(source, timeout=self.PASS_TIMEOUT_S,
                                                  phrase_time_limit=self.PHRASE_LIMIT_S)
                    except sr.WaitTimeoutError:
                        continue
                    try:
                        text = recognizer.recognize_google(audio, language=self.language)
                    except sr.UnknownValueError:
                        continue
                    except sr.RequestError as exc:
                        log.warning("Wake word service error: %s", exc)
                        self.status.emit("Mot-clé indisponible (réseau) — nouvel essai…")
                        self._sleep(self.RETRY_DELAY_S)
                        continue
                    command = wake_command(text)
                    if command is None:
                        continue
                    self.last_prosody = _prosody.analyse(audio.get_raw_data(), audio.sample_rate,
                                                         audio.sample_width)
                    log.info("Wake word detected")
                    self.detected.emit(command)
                    return  # the main window restarts the listener after the turn
        except (OSError, AttributeError) as exc:
            log.warning("Microphone unavailable for wake word: %s", exc)
            self.failed.emit("Microphone indisponible pour le mot-clé (PyAudio ?).")

    def _sleep(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        while not self._stop and time.monotonic() < end:
            time.sleep(0.1)
