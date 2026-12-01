"""Кольорові теми та глобальні стилі (QSS)."""

from string import Template

from PyQt5.QtGui import QColor

ACCENTS = {
    "violet": ("#7C5CFF", "#C084FC", "Фіолетовий"),
    "cyan": ("#06B6D4", "#22D3EE", "Бірюзовий"),
    "blue": ("#3B82F6", "#60A5FA", "Синій"),
    "green": ("#22C55E", "#4ADE80", "Зелений"),
    "pink": ("#EC4899", "#F472B6", "Рожевий"),
    "orange": ("#F97316", "#FBBF24", "Помаранчевий"),
    "red": ("#EF4444", "#F87171", "Червоний"),
}

THEME_NAMES = {"dark": "Темна", "light": "Світла"}


def _blend(first, second, amount):
    a = QColor(first)
    b = QColor(second)
    r = int(a.red() + (b.red() - a.red()) * amount)
    g = int(a.green() + (b.green() - a.green()) * amount)
    bl = int(a.blue() + (b.blue() - a.blue()) * amount)
    return QColor(r, g, bl).name()


def theme_colors(theme, accent_key):
    if theme == "light":
        colors = {
            "bg": "#e7ebf4",
            "bg2": "#f2f5fb",
            "surface": "#ffffff",
            "surface2": "#f3f5fb",
            "surface3": "#e6eaf5",
            "text": "#151827",
            "muted": "#6a7186",
            "border": "#dde2ef",
        }
    else:
        colors = {
            "bg": "#0a0b10",
            "bg2": "#0f1118",
            "surface": "#151821",
            "surface2": "#1b1f2b",
            "surface3": "#252a39",
            "text": "#eef1f8",
            "muted": "#8a91a6",
            "border": "#242938",
        }

    accent, accent2, _name = ACCENTS.get(accent_key, ACCENTS["violet"])
    colors["accent"] = accent
    colors["accent2"] = accent2
    colors["accent_soft"] = _blend(colors["surface"], accent, 0.20)
    colors["accent_soft2"] = _blend(colors["surface"], accent, 0.34)
    colors["on_accent"] = "#0b0c11" if theme == "light" else "#ffffff"
    return colors


_QSS = Template(
    """
* { outline: none; }
QWidget {
    color: $text;
    font-family: "Noto Sans", "Ubuntu", "DejaVu Sans", sans-serif;
    font-size: 13px;
}
QMainWindow, QDialog { background-color: $bg; }
QWidget#Central {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 $bg, stop:0.55 $bg2, stop:1 $bg);
}
QFrame#Card {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 20px;
}
QFrame#PlayerBar {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 22px;
}
QLabel { background: transparent; }
QLabel#AppTitle { font-size: 20px; font-weight: 700; }
QLabel#AppSub { color: $muted; font-size: 11px; }
QLabel#SectionTitle { font-size: 15px; font-weight: 700; }
QLabel#Muted { color: $muted; }
QLabel#Tiny { color: $muted; font-size: 11px; }
QLabel#NowTitle { font-size: 24px; font-weight: 800; }
QLabel#NowSub { color: $muted; font-size: 13px; }
QLabel#Time {
    color: $muted;
    font-size: 12px;
    font-family: "DejaVu Sans Mono", "Ubuntu Mono", monospace;
}
QLabel#Chip {
    background-color: $accent_soft;
    color: $accent;
    border-radius: 9px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}
QLabel#DetailKey { color: $muted; font-size: 12px; }
QLabel#DetailValue { font-size: 12px; font-weight: 600; }
QLineEdit {
    background-color: $surface2;
    border: 1px solid $border;
    border-radius: 12px;
    padding: 9px 14px;
    color: $text;
    selection-background-color: $accent;
    selection-color: $on_accent;
}
QLineEdit:focus { border: 1px solid $accent; }
QPushButton {
    background-color: $surface2;
    border: 1px solid $border;
    border-radius: 12px;
    padding: 9px 16px;
    font-weight: 600;
}
QPushButton:hover { background-color: $surface3; }
QPushButton:pressed { background-color: $accent_soft; }
QPushButton#Primary {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 $accent, stop:1 $accent2);
    color: $on_accent;
    border: none;
}
QPushButton#Primary:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 $accent2, stop:1 $accent);
}
QToolButton {
    background: transparent;
    border: none;
    border-radius: 10px;
    padding: 6px;
}
QToolButton:hover { background-color: $surface2; }
QToolButton:pressed { background-color: $surface3; }
QToolButton#Play {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 $accent, stop:1 $accent2);
    border-radius: 30px;
}
QToolButton#Play:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 $accent2, stop:1 $accent);
}
QToolButton#Toggle {
    border-radius: 9px;
    padding: 7px;
}
QToolButton#Toggle:checked {
    background-color: $accent_soft;
}
QComboBox {
    background-color: $surface2;
    border: 1px solid $border;
    border-radius: 11px;
    padding: 7px 12px;
    min-height: 20px;
}
QComboBox:hover { border-color: $accent; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView {
    background-color: $surface2;
    border: 1px solid $border;
    border-radius: 10px;
    selection-background-color: $accent_soft;
    selection-color: $text;
    padding: 4px;
    outline: none;
}
QListWidget#Playlist { background: transparent; border: none; }
QListWidget#Playlist::item { border: none; }
QTreeView, QListView, QTableView, QColumnView {
    background-color: $surface;
    alternate-background-color: $surface2;
    color: $text;
    border: 1px solid $border;
    border-radius: 10px;
    selection-background-color: $accent_soft;
    selection-color: $text;
    outline: none;
}
QTreeView::item, QListView::item, QTableView::item {
    padding: 4px 6px;
    border-radius: 6px;
}
QTreeView::item:hover, QListView::item:hover, QTableView::item:hover {
    background-color: $surface2;
}
QTreeView::item:selected, QListView::item:selected, QTableView::item:selected {
    background-color: $accent_soft;
    color: $text;
}
QHeaderView::section {
    background-color: $surface2;
    color: $muted;
    border: none;
    border-bottom: 1px solid $border;
    padding: 6px 8px;
}
QFileDialog { background-color: $bg; }
QFileDialog QLineEdit, QFileDialog QComboBox { background-color: $surface2; }
QFileDialog QToolButton { padding: 5px; border-radius: 7px; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 0 4px; }
QScrollBar::handle:horizontal {
    background: $surface3;
    border-radius: 5px;
    min-width: 28px;
}
QScrollBar::handle:horizontal:hover { background: $accent; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px 0; }
QScrollBar::handle:vertical {
    background: $surface3;
    border-radius: 5px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover { background: $accent; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QSlider::groove:horizontal {
    height: 6px;
    background: $surface3;
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 $accent, stop:1 $accent2);
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: $text;
    width: 14px;
    height: 14px;
    margin: -4px 0;
    border-radius: 7px;
}
QSlider::handle:horizontal:hover { background: $accent2; }
QSlider#Volume::sub-page:horizontal { background: $accent; }
QCheckBox { spacing: 9px; }
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 6px;
    border: 1px solid $border;
    background: $surface2;
}
QCheckBox::indicator:hover { border-color: $accent; }
QCheckBox::indicator:checked {
    background-color: $accent;
    border-color: $accent;
    image: none;
}
QTabWidget::pane {
    border: 1px solid $border;
    border-radius: 16px;
    background: $surface;
    top: -1px;
}
QTabBar::tab {
    background: transparent;
    color: $muted;
    padding: 10px 18px;
    margin-right: 4px;
    border-radius: 10px;
    font-weight: 600;
}
QTabBar::tab:selected { color: $text; background: $surface2; }
QTabBar::tab:hover { color: $text; }
QGroupBox {
    border: 1px solid $border;
    border-radius: 14px;
    margin-top: 16px;
    padding: 16px 12px 12px 12px;
    font-weight: 700;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
    color: $muted;
    font-size: 11px;
}
QStatusBar { background: transparent; color: $muted; font-size: 11px; }
QToolTip {
    background-color: $surface3;
    color: $text;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 6px;
}
QMenu {
    background-color: $surface2;
    border: 1px solid $border;
    border-radius: 10px;
    padding: 6px;
}
QMenu::item { padding: 7px 22px 7px 14px; border-radius: 7px; }
QMenu::item:selected { background-color: $accent_soft; }
QMenu::separator { height: 1px; background: $border; margin: 5px 8px; }
"""
)


_VIDEO_QSS = Template(
    """
QFrame#VideoSurface {
    background-color: #000000;
    border: 1px solid $border;
    border-radius: 16px;
}
QListWidget#VideoGrid {
    background: transparent;
    border: none;
    outline: none;
}
QListWidget#VideoGrid::item {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 14px;
    color: $text;
    padding: 6px;
}
QListWidget#VideoGrid::item:selected {
    border: 1px solid $accent;
    background-color: $accent_soft;
}
QLabel#VideoTitle { font-size: 13px; font-weight: 700; }
QLabel#VideoSub { color: $muted; font-size: 11px; }
QLabel#ModeTitle { font-size: 18px; font-weight: 800; }
QToolButton#ModeButton {
    background-color: $surface2;
    border: 1px solid $border;
    border-radius: 12px;
    padding: 8px 14px;
    color: $muted;
    font-weight: 600;
}
QToolButton#ModeButton:checked {
    background-color: $accent_soft2;
    color: $text;
    border: 1px solid $accent;
}
QToolButton#Control {
    background: transparent;
    border: none;
    border-radius: 10px;
    padding: 6px;
}
QToolButton#Control:hover { background-color: $surface3; }
QToolButton#BigPlay {
    background-color: $accent;
    border: none;
    border-radius: 26px;
}
QSlider::groove:horizontal {
    height: 5px;
    background: $surface3;
    border-radius: 2px;
}
QSlider::sub-page:horizontal { background: $accent; border-radius: 2px; }
QSlider::handle:horizontal {
    width: 14px;
    margin: -5px 0;
    border-radius: 7px;
    background: $accent2;
}
"""
)


def build_qss(colors):
    return _QSS.safe_substitute(colors) + _VIDEO_QSS.safe_substitute(colors)
