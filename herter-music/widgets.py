"""Кастомні віджети: обкладинка, еквалайзер, слайдери, список треків."""

import math
import random

from PyQt5.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PyQt5.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt5.QtWidgets import (
    QSlider,
    QStyle,
    QStyledItemDelegate,
    QWidget,
)

from library import fmt_duration


class AlbumArtView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(190)
        self._source = None
        self._letter = "♪"
        self._scaled = None
        self._scaled_key = None
        self._accent = QColor("#7C5CFF")
        self._accent2 = QColor("#22D3EE")
        self._border = QColor(255, 255, 255, 30)

    def sizeHint(self):
        return QSize(260, 260)

    def set_colors(self, accent, accent2, border):
        self._accent = QColor(accent)
        self._accent2 = QColor(accent2)
        self._border = QColor(border)
        self.update()

    def set_cover(self, pixmap, letter="♪"):
        self._source = pixmap
        self._letter = (letter or "♪")[:2]
        self._scaled = None
        self._scaled_key = None
        self.update()

    def _scaled_source(self, width, height):
        if self._source is None:
            return None
        key = (width, height, self._source.cacheKey())
        if self._scaled is not None and self._scaled_key == key:
            return self._scaled
        scale = max(width / max(1, self._source.width()), height / max(1, self._source.height()))
        target_w = max(1, int(round(self._source.width() * scale)))
        target_h = max(1, int(round(self._source.height() * scale)))
        scaled = self._source.scaled(target_w, target_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        x = max(0, (scaled.width() - width) // 2)
        y = max(0, (scaled.height() - height) // 2)
        cropped = scaled.copy(x, y, min(width, scaled.width()), min(height, scaled.height()))
        self._scaled = cropped
        self._scaled_key = key
        return cropped

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        width = self.width()
        height = self.height()
        radius = 18.0
        rect = QRectF(0.5, 0.5, width - 1.0, height - 1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        painter.setClipPath(path)

        pixmap = self._scaled_source(width, height)
        if pixmap is not None:
            painter.drawPixmap(0, 0, pixmap)
        else:
            gradient = QLinearGradient(0, 0, width, height)
            gradient.setColorAt(0.0, self._accent)
            gradient.setColorAt(1.0, self._accent2)
            painter.fillPath(path, gradient)

            overlay = QRadialGradient(width * 0.3, height * 0.25, max(width, height) * 0.9)
            overlay.setColorAt(0.0, QColor(255, 255, 255, 40))
            overlay.setColorAt(0.6, QColor(0, 0, 0, 10))
            overlay.setColorAt(1.0, QColor(0, 0, 0, 70))
            painter.fillPath(path, overlay)

            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 26), 1.2))
            radius_ring = min(width, height) * 0.30
            painter.drawEllipse(
                QPointF(width / 2.0, height / 2.0),
                radius_ring * 1.35,
                radius_ring * 1.35,
            )
            painter.drawEllipse(
                QPointF(width / 2.0, height / 2.0),
                radius_ring,
                radius_ring,
            )

            font = QFont(self.font())
            font.setBold(True)
            font.setPixelSize(int(min(width, height) * 0.42))
            painter.setFont(font)
            painter.setPen(QColor(255, 255, 255, 225))
            painter.drawText(rect, Qt.AlignCenter, self._letter or "♪")

        painter.setClipping(False)
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(self._border, 1.0))
        painter.drawRoundedRect(rect, radius, radius)
        painter.end()


class EqualizerBars(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(46)
        self.setMaximumHeight(70)
        self._count = 26
        self._heights = [0.06] * self._count
        self._active = False
        self._phase = 0.0
        self._accent = QColor("#7C5CFF")
        self._accent2 = QColor("#22D3EE")
        self._timer = QTimer(self)
        self._timer.setInterval(45)
        self._timer.timeout.connect(self._tick)

    def set_colors(self, accent, accent2):
        self._accent = QColor(accent)
        self._accent2 = QColor(accent2)
        self.update()

    def set_active(self, active):
        self._active = bool(active)
        if self._active and not self._timer.isActive():
            self._timer.start()

    def _tick(self):
        self._phase += 0.22
        changed = False
        for index in range(self._count):
            if self._active:
                wave = 0.5 + 0.5 * math.sin(self._phase + index * 0.55)
                noise = random.random()
                target = 0.12 + 0.88 * (wave * 0.55 + noise * 0.45)
            else:
                target = 0.055
            current = self._heights[index]
            updated = current + (target - current) * (0.35 if self._active else 0.18)
            if abs(updated - current) > 0.002:
                changed = True
            self._heights[index] = updated
        if self._active:
            self.update()
        elif changed:
            self.update()
        else:
            self._timer.stop()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        width = self.width()
        height = self.height()
        if width <= 4 or height <= 4:
            painter.end()
            return
        count = self._count
        gap = 3.0
        bar_width = max(2.0, (width - gap * (count - 1)) / count)
        gradient = QLinearGradient(0, height, 0, 0)
        gradient.setColorAt(0.0, self._accent)
        gradient.setColorAt(1.0, self._accent2)
        painter.setPen(Qt.NoPen)
        painter.setBrush(gradient)
        for index in range(count):
            value = self._heights[index]
            bar_height = max(3.0, value * height)
            x = index * (bar_width + gap)
            rect = QRectF(x, height - bar_height, bar_width, bar_height)
            painter.drawRoundedRect(rect, bar_width / 2.0, bar_width / 2.0)
        painter.end()


class ClickSlider(QSlider):
    def __init__(self, orientation=Qt.Horizontal, parent=None):
        super().__init__(orientation, parent)
        self._dragging = False

    def _value_at(self, pos):
        if self.orientation() == Qt.Horizontal:
            position = pos.x()
            span = max(1, self.width())
        else:
            position = pos.y()
            span = max(1, self.height())
        return QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), position, span)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._dragging = True
            value = self._value_at(event.pos())
            self.setValue(value)
            self.sliderPressed.emit()
            self.sliderMoved.emit(value)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging:
            value = self._value_at(event.pos())
            self.setValue(value)
            self.sliderMoved.emit(value)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging and event.button() == Qt.LeftButton:
            self._dragging = False
            value = self._value_at(event.pos())
            self.setValue(value)
            self.sliderReleased.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class TrackDelegate(QStyledItemDelegate):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.accent = QColor("#7C5CFF")
        self.text = QColor("#eef1f8")
        self.muted = QColor("#8a91a6")
        self.playing_path = None
        self.cover_provider = None

    def set_colors(self, accent, text, muted):
        self.accent = QColor(accent)
        self.text = QColor(text)
        self.muted = QColor(muted)

    def sizeHint(self, option, index):
        return QSize(200, 58)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)

        rect = QRectF(option.rect).adjusted(4, 3, -4, -3)
        data = index.data(Qt.UserRole) or {}
        playing = data.get("path") == self.playing_path
        selected = bool(option.state & QStyle.State_Selected)
        hovered = bool(option.state & QStyle.State_MouseOver)

        if selected or hovered:
            background = QColor(self.accent)
            background.setAlpha(40 if selected else 18)
            painter.setPen(Qt.NoPen)
            painter.setBrush(background)
            painter.drawRoundedRect(rect, 12, 12)

        if playing:
            painter.setPen(Qt.NoPen)
            painter.setBrush(self.accent)
            painter.drawRoundedRect(
                QRectF(rect.left() + 6, rect.top() + 13, 3.5, rect.height() - 26),
                1.75,
                1.75,
            )

        base_size = option.font.pointSizeF()
        if base_size <= 0:
            base_size = 10.0
        small_font = QFont(option.font)
        small_font.setPointSizeF(max(7.5, base_size - 1.0))
        title_font = QFont(option.font)
        title_font.setWeight(QFont.DemiBold)
        title_font.setPointSizeF(base_size + 0.5)

        number_width = 26
        painter.setFont(small_font)
        painter.setPen(self.accent if playing else self.muted)
        painter.drawText(
            QRectF(rect.left() + 8, rect.top(), number_width, rect.height()),
            Qt.AlignVCenter | Qt.AlignLeft,
            "%02d" % (index.row() + 1),
        )

        cover_size = 38.0
        cover_x = rect.left() + 40
        cover_y = rect.center().y() - cover_size / 2.0
        cover_rect = QRectF(cover_x, cover_y, cover_size, cover_size)
        cover = None
        if callable(self.cover_provider):
            try:
                cover = self.cover_provider(data)
            except Exception:  # noqa: BLE001
                cover = None
        painter.save()
        cover_path = QPainterPath()
        cover_path.addRoundedRect(cover_rect, 9, 9)
        painter.setClipPath(cover_path)
        if cover is not None and not cover.isNull():
            scaled = cover.scaled(
                int(cover_size),
                int(cover_size),
                Qt.KeepAspectRatioByExpanding,
                Qt.SmoothTransformation,
            )
            offset_x = max(0, (scaled.width() - int(cover_size)) // 2)
            offset_y = max(0, (scaled.height() - int(cover_size)) // 2)
            painter.drawPixmap(
                int(cover_x),
                int(cover_y),
                scaled.copy(
                    offset_x,
                    offset_y,
                    int(cover_size),
                    int(cover_size),
                ),
            )
        else:
            gradient = QLinearGradient(
                cover_x, cover_y, cover_x + cover_size, cover_y + cover_size
            )
            gradient.setColorAt(0.0, QColor(self.accent))
            gradient.setColorAt(1.0, self.accent.darker(155))
            painter.fillPath(cover_path, gradient)
            letter_font = QFont(option.font)
            letter_font.setWeight(QFont.Bold)
            letter_font.setPixelSize(18)
            painter.setFont(letter_font)
            painter.setPen(QColor(255, 255, 255, 220))
            letter = (data.get("title") or data.get("artist") or "♪").strip()
            painter.drawText(cover_rect, Qt.AlignCenter, (letter[:1] or "♪").upper())
        painter.restore()

        left = cover_x + cover_size + 10
        duration_text = fmt_duration(data.get("duration") or 0)
        duration_width = max(
            48,
            QFontMetrics(small_font).boundingRect(duration_text).width() + 4,
        )
        right = rect.right() - duration_width - 14
        available = max(10, right - left)

        title = data.get("title") or ""
        album = data.get("album") or ""
        artist = data.get("artist") or ""
        subtitle = artist
        if album:
            subtitle = (artist + " • " + album) if artist else album

        painter.setFont(title_font)
        painter.setPen(self.accent if playing else self.text)
        title = QFontMetrics(title_font).elidedText(title, Qt.ElideRight, int(available))
        painter.drawText(
            QRectF(left, rect.top() + 7, available, rect.height() / 2 - 4),
            Qt.AlignVCenter | Qt.AlignLeft,
            title,
        )

        painter.setFont(small_font)
        painter.setPen(self.muted)
        subtitle = QFontMetrics(small_font).elidedText(subtitle, Qt.ElideRight, int(available))
        painter.drawText(
            QRectF(left, rect.center().y() + 2, available, rect.height() / 2 - 6),
            Qt.AlignVCenter | Qt.AlignLeft,
            subtitle,
        )

        painter.setFont(small_font)
        painter.setPen(self.muted)
        painter.drawText(
            QRectF(rect.right() - duration_width - 4, rect.top(), duration_width, rect.height()),
            Qt.AlignVCenter | Qt.AlignRight,
            duration_text,
        )
        painter.restore()
