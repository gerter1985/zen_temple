"""Компактний міні-плеєр у куті екрана, що з'являється при згортанні вікна."""

import math

from PyQt5.QtCore import QElapsedTimer, QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QColor,
    QCursor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt5.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from icons import next_icon, pause_icon, play_icon, prev_icon
from library import fmt_duration


def _expand_icon(color, size=15):
    actual = size * 2
    pixmap = QPixmap(actual, actual)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(QPen(QColor(color), actual * 0.12, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    margin = actual * 0.26
    arm = actual * 0.22
    painter.drawLine(
        QPointF(margin + arm, margin), QPointF(actual - margin, margin)
    )
    painter.drawLine(
        QPointF(actual - margin, margin), QPointF(actual - margin, margin + arm)
    )
    painter.drawLine(
        QPointF(margin, actual - margin - arm), QPointF(margin, actual - margin)
    )
    painter.drawLine(
        QPointF(margin, actual - margin),
        QPointF(margin + arm, actual - margin),
    )
    painter.end()
    return QIcon(pixmap)


def _close_icon(color, size=15):
    actual = size * 2
    pixmap = QPixmap(actual, actual)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(QPen(QColor(color), actual * 0.12, Qt.SolidLine, Qt.RoundCap))
    margin = actual * 0.30
    painter.drawLine(QPointF(margin, margin), QPointF(actual - margin, actual - margin))
    painter.drawLine(QPointF(actual - margin, margin), QPointF(margin, actual - margin))
    painter.end()
    return QIcon(pixmap)


class MiniVinyl(QWidget):
    """Маленька вінілова пластинка, що обертається під час відтворення."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(84, 84)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        self._angle = 0.0
        self._speed = 0.0
        self._playing = False
        self._cover = None
        self._scaled = None
        self._scaled_d = -1
        self._placeholder = "♪"
        self._accent = QColor("#7C5CFF")
        self._accent2 = QColor("#22D3EE")

        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def set_playing(self, playing):
        self._playing = bool(playing)
        if self._playing and not self._timer.isActive():
            self._clock.restart()
            self._timer.start()

    def set_colors(self, accent, accent2):
        self._accent = QColor(accent)
        self._accent2 = QColor(accent2)
        self.update()

    def set_cover(self, pixmap, placeholder="♪"):
        self._cover = pixmap
        self._scaled = None
        self._scaled_d = -1
        self._placeholder = (placeholder or "♪")[:2]
        self.update()

    def _tick(self):
        dt = self._clock.restart() / 1000.0
        if dt <= 0:
            return
        dt = min(dt, 0.1)

        target = 198.0 if self._playing else 0.0
        difference = target - self._speed
        rate = (760.0 if target > self._speed else 540.0) * dt
        if abs(difference) <= rate:
            self._speed = target
        else:
            self._speed += math.copysign(rate, difference)

        if self._speed:
            self._angle = (self._angle + self._speed * dt) % 360.0

        self.update()

        if not self._playing and self._speed == 0.0:
            self._timer.stop()

    def _label_pixmap(self, diameter):
        if self._cover is None:
            return None
        diameter = max(2, int(diameter))
        if self._scaled is not None and self._scaled_d == diameter:
            return self._scaled
        scaled = self._cover.scaled(
            diameter, diameter, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
        )
        if scaled.width() != diameter or scaled.height() != diameter:
            x = max(0, (scaled.width() - diameter) // 2)
            y = max(0, (scaled.height() - diameter) // 2)
            scaled = scaled.copy(x, y, diameter, diameter)
        scaled.setDevicePixelRatio(self.devicePixelRatioF())
        self._scaled = scaled
        self._scaled_d = diameter
        return scaled

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        radius = min(self.width(), self.height()) * 0.44

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 60))
        painter.drawEllipse(QPointF(cx, cy + radius * 0.08), radius * 1.06, radius * 1.06)

        disc = QRadialGradient(cx - radius * 0.3, cy - radius * 0.32, radius * 1.3)
        disc.setColorAt(0.0, QColor("#22232b"))
        disc.setColorAt(0.55, QColor("#111318"))
        disc.setColorAt(1.0, QColor("#050507"))
        painter.setBrush(disc)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        painter.setBrush(Qt.NoBrush)
        inner = radius * 0.42
        groove = inner
        index = 0
        while groove < radius * 0.97:
            alpha = 18 if index % 3 == 0 else 9
            painter.setPen(QPen(QColor(255, 255, 255, alpha), 0.8))
            painter.drawEllipse(QPointF(cx, cy), groove, groove)
            groove += max(2.0, radius * 0.06)
            index += 1

        painter.save()
        painter.translate(cx, cy)
        painter.rotate(self._angle)
        label_radius = radius * 0.40
        diameter = int(label_radius * 2)
        pixmap = self._label_pixmap(diameter)

        clip = QPainterPath()
        clip.addEllipse(QPointF(0, 0), label_radius, label_radius)
        painter.setClipPath(clip)

        if pixmap is not None:
            painter.drawPixmap(QPointF(-label_radius, -label_radius), pixmap)
        else:
            gradient = QRadialGradient(-label_radius * 0.4, -label_radius * 0.4, label_radius * 1.7)
            gradient.setColorAt(0.0, self._accent2)
            gradient.setColorAt(1.0, self._accent)
            painter.setPen(Qt.NoPen)
            painter.setBrush(gradient)
            painter.drawEllipse(QPointF(0, 0), label_radius, label_radius)
            painter.setPen(QColor(255, 255, 255, 220))
            font = painter.font()
            font.setBold(True)
            font.setPixelSize(max(10, int(label_radius * 0.95)))
            painter.setFont(font)
            painter.drawText(
                QRectF(-label_radius, -label_radius, label_radius * 2, label_radius * 2),
                Qt.AlignCenter,
                self._placeholder or "♪",
            )
        painter.restore()

        painter.save()
        sheen_clip = QPainterPath()
        sheen_clip.addEllipse(QPointF(cx, cy), radius, radius)
        painter.setClipPath(sheen_clip)
        sheen = QRadialGradient(cx - radius * 0.4, cy - radius * 0.45, radius * 1.1)
        sheen.setColorAt(0.0, QColor(255, 255, 255, 50))
        sheen.setColorAt(0.4, QColor(255, 255, 255, 12))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(sheen)
        painter.drawEllipse(QPointF(cx, cy), radius, radius)
        painter.restore()

        spindle = radius * 0.055
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#e8eaf0"))
        painter.drawEllipse(QPointF(cx, cy), spindle, spindle)
        painter.setBrush(QColor("#15171d"))
        painter.drawEllipse(QPointF(cx, cy), spindle * 0.4, spindle * 0.4)
        painter.end()


class MiniPlayer(QWidget):
    """Нерухоме маленьке вікно-плеєр у правому верхньому куті екрана."""

    playRequested = pyqtSignal()
    nextRequested = pyqtSignal()
    prevRequested = pyqtSignal()
    restoreRequested = pyqtSignal()
    closeRequested = pyqtSignal()

    WIDTH = 408
    HEIGHT = 118

    def __init__(self, colors, parent=None):
        super().__init__(
            parent,
            Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setWindowTitle("Herter Music")
        self.setFixedSize(self.WIDTH, self.HEIGHT)

        self._colors = dict(colors)
        self._surface = QColor(colors.get("surface", "#151821"))
        self._border = QColor(colors.get("border", "#242938"))
        self._accent = QColor(colors.get("accent", "#7C5CFF"))
        self._text = QColor(colors.get("text", "#eef1f8"))
        self._muted = QColor(colors.get("muted", "#8a91a6"))

        self._title_full = "Herter Music"
        self._sub_full = "Нічого не грає"
        self._info_width = 182
        self._position = 0.0
        self._duration = 0.0
        self._playing = False
        self._drag_offset = None

        self._build_ui()
        self.set_colors(colors)
        self.set_times(0.0, 0.0)

    # ------------------------------------------------------------------ ui
    def _build_ui(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(14, 12, 12, 12)
        outer.setSpacing(10)

        self.vinyl = MiniVinyl(self)
        outer.addWidget(self.vinyl, 0, Qt.AlignVCenter)

        info = QWidget(self)
        info.setFixedWidth(self._info_width)
        info.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        info_layout = QVBoxLayout(info)
        info_layout.setContentsMargins(0, 0, 0, 0)
        info_layout.setSpacing(1)
        info_layout.addStretch(1)

        self.title_label = QLabel("Herter Music", info)
        self.title_label.setObjectName("MiniTitle")
        self.title_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.sub_label = QLabel("Нічого не грає", info)
        self.sub_label.setObjectName("MiniSub")
        self.sub_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.time_label = QLabel("0:00 / 0:00", info)
        self.time_label.setObjectName("MiniTime")
        self.time_label.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        info_layout.addWidget(self.title_label)
        info_layout.addWidget(self.sub_label)
        info_layout.addSpacing(4)
        info_layout.addWidget(self.time_label)
        info_layout.addStretch(1)
        outer.addWidget(info, 0, Qt.AlignVCenter)

        outer.addStretch(1)

        controls = QWidget(self)
        controls_layout = QVBoxLayout(controls)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.setSpacing(4)

        top_row = QHBoxLayout()
        top_row.setSpacing(2)
        top_row.addStretch(1)
        self.btn_expand = self._make_button(
            self, "MiniBtn", "Повернути вікно", 22, 14, self.restoreRequested.emit
        )
        self.btn_close = self._make_button(
            self, "MiniBtn", "Згорнути в лоток", 22, 14, self.closeRequested.emit
        )
        top_row.addWidget(self.btn_expand)
        top_row.addWidget(self.btn_close)
        controls_layout.addLayout(top_row)

        play_row = QHBoxLayout()
        play_row.setSpacing(4)
        self.btn_prev = self._make_button(
            self, "MiniBtn", "Попередній трек", 30, 22, self.prevRequested.emit
        )
        self.btn_play = self._make_button(
            self, "MiniPlay", "Пауза / відтворити", 38, 28, self.playRequested.emit
        )
        self.btn_next = self._make_button(
            self, "MiniBtn", "Наступний трек", 30, 22, self.nextRequested.emit
        )
        play_row.addWidget(self.btn_prev)
        play_row.addWidget(self.btn_play)
        play_row.addWidget(self.btn_next)
        controls_layout.addLayout(play_row)

        outer.addWidget(controls, 0, Qt.AlignVCenter)

    def _make_button(self, parent, object_name, tooltip, box, icon_size, slot):
        button = QToolButton(parent)
        button.setObjectName(object_name)
        button.setToolTip(tooltip)
        button.setCursor(Qt.PointingHandCursor)
        button.setFixedSize(box, box)
        button.setIconSize(QSize(icon_size, icon_size))
        button.setFocusPolicy(Qt.NoFocus)
        button.clicked.connect(lambda _checked=False, handler=slot: handler())
        return button

    # -------------------------------------------------------------- styling
    def _rebuild_style(self):
        accent = self._accent.name()
        accent2 = self._colors.get("accent2", accent)
        self.setStyleSheet(
            """
QToolButton#MiniBtn {
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 0;
}
QToolButton#MiniBtn:hover { background: rgba(255, 255, 255, 28); }
QToolButton#MiniBtn:pressed { background: rgba(255, 255, 255, 46); }
QToolButton#MiniPlay {
    background: %s;
    border: none;
    border-radius: 19px;
    padding: 0;
}
QToolButton#MiniPlay:hover { background: %s; }
QLabel#MiniTitle { background: transparent; color: %s; font-size: 13px; font-weight: 700; }
QLabel#MiniSub { background: transparent; color: %s; font-size: 11px; }
QLabel#MiniTime { background: transparent; color: %s; font-size: 11px; }
"""
            % (accent, accent2, self._text.name(), self._muted.name(), self._muted.name())
        )

    def set_colors(self, colors):
        self._colors = dict(colors)
        self._surface = QColor(colors.get("surface", "#151821"))
        self._border = QColor(colors.get("border", "#242938"))
        self._accent = QColor(colors.get("accent", "#7C5CFF"))
        self._text = QColor(colors.get("text", "#eef1f8"))
        self._muted = QColor(colors.get("muted", "#8a91a6"))

        self.vinyl.set_colors(self._accent, colors.get("accent2", "#22D3EE"))
        self.btn_prev.setIcon(prev_icon(self._text.name(), 22))
        self.btn_next.setIcon(next_icon(self._text.name(), 22))
        self.btn_expand.setIcon(_expand_icon(self._muted.name(), 14))
        self.btn_close.setIcon(_close_icon(self._muted.name(), 14))
        self._update_play_icon()
        self._rebuild_style()
        self.update()

    def _update_play_icon(self):
        on_accent = self._colors.get("on_accent", "#ffffff")
        self.btn_play.setIcon(
            (pause_icon(on_accent, 28) if self._playing else play_icon(on_accent, 28))
        )

    # ---------------------------------------------------------------- state
    def set_track(self, title, subtitle):
        self._title_full = (title or "Herter Music").strip() or "Herter Music"
        self._sub_full = (subtitle or "").strip()
        self._refresh_labels()

    def _refresh_labels(self):
        width = max(24, self._info_width)
        metrics = self.title_label.fontMetrics()
        self.title_label.setText(
            metrics.elidedText(self._title_full, Qt.ElideRight, width)
        )
        self.sub_label.setText(
            metrics.elidedText(self._sub_full, Qt.ElideRight, width)
        )

    def set_cover(self, pixmap, placeholder="♪"):
        self.vinyl.set_cover(pixmap, placeholder)

    def set_times(self, position, duration):
        self._position = max(0.0, float(position or 0.0))
        self._duration = max(0.0, float(duration or 0.0))
        total = fmt_duration(self._duration)
        current = fmt_duration(min(self._position, self._duration) if self._duration else self._position)
        self.time_label.setText("%s / %s" % (current, total))
        self.update()

    def set_playing(self, playing):
        self._playing = bool(playing)
        self.vinyl.set_playing(self._playing)
        self._update_play_icon()

    # ------------------------------------------------------------- geometry
    def show_top_right(self, screen=None):
        if screen is None:
            screen = QApplication.screenAt(QCursor.pos())
            if screen is None:
                screen = QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            margin = 18
            x = area.right() - self.width() - margin + 1
            y = area.top() + margin
            self.move(x, y)
        self.show()
        self.raise_()

    # --------------------------------------------------------------- events
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.restoreRequested.emit()
            return
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, 16.0, 16.0)

        background = QColor(self._surface)
        background.setAlpha(246)
        painter.fillPath(path, background)

        border = QColor(self._border)
        border.setAlpha(220)
        painter.setPen(QPen(border, 1.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(path)

        painter.save()
        painter.setClipPath(path)
        track = QRectF(rect.left(), rect.bottom() - 4.0, rect.width(), 4.0)
        track_color = QColor(self._border)
        track_color.setAlpha(200)
        painter.fillRect(track, track_color)
        if self._duration > 0.0:
            ratio = min(1.0, max(0.0, self._position / self._duration))
            if ratio > 0.0:
                fill = QRectF(track.left(), track.top(), track.width() * ratio, track.height())
                painter.fillRect(fill, self._accent)
        painter.restore()
        painter.end()
