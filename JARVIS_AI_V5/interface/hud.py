"""
J.A.R.V.I.S. AI - HUD building blocks
=====================================

Panels, circular gauges, waveform, status chips and the push-to-talk button.
Every widget only displays the values it is given; none of them invents data.
A value of None is drawn as "N/A".
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QRadialGradient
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
        self.setMinimumSize(105, 112)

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
        self.setMinimumHeight(42)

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


class Backdrop(QWidget):
    """Fond du HUD : dégradé, grille fine et cadre incurvé."""

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        w, h = self.width(), self.height()
        glow = QRadialGradient(QPointF(w / 2, h * 0.42), max(w, h) * 0.65)
        glow.setColorAt(0.0, QColor(18, 58, 82))
        glow.setColorAt(0.55, QColor(8, 26, 42))
        glow.setColorAt(1.0, QColor(3, 9, 16))
        p.fillRect(self.rect(), glow)
        p.setPen(QPen(QColor(90, 180, 220, 18), 1))
        for x in range(0, w, 32):
            p.drawLine(x, 0, x, h)
        for y in range(0, h, 32):
            p.drawLine(0, y, w, y)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        frame = QPainterPath(QPointF(4, 6))
        frame.quadTo(w / 2, 22, w - 4, 6)
        frame.lineTo(w - 4, h - 4)
        frame.quadTo(w / 2, h - 18, 4, h - 4)
        frame.closeSubpath()
        p.setPen(QPen(QColor(120, 215, 250, 110), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(frame)
        p.end()


class TapButton(QPushButton):
    """Circular push-to-talk button."""

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        c = QPointF(self.width() / 2, self.height() / 2)
        r = min(self.width(), self.height()) / 2 - 2
        color = QColor(80, 255, 200) if self.isChecked() else QColor(125, 225, 255)
        if not self.isEnabled():
            color = QColor(TEXT_DIM)
        p.setBrush(QColor(8, 40, 60, 220))
        for frac, alpha, width in ((1.0, 60, 1), (0.84, 110, 1), (0.68, 255, 2.5)):
            ring = QColor(color)
            ring.setAlpha(alpha)
            p.setPen(QPen(ring, width))
            p.drawEllipse(c, r * frac, r * frac)
            p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(color, 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        u = r * 0.1
        p.drawRoundedRect(QRectF(c.x() - 1.3 * u, c.y() - 3.2 * u, 2.6 * u, 4.4 * u), 1.3 * u, 1.3 * u)
        p.drawArc(QRectF(c.x() - 2.3 * u, c.y() - 2.0 * u, 4.6 * u, 4.4 * u), 180 * 16, 180 * 16)
        p.drawLine(QPointF(c.x(), c.y() + 2.4 * u), QPointF(c.x(), c.y() + 3.6 * u))
        p.end()

    def __init__(self, text: str = "MIC", parent=None) -> None:
        super().__init__(text, parent)
        self.setObjectName("mic")
        self.setCheckable(True)  # checked while listening
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(QSize(88, 88))
