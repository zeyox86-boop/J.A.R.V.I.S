"""
J.A.R.V.I.S. AI - Animated arc reactor widget
=============================================

Pure QPainter animation. The rotation speed is driven by the real CPU load
reported by the system monitor (``set_activity``): an idle machine spins
slowly, a busy one spins faster. ``set_state`` changes the colour to reflect
real application state (idle / listening / thinking / error).
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QRadialGradient, QBrush
from PySide6.QtWidgets import QWidget

from interface.theme import ALERT_RED, ARC_BLUE, ARC_GOLD, OK_GREEN

STATE_COLORS = {
    "idle": ARC_BLUE,
    "listening": OK_GREEN,
    "thinking": ARC_GOLD,
    "error": ALERT_RED,
}


class ArcReactorWidget(QWidget):
    def __init__(self, parent=None, animated: bool = True):
        super().__init__(parent)
        self.setMinimumSize(260, 260)
        self._angle = 0.0
        self._pulse = 0.0
        self._activity = 0.0          # 0..100, real CPU %
        self._state = "idle"
        self._animated = animated
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        if animated:
            self._timer.start(33)     # ~30 fps

    # ------------------------------------------------------------------
    def set_activity(self, percent: float | None) -> None:
        self._activity = 0.0 if percent is None else max(0.0, min(100.0, percent))

    def set_state(self, state: str) -> None:
        if state in STATE_COLORS:
            self._state = state
            self.update()

    def set_animated(self, enabled: bool) -> None:
        self._animated = enabled
        if enabled and not self._timer.isActive():
            self._timer.start(33)
        elif not enabled:
            self._timer.stop()
        self.update()

    @property
    def state(self) -> str:
        return self._state

    # ------------------------------------------------------------------
    def _tick(self) -> None:
        speed = 0.6 + self._activity / 25.0      # degrees per frame
        self._angle = (self._angle + speed) % 360
        self._pulse = (self._pulse + 0.05) % (2 * math.pi)
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        side = min(self.width(), self.height())
        cx, cy = self.width() / 2, self.height() / 2
        p.translate(cx, cy)
        base = STATE_COLORS.get(self._state, ARC_BLUE)
        radius = side * 0.45

        glow = QRadialGradient(QPointF(0, 0), radius)
        g0 = QColor(base)
        g0.setAlpha(90 + int(40 * (math.sin(self._pulse) + 1) / 2) if self._animated else 90)
        glow.setColorAt(0.0, g0)
        glow.setColorAt(0.7, QColor(base.red(), base.green(), base.blue(), 25))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(QPointF(0, 0), radius, radius)

        # Outer rings
        for i, frac in enumerate((0.92, 0.80, 0.66)):
            pen = QPen(base, 2 if i == 0 else 1)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            r = radius * frac
            start = int(-(self._angle * (1 if i % 2 == 0 else -1)) * 16 * (1 + i * 0.4))
            p.drawArc(QRectF(-r, -r, 2 * r, 2 * r), start, 110 * 16)
            p.drawArc(QRectF(-r, -r, 2 * r, 2 * r), start + 180 * 16, 70 * 16)

        # Rotating triangle segments
        p.save()
        p.rotate(self._angle)
        seg_pen = QPen(base, 3)
        p.setPen(seg_pen)
        for k in range(6):
            p.save()
            p.rotate(k * 60)
            p.drawLine(QPointF(radius * 0.50, 0), QPointF(radius * 0.60, 0))
            p.restore()
        p.restore()

        # Core
        core = QRadialGradient(QPointF(0, 0), radius * 0.35)
        core.setColorAt(0.0, QColor(255, 255, 255, 230))
        core.setColorAt(0.4, base)
        core.setColorAt(1.0, QColor(base.red(), base.green(), base.blue(), 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(core))
        p.drawEllipse(QPointF(0, 0), radius * 0.35, radius * 0.35)
        p.end()
