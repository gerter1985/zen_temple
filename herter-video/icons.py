"""Векторні іконки, намальовані через QPainter (без зовнішніх файлів)."""

import math

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QColor,
    QFont,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)


def _make(draw, color, size=24, ratio=2):
    actual = size * ratio
    pixmap = QPixmap(actual, actual)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    draw(painter, float(actual), QColor(color))
    painter.end()
    return QIcon(pixmap)


def _arrow(painter, x, y, angle_deg, size, color):
    angle = math.radians(angle_deg)
    dx = math.cos(angle)
    dy = math.sin(angle)
    px = -dy
    py = dx
    tip = QPointF(x, y)
    base_x = x - dx * size
    base_y = y - dy * size
    half = size * 0.55
    left = QPointF(base_x + px * half, base_y + py * half)
    right = QPointF(base_x - px * half, base_y - py * half)
    painter.setPen(Qt.NoPen)
    painter.setBrush(color)
    painter.drawPolygon(QPolygonF([tip, left, right]))


def _triangle(painter, S, color, direction=1):
    if direction >= 0:
        points = [QPointF(S * 0.34, S * 0.24), QPointF(S * 0.34, S * 0.76), QPointF(S * 0.78, S * 0.5)]
    else:
        points = [QPointF(S * 0.66, S * 0.24), QPointF(S * 0.66, S * 0.76), QPointF(S * 0.22, S * 0.5)]
    painter.setPen(Qt.NoPen)
    painter.setBrush(color)
    painter.drawPolygon(QPolygonF(points))


def play_icon(color, size=26):
    def draw(p, S, c):
        _triangle(p, S, c, 1)

    return _make(draw, color, size)


def pause_icon(color, size=26):
    def draw(p, S, c):
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        radius = S * 0.03
        p.drawRoundedRect(QRectF(S * 0.30, S * 0.24, S * 0.14, S * 0.52), radius, radius)
        p.drawRoundedRect(QRectF(S * 0.56, S * 0.24, S * 0.14, S * 0.52), radius, radius)

    return _make(draw, color, size)


def prev_icon(color, size=24):
    def draw(p, S, c):
        _triangle(p, S, c, -1)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(S * 0.16, S * 0.26, S * 0.08, S * 0.48), S * 0.02, S * 0.02)

    return _make(draw, color, size)


def next_icon(color, size=24):
    def draw(p, S, c):
        _triangle(p, S, c, 1)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(S * 0.76, S * 0.26, S * 0.08, S * 0.48), S * 0.02, S * 0.02)

    return _make(draw, color, size)


def stop_icon(color, size=24):
    def draw(p, S, c):
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(S * 0.28, S * 0.28, S * 0.44, S * 0.44), S * 0.06, S * 0.06)

    return _make(draw, color, size)


def shuffle_icon(color, size=22):
    def draw(p, S, c):
        pen = QPen(c, S * 0.075, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        path = QPainterPath()
        path.moveTo(S * 0.16, S * 0.34)
        path.cubicTo(S * 0.42, S * 0.34, S * 0.44, S * 0.66, S * 0.68, S * 0.66)
        path.lineTo(S * 0.76, S * 0.66)
        p.drawPath(path)
        _arrow(p, S * 0.82, S * 0.66, 0, S * 0.11, c)

        path2 = QPainterPath()
        path2.moveTo(S * 0.16, S * 0.66)
        path2.cubicTo(S * 0.42, S * 0.66, S * 0.44, S * 0.34, S * 0.68, S * 0.34)
        path2.lineTo(S * 0.76, S * 0.34)
        p.drawPath(path2)
        _arrow(p, S * 0.82, S * 0.34, 0, S * 0.11, c)

    return _make(draw, color, size)


def repeat_icon(color, size=22, one=False):
    def draw(p, S, c):
        radius = S * 0.28
        center = S * 0.5
        rect = QRectF(center - radius, center - radius, radius * 2, radius * 2)
        path = QPainterPath()
        path.arcMoveTo(rect, 40)
        path.arcTo(rect, 40, 285)
        pen = QPen(c, S * 0.075, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        angle = 325.0
        x = center + radius * math.cos(math.radians(angle))
        y = center - radius * math.sin(math.radians(angle))
        direction = math.degrees(
            math.atan2(-math.cos(math.radians(angle)), -math.sin(math.radians(angle)))
        )
        _arrow(p, x, y, direction, S * 0.12, c)
        if one:
            font = QFont()
            font.setBold(True)
            font.setPixelSize(int(S * 0.30))
            p.setFont(font)
            p.setPen(c)
            p.drawText(QRectF(0, 0, S, S), Qt.AlignCenter, "1")

    return _make(draw, color, size)


def volume_icon(color, size=22, muted=False):
    def draw(p, S, c):
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawPolygon(
            QPolygonF(
                [
                    QPointF(S * 0.14, S * 0.40),
                    QPointF(S * 0.28, S * 0.40),
                    QPointF(S * 0.42, S * 0.24),
                    QPointF(S * 0.42, S * 0.76),
                    QPointF(S * 0.28, S * 0.60),
                    QPointF(S * 0.14, S * 0.60),
                ]
            )
        )
        if muted:
            pen = QPen(c, S * 0.075, Qt.SolidLine, Qt.RoundCap)
            p.setPen(pen)
            p.drawLine(QPointF(S * 0.54, S * 0.38), QPointF(S * 0.78, S * 0.62))
            p.drawLine(QPointF(S * 0.78, S * 0.38), QPointF(S * 0.54, S * 0.62))
            return
        pen = QPen(c, S * 0.07, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        for scale in (0.16, 0.27):
            arc_rect = QRectF(S * 0.46 - scale * S * 0.2, S * 0.5 - scale * S, scale * S * 2.0, scale * S * 2.0)
            path = QPainterPath()
            path.arcMoveTo(arc_rect, -55)
            path.arcTo(arc_rect, -55, 110)
            p.drawPath(path)

    return _make(draw, color, size)


def gear_icon(color, size=22):
    def draw(p, S, c):
        center = S * 0.5
        outer = S * 0.25
        path = QPainterPath()
        path.setFillRule(Qt.OddEvenFill)
        path.addEllipse(QPointF(center, center), outer, outer)
        path.addEllipse(QPointF(center, center), S * 0.11, S * 0.11)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.fillPath(path, c)
        p.save()
        p.translate(center, center)
        for i in range(8):
            p.save()
            p.rotate(45 * i)
            p.drawRoundedRect(
                QRectF(-S * 0.045, -S * 0.34, S * 0.09, S * 0.11),
                S * 0.02,
                S * 0.02,
            )
            p.restore()
        p.restore()

    return _make(draw, color, size)


def plus_icon(color, size=20):
    def draw(p, S, c):
        pen = QPen(c, S * 0.10, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(S * 0.5, S * 0.22), QPointF(S * 0.5, S * 0.78))
        p.drawLine(QPointF(S * 0.22, S * 0.5), QPointF(S * 0.78, S * 0.5))

    return _make(draw, color, size)


def refresh_icon(color, size=20):
    return repeat_icon(color, size)


def music_note_icon(color, size=22):
    def draw(p, S, c):
        pen = QPen(c, S * 0.06, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(S * 0.62, S * 0.22), QPointF(S * 0.62, S * 0.68))
        p.drawLine(QPointF(S * 0.62, S * 0.22), QPointF(S * 0.38, S * 0.28))
        p.drawLine(QPointF(S * 0.38, S * 0.28), QPointF(S * 0.38, S * 0.72))
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(S * 0.30, S * 0.74), S * 0.11, S * 0.09)
        p.drawEllipse(QPointF(S * 0.54, S * 0.70), S * 0.11, S * 0.09)

    return _make(draw, color, size)


def usb_icon(color, size=20):
    def draw(p, S, c):
        pen = QPen(c, S * 0.07, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(S * 0.33, S * 0.32, S * 0.34, S * 0.46), S * 0.05, S * 0.05)
        p.drawLine(QPointF(S * 0.42, S * 0.32), QPointF(S * 0.42, S * 0.20))
        p.drawLine(QPointF(S * 0.58, S * 0.32), QPointF(S * 0.58, S * 0.20))
        p.drawLine(QPointF(S * 0.42, S * 0.20), QPointF(S * 0.58, S * 0.20))
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(S * 0.50, S * 0.64), S * 0.045, S * 0.045)

    return _make(draw, color, size)


def youtube_icon(color, size=20):
    def draw(p, S, c):
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(
            QRectF(S * 0.12, S * 0.26, S * 0.76, S * 0.48), S * 0.16, S * 0.16
        )
        p.setCompositionMode(QPainter.CompositionMode_Clear)
        p.drawPolygon(
            QPolygonF(
                [
                    QPointF(S * 0.43, S * 0.37),
                    QPointF(S * 0.43, S * 0.63),
                    QPointF(S * 0.66, S * 0.50),
                ]
            )
        )
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)

    return _make(draw, color, size)


def dots_icon(color, size=20):
    def draw(p, S, c):
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        for y in (0.28, 0.50, 0.72):
            p.drawEllipse(QPointF(S * 0.5, S * y), S * 0.065, S * 0.065)

    return _make(draw, color, size)


def playlist_icon(color, size=20):
    def draw(p, S, c):
        pen = QPen(c, S * 0.07, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(S * 0.24, S * 0.32), QPointF(S * 0.66, S * 0.32))
        p.drawLine(QPointF(S * 0.24, S * 0.50), QPointF(S * 0.66, S * 0.50))
        p.drawLine(QPointF(S * 0.24, S * 0.68), QPointF(S * 0.50, S * 0.68))
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(S * 0.66, S * 0.70), S * 0.09, S * 0.08)

    return _make(draw, color, size)


def fullscreen_icon(color, size=22):
    def draw(p, S, c):
        pen = QPen(c, S * 0.075, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        m = S * 0.20
        n = S * 0.36
        p.drawLine(QPointF(m, n), QPointF(m, m))
        p.drawLine(QPointF(m, m), QPointF(n, m))
        p.drawLine(QPointF(S - m, n), QPointF(S - m, m))
        p.drawLine(QPointF(S - m, m), QPointF(S - n, m))
        p.drawLine(QPointF(m, S - n), QPointF(m, S - m))
        p.drawLine(QPointF(m, S - m), QPointF(n, S - m))
        p.drawLine(QPointF(S - m, S - n), QPointF(S - m, S - m))
        p.drawLine(QPointF(S - m, S - m), QPointF(S - n, S - m))

    return _make(draw, color, size)


def subtitles_icon(color, size=22):
    def draw(p, S, c):
        pen = QPen(c, S * 0.07, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(S * 0.14, S * 0.26, S * 0.72, S * 0.46), S * 0.07, S * 0.07)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(S * 0.24, S * 0.44, S * 0.22, S * 0.07), S * 0.02, S * 0.02)
        p.drawRoundedRect(QRectF(S * 0.52, S * 0.44, S * 0.24, S * 0.07), S * 0.02, S * 0.02)
        p.drawRoundedRect(QRectF(S * 0.24, S * 0.58, S * 0.38, S * 0.07), S * 0.02, S * 0.02)

    return _make(draw, color, size)


def folder_icon(color, size=20):
    def draw(p, S, c):
        pen = QPen(c, S * 0.07, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        path = QPainterPath()
        path.moveTo(S * 0.14, S * 0.30)
        path.lineTo(S * 0.40, S * 0.30)
        path.lineTo(S * 0.48, S * 0.38)
        path.lineTo(S * 0.86, S * 0.38)
        path.lineTo(S * 0.86, S * 0.74)
        path.lineTo(S * 0.14, S * 0.74)
        path.closeSubpath()
        p.drawPath(path)

    return _make(draw, color, size)


def link_icon(color, size=20):
    def draw(p, S, c):
        pen = QPen(c, S * 0.075, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(S * 0.14, S * 0.42, S * 0.30, S * 0.16), S * 0.08, S * 0.08)
        p.drawRoundedRect(QRectF(S * 0.56, S * 0.42, S * 0.30, S * 0.16), S * 0.08, S * 0.08)
        p.drawLine(QPointF(S * 0.40, S * 0.50), QPointF(S * 0.60, S * 0.50))

    return _make(draw, color, size)


def torrent_icon(color, size=20):
    def draw(p, S, c):
        pen = QPen(c, S * 0.075, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(S * 0.5, S * 0.5), S * 0.34, S * 0.34)
        p.drawLine(QPointF(S * 0.5, S * 0.50), QPointF(S * 0.5, S * 0.24))
        p.drawLine(QPointF(S * 0.5, S * 0.50), QPointF(S * 0.74, S * 0.62))
        p.drawLine(QPointF(S * 0.5, S * 0.50), QPointF(S * 0.26, S * 0.62))

    return _make(draw, color, size)


def speaker_icon(color, size=22):
    return volume_icon(color, size)
