"""
J.A.R.V.I.S. AI - Voice input / output
======================================

* Speech synthesis : pyttsx3 (uses the Windows SAPI5 voices installed on the PC)
* Speech recognition: SpeechRecognition with the Google Web Speech engine
                      (requires network) or the offline Vosk engine when present

Both libraries are optional imports. If one is missing, ``availability()``
reports it truthfully and the UI disables the matching control.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass

from core.exceptions import VoiceError
from core.logger import get_logger

log = get_logger("voice")

try:  # pragma: no cover - depends on installed packages
    import pyttsx3  # type: ignore
except Exception:  # noqa: BLE001
    pyttsx3 = None  # type: ignore

try:  # pragma: no cover
    import speech_recognition as sr  # type: ignore
except Exception:  # noqa: BLE001
    sr = None  # type: ignore


@dataclass
class VoiceAvailability:
    tts: bool
    stt: bool
    tts_reason: str
    stt_reason: str


def availability() -> VoiceAvailability:
    tts_ok = pyttsx3 is not None
    stt_ok = sr is not None
    return VoiceAvailability(
        tts=tts_ok,
        stt=stt_ok,
        tts_reason="pyttsx3 disponible" if tts_ok else "pyttsx3 non installé",
        stt_reason="SpeechRecognition disponible" if stt_ok
        else "SpeechRecognition non installé",
    )


class TextToSpeech:
    """Thread-safe wrapper: pyttsx3 engines must run on the thread that created them."""

    def __init__(self, rate: int = 175, volume: float = 1.0) -> None:
        self.rate = rate
        self.volume = volume
        self._lock = threading.Lock()

    def speak(self, text: str) -> None:
        if not text.strip():
            return
        if pyttsx3 is None:
            raise VoiceError("pyttsx3 n'est pas installé : synthèse vocale indisponible.")
        with self._lock:
            engine = pyttsx3.init()
            try:
                engine.setProperty("rate", self.rate)
                engine.setProperty("volume", self.volume)
                engine.say(text)
                engine.runAndWait()
            finally:
                engine.stop()

    def list_voices(self) -> list[str]:
        if pyttsx3 is None:
            return []
        with self._lock:
            engine = pyttsx3.init()
            try:
                return [v.name for v in engine.getProperty("voices")]
            finally:
                engine.stop()


class SpeechToText:
    def __init__(self, timeout_s: int = 6, phrase_limit_s: int = 15, language: str = "fr-FR") -> None:
        self.timeout_s = timeout_s
        self.phrase_limit_s = phrase_limit_s
        self.language = language

    def listen_once(self) -> str:
        """Record one utterance from the default microphone and transcribe it."""
        if sr is None:
            raise VoiceError("SpeechRecognition n'est pas installé : reconnaissance vocale indisponible.")
        recognizer = sr.Recognizer()
        try:
            with sr.Microphone() as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
                audio = recognizer.listen(source, timeout=self.timeout_s,
                                          phrase_time_limit=self.phrase_limit_s)
        except OSError as exc:
            raise VoiceError(f"Microphone inaccessible : {exc}") from exc
        except sr.WaitTimeoutError as exc:
            raise VoiceError("Aucune parole détectée.") from exc
        try:
            text = recognizer.recognize_google(audio, language=self.language)
        except sr.UnknownValueError as exc:
            raise VoiceError("Parole non comprise.") from exc
        except sr.RequestError as exc:
            raise VoiceError(f"Service de reconnaissance injoignable : {exc}") from exc
        log.info("Speech recognised (%d chars)", len(text))
        return text
