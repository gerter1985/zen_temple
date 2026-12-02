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
    QGridLayout,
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

EQ_BANDS = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
EQ_PRESETS = {
    "Плоский": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    "Рок": [4, 3, 1, 0, -1, 1, 3, 4, 4, 3],
    "Поп": [-1, 2, 4, 4, 2, 0, -1, -1, -1, -1],
    "Джаз": [3, 2, 1, 2, -1, -1, 0, 1, 2, 3],
    "Класика": [4, 3, 2, 1, -1, -1, 0, 2, 3, 4],
    "Бас": [6, 5, 4, 2, 0, 0, 0, 0, 0, 0],
    "Вокал": [-2, -1, 0, 2, 4, 4, 3, 1, 0, -1],
    "Електроніка": [4, 3, 1, 0, -2, 2, 1, 3, 4, 4],
}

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
    "player/eq_enabled": False,
    "player/eq_gains": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    "player/eq_preset": "Плоский",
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

        eq_group = QGroupBox("Еквалайзер")
        eq_layout = QVBoxLayout(eq_group)
        eq_top = QHBoxLayout()
        self.eq_enabled = QCheckBox("Увімкнути еквалайзер")
        self.eq_enabled.toggled.connect(self._on_eq_toggled)
        eq_top.addWidget(self.eq_enabled)
        eq_top.addStretch(1)
        eq_top.addWidget(QLabel("Пресет:"))
        self.eq_preset = QComboBox()
        self.eq_preset.addItems(list(EQ_PRESETS.keys()) + ["Власний"])
        self.eq_preset.currentTextChanged.connect(self._on_eq_preset)
        eq_top.addWidget(self.eq_preset)
        eq_layout.addLayout(eq_top)

        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)
        self.eq_sliders = []
        self.eq_labels = []
        for i, freq in enumerate(EQ_BANDS):
            label = QLabel("%d" % freq if freq < 1000 else "%dk" % (freq // 1000))
            label.setAlignment(Qt.AlignHCenter)
            label.setObjectName("Tiny")
            slider = QSlider(Qt.Vertical)
            slider.setRange(-12, 12)
            slider.setValue(0)
            slider.setTickInterval(6)
            slider.setMinimumHeight(110)
            slider.valueChanged.connect(
                lambda value, idx=i: self._on_eq_slider(idx, value)
            )
            value_label = QLabel("0")
            value_label.setAlignment(Qt.AlignHCenter)
            value_label.setObjectName("Tiny")
            value_label.setMinimumWidth(28)
            grid.addWidget(QLabel("+12", objectName="Tiny"), 0, i, Qt.AlignHCenter)
            grid.addWidget(slider, 1, i, Qt.AlignHCenter)
            grid.addWidget(QLabel("-12", objectName="Tiny"), 2, i, Qt.AlignHCenter)
            grid.addWidget(label, 3, i, Qt.AlignHCenter)
            grid.addWidget(value_label, 4, i, Qt.AlignHCenter)
            self.eq_sliders.append(slider)
            self.eq_labels.append(value_label)
        eq_layout.addLayout(grid)
        self.eq_hint = QLabel("Зміни застосовуються після натискання «Зберегти».")
        self.eq_hint.setObjectName("Tiny")
        eq_layout.addWidget(self.eq_hint)
        layout.addWidget(eq_group)

        hint = QLabel(
            "Порада: якщо звук іде не на той пристрій, обери потрібний вихід вище."
        )
        hint.setWordWrap(True)
        hint.setObjectName("Tiny")
        layout.addWidget(hint)
        layout.addStretch(1)
        return page

    def _on_eq_toggled(self, enabled):
        for slider in self.eq_sliders:
            slider.setEnabled(enabled)
        self.eq_preset.setEnabled(enabled)

    def _on_eq_slider(self, index, value):
        if index < len(self.eq_labels):
            text = "%+d" % value if value else "0"
            self.eq_labels[index].setText(text)
        self._sync_eq_preset_name()

    def _set_eq_gains(self, gains):
        for i, slider in enumerate(self.eq_sliders):
            g = int(gains[i]) if i < len(gains) else 0
            slider.blockSignals(True)
            slider.setValue(max(-12, min(12, g)))
            slider.blockSignals(False)
            if i < len(self.eq_labels):
                self.eq_labels[i].setText("%+d" % g if g else "0")

    def _current_eq_gains(self):
        return [slider.value() for slider in self.eq_sliders]

    def _sync_eq_preset_name(self):
        gains = self._current_eq_gains()
        for name, preset in EQ_PRESETS.items():
            if list(preset) == gains:
                index = self.eq_preset.findText(name)
                if index >= 0 and self.eq_preset.currentIndex() != index:
                    self.eq_preset.blockSignals(True)
                    self.eq_preset.setCurrentIndex(index)
                    self.eq_preset.blockSignals(False)
                return
        index = self.eq_preset.findText("Власний")
        if index >= 0 and self.eq_preset.currentIndex() != index:
            self.eq_preset.blockSignals(True)
            self.eq_preset.setCurrentIndex(index)
            self.eq_preset.blockSignals(False)

    def _on_eq_preset(self, name):
        preset = EQ_PRESETS.get(name)
        if preset is None:
            return
        self._set_eq_gains(preset)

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

        eq_enabled = get_value(self.settings, "player/eq_enabled")
        gains = get_value(self.settings, "player/eq_gains")
        if not isinstance(gains, list):
            gains = [0] * 10
        self._set_eq_gains(gains)
        self.eq_enabled.setChecked(bool(eq_enabled))
        preset = get_value(self.settings, "player/eq_preset")
        idx = self.eq_preset.findText(preset)
        if idx >= 0:
            self.eq_preset.blockSignals(True)
            self.eq_preset.setCurrentIndex(idx)
            self.eq_preset.blockSignals(False)
        else:
            self._sync_eq_preset_name()
        self._on_eq_toggled(bool(eq_enabled))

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
            "player/eq_enabled": self.eq_enabled.isChecked(),
            "player/eq_gains": self._current_eq_gains(),
            "player/eq_preset": self.eq_preset.currentText(),
        }
