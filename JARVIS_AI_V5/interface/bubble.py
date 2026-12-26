"""
J.A.R.V.I.S. AI - Bulle flottante
=================================

Petite orbe animée, sans cadre et toujours au premier plan, affichée quand on
appelle « Jarvis ». Elle s'anime avec la voix de l'utilisateur, tourne pendant
la réflexion et ondule quand JARVIS répond. Un clic la ferme.

Elle ne prend jamais le focus clavier : « écris … » s'applique donc à la
fenêtre que l'utilisateur utilisait.
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from interface.orb import OrbPainter

BUBBLE_PX = 190
LABEL_H = 46


class BubbleWindow(QWidget):
    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(BUBBLE_PX, BUBBLE_PX + LABEL_H)
        self.setToolTip("Cliquez pour fermer")
        self.orb = OrbPainter()
        self._text = "Je vous écoute…"
        self._info = ""
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

    # ----------------------------------------------------------- public API
    def show_listening(self, text: str = "Je vous écoute…") -> None:
        self._info = ""
        self._open("listening", text)

    def start_thinking(self, text: str = "Je réfléchis…") -> None:
        if self.isVisible():
            self._open("thinking", text)

    def start_speaking(self, text: str = "JARVIS répond…") -> None:
        self._open("speaking", text)

    def stop_speaking(self) -> None:
        self.orb.set_state("idle")
        self.update()

    def set_text(self, text: str) -> None:
        self._text = text
        self.update()

    def set_info(self, info: str) -> None:
        self._info = info
        self.update()

    def set_level(self, level: float) -> None:
        self.orb.set_level(level)

    def dismiss(self) -> None:
        self.orb.set_state("idle")
        self._timer.stop()
        self.hide()

    # ----------------------------------------------------------- internals
    def _open(self, state: str, text: str) -> None:
        self.orb.set_state(state)
        self._text = text
        self._position()
        self.show()
        self.raise_()
        self._timer.start()
        self.update()

    def _position(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        self.move(QPoint(geo.right() - self.width() - 30, geo.bottom() - self.height() - 30))

    def _tick(self) -> None:
        self.orb.tick()
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        self.dismiss()
        event.accept()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        half = BUBBLE_PX / 2
        self.orb.paint(p, half, half, half / 1.45)

        pill = QRectF(8, BUBBLE_PX, BUBBLE_PX - 16, LABEL_H - 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(5, 16, 28, 220))
        p.drawRoundedRect(pill, 12, 12)
        font = QFont()
        font.setPixelSize(13)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor("#bfefff"))
        top = QRectF(pill.x(), pill.y() + 3, pill.width(), 20 if self._info else pill.height() - 6)
        p.drawText(top, Qt.AlignmentFlag.AlignCenter, self._text)
        if self._info:
            font.setPixelSize(11)
            font.setBold(False)
            p.setFont(font)
            p.drawText(QRectF(pill.x(), pill.y() + 22, pill.width(), 16),
                       Qt.AlignmentFlag.AlignCenter, self._info)
        p.end()
