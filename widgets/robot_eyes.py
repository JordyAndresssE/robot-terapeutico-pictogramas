"""Ojos expresivos del robot dibujados con QPainter.

El widget mantiene una emoción actual y anima suavemente la forma de los ojos
hacia ella: parpadea solo, mira a los lados y "respira". Emite `emotionChanged`
para que, más adelante, otra parte del sistema (por ejemplo la comunicación
serie con la RP2040) mueva el robot según la misma emoción.
"""
import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QWidget

# Parámetros de forma por emoción:
#   open:   apertura del ojo (1 = normal)
#   inner:  cuánto baja el párpado superior del lado de la nariz (0..1)
#   outer:  cuánto baja el párpado superior del lado exterior (0..1)
#   bottom: sonrisa del párpado inferior (ojos "^ ^")
#   scale:  tamaño general del ojo
#   blush:  intensidad de los cachetes
EMOTIONS = {
    "neutral":   dict(open=1.00, inner=0.00, outer=0.00, bottom=0.00, scale=1.00, blush=0.0),
    "happy":     dict(open=1.00, inner=0.00, outer=0.00, bottom=0.70, scale=1.00, blush=1.0),
    "sad":       dict(open=0.85, inner=0.05, outer=0.45, bottom=0.00, scale=0.95, blush=0.0),
    "angry":     dict(open=0.95, inner=0.50, outer=0.05, bottom=0.00, scale=0.95, blush=0.0),
    "bored":     dict(open=0.90, inner=0.48, outer=0.48, bottom=0.00, scale=1.00, blush=0.0),
    "relaxed":   dict(open=0.95, inner=0.30, outer=0.30, bottom=0.00, scale=1.00, blush=0.5),
    "surprised": dict(open=1.15, inner=0.00, outer=0.00, bottom=0.00, scale=1.12, blush=0.2),
    "sleepy":    dict(open=0.90, inner=0.72, outer=0.72, bottom=0.00, scale=1.00, blush=0.0),
}

EYE_COLOR = QColor("#2D3561")
HIGHLIGHT = QColor(255, 255, 255, 230)
BLUSH_COLOR = QColor(255, 128, 150)


class RobotEyes(QWidget):
    emotionChanged = Signal(str)

    FPS = 30

    def __init__(self, parent=None, background="#FFFFFF"):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(320, 180)
        self._bg = QColor(background)

        self._emotion = "neutral"
        self._target = dict(EMOTIONS["neutral"])
        self._shape = dict(EMOTIONS["neutral"])

        # mirada (-1..1) actual y objetivo
        self._gaze = [0.0, 0.0]
        self._gaze_target = [0.0, 0.0]
        self._next_gaze = time.monotonic() + 1.5

        # parpadeo: 0 = abierto, 1 = cerrado
        self._blink = 0.0
        self._blink_start = None
        self._next_blink = time.monotonic() + random.uniform(2.0, 4.0)

        self._temp_until = None      # fin de una emoción temporal
        self._temp_return = "neutral"

        self._t0 = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self._tick)

    # ------------------------------------------------------------------ API
    def emotion(self) -> str:
        return self._emotion

    def set_emotion(self, name: str):
        """Cambia la emoción de forma permanente."""
        if name not in EMOTIONS:
            name = "neutral"
        self._temp_until = None
        self._apply(name)

    def flash_emotion(self, name: str, seconds: float = 1.5):
        """Muestra una emoción unos segundos y vuelve a la anterior."""
        if self._temp_until is None:
            self._temp_return = self._emotion
        self._apply(name if name in EMOTIONS else "neutral")
        self._temp_until = time.monotonic() + seconds

    def look_at(self, x: float, y: float):
        """Dirige la mirada; x, y entre -1 y 1."""
        self._gaze_target = [max(-1.0, min(1.0, x)), max(-1.0, min(1.0, y))]
        self._next_gaze = time.monotonic() + 2.5

    def blink(self):
        if self._blink_start is None:
            self._blink_start = time.monotonic()

    # --------------------------------------------------------- ciclo de vida
    def showEvent(self, event):
        super().showEvent(event)
        self._timer.start(int(1000 / self.FPS))

    def hideEvent(self, event):
        # Sin animar cuando la pantalla no se ve: ahorra CPU en la Raspberry.
        self._timer.stop()
        super().hideEvent(event)

    def mousePressEvent(self, event):
        # Tocar los ojos hace que el robot reaccione.
        pos = event.position()
        self.look_at(pos.x() / max(1, self.width()) * 2 - 1,
                     pos.y() / max(1, self.height()) * 2 - 1)
        self.flash_emotion(random.choice(["happy", "surprised"]), 1.6)
        super().mousePressEvent(event)

    # ------------------------------------------------------------ internos
    def _apply(self, name):
        changed = name != self._emotion
        self._emotion = name
        self._target = dict(EMOTIONS[name])
        if changed:
            self.emotionChanged.emit(name)

    def _tick(self):
        now = time.monotonic()

        if self._temp_until is not None and now >= self._temp_until:
            self._temp_until = None
            self._apply(self._temp_return)

        # transición suave de la forma
        k = 0.18
        for key, value in self._target.items():
            self._shape[key] += (value - self._shape[key]) * k

        # mirada aleatoria cuando está tranquilo
        if now >= self._next_gaze:
            if random.random() < 0.35:
                self._gaze_target = [0.0, 0.0]
            else:
                self._gaze_target = [random.uniform(-0.9, 0.9), random.uniform(-0.5, 0.5)]
            self._next_gaze = now + random.uniform(1.2, 3.5)
        for i in range(2):
            self._gaze[i] += (self._gaze_target[i] - self._gaze[i]) * 0.22

        # parpadeo
        if self._blink_start is None and now >= self._next_blink:
            self._blink_start = now
        if self._blink_start is not None:
            p = (now - self._blink_start) / 0.18
            if p >= 1.0:
                self._blink = 0.0
                self._blink_start = None
                # a veces parpadea dos veces seguidas
                gap = 0.25 if random.random() < 0.15 else random.uniform(2.5, 5.5)
                self._next_blink = now + gap
            else:
                self._blink = math.sin(p * math.pi)

        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), self._bg)

        w, h = self.width(), self.height()
        s = self._shape
        t = time.monotonic() - self._t0

        eye_h = min(h * 0.66, w * 0.34) * s["scale"]
        eye_w = eye_h * 0.82
        gap = eye_w * 0.6
        bob = math.sin(t * 1.6) * eye_h * 0.015
        gx, gy = self._gaze
        cx = w / 2 + gx * eye_w * 0.35
        cy = h / 2 + gy * eye_h * 0.18 + bob

        opening = max(0.04, s["open"] * (1.0 - self._blink))

        for side in (-1, 1):  # -1 izquierdo, 1 derecho
            ex = cx + side * (gap / 2 + eye_w / 2)
            # el ojo hacia donde mira se ve un poco más grande (profundidad)
            depth = 1.0 + side * gx * 0.06
            self._draw_eye(p, ex, cy, eye_w * depth, eye_h * depth, opening, side, s)

        if s["blush"] > 0.02:
            c = QColor(BLUSH_COLOR)
            c.setAlphaF(0.45 * min(1.0, s["blush"]))
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            for side in (-1, 1):
                bx = cx + side * (gap / 2 + eye_w * 1.05)
                by = min(cy + eye_h * 0.42, h - eye_w * 0.16)
                p.drawEllipse(QPointF(bx, by), eye_w * 0.26, eye_w * 0.13)
        p.end()

    def _draw_eye(self, p, ex, ey, ew, eh, opening, side, s):
        h = eh * opening
        rect = QRectF(ex - ew / 2, ey - h / 2, ew, h)
        # cuanto más feliz, más redonda la parte de arriba (forma de arco)
        radius = min(ew, h) * (0.38 + 0.12 * min(1.0, s["bottom"] * 1.4))

        eye = QPainterPath()
        eye.addRoundedRect(rect, radius, radius)

        # párpado superior inclinado (inner = lado de la nariz)
        inner_y = rect.top() + s["inner"] * h
        outer_y = rect.top() + s["outer"] * h
        left_y, right_y = (outer_y, inner_y) if side < 0 else (inner_y, outer_y)
        lid = QPainterPath()
        lid.addPolygon(QPolygonF([
            QPointF(rect.left() - 2, rect.top() - eh),
            QPointF(rect.right() + 2, rect.top() - eh),
            QPointF(rect.right() + 2, right_y),
            QPointF(rect.left() - 2, left_y),
        ]))
        lid.closeSubpath()
        eye = eye.subtracted(lid)

        # párpado inferior en forma de sonrisa
        if s["bottom"] > 0.04:
            smile = QPainterPath()
            sw = ew * 1.0
            sh = h * 1.4
            top = rect.bottom() - s["bottom"] * h * 0.95
            smile.addEllipse(QRectF(ex - sw / 2, top, sw, sh))
            eye = eye.subtracted(smile)

        p.setPen(Qt.NoPen)
        p.setBrush(EYE_COLOR)
        p.drawPath(eye)

        # brillo para que se vean vivos
        if opening > 0.35:
            p.save()
            p.setClipPath(eye)
            p.setBrush(HIGHLIGHT)
            r1 = ew * 0.15
            p.drawEllipse(QPointF(ex + ew * 0.18, ey - h * 0.20), r1, r1)
            p.drawEllipse(QPointF(ex - ew * 0.12, ey + h * 0.05), r1 * 0.45, r1 * 0.45)
            p.restore()
