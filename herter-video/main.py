#!/usr/bin/env python3
"""Herter Video — всеїдний відеопрогравач для Herter OS."""

import json
import os
import random
import sys
import time

from PyQt5.QtCore import QPoint, QRect, QSettings, QSize, Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPixmap,
    QPolygonF,
)
from PyQt5.QtCore import QPointF
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

import catalog
from catalog import (
    LinkFetchTask,
    ResolveTask,
    ScanTask,
    ThumbnailTask,
    fmt_duration,
    fmt_size,
    is_direct_video_url,
    thumbnail_path,
)
from icons import (
    dots_icon,
    folder_icon,
    fullscreen_icon,
    gear_icon,
    link_icon,
    next_icon,
    pause_icon,
    play_icon,
    plus_icon,
    prev_icon,
    refresh_icon,
    stop_icon,
    subtitles_icon,
    torrent_icon,
    volume_icon,
    youtube_icon,
)
from theme import ACCENTS, THEME_NAMES, build_qss, theme_colors
from torrent_engine import (
    TorrentSession,
    install_webtorrent,
    webtorrent_installed,
)
from vhs import VhsAnimation
from video_engine import VideoEngine

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

if os.name == "nt":
    CONFIG_DIR = os.path.join(
        os.environ.get("APPDATA") or os.path.expanduser("~"), "Herter Video"
    )
else:
    CONFIG_DIR = os.path.expanduser("~/.config/herter-video")

CACHE_PATH = os.path.join(CONFIG_DIR, "videos.json")
LINKS_PATH = os.path.join(CONFIG_DIR, "links.json")
TORRENTS_PATH = os.path.join(CONFIG_DIR, "torrents.json")
COVERS_DIR = os.path.join(CONFIG_DIR, "covers")
TORRENT_DIR = os.path.join(CONFIG_DIR, "torrents-data")
SETTINGS_PATH = os.path.join(CONFIG_DIR, "settings.ini")

DEFAULTS = {
    "ui/theme": "dark",
    "ui/accent": "pink",
    "player/volume": 80,
    "player/speed": 1.0,
    "library/folder": os.path.expanduser("~/Videos"),
}

SPEEDS = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]


def _ensure_dir(path):
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        pass


def _load_json(path, key):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return []
    value = data.get(key) if isinstance(data, dict) else data
    return value if isinstance(value, list) else []


def _save_json(path, key, value):
    _ensure_dir(os.path.dirname(path))
    try:
        temporary = path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump({key: value}, handle, ensure_ascii=False, indent=2)
        os.replace(temporary, path)
    except OSError:
        pass


def _settings():
    _ensure_dir(CONFIG_DIR)
    return QSettings(SETTINGS_PATH, QSettings.IniFormat)


def _value(settings, key):
    default = DEFAULTS.get(key)
    if isinstance(default, int) and not isinstance(default, bool):
        return settings.value(key, default, type=int)
    if isinstance(default, float):
        return settings.value(key, default, type=float)
    return settings.value(key, default)


class TorrentStartTask(QThread):
    done = pyqtSignal(int, str, str)
    failed = pyqtSignal(int, str)

    def __init__(self, token, session, parent=None):
        super().__init__(parent)
        self.token = token
        self.session = session

    def run(self):
        try:
            url = self.session.start()
            self.done.emit(self.token, url, self.session.name)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(self.token, str(exc))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = _settings()
        self.colors = theme_colors(
            _value(self.settings, "ui/theme"),
            _value(self.settings, "ui/accent"),
        )

        _ensure_dir(CONFIG_DIR)
        _ensure_dir(COVERS_DIR)
        _ensure_dir(TORRENT_DIR)

        self.videos = _load_json(CACHE_PATH, "videos")
        self.links = _load_json(LINKS_PATH, "links")
        self.torrents = _load_json(TORRENTS_PATH, "torrents")
        self.mode = "videos"
        self.view = []
        self.current_item = None
        self.current_index = -1
        self.search_text = ""

        self.engine = None
        self.engine_has_file = False
        self.playing = False
        self.position = 0.0
        self.duration = 0.0
        self.user_seeking = False
        self.tracks = []
        self.volume = _value(self.settings, "player/volume")

        self._scan_task = None
        self._link_task = None
        self._resolve_tasks = {}
        self._thumb_tasks = {}
        self._torrent_session = None
        self._torrent_task = None
        self._play_token = 0
        self._pending_play = None
        self._icon_cache = {}
        self._closing = False

        self.setWindowTitle("Herter Video")
        self.setMinimumSize(1120, 720)
        self.resize(1320, 840)
        self.setAcceptDrops(True)
        self.setWindowIcon(self._load_app_icon())

        geometry = self.settings.value("window/geometry")
        if geometry:
            self.restoreGeometry(geometry)

        self._build_ui()
        self.vhs = VhsAnimation()
        self.vhs.finished.connect(self._on_vhs_finished)
        self._apply_theme()
        self._rebuild_grid()

    # ------------------------------------------------------------- assets
    def _load_app_icon(self):
        path = os.path.join(BASE_DIR, "assets", "icon.svg")
        if os.path.exists(path):
            icon = QIcon(path)
            if not icon.isNull():
                return icon
        return play_icon(self.colors["accent"], 64)

    # ---------------------------------------------------------------- UI
    def _build_ui(self):
        central = QWidget()
        central.setObjectName("Central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 12, 16, 10)
        root.setSpacing(10)

        self.header_widget = QWidget()
        self.header_widget.setLayout(self._build_header())
        root.addWidget(self.header_widget)

        self.modes_widget = QWidget()
        self.modes_widget.setLayout(self._build_modes())
        root.addWidget(self.modes_widget)

        body = QHBoxLayout()
        body.setSpacing(12)
        self._body_layout = body
        self.grid_card = self._build_grid_card()
        self.player_card = self._build_player_card()
        body.addWidget(self.grid_card, 5)
        body.addWidget(self.player_card, 6)
        root.addLayout(body, 1)

        self.controls_bar = self._build_controls()
        root.addWidget(self.controls_bar)
        self._root_layout = root
        self._video_fullscreen = False

    def _build_header(self):
        header = QHBoxLayout()
        header.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(self._load_app_icon().pixmap(36, 36))
        logo.setFixedSize(38, 38)
        header.addWidget(logo)

        titles = QVBoxLayout()
        titles.setSpacing(0)
        title = QLabel("Herter Video")
        title.setObjectName("AppTitle")
        subtitle = QLabel("Відео, посилання та торенти")
        subtitle.setObjectName("AppSub")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles)
        header.addStretch(1)

        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText("Пошук відео…")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(260)
        self.search.textChanged.connect(self._on_search)
        header.addWidget(self.search)

        self.btn_add_folder = QToolButton()
        self.btn_add_folder.setToolTip("Додати папку з відео")
        self.btn_add_folder.setFixedSize(40, 40)
        self.btn_add_folder.setIconSize(QSize(20, 20))
        self.btn_add_folder.clicked.connect(self._add_folder)
        header.addWidget(self.btn_add_folder)

        self.btn_add_file = QToolButton()
        self.btn_add_file.setToolTip("Додати відеофайли")
        self.btn_add_file.setFixedSize(40, 40)
        self.btn_add_file.setIconSize(QSize(20, 20))
        self.btn_add_file.clicked.connect(self._add_files)
        header.addWidget(self.btn_add_file)

        self.btn_add_link = QToolButton()
        self.btn_add_link.setToolTip("Додати посилання (YouTube / сайт)")
        self.btn_add_link.setFixedSize(40, 40)
        self.btn_add_link.setIconSize(QSize(20, 20))
        self.btn_add_link.clicked.connect(self._add_link)
        header.addWidget(self.btn_add_link)

        self.btn_add_torrent = QToolButton()
        self.btn_add_torrent.setToolTip("Додати торент (файл або magnet)")
        self.btn_add_torrent.setFixedSize(40, 40)
        self.btn_add_torrent.setIconSize(QSize(20, 20))
        self.btn_add_torrent.clicked.connect(self._add_torrent)
        header.addWidget(self.btn_add_torrent)

        self.btn_settings = QToolButton()
        self.btn_settings.setToolTip("Налаштування")
        self.btn_settings.setFixedSize(40, 40)
        self.btn_settings.setIconSize(QSize(22, 22))
        self.btn_settings.clicked.connect(self._show_settings_menu)
        header.addWidget(self.btn_settings)
        return header

    def _build_modes(self):
        row = QHBoxLayout()
        row.setSpacing(8)
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_buttons = {}
        for key, label in (
            ("videos", "Відеотека"),
            ("links", "Посилання"),
            ("torrents", "Торенти"),
        ):
            button = QToolButton()
            button.setObjectName("ModeButton")
            button.setCheckable(True)
            button.setText(label)
            button.clicked.connect(lambda _checked=False, m=key: self._set_mode(m))
            self.mode_group.addButton(button)
            self.mode_buttons[key] = button
            row.addWidget(button)
        self.mode_buttons["videos"].setChecked(True)
        row.addStretch(1)
        self.btn_rescan = QToolButton()
        self.btn_rescan.setToolTip("Пересканувати відеотеку")
        self.btn_rescan.setFixedSize(38, 38)
        self.btn_rescan.setIconSize(QSize(19, 19))
        self.btn_rescan.clicked.connect(self._rescan)
        row.addWidget(self.btn_rescan)
        return row

    def _build_grid_card(self):
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        head = QHBoxLayout()
        self.section_label = QLabel("Відеотека")
        self.section_label.setObjectName("SectionTitle")
        self.count_label = QLabel("0")
        self.count_label.setObjectName("Tiny")
        head.addWidget(self.section_label)
        head.addWidget(self.count_label)
        head.addStretch(1)
        layout.addLayout(head)

        self.grid = QListWidget()
        self.grid.setObjectName("VideoGrid")
        self.grid.setViewMode(QListWidget.IconMode)
        self.grid.setIconSize(QSize(216, 122))
        self.grid.setGridSize(QSize(232, 190))
        self.grid.setResizeMode(QListWidget.Adjust)
        self.grid.setMovement(QListWidget.Static)
        self.grid.setSpacing(6)
        self.grid.setWordWrap(True)
        self.grid.setUniformItemSizes(True)
        self.grid.setSelectionMode(QAbstractItemView.SingleSelection)
        self.grid.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.grid.itemDoubleClicked.connect(self._on_item_activated)
        self.grid.itemClicked.connect(self._on_item_clicked)
        self.grid.setContextMenuPolicy(Qt.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self._grid_context_menu)
        layout.addWidget(self.grid, 1)

        hint = QLabel(
            "Подвійний клік — відтворити. Перетягни файли, папки, посилання "
            "або .torrent у вікно."
        )
        hint.setObjectName("Tiny")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    def _build_player_card(self):
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self.surface = QFrame()
        self.surface.setObjectName("VideoSurface")
        self.surface.setAttribute(Qt.WA_NativeWindow, True)
        self.surface.setAttribute(Qt.WA_DontCreateNativeAncestors, True)
        self.surface.setMinimumSize(360, 220)
        self.surface.setSizePolicy(
            self.surface.sizePolicy().horizontalPolicy(),
            self.surface.sizePolicy().verticalPolicy(),
        )
        layout.addWidget(self.surface, 1)

        self.now_title = QLabel("Обери відео")
        self.now_title.setObjectName("NowTitle")
        self.now_title.setWordWrap(True)
        layout.addWidget(self.now_title)

        self.now_sub = QLabel("Бібліотека порожня")
        self.now_sub.setObjectName("NowSub")
        self.now_sub.setWordWrap(True)
        layout.addWidget(self.now_sub)

        chips = QHBoxLayout()
        self.chip_format = QLabel("")
        self.chip_res = QLabel("")
        self.chip_size = QLabel("")
        for chip in (self.chip_format, self.chip_res, self.chip_size):
            chip.setObjectName("Chip")
            chip.setVisible(False)
            chips.addWidget(chip)
        chips.addStretch(1)
        layout.addLayout(chips)
        return card

    def _build_controls(self):
        bar = QFrame()
        bar.setObjectName("PlayerBar")
        layout = QVBoxLayout(bar)
        layout.setContentsMargins(18, 10, 18, 10)
        layout.setSpacing(6)

        seek_row = QHBoxLayout()
        seek_row.setSpacing(10)
        self.time_current = QLabel("0:00")
        self.time_current.setObjectName("Time")
        self.time_current.setMinimumWidth(56)
        self.seek = QSlider(Qt.Horizontal)
        self.seek.setRange(0, 0)
        self.seek.sliderPressed.connect(self._seek_pressed)
        self.seek.sliderMoved.connect(self._seek_moved)
        self.seek.sliderReleased.connect(self._seek_released)
        self.time_total = QLabel("0:00")
        self.time_total.setObjectName("Time")
        self.time_total.setMinimumWidth(56)
        seek_row.addWidget(self.time_current)
        seek_row.addWidget(self.seek, 1)
        seek_row.addWidget(self.time_total)
        layout.addLayout(seek_row)

        controls = QHBoxLayout()
        controls.setSpacing(6)
        self.btn_prev = self._control_button("Попереднє (B)", self._prev_item)
        self.btn_play = QToolButton()
        self.btn_play.setObjectName("BigPlay")
        self.btn_play.setFixedSize(52, 52)
        self.btn_play.setIconSize(QSize(26, 26))
        self.btn_play.setToolTip("Відтворити / пауза (Пробіл)")
        self.btn_play.clicked.connect(self._toggle_play)
        self.btn_next = self._control_button("Наступне (N)", self._next_item)
        self.btn_stop = self._control_button("Стоп", self._stop)
        controls.addWidget(self.btn_prev)
        controls.addWidget(self.btn_play)
        controls.addWidget(self.btn_next)
        controls.addWidget(self.btn_stop)
        controls.addStretch(1)

        self.btn_audio = self._control_button("Аудіодоріжка", self._show_audio_menu)
        self.btn_subs = self._control_button("Субтитри", self._show_subtitles_menu)
        self.btn_fullscreen = self._control_button("На весь екран (F)", self._toggle_fullscreen)
        self.btn_screenshot = self._control_button("Знімок екрана", self._screenshot)
        controls.addWidget(self.btn_audio)
        controls.addWidget(self.btn_subs)
        controls.addWidget(self.btn_fullscreen)
        controls.addWidget(self.btn_screenshot)

        controls.addWidget(self._control_button("Звук", self._toggle_mute))
        self.volume_slider = QSlider(Qt.Horizontal)
        self.volume_slider.setRange(0, 120)
        self.volume_slider.setFixedWidth(110)
        self.volume_slider.setValue(self.volume_value())
        self.volume_slider.valueChanged.connect(self._volume_changed)
        controls.addWidget(self.volume_slider)

        self.speed_combo = QComboBox()
        self.speed_combo.setFixedWidth(78)
        for speed in SPEEDS:
            self.speed_combo.addItem("%gx" % speed, speed)
        self.speed_combo.currentIndexChanged.connect(self._speed_changed)
        controls.addWidget(self.speed_combo)
        layout.addLayout(controls)
        return bar

    def _control_button(self, tooltip, slot):
        button = QToolButton()
        button.setObjectName("Control")
        button.setToolTip(tooltip)
        button.setIconSize(QSize(22, 22))
        button.clicked.connect(slot)
        return button

    def volume_value(self):
        try:
            return max(0, min(120, int(self.volume)))
        except (TypeError, ValueError):
            return 80

    # -------------------------------------------------------------- theme
    def _apply_theme(self):
        self.colors = theme_colors(
            _value(self.settings, "ui/theme"),
            _value(self.settings, "ui/accent"),
        )
        application = QApplication.instance()
        if application is not None:
            application.setStyleSheet(build_qss(self.colors))
        self._rebuild_icons()
        self._repaint_grid()

    def _rebuild_icons(self):
        text = self.colors["text"]
        muted = self.colors["muted"]
        on_accent = self.colors["on_accent"]
        accent = self.colors["accent"]
        self.btn_add_folder.setIcon(folder_icon(text, 20))
        self.btn_add_file.setIcon(plus_icon(text, 20))
        self.btn_add_link.setIcon(link_icon(text, 20))
        self.btn_add_torrent.setIcon(torrent_icon(text, 20))
        self.btn_settings.setIcon(gear_icon(muted, 22))
        self.btn_rescan.setIcon(refresh_icon(text, 19))
        self.btn_prev.setIcon(prev_icon(text, 24))
        self.btn_next.setIcon(next_icon(text, 24))
        self.btn_stop.setIcon(stop_icon(text, 22))
        self.btn_audio.setIcon(volume_icon(text, 22))
        self.btn_subs.setIcon(subtitles_icon(text, 22))
        self.btn_fullscreen.setIcon(fullscreen_icon(text, 22))
        self.btn_screenshot.setIcon(dots_icon(text, 22))
        self.btn_play.setIcon(
            (pause_icon(on_accent, 26) if self.playing else play_icon(on_accent, 26))
        )
        self.vhs.set_accent(accent)

    def _repaint_grid(self):
        if hasattr(self, "grid"):
            self.grid.viewport().update()

    # -------------------------------------------------------------- data
    def _current_items(self):
        if self.mode == "links":
            return self.links
        if self.mode == "torrents":
            return self.torrents
        return self.videos

    def _set_mode(self, mode):
        self.mode = mode
        labels = {
            "videos": "Відеотека",
            "links": "Посилання",
            "torrents": "Торенти",
        }
        self.section_label.setText(labels.get(mode, ""))
        self.search.setPlaceholderText("Пошук %s…" % labels.get(mode, "").lower())
        self._rebuild_grid()

    def _on_search(self, text):
        self.search_text = (text or "").strip().lower()
        self._rebuild_grid()

    def _filtered_items(self):
        items = self._current_items()
        if not self.search_text:
            return list(items)
        result = []
        for item in items:
            haystack = " ".join(
                str(item.get(key, ""))
                for key in ("title", "artist", "album", "format", "path")
            ).lower()
            if self.search_text in haystack:
                result.append(item)
        return result

    def _rebuild_grid(self):
        if not hasattr(self, "grid"):
            return
        items = self._filtered_items()
        self.grid.blockSignals(True)
        self.grid.clear()
        for item in items:
            row = QListWidgetItem()
            row.setText(self._card_text(item))
            row.setData(Qt.UserRole, item)
            row.setIcon(self._icon_for(item))
            row.setToolTip(item.get("title") or "")
            row.setSizeHint(QSize(226, 184))
            self.grid.addItem(row)
        self.grid.blockSignals(False)
        self.view = items
        self.count_label.setText(str(len(items)))
        if self.current_item is not None:
            for index in range(self.grid.count()):
                data = self.grid.item(index).data(Qt.UserRole)
                if data is self.current_item:
                    self.current_index = index
                    self.grid.setCurrentRow(index)
                    break
        for item in items:
            self._ensure_thumb(item)

    def _card_text(self, item):
        title = item.get("title") or "Без назви"
        if len(title) > 46:
            title = title[:45] + "…"
        duration = fmt_duration(item.get("duration") or 0)
        kind = item.get("kind")
        if kind == "torrent":
            meta = "Торент"
        elif kind == "link":
            meta = item.get("format") or "WEB"
        else:
            meta = item.get("format") or "ВІДЕО"
        if duration and duration != "0:00":
            meta = "%s • %s" % (meta, duration)
        return "%s\n%s" % (title, meta)

    def _icon_for(self, item):
        cover_path = item.get("cover_path")
        key = cover_path or "placeholder:%s" % item.get("kind")
        if key in self._icon_cache:
            return self._icon_cache[key]
        pixmap = None
        if cover_path and os.path.isfile(cover_path):
            image = QImage(cover_path)
            if not image.isNull():
                pixmap = QPixmap.fromImage(image)
        if pixmap is None or pixmap.isNull():
            pixmap = self._placeholder_pixmap(item)
        else:
            pixmap = pixmap.scaled(
                216, 122, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
            )
            pixmap = pixmap.copy(
                max(0, (pixmap.width() - 216) // 2),
                max(0, (pixmap.height() - 122) // 2),
                216,
                122,
            )
        icon = QIcon(pixmap)
        self._icon_cache[key] = icon
        return icon

    def _placeholder_pixmap(self, item):
        width, height = 216, 122
        pixmap = QPixmap(width, height)
        gradient = QLinearGradient(0, 0, width, height)
        accent = QColor(self.colors["accent"])
        accent2 = QColor(self.colors["accent2"])
        gradient.setColorAt(0.0, accent.darker(220))
        gradient.setColorAt(1.0, accent2.darker(260))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(0, 0, width, height, gradient)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 255, 255, 210))
        painter.drawPolygon(
            QPolygonF(
                [
                    QPointF(width * 0.44, height * 0.34),
                    QPointF(width * 0.44, height * 0.66),
                    QPointF(width * 0.64, height * 0.50),
                ]
            )
        )
        painter.end()
        return pixmap

    def _ensure_thumb(self, item):
        if item.get("kind") != "link":
            return
        if item.get("cover_path") and os.path.isfile(item["cover_path"]):
            return
        url = item.get("thumbnail")
        if not url:
            return
        key = item.get("path") or item.get("video_id") or item.get("title")
        if key in self._thumb_tasks:
            return
        destination = thumbnail_path(self._link_covers_dir(), key)
        if os.path.isfile(destination):
            item["cover_path"] = destination
            self._icon_cache.pop(destination, None)
            return
        task = ThumbnailTask(str(key), url, destination, self)
        task.done.connect(self._on_thumb_ready)
        task.failed.connect(self._on_thumb_failed)
        self._thumb_tasks[key] = task
        task.start()

    def _link_covers_dir(self):
        path = os.path.join(COVERS_DIR, "links")
        _ensure_dir(path)
        return path

    def _local_covers_dir(self):
        path = os.path.join(COVERS_DIR, "videos")
        _ensure_dir(path)
        return path

    def _on_thumb_ready(self, key, path):
        task = self._thumb_tasks.pop(key, None)
        if task is not None:
            task.deleteLater()
        changed = False
        for item in self.links:
            item_key = item.get("path") or item.get("video_id") or item.get("title")
            if str(item_key) == key and not item.get("cover_path"):
                item["cover_path"] = path
                changed = True
        if changed:
            self._save_links()
            self._icon_cache.pop(path, None)
            self._rebuild_grid()

    def _on_thumb_failed(self, key, _message):
        task = self._thumb_tasks.pop(key, None)
        if task is not None:
            task.deleteLater()

    def _save_videos(self):
        _save_json(CACHE_PATH, "videos", self.videos)

    def _save_links(self):
        _save_json(LINKS_PATH, "links", self.links)

    def _save_torrents(self):
        _save_json(TORRENTS_PATH, "torrents", self.torrents)

    # ------------------------------------------------------------- adding
    def _add_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self,
            "Додати папку з відео",
            _value(self.settings, "library/folder") or os.path.expanduser("~"),
            QFileDialog.ShowDirsOnly | QFileDialog.DontUseNativeDialog,
        )
        if not folder:
            return
        self.settings.setValue("library/folder", folder)
        self.settings.sync()
        self._start_scan(folder=folder)

    def _add_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Додати відео",
            _value(self.settings, "library/folder") or os.path.expanduser("~"),
            "Відео (*.mp4 *.mkv *.avi *.mov *.wmv *.flv *.webm *.m4v *.mpg "
            "*.mpeg *.ts *.m2ts *.vob *.ogv *.3gp *.rmvb *.mxf);;Усі файли (*)",
            "",
            QFileDialog.DontUseNativeDialog,
        )
        if files:
            self._start_scan(files=files)

    def _start_scan(self, folder=None, files=None, folders=None):
        if self._scan_task is not None and self._scan_task.isRunning():
            self._scan_task.stop()
            self._scan_task.wait(2000)
        self._scan_task = ScanTask(
            folder=folder,
            files=files,
            folders=folders,
            cache_dir=self._local_covers_dir(),
            parent=self,
        )
        self._scan_task.progress.connect(self._on_scan_progress)
        self._scan_task.done.connect(self._on_scan_done)
        self._scan_task.failed.connect(self._on_scan_failed)
        self.statusBar().showMessage("Сканування відео…")
        self._scan_task.start()

    def _rescan(self):
        if not self.videos:
            self._add_folder()
            return
        folders = set()
        for item in self.videos:
            path = item.get("path")
            if path and path != "link":
                folders.add(os.path.dirname(path))
        self._start_scan(folders=sorted(folders))

    def _on_scan_progress(self, current, total, name):
        self.statusBar().showMessage("Сканування: %d з %d — %s" % (current, total, name))

    def _on_scan_done(self, items):
        existing = {item.get("path") for item in self.videos}
        added = 0
        for item in items:
            if item.get("path") and item["path"] not in existing:
                self.videos.append(item)
                existing.add(item["path"])
                added += 1
        self._save_videos()
        self._set_mode("videos")
        self._rebuild_grid()
        self.statusBar().showMessage("Додано відео: %d" % added)

    def _on_scan_failed(self, message):
        self.statusBar().showMessage("Помилка сканування: %s" % message)

    def _add_link(self):
        text, ok = QInputDialog.getText(
            self,
            "Додати посилання",
            "Встав посилання на YouTube, сайт або пряме відео:",
        )
        if not ok:
            return
        url = (text or "").strip()
        if not url:
            return
        if not catalog.is_web_url(url):
            QMessageBox.warning(self, "Посилання", "Потрібне посилання http:// або https://")
            return
        if is_direct_video_url(url):
            self._append_links(
                [
                    {
                        "kind": "link",
                        "path": "link:%d" % int(time.time() * 1000),
                        "title": os.path.basename(url.split("?", 1)[0]) or "Відео",
                        "artist": "Пряме посилання",
                        "album": "Посилання",
                        "duration": 0,
                        "format": "WEB",
                        "webpage_url": url,
                        "thumbnail": "",
                        "cover_path": "",
                    }
                ]
            )
            return
        if self._link_task is not None and self._link_task.isRunning():
            self.statusBar().showMessage("Вже завантажую інше посилання…")
            return
        self.statusBar().showMessage("Отримую інформацію про відео…")
        task = LinkFetchTask(url, self)
        task.done.connect(self._on_link_loaded)
        task.failed.connect(self._on_link_failed)
        self._link_task = task
        task.start()

    def _on_link_loaded(self, data):
        task = self._link_task
        self._link_task = None
        if task is not None:
            task.deleteLater()
        entries = data.get("entries") or []
        if not entries:
            self.statusBar().showMessage("Не знайдено відео за посиланням")
            return
        self._append_links(entries)

    def _on_link_failed(self, message):
        task = self._link_task
        self._link_task = None
        if task is not None:
            task.deleteLater()
        self.statusBar().showMessage("Помилка посилання: %s" % message)
        QMessageBox.warning(self, "Посилання", "Не вдалося отримати відео.\n\n%s" % message)

    def _append_links(self, entries):
        existing = {item.get("webpage_url") for item in self.links}
        added = 0
        for entry in entries:
            url = entry.get("webpage_url")
            if url and url in existing:
                continue
            self.links.append(entry)
            existing.add(url)
            added += 1
        self._save_links()
        self._set_mode("links")
        self._rebuild_grid()
        self.statusBar().showMessage("Додано посилань: %d" % added)

    def _add_torrent(self):
        menu = QMenu(self)
        choose = menu.addAction("Обрати .torrent файл…")
        magnet = menu.addAction("Вставити magnet-посилання…")
        action = menu.exec_(self.btn_add_torrent.mapToGlobal(
            self.btn_add_torrent.rect().bottomLeft()
        ))
        if action == choose:
            path, _ = QFileDialog.getOpenFileName(
                self,
                "Обрати торент",
                os.path.expanduser("~"),
                "Торенти (*.torrent);;Усі файли (*)",
                "",
                QFileDialog.DontUseNativeDialog,
            )
            if not path:
                return
            self._append_torrent(path, os.path.basename(path))
        elif action == magnet:
            text, ok = QInputDialog.getText(
                self, "Magnet-посилання", "Встав magnet-посилання:"
            )
            if not ok or not text.strip():
                return
            self._append_torrent(text.strip(), "Magnet-торент")

    def _append_torrent(self, source, title):
        if any(item.get("path") == source for item in self.torrents):
            self.statusBar().showMessage("Цей торент уже додано")
            return
        self.torrents.append(
            {
                "kind": "torrent",
                "path": source,
                "title": title,
                "artist": "Торент",
                "album": "",
                "duration": 0,
                "format": "TORRENT",
                "cover_path": "",
            }
        )
        self._save_torrents()
        self._set_mode("torrents")
        self._rebuild_grid()
        self.statusBar().showMessage("Торент додано")

    # --------------------------------------------------------- activation
    def _on_item_clicked(self, item):
        data = item.data(Qt.UserRole) or {}
        self._show_item_info(data)

    def _on_item_activated(self, item):
        data = item.data(Qt.UserRole) or {}
        self._play_item(data)

    def _play_item(self, item):
        self.current_item = item
        for index, candidate in enumerate(self.view):
            if candidate is item:
                self.current_index = index
                break
        self._show_item_info(item)

        self._play_token += 1
        token = self._play_token
        self._pending_play = {
            "token": token,
            "item": item,
            "path": None,
            "extra": None,
            "anim_done": False,
            "failed": False,
        }
        geometry = QRect(self.surface.mapToGlobal(QPoint(0, 0)), self.surface.size())
        self.vhs.start(item.get("title") or "", geometry)
        self.statusBar().showMessage("Готую відтворення…")

        kind = item.get("kind")
        if kind == "video":
            self._pending_play["path"] = item.get("path")
            return
        if kind == "link":
            url = item.get("webpage_url") or item.get("path")
            task = ResolveTask(token, url, self)
            task.done.connect(self._on_resolve_done)
            task.failed.connect(self._on_resolve_failed)
            self._resolve_tasks[token] = task
            task.start()
            return
        if kind == "torrent":
            self._start_torrent(token, item)

    def _start_torrent(self, token, item):
        ok = self._ensure_webtorrent()
        if not ok:
            self._fail_pending(token, "Торент-рушій недоступний")
            return
        if self._torrent_session is not None:
            self._torrent_session.stop()
        session = TorrentSession(item.get("path"), TORRENT_DIR)
        self._torrent_session = session
        task = TorrentStartTask(token, session, self)
        task.done.connect(self._on_torrent_ready)
        task.failed.connect(self._on_torrent_failed)
        self._torrent_task = task
        self.statusBar().showMessage("Під'єднуюся до торенту…")
        task.start()

    def _ensure_webtorrent(self):
        if webtorrent_installed():
            return True
        answer = QMessageBox.question(
            self,
            "Торенти",
            "Для відтворення торентів потрібен рушій WebTorrent (Node.js).\n"
            "Встановити його зараз? Потрібен інтернет.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if answer != QMessageBox.Yes:
            return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.statusBar().showMessage("Встановлюю WebTorrent…")
        QApplication.processEvents()
        ok, message = install_webtorrent()
        QApplication.restoreOverrideCursor()
        if not ok:
            QMessageBox.warning(self, "Торенти", "Не вдалося встановити:\n%s" % message)
            return False
        self.statusBar().showMessage("WebTorrent встановлено")
        return True

    def _on_resolve_done(self, token, urls):
        task = self._resolve_tasks.pop(token, None)
        if task is not None:
            task.deleteLater()
        if not urls:
            self._fail_pending(token, "порожній потік")
            return
        pending = self._pending_play
        if not pending or pending.get("token") != token:
            return
        pending["path"] = urls[0]
        if len(urls) > 1:
            pending["extra"] = urls[1:]
        self._maybe_start_pending()

    def _on_resolve_failed(self, token, message):
        task = self._resolve_tasks.pop(token, None)
        if task is not None:
            task.deleteLater()
        self._fail_pending(token, message)

    def _on_torrent_ready(self, token, url, name):
        task = self._torrent_task
        self._torrent_task = None
        if task is not None:
            task.deleteLater()
        pending = self._pending_play
        if not pending or pending.get("token") != token:
            return
        pending["path"] = url
        if name and pending.get("item") is not None:
            pending["item"]["torrent_name"] = name
        self.statusBar().showMessage("Торент готовий до відтворення")
        self._maybe_start_pending()

    def _on_torrent_failed(self, token, message):
        task = self._torrent_task
        self._torrent_task = None
        if task is not None:
            task.deleteLater()
        self._fail_pending(token, message)

    def _fail_pending(self, token, message):
        pending = self._pending_play
        if not pending or pending.get("token") != token:
            return
        pending["failed"] = True
        self.vhs.stop()
        self._pending_play = None
        self.statusBar().showMessage("Не вдалося відтворити: %s" % message)
        QMessageBox.warning(self, "Herter Video", "Не вдалося відтворити.\n\n%s" % message)

    def _on_vhs_finished(self):
        pending = self._pending_play
        if not pending:
            return
        pending["anim_done"] = True
        self._maybe_start_pending()

    def _maybe_start_pending(self):
        pending = self._pending_play
        if not pending:
            return
        if not pending.get("anim_done"):
            return
        if pending.get("failed"):
            return
        path = pending.get("path")
        if not path:
            return
        if not self._ensure_engine():
            self._pending_play = None
            return
        self._pending_play = None
        self.engine.play(path, pending.get("extra"))
        self.engine_has_file = True
        self.playing = True
        self._update_play_icon()
        item = pending.get("item") or {}
        self.statusBar().showMessage("Відтворюю: %s" % (item.get("title") or path))

    def _ensure_engine(self):
        if self.engine is not None:
            return True
        try:
            window_id = int(self.surface.winId())
        except Exception:  # noqa: BLE001
            window_id = None
        engine = VideoEngine(window_id, self)
        engine.positionChanged.connect(self._on_position)
        engine.durationChanged.connect(self._on_duration)
        engine.pauseChanged.connect(self._on_pause)
        engine.volumeChanged.connect(self._on_volume)
        engine.fileLoaded.connect(self._on_file_loaded)
        engine.endFile.connect(self._on_end_file)
        engine.errorOccurred.connect(self._on_engine_error)
        engine.videoParamsChanged.connect(self._on_video_params)
        engine.trackListChanged.connect(self._on_track_list)
        engine.speedChanged.connect(self._on_speed)
        if not engine.start():
            self.engine = None
            return False
        self.engine = engine
        self.engine.set_volume(self.volume_value())
        self.engine.set_speed(_value(self.settings, "player/speed"))
        return True

    def _show_item_info(self, item):
        title = item.get("title") or "Без назви"
        artist = item.get("artist") or ""
        album = item.get("album") or ""
        self.now_title.setText(title)
        parts = [part for part in (artist, album) if part]
        self.now_sub.setText(" — ".join(parts) or "Herter Video")
        self.setWindowTitle("%s — Herter Video" % title)

        file_format = item.get("format")
        self.chip_format.setText(file_format or "")
        self.chip_format.setVisible(bool(file_format))
        width = int(item.get("width") or 0)
        height = int(item.get("height") or 0)
        if width and height:
            self.chip_res.setText("%dx%d" % (width, height))
            self.chip_res.setVisible(True)
        else:
            self.chip_res.setVisible(False)
        size = item.get("size")
        if size:
            self.chip_size.setText(fmt_size(size))
            self.chip_size.setVisible(True)
        else:
            self.chip_size.setVisible(False)
        duration = float(item.get("duration") or 0)
        if duration > 0:
            self.seek.setMaximum(int(duration * 1000))
            self.time_total.setText(fmt_duration(duration))
        else:
            self.seek.setMaximum(0)
            self.time_total.setText("0:00")

    # ------------------------------------------------------------ engine
    def _on_position(self, position):
        self.position = max(0.0, float(position))
        if self.user_seeking:
            return
        if self.seek.maximum() > 0:
            self.seek.setValue(int(min(self.position * 1000, self.seek.maximum())))
        self.time_current.setText(fmt_duration(self.position))

    def _on_duration(self, duration):
        self.duration = max(0.0, float(duration))
        if self.duration > 0:
            self.seek.setMaximum(int(self.duration * 1000))
            self.time_total.setText(fmt_duration(self.duration))

    def _on_pause(self, paused):
        self.playing = (not paused) and self.engine_has_file
        self._update_play_icon()

    def _on_volume(self, value):
        self.volume = max(0, min(120, int(value)))
        self.volume_slider_set(self.volume)

    def _on_file_loaded(self):
        self.engine_has_file = True
        self.playing = True
        self._update_play_icon()

    def _on_end_file(self, reason):
        if reason == "eof":
            self._next_item(auto=True)
        elif reason == "error":
            self.statusBar().showMessage("Помилка відтворення — пропускаю.")
            self._next_item(auto=True)

    def _on_engine_error(self, message):
        self.statusBar().showMessage(message)
        QMessageBox.warning(self, "Herter Video", message)

    def _on_video_params(self, params):
        width = 0
        height = 0
        try:
            width = int(params.get("w") or params.get("dw") or 0)
            height = int(params.get("h") or params.get("dh") or 0)
        except (TypeError, ValueError):
            pass
        if width and height:
            self.chip_res.setText("%dx%d" % (width, height))
            self.chip_res.setVisible(True)
        pixel = params.get("pixelformat") or ""
        if pixel:
            self.chip_format.setText(str(pixel).upper())
            self.chip_format.setVisible(True)

    def _on_track_list(self, tracks):
        self.tracks = tracks if isinstance(tracks, list) else []

    def _on_speed(self, speed):
        self.speed_combo.blockSignals(True)
        for index in range(self.speed_combo.count()):
            if abs(float(self.speed_combo.itemData(index)) - float(speed)) < 0.01:
                self.speed_combo.setCurrentIndex(index)
                break
        self.speed_combo.blockSignals(False)

    def _update_play_icon(self):
        on_accent = self.colors["on_accent"]
        self.btn_play.setIcon(
            pause_icon(on_accent, 26) if self.playing else play_icon(on_accent, 26)
        )

    # ----------------------------------------------------------- controls
    def _toggle_play(self):
        if self.engine is not None and self.engine_has_file:
            self.engine.toggle_pause()
            return
        item = self.current_item
        if item is None and self.view:
            item = self.view[0]
        if item is not None:
            self._play_item(item)

    def _stop(self):
        if self.engine is not None:
            self.engine.stop()
        self.engine_has_file = False
        self.playing = False
        self.position = 0.0
        self.seek.setValue(0)
        self.time_current.setText("0:00")
        self._update_play_icon()

    def _next_item(self, auto=False):
        if not self.view:
            return
        if self.playing or auto:
            index = (self.current_index + 1) % len(self.view)
        else:
            index = self.current_index + 1
            if index >= len(self.view):
                index = 0
        self._play_item(self.view[index])

    def _prev_item(self):
        if not self.view:
            return
        index = (self.current_index - 1) % len(self.view)
        self._play_item(self.view[index])

    def _seek_pressed(self):
        self.user_seeking = True

    def _seek_moved(self, value):
        self.time_current.setText(fmt_duration(value / 1000.0))

    def _seek_released(self):
        seconds = self.seek.value() / 1000.0
        self.user_seeking = False
        if self.engine is not None:
            self.engine.seek(seconds)
        self.time_current.setText(fmt_duration(seconds))

    def _toggle_mute(self):
        if self.volume > 0:
            self._last_volume = self.volume
            self.volume = 0
        else:
            self.volume = getattr(self, "_last_volume", 60)
        self.volume_slider_set(self.volume)
        if self.engine is not None:
            self.engine.set_volume(self.volume)

    def volume_slider_set(self, value):
        value = max(0, min(120, int(value)))
        if hasattr(self, "volume_slider"):
            self.volume_slider.blockSignals(True)
            self.volume_slider.setValue(value)
            self.volume_slider.blockSignals(False)

    def _volume_changed(self, value):
        self.volume = max(0, min(120, int(value)))
        if self.engine is not None:
            self.engine.set_volume(self.volume)

    def _speed_changed(self, _index):
        speed = self.speed_combo.currentData()
        if self.engine is not None and speed:
            self.engine.set_speed(float(speed))
        self.settings.setValue("player/speed", float(speed or 1.0))

    def _show_audio_menu(self):
        menu = QMenu(self)
        audio = [t for t in self.tracks if t.get("type") == "audio"]
        if not audio:
            empty = menu.addAction("Немає аудіодоріжок")
            empty.setEnabled(False)
        for track in audio:
            title = track.get("title") or track.get("lang") or ("Доріжка %s" % track.get("id"))
            action = menu.addAction(title)
            action.setCheckable(True)
            action.setChecked(bool(track.get("selected")))
            action.triggered.connect(
                lambda _checked=False, track_id=track.get("id"): self.engine.set_track("audio", track_id)
            )
        menu.exec_(self.btn_audio.mapToGlobal(self.btn_audio.rect().bottomLeft()))

    def _show_subtitles_menu(self):
        menu = QMenu(self)
        subs = [t for t in self.tracks if t.get("type") == "sub"]
        for track in subs:
            title = track.get("title") or track.get("lang") or ("Субтитри %s" % track.get("id"))
            action = menu.addAction(title)
            action.setCheckable(True)
            action.setChecked(bool(track.get("selected")))
            action.triggered.connect(
                lambda _checked=False, track_id=track.get("id"): self.engine.set_track("sub", track_id)
            )
        if subs:
            menu.addSeparator()
        off = menu.addAction("Вимкнути субтитри")
        off.triggered.connect(lambda: self.engine.set_track("sub", "no"))
        add = menu.addAction("Додати файл субтитрів…")
        add.triggered.connect(self._add_subtitle_file)
        menu.exec_(self.btn_subs.mapToGlobal(self.btn_subs.rect().bottomLeft()))

    def _add_subtitle_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Обрати субтитри",
            os.path.expanduser("~"),
            "Субтитри (*.srt *.ass *.ssa *.vtt *.sub *.idx);;Усі файли (*)",
            "",
            QFileDialog.DontUseNativeDialog,
        )
        if path and self.engine is not None:
            self.engine.add_subtitle(path)

    def _set_video_fullscreen(self, enabled):
        if enabled == self._video_fullscreen:
            return
        self._video_fullscreen = enabled
        if enabled:
            self._fs_hidden = []
            for widget in (
                self.header_widget,
                self.modes_widget,
                self.grid_card,
                self.controls_bar,
                self.statusBar(),
                self.now_title,
                self.now_sub,
                self.chip_format,
                self.chip_res,
                self.chip_size,
            ):
                self._fs_hidden.append((widget, widget.isVisible()))
                widget.setVisible(False)
            self._root_layout.setContentsMargins(0, 0, 0, 0)
            self._body_layout.setSpacing(0)
            self.player_card.layout().setContentsMargins(0, 0, 0, 0)
            self.player_card.setStyleSheet("background: #000; border: none;")
            self.showFullScreen()
        else:
            for widget, was_visible in getattr(self, "_fs_hidden", []):
                widget.setVisible(was_visible)
            self._root_layout.setContentsMargins(16, 12, 16, 10)
            self._body_layout.setSpacing(12)
            self.player_card.layout().setContentsMargins(12, 12, 12, 12)
            self.player_card.setStyleSheet("")
            self.showNormal()

    def _toggle_fullscreen(self):
        self._set_video_fullscreen(not self._video_fullscreen)

    def _screenshot(self):
        if self.engine is None:
            return
        folder = os.path.join(os.path.expanduser("~"), "Pictures")
        _ensure_dir(folder)
        path = os.path.join(folder, "herter-video-%s.png" % time.strftime("%Y%m%d-%H%M%S"))
        self.engine.screenshot(path)
        self.statusBar().showMessage("Знімок збережено: %s" % path)

    # ------------------------------------------------------------- mode UI
    def _grid_context_menu(self, position):
        row = self.grid.itemAt(position)
        if row is None:
            return
        item = row.data(Qt.UserRole) or {}
        menu = QMenu(self)
        play = menu.addAction("Відтворити")
        play.triggered.connect(lambda: self._play_item(item))
        if item.get("kind") == "link" and item.get("webpage_url"):
            open_url = menu.addAction("Відкрити в браузері")
            open_url.triggered.connect(lambda: self._open_url(item.get("webpage_url")))
        remove = menu.addAction("Прибрати зі списку")
        remove.triggered.connect(lambda: self._remove_item(item))
        menu.exec_(self.grid.viewport().mapToGlobal(position))

    def _open_url(self, url):
        import webbrowser

        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            pass

    def _remove_item(self, item):
        if item in self.videos:
            self.videos.remove(item)
            self._save_videos()
        elif item in self.links:
            self.links.remove(item)
            self._save_links()
        elif item in self.torrents:
            self.torrents.remove(item)
            self._save_torrents()
        if self.current_item is item:
            self.current_item = None
        self._rebuild_grid()

    # ------------------------------------------------------------ settings
    def _show_settings_menu(self):
        menu = QMenu(self)
        folder = menu.addAction("Обрати папку відеотеки…")
        folder.triggered.connect(self._add_folder)
        rescan = menu.addAction("Пересканувати відеотеку")
        rescan.triggered.connect(self._rescan)
        menu.addSeparator()

        theme_menu = menu.addMenu("Тема")
        for key, label in THEME_NAMES.items():
            action = theme_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(_value(self.settings, "ui/theme") == key)
            action.triggered.connect(lambda _c=False, k=key: self._set_theme(k))

        accent_menu = menu.addMenu("Акцент")
        for key, (_c1, _c2, label) in ACCENTS.items():
            action = accent_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(_value(self.settings, "ui/accent") == key)
            action.triggered.connect(lambda _c=False, k=key: self._set_accent(k))

        menu.addSeparator()
        torrent = menu.addAction(
            "Оновити/встановити WebTorrent"
            if webtorrent_installed()
            else "Встановити WebTorrent (торенти)"
        )
        torrent.triggered.connect(self._install_torrent_engine)
        about = menu.addAction("Про Herter Video")
        about.triggered.connect(self._about)
        menu.exec_(self.btn_settings.mapToGlobal(self.btn_settings.rect().bottomLeft()))

    def _set_theme(self, key):
        self.settings.setValue("ui/theme", key)
        self.settings.sync()
        self._apply_theme()

    def _set_accent(self, key):
        self.settings.setValue("ui/accent", key)
        self.settings.sync()
        self._apply_theme()

    def _install_torrent_engine(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.statusBar().showMessage("Встановлюю WebTorrent…")
        QApplication.processEvents()
        ok, message = install_webtorrent()
        QApplication.restoreOverrideCursor()
        if ok:
            QMessageBox.information(self, "Торенти", "WebTorrent готовий до роботи.")
        else:
            QMessageBox.warning(self, "Торенти", "Помилка встановлення:\n%s" % message)

    def _about(self):
        QMessageBox.information(
            self,
            "Про Herter Video",
            "Herter Video 1.0.0\n\n"
            "Всеїдний відеопрогравач на рушії mpv: будь-які формати, "
            "YouTube та сайти через yt-dlp, торенти через WebTorrent,\n"
            "картки відео та анімація вставляння відеокасети.\n\n"
            "Herter OS",
        )

    # ------------------------------------------------------------- drag/drop
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() or event.mimeData().hasText():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event):
        handled = False
        for url in event.mimeData().urls():
            if url.isLocalFile():
                path = url.toLocalFile()
                if path.lower().endswith(".torrent"):
                    self._append_torrent(path, os.path.basename(path))
                    handled = True
                elif os.path.isdir(path):
                    self._start_scan(folder=path)
                    handled = True
                elif catalog.is_video(path):
                    self._start_scan(files=[path])
                    handled = True
            else:
                value = url.toString()
                if catalog.is_web_url(value):
                    self._add_link_text(value)
                    handled = True
        if not handled:
            text = event.mimeData().text().strip()
            if text:
                if text.lower().endswith(".torrent") and os.path.isfile(text):
                    self._append_torrent(text, os.path.basename(text))
                elif catalog.is_magnet(text) or catalog.is_web_url(text):
                    self._add_link_text(text)
                elif catalog.is_video(text) and os.path.isfile(text):
                    self._start_scan(files=[text])
        event.acceptProposedAction()

    def _add_link_text(self, url):
        if catalog.is_magnet(url):
            self._append_torrent(url, "Magnet-торент")
            return
        if is_direct_video_url(url):
            self._append_links(
                [
                    {
                        "kind": "link",
                        "path": "link:%d" % int(time.time() * 1000),
                        "title": os.path.basename(url.split("?", 1)[0]) or "Відео",
                        "artist": "Пряме посилання",
                        "album": "Посилання",
                        "duration": 0,
                        "format": "WEB",
                        "webpage_url": url,
                        "thumbnail": "",
                        "cover_path": "",
                    }
                ]
            )
            return
        if self._link_task is not None and self._link_task.isRunning():
            return
        self.statusBar().showMessage("Отримую інформацію про відео…")
        task = LinkFetchTask(url, self)
        task.done.connect(self._on_link_loaded)
        task.failed.connect(self._on_link_failed)
        self._link_task = task
        task.start()

    # -------------------------------------------------------------- keyboard
    def keyPressEvent(self, event):
        focus = QApplication.focusWidget()
        if isinstance(focus, QLineEdit):
            return super().keyPressEvent(event)
        key = event.key()
        if key == Qt.Key_Space:
            self._toggle_play()
            return
        if key == Qt.Key_Right and self.engine is not None:
            self.engine.seek_relative(5)
            return
        if key == Qt.Key_Left and self.engine is not None:
            self.engine.seek_relative(-5)
            return
        if key == Qt.Key_Up:
            self._nudge_volume(5)
            return
        if key == Qt.Key_Down:
            self._nudge_volume(-5)
            return
        if key == Qt.Key_N:
            self._next_item()
            return
        if key == Qt.Key_B:
            self._prev_item()
            return
        if key == Qt.Key_F:
            self._toggle_fullscreen()
            return
        if key == Qt.Key_Escape and self._video_fullscreen:
            self._set_video_fullscreen(False)
            return
        if key == Qt.Key_Delete and self.current_item is not None:
            self._remove_item(self.current_item)
            return
        super().keyPressEvent(event)

    def _nudge_volume(self, delta):
        self.volume = max(0, min(120, self.volume + delta))
        self.volume_slider_set(self.volume)
        if self.engine is not None:
            self.engine.set_volume(self.volume)

    # ------------------------------------------------------------------ close
    def closeEvent(self, event):
        self._closing = True
        self.settings.setValue("window/geometry", self.saveGeometry())
        self.settings.setValue("player/volume", self.volume)
        self.settings.sync()
        if self._scan_task is not None and self._scan_task.isRunning():
            self._scan_task.stop()
            self._scan_task.wait(2000)
        for task in list(self._resolve_tasks.values()) + list(self._thumb_tasks.values()):
            try:
                if task.isRunning():
                    task.wait(1500)
            except Exception:  # noqa: BLE001
                pass
        if self._torrent_session is not None:
            self._torrent_session.stop()
        if self.engine is not None:
            try:
                self.engine.shutdown()
            except Exception:  # noqa: BLE001
                pass
        self.vhs.stop()
        event.accept()


def main():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    application = QApplication(sys.argv)
    application.setApplicationName("Herter Video")
    application.setApplicationDisplayName("Herter Video")
    application.setOrganizationName("Herter")

    families = QFontDatabase().families()
    for candidate in ("Noto Sans", "Ubuntu", "DejaVu Sans"):
        if candidate in families:
            font = QFont(candidate)
            font.setPointSizeF(10.5)
            application.setFont(font)
            break

    window = MainWindow()
    application.setWindowIcon(window.windowIcon())
    window.show()
    sys.exit(application.exec_())


if __name__ == "__main__":
    main()
