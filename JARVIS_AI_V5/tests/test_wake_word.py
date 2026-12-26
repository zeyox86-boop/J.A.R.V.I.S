"""Wake word parsing and the floating bubble (offscreen Qt, no microphone)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from voice.wake_word import wake_command  # noqa: E402


@pytest.mark.parametrize("text, expected", [
    ("Jarvis", ""),
    ("jarvis, quelle heure est-il ?", "quelle heure est-il"),
    ("Dis Jarvis ouvre la calculatrice", "ouvre la calculatrice"),
    ("JERVIS météo à Paris", "météo à Paris"),
    ("Bonjour tout le monde", None),
    ("jarvisien", None),          # whole word only
])
def test_wake_command(text, expected):
    assert wake_command(text) == expected


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_bubble_shows_and_dismisses(qapp):
    from interface.bubble import BubbleWindow
    bubble = BubbleWindow()
    assert not bubble._pixmap.isNull(), "bubble artwork must load from assets/icons/bubble.png"
    bubble.show_listening("Je vous écoute…")
    qapp.processEvents()
    assert bubble.isVisible()
    bubble.dismiss()
    assert not bubble.isVisible()
    bubble.close()


def test_bubble_click_dismisses(qapp):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from interface.bubble import BubbleWindow
    bubble = BubbleWindow()
    bubble.show_listening()
    qapp.processEvents()
    QTest.mouseClick(bubble, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
    assert not bubble.isVisible()
    bubble.close()
