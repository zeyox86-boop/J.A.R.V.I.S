"""Carte de réponse à côté de la bulle : question, réponse, texte long, fermeture au clic."""
from PySide6.QtWidgets import QApplication

from interface.answer_card import AnswerCard
from interface.bubble import BubbleWindow


def _card():
    QApplication.instance() or QApplication([])
    bubble = BubbleWindow()
    return AnswerCard(bubble), bubble


def test_question_then_answer_are_both_visible():
    card, bubble = _card()
    card.show_exchange("Quelle heure est-il ?")
    assert "Quelle heure est-il ?" in card._label.text()
    assert "JARVIS" not in card._label.text()
    card.set_answer("Il est 20 heures 15.")
    text = card._label.text()
    assert "Vous : Quelle heure est-il ?" in text and "JARVIS : Il est 20 heures 15." in text
    card.close(); bubble.close()


def test_long_answer_wraps_and_grows_the_card():
    card, bubble = _card()
    card.show_exchange("Explique-moi le contrôle du PC.")
    short_height = card.height()
    card.set_answer("Le contrôle du PC permet à JARVIS d'agir sur l'écran, la souris et le clavier. " * 6)
    assert card.height() > short_height + 40
    assert card.width() == 360
    card.close(); bubble.close()


def test_click_closes_the_card():
    card, bubble = _card()
    card.show_exchange("Bonjour", "Bonjour, Monsieur.")
    card.show()
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    ev = QMouseEvent(QMouseEvent.Type.MouseButtonPress, QPointF(10, 10), QPointF(10, 10),
                     Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    card.mousePressEvent(ev)
    assert not card.isVisible()
    card.close(); bubble.close()
