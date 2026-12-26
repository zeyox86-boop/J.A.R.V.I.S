"""Voice output defaults and error reporting (no audio device needed)."""
import pytest

from config.settings import AppSettings
from core.exceptions import VoiceError
from voice import speech


def test_voice_output_is_on_by_default():
    assert AppSettings().voice_enabled is True
    assert AppSettings().muted is False


def test_availability_reports_missing_pyaudio(monkeypatch):
    monkeypatch.setattr(speech, "pyaudio", None)
    av = speech.availability()
    assert av.stt is False
    assert "PyAudio" in av.stt_reason


def test_listen_without_pyaudio_gives_install_hint(monkeypatch):
    monkeypatch.setattr(speech, "pyaudio", None)
    with pytest.raises(VoiceError) as info:
        speech.SpeechToText().listen_once()
    assert "PyAudio" in str(info.value)


def test_speak_without_engine_raises_clear_error(monkeypatch):
    monkeypatch.setattr(speech, "pyttsx3", None)
    with pytest.raises(VoiceError):
        speech.TextToSpeech().speak("bonjour")


def test_speak_ignores_empty_text(monkeypatch):
    monkeypatch.setattr(speech, "pyttsx3", None)
    speech.TextToSpeech().speak("   ")  # must not raise
