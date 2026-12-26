from types import SimpleNamespace as V

from jarvis_agent.voice import _choose_voice, availability, split_sentences


def test_split_sentences_keeps_content():
    parts = split_sentences("Bonjour. Le dossier est créé ! Voulez-vous la suite ?\nMerci")
    assert parts == ["Bonjour.", "Le dossier est créé !", "Voulez-vous la suite ?", "Merci"]


def test_french_voice_preferred_and_whole_word():
    voices = [V(id="1", name="Microsoft Paulina - Spanish", languages=[]),
              V(id="2", name="Microsoft Hortense - French", languages=[])]
    assert _choose_voice(voices).id == "2"


def test_explicit_voice_name():
    voices = [V(id="1", name="Microsoft Hortense", languages=[]),
              V(id="2", name="Microsoft Zira", languages=[])]
    assert _choose_voice(voices, "zira").id == "2"


def test_no_french_voice_returns_none():
    assert _choose_voice([V(id="1", name="Microsoft David", languages=[])]) is None


def test_availability_reports_each_component():
    report = availability()
    assert set(report) == {"stt_google", "stt_whisper", "tts"}
    for ok, text in report.values():
        assert isinstance(ok, bool) and text
