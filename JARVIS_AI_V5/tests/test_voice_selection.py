"""Voice choice: a French voice is preferred, an explicit name wins, and the
interface is told which voice is used."""
from types import SimpleNamespace as V

from voice import speech
from voice.speech import pick_voice


def voice(vid, name, langs=()):
    return V(id=vid, name=name, languages=list(langs))


WINDOWS = [
    voice("HKEY\\David", "Microsoft David Desktop - English (United States)"),
    voice("HKEY\\Zira", "Microsoft Zira Desktop - English (United States)"),
    voice("HKEY\\Hortense", "Microsoft Hortense Desktop - French"),
]


def test_french_voice_chosen_automatically():
    vid, info = pick_voice(WINDOWS)
    assert vid == "HKEY\\Hortense"
    assert "Hortense" in info and "française" in info


def test_explicit_name_wins_over_french():
    vid, info = pick_voice(WINDOWS, preferred="zira")
    assert vid == "HKEY\\Zira"
    assert "Zira" in info


def test_missing_preferred_falls_back_to_french():
    vid, _ = pick_voice(WINDOWS, preferred="nonexistent")
    assert vid == "HKEY\\Hortense"


def test_no_french_voice_is_reported_honestly():
    english = [WINDOWS[0], WINDOWS[1]]
    vid, info = pick_voice(english)
    assert vid is None
    assert "Aucune voix française" in info


def test_language_tags_are_used_when_present():
    vids = [voice("a", "Voix 1"), voice("b", "Voix 2", langs=["fr_FR"])]
    assert pick_voice(vids)[0] == "b"


class _FakeEngine:
    def __init__(self):
        self.props = {}

    def getProperty(self, key):
        return WINDOWS if key == "voices" else None

    def setProperty(self, key, value):
        self.props[key] = value


def test_configure_sets_french_voice_rate_and_volume():
    tts = speech.TextToSpeech(rate=170, volume=0.8)
    engine = _FakeEngine()
    tts._configure(engine)
    assert engine.props == {"voice": "HKEY\\Hortense", "rate": 170, "volume": 0.8}
    assert "Hortense" in tts.voice_info


def test_similar_spanish_name_is_not_taken_for_french():
    vids = [voice("es", "Microsoft Paulina Desktop - Spanish (Mexico)"),
            voice("en", "Microsoft Zira Desktop - English")]
    assert pick_voice(vids)[0] is None
