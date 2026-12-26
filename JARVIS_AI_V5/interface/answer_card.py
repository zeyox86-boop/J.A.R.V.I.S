"""
J.A.R.V.I.S. AI - Answer card shown next to the bubble for voice exchanges.

It displays the question that was spoken and the answer JARVIS reads aloud,
so the text stays readable while the voice is playing. It stays visible until
the user clicks it or a new voice question replaces it.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from interface.bubble import BUBBLE_PX

CARD_WIDTH = 360
GAP = 12


class AnswerCard(QWidget):
    def __init__(self, bubble: QWidget) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self._bubble = bubble
        self._question = ""
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedWidth(CARD_WIDTH)
        self.setToolTip("Cliquez pour fermer")

        self._label = QLabel(self)
        self._label.setWordWrap(True)
        self._label.setTextFormat(Qt.TextFormat.PlainText)
        self._label.setStyleSheet(
            "QLabel { background-color: rgba(5, 14, 24, 225); color: #d8f7ff;"
            " border: 1px solid #2fd6ff; border-radius: 10px; padding: 12px;"
            " font-size: 11pt; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._label)
        self.hide()

    # ------------------------------------------------------------ public API
    def show_exchange(self, question: str, answer: str = "") -> None:
        """Show the spoken question; ``answer`` is added when it is known."""
        self._question = question
        self._render(answer)

    def set_answer(self, answer: str) -> None:
        """Keep the question already shown and append the answer."""
        self._render(answer)

    def _render(self, answer: str) -> None:
        parts = []
        if self._question:
            parts.append(f"Vous : {self._question}")
        if answer:
            parts.append(f"JARVIS : {answer}")
        self._label.setText("\n\n".join(parts))
        self._fit()
        self._position()
        self.show()
        self.raise_()

    def clear(self) -> None:
        self.hide()

    # ------------------------------------------------------------ internals
    def _fit(self) -> None:
        self._label.setFixedWidth(CARD_WIDTH)
        self._label.adjustSize()
        self.setFixedHeight(self._label.height())

    def _position(self) -> None:
        """Place the card above the bubble, right-aligned with it, kept on screen."""
        screen = QApplication.primaryScreen()
        geo = screen.availableGeometry() if screen else None
        x = self._bubble.x() + BUBBLE_PX - CARD_WIDTH
        y = self._bubble.y() - self.height() - GAP
        if geo is not None:
            x = max(geo.left() + 8, min(x, geo.right() - CARD_WIDTH - 8))
            if y < geo.top() + 8:  # no room above: place it below the bubble instead
                y = min(self._bubble.y() + self._bubble.height() + GAP, geo.bottom() - self.height() - 8)
        self.move(x, y)

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        self.hide()
        event.accept()
