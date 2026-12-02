#!/usr/bin/env python3
"""Herter Music — всеїдний музичний програвач для Herter OS."""

import json
import os
import random
import subprocess
import sys
import threading
import time
import traceback

from PyQt5.QtCore import QEvent, QSize, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QFontDatabase, QIcon, QImage, QPixmap
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QAction,
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from engine import MpvEngine
from icons import (
    dots_icon,
    gear_icon,
    music_note_icon,
    next_icon,
    pause_icon,
    play_icon,
    plus_icon,
    prev_icon,
    refresh_icon,
    repeat_icon,
    shuffle_icon,
    usb_icon,
    volume_icon,
    youtube_icon,
)
from library import (
    ScanTask,
    files_from_paths,
    fmt_duration,
    load_cover_bytes,
    removable_roots,
)
from miniplayer import MiniPlayer
from settings import (
    CONFIG_DIR,
    SettingsDialog,
    get_settings,
    get_value,
)
from theme import build_qss, theme_colors
from widgets import AlbumArtView, ClickSlider, EqualizerBars, TrackDelegate
from vinyl import VinylWidget
from youtube import (
    PlaylistFetchTask,
    StreamResolveTask,
    ThumbnailTask,
    is_youtube_url,
    thumb_path_for,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_PATH = os.path.join(CONFIG_DIR, "library.json")
PLAYLISTS_PATH = os.path.join(CONFIG_DIR, "playlists.json")
YOUTUBE_PATH = os.path.join(CONFIG_DIR, "youtube.json")
COVERS_DIR = os.path.join(CONFIG_DIR, "covers")

_STARTUP_STAGE = "init"
_GUI_BEAT = time.time()


def _startup_log(text):
    global _STARTUP_STAGE
    _STARTUP_STAGE = text
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(
            os.path.join(CONFIG_DIR, "startup.log"), "a", encoding="utf-8"
        ) as handle:
            handle.write("%s %s\n" % (time.strftime("[%Y-%m-%d %H:%M:%S]"), text))
    except OSError:
        pass


def _install_watchdog(application):
    global _GUI_BEAT

    def beat():
        global _GUI_BEAT
        _GUI_BEAT = time.time()

    timer = QTimer(application)
    timer.setInterval(1000)
    timer.timeout.connect(beat)
    timer.start()
    application._herter_watchdog = timer

    def run():
        last_report = 0.0
        while True:
            time.sleep(2.0)
            blocked = time.time() - _GUI_BEAT
            if blocked > 5.0 and time.time() - last_report > 8.0:
                last_report = time.time()
                _startup_log(
                    "GUI thread blocked %.1f s (last stage: %s)"
                    % (blocked, _STARTUP_STAGE)
                )

    threading.Thread(target=run, daemon=True).start()


class MainWindow(QMainWindow):
    def __init__(self, initial_paths=None):
        super().__init__()
        _startup_log("MainWindow: init")
        self.initial_paths = list(initial_paths or [])
        self.settings = get_settings()
        self.colors = theme_colors(
            get_value(self.settings, "ui/theme"),
            get_value(self.settings, "ui/accent"),
        )

        self.tracks = []
        self.view = []
        self.path_to_index = {}
        self.view_path_to_index = {}
        self.playlists = {}
        self.yt_playlists = {}
        self.active_playlist = None
        self.active_yt = None
        self._pending_playlist = None
        self._yt_task = None
        self._yt_resolve_tasks = {}
        self._yt_thumb_tasks = {}
        self._yt_token = 0
        self._yt_loading = False
        self.scanned_roots = set()
        self.current_index = -1
        self.current_path = None
        self.engine_has_file = False
        self.playing = False
        self.position = 0.0
        self.duration = 0.0
        self.user_seeking = False
        self.pending_resume = None
        self.resume_position = 0.0
        self.repeat_mode = get_value(self.settings, "player/repeat")
        self.shuffle = get_value(self.settings, "player/shuffle")
        self.sort_key = "path"
        self.muted = False
        self._last_volume = max(1, get_value(self.settings, "player/volume"))
        self._syncing_volume = False
        self._cover_cache = {}
        self._scan_task = None
        self._scan_merge = False
        self._populate_token = 0
        self._populate_rows = []
        self._populate_pos = 0
        self._cache_lock = threading.Lock()
        self._cache_pending = None
        self._cache_running = False
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(180)
        self._search_timer.timeout.connect(self._rebuild_playlist)
        self._closing = False
        self._engine_error_shown = False
        self._restored = False
        self._yt_save_timer = QTimer(self)
        self._yt_save_timer.setSingleShot(True)
        self._yt_save_timer.setInterval(1200)
        self._yt_save_timer.timeout.connect(self._save_youtube)
        self._playlists_save_timer = QTimer(self)
        self._playlists_save_timer.setSingleShot(True)
        self._playlists_save_timer.setInterval(1200)
        self._playlists_save_timer.timeout.connect(self._save_playlists)
        self._load_playlists()
        self._load_youtube()

        self.setWindowTitle("Herter Music")
        self.setMinimumSize(1080, 700)
        self.resize(1240, 820)
        self.setAcceptDrops(True)
        self.setWindowIcon(self._load_app_icon())

        geometry = self.settings.value("window/geometry")
        if geometry:
            self.restoreGeometry(geometry)

        _startup_log("MainWindow: build ui")
        self._build_ui()
        self._apply_theme()

        _startup_log("MainWindow: create engine")
        self.engine = MpvEngine()
        self._bind_engine()
        QTimer.singleShot(0, self._start_engine)

        self._apply_visual_settings()
        self._update_toggle_icons()

        QTimer.singleShot(80, self._startup_library)
        QTimer.singleShot(400, self._setup_tray)
        _startup_log("MainWindow: ready")

    def _start_engine(self):
        _startup_log("engine: start")
        started = self.engine.start()
        if not started:
            self.statusBar().showMessage("mpv не запущено")
            return
        self.engine.set_volume(get_value(self.settings, "player/volume"))
        self.engine.set_speed(get_value(self.settings, "player/speed"))
        self.engine.set_normalize(get_value(self.settings, "player/normalize"))
        self._apply_eq_settings()
        device = get_value(self.settings, "player/audio_device")
        if device:
            self.engine.set_audio_device(device)
        _startup_log("engine: started")

    # ---------------------------------------------------------------- assets
    def _load_app_icon(self):
        for name in ("icon.png", "icon.ico", "icon.svg"):
            path = os.path.join(BASE_DIR, "assets", name)
            if os.path.exists(path):
                icon = QIcon(path)
                if not icon.isNull():
                    return icon
        return music_note_icon(self.colors["accent"], 64)

    def _startup_library(self):
        _startup_log("library: start")
        loaded = self._load_cache()
        _startup_log(
            "library: cache loaded=%s tracks=%d" % (loaded, len(self.tracks))
        )
        if loaded:
            self._restore_last()
            self.statusBar().showMessage(
                "Завантажено з кешу: %d треків" % len(self.tracks)
            )
        if self.initial_paths:
            files = files_from_paths(self.initial_paths)
            if files:
                _startup_log("library: initial files=%d" % len(files))
                self._start_scan(files=files, merge=True)
                return
        if get_value(self.settings, "library/auto_scan"):
            folders = self._library_folders(include_new_removable=True)
            _startup_log("library: folders=%s" % (folders,))
            if folders:
                for _label, path in removable_roots():
                    if path in folders:
                        try:
                            self.scanned_roots.add(os.path.realpath(path))
                        except OSError:
                            continue
                self._start_scan(folders=folders, merge=bool(self.tracks))
            else:
                self.statusBar().showMessage(
                    "Музичну папку не знайдено. Обери її в налаштуваннях."
                )
        elif not self.tracks:
            self.statusBar().showMessage(
                "Додай музику кнопкою «+», перетягни файли у вікно або обери папку."
            )
        else:
            self._restore_last()
        _startup_log("library: ready tracks=%d" % len(self.tracks))

    def _setup_tray(self):
        _startup_log("tray: start")
        if not QSystemTrayIcon.isSystemTrayAvailable():
            _startup_log("tray: not available")
            return
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip("Herter Music")
        menu = QMenu(self)
        action_toggle = QAction("Пауза / відтворити", self)
        action_toggle.triggered.connect(self._toggle_play)
        action_next = QAction("Наступний трек", self)
        action_next.triggered.connect(self._next_track)
        action_prev = QAction("Попередній трек", self)
        action_prev.triggered.connect(self._prev_track)
        action_show = QAction("Показати вікно", self)
        action_show.triggered.connect(self._show_window)
        action_quit = QAction("Вихід", self)
        action_quit.triggered.connect(self.close)
        menu.addAction(action_toggle)
        menu.addAction(action_prev)
        menu.addAction(action_next)
        menu.addSeparator()
        menu.addAction(action_show)
        menu.addAction(action_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.show()
        _startup_log("tray: ready")

    def _tray_activated(self, reason):
        if reason in (QSystemTrayIcon.DoubleClick, QSystemTrayIcon.Trigger):
            self._show_window()

    def _show_window(self):
        if getattr(self, "_mini_active", False):
            self._exit_mini_mode()
            return
        self.showNormal()
        self.raise_()
        self.activateWindow()

    # ------------------------------------------------------------ mini player
    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            if self.isMinimized() and not getattr(self, "_mini_active", False):
                QTimer.singleShot(0, self._enter_mini_mode)

    def _enter_mini_mode(self):
        if getattr(self, "_mini_active", False) or self._closing:
            return
        if not hasattr(self, "mini"):
            return
        self._mini_active = True
        self._mini_prev_maximized = self.isMaximized()
        self.mini.show_top_right()
        self.hide()

    def _exit_mini_mode(self):
        mini = getattr(self, "mini", None)
        if mini is not None:
            mini.hide()
        if not getattr(self, "_mini_active", False):
            return
        self._mini_active = False
        if self._mini_prev_maximized:
            self.showMaximized()
        else:
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def _mini_close(self):
        mini = getattr(self, "mini", None)
        if mini is not None:
            mini.hide()
        tray = getattr(self, "tray", None)
        if tray is None:
            self._exit_mini_mode()

    # -------------------------------------------------------------- interface
    def _build_ui(self):
        central = QWidget()
        central.setObjectName("Central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 14, 18, 12)
        root.setSpacing(14)

        root.addLayout(self._build_header())

        body = QHBoxLayout()
        body.setSpacing(14)
        body.addWidget(self._build_playlist_card())
        body.addWidget(self._build_center_card(), 1)
        body.addWidget(self._build_side_column())
        root.addLayout(body, 1)

        root.addWidget(self._build_player_bar())

        self._mini_active = False
        self._mini_prev_maximized = False
        self.mini = MiniPlayer(self.colors)
        self.mini.playRequested.connect(self._toggle_play)
        self.mini.nextRequested.connect(self._next_track)
        self.mini.prevRequested.connect(self._prev_track)
        self.mini.restoreRequested.connect(self._exit_mini_mode)
        self.mini.closeRequested.connect(self._mini_close)

    def _build_header(self):
        header = QHBoxLayout()
        header.setSpacing(12)

        logo = QLabel()
        icon = self._load_app_icon()
        pixmap = icon.pixmap(38, 38)
        logo.setPixmap(pixmap)
        logo.setFixedSize(40, 40)
        header.addWidget(logo)

        titles = QVBoxLayout()
        titles.setSpacing(0)
        title = QLabel("Herter Music")
        title.setObjectName("AppTitle")
        subtitle = QLabel("Всеїдний програвач")
        subtitle.setObjectName("AppSub")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles)
        header.addStretch(1)

        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText("Пошук: назва, виконавець, альбом…")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(320)
        self.search.textChanged.connect(self._search_changed)
        header.addWidget(self.search)

        self.btn_settings = QToolButton()
        self.btn_settings.setToolTip("Налаштування (максимальні, але зрозумілі)")
        self.btn_settings.setIconSize(QSize(22, 22))
        self.btn_settings.setFixedSize(42, 42)
        self.btn_settings.clicked.connect(self._open_settings)
        header.addWidget(self.btn_settings)
        return header

    def _build_playlist_card(self):
        card = QFrame()
        card.setObjectName("Card")
        card.setFixedWidth(340)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        head = QHBoxLayout()
        title = QLabel("Плейлист")
        title.setObjectName("SectionTitle")
        self.count_label = QLabel("0 треків")
        self.count_label.setObjectName("Tiny")
        head.addWidget(title)
        head.addWidget(self.count_label)
        head.addStretch(1)

        self.btn_add = QToolButton()
        self.btn_add.setToolTip("Додати файли (Ctrl+O)")
        self.btn_add.setIconSize(QSize(20, 20))
        self.btn_add.clicked.connect(self._add_files_dialog)
        head.addWidget(self.btn_add)

        self.btn_rescan = QToolButton()
        self.btn_rescan.setToolTip("Пересканувати музичні папки")
        self.btn_rescan.setIconSize(QSize(20, 20))
        self.btn_rescan.clicked.connect(self._rescan_sources)
        head.addWidget(self.btn_rescan)

        self.btn_drives = QToolButton()
        self.btn_drives.setToolTip("Музика на флешці або зовнішньому диску")
        self.btn_drives.setIconSize(QSize(20, 20))
        self.btn_drives.clicked.connect(self._show_drives_menu)
        head.addWidget(self.btn_drives)

        self.btn_youtube = QToolButton()
        self.btn_youtube.setToolTip("Додати музику з YouTube за посиланням")
        self.btn_youtube.setIconSize(QSize(20, 20))
        self.btn_youtube.clicked.connect(self._add_youtube_playlist)
        head.addWidget(self.btn_youtube)
        layout.addLayout(head)

        playlist_row = QHBoxLayout()
        playlist_row.setSpacing(6)
        self.playlist_combo = QComboBox()
        self.playlist_combo.setToolTip("Обери плейліст або всю бібліотеку")
        self.playlist_combo.currentIndexChanged.connect(self._playlist_changed)
        playlist_row.addWidget(self.playlist_combo, 1)

        self.btn_new_playlist = QToolButton()
        self.btn_new_playlist.setToolTip("Створити новий плейліст")
        self.btn_new_playlist.setIconSize(QSize(18, 18))
        self.btn_new_playlist.clicked.connect(self._new_playlist)
        playlist_row.addWidget(self.btn_new_playlist)

        self.btn_playlist_menu = QToolButton()
        self.btn_playlist_menu.setToolTip("Керування плейлістами")
        self.btn_playlist_menu.setIconSize(QSize(18, 18))
        self.btn_playlist_menu.clicked.connect(self._show_playlist_menu)
        playlist_row.addWidget(self.btn_playlist_menu)
        layout.addLayout(playlist_row)
        self._refresh_playlist_combo()

        sort_row = QHBoxLayout()
        sort_label = QLabel("Сортувати:")
        sort_label.setObjectName("Tiny")
        self.sort_combo = QComboBox()
        self.sort_combo.addItem("За файлом", "path")
        self.sort_combo.addItem("За назвою", "title")
        self.sort_combo.addItem("За виконавцем", "artist")
        self.sort_combo.addItem("За альбомом", "album")
        self.sort_combo.addItem("За тривалістю", "duration")
        self.sort_combo.currentIndexChanged.connect(self._sort_changed)
        sort_row.addWidget(sort_label)
        sort_row.addWidget(self.sort_combo, 1)
        layout.addLayout(sort_row)

        self.delegate = TrackDelegate(self)
        self.delegate.cover_provider = self._list_cover
        self.playlist = QListWidget()
        self.playlist.setObjectName("Playlist")
        self.playlist.setItemDelegate(self.delegate)
        self.playlist.setMouseTracking(True)
        self.playlist.setUniformItemSizes(True)
        self.playlist.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.playlist.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.playlist.itemDoubleClicked.connect(self._playlist_activated)
        self.playlist.setContextMenuPolicy(Qt.CustomContextMenu)
        self.playlist.customContextMenuRequested.connect(self._playlist_context_menu)
        layout.addWidget(self.playlist, 1)

        hint = QLabel(
            "Подвійний клік — відтворити.\n"
            "«+» біля списку — додати треки, «+» біля назви — новий плейліст.\n"
            "Правий клік — додати пісню/альбом до плейліста.\n"
            "Кнопка з диском — музика з флешки. Файли можна перетягнути у вікно."
        )
        hint.setObjectName("Tiny")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    def _build_center_card(self):
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 20)
        layout.setSpacing(8)

        top = QLabel("ЗАРАЗ ГРАЄ")
        top.setObjectName("Tiny")
        top.setAlignment(Qt.AlignHCenter)
        top.setStyleSheet("letter-spacing: 3px;")
        layout.addWidget(top)

        self.vinyl = VinylWidget()
        layout.addWidget(self.vinyl, 1)

        self.now_title = QLabel("Обери трек")
        self.now_title.setObjectName("NowTitle")
        self.now_title.setAlignment(Qt.AlignHCenter)
        self.now_title.setWordWrap(True)
        layout.addWidget(self.now_title)

        self.now_sub = QLabel("Твоя музика ще не завантажена")
        self.now_sub.setObjectName("NowSub")
        self.now_sub.setAlignment(Qt.AlignHCenter)
        self.now_sub.setWordWrap(True)
        layout.addWidget(self.now_sub)

        chips = QHBoxLayout()
        chips.setSpacing(8)
        chips.addStretch(1)
        self.chip_format = QLabel("")
        self.chip_year = QLabel("")
        self.chip_quality = QLabel("")
        for chip in (self.chip_format, self.chip_year, self.chip_quality):
            chip.setObjectName("Chip")
            chip.setVisible(False)
            chips.addWidget(chip)
        chips.addStretch(1)
        layout.addLayout(chips)
        return card

    def _build_side_column(self):
        column = QWidget()
        column.setFixedWidth(300)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        art_card = QFrame()
        art_card.setObjectName("Card")
        art_layout = QVBoxLayout(art_card)
        art_layout.setContentsMargins(14, 14, 14, 14)
        art_layout.setSpacing(8)
        self.album_art = AlbumArtView()
        art_layout.addWidget(self.album_art)
        self.album_name = QLabel("Без альбому")
        self.album_name.setObjectName("SectionTitle")
        self.album_name.setWordWrap(True)
        self.album_artist = QLabel("")
        self.album_artist.setObjectName("Muted")
        self.album_artist.setWordWrap(True)
        art_layout.addWidget(self.album_name)
        art_layout.addWidget(self.album_artist)
        layout.addWidget(art_card)

        details_card = QFrame()
        details_card.setObjectName("Card")
        details_layout = QVBoxLayout(details_card)
        details_layout.setContentsMargins(16, 14, 16, 14)
        details_layout.setSpacing(8)
        details_title = QLabel("Деталі")
        details_title.setObjectName("SectionTitle")
        details_layout.addWidget(details_title)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(7)
        self.detail_values = {}
        rows = [
            ("format", "Формат"),
            ("quality", "Якість"),
            ("samplerate", "Частота"),
            ("channels", "Канали"),
            ("size", "Розмір"),
            ("year", "Рік"),
        ]
        for row, (key, label_text) in enumerate(rows):
            key_label = QLabel(label_text)
            key_label.setObjectName("DetailKey")
            value_label = QLabel("—")
            value_label.setObjectName("DetailValue")
            value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            grid.addWidget(key_label, row, 0)
            grid.addWidget(value_label, row, 1)
            self.detail_values[key] = value_label
        grid.setColumnStretch(1, 1)
        details_layout.addLayout(grid)

        eq_title = QLabel("ВІЗУАЛІЗАЦІЯ")
        eq_title.setObjectName("Tiny")
        eq_title.setStyleSheet("letter-spacing: 2px;")
        details_layout.addWidget(eq_title)
        self.equalizer = EqualizerBars()
        details_layout.addWidget(self.equalizer)
        layout.addWidget(details_card)
        layout.addStretch(1)
        return column

    def _build_player_bar(self):
        bar = QFrame()
        bar.setObjectName("PlayerBar")
        layout = QVBoxLayout(bar)
        layout.setContentsMargins(20, 12, 20, 12)
        layout.setSpacing(8)

        seek_row = QHBoxLayout()
        seek_row.setSpacing(12)
        self.time_current = QLabel("0:00")
        self.time_current.setObjectName("Time")
        self.time_current.setMinimumWidth(64)
        self.time_current.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.seek = ClickSlider(Qt.Horizontal)
        self.seek.setRange(0, 0)
        self.seek.setEnabled(False)
        self.seek.sliderPressed.connect(self._seek_pressed)
        self.seek.sliderReleased.connect(self._seek_released)
        self.seek.sliderMoved.connect(self._seek_moved)
        self.time_total = QLabel("0:00")
        self.time_total.setObjectName("Time")
        self.time_total.setMinimumWidth(64)
        seek_row.addWidget(self.time_current)
        seek_row.addWidget(self.seek, 1)
        seek_row.addWidget(self.time_total)
        layout.addLayout(seek_row)

        controls = QHBoxLayout()
        controls.setSpacing(10)

        self.btn_shuffle = QToolButton()
        self.btn_shuffle.setObjectName("Toggle")
        self.btn_shuffle.setCheckable(True)
        self.btn_shuffle.setIconSize(QSize(21, 21))
        self.btn_shuffle.setToolTip("Перемішувати")
        self.btn_shuffle.setChecked(self.shuffle)
        self.btn_shuffle.clicked.connect(self._toggle_shuffle)
        controls.addWidget(self.btn_shuffle)

        self.btn_repeat = QToolButton()
        self.btn_repeat.setObjectName("Toggle")
        self.btn_repeat.setCheckable(True)
        self.btn_repeat.setIconSize(QSize(21, 21))
        self.btn_repeat.clicked.connect(self._cycle_repeat)
        controls.addWidget(self.btn_repeat)
        controls.addStretch(1)

        self.btn_prev = QToolButton()
        self.btn_prev.setIconSize(QSize(26, 26))
        self.btn_prev.setToolTip("Попередній трек (B)")
        self.btn_prev.clicked.connect(self._prev_track)
        controls.addWidget(self.btn_prev)

        self.btn_play = QToolButton()
        self.btn_play.setObjectName("Play")
        self.btn_play.setFixedSize(62, 62)
        self.btn_play.setIconSize(QSize(30, 30))
        self.btn_play.setToolTip("Відтворити / пауза (Пробіл)")
        self.btn_play.clicked.connect(self._toggle_play)
        controls.addWidget(self.btn_play)

        self.btn_next = QToolButton()
        self.btn_next.setIconSize(QSize(26, 26))
        self.btn_next.setToolTip("Наступний трек (N)")
        self.btn_next.clicked.connect(self._next_track)
        controls.addWidget(self.btn_next)
        controls.addStretch(1)

        self.btn_mute = QToolButton()
        self.btn_mute.setIconSize(QSize(22, 22))
        self.btn_mute.setToolTip("Вимкнути / увімкнути звук")
        self.btn_mute.clicked.connect(self._toggle_mute)
        controls.addWidget(self.btn_mute)

        self.volume = ClickSlider(Qt.Horizontal)
        self.volume.setObjectName("Volume")
        self.volume.setRange(0, 120)
        self.volume.setFixedWidth(130)
        initial_volume = get_value(self.settings, "player/volume")
        self.volume.setValue(initial_volume)
        self.volume.valueChanged.connect(self._volume_changed)
        controls.addWidget(self.volume)

        self.volume_label = QLabel("%d%%" % initial_volume)
        self.volume_label.setObjectName("Time")
        self.volume_label.setMinimumWidth(44)
        self.volume_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        controls.addWidget(self.volume_label)
        layout.addLayout(controls)
        return bar

    # --------------------------------------------------------------- engine
    def _bind_engine(self):
        self.engine.positionChanged.connect(self._on_position)
        self.engine.durationChanged.connect(self._on_duration)
        self.engine.pauseChanged.connect(self._on_pause)
        self.engine.volumeChanged.connect(self._on_engine_volume)
        self.engine.mediaInfoChanged.connect(self._on_media_info)
        self.engine.fileLoaded.connect(self._on_file_loaded)
        self.engine.endFile.connect(self._on_end_file)
        self.engine.errorOccurred.connect(self._on_engine_error)
        self.engine.connected.connect(lambda: _startup_log("engine: connected"))

    def _on_engine_error(self, message):
        _startup_log("engine: error %s" % message)
        self.statusBar().showMessage(message)
        if not self._engine_error_shown:
            self._engine_error_shown = True
            QTimer.singleShot(
                100, lambda: QMessageBox.warning(self, "Herter Music", message)
            )

    def _on_position(self, position):
        self.position = max(0.0, float(position))
        if self.user_seeking:
            return
        if self.seek.maximum() > 0:
            self.seek.setValue(int(min(self.position * 1000.0, self.seek.maximum())))
        self.time_current.setText(fmt_duration(self.position))
        mini = getattr(self, "mini", None)
        if mini is not None:
            mini.set_times(self.position, self.duration)

    def _on_duration(self, duration):
        self.duration = max(0.0, float(duration))
        milliseconds = int(self.duration * 1000)
        if milliseconds > 0:
            self.seek.setEnabled(True)
            self.seek.setMaximum(milliseconds)
            self.time_total.setText(fmt_duration(self.duration))
        else:
            self.time_total.setText("0:00")
        mini = getattr(self, "mini", None)
        if mini is not None:
            mini.set_times(self.position, self.duration)

    def _on_pause(self, paused):
        self.playing = (not paused) and self.engine_has_file
        self._update_playing_ui()

    def _on_engine_volume(self, value):
        self._syncing_volume = True
        self.volume.setValue(max(0, min(120, int(value))))
        self.volume_label.setText("%d%%" % int(value))
        self._syncing_volume = False
        if value > 0:
            self.muted = False
        self._update_volume_icon()

    def _on_media_info(self, info):
        params = info.get("audio-params") or {}
        file_format = info.get("file-format")
        if file_format:
            text = str(file_format).upper()
            if text:
                self.detail_values["format"].setText(text)
                self.chip_format.setText(text)
                self.chip_format.setVisible(True)
        try:
            samplerate = int(params.get("samplerate") or 0)
        except (TypeError, ValueError):
            samplerate = 0
        if samplerate:
            text = "%.1f кГц" % (samplerate / 1000.0)
            self.detail_values["samplerate"].setText(text)
        try:
            channels = int(params.get("channel-count") or 0)
        except (TypeError, ValueError):
            channels = 0
        if channels:
            self.detail_values["channels"].setText(self._channels_text(channels))

    def _on_file_loaded(self):
        self.engine_has_file = True
        self._update_playing_ui()
        if self.pending_resume is not None:
            position = self.pending_resume
            self.pending_resume = None
            if position and position > 1.0:
                QTimer.singleShot(200, lambda: self.engine.seek(position))

    def _on_end_file(self, reason):
        if reason == "eof":
            if self.repeat_mode == 2 and self.current_index >= 0:
                self.play_index(self.current_index)
                return
            next_index = self._next_index(auto=True)
            if next_index is None:
                self.engine_has_file = False
                self.playing = False
                self._update_playing_ui()
                self.seek.setValue(self.seek.maximum())
            else:
                self.play_index(next_index)
        elif reason == "error":
            self.statusBar().showMessage("Не вдалося відтворити файл — пропускаю.")
            next_index = self._next_index(auto=True)
            if next_index is not None:
                self.play_index(next_index)

    # -------------------------------------------------------------- playback
    def _toggle_play(self):
        if self.engine_has_file:
            self.engine.toggle_pause()
            return
        if self.current_index >= 0:
            self.play_index(self.current_index, resume=self.resume_position)
            self.resume_position = 0.0
            return
        if self.view:
            self.play_index(0)
        elif self.playlist.count():
            item = self.playlist.item(0)
            data = item.data(Qt.UserRole)
            self._play_path(data.get("path"))

    def play_index(self, index, resume=0.0):
        if index < 0 or index >= len(self.view):
            return
        track = self.view[index]
        self.current_index = index
        self.current_path = track["path"]
        self.resume_position = 0.0
        self.pending_resume = resume if resume and resume > 1.0 else None
        self._display_track(track)
        self.delegate.playing_path = track["path"]
        self.playlist.viewport().update()
        self._select_path_in_list(track["path"])
        self.settings.setValue("state/last_path", track["path"])
        self.settings.setValue("state/last_position", resume or 0)

        if track.get("source") == "youtube":
            self._play_youtube(track)
            return

        self.engine_has_file = True
        self.playing = True
        self.engine.play(track["path"])
        self._update_playing_ui()
        self.statusBar().showMessage(
            "Грає: %s — %s" % (track.get("title", ""), track.get("artist", ""))
        )

    def _play_path(self, path):
        index = self.path_to_index.get(path)
        if index is not None:
            self.play_index(index)

    def _play_youtube(self, track):
        url = track.get("webpage_url") or ""
        if not url and track.get("video_id"):
            url = "https://www.youtube.com/watch?v=%s" % track["video_id"]
        if not url:
            self.statusBar().showMessage("Немає посилання на відео YouTube")
            return
        self._yt_token += 1
        token = self._yt_token
        self.engine_has_file = False
        self.playing = False
        self._update_playing_ui()
        self.statusBar().showMessage(
            "Готую потік YouTube: %s…" % track.get("title", "")
        )
        task = StreamResolveTask(token, url, self)
        task.done.connect(self._on_yt_stream_ready)
        task.failed.connect(self._on_yt_stream_failed)
        self._yt_resolve_tasks[token] = task
        task.start()

    def _on_yt_stream_ready(self, token, stream_url):
        task = self._yt_resolve_tasks.pop(token, None)
        if task is not None:
            task.deleteLater()
        if token != self._yt_token:
            return
        self.engine_has_file = True
        self.playing = True
        self.engine.play(stream_url)
        self._update_playing_ui()
        track = self._current_track()
        if track is not None:
            self.statusBar().showMessage(
                "Грає з YouTube: %s" % track.get("title", "")
            )

    def _on_yt_stream_failed(self, token, message):
        task = self._yt_resolve_tasks.pop(token, None)
        if task is not None:
            task.deleteLater()
        if token != self._yt_token:
            return
        self.engine_has_file = False
        self.playing = False
        self._update_playing_ui()
        self.statusBar().showMessage("Не вдалося відтворити YouTube: %s" % message)

    def _current_track(self):
        if 0 <= self.current_index < len(self.view):
            return self.view[self.current_index]
        return None

    def _next_index(self, auto=False):
        if not self.view:
            return None
        if self.shuffle:
            if len(self.view) == 1:
                return self.current_index if self.current_index >= 0 else 0
            choices = [i for i in range(len(self.view)) if i != self.current_index]
            return random.choice(choices) if choices else None
        if self.current_index < 0:
            return 0
        next_index = self.current_index + 1
        if next_index >= len(self.view):
            if auto and self.repeat_mode == 0:
                return None
            next_index = 0
        return next_index

    def _prev_index(self):
        if not self.view:
            return None
        if self.shuffle:
            if len(self.view) == 1:
                return self.current_index if self.current_index >= 0 else 0
            choices = [i for i in range(len(self.view)) if i != self.current_index]
            return random.choice(choices) if choices else None
        if self.current_index <= 0:
            return len(self.view) - 1 if self.current_index == 0 else 0
        return self.current_index - 1

    def _next_track(self):
        index = self._next_index(auto=False)
        if index is not None:
            self.play_index(index)

    def _prev_track(self):
        if self.engine_has_file and self.position > 3.0:
            self.engine.seek(0)
            return
        index = self._prev_index()
        if index is not None:
            self.play_index(index)

    def _toggle_shuffle(self):
        self.shuffle = not self.shuffle
        self.btn_shuffle.setChecked(self.shuffle)
        self.settings.setValue("player/shuffle", self.shuffle)
        self._update_toggle_icons()
        self.statusBar().showMessage(
            "Перемішування: %s" % ("увімкнено" if self.shuffle else "вимкнено")
        )

    def _cycle_repeat(self):
        self.repeat_mode = (self.repeat_mode + 1) % 3
        self.btn_repeat.setChecked(self.repeat_mode != 0)
        self.settings.setValue("player/repeat", self.repeat_mode)
        self._update_toggle_icons()
        labels = {0: "вимкнено", 1: "увесь плейлист", 2: "один трек"}
        self.statusBar().showMessage("Повтор: %s" % labels[self.repeat_mode])

    def _toggle_mute(self):
        if self.muted or self.volume.value() == 0:
            self.muted = False
            self.volume.setValue(self._last_volume or 50)
        else:
            self._last_volume = max(1, self.volume.value())
            self.muted = True
            self.volume.setValue(0)
        self._update_volume_icon()

    def _volume_changed(self, value):
        self.volume_label.setText("%d%%" % value)
        if value > 0:
            self.muted = False
            self._last_volume = value
        self._update_volume_icon()
        if not self._syncing_volume:
            self.engine.set_volume(value)

    # ----------------------------------------------------------------- seek
    def _seek_pressed(self):
        self.user_seeking = True

    def _seek_moved(self, value):
        self.user_seeking = True
        self.time_current.setText(fmt_duration(value / 1000.0))

    def _seek_released(self):
        seconds = self.seek.value() / 1000.0
        self.user_seeking = False
        self.engine.seek(seconds)
        self.time_current.setText(fmt_duration(seconds))
        mini = getattr(self, "mini", None)
        if mini is not None:
            mini.set_times(seconds, self.duration)

    # ------------------------------------------------------------- track view
    def _display_track(self, track):
        title = track.get("title") or os.path.basename(track.get("path", ""))
        artist = track.get("artist") or ""
        album = track.get("album") or ""
        self.now_title.setText(title)
        if artist and album:
            self.now_sub.setText("%s — %s" % (artist, album))
        else:
            self.now_sub.setText(artist or album or "Без метаданих")
        self.setWindowTitle("%s — Herter Music" % title)

        file_format = track.get("format") or ""
        if file_format:
            self.chip_format.setText(file_format)
            self.chip_format.setVisible(True)
        else:
            self.chip_format.setVisible(False)

        year = str(track.get("year") or "").strip()
        if year:
            self.chip_year.setText(year)
            self.chip_year.setVisible(True)
        else:
            self.chip_year.setVisible(False)

        bitrate = int(track.get("bitrate") or 0)
        if bitrate:
            self.chip_quality.setText("%d kbps" % bitrate)
            self.chip_quality.setVisible(True)
        else:
            self.chip_quality.setVisible(False)

        self.album_name.setText(album or "Без альбому")
        self.album_artist.setText(artist or "Невідомий виконавець")

        if track.get("source") == "youtube":
            cover = self._youtube_cover(track)
        else:
            cover = self._cover_for(track.get("path"))
        letter = self._cover_letter(album or artist)
        self.album_art.set_cover(cover, letter)
        self.vinyl.set_cover(cover, letter)
        self.mini.set_cover(cover, letter)
        self.mini.set_track(title, self.now_sub.text())

        self.detail_values["format"].setText(file_format or "—")
        self.detail_values["quality"].setText(
            "%d kbps" % bitrate if bitrate else "—"
        )
        samplerate = int(track.get("samplerate") or 0)
        self.detail_values["samplerate"].setText(
            "%.1f кГц" % (samplerate / 1000.0) if samplerate else "—"
        )
        channels = int(track.get("channels") or 0)
        self.detail_values["channels"].setText(
            self._channels_text(channels) if channels else "—"
        )
        size = int(track.get("size") or 0)
        if size:
            if size >= 1024 * 1024 * 1024:
                size_text = "%.2f ГБ" % (size / (1024.0 * 1024.0 * 1024.0))
            else:
                size_text = "%.1f МБ" % (size / (1024.0 * 1024.0))
        else:
            size_text = "—"
        self.detail_values["size"].setText(size_text)
        self.detail_values["year"].setText(year or "—")

        duration = float(track.get("duration") or 0)
        if duration > 0:
            self.seek.setEnabled(True)
            self.seek.setMaximum(int(duration * 1000))
            self.time_total.setText(fmt_duration(duration))
        else:
            self.seek.setMaximum(0)
            self.time_total.setText("0:00")
        self.seek.setValue(0)
        self.time_current.setText("0:00")
        self.mini.set_times(0.0, duration)

    def _channels_text(self, channels):
        if channels == 1:
            return "Моно"
        if channels == 2:
            return "Стерео"
        return "%d кан." % channels

    def _cover_letter(self, text):
        for char in (text or ""):
            if char.isalnum():
                return char.upper()
        return "♪"

    def _cover_for(self, path):
        if not path:
            return None
        if path in self._cover_cache:
            cached = self._cover_cache[path]
            return cached if isinstance(cached, QPixmap) else None
        data = None
        try:
            data = load_cover_bytes(path)
        except Exception:
            data = None
        pixmap = None
        if data:
            image = QImage.fromData(data)
            if not image.isNull():
                pixmap = QPixmap.fromImage(image)
                if pixmap.width() > 1200 or pixmap.height() > 1200:
                    pixmap = pixmap.scaled(
                        1200, 1200, Qt.KeepAspectRatio, Qt.SmoothTransformation
                    )
        self._cover_cache[path] = pixmap if pixmap is not None else False
        if len(self._cover_cache) > 40:
            first_key = next(iter(self._cover_cache))
            self._cover_cache.pop(first_key, None)
        return pixmap

    def _pixmap_from_file(self, path):
        if not path or not os.path.isfile(path):
            return None
        key = "\0yt:" + path
        if key in self._cover_cache:
            cached = self._cover_cache[key]
            return cached if isinstance(cached, QPixmap) else None
        pixmap = None
        try:
            with open(path, "rb") as handle:
                data = handle.read()
            image = QImage.fromData(data)
            if not image.isNull():
                pixmap = QPixmap.fromImage(image)
        except OSError:
            pixmap = None
        self._cover_cache[key] = pixmap if pixmap is not None else False
        return pixmap

    def _list_cover(self, track):
        if not isinstance(track, dict):
            return None
        if track.get("source") == "youtube":
            return self._youtube_cover(track)
        path = track.get("path")
        return self._cover_for(path) if path else None

    def _load_youtube_cover_file(self, path):
        pixmap = self._pixmap_from_file(path)
        if pixmap is not None:
            return pixmap
        try:
            os.remove(path)
        except OSError:
            pass
        self._cover_cache.pop("\0yt:" + path, None)
        return None

    def _youtube_cover(self, track):
        path = track.get("cover_path")
        if path and os.path.isfile(path):
            pixmap = self._load_youtube_cover_file(path)
            if pixmap is not None:
                return pixmap
            track["cover_path"] = ""
        self._request_youtube_thumb(track)
        return None

    def _request_youtube_thumb(self, track):
        video_id = track.get("video_id") or ""
        if not video_id or video_id in self._yt_thumb_tasks:
            return
        destination = thumb_path_for(COVERS_DIR, video_id)
        if os.path.isfile(destination):
            pixmap = self._load_youtube_cover_file(destination)
            if pixmap is not None:
                track["cover_path"] = destination
                self._yt_save_timer.start()
                self._playlists_save_timer.start()
                return pixmap
            track["cover_path"] = ""
        url = "https://i.ytimg.com/vi/%s/hqdefault.jpg" % video_id
        task = ThumbnailTask(video_id, url, destination, self)
        task.done.connect(self._on_yt_thumb_ready)
        task.failed.connect(self._on_yt_thumb_failed)
        self._yt_thumb_tasks[video_id] = task
        task.start()

    def _on_yt_thumb_ready(self, video_id, path):
        task = self._yt_thumb_tasks.pop(video_id, None)
        if task is not None:
            task.deleteLater()
        for playlist in self.yt_playlists.values():
            for entry in playlist.get("entries") or []:
                if isinstance(entry, dict) and entry.get("video_id") == video_id:
                    entry["cover_path"] = path
        for items in self.playlists.values():
            for entry in items:
                if (
                    isinstance(entry, dict)
                    and entry.get("source") == "youtube"
                    and entry.get("video_id") == video_id
                ):
                    entry["cover_path"] = path
        self._yt_save_timer.start()
        self._playlists_save_timer.start()
        self.playlist.viewport().update()
        track = self._current_track()
        if track is None or track.get("video_id") != video_id:
            return
        cover = self._pixmap_from_file(path)
        if cover is None:
            return
        letter = self._cover_letter(
            track.get("album") or track.get("artist") or ""
        )
        self.album_art.set_cover(cover, letter)
        self.vinyl.set_cover(cover, letter)
        self.mini.set_cover(cover, letter)

    def _on_yt_thumb_failed(self, video_id, _message):
        task = self._yt_thumb_tasks.pop(video_id, None)
        if task is not None:
            task.deleteLater()

    # --------------------------------------------------------- play list ops
    def _search_changed(self, _text):
        self._search_timer.start()

    def _rebuild_playlist(self):
        text = self.search.text().strip().lower()
        if self.active_yt is not None:
            self._rebuild_youtube_playlist(text)
            return
        rows = []
        if self.active_playlist is not None:
            for index, item in enumerate(
                self.playlists.get(self.active_playlist, [])
            ):
                track = self._playlist_track(item)
                if track is None:
                    continue
                if text:
                    haystack = " ".join(
                        str(track.get(key, ""))
                        for key in ("title", "artist", "album", "path")
                    ).lower()
                    if text not in haystack:
                        continue
                rows.append((index, track))
        else:
            for index, track in enumerate(self.tracks):
                if text:
                    haystack = " ".join(
                        str(track.get(key, ""))
                        for key in ("title", "artist", "album", "genre", "year", "path")
                    ).lower()
                    if text not in haystack:
                        continue
                rows.append((index, track))

            if self.sort_key == "title":
                rows.sort(key=lambda row: (
                    (row[1].get("title") or "").lower(),
                    (row[1].get("artist") or "").lower(),
                ))
            elif self.sort_key == "artist":
                rows.sort(key=lambda row: (
                    (row[1].get("artist") or "").lower(),
                    (row[1].get("album") or "").lower(),
                    self._track_number(row[1]),
                    (row[1].get("title") or "").lower(),
                ))
            elif self.sort_key == "album":
                rows.sort(key=lambda row: (
                    (row[1].get("album") or "").lower(),
                    self._track_number(row[1]),
                    (row[1].get("title") or "").lower(),
                ))
            elif self.sort_key == "duration":
                rows.sort(key=lambda row: float(row[1].get("duration") or 0))
            else:
                rows.sort(key=lambda row: (row[1].get("path") or "").lower())

        self.view = [track for _index, track in rows]
        self.view_path_to_index = {
            track["path"]: index for index, track in enumerate(self.view)
        }
        self.path_to_index = self.view_path_to_index
        if self.current_path:
            view_index = self.view_path_to_index.get(self.current_path)
            self.current_index = view_index if view_index is not None else -1

        self._update_count(len(rows))
        self._start_populate(rows)

    def _rebuild_youtube_playlist(self, text):
        playlist = self.yt_playlists.get(self.active_yt) or {}
        rows = list(playlist.get("entries") or [])
        if text:
            filtered = []
            for track in rows:
                haystack = " ".join(
                    str(track.get(key, ""))
                    for key in ("title", "artist", "album", "path")
                ).lower()
                if text in haystack:
                    filtered.append(track)
            rows = filtered

        self.view = rows
        self.view_path_to_index = {
            track["path"]: index for index, track in enumerate(rows)
        }
        self.path_to_index = self.view_path_to_index
        if self.current_path:
            view_index = self.view_path_to_index.get(self.current_path)
            self.current_index = view_index if view_index is not None else -1

        self._update_count(len(rows))
        self._start_populate([(index, track) for index, track in enumerate(rows)])

    def _start_populate(self, rows):
        self._populate_token += 1
        token = self._populate_token
        self._populate_rows = rows
        self._populate_pos = 0
        self.playlist.setUpdatesEnabled(True)
        self.playlist.blockSignals(True)
        self.playlist.clear()
        self.playlist.blockSignals(False)
        self.delegate.playing_path = self.current_path
        self.playlist.viewport().update()
        self.playlist.setUpdatesEnabled(False)
        if len(rows) > 2000:
            _startup_log("playlist: populate %d rows" % len(rows))
        self._populate_chunk(token)

    def _populate_chunk(self, token):
        if token != self._populate_token:
            return
        rows = self._populate_rows
        end = min(self._populate_pos + 400, len(rows))
        self.playlist.blockSignals(True)
        for _index, track in rows[self._populate_pos:end]:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, track)
            item.setSizeHint(QSize(0, 58))
            self.playlist.addItem(item)
        self.playlist.blockSignals(False)
        self._populate_pos = end
        if end < len(rows):
            QTimer.singleShot(0, lambda: self._populate_chunk(token))
            return
        self.playlist.setUpdatesEnabled(True)
        self._populate_rows = []
        self.playlist.viewport().update()
        if self.current_path:
            self._select_path_in_list(self.current_path)
        if len(rows) > 2000:
            _startup_log("playlist: populated %d rows" % len(rows))

    @staticmethod
    def _track_number(track):
        try:
            return int(track.get("track_no") or 0)
        except (TypeError, ValueError):
            return 0

    def _update_count(self, visible=None):
        if visible is None:
            visible = self.playlist.count()
        if self.active_yt is not None:
            total = len(
                (self.yt_playlists.get(self.active_yt) or {}).get("entries") or []
            )
        elif self.active_playlist is not None:
            total = len({
                self._playlist_item_key(item)
                for item in self.playlists.get(self.active_playlist, [])
                if self._playlist_item_key(item)
            })
        else:
            total = len(self.tracks)
        if visible == total:
            self.count_label.setText("%d треків" % total)
        else:
            self.count_label.setText("%d із %d" % (visible, total))

    def _select_path_in_list(self, path):
        for row in range(self.playlist.count()):
            item = self.playlist.item(row)
            data = item.data(Qt.UserRole) or {}
            if data.get("path") == path:
                self.playlist.setCurrentItem(item)
                self.playlist.scrollToItem(item, QAbstractItemView.PositionAtCenter)
                return

    def _sort_changed(self):
        self.sort_key = self.sort_combo.currentData()
        self._rebuild_playlist()

    # -------------------------------------------------------------- playlists
    @staticmethod
    def _playlist_item_key(item):
        if isinstance(item, str):
            return item.strip()
        if isinstance(item, dict):
            if item.get("source") == "youtube":
                return item.get("path") or (
                    "yt:%s" % item.get("video_id", "")
                )
            path = item.get("path")
            return path.strip() if isinstance(path, str) else ""
        return ""

    def _playlist_track(self, item):
        key = self._playlist_item_key(item)
        if not key:
            return None
        if isinstance(item, dict):
            if item.get("source") == "youtube":
                video_id = item.get("video_id") or ""
                if not item.get("webpage_url") and video_id:
                    item["webpage_url"] = (
                        "https://www.youtube.com/watch?v=%s" % video_id
                    )
                if video_id:
                    cached = thumb_path_for(COVERS_DIR, video_id)
                    current = item.get("cover_path")
                    if os.path.isfile(cached) and not (
                        current and os.path.isfile(current)
                    ):
                        item["cover_path"] = cached
                return item
            path = item.get("path")
            if path:
                for track in self.tracks:
                    if track.get("path") == path:
                        return track
            return item
        for track in self.tracks:
            if track.get("path") == item:
                return track
        return None

    def _load_playlists(self):
        self.playlists = {}
        try:
            with open(PLAYLISTS_PATH, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        for name, items in data.items():
            if not isinstance(name, str) or not isinstance(items, list):
                continue
            cleaned = []
            seen = set()
            for item in items:
                if isinstance(item, str):
                    key = item.strip()
                    if not key or key in seen:
                        continue
                    cleaned.append(key)
                    seen.add(key)
                    continue
                if not isinstance(item, dict):
                    continue
                if item.get("source") != "youtube":
                    continue
                key = self._playlist_item_key(item)
                if not key or key in seen:
                    continue
                copied = dict(item)
                copied["source"] = "youtube"
                cleaned.append(copied)
                seen.add(key)
            self.playlists[name] = cleaned

    def _save_playlists(self):
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            temporary = PLAYLISTS_PATH + ".tmp"
            with open(temporary, "w", encoding="utf-8") as handle:
                json.dump(self.playlists, handle, ensure_ascii=False, indent=2)
            os.replace(temporary, PLAYLISTS_PATH)
        except OSError:
            pass

    def _load_youtube(self):
        self.yt_playlists = {}
        try:
            with open(YOUTUBE_PATH, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        for name, playlist in data.items():
            if not isinstance(name, str) or not isinstance(playlist, dict):
                continue
            entries = playlist.get("entries")
            if not isinstance(entries, list):
                continue
            cleaned = [entry for entry in entries if isinstance(entry, dict)]
            playlist["entries"] = cleaned
            self.yt_playlists[name] = playlist

    def _save_youtube(self):
        try:
            os.makedirs(CONFIG_DIR, exist_ok=True)
            temporary = YOUTUBE_PATH + ".tmp"
            with open(temporary, "w", encoding="utf-8") as handle:
                json.dump(self.yt_playlists, handle, ensure_ascii=False, indent=2)
            os.replace(temporary, YOUTUBE_PATH)
        except OSError:
            pass

    def _unique_youtube_name(self, base):
        name = (base or "").strip() or "Плейлист YouTube"
        if name not in self.yt_playlists and name not in self.playlists:
            return name
        counter = 2
        while (
            "%s (%d)" % (name, counter) in self.yt_playlists
            or "%s (%d)" % (name, counter) in self.playlists
        ):
            counter += 1
        return "%s (%d)" % (name, counter)

    def _refresh_playlist_combo(self):
        combo = getattr(self, "playlist_combo", None)
        if combo is None:
            return
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("Уся бібліотека", None)
        for name in self.playlists:
            combo.addItem(name, name)
        if self.yt_playlists:
            combo.insertSeparator(combo.count())
            for name in self.yt_playlists:
                combo.addItem("YouTube • %s" % name, ("yt", name))
        target = ("yt", self.active_yt) if self.active_yt else self.active_playlist
        index = combo.findData(target)
        combo.setCurrentIndex(index if index >= 0 else 0)
        combo.blockSignals(False)

    def _playlist_changed(self, _index=None):
        if not hasattr(self, "playlist_combo"):
            return
        data = self.playlist_combo.currentData()
        if isinstance(data, tuple) and len(data) == 2 and data[0] == "yt":
            self.active_yt = data[1]
            self.active_playlist = None
        else:
            self.active_yt = None
            self.active_playlist = data
        self._rebuild_playlist()
        self._update_count(len(self.view))

    def _unique_playlist_name(self, base):
        name = (base or "").strip() or "Новий плейліст"
        if name not in self.playlists:
            return name
        counter = 2
        while "%s (%d)" % (name, counter) in self.playlists:
            counter += 1
        return "%s (%d)" % (name, counter)

    def _new_playlist(self):
        name, ok = QInputDialog.getText(
            self, "Новий плейліст", "Назва плейліста:", text="Мій плейліст"
        )
        if not ok:
            return
        name = self._unique_playlist_name(name)
        self.playlists[name] = []
        self.active_playlist = name
        self._save_playlists()
        self._refresh_playlist_combo()
        self._rebuild_playlist()
        self.statusBar().showMessage(
            "Створено плейліст «%s». Натисни «+», щоб додати треки." % name
        )

    def _add_youtube_playlist(self):
        text, ok = QInputDialog.getText(
            self,
            "YouTube",
            "Встав посилання на плейлист або відео YouTube:",
            text="",
        )
        if not ok:
            return
        url = (text or "").strip()
        if not url:
            return
        if not is_youtube_url(url):
            QMessageBox.warning(
                self,
                "YouTube",
                "Це не схоже на посилання YouTube.\n"
                "Приклад: https://www.youtube.com/playlist?list=…",
            )
            return
        self._fetch_youtube(url)

    def _fetch_youtube(self, url):
        if self._yt_loading:
            self.statusBar().showMessage("Вже завантажую інший плейлист YouTube…")
            return
        self._yt_loading = True
        self.statusBar().showMessage("Завантажую інформацію з YouTube…")
        task = PlaylistFetchTask(url, self)
        task.done.connect(self._on_youtube_loaded)
        task.failed.connect(self._on_youtube_failed)
        self._yt_task = task
        task.start()

    def _on_youtube_loaded(self, data):
        self._yt_loading = False
        task = self._yt_task
        self._yt_task = None
        if task is not None:
            task.deleteLater()
        entries = data.get("entries") or []
        if not entries:
            QMessageBox.warning(
                self,
                "YouTube",
                "У цьому плейлисті не знайдено відео.",
            )
            self.statusBar().showMessage("Плейлист YouTube порожній")
            return
        name = self._unique_youtube_name(data.get("title"))
        data["title"] = name
        self.yt_playlists[name] = data
        self._save_youtube()
        self.active_yt = name
        self.active_playlist = None
        self._refresh_playlist_combo()
        self._rebuild_playlist()
        self.statusBar().showMessage(
            "Додано плейлист YouTube «%s»: %d треків" % (name, len(entries))
        )

    def _on_youtube_failed(self, message):
        self._yt_loading = False
        task = self._yt_task
        self._yt_task = None
        if task is not None:
            task.deleteLater()
        self.statusBar().showMessage("Помилка YouTube: %s" % message)
        QMessageBox.warning(
            self,
            "YouTube",
            "Не вдалося завантажити плейлист.\n\n%s\n\n"
            "Перевір інтернет і чи встановлено yt-dlp." % message,
        )

    def _refresh_youtube_playlist(self):
        name = self.active_yt
        if name is None:
            return
        playlist = self.yt_playlists.get(name) or {}
        url = playlist.get("url")
        if not url:
            return
        if self._yt_loading:
            self.statusBar().showMessage("Вже завантажую інший плейлист YouTube…")
            return
        self._yt_loading = True
        self._yt_refresh_name = name
        self.statusBar().showMessage("Оновлюю плейлист YouTube…")
        task = PlaylistFetchTask(url, self)
        task.done.connect(self._on_youtube_refreshed)
        task.failed.connect(self._on_youtube_failed)
        self._yt_task = task
        task.start()

    def _on_youtube_refreshed(self, data):
        self._yt_loading = False
        task = self._yt_task
        self._yt_task = None
        if task is not None:
            task.deleteLater()
        name = getattr(self, "_yt_refresh_name", None)
        if name not in self.yt_playlists:
            return
        data["title"] = self.yt_playlists[name].get("title", name)
        self.yt_playlists[name] = data
        self._save_youtube()
        self._rebuild_playlist()
        self.statusBar().showMessage(
            "Плейлист YouTube оновлено: %d треків"
            % len(data.get("entries") or [])
        )

    def _delete_youtube_playlist(self):
        name = self.active_yt
        if name is None:
            return
        answer = QMessageBox.question(
            self,
            "Видалити плейлист YouTube",
            "Видалити плейлист «%s» з пам'яті програми?" % name,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self.yt_playlists.pop(name, None)
        self.active_yt = None
        self._save_youtube()
        self._refresh_playlist_combo()
        self._rebuild_playlist()
        self.statusBar().showMessage("Плейлист YouTube видалено")

    def _show_playlist_menu(self):
        menu = QMenu(self)
        rename = QAction("Перейменувати плейліст…", self)
        rename.setEnabled(self.active_playlist is not None)
        rename.triggered.connect(self._rename_playlist)
        delete = QAction("Видалити плейліст…", self)
        delete.setEnabled(self.active_playlist is not None)
        delete.triggered.connect(self._delete_playlist)
        add_files = QAction("Додати файли до плейліста…", self)
        add_files.setEnabled(self.active_playlist is not None)
        add_files.triggered.connect(self._add_files_to_active_playlist)
        add_album = QAction("Додати альбом до плейліста…", self)
        add_album.setEnabled(self.active_playlist is not None)
        add_album.triggered.connect(self._add_album_to_active_playlist)
        menu.addAction(rename)
        menu.addAction(delete)
        menu.addSeparator()
        menu.addAction(add_files)
        menu.addAction(add_album)
        menu.addSeparator()
        add_youtube = QAction("Додати плейлист YouTube…", self)
        add_youtube.triggered.connect(self._add_youtube_playlist)
        menu.addAction(add_youtube)
        if self.active_yt is not None:
            copy_menu = menu.addMenu("Додати весь плейлист у власний")
            entries = (
                self.yt_playlists.get(self.active_yt) or {}
            ).get("entries") or []
            for name in self.playlists:
                action = copy_menu.addAction(name)
                action.triggered.connect(
                    lambda _checked=False, n=name, e=entries:
                    self._add_youtube_entries_to_playlist(n, e)
                )
            copy_menu.addSeparator()
            copy_new = copy_menu.addAction("Новий плейліст…")
            copy_new.triggered.connect(
                lambda: self._add_youtube_entries_to_new_playlist(entries)
            )
            menu.addSeparator()
            refresh = QAction("Оновити з YouTube", self)
            refresh.triggered.connect(self._refresh_youtube_playlist)
            remove = QAction("Видалити плейлист YouTube…", self)
            remove.triggered.connect(self._delete_youtube_playlist)
            menu.addAction(refresh)
            menu.addAction(remove)
        button = getattr(self, "btn_playlist_menu", None)
        if button is not None:
            menu.exec_(button.mapToGlobal(button.rect().bottomLeft()))

    def _rename_playlist(self):
        old = self.active_playlist
        if old is None:
            return
        name, ok = QInputDialog.getText(
            self, "Перейменувати плейліст", "Нова назва:", text=old
        )
        name = (name or "").strip()
        if not ok or not name or name == old:
            return
        if name in self.playlists:
            self.statusBar().showMessage("Плейліст з такою назвою вже є")
            return
        self.playlists = {
            (name if key == old else key): value
            for key, value in self.playlists.items()
        }
        self.active_playlist = name
        self._save_playlists()
        self._refresh_playlist_combo()
        self._rebuild_playlist()

    def _delete_playlist(self):
        name = self.active_playlist
        if name is None:
            return
        answer = QMessageBox.question(
            self,
            "Видалити плейліст",
            "Видалити плейліст «%s»? Файли на диску не постраждають." % name,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self.playlists.pop(name, None)
        self.active_playlist = None
        self._save_playlists()
        self._refresh_playlist_combo()
        self._rebuild_playlist()
        self.statusBar().showMessage("Плейліст видалено")

    def _add_files_to_active_playlist(self):
        if self.active_playlist is None:
            return
        self._pending_playlist = self.active_playlist
        self._add_files_dialog()

    @staticmethod
    def _short_text(text, limit=30):
        text = (text or "").strip()
        if len(text) <= limit:
            return text
        return text[: max(1, limit - 1)].rstrip() + "…"

    @staticmethod
    def _album_label(artist, album):
        artist = (artist or "").strip()
        album = (album or "").strip() or "Без альбому"
        if artist:
            return "%s — %s" % (album, artist)
        return album

    def _album_tracks(self, album, artist=None):
        album = (album or "").strip().lower()
        artist = (artist or "").strip().lower()
        if not album:
            return []
        tracks = [
            track for track in self.tracks
            if (track.get("album") or "").strip().lower() == album
            and (
                not artist
                or (track.get("artist") or "").strip().lower() == artist
            )
        ]
        tracks.sort(key=lambda t: (
            (t.get("album") or "").lower(),
            self._track_number(t),
            (t.get("title") or "").lower(),
            (t.get("path") or "").lower(),
        ))
        return tracks

    def _add_paths_to_playlist(self, name, paths):
        if name not in self.playlists:
            return
        current = self.playlists[name]
        keys = {self._playlist_item_key(item) for item in current}
        added = 0
        for path in paths:
            key = (path or "").strip()
            if key and key not in keys:
                current.append(key)
                keys.add(key)
                added += 1
        if added:
            self._save_playlists()
            self._rebuild_playlist()
            self.statusBar().showMessage(
                "Додано у плейліст «%s»: %d" % (name, added)
            )

    def _add_album_to_playlist(self, name, album, artist=None):
        tracks = self._album_tracks(album, artist)
        paths = [t.get("path") for t in tracks if t.get("path")]
        if not paths:
            self.statusBar().showMessage("Альбом не знайдено")
            return
        self._add_paths_to_playlist(name, paths)

    def _add_album_to_new_playlist(self, album, artist=None):
        tracks = self._album_tracks(album, artist)
        paths = [t.get("path") for t in tracks if t.get("path")]
        if not paths:
            self.statusBar().showMessage("Альбом не знайдено")
            return
        suggested = (album or "Альбом").strip() or "Альбом"
        name, ok = QInputDialog.getText(
            self, "Новий плейліст", "Назва плейліста:", text=suggested
        )
        if not ok:
            return
        name = self._unique_playlist_name(name)
        self.playlists[name] = []
        self._add_paths_to_playlist(name, paths)
        self.active_yt = None
        self.active_playlist = name
        self._save_playlists()
        self._refresh_playlist_combo()
        self._rebuild_playlist()

    def _add_album_to_active_playlist(self):
        if self.active_playlist is None:
            self.statusBar().showMessage("Спочатку обери або створи плейліст")
            return
        entries = {}
        for track in self.tracks:
            album = (track.get("album") or "").strip()
            if not album:
                continue
            artist = (track.get("artist") or "").strip()
            key = (artist.lower(), album.lower())
            if key in entries:
                continue
            entries[key] = (album, artist)
        if not entries:
            self.statusBar().showMessage("У бібліотеці немає альбомів з тегами")
            return
        albums = sorted(
            entries.values(), key=lambda item: (item[1].lower(), item[0].lower())
        )
        labels = [self._album_label(artist, album) for album, artist in albums]
        label, ok = QInputDialog.getItem(
            self,
            "Додати альбом",
            "Обери альбом для плейліста «%s»:" % self.active_playlist,
            labels,
            0,
            False,
        )
        if not ok or not label:
            return
        index = labels.index(label)
        album, artist = albums[index]
        self._add_album_to_playlist(self.active_playlist, album, artist)

    def _add_track_to_playlist(self, name, track):
        if name not in self.playlists or not isinstance(track, dict):
            return False
        key = self._playlist_item_key(track)
        if not key:
            return False
        current = self.playlists[name]
        if any(self._playlist_item_key(item) == key for item in current):
            return False
        if track.get("source") == "youtube":
            current.append(dict(track))
        else:
            path = track.get("path")
            if not path:
                return False
            current.append(path)
        self._save_playlists()
        return True

    def _add_track_to_new_playlist(self, track):
        if not isinstance(track, dict):
            return
        name, ok = QInputDialog.getText(
            self, "Новий плейліст", "Назва плейліста:", text="Мій плейліст"
        )
        if not ok:
            return
        name = self._unique_playlist_name(name)
        self.playlists[name] = []
        self._add_track_to_playlist(name, track)
        self.active_yt = None
        self.active_playlist = name
        self._save_playlists()
        self._refresh_playlist_combo()
        self._rebuild_playlist()

    def _add_path_to_new_playlist(self, path):
        key = (path or "").strip()
        if not key:
            return
        name, ok = QInputDialog.getText(
            self, "Новий плейліст", "Назва плейліста:", text="Мій плейліст"
        )
        if not ok:
            return
        name = self._unique_playlist_name(name)
        self.playlists[name] = [key]
        self.active_playlist = name
        self._save_playlists()
        self._refresh_playlist_combo()
        self._rebuild_playlist()

    def _add_youtube_entries_to_playlist(self, name, entries):
        if name not in self.playlists:
            return
        current = self.playlists[name]
        keys = {self._playlist_item_key(item) for item in current}
        added = 0
        for entry in entries:
            if not isinstance(entry, dict) or entry.get("source") != "youtube":
                continue
            key = self._playlist_item_key(entry)
            if not key or key in keys:
                continue
            current.append(dict(entry))
            keys.add(key)
            added += 1
        if added:
            self._save_playlists()
            self._rebuild_playlist()
            self.statusBar().showMessage(
                "Додано у плейліст «%s»: %d" % (name, added)
            )

    def _add_youtube_entries_to_new_playlist(self, entries):
        name, ok = QInputDialog.getText(
            self, "Новий плейліст", "Назва плейліста:", text="Мій плейліст"
        )
        if not ok:
            return
        name = self._unique_playlist_name(name)
        self.playlists[name] = []
        self._add_youtube_entries_to_playlist(name, entries)
        self.active_yt = None
        self.active_playlist = name
        self._save_playlists()
        self._refresh_playlist_combo()
        self._rebuild_playlist()

    def _remove_from_active_playlist(self, key):
        name = self.active_playlist
        if name is None:
            return
        self.playlists[name] = [
            item
            for item in self.playlists.get(name, [])
            if self._playlist_item_key(item) != key
        ]
        self._save_playlists()
        self._rebuild_playlist()

    def _playlist_activated(self, item):
        data = item.data(Qt.UserRole) or {}
        self._play_path(data.get("path"))

    def _playlist_context_menu(self, position):
        item = self.playlist.itemAt(position)
        if item is None:
            return
        data = item.data(Qt.UserRole) or {}
        path = data.get("path")
        if data.get("source") == "youtube":
            self._youtube_context_menu(data, position)
            return
        menu = QMenu(self)
        action_play = QAction("Відтворити", self)
        action_play.triggered.connect(lambda: self._play_path(path))
        action_folder = QAction("Відкрити теку з файлом", self)
        action_folder.triggered.connect(
            lambda: self._open_folder(os.path.dirname(path))
        )
        action_remove = QAction("Прибрати з бібліотеки", self)
        action_remove.triggered.connect(lambda: self._remove_path(path))
        menu.addAction(action_play)
        menu.addAction(action_folder)

        add_menu = menu.addMenu("Додати до плейліста")
        for name in self.playlists:
            action = add_menu.addAction(name)
            action.triggered.connect(
                lambda _checked=False, n=name: self._add_paths_to_playlist(n, [path])
            )
        add_menu.addSeparator()
        action_new = add_menu.addAction("Новий плейліст…")
        action_new.triggered.connect(lambda: self._add_path_to_new_playlist(path))

        album = (data.get("album") or "").strip()
        artist = (data.get("artist") or "").strip()
        if album:
            album_label = self._album_label(artist, album)
            album_menu = menu.addMenu(
                "Додати альбом «%s»" % self._short_text(album_label, 34)
            )
            for name in self.playlists:
                action = album_menu.addAction(name)
                action.triggered.connect(
                    lambda _checked=False, n=name, a=album, ar=artist: (
                        self._add_album_to_playlist(n, a, ar)
                    )
                )
            album_menu.addSeparator()
            action_album_new = album_menu.addAction("Новий плейліст…")
            action_album_new.triggered.connect(
                lambda _checked=False, a=album, ar=artist: (
                    self._add_album_to_new_playlist(a, ar)
                )
            )

        if self.active_playlist is not None:
            action_from_playlist = QAction("Прибрати з цього плейліста", self)
            action_from_playlist.triggered.connect(
                lambda: self._remove_from_active_playlist(path)
            )
            menu.addAction(action_from_playlist)

        menu.addSeparator()
        menu.addAction(action_remove)
        menu.exec_(self.playlist.viewport().mapToGlobal(position))

    def _youtube_context_menu(self, data, position):
        menu = QMenu(self)
        play = QAction("Відтворити", self)
        play.triggered.connect(lambda: self._play_path(data.get("path")))
        menu.addAction(play)
        url = data.get("webpage_url")
        if url:
            open_url = QAction("Відкрити на YouTube", self)
            open_url.triggered.connect(lambda: self._open_url(url))
            menu.addAction(open_url)
        menu.addSeparator()
        add_menu = menu.addMenu("Додати до плейліста")
        for name in self.playlists:
            action = add_menu.addAction(name)
            action.triggered.connect(
                lambda _checked=False, n=name: self._add_track_to_playlist(n, data)
            )
        add_menu.addSeparator()
        action_new = add_menu.addAction("Новий плейліст…")
        action_new.triggered.connect(
            lambda: self._add_track_to_new_playlist(data)
        )
        if self.active_playlist is not None:
            remove_from_playlist = QAction("Прибрати з цього плейліста", self)
            remove_from_playlist.triggered.connect(
                lambda: self._remove_from_active_playlist(data.get("path"))
            )
            menu.addSeparator()
            menu.addAction(remove_from_playlist)
        if self.active_yt is not None:
            remove = QAction("Прибрати з плейлиста YouTube", self)
            remove.triggered.connect(
                lambda: self._remove_youtube_entry(data.get("video_id"))
            )
            menu.addSeparator()
            menu.addAction(remove)
        menu.exec_(self.playlist.viewport().mapToGlobal(position))

    def _remove_youtube_entry(self, video_id):
        name = self.active_yt
        if name is None or video_id is None:
            return
        playlist = self.yt_playlists.get(name)
        if not playlist:
            return
        playlist["entries"] = [
            entry
            for entry in playlist.get("entries") or []
            if entry.get("video_id") != video_id
        ]
        self._save_youtube()
        self._rebuild_playlist()
        self.statusBar().showMessage("Відео прибрано з плейлиста YouTube")

    def _open_url(self, url):
        if not url:
            return
        import webbrowser

        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            pass

    def _open_folder(self, folder):
        if folder and os.path.isdir(folder):
            try:
                if hasattr(os, "startfile"):
                    os.startfile(folder)
                else:
                    subprocess.Popen(["xdg-open", folder])
            except OSError:
                pass

    def _remove_path(self, path):
        index = None
        for position, track in enumerate(self.tracks):
            if track.get("path") == path:
                index = position
                break
        if index is None:
            return
        was_current = path == self.current_path
        del self.tracks[index]
        for name, items in self.playlists.items():
            self.playlists[name] = [
                item
                for item in items
                if not (isinstance(item, str) and item == path)
            ]
        self._save_playlists()
        self._after_tracks_changed()
        if was_current:
            self.engine.stop()
            self.engine_has_file = False
            self.playing = False
            self.current_index = -1
            self.current_path = None
            self._reset_now_playing()
        self._save_cache()
        self.statusBar().showMessage("Трек прибрано з бібліотеки")

    def _remove_selected(self):
        item = self.playlist.currentItem()
        if item is not None:
            data = item.data(Qt.UserRole) or {}
            self._remove_path(data.get("path"))

    def _reset_now_playing(self):
        self.now_title.setText("Обери трек")
        self.now_sub.setText("Твій плейлист готовий")
        self.album_name.setText("Без альбому")
        self.album_artist.setText("")
        self.album_art.set_cover(None, "♪")
        self.vinyl.set_cover(None, "♪")
        self.mini.set_cover(None, "♪")
        self.mini.set_track("Herter Music", "Нічого не грає")
        self.mini.set_times(0.0, 0.0)
        for label in self.detail_values.values():
            label.setText("—")
        for chip in (self.chip_format, self.chip_year, self.chip_quality):
            chip.setVisible(False)
        self.seek.setMaximum(0)
        self.seek.setValue(0)
        self.seek.setEnabled(False)
        self.time_total.setText("0:00")
        self.time_current.setText("0:00")
        self.delegate.playing_path = None
        self.playlist.viewport().update()
        self.setWindowTitle("Herter Music")
        self._update_playing_ui()

    # -------------------------------------------------------------- library
    def _after_tracks_changed(self):
        library_paths = {track["path"] for track in self.tracks}
        if self.current_path and self.current_path not in library_paths:
            self.current_index = -1
            self.current_path = None
            self.engine.stop()
            self.engine_has_file = False
            self.playing = False
            self._reset_now_playing()
        self._rebuild_playlist()
        self._update_count(len(self.view))

    def _library_folders(self, include_new_removable=False):
        folders = []
        library = get_value(self.settings, "library/folder")
        if library and os.path.isdir(library):
            folders.append(library)
        scan_removable = get_value(self.settings, "library/scan_removable")
        for _label, path in removable_roots():
            if not os.path.isdir(path):
                continue
            try:
                real = os.path.realpath(path)
            except OSError:
                continue
            include = real in self.scanned_roots or (
                include_new_removable and scan_removable
            )
            if include and path not in folders:
                folders.append(path)
        return folders

    def _scan_removable(self, path):
        if not os.path.isdir(path):
            self.statusBar().showMessage("Диск недоступний")
            return
        try:
            self.scanned_roots.add(os.path.realpath(path))
        except OSError:
            pass
        self._pending_playlist = None
        self._start_scan(folders=[path], merge=True)

    def _rescan_sources(self):
        folders = self._library_folders()
        if not folders:
            self.statusBar().showMessage("Не знайдено жодної музичної папки")
            return
        self._start_scan(folders=folders, merge=False)

    def _show_drives_menu(self):
        menu = QMenu(self)
        roots = removable_roots()
        if roots:
            for label, path in roots:
                action = menu.addAction("Додати музику з «%s»" % label)
                action.triggered.connect(
                    lambda _checked=False, p=path: self._scan_removable(p)
                )
        else:
            empty = menu.addAction("Знімних дисків не знайдено")
            empty.setEnabled(False)
        menu.addSeparator()
        choose = menu.addAction("Обрати теку з музикою…")
        choose.triggered.connect(self._add_folder_dialog)
        button = self.btn_drives
        menu.exec_(button.mapToGlobal(button.rect().bottomLeft()))

    def _add_folder_dialog(self):
        folder = QFileDialog.getExistingDirectory(
            self,
            "Додати музику з теки",
            self._browse_start_dir(),
            QFileDialog.ShowDirsOnly | QFileDialog.DontUseNativeDialog,
        )
        if not folder:
            return
        self._pending_playlist = self.active_playlist
        self._start_scan(folder=folder, merge=True)

    def _start_scan(self, folder=None, files=None, folders=None, merge=False):
        if self._scan_task is not None and self._scan_task.isRunning():
            self._scan_task.stop()
            self._scan_task.wait(2000)
        if files is None and folders is None:
            folder = folder or get_value(self.settings, "library/folder")
            if not os.path.isdir(folder):
                self.statusBar().showMessage("Папку не знайдено: %s" % folder)
                return
        self._scan_merge = merge
        _startup_log(
            "scan: start folder=%s files=%s folders=%s merge=%s"
            % (
                folder,
                len(files) if files is not None else None,
                len(folders) if folders is not None else None,
                merge,
            )
        )
        self._scan_task = ScanTask(
            folder=folder, files=files, folders=folders, parent=self
        )
        self._scan_task.progress.connect(self._on_scan_progress)
        self._scan_task.done.connect(self._on_scan_done)
        self._scan_task.failed.connect(self._on_scan_failed)
        self.btn_rescan.setEnabled(False)
        self.statusBar().showMessage("Сканування музики…")
        self._scan_task.start()

    def _on_scan_progress(self, current, total, name):
        self.statusBar().showMessage(
            "Сканування: %d з %d — %s" % (current, total, name)
        )

    def _on_scan_done(self, tracks):
        _startup_log("scan: done tracks=%d" % len(tracks))
        self.btn_rescan.setEnabled(True)
        added = []
        if self._scan_merge:
            existing = {t["path"] for t in self.tracks}
            added = [t for t in tracks if t["path"] not in existing]
            self.tracks.extend(added)
            self.statusBar().showMessage("Додано треків: %d" % len(added))
        else:
            self.tracks = list(tracks)
            added = list(tracks)
            self.statusBar().showMessage("Бібліотека оновлена: %d треків" % len(self.tracks))
        self._after_tracks_changed()
        pending = self._pending_playlist
        self._pending_playlist = None
        if pending and pending in self.playlists:
            scanned_paths = [t.get("path") for t in tracks if t.get("path")]
            self._add_paths_to_playlist(pending, scanned_paths)
        self._save_cache()
        if not self.tracks:
            self.statusBar().showMessage(
                "У папці не знайдено музики. Додай файли або зміни папку."
            )
        if not self._restored:
            self._restore_last()
        _startup_log("scan: applied tracks=%d" % len(self.tracks))

    def _on_scan_failed(self, message):
        _startup_log("scan: failed %s" % message)
        self.btn_rescan.setEnabled(True)
        self.statusBar().showMessage("Помилка сканування: %s" % message)

    def _browse_start_dir(self):
        library = get_value(self.settings, "library/folder")
        if library and os.path.isdir(library):
            return library
        roots = removable_roots()
        if roots:
            return roots[0][1]
        return os.path.expanduser("~")

    def _add_files_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Додати музику",
            self._browse_start_dir(),
            "Аудіофайли (*.mp3 *.flac *.wav *.ogg *.oga *.opus *.m4a *.aac "
            "*.wma *.ape *.aiff *.aif *.wv *.tta *.ac3 *.dts *.mka *.mid *.midi);;"
            "Усі файли (*)",
            "",
            QFileDialog.DontUseNativeDialog,
        )
        if files:
            self._add_paths(files)

    def _add_paths(self, paths):
        files = files_from_paths(paths)
        existing = {t["path"] for t in self.tracks}
        new_files = [path for path in files if path not in existing]
        if not new_files:
            self.statusBar().showMessage("Нових аудіофайлів не знайдено")
            return
        self._pending_playlist = self.active_playlist
        self._start_scan(files=new_files, merge=True)

    def _restore_last(self):
        if self._restored:
            return
        if not get_value(self.settings, "player/remember"):
            self._restored = True
            return
        last_path = get_value(self.settings, "state/last_path")
        if not last_path:
            self._restored = True
            return
        index = self.view_path_to_index.get(last_path)
        if index is None:
            self._restored = True
            return
        self._restored = True
        self.current_index = index
        self.current_path = last_path
        track = self.view[index]
        self._display_track(track)
        self.delegate.playing_path = last_path
        self.playlist.viewport().update()
        self._select_path_in_list(last_path)
        try:
            position = float(get_value(self.settings, "state/last_position"))
        except (TypeError, ValueError):
            position = 0.0
        duration = float(track.get("duration") or 0)
        if position > 1.0 and (duration <= 0 or position < duration):
            self.resume_position = position
            self.seek.setValue(int(position * 1000))
            self.time_current.setText(fmt_duration(position))
        self.setWindowTitle("%s — Herter Music" % track.get("title", "Herter Music"))

    # ---------------------------------------------------------------- cache
    def _save_cache(self):
        payload = {
            "folder": get_value(self.settings, "library/folder"),
            "tracks": list(self.tracks),
            "scanned_roots": sorted(self.scanned_roots),
        }
        with self._cache_lock:
            self._cache_pending = payload
            if self._cache_running:
                return
            self._cache_running = True
        _startup_log("cache: save scheduled tracks=%d" % len(payload["tracks"]))
        threading.Thread(target=self._cache_worker, daemon=True).start()

    def _cache_worker(self):
        while True:
            with self._cache_lock:
                payload = self._cache_pending
                self._cache_pending = None
                if payload is None:
                    self._cache_running = False
                    return
            try:
                os.makedirs(CONFIG_DIR, exist_ok=True)
                temporary = CACHE_PATH + ".tmp"
                with open(temporary, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle, ensure_ascii=False)
                os.replace(temporary, CACHE_PATH)
                _startup_log("cache: saved tracks=%d" % len(payload["tracks"]))
            except OSError:
                pass

    def _load_cache(self):
        if not os.path.exists(CACHE_PATH):
            return False
        try:
            with open(CACHE_PATH, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            tracks = payload.get("tracks") or []
            if not isinstance(tracks, list):
                return False
            roots = payload.get("scanned_roots") or []
            if isinstance(roots, list):
                self.scanned_roots = {root for root in roots if isinstance(root, str)}
            cleaned = []
            for track in tracks:
                if isinstance(track, dict) and track.get("path"):
                    try:
                        if int(track.get("bitrate") or 0) > 10000:
                            track["bitrate"] = int(int(track["bitrate"]) / 1000)
                    except (TypeError, ValueError):
                        track["bitrate"] = 0
                    cleaned.append(track)
            if not cleaned:
                return False
            self.tracks = cleaned
            self._after_tracks_changed()
            return True
        except (OSError, ValueError):
            return False

    # --------------------------------------------------------------- styling
    def _apply_theme(self):
        self.colors = theme_colors(
            get_value(self.settings, "ui/theme"),
            get_value(self.settings, "ui/accent"),
        )
        application = QApplication.instance()
        if application is not None:
            application.setStyleSheet(build_qss(self.colors))
        accent = QColor(self.colors["accent"])
        accent2 = QColor(self.colors["accent2"])
        text = self.colors["text"]
        muted = self.colors["muted"]

        self.vinyl.set_colors(accent, accent2)
        self.album_art.set_colors(accent, accent2, self.colors["border"])
        self.equalizer.set_colors(accent, accent2)
        self.delegate.set_colors(accent, text, muted)
        mini = getattr(self, "mini", None)
        if mini is not None:
            mini.set_colors(self.colors)
        self._rebuild_icons()
        self.btn_settings.setIcon(gear_icon(muted, 22))
        self.btn_add.setIcon(plus_icon(text, 20))
        self.btn_rescan.setIcon(refresh_icon(text, 20))
        self.btn_drives.setIcon(usb_icon(text, 20))
        self.btn_youtube.setIcon(youtube_icon(self.colors["accent"], 20))
        self.btn_new_playlist.setIcon(plus_icon(text, 18))
        self.btn_playlist_menu.setIcon(dots_icon(muted, 18))
        self._update_toggle_icons()
        self._update_volume_icon()
        self._update_play_icon()
        self.playlist.viewport().update()

    def _rebuild_icons(self):
        text = self.colors["text"]
        on_accent = self.colors["on_accent"]
        self.btn_prev.setIcon(prev_icon(text, 26))
        self.btn_next.setIcon(next_icon(text, 26))
        self.btn_play.setIcon(
            (pause_icon(on_accent, 30) if self.playing else play_icon(on_accent, 30))
        )
        self.btn_shuffle.setIcon(shuffle_icon(
            self.colors["accent"] if self.shuffle else self.colors["muted"], 21
        ))
        if self.repeat_mode == 2:
            self.btn_repeat.setIcon(repeat_icon(self.colors["accent"], 21, one=True))
        elif self.repeat_mode == 1:
            self.btn_repeat.setIcon(repeat_icon(self.colors["accent"], 21))
        else:
            self.btn_repeat.setIcon(repeat_icon(self.colors["muted"], 21))

    def _update_toggle_icons(self):
        accent = self.colors["accent"]
        muted = self.colors["muted"]
        self.btn_shuffle.setChecked(self.shuffle)
        self.btn_shuffle.setIcon(shuffle_icon(accent if self.shuffle else muted, 21))
        self.btn_repeat.setChecked(self.repeat_mode != 0)
        if self.repeat_mode == 2:
            self.btn_repeat.setIcon(repeat_icon(accent, 21, one=True))
            self.btn_repeat.setToolTip("Повтор: один трек")
        elif self.repeat_mode == 1:
            self.btn_repeat.setIcon(repeat_icon(accent, 21))
            self.btn_repeat.setToolTip("Повтор: увесь плейлист")
        else:
            self.btn_repeat.setIcon(repeat_icon(muted, 21))
            self.btn_repeat.setToolTip("Повтор: вимкнено")

    def _update_volume_icon(self):
        muted = self.muted or self.volume.value() == 0
        color = self.colors["muted"] if muted else self.colors["text"]
        self.btn_mute.setIcon(volume_icon(color, 22, muted=muted))

    def _update_play_icon(self):
        on_accent = self.colors["on_accent"]
        self.btn_play.setIcon(
            (pause_icon(on_accent, 30) if self.playing else play_icon(on_accent, 30))
        )

    def _update_playing_ui(self):
        self._update_play_icon()
        self.vinyl.set_playing(self.playing)
        animations = get_value(self.settings, "ui/animations")
        self.equalizer.set_active(self.playing and animations)
        mini = getattr(self, "mini", None)
        if mini is not None:
            mini.set_playing(self.playing)
        tray = getattr(self, "tray", None)
        if tray is not None:
            tray.setToolTip("Herter Music — %s" % self.now_title.text())

    def _apply_visual_settings(self):
        self.vinyl.set_rpm(get_value(self.settings, "player/rpm"))
        self.vinyl.set_spin_enabled(get_value(self.settings, "player/spin"))
        self.vinyl.set_show_tonearm(get_value(self.settings, "player/tonearm"))
        self._update_playing_ui()

    def _apply_eq_settings(self):
        enabled = get_value(self.settings, "player/eq_enabled")
        gains = get_value(self.settings, "player/eq_gains")
        if not isinstance(gains, list):
            gains = [0] * 10
        self.engine.set_equalizer(gains if enabled else [0] * 10)

    def _open_settings(self):
        dialog = SettingsDialog(self, self.settings, self.colors)
        if dialog.exec_() != QDialog.Accepted:
            return
        values = dialog.values()
        previous_folder = get_value(self.settings, "library/folder")
        for key, value in values.items():
            self.settings.setValue(key, value)
        self.settings.sync()

        self._apply_theme()
        self._apply_visual_settings()
        self.engine.set_speed(get_value(self.settings, "player/speed"))
        self.engine.set_audio_device(get_value(self.settings, "player/audio_device"))
        self.engine.set_normalize(get_value(self.settings, "player/normalize"))
        self._apply_eq_settings()

        new_folder = values.get("library/folder")
        if new_folder and new_folder != previous_folder:
            self._start_scan(
                folders=self._library_folders(include_new_removable=True),
                merge=False,
            )
        self.statusBar().showMessage("Налаштування збережено")

    # ------------------------------------------------------------- drag/drop
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event):
        paths = []
        for url in event.mimeData().urls():
            if url.isLocalFile():
                paths.append(url.toLocalFile())
        if paths:
            self._add_paths(paths)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)

    # -------------------------------------------------------------- keyboard
    def keyPressEvent(self, event):
        focus = QApplication.focusWidget()
        if isinstance(focus, QLineEdit):
            return super().keyPressEvent(event)

        key = event.key()
        modifiers = event.modifiers()
        if key == Qt.Key_Space:
            self._toggle_play()
            return
        if key == Qt.Key_Right:
            if self.engine_has_file:
                self.engine.seek(min(self.position + 5.0, max(0.0, self.duration)))
            return
        if key == Qt.Key_Left:
            if self.engine_has_file:
                self.engine.seek(max(0.0, self.position - 5.0))
            return
        if key == Qt.Key_Up:
            self.volume.setValue(min(self.volume.maximum(), self.volume.value() + 5))
            return
        if key == Qt.Key_Down:
            self.volume.setValue(max(0, self.volume.value() - 5))
            return
        if key == Qt.Key_N and not (modifiers & Qt.ControlModifier):
            self._next_track()
            return
        if key == Qt.Key_B and not (modifiers & Qt.ControlModifier):
            self._prev_track()
            return
        if key == Qt.Key_Delete:
            self._remove_selected()
            return
        if key == Qt.Key_F and (modifiers & Qt.ControlModifier):
            self.search.setFocus()
            self.search.selectAll()
            return
        if key == Qt.Key_O and (modifiers & Qt.ControlModifier):
            self._add_files_dialog()
            return
        super().keyPressEvent(event)

    # ------------------------------------------------------------------ close
    def _save_state(self):
        if get_value(self.settings, "player/remember") and self.current_path:
            self.settings.setValue("state/last_path", self.current_path)
            if self.engine_has_file:
                position = self.position
            else:
                position = self.seek.value() / 1000.0
            self.settings.setValue("state/last_position", position)
        self.settings.setValue("player/volume", self.volume.value())
        self.settings.sync()

    def closeEvent(self, event):
        self._closing = True
        self._save_state()
        self._yt_save_timer.stop()
        self._playlists_save_timer.stop()
        self._save_youtube()
        self._save_playlists()
        self.settings.setValue("window/geometry", self.saveGeometry())
        self.settings.sync()
        if self._scan_task is not None and self._scan_task.isRunning():
            self._scan_task.stop()
            self._scan_task.wait(2000)
        pending_threads = list(self._yt_resolve_tasks.values())
        pending_threads += list(self._yt_thumb_tasks.values())
        if self._yt_task is not None:
            pending_threads.append(self._yt_task)
        for thread in pending_threads:
            try:
                if thread.isRunning():
                    thread.wait(1500)
            except Exception:  # noqa: BLE001
                pass
        try:
            self.engine.shutdown()
        except Exception:
            pass
        if hasattr(self, "tray") and self.tray is not None:
            self.tray.hide()
        if hasattr(self, "mini") and self.mini is not None:
            self.mini.close()
        event.accept()


def _error_log_path():
    return os.path.join(CONFIG_DIR, "errors.log")


def _log_error(text):
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(_error_log_path(), "a", encoding="utf-8") as handle:
            handle.write(time.strftime("[%Y-%m-%d %H:%M:%S]\n"))
            handle.write(text)
            if not text.endswith("\n"):
                handle.write("\n")
    except Exception:
        pass


def _exception_hook(exc_type, exc_value, exc_tb):
    _log_error("".join(traceback.format_exception(exc_type, exc_value, exc_tb)))
    sys.__excepthook__(exc_type, exc_value, exc_tb)


def main():
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(os.path.join(CONFIG_DIR, "startup.log"), "w", encoding="utf-8"):
            pass
    except OSError:
        pass
    _startup_log("main: start")
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    application = QApplication(sys.argv)
    application.setApplicationName("Herter Music")
    application.setApplicationDisplayName("Herter Music")
    application.setOrganizationName("Herter")
    sys.excepthook = _exception_hook
    _install_watchdog(application)
    _startup_log("main: application created")

    families = QFontDatabase().families()
    _startup_log("main: fonts=%d" % len(families))
    for candidate in ("Noto Sans", "Ubuntu", "DejaVu Sans"):
        if candidate in families:
            font = QFont(candidate)
            font.setPointSizeF(10.5)
            application.setFont(font)
            break

    try:
        initial_paths = [
            argument for argument in sys.argv[1:] if os.path.exists(argument)
        ]
        window = MainWindow(initial_paths=initial_paths)
        application.setWindowIcon(window.windowIcon())
        _startup_log("main: showing window")
        window.show()
        _startup_log("main: event loop")
        sys.exit(application.exec_())
    except SystemExit:
        raise
    except Exception:
        details = traceback.format_exc()
        _log_error(details)
        _startup_log("main: fatal error")
        QMessageBox.critical(
            None,
            "Herter Music",
            "Не вдалося запустити застосунок.\n\n%s\n\nДеталі записано у файл:\n%s"
            % (details[-1200:], _error_log_path()),
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
