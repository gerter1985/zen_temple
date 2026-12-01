"""Віджет вінілового програвача з анімацією обертання та тонармом."""

import math

from PyQt5.QtCore import QElapsedTimer, QPointF, QRectF, QSize, Qt, QTimer
from PyQt5.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt5.QtWidgets import QSizePolicy, QWidget


class VinylWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(300, 300)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        self._angle = 0.0
        self._speed = 0.0
        self._playing = False
        self._spin_enabled = True
        self._rpm = 33
        self._tonearm = 0.0
        self._show_tonearm = True

        self._cover = None
        self._cover_scaled = None
        self._cover_scaled_d = -1
        self._placeholder = "♪"

        self._accent = QColor("#7C5CFF")
        self._accent2 = QColor("#22D3EE")

        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def _ensure_timer(self):
        if not self._timer.isActive():
            self._clock.restart()
            self._timer.start()

    # ------------------------------------------------------------- settings
    def set_playing(self, playing):
        self._playing = bool(playing)
        if self._playing:
            self._ensure_timer()
        elif self._tonearm != 0.0 or self._speed != 0.0:
            self._ensure_timer()

    def set_spin_enabled(self, enabled):
        self._spin_enabled = bool(enabled)
        if self._playing and self._spin_enabled:
            self._ensure_timer()

    def set_rpm(self, rpm):
        try:
            self._rpm = int(rpm)
        except (TypeError, ValueError):
            self._rpm = 33
        if self._playing:
            self._ensure_timer()

    def set_show_tonearm(self, enabled):
        self._show_tonearm = bool(enabled)
        self.update()

    def set_colors(self, accent, accent2):
        self._accent = QColor(accent)
        self._accent2 = QColor(accent2)
        self.update()

    def set_cover(self, pixmap, placeholder="♪"):
        self._cover = pixmap
        self._cover_scaled = None
        self._cover_scaled_d = -1
        self._placeholder = (placeholder or "♪")[:2]
        self.update()

    # --------------------------------------------------------------- timing
    def _tick(self):
        dt = self._clock.restart() / 1000.0
        if dt <= 0:
            return
        dt = min(dt, 0.1)

        target = self._rpm * 6.0 if (self._playing and self._spin_enabled) else 0.0

        difference = target - self._speed
        rate = (900.0 if target > self._speed else 620.0) * dt
        if abs(difference) <= rate:
            self._speed = target
        else:
            self._speed += math.copysign(rate, difference)

        if self._speed:
            self._angle = (self._angle + self._speed * dt) % 360.0

        target_arm = 1.0 if self._playing else 0.0
        arm_rate = 2.4 * dt
        arm_diff = target_arm - self._tonearm
        if abs(arm_diff) <= arm_rate:
            self._tonearm = target_arm
        else:
            self._tonearm += math.copysign(arm_rate, arm_diff)

        self.update()

        if not self._playing:
            if self._speed == 0.0 and self._tonearm == 0.0:
                self._timer.stop()
        elif not self._spin_enabled and self._speed == 0.0 and self._tonearm == 1.0:
            self._timer.stop()

    # -------------------------------------------------------------- painting
    def sizeHint(self):
        return QSize(460, 460)

    def _label_pixmap(self, diameter):
        if self._cover is None:
            return None
        diameter = max(2, int(diameter))
        if self._cover_scaled is not None and self._cover_scaled_d == diameter:
            return self._cover_scaled
        scaled = self._cover.scaled(
            diameter,
            diameter,
            Qt.KeepAspectRatioByExpanding,
            Qt.SmoothTransformation,
        )
        if scaled.width() != diameter or scaled.height() != diameter:
            x = max(0, (scaled.width() - diameter) // 2)
            y = max(0, (scaled.height() - diameter) // 2)
            scaled = scaled.copy(x, y, diameter, diameter)
        scaled.setDevicePixelRatio(self.devicePixelRatioF())
        self._cover_scaled = scaled
        self._cover_scaled_d = diameter
        return scaled

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        width = self.width()
        height = self.height()
        side = min(width, height)
        cx = width / 2.0
        cy = height / 2.0
        radius = side * 0.385

        self._draw_shadow(painter, cx, cy, radius)
        self._draw_platter(painter, cx, cy, radius)
        self._draw_vinyl(painter, cx, cy, radius)
        self._draw_label(painter, cx, cy, radius)
        self._draw_highlight(painter, cx, cy, radius)
        self._draw_spindle(painter, cx, cy, radius)
        if self._show_tonearm:
            self._draw_tonearm(painter, cx, cy, radius)
        painter.end()

    def _draw_shadow(self, painter, cx, cy, radius):
        painter.setPen(Qt.NoPen)
        for i, alpha in enumerate((26, 20, 14)):
            painter.setBrush(QColor(0, 0, 0, alpha))
            grow = radius * (0.02 + i * 0.03)
            painter.drawEllipse(QPointF(cx, cy + radius * 0.07), radius + grow, radius + grow)

    def _draw_platter(self, painter, cx, cy, radius):
        gradient = QRadialGradient(cx - radius * 0.35, cy - radius * 0.4, radius * 1.5)
        gradient.setColorAt(0.0, QColor("#4a5064"))
        gradient.setColorAt(0.45, QColor("#2a2f3d"))
        gradient.setColorAt(0.8, QColor("#171a23"))
        gradient.setColorAt(1.0, QColor("#0c0e13"))
        painter.setPen(Qt.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(QPointF(cx, cy), radius * 1.045, radius * 1.045)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 22), max(1.0, radius * 0.006)))
        painter.drawEllipse(QPointF(cx, cy), radius * 1.035, radius * 1.035)

    def _draw_vinyl(self, painter, cx, cy, radius):
        gradient = QRadialGradient(cx - radius * 0.25, cy - radius * 0.3, radius * 1.25)
        gradient.setColorAt(0.0, QColor("#1c1d22"))
        gradient.setColorAt(0.5, QColor("#111216"))
        gradient.setColorAt(1.0, QColor("#050506"))
        painter.setPen(Qt.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        step = max(2.6, radius * 0.012)
        inner = radius * 0.40
        index = 0
        groove_radius = inner
        painter.setBrush(Qt.NoBrush)
        while groove_radius < radius * 0.985:
            alpha = 16 if index % 4 == 0 else 8
            painter.setPen(QPen(QColor(255, 255, 255, alpha), max(0.8, radius * 0.0022)))
            painter.drawEllipse(QPointF(cx, cy), groove_radius, groove_radius)
            groove_radius += step
            index += 1

        painter.setPen(QPen(QColor(255, 255, 255, 30), max(1.0, radius * 0.004)))
        painter.drawEllipse(QPointF(cx, cy), radius * 0.998, radius * 0.998)

    def _draw_label(self, painter, cx, cy, radius):
        label_radius = radius * 0.345
        diameter = int(label_radius * 2)
        pixmap = self._label_pixmap(diameter)

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(self._angle)

        clip = QPainterPath()
        clip.addEllipse(QPointF(0, 0), label_radius, label_radius)
        painter.setClipPath(clip)

        if pixmap is not None:
            painter.drawPixmap(
                QPointF(-label_radius, -label_radius),
                pixmap,
            )
        else:
            gradient = QRadialGradient(-label_radius * 0.4, -label_radius * 0.4, label_radius * 1.6)
            gradient.setColorAt(0.0, self._accent2)
            gradient.setColorAt(1.0, self._accent)
            painter.setPen(Qt.NoPen)
            painter.setBrush(gradient)
            painter.drawEllipse(QPointF(0, 0), label_radius, label_radius)

            font = QFont(self.font())
            font.setBold(True)
            font.setPixelSize(int(label_radius * 0.95))
            painter.setFont(font)
            painter.setPen(QColor(255, 255, 255, 225))
            painter.drawText(
                QRectF(-label_radius, -label_radius, label_radius * 2, label_radius * 2),
                Qt.AlignCenter,
                self._placeholder or "♪",
            )

        painter.setClipping(False)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 40), max(1.0, radius * 0.004)))
        painter.drawEllipse(QPointF(0, 0), label_radius, label_radius)
        painter.restore()

    def _draw_highlight(self, painter, cx, cy, radius):
        painter.save()
        clip = QPainterPath()
        clip.addEllipse(QPointF(cx, cy), radius, radius)
        painter.setClipPath(clip)

        highlight = QRadialGradient(
            cx - radius * 0.42,
            cy - radius * 0.48,
            radius * 1.05,
        )
        highlight.setColorAt(0.0, QColor(255, 255, 255, 55))
        highlight.setColorAt(0.35, QColor(255, 255, 255, 16))
        highlight.setColorAt(0.7, QColor(255, 255, 255, 4))
        highlight.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(highlight)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        sheen = QLinearGradient(cx - radius, cy - radius, cx + radius, cy + radius)
        sheen.setColorAt(0.0, QColor(255, 255, 255, 0))
        sheen.setColorAt(0.48, QColor(255, 255, 255, 10))
        sheen.setColorAt(0.52, QColor(255, 255, 255, 0))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(sheen)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)
        painter.restore()

    def _draw_spindle(self, painter, cx, cy, radius):
        small = radius * 0.045
        gradient = QRadialGradient(cx - small * 0.4, cy - small * 0.4, small * 2.0)
        gradient.setColorAt(0.0, QColor("#f3f4f7"))
        gradient.setColorAt(0.6, QColor("#a9adba"))
        gradient.setColorAt(1.0, QColor("#5d6170"))
        painter.setPen(QPen(QColor(0, 0, 0, 90), max(1.0, radius * 0.003)))
        painter.setBrush(gradient)
        painter.drawEllipse(QPointF(cx, cy), small, small)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#15171d"))
        painter.drawEllipse(QPointF(cx, cy), small * 0.34, small * 0.34)

    def _draw_tonearm(self, painter, cx, cy, radius):
        pivot = QPointF(cx + radius * 0.80, cy - radius * 0.88)
        length = radius * 1.12
        rest_angle = 8.0
        play_angle = 104.0
        angle = rest_angle + (play_angle - rest_angle) * self._tonearm
        radians = math.radians(angle)
        end = QPointF(
            pivot.x() + length * math.cos(radians),
            pivot.y() + length * math.sin(radians),
        )
        behind = QPointF(
            pivot.x() - length * 0.20 * math.cos(radians),
            pivot.y() - length * 0.20 * math.sin(radians),
        )

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 70))
        painter.drawEllipse(QPointF(pivot.x() + radius * 0.02, pivot.y() + radius * 0.03), radius * 0.13, radius * 0.13)

        base_gradient = QRadialGradient(
            pivot.x() - radius * 0.03,
            pivot.y() - radius * 0.03,
            radius * 0.3,
        )
        base_gradient.setColorAt(0.0, QColor("#5a6072"))
        base_gradient.setColorAt(0.55, QColor("#2a2f3d"))
        base_gradient.setColorAt(1.0, QColor("#14161d"))
        painter.setBrush(base_gradient)
        painter.drawEllipse(pivot, radius * 0.125, radius * 0.125)

        painter.setBrush(QColor("#1b1e27"))
        painter.setPen(QPen(QColor(255, 255, 255, 26), max(1.0, radius * 0.004)))
        painter.drawEllipse(pivot, radius * 0.055, radius * 0.055)

        painter.setPen(QPen(QColor(0, 0, 0, 80), radius * 0.038, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(behind, end)

        arm_pen = QPen(QColor("#c9cedb"), radius * 0.028, Qt.SolidLine, Qt.RoundCap)
        painter.setPen(arm_pen)
        painter.drawLine(pivot, end)

        weight_radius = radius * 0.048
        weight_gradient = QRadialGradient(
            behind.x() - weight_radius * 0.3,
            behind.y() - weight_radius * 0.3,
            weight_radius * 2,
        )
        weight_gradient.setColorAt(0.0, QColor("#e2e5ec"))
        weight_gradient.setColorAt(1.0, QColor("#6b7080"))
        painter.setPen(Qt.NoPen)
        painter.setBrush(weight_gradient)
        painter.drawEllipse(behind, weight_radius, weight_radius)

        perp = radians + math.pi / 2.0
        head_len = radius * 0.13
        head_wid = radius * 0.075
        hx = end.x() + math.cos(radians) * radius * 0.035
        hy = end.y() + math.sin(radians) * radius * 0.035
        p1 = QPointF(hx + math.cos(perp) * head_wid / 2, hy + math.sin(perp) * head_wid / 2)
        p2 = QPointF(hx - math.cos(perp) * head_wid / 2, hy - math.sin(perp) * head_wid / 2)
        p3 = QPointF(
            p2.x() + math.cos(radians) * head_len,
            p2.y() + math.sin(radians) * head_len,
        )
        p4 = QPointF(
            p1.x() + math.cos(radians) * head_len,
            p1.y() + math.sin(radians) * head_len,
        )
        head = QPainterPath()
        head.moveTo(p1)
        head.lineTo(p2)
        head.lineTo(p3)
        head.lineTo(p4)
        head.closeSubpath()
        painter.setBrush(QColor("#21252f"))
        painter.setPen(QPen(QColor("#3b4150"), max(1.0, radius * 0.003)))
        painter.drawPath(head)

        painter.setPen(Qt.NoPen)
        painter.setBrush(self._accent)
        painter.drawEllipse(
            QPointF((p3.x() + p4.x()) / 2, (p3.y() + p4.y()) / 2),
            radius * 0.012,
            radius * 0.012,
        )
