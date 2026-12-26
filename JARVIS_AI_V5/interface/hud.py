"""
J.A.R.V.I.S. AI - HUD building blocks
=====================================

Panels, circular gauges, waveform, status chips and the push-to-talk button.
Every widget only displays the values it is given; none of them invents data.
A value of None is drawn as "N/A".
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

from interface.theme import ARC_BLUE, BORDER, TEXT_DIM


class Panel(QFrame):
    """Bordered HUD panel with an upper-case title."""

    def __init__(self, title: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("panel")
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(10, 8, 10, 8)
        self._lay.setSpacing(6)
        self.title_label = QLabel(title.upper())
        self.title_label.setObjectName("panelTitle")
        self._lay.addWidget(self.title_label)

    def add(self, widget, stretch: int = 0) -> None:
        self._lay.addWidget(widget, stretch)

    def add_layout(self, layout, stretch: int = 0) -> None:
        self._lay.addLayout(layout, stretch)


class Chip(QLabel):
    """Small status label whose colour reflects a real state (tone: ok / warn / off)."""

    def __init__(self, text: str = "", parent=None) -> None:
        super().__init__(text, parent)
        self.setObjectName("chip")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def set_state(self, text: str, tone: str) -> None:
        self.setText(text)
        self.setProperty("tone", tone)
        self.style().unpolish(self)
        self.style().polish(self)


class RingGauge(QWidget):
    """Circular gauge showing a percentage, or N/A when the value is unknown."""

    def __init__(self, caption: str, parent=None) -> None:
        super().__init__(parent)
        self.caption = caption
        self._value: float | None = None
        self.setMinimumSize(120, 130)

    def set_value(self, percent: float | None) -> None:
        self._value = None if percent is None else max(0.0, min(100.0, float(percent)))
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        side = min(self.width(), self.height() - 18) - 10
        rect = QRectF((self.width() - side) / 2, 5, side, side)
        p.setPen(QPen(QColor(18, 64, 90), 8))
        p.drawArc(rect, 0, 360 * 16)
        if self._value is not None:
            p.setPen(QPen(ARC_BLUE, 8))
            p.drawArc(rect, 90 * 16, -int(self._value * 3.6 * 16))
        font = QFont()
        font.setPointSize(13)
        font.setBold(True)
        p.setFont(font)
        p.setPen(ARC_BLUE)
        text = "N/A" if self._value is None else f"{self._value:.0f}%"
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        small = QFont()
        small.setPointSize(8)
        p.setFont(small)
        p.setPen(QColor(TEXT_DIM))
        p.drawText(QRectF(0, self.height() - 16, self.width(), 16),
                   Qt.AlignmentFlag.AlignCenter, self.caption)
        p.end()


class Waveform(QWidget):
    """Bar waveform. Values are normalised 0..1; an empty list draws a flat baseline."""

    def __init__(self, parent=None, color: QColor = ARC_BLUE) -> None:
        super().__init__(parent)
        self._samples: list[float] = []
        self._color = QColor(color)
        self.setMinimumHeight(56)

    def set_samples(self, samples: list[float]) -> None:
        self._samples = [max(0.0, min(1.0, float(v))) for v in samples]
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        mid = h / 2
        if not self._samples:
            p.setPen(QPen(QColor(BORDER), 1))
            p.drawLine(0, int(mid), w, int(mid))
            p.end()
            return
        n = len(self._samples)
        bar_w = w / n
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._color)
        for i, value in enumerate(self._samples):
            bh = max(2.0, value * h * 0.9)
            p.drawRect(QRectF(i * bar_w + 1, mid - bh / 2, max(1.0, bar_w - 2), bh))
        p.end()


class TapButton(QPushButton):
    """Circular push-to-talk button."""

    def __init__(self, text: str = "MIC", parent=None) -> None:
        super().__init__(text, parent)
        self.setObjectName("mic")
        self.setCheckable(True)  # checked while listening
        self.setCursor(Qt.CursorShape.PointingHandCursor)
