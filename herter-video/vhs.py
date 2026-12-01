"""Імітація вставляння відеокасети у відеомагнітофон перед відтворенням."""

import math
import random

from PyQt5.QtCore import QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPolygonF
from PyQt5.QtCore import QPointF
from PyQt5.QtWidgets import QWidget


class VhsAnimation(QWidget):
    finished = pyqtSignal()

    DURATION_MS = 2600

    def __init__(self, parent=None):
        super().__init__(parent)
        self._elapsed = 0
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)
        self._title = ""
        self._accent = QColor("#ff5c8a")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool)
        self.hide()

    def set_title(self, title):
        self._title = title or ""

    def set_accent(self, color):
        self._accent = QColor(color)

    def start(self, title="", geometry=None):
        self._title = title or ""
        self._elapsed = 0
        if geometry is not None:
            self.setGeometry(geometry)
        self.show()
        self.raise_()
        self._timer.start()

    def stop(self):
        self._timer.stop()
        self.hide()

    def _tick(self):
        self._elapsed += self._timer.interval()
        if self._elapsed >= self.DURATION_MS:
            self._timer.stop()
            self.hide()
            self.finished.emit()
            return
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        width = self.width()
        height = self.height()
        progress = min(1.0, self._elapsed / float(self.DURATION_MS))

        gradient = QLinearGradient(0, 0, 0, height)
        gradient.setColorAt(0.0, QColor("#090a10"))
        gradient.setColorAt(1.0, QColor("#1a1620"))
        painter.fillRect(self.rect(), gradient)

        for y in range(0, height, 4):
            painter.fillRect(
                QRectF(0, y, width, 1),
                QColor(255, 255, 255, 8),
            )

        painter.setPen(QPen(QColor(255, 255, 255, 18), 1))
        for i in range(0, width, max(24, width // 30)):
            painter.drawLine(i, 0, i, height)

        slot_width = min(width * 0.46, 420)
        slot_height = slot_width * 0.32
        slot_x = (width - slot_width) / 2.0
        slot_y = height * 0.16
        slot = QRectF(slot_x, slot_y, slot_width, slot_height)

        painter.setPen(QPen(self._accent, 3))
        painter.setBrush(QColor(20, 22, 30))
        painter.drawRoundedRect(slot, 14, 14)
        painter.setPen(QPen(QColor(255, 255, 255, 60), 2))
        painter.drawLine(
            QPointF(slot.left() + 24, slot.center().y()),
            QPointF(slot.right() - 24, slot.center().y()),
        )

        cassette_w = slot_width * 0.82
        cassette_h = cassette_w * 0.58
        insert = min(1.0, progress / 0.45)
        travel = (1.0 - insert) * (height * 0.42)
        cassette_y = slot_y + slot_height * 0.35 + travel
        cassette_x = (width - cassette_w) / 2.0
        cassette = QRectF(cassette_x, cassette_y, cassette_w, cassette_h)

        painter.setPen(QPen(QColor(255, 255, 255, 120), 2))
        painter.setBrush(QColor("#2a2c38"))
        painter.drawRoundedRect(cassette, 12, 12)
        label = cassette.adjusted(
            cassette_w * 0.08, cassette_h * 0.10, -cassette_w * 0.08, -cassette_h * 0.12
        )
        painter.setBrush(QColor("#e9e4d8"))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(label, 6, 6)

        window = QRectF(
            cassette.center().x() - cassette_w * 0.28,
            cassette.center().y() - cassette_h * 0.16,
            cassette_w * 0.56,
            cassette_h * 0.34,
        )
        painter.setBrush(QColor("#15161c"))
        painter.drawRoundedRect(window, 6, 6)

        spin = self._elapsed / 140.0
        for offset in (-0.16, 0.16):
            center = QPointF(window.center().x() + window.width() * offset, window.center().y())
            radius = min(window.width(), window.height()) * 0.30
            painter.setBrush(QColor("#3a3d4a"))
            painter.setPen(QPen(self._accent, 2))
            painter.drawEllipse(center, radius, radius)
            for tooth in range(6):
                angle = spin + tooth * math.pi / 3.0
                painter.drawLine(
                    center,
                    QPointF(
                        center.x() + math.cos(angle) * radius,
                        center.y() + math.sin(angle) * radius,
                    ),
                )

        if progress > 0.45:
            static = 0.18
            painter.setPen(Qt.NoPen)
            for _ in range(int(width * height * static / 400)):
                x = random.randint(0, max(1, width - 1))
                y = random.randint(0, max(1, height - 1))
                alpha = random.randint(40, 150)
                painter.setBrush(QColor(255, 255, 255, alpha))
                painter.drawRect(x, y, random.randint(1, 3), 1)

        if progress > 0.6:
            painter.setFont(QFont("Noto Sans", max(14, int(height * 0.05)), QFont.Bold))
            painter.setPen(self._accent)
            blink = (int(self._elapsed / 280) % 2 == 0) or progress > 0.85
            if blink:
                painter.drawText(
                    QRectF(0, slot.bottom() + height * 0.06, width, height * 0.1),
                    Qt.AlignHCenter | Qt.AlignTop,
                    "▶ PLAY",
                )
            painter.setFont(QFont("Noto Sans", max(11, int(height * 0.028))))
            painter.setPen(QColor(235, 235, 245, 200))
            text = self._title
            if len(text) > 58:
                text = text[:57] + "…"
            painter.drawText(
                QRectF(width * 0.08, height * 0.84, width * 0.84, height * 0.1),
                Qt.AlignHCenter | Qt.AlignTop,
                text,
            )

        if progress > 0.9:
            fade = (progress - 0.9) / 0.1
            painter.fillRect(self.rect(), QColor(0, 0, 0, int(255 * fade)))
