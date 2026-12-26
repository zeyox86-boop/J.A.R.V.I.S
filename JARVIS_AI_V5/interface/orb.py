"""
J.A.R.V.I.S. AI - Orbe animée (centre du HUD et bulle flottante)
================================================================

Une seule animation QPainter, partagée par la fenêtre principale et la bulle.
États : idle, listening, thinking, speaking, error.

En écoute, l'amplitude suit le niveau réel du microphone (``set_level``).
En parole, l'ondulation est une animation : la synthèse Windows ne fournit pas
le niveau sonore de la voix.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from interface.theme import ALERT_RED, ARC_BLUE, ARC_GOLD

STATES = ("idle", "listening", "thinking", "speaking", "error")

_COLORS = {
    "idle": ARC_BLUE,
    "listening": QColor(80, 235, 255),
    "thinking": ARC_GOLD,
    "speaking": QColor(120, 215, 255),
    "error": ALERT_RED,
}


def _alpha(color: QColor, a: float) -> QColor:
    c = QColor(color)
    c.setAlpha(max(0, min(255, int(a))))
    return c


class OrbPainter:
    """État de l'animation + dessin. Indépendant du widget qui l'affiche."""

    def __init__(self) -> None:
        self.state = "idle"
        self.phase = 0.0
        self.level = 0.0       # niveau affiché (lissé), 0..1
        self._target = 0.0

    def set_state(self, state: str) -> None:
        if state in STATES:
            self.state = state
            if state != "listening":
                self._target = 0.0

    def set_level(self, level: float) -> None:
        self._target = max(0.0, min(1.0, float(level)))

    def tick(self) -> None:
        speed = {"idle": 0.025, "listening": 0.07, "thinking": 0.11,
                 "speaking": 0.09, "error": 0.02}[self.state]
        self.phase += speed
        if self.state == "speaking":
            t = self.phase
            self._target = abs(math.sin(t * 2.3) * 0.55 + math.sin(t * 3.7) * 0.3) + 0.15
        # montée rapide, descente douce
        k = 0.5 if self._target > self.level else 0.15
        self.level += (min(1.0, self._target) - self.level) * k

    def amplitude(self) -> float:
        if self.state == "idle":
            return 0.06 + 0.03 * math.sin(self.phase * 1.3)
        if self.state == "thinking":
            return 0.14
        if self.state == "error":
            return 0.05
        return 0.10 + 0.90 * self.level

    def paint(self, p: QPainter, cx: float, cy: float, radius: float) -> None:
        """``radius`` : rayon de l'anneau principal ; le dessin déborde jusqu'à ~1,45 × radius."""
        color = _COLORS[self.state]
        amp = self.amplitude()
        t = self.phase
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.translate(cx, cy)

        halo = QRadialGradient(QPointF(0, 0), radius * 1.45)
        halo.setColorAt(0.0, _alpha(color, 10))
        halo.setColorAt(0.60, _alpha(color, 25 + 50 * amp))
        halo.setColorAt(0.72, _alpha(color, 70 + 90 * amp))
        halo.setColorAt(1.0, _alpha(color, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(halo))
        p.drawEllipse(QPointF(0, 0), radius * 1.45, radius * 1.45)

        core = QRadialGradient(QPointF(0, 0), radius * 0.92)
        core.setColorAt(0.0, QColor(4, 18, 32, 235))
        core.setColorAt(0.75, QColor(5, 30, 50, 225))
        core.setColorAt(1.0, _alpha(color, 90))
        p.setBrush(QBrush(core))
        p.drawEllipse(QPointF(0, 0), radius * 0.92, radius * 0.92)

        # couronne de barres : c'est elle qui réagit à la voix
        bars = 90
        for i in range(bars):
            a = 2 * math.pi * i / bars
            wobble = abs(math.sin(a * 5 + t * 3.1) * math.sin(a * 3 - t * 2.2))
            length = radius * (0.02 + 0.30 * amp * wobble)
            pen = QPen(_alpha(ARC_GOLD if (i % 15) < 3 and self.state != "error" else color, 210),
                       max(1.0, radius * 0.014))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            r0 = radius * 0.96
            p.drawLine(QPointF(math.cos(a) * r0, math.sin(a) * r0),
                       QPointF(math.cos(a) * (r0 + length), math.sin(a) * (r0 + length)))

        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(color, max(1.5, radius * 0.022)))
        p.drawEllipse(QPointF(0, 0), radius * 0.93, radius * 0.93)

        # deux arcs qui tournent en sens inverse
        for frac, direction, span in ((1.14, 1, 80), (1.27, -1, 45)):
            r = radius * frac
            p.setPen(QPen(_alpha(color, 150), max(1.0, radius * 0.012)))
            start = int(math.degrees(t * direction * (1.6 if self.state == "thinking" else 0.6)) * 16)
            for offset in (0, 180):
                p.drawArc(QRectF(-r, -r, 2 * r, 2 * r), start + offset * 16, span * 16)

        # particules en orbite
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_alpha(QColor(220, 250, 255), 220))
        for k in range(6):
            a = t * (0.5 + 0.08 * k) * (1 if k % 2 else -1) + k * 1.05
            r = radius * (1.14 if k % 2 else 1.27)
            dot = radius * 0.018
            p.drawEllipse(QPointF(math.cos(a) * r, math.sin(a) * r), dot, dot)
        p.restore()


class OrbWidget(QWidget):
    """Orbe centrale du HUD, avec un titre et une ligne de détail au milieu."""

    clicked = Signal()

    def __init__(self, parent=None, animated: bool = True) -> None:
        super().__init__(parent)
        self.orb = OrbPainter()
        self._title = "PRÊT"
        self._subtitle = "Dites « Jarvis »"
        self._activity = 0.0
        self.setMinimumSize(240, 240)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self.set_animated(animated)

    @property
    def state(self) -> str:
        return self.orb.state

    def set_state(self, state: str) -> None:
        self.orb.set_state(state)
        self.update()

    def set_text(self, title: str, subtitle: str = "") -> None:
        self._title, self._subtitle = title, subtitle
        self.update()

    def set_level(self, level: float) -> None:
        self.orb.set_level(level)

    def set_activity(self, percent) -> None:
        self._activity = 0.0 if percent is None else float(percent)

    def set_animated(self, enabled: bool) -> None:
        if enabled:
            self._timer.start(33)
        else:
            self._timer.stop()
        self.update()

    def _tick(self) -> None:
        self.orb.tick()
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self.clicked.emit()
        event.accept()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        radius = min(w / 2, h / 2) / 1.45
        self._paint_side_waves(p, cx, cy, radius)
        self.orb.paint(p, cx, cy, radius)

        font = QFont()
        font.setPixelSize(max(16, int(radius * 0.17)))
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor("#e8fbff"))
        p.drawText(QRectF(cx - radius, cy - radius * 0.28, 2 * radius, radius * 0.3),
                   Qt.AlignmentFlag.AlignCenter, self._title)
        font.setPixelSize(max(11, int(radius * 0.085)))
        font.setBold(False)
        p.setFont(font)
        p.setPen(QColor("#9fd6e8"))
        p.drawText(QRectF(cx - radius * 0.72, cy + radius * 0.05, radius * 1.44, radius * 0.45),
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop
                   | Qt.TextFlag.TextWordWrap, self._subtitle)
        p.end()

    def _paint_side_waves(self, p: QPainter, cx: float, cy: float, radius: float) -> None:
        start = radius * 1.34
        room = cx - start - 4
        if room < 20:
            return
        amp = self.orb.amplitude()
        count = int(room // 5)
        p.setPen(QPen(_alpha(_COLORS[self.orb.state], 120), 2))
        for i in range(count):
            fade = 1.0 - i / count
            wobble = abs(math.sin(i * 0.9 + self.orb.phase * 4) * math.sin(i * 0.37 - self.orb.phase))
            half = 1 + radius * 0.34 * amp * wobble * fade
            for side in (-1, 1):
                x = cx + side * (start + i * 5)
                p.drawLine(QPointF(x, cy - half), QPointF(x, cy + half))
