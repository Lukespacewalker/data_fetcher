"""Fluent-inspired Windows appearance for the Qt Widgets application."""

from math import cos, sin, tau
from pathlib import Path
from string import Template

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFocusEvent,
    QFont,
    QIcon,
    QKeyEvent,
    QMouseEvent,
    QPaintEvent,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QApplication, QPushButton, QTabBar

from icons import styledark_rc, stylelight_rc  # Register the existing Qt control graphics.


LIGHT = {
    "arrow": ":/newPrefix/img light/ComboBox.png",
    "disabled_arrow": ":/newPrefix/img light/ComboBoxDisabled.png",
    "workspace": "#F3F3F3",
    "surface": "#FFFFFF",
    "field": "#FDFEFE",
    "text": "#172724",
    "muted": "#475E58",
    "border": "#CBDAD6",
    "control_border": "#8C9F9A",
    "hover": "#EAF2F0",
    "pressed": "#DBE9E5",
    "disabled": "#687C76",
    "primary": "#086454",
    "primary_hover": "#075649",
    "primary_pressed": "#064A3E",
    "on_primary": "#FFFFFF",
    "focus": "#087765",
    "focus_primary": "#052C23",
    "nav_text": "#14473E",
    "nav_hover": "rgba(0, 0, 0, 10)",
    "nav_pressed": "rgba(0, 0, 0, 16)",
    "nav_layer": "rgba(255, 255, 255, 128)",
    "nav_divider": "rgba(0, 0, 0, 21)",
    "scroll_thumb": "#757575",
    "scroll_hover": "#545454",
    "scroll_pressed": "#3D3D3D",
    "status_panel": "#FAFDFC",
    "success": "#176443",
    "warning": "#805011",
    "error": "#A62D3C",
}

DARK = {
    "arrow": ":/ComboBox/img dark/ComboBox.png",
    "disabled_arrow": ":/ComboBox/img dark/ComboBoxDisabled.png",
    "workspace": "#202020",
    "surface": "#222E2B",
    "field": "#172320",
    "text": "#EEF6F3",
    "muted": "#B2C6BF",
    "border": "#385049",
    "control_border": "#688078",
    "hover": "#293E37",
    "pressed": "#324A42",
    "disabled": "#95ABA2",
    "primary": "#83DFC6",
    "primary_hover": "#A2ECD8",
    "primary_pressed": "#68C9AE",
    "on_primary": "#092D24",
    "focus": "#88E7CE",
    "focus_primary": "#F0FFF8",
    "nav_text": "#BAF2E3",
    "nav_hover": "rgba(255, 255, 255, 15)",
    "nav_pressed": "rgba(255, 255, 255, 10)",
    "nav_layer": "rgba(255, 255, 255, 13)",
    "nav_divider": "rgba(255, 255, 255, 24)",
    "scroll_thumb": "#929292",
    "scroll_hover": "#B5B5B5",
    "scroll_pressed": "#D2D2D2",
    "status_panel": "#222E2B",
    "success": "#8ADEB0",
    "warning": "#F2CC8B",
    "error": "#FFADB5",
}


STYLESHEET = Template("""
QWidget#workspace {
    background: $workspace;
}

QWidget#workspace[mica="true"], QFrame#captionRow {
    background: transparent;
}

QStackedWidget, QWidget#searchPage, QWidget#connectionPage,
QScrollArea QWidget#qt_scrollarea_viewport {
    background: transparent;
}

QTabWidget#workspaceTabs::pane {
    border: 0;
    border-top: 1px solid $nav_divider;
    background: $nav_layer;
}

QTabWidget#workspaceTabs::tab-bar {
    alignment: left;
    left: 4px;
}

QTabBar#topNavigation {
    background: transparent;
}

QTabBar#topNavigation::tab {
    background: transparent;
    color: $text;
    border: 0;
    border-radius: 4px;
    margin: 2px 0;
    padding: 0 12px 2px;
    min-height: 42px;
}

QTabBar#topNavigation::tab:!selected:hover {
    background: $nav_hover;
}

QTabBar#topNavigation::tab:!selected:pressed {
    background: $nav_pressed;
}

QTabBar#topNavigation::tab:pressed {
    color: $muted;
}

QScrollArea {
    background: transparent;
    border: 0;
}

QScrollBar {
    background: transparent;
    border: 0;
}

QScrollBar:vertical {
    width: 12px;
}

QScrollBar:horizontal {
    height: 12px;
}

/* Keep the page scrollbar inside the frameless window's resize border. */
QScrollArea QScrollBar:vertical {
    width: 20px;
    margin-right: 8px;
}

QScrollArea QScrollBar:horizontal {
    height: 20px;
    margin-bottom: 8px;
}

QScrollBar::handle {
    background: $scroll_thumb;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    min-height: 28px;
    margin: 2px 4px;
}

QScrollBar::handle:horizontal {
    min-width: 28px;
    margin: 4px 2px;
}

QScrollBar::handle:hover,
QScrollBar::handle:pressed {
    background: $scroll_hover;
    margin: 2px;
}

QScrollBar::handle:pressed {
    background: $scroll_pressed;
}

QScrollBar::add-line,
QScrollBar::sub-line,
QScrollBar::up-arrow,
QScrollBar::down-arrow,
QScrollBar::left-arrow,
QScrollBar::right-arrow {
    width: 0;
    height: 0;
    background: transparent;
}

QScrollBar::add-page,
QScrollBar::sub-page,
QAbstractScrollArea::corner {
    background: transparent;
}

QFrame[card="true"] {
    background: $surface;
    border: 1px solid $border;
    border-radius: 9px;
}

QFrame#statusPanel {
    background: $status_panel;
    border: 1px solid $border;
    border-radius: 9px;
}

QLabel {
    background: transparent;
    color: $text;
}

QLabel[role="caption"] {
    font-size: 12pt;
    font-weight: 600;
}

QLabel[role="captionVersion"] {
    color: $muted;
    font-size: 9pt;
}

QLabel#appCredits {
    font-size: 9pt;
}

QPushButton[captionControl="true"] {
    background: transparent;
    border: 0;
    border-radius: 0;
    padding: 0;
    min-width: 46px;
    max-width: 46px;
    min-height: 32px;
    max-height: 32px;
}

QPushButton[captionControl="true"]:hover,
QPushButton[captionControl="true"][captionHovered="true"] {
    background: $nav_hover;
}

QPushButton[captionControl="true"]:pressed,
QPushButton[captionControl="true"][captionPressed="true"] {
    background: $nav_pressed;
}

QPushButton#captionClose:hover {
    background: #C42B1C;
}

QPushButton#captionClose:pressed {
    background: #A52417;
}

QLabel[role="pageTitle"] {
    font-size: 22pt;
    font-weight: 650;
}

QLabel[role="section"] {
    font-size: 15pt;
    font-weight: 650;
}

QLabel[role="field"] {
    font-weight: 600;
}

QLabel[role="muted"] {
    color: $muted;
}

QLabel[role="status"] {
    font-weight: 600;
}

QLabel[role="status"][state="idle"] { color: $muted; }
QLabel[role="status"][state="working"] { color: $nav_text; }
QLabel[role="status"][state="success"] { color: $success; }
QLabel[role="status"][state="warning"] { color: $warning; }
QLabel[role="status"][state="error"] { color: $error; }

QLineEdit, QDateEdit, QComboBox {
    background: $field;
    color: $text;
    border: 1px solid $control_border;
    border-radius: 6px;
    min-height: 22px;
    padding: 6px 10px;
    selection-background-color: $primary;
    selection-color: $on_primary;
}

QLineEdit:hover, QDateEdit:hover, QComboBox:hover {
    border-bottom-color: $muted;
}

QLineEdit:focus, QDateEdit:focus, QComboBox:focus {
    border-color: $focus;
}

QLineEdit:disabled, QDateEdit:disabled, QComboBox:disabled {
    background: $hover;
    color: $disabled;
    border-color: $border;
}

QDateEdit, QComboBox {
    padding-right: 30px;
}

QDateEdit::drop-down, QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 28px;
    background: transparent;
    border: 0;
}

QDateEdit::down-arrow, QComboBox::down-arrow {
    image: url("$arrow");
    width: 46px;
    height: 35px;
}

QDateEdit::down-arrow:disabled, QComboBox::down-arrow:disabled {
    image: url("$disabled_arrow");
}

QComboBox QAbstractItemView {
    background: $surface;
    border: 1px solid $control_border;
    selection-background-color: $primary;
    selection-color: $on_primary;
}

QCheckBox {
    min-height: 26px;
    spacing: 8px;
    color: $text;
}

QCheckBox::indicator:unchecked {
    background: $field;
    border: 1px solid $control_border;
    border-radius: 3px;
}

QCheckBox::indicator:unchecked:hover, QCheckBox::indicator:unchecked:focus {
    border-color: $focus;
}

QCheckBox:disabled {
    color: $disabled;
}

QPushButton {
    min-height: 22px;
    background: $surface;
    color: $text;
    border: 1px solid $control_border;
    border-radius: 6px;
    padding: 7px 13px;
    font-weight: 600;
}

QPushButton:hover { background: $hover; }
QPushButton:pressed { background: $pressed; }
QPushButton:focus { border-color: $focus; }

QPushButton[role="primary"] {
    background: $primary;
    color: $on_primary;
    border-color: $primary;
}

QPushButton[role="primary"]:hover {
    background: $primary_hover;
    border-color: $primary_hover;
}

QPushButton[role="primary"]:pressed {
    background: $primary_pressed;
    border-color: $primary_pressed;
}

QPushButton[role="primary"]:focus {
    border-color: $focus_primary;
}

QPushButton:disabled, QPushButton[role="primary"]:disabled {
    color: $disabled;
    background: $hover;
    border-color: $border;
}

QProgressBar {
    border: 0;
    background: $border;
    border-radius: 3px;
    min-height: 6px;
    max-height: 6px;
}

QProgressBar::chunk {
    background: $primary;
    border-radius: 3px;
}
""")


def apply_appearance(app: QApplication, dark: bool) -> None:
    colors = DARK if dark else LIGHT
    app.setStyle("Fusion")

    font = QFont()
    font.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Leelawadee UI"])
    font.setPointSizeF(10.5)
    app.setFont(font)

    palette = QPalette()
    for role, color in {
        QPalette.ColorRole.Window: "workspace",
        QPalette.ColorRole.WindowText: "text",
        QPalette.ColorRole.Base: "field",
        QPalette.ColorRole.AlternateBase: "hover",
        QPalette.ColorRole.Text: "text",
        QPalette.ColorRole.PlaceholderText: "muted",
        QPalette.ColorRole.Button: "surface",
        QPalette.ColorRole.ButtonText: "text",
        QPalette.ColorRole.Highlight: "primary",
        QPalette.ColorRole.HighlightedText: "on_primary",
        QPalette.ColorRole.Link: "focus",
        QPalette.ColorRole.ToolTipBase: "surface",
        QPalette.ColorRole.ToolTipText: "text",
        QPalette.ColorRole.Light: "hover",
        QPalette.ColorRole.Midlight: "border",
        QPalette.ColorRole.Mid: "control_border",
        QPalette.ColorRole.Dark: "muted",
        QPalette.ColorRole.Shadow: "workspace",
    }.items():
        palette.setColor(role, QColor(colors[color]))

    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText, QPalette.ColorRole.WindowText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(colors["disabled"]))

    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET.substitute(colors))


class CaptionButton(QPushButton):
    """Draw a Windows-style caption glyph on a normal Qt button."""

    def __init__(self, symbol: str, name: str):
        super().__init__()
        self.symbol = symbol
        self.setObjectName("caption" + symbol.title())
        self.setProperty("captionControl", True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAutoDefault(False)
        self.set_caption_name(name)

    def set_caption_name(self, name: str):
        self.setAccessibleName(name)
        self.setToolTip(name)

    def paintEvent(self, event: QPaintEvent):
        super().paintEvent(event)
        role = QPalette.ColorRole.WindowText if self.window().isActiveWindow() else QPalette.ColorRole.PlaceholderText
        ink = self.palette().color(role)
        if self.symbol == "close" and (self.underMouse() or self.isDown()):
            ink = QColor(Qt.GlobalColor.white)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self.width() / 2, self.height() / 2)
        painter.setPen(QPen(ink, 1))
        match self.symbol:
            case "minimize":
                painter.drawLine(QPointF(-5, 0.5), QPointF(5, 0.5))
            case "maximize":
                painter.drawRect(QRectF(-4.5, -4.5, 9, 9))
            case "restore":
                painter.drawRect(QRectF(-4.5, -2.5, 7, 7))
                back = QPainterPath(QPointF(-2.5, -2.5))
                back.lineTo(-2.5, -4.5)
                back.lineTo(4.5, -4.5)
                back.lineTo(4.5, 2.5)
                back.lineTo(2.5, 2.5)
                painter.drawPath(back)
            case "close":
                painter.drawLine(QPointF(-4.5, -4.5), QPointF(4.5, 4.5))
                painter.drawLine(QPointF(-4.5, 4.5), QPointF(4.5, -4.5))


class TopNavigationBar(QTabBar):
    """A flat pane on Mica with a short, centered selection indicator."""

    def __init__(self):
        super().__init__()
        self._keyboard_focus = False
        self.setObjectName("topNavigation")
        self.setAccessibleName("เมนูหลัก")
        self.setExpanding(False)
        self.setMinimumHeight(48)

    def paintEvent(self, event: QPaintEvent):
        super().paintEvent(event)
        index = self.currentIndex()
        if index < 0:
            return

        bounds = QRectF(self.tabRect(index))
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.hasFocus() and self._keyboard_focus:
            painter.setPen(QPen(self.palette().color(QPalette.ColorRole.Link), 1.5))
            painter.drawRoundedRect(bounds.adjusted(2, 3, -2, -3), 4, 4)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.palette().color(QPalette.ColorRole.Highlight))
        indicator = QRectF(bounds.center().x() - 8, bounds.bottom() - 7, 16, 3)
        painter.drawRoundedRect(indicator, 1.5, 1.5)

    def focusInEvent(self, event: QFocusEvent):
        self._keyboard_focus = event.reason() in (
            Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason, Qt.FocusReason.ShortcutFocusReason,
        )
        super().focusInEvent(event)
        self.update()

    def keyPressEvent(self, event: QKeyEvent):
        self._keyboard_focus = True
        super().keyPressEvent(event)
        self.update()

    def mousePressEvent(self, event: QMouseEvent):
        self._keyboard_focus = False
        super().mousePressEvent(event)
        self.update()


def interface_icon(name: str, color: QColor) -> QIcon:
    """Draw the app's small line icons at desktop and high-DPI sizes."""
    path = QPainterPath()
    match name:
        case "export":
            path.moveTo(13, 3.5)
            path.lineTo(6.5, 3.5)
            path.quadTo(5, 3.5, 5, 5)
            path.lineTo(5, 19)
            path.quadTo(5, 20.5, 6.5, 20.5)
            path.lineTo(17.5, 20.5)
            path.quadTo(19, 20.5, 19, 19)
            path.lineTo(19, 9.5)
            path.lineTo(13, 3.5)
            path.lineTo(13, 9.5)
            path.lineTo(19, 9.5)
            path.moveTo(12, 11)
            path.lineTo(12, 17)
            path.moveTo(9.5, 14.5)
            path.lineTo(12, 17)
            path.lineTo(14.5, 14.5)
        case "settings":
            path.moveTo(12 + 6.9 * cos(-tau / 16), 12 + 6.9 * sin(-tau / 16))
            for tooth in range(8):
                for offset, radius in ((-0.5, 6.9), (-0.18, 6.9), (-0.14, 9.1), (0.14, 9.1), (0.18, 6.9)):
                    angle = (tooth + offset) * tau / 8
                    path.lineTo(12 + radius * cos(angle), 12 + radius * sin(angle))
            path.closeSubpath()
            path.addEllipse(QRectF(9, 9, 6, 6))
        case "open-file":
            path.moveTo(15.5, 10.5)
            path.lineTo(15.5, 17.5)
            path.quadTo(15.5, 19, 14, 19)
            path.lineTo(6, 19)
            path.quadTo(4.5, 19, 4.5, 17.5)
            path.lineTo(4.5, 9.5)
            path.quadTo(4.5, 8, 6, 8)
            path.lineTo(11, 8)
            path.moveTo(13, 5)
            path.lineTo(19.5, 5)
            path.lineTo(19.5, 11.5)
            path.moveTo(10, 14.5)
            path.lineTo(19.5, 5)
        case "folder":
            path.moveTo(4.5, 6)
            path.lineTo(9.5, 6)
            path.lineTo(11.5, 8)
            path.lineTo(19.5, 8)
            path.quadTo(21, 8, 21, 9.5)
            path.lineTo(21, 17)
            path.quadTo(21, 18.5, 19.5, 18.5)
            path.lineTo(4.5, 18.5)
            path.quadTo(3, 18.5, 3, 17)
            path.lineTo(3, 7.5)
            path.quadTo(3, 6, 4.5, 6)
            path.closeSubpath()
        case "success":
            path.moveTo(8, 12)
            path.lineTo(10.8, 14.8)
            path.lineTo(16, 9.6)
        case "warning":
            path.moveTo(12, 4.2)
            path.lineTo(21, 19.5)
            path.lineTo(3, 19.5)
            path.closeSubpath()
            path.moveTo(12, 9)
            path.lineTo(12, 13.4)
            path.moveTo(12, 16.4)
            path.lineTo(12, 16.6)
        case "error":
            path.addEllipse(QRectF(4, 4, 16, 16))
            path.moveTo(9, 9)
            path.lineTo(15, 15)
            path.moveTo(15, 9)
            path.lineTo(9, 15)
        case "working":
            path.addEllipse(QRectF(4, 4, 16, 16))
            path.moveTo(12, 7.5)
            path.lineTo(12, 12)
            path.lineTo(15, 13.7)
        case "idle":
            path.addEllipse(QRectF(4, 4, 16, 16))
            path.moveTo(12, 8)
            path.lineTo(12, 8.2)
            path.moveTo(12, 11)
            path.lineTo(12, 16)
        case _:
            raise ValueError(f"Unknown interface icon: {name}")

    ink = color
    if name == "success":
        ink = QColor("#102C21") if color.lightnessF() > 0.6 else QColor("#FFFFFF")
    pen = QPen(ink, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(size / 24, size / 24)
        if name == "success":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(QRectF(3, 3, 18, 18))
            painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(pen)
        painter.drawPath(path)
        painter.end()
        icon.addPixmap(pixmap)
    return icon


def app_icon() -> QIcon:
    return QIcon(str(Path(__file__).resolve().parent.parent / "icons" / "data-fetcher.ico"))
