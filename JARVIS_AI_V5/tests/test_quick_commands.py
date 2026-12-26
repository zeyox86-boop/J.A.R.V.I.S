"""Commandes directes, transcription et préparation du texte lu. Aucun vrai clavier."""
import pytest
from PySide6.QtWidgets import QApplication

from pc_control import quick
from pc_control.estop import EmergencyStop
from pc_control.security import PolicyError


class FakeDesktop:
    def __init__(self):
        self.calls = []
        self.estop = EmergencyStop()

    def press(self, key):
        self.calls.append(("press", key))

    def hotkey(self, keys):
        self.calls.append(("hotkey", tuple(keys)))

    def type_text(self, text):
        self.calls.append(("type", text))


@pytest.mark.parametrize("phrase,label", [
    ("Jarvis, ouvre Chrome s'il te plaît", "Ouvrir Chrome"),
    ("tu peux lancer le bloc-notes ?", "Ouvrir bloc-notes"),
    ("ouvre YouTube", "Youtube"),
    ("Ouvre mes téléchargements", "Ouvrir le dossier téléchargements"),
    ("monte le son", "Monter le volume"),
    ("ferme Discord", "Fermer Discord"),
    ("cherche la météo à Paris sur Google", "Recherche « la météo à Paris » sur Google"),
    ("crée un dossier Vacances sur le bureau", "Créer le dossier Vacances"),
    ("écris Bonjour à tous", "Écrire « Bonjour à tous »"),
])
def test_recognised_phrases(phrase, label):
    assert quick.parse(phrase).label == label


@pytest.mark.parametrize("phrase", [
    "quelle est la capitale de l'Italie ?",
    "ouvre le Bloc-notes et écris bonjour",
    "écris-moi un poème",
    "écris un mail à Paul",
    "ouvre un nouveau fichier excel avec mes notes",
])
def test_other_phrases_are_not_direct_commands(phrase):
    assert quick.parse(phrase) is None


def test_chat_questions_are_not_pc_actions():
    assert not quick.is_action_request("écris-moi un poème")
    assert not quick.is_action_request("quelle est la capitale de l'Italie ?")
    assert quick.is_action_request("ouvre le Bloc-notes et écris bonjour")


def test_volume_presses_the_media_key():
    desk = FakeDesktop()
    ok, _ = quick.parse("baisse le volume").run(desk)
    assert ok and desk.calls == [("press", "volumedown")] * 5


def test_typing_keeps_accents_and_is_refused_in_sensitive_windows(monkeypatch):
    desk = FakeDesktop()
    monkeypatch.setattr(quick, "active_window_title", lambda: "Sans titre - Bloc-notes")
    quick.parse("écris Ça marche très bien").run(desk)
    assert desk.calls == [("type", "Ça marche très bien")]
    for title in ("Windows PowerShell", "Saisir le mot de passe", "J.A.R.V.I.S. AI V5.0"):
        monkeypatch.setattr(quick, "active_window_title", lambda title=title: title)
        with pytest.raises(PolicyError):
            quick.parse("écris bonjour").run(desk)
    assert len(desk.calls) == 1


def test_terminals_cannot_be_opened():
    with pytest.raises(PolicyError):
        quick.parse("ouvre powershell").run(FakeDesktop())


def test_close_window_needs_confirmation():
    assert quick.parse("ferme Chrome").confirm


def test_pc_command_is_refused_while_control_is_off_and_is_saved(tmp_path):
    from tests.test_pc_window import _window
    win, mem = _window(tmp_path)
    try:
        win._muted = True
        win.send_message("monte le son")
        messages = mem.get_messages(win.assistant.conversation_id)
        assert [m["role"] for m in messages] == ["user", "assistant"]
        assert "Contrôle PC" in messages[1]["content"]
    finally:
        win.close()
        mem.close()


def test_transcript_is_restored_at_next_start(tmp_path):
    from tests.test_pc_window import _window
    win, mem = _window(tmp_path)
    win._muted = True
    win.send_message("quelle heure est-il ?")
    win.close()
    mem.close()
    win, mem = _window(tmp_path)
    try:
        assert "quelle heure est-il ?" in win.chat.view.toPlainText()
    finally:
        win.close()
        mem.close()


def test_speech_text_has_no_markup_or_code():
    from voice.speech import clean_for_speech
    said = clean_for_speech("**Voici** [le site](https://a.fr)\n```python\nprint(1)\n```")
    assert "*" not in said and "print" not in said and "https" not in said and "le site" in said


def test_bubble_does_not_take_focus_and_animates():
    QApplication.instance() or QApplication([])
    from PySide6.QtCore import Qt
    from interface.bubble import BubbleWindow
    bubble = BubbleWindow()
    assert bubble.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    bubble.show_listening()
    bubble.set_level(1.0)
    for _ in range(10):
        bubble._tick()
    assert bubble.orb.amplitude() > 0.8
    bubble.dismiss()


@pytest.mark.parametrize("phrase", ["annule", "suivant", "valide", "précédent"])
def test_single_conversation_words_do_nothing_on_the_pc(phrase):
    assert quick.parse(phrase) is None


def test_media_phrases():
    for phrase in ("pause", "mets la musique suivante", "reprends la musique", "mets en pause la vidéo"):
        assert quick.parse(phrase) is not None, phrase


def test_stopped_answer_is_kept_in_the_transcript(tmp_db):
    from ai.assistant import Assistant

    class Provider:
        def stream_chat(self, _messages):
            yield "Début"
            yield " de réponse"

    assistant = Assistant(Provider(), tmp_db, "p")
    for _piece in assistant.ask_stream("bonjour"):
        break
    saved = tmp_db.get_messages(assistant.conversation_id)
    assert [m["content"] for m in saved] == ["bonjour", "Début […]"]
