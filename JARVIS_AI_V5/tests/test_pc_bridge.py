"""Pont Qt <-> moteur : confirmations, arrêt d'urgence, statut. Pas de vrai clavier ni souris."""
import threading
import time

from pc_control.estop import EmergencyStop
from pc_control.bridge import PcController


class _Runtime:
    def __init__(self):
        self.estop = EmergencyStop()


def _controller_with_runtime():
    c = PcController()
    c._runtime = _Runtime()
    return c


def test_confirmation_waits_for_user_yes():
    c = _controller_with_runtime()

    def answer_later(text, pending):
        threading.Timer(0.3, PcController.answer, args=(pending, True)).start()

    c.confirm_requested.connect(answer_later)
    started = time.monotonic()
    assert c._confirm("Envoyer le message à Alice") is True
    assert time.monotonic() - started >= 0.25


def test_confirmation_refused_when_user_says_no():
    c = _controller_with_runtime()
    c.confirm_requested.connect(lambda t, p: threading.Timer(0.1, PcController.answer, args=(p, False)).start())
    assert c._confirm("Supprimer le fichier") is False


def test_emergency_stop_cancels_pending_confirmation():
    c = _controller_with_runtime()
    # The user never answers; the emergency stop must release the engine with a refusal.
    c.confirm_requested.connect(lambda t, p: threading.Timer(0.3, c.emergency_stop).start())
    started = time.monotonic()
    assert c._confirm("Fermer la fenêtre") is False
    assert c._runtime.estop.triggered
    assert time.monotonic() - started < 3


def test_question_returns_user_text_or_empty():
    c = _controller_with_runtime()
    c.ask_requested.connect(lambda q, p: threading.Timer(0.1, PcController.answer, args=(p, "Alice")).start())
    assert c._ask("Quel contact ?") == "Alice"


def test_question_without_answer_after_stop_is_empty():
    c = _controller_with_runtime()
    c.ask_requested.connect(lambda q, p: threading.Timer(0.2, c.emergency_stop).start())
    assert c._ask("Quel contact ?") == ""


def test_emergency_stop_without_runtime_is_safe():
    c = PcController()
    c.emergency_stop()  # no engine yet: must not raise
    assert c.status is None
