"""Вікно налаштувань та робота з конфігурацією."""

import os

from PyQt5.QtCore import QSettings, Qt
from PyQt5.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from engine import MpvEngine
from library import removable_roots
from theme import ACCENTS, THEME_NAMES

if os.name == "nt":
    CONFIG_DIR = os.path.join(
        os.environ.get("APPDATA") or os.path.expanduser("~"), "Herter Music"
    )
else:
    CONFIG_DIR = os.path.expanduser("~/.config/herter-music")

DEFAULTS = {
    "library/folder": os.path.expanduser("~/Music"),
    "library/auto_scan": True,
    "library/scan_removable": True,
    "ui/theme": "dark",
    "ui/accent": "violet",
    "ui/animations": True,
    "player/rpm": 33,
    "player/spin": True,
    "player/tonearm": True,
    "player/volume": 80,
    "player/normalize": False,
    "player/speed": 1.0,
    "player/remember": True,
    "player/audio_device": "",
    "player/repeat": 0,
    "player/shuffle": False,
    "state/last_path": "",
    "state/last_position": 0.0,
}


def get_settings():
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
    except OSError:
        pass
    return QSettings(os.path.join(CONFIG_DIR, "settings.ini"), QSettings.IniFormat)


def get_value(settings, key):
    default = DEFAULTS.get(key)
    if isinstance(default, bool):
        return settings.value(key, default, type=bool)
    if isinstance(default, int):
        return settings.value(key, default, type=int)
    if isinstance(default, float):
        return settings.value(key, default, type=float)
    return settings.value(key, default)


class SettingsDialog(QDialog):
    def __init__(self, parent, settings, colors):
        super().__init__(parent)
        self.settings = settings
        self.colors = colors
        self.setWindowTitle("Налаштування — Herter Music")
        self.setMinimumSize(720, 560)
        self._folder = get_value(settings, "library/folder")
        self._devices = []
        self._build_ui()
        self._load_values()

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(14)

        tabs = QTabWidget()
        tabs.addTab(self._library_page(), "Бібліотека")
        tabs.addTab(self._appearance_page(), "Вигляд")
        tabs.addTab(self._sound_page(), "Звук")
        tabs.addTab(self._about_page(), "Про програму")
        layout.addWidget(tabs, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Скасувати")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Зберегти")
        save.setObjectName("Primary")
        save.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        layout.addLayout(buttons)

    def _library_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        group = QGroupBox("Музична папка")
        group_layout = QVBoxLayout(group)
        self.folder_label = QLabel(self._folder)
        self.folder_label.setWordWrap(True)
        self.folder_label.setObjectName("Muted")
        group_layout.addWidget(self.folder_label)
        pick = QPushButton("Обрати папку…")
        pick.clicked.connect(self._choose_folder)
        group_layout.addWidget(pick, 0, Qt.AlignLeft)
        layout.addWidget(group)

        drives_group = QGroupBox("Флешки та зовнішні диски")
        drives_layout = QVBoxLayout(drives_group)
        self.removable_check = QCheckBox(
            "Автоматично додавати музику з флешок і зовнішніх дисків"
        )
        drives_layout.addWidget(self.removable_check)
        roots = removable_roots()
        if roots:
            drives_text = "Зараз підключено: " + ", ".join(
                label for label, _path in roots
            )
        else:
            drives_text = "Знімних дисків зараз не знайдено. Підключи флешку і відкрий налаштування знову."
        drives_label = QLabel(drives_text)
        drives_label.setWordWrap(True)
        drives_label.setObjectName("Tiny")
        drives_layout.addWidget(drives_label)
        layout.addWidget(drives_group)

        group2 = QGroupBox("Поведінка")
        group2_layout = QVBoxLayout(group2)
        self.auto_scan = QCheckBox("Сканувати бібліотеку під час запуску")
        self.auto_scan.setToolTip(
            "Якщо вимкнено, плеєр показуватиме збережений список треків без повторного сканування."
        )
        group2_layout.addWidget(self.auto_scan)
        layout.addWidget(group2)

        formats = QLabel(
            "Підтримувані формати: MP3, FLAC, WAV, OGG, OPUS, M4A/AAC, WMA, APE, "
            "AIFF, WavPack, TTA, AC3, DTS, MIDI/MOD та інші — усе, що вміє відтворювати mpv. "
            "Обкладинки беруться з тегів файлу або з файлів cover/folder/front у папці альбому."
        )
        formats.setWordWrap(True)
        formats.setObjectName("Tiny")
        layout.addWidget(formats)
        layout.addStretch(1)
        return page

    def _appearance_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        group = QGroupBox("Тема")
        form = QFormLayout(group)
        self.theme_combo = QComboBox()
        for key, name in THEME_NAMES.items():
            self.theme_combo.addItem(name, key)
        form.addRow("Оформлення:", self.theme_combo)
        layout.addWidget(group)

        group2 = QGroupBox("Акцентний колір")
        group2_layout = QVBoxLayout(group2)
        swatch_row = QHBoxLayout()
        swatch_row.setSpacing(10)
        self._swatch_group = QButtonGroup(self)
        self._swatch_group.setExclusive(True)
        for key, (first, _second, name) in ACCENTS.items():
            button = QToolButton()
            button.setCheckable(True)
            button.setFixedSize(34, 34)
            button.setToolTip(name)
            button.setProperty("accent_key", key)
            button.setStyleSheet(
                "QToolButton { background: %s; border: 3px solid transparent; "
                "border-radius: 17px; } QToolButton:checked { border: 3px solid %s; }"
                % (first, self.colors.get("text", "#ffffff"))
            )
            self._swatch_group.addButton(button)
            swatch_row.addWidget(button)
        swatch_row.addStretch(1)
        group2_layout.addLayout(swatch_row)
        layout.addWidget(group2)

        group3 = QGroupBox("Платівка та анімації")
        group3_layout = QVBoxLayout(group3)
        self.spin_check = QCheckBox("Обертати платівку під час відтворення")
        self.tonearm_check = QCheckBox("Показувати тонарм")
        self.animations_check = QCheckBox("Анімації та візуалізація звуку")
        group3_layout.addWidget(self.spin_check)
        group3_layout.addWidget(self.tonearm_check)
        group3_layout.addWidget(self.animations_check)

        rpm_row = QHBoxLayout()
        rpm_row.addWidget(QLabel("Швидкість обертання:"))
        self.rpm_combo = QComboBox()
        self.rpm_combo.addItem("33 об/хв (стандарт)", 33)
        self.rpm_combo.addItem("45 об/хв (сингл)", 45)
        self.rpm_combo.addItem("78 об/хв (стара платівка)", 78)
        rpm_row.addWidget(self.rpm_combo)
        rpm_row.addStretch(1)
        group3_layout.addLayout(rpm_row)
        layout.addWidget(group3)
        layout.addStretch(1)
        return page

    def _sound_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        group = QGroupBox("Гучність за замовчуванням")
        group_layout = QVBoxLayout(group)
        row = QHBoxLayout()
        self.volume_slider = QSlider(Qt.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_value = QLabel("80%")
        self.volume_value.setMinimumWidth(44)
        self.volume_slider.valueChanged.connect(
            lambda value: self.volume_value.setText("%d%%" % value)
        )
        row.addWidget(self.volume_slider, 1)
        row.addWidget(self.volume_value)
        group_layout.addLayout(row)
        layout.addWidget(group)

        group2 = QGroupBox("Відтворення")
        form = QFormLayout(group2)
        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setRange(0.5, 2.0)
        self.speed_spin.setSingleStep(0.05)
        self.speed_spin.setDecimals(2)
        self.speed_spin.setSuffix(" x")
        form.addRow("Швидкість відтворення:", self.speed_spin)

        self.device_combo = QComboBox()
        self._devices = MpvEngine.list_audio_devices()
        for name, description in self._devices:
            self.device_combo.addItem(description, name)
        form.addRow("Аудіопристрій:", self.device_combo)

        self.normalize_check = QCheckBox("Вирівнювати гучність (нормалізація)")
        form.addRow("", self.normalize_check)
        self.remember_check = QCheckBox("Запам'ятовувати останній трек і позицію")
        form.addRow("", self.remember_check)
        layout.addWidget(group2)

        hint = QLabel(
            "Порада: якщо звук іде не на той пристрій, обери потрібний вихід вище. "
            "Зміни застосуються після збереження."
        )
        hint.setWordWrap(True)
        hint.setObjectName("Tiny")
        layout.addWidget(hint)
        layout.addStretch(1)
        return page

    def _about_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        title = QLabel("Herter Music")
        title.setObjectName("NowTitle")
        layout.addWidget(title)
        subtitle = QLabel("Всеїдний музичний програвач для Herter OS")
        subtitle.setObjectName("Muted")
        layout.addWidget(subtitle)

        description = QLabel(
            "Плеєр побудований на рушії mpv, тому відтворює практично будь-який "
            "аудіоформат. Інтерфейс — PyQt5, теги та обкладинки — mutagen.\n\n"
            "Гарячі клавіші:\n"
            "  Пробіл — пауза / відтворення\n"
            "  ← / → — перемотка на 5 секунд\n"
            "  ↑ / ↓ — гучність\n"
            "  N — наступний трек,  B — попередній\n"
            "  Ctrl+F — пошук,  Ctrl+O — додати файли\n"
            "  Delete — прибрати трек зі списку"
        )
        description.setWordWrap(True)
        layout.addWidget(description)
        layout.addStretch(1)
        return page

    # --------------------------------------------------------------- values
    def _load_values(self):
        theme = get_value(self.settings, "ui/theme")
        index = self.theme_combo.findData(theme)
        if index >= 0:
            self.theme_combo.setCurrentIndex(index)

        accent = get_value(self.settings, "ui/accent")
        for button in self._swatch_group.buttons():
            if button.property("accent_key") == accent:
                button.setChecked(True)
                break
        if self._swatch_group.checkedButton() is None:
            self._swatch_group.buttons()[0].setChecked(True)

        self.spin_check.setChecked(get_value(self.settings, "player/spin"))
        self.tonearm_check.setChecked(get_value(self.settings, "player/tonearm"))
        self.animations_check.setChecked(get_value(self.settings, "ui/animations"))
        rpm_index = self.rpm_combo.findData(get_value(self.settings, "player/rpm"))
        if rpm_index >= 0:
            self.rpm_combo.setCurrentIndex(rpm_index)

        self.auto_scan.setChecked(get_value(self.settings, "library/auto_scan"))
        self.removable_check.setChecked(
            get_value(self.settings, "library/scan_removable")
        )
        self.volume_slider.setValue(get_value(self.settings, "player/volume"))
        self.normalize_check.setChecked(get_value(self.settings, "player/normalize"))
        self.remember_check.setChecked(get_value(self.settings, "player/remember"))
        self.speed_spin.setValue(get_value(self.settings, "player/speed"))

        device = get_value(self.settings, "player/audio_device")
        device_index = self.device_combo.findData(device)
        if device_index >= 0:
            self.device_combo.setCurrentIndex(device_index)

    def _choose_folder(self):
        start = self._folder or os.path.expanduser("~")
        folder = QFileDialog.getExistingDirectory(
            self,
            "Обери музичну папку",
            start,
            QFileDialog.ShowDirsOnly | QFileDialog.DontUseNativeDialog,
        )
        if folder:
            self._folder = folder
            self.folder_label.setText(folder)

    def values(self):
        button = self._swatch_group.checkedButton()
        accent = button.property("accent_key") if button is not None else "violet"
        return {
            "library/folder": self._folder,
            "library/auto_scan": self.auto_scan.isChecked(),
            "library/scan_removable": self.removable_check.isChecked(),
            "ui/theme": self.theme_combo.currentData(),
            "ui/accent": accent,
            "ui/animations": self.animations_check.isChecked(),
            "player/rpm": self.rpm_combo.currentData(),
            "player/spin": self.spin_check.isChecked(),
            "player/tonearm": self.tonearm_check.isChecked(),
            "player/volume": self.volume_slider.value(),
            "player/normalize": self.normalize_check.isChecked(),
            "player/speed": round(self.speed_spin.value(), 2),
            "player/remember": self.remember_check.isChecked(),
            "player/audio_device": self.device_combo.currentData() or "",
        }
