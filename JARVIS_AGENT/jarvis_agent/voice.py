"""
Voix : reconnaissance française et réponses parlées, interruptibles.

* Reconnaissance : "google" (SpeechRecognition, en ligne) ou "whisper"
  (faster-whisper, local, installé par requirements-voice.txt).
* Synthèse : pyttsx3 avec une voix française installée sous Windows.
  La phrase est lue par segments : l'arrêt d'urgence coupe la parole entre deux segments.
"""
from __future__ import annotations

import importlib.util
import io
import re

from .estop import EmergencyStop
from .logger import get_logger

log = get_logger("voice")

FRENCH_VOICE_HINTS = ("hortense", "julie", "paul", "fr-fr", "fr_fr", "french", "français", "francais")

_whisper_model = None


class VoiceError(RuntimeError):
    pass


def availability() -> dict[str, tuple[bool, str]]:
    """État réel de chaque composant vocal."""
    def present(module: str) -> bool:
        try:
            return importlib.util.find_spec(module) is not None
        except (ImportError, ValueError):
            return False

    return {
        "stt_google": (present("speech_recognition"), "SpeechRecognition disponible"
                       if present("speech_recognition") else "SpeechRecognition non installé"),
        "stt_whisper": (present("faster_whisper"), "faster-whisper disponible"
                        if present("faster_whisper") else "faster-whisper non installé (requirements-voice.txt)"),
        "tts": (present("pyttsx3"), "pyttsx3 disponible" if present("pyttsx3") else "pyttsx3 non installé"),
    }


def listen(engine: str, language: str, whisper_model: str, timeout_s: float = 8.0,
           phrase_limit_s: float = 15.0) -> str:
    """Écoute une phrase et la transcrit. Lève VoiceError avec un message clair."""
    try:
        import speech_recognition as sr  # type: ignore
    except Exception as exc:  # noqa: BLE001
        raise VoiceError("SpeechRecognition non installé.") from exc
    recognizer = sr.Recognizer()
    try:
        with sr.Microphone() as source:
            recognizer.adjust_for_ambient_noise(source, duration=0.4)
            audio = recognizer.listen(source, timeout=timeout_s, phrase_time_limit=phrase_limit_s)
    except sr.WaitTimeoutError as exc:
        raise VoiceError("Aucune parole détectée.") from exc
    except (OSError, AttributeError) as exc:
        raise VoiceError(f"Microphone indisponible (PyAudio installé ?) : {exc}") from exc

    if engine == "whisper":
        return _transcribe_whisper(audio.get_wav_data(), language, whisper_model)
    try:
        return recognizer.recognize_google(audio, language=language)
    except sr.UnknownValueError as exc:
        raise VoiceError("Parole non comprise.") from exc
    except sr.RequestError as exc:
        raise VoiceError(f"Service de reconnaissance injoignable : {exc}") from exc


def _transcribe_whisper(wav_bytes: bytes, language: str, model_name: str) -> str:
    global _whisper_model
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except Exception as exc:  # noqa: BLE001
        raise VoiceError("faster-whisper non installé (requirements-voice.txt).") from exc
    if _whisper_model is None:
        log.info("Loading Whisper model %s", model_name)
        _whisper_model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments, _info = _whisper_model.transcribe(io.BytesIO(wav_bytes),
                                                language=language.split("-")[0])
    text = " ".join(seg.text.strip() for seg in segments).strip()
    if not text:
        raise VoiceError("Parole non comprise.")
    return text


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?…])\s+|\n+", text.strip())
    return [p for p in (s.strip() for s in parts) if p]


def speak(text: str, estop: EmergencyStop, voice_hint: str = "") -> str:
    """Lit le texte phrase par phrase. Retourne le nom de la voix utilisée."""
    try:
        import pyttsx3  # type: ignore
    except Exception as exc:  # noqa: BLE001
        raise VoiceError("pyttsx3 non installé : synthèse vocale indisponible.") from exc
    engine = pyttsx3.init()
    used = "voix par défaut"
    try:
        voices = engine.getProperty("voices")
        chosen = _choose_voice(voices, voice_hint)
        if chosen is not None:
            engine.setProperty("voice", chosen.id)
            used = chosen.name
        engine.setProperty("rate", 175)
        for sentence in split_sentences(text):
            if estop.triggered:
                break
            engine.say(sentence)
            engine.runAndWait()
    finally:
        engine.stop()
    return used


def _choose_voice(voices, preferred: str = ""):
    if preferred.strip():
        for v in voices:
            if preferred.strip().lower() in f"{v.name} {v.id}".lower():
                return v
    for hint in FRENCH_VOICE_HINTS:
        pattern = re.compile(r"(?<!\w)" + re.escape(hint) + r"(?!\w)")
        for v in voices:
            blob = f"{v.name} {v.id} {' '.join(str(x) for x in (getattr(v, 'languages', []) or []))}"
            if pattern.search(blob.lower()):
                return v
    return None
