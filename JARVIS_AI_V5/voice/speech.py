"""
J.A.R.V.I.S. AI - Voice input / output
======================================

* Speech synthesis : pyttsx3 (Windows SAPI5 voices installed on the PC)
* Speech recognition: SpeechRecognition with the Google Web Speech engine
  (requires network)

Both libraries are optional. ``availability()`` reports them truthfully and the
UI disables the matching controls when they are missing.

After each capture, ``SpeechToText.last_levels`` holds the real loudness profile
of the recorded audio (RMS per segment, normalised), used by the HUD waveform.
"""
from __future__ import annotations

import array
import math
import re
import threading
from dataclasses import dataclass

from core.exceptions import VoiceError
from core.logger import get_logger
from voice import prosody as _prosody

log = get_logger("voice")

try:  # pragma: no cover - depends on installed packages
    import pyttsx3  # type: ignore
except Exception:  # noqa: BLE001
    pyttsx3 = None  # type: ignore

try:  # pragma: no cover
    import speech_recognition as sr  # type: ignore
except Exception:  # noqa: BLE001
    sr = None  # type: ignore

try:  # pragma: no cover - the microphone backend needs PyAudio
    import pyaudio  # type: ignore  # noqa: F401
except Exception:  # noqa: BLE001
    pyaudio = None  # type: ignore

MIC_MISSING_MESSAGE = (
    "PyAudio n'est pas installé : le microphone est indisponible. "
    "Installez-le avec « pip install PyAudio » dans l'environnement de JARVIS."
)


@dataclass
class VoiceAvailability:
    tts: bool
    stt: bool
    tts_reason: str
    stt_reason: str


def availability() -> VoiceAvailability:
    tts_ok = pyttsx3 is not None
    stt_ok = sr is not None and pyaudio is not None
    return VoiceAvailability(
        tts=tts_ok,
        stt=stt_ok,
        tts_reason="pyttsx3 disponible" if tts_ok else "pyttsx3 non installé",
        stt_reason="SpeechRecognition et micro disponibles" if stt_ok else
        ("SpeechRecognition non installé" if sr is None else MIC_MISSING_MESSAGE),
    )


def audio_levels(raw: bytes, sample_width: int = 2, bars: int = 48) -> list[float]:
    """
    Loudness profile of little-endian PCM audio: RMS of each of ``bars`` segments,
    divided by the loudest segment so the values lie in [0, 1].
    Returns [] when there is no usable audio.
    """
    if not raw or bars <= 0:
        return []
    if sample_width == 1:
        values = [(b - 128) / 128.0 for b in raw]
    elif sample_width in (2, 4):
        typecode = {2: "h", 4: "i"}[sample_width]
        arr = array.array(typecode)
        arr.frombytes(raw[: len(raw) // sample_width * sample_width])
        scale = float(2 ** (8 * sample_width - 1))
        values = [v / scale for v in arr]
    else:
        return []
    if not values:
        return []
    chunk = max(1, len(values) // bars)
    rms: list[float] = []
    for i in range(bars):
        seg = values[i * chunk:(i + 1) * chunk]
        if not seg:
            rms.append(0.0)
            continue
        rms.append(math.sqrt(sum(v * v for v in seg) / len(seg)))
    peak = max(rms)
    if peak <= 0:
        return [0.0] * bars
    return [r / peak for r in rms]


# Windows ships these French SAPI5 voices; they are preferred when present.
FRENCH_VOICE_HINTS = ("hortense", "julie", "paul", "fr-fr", "fr_fr", "french", "français", "francais")


def pick_voice(voices: list, preferred: str = "") -> tuple[str | None, str]:
    """
    Choose the voice id to speak with, from pyttsx3 voice objects.
    Returns (voice_id or None, explanation shown to the user).
    An explicit ``preferred`` name (substring, case-insensitive) wins if installed.
    """
    entries = []
    for v in voices:
        vid = getattr(v, "id", "") or ""
        name = getattr(v, "name", "") or ""
        langs = " ".join(str(x) for x in (getattr(v, "languages", []) or []))
        entries.append((vid, name, f"{name} {vid} {langs}".lower()))
    if preferred.strip():
        for vid, name, blob in entries:
            if preferred.strip().lower() in blob:
                return vid, f"Voix : {name}"
    for hint in FRENCH_VOICE_HINTS:
        # whole words only, so "Paul" does not match "Paulina" (Spanish)
        pattern = re.compile(r"(?<!\w)" + re.escape(hint) + r"(?!\w)")
        for vid, name, blob in entries:
            if pattern.search(blob):
                return vid, f"Voix française : {name}"
    return None, "Aucune voix française installée : voix par défaut de Windows utilisée."


_CODE_RE = re.compile(r"```.*?(```|$)", re.DOTALL)
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_URL_RE = re.compile(r"https?://\S+")
_MARKUP_RE = re.compile(r"[*_`#>|~]+")


def clean_for_speech(text: str) -> str:
    """Retire le code, les liens et la mise en forme : ils ne se lisent pas à voix haute."""
    text = _CODE_RE.sub(" Le code est affiché à l'écran. ", text)
    text = _LINK_RE.sub(r"\1", text)
    text = _URL_RE.sub("un lien", text)
    text = _MARKUP_RE.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


class _LevelTap:
    """Enveloppe le flux du micro pour mesurer le niveau réel pendant la capture."""

    def __init__(self, stream, width: int, callback) -> None:
        self._stream = stream
        self._width = width
        self._callback = callback

    def read(self, size):
        data = self._stream.read(size)
        level = audio_levels_rms(data, self._width)
        self._callback(min(1.0, level * 8.0))     # la parole normale reste sous 0,12 RMS
        return data

    def __getattr__(self, name):
        return getattr(self._stream, name)


def audio_levels_rms(raw: bytes, sample_width: int = 2) -> float:
    """Niveau RMS (0 à 1) d'un bloc PCM 16 bits."""
    if sample_width != 2 or len(raw) < 2:
        return 0.0
    arr = array.array("h")
    arr.frombytes(raw[: len(raw) // 2 * 2])
    return math.sqrt(sum(v * v for v in arr) / len(arr)) / 32768.0


def _com_initialise() -> bool:
    """Initialise COM for the current thread (Windows only). Returns True if it was done."""
    try:
        import pythoncom  # type: ignore  # provided by pywin32 on Windows
    except Exception:  # noqa: BLE001 - not on Windows / pywin32 missing
        return False
    pythoncom.CoInitialize()
    return True


def _com_release() -> None:
    try:
        import pythoncom  # type: ignore
        pythoncom.CoUninitialize()
    except Exception:  # noqa: BLE001
        pass


class TextToSpeech:
    """pyttsx3 engines must be created and used on one thread: a lock serialises calls."""

    def __init__(self, rate: int = 175, volume: float = 1.0, voice_name: str = "") -> None:
        self.rate = rate
        self.volume = volume
        self.voice_name = voice_name
        self.voice_info = ""          # which voice is used, for the interface
        self._lock = threading.Lock()

    def _configure(self, engine) -> None:
        voices = engine.getProperty("voices")
        vid, info = pick_voice(list(voices), self.voice_name)
        self.voice_info = info
        if vid:
            engine.setProperty("voice", vid)
        engine.setProperty("rate", self.rate)
        engine.setProperty("volume", self.volume)

    def speak(self, text: str) -> None:
        text = clean_for_speech(text)
        if not text:
            return
        if pyttsx3 is None:
            raise VoiceError("pyttsx3 n'est pas installé : synthèse vocale indisponible.")
        with self._lock:
            # SAPI5 (Windows) needs COM initialised on the thread that speaks; the
            # speech runs on a Qt worker thread, where it is not initialised by default.
            com = _com_initialise()
            try:
                engine = pyttsx3.init()
                try:
                    self._configure(engine)
                    engine.say(text)
                    engine.runAndWait()
                finally:
                    engine.stop()
            finally:
                if com:
                    _com_release()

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
        self.last_levels: list[float] = []
        self.last_prosody: _prosody.Prosody | None = None
        self.on_level = None          # callback(0..1) appelé depuis le thread d'écoute

    def listen_once(self) -> str:
        """Record one utterance from the default microphone and transcribe it."""
        if sr is None:
            raise VoiceError("SpeechRecognition n'est pas installé : reconnaissance vocale indisponible.")
        recognizer = sr.Recognizer()
        self.last_levels = []
        if pyaudio is None:
            raise VoiceError(MIC_MISSING_MESSAGE)
        try:
            with sr.Microphone() as source:
                recognizer.adjust_for_ambient_noise(source, duration=0.5)
                if self.on_level is not None and getattr(source, "stream", None) is not None:
                    source.stream = _LevelTap(source.stream, source.SAMPLE_WIDTH, self.on_level)
                audio = recognizer.listen(source, timeout=self.timeout_s,
                                          phrase_time_limit=self.phrase_limit_s)
        except OSError as exc:
            raise VoiceError(f"Microphone inaccessible : {exc}") from exc
        except AttributeError as exc:  # SpeechRecognition raises this when PyAudio is missing
            raise VoiceError(MIC_MISSING_MESSAGE) from exc
        except sr.WaitTimeoutError as exc:
            raise VoiceError("Aucune parole détectée.") from exc
        self.last_levels = audio_levels(audio.get_raw_data(), audio.sample_width)
        self.last_prosody = _prosody.analyse(audio.get_raw_data(), audio.sample_rate, audio.sample_width)
        try:
            text = recognizer.recognize_google(audio, language=self.language)
        except sr.UnknownValueError as exc:
            raise VoiceError("Parole non comprise.") from exc
        except sr.RequestError as exc:
            raise VoiceError(f"Service de reconnaissance injoignable : {exc}") from exc
        log.info("Speech recognised (%d chars)", len(text))
        return text
