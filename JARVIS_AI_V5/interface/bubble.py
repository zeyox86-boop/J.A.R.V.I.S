"""
J.A.R.V.I.S. AI - Floating bubble shown when the wake word is heard.

A frameless, translucent, always-on-top window showing the bubble artwork.
It pulses while JARVIS listens, and hides when the turn is finished or when
the user clicks it.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from config import paths

BUBBLE_PX = 260
LABEL_H = 56


class BubbleWindow(QWidget):
    def __init__(self) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        self.setFixedSize(BUBBLE_PX, BUBBLE_PX + LABEL_H)
        self.setToolTip("Cliquez pour fermer")

        self._pixmap = QPixmap(str(paths.get_assets_dir() / "icons" / "bubble.png"))
        self._text = "Je vous écoute…"
        self._info = ""          # intonation label, shown under the text
        self._speaking = False   # True while JARVIS reads its answer aloud
        self._phase = 0.0

        self._pulse = QTimer(self)
        self._pulse.setInterval(60)
        self._pulse.timeout.connect(self._tick)

    # ----------------------------------------------------------- public API
    def show_listening(self, text: str = "Je vous écoute…") -> None:
        self._text = text
        self._position()
        self.setWindowOpacity(1.0)
        self.show()
        self.raise_()
        self._pulse.start()
        self.update()

    def set_text(self, text: str) -> None:
        self._text = text
        self.update()

    def set_info(self, info: str) -> None:
        self._info = info
        self.update()

    def start_speaking(self, text: str = "JARVIS répond…") -> None:
        """Animate the equaliser bars while the answer is read aloud."""
        self._speaking = True
        self._text = text
        self._position()
        self.show()
        self.raise_()
        self._pulse.start()
        self.update()

    def stop_speaking(self) -> None:
        self._speaking = False
        self.update()

    def dismiss(self) -> None:
        self._speaking = False
        self._pulse.stop()
        self.hide()

    # ----------------------------------------------------------- internals
    def _position(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        self.move(QPoint(geo.right() - self.width() - 40,
                         geo.bottom() - self.height() - 40))

    def _tick(self) -> None:
        self._phase = (self._phase + 0.12) % 6.2832
        if self._speaking:
            self.update()  # bars move every tick
        else:
            # Gentle breathing between 70 % and 100 % opacity while listening.
            self.setWindowOpacity(0.85 + 0.15 * math.sin(self._phase))

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt API
        self.dismiss()
        event.accept()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt API
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if not self._pixmap.isNull():
            painter.drawPixmap(0, 0, BUBBLE_PX, BUBBLE_PX, self._pixmap)
        painter.setPen(QColor("#7fe9ff"))
        font = QFont()
        font.setPointSize(11)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(0, BUBBLE_PX, BUBBLE_PX, LABEL_H,
                         Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                         self._text)
        if self._speaking:
            self._paint_bars(painter)
        if self._info:
            small = QFont()
            small.setPointSize(9)
            painter.setFont(small)
            painter.setPen(QColor("#b8f4ff"))
            painter.drawText(0, BUBBLE_PX + 34, BUBBLE_PX, 20,
                             Qt.AlignmentFlag.AlignHCenter, self._info)
        painter.end()

    def _paint_bars(self, painter: QPainter) -> None:
        """Seven equaliser bars across the lower part of the bubble."""
        bars, width, gap = 7, 14, 8
        left = (BUBBLE_PX - (bars * width + (bars - 1) * gap)) // 2
        base = int(BUBBLE_PX * 0.80)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#7fe9ff"))
        for i in range(bars):
            level = 0.45 + 0.4 * math.sin(self._phase * 1.6 + i * 0.9)
            height = int(10 + 46 * max(0.1, level))
            painter.drawRoundedRect(left + i * (width + gap), base - height, width, height, 6, 6)
