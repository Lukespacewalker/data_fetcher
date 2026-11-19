"""Windows 11 appearance for the Qt Widgets application."""

from string import Template

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QApplication

from icons import styledark_rc, stylelight_rc  # Register the existing Qt control graphics.


LIGHT = {
    "arrow": ":/newPrefix/img light/ComboBox.png",
    "disabled_arrow": ":/newPrefix/img light/ComboBoxDisabled.png",
    "workspace": "#F4F6F2",
    "surface": "#FFFFFF",
    "field": "#FBFDFB",
    "text": "#192D29",
    "muted": "#516662",
    "border": "#D6E2DD",
    "control_border": "#98ADA6",
    "hover": "#EDF4F0",
    "pressed": "#DFEBE5",
    "disabled": "#80908B",
    "primary": "#09685A",
    "primary_hover": "#07594D",
    "primary_pressed": "#064A40",
    "on_primary": "#FFFFFF",
    "focus": "#167B69",
    "focus_primary": "#052C23",
    "tab_selected": "#DFEEE7",
    "tab_text": "#164D40",
    "status_panel": "#F7FAF7",
    "success": "#146641",
    "warning": "#805011",
    "error": "#A62D3C",
}

DARK = {
    "arrow": ":/ComboBox/img dark/ComboBox.png",
    "disabled_arrow": ":/ComboBox/img dark/ComboBoxDisabled.png",
    "workspace": "#121A18",
    "surface": "#1C2825",
    "field": "#16211E",
    "text": "#EBF4F0",
    "muted": "#B0C3BB",
    "border": "#344743",
    "control_border": "#5A746A",
    "hover": "#253A32",
    "pressed": "#30483F",
    "disabled": "#80958B",
    "primary": "#75DCC1",
    "primary_hover": "#96E9D4",
    "primary_pressed": "#5CC5A9",
    "on_primary": "#092D24",
    "focus": "#88E7CE",
    "focus_primary": "#F0FFF8",
    "tab_selected": "#29473D",
    "tab_text": "#ACF1DB",
    "status_panel": "#1A2421",
    "success": "#8ADEB0",
    "warning": "#F2CC8B",
    "error": "#FFADB5",
}


STYLESHEET = Template("""
QWidget#workspace {
    background: $workspace;
}

QScrollArea {
    background: transparent;
    border: 0;
}

QFrame#hero {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0.7,
                                stop:0 #092F29, stop:0.63 #0D4137, stop:1 #125547);
    border: 1px solid #276455;
    border-radius: 16px;
}

QLabel#heroTitle {
    color: #F5FFF9;
    font-size: 25pt;
    font-weight: 650;
}

QLabel#heroSubtitle {
    color: #C0DCD4;
    font-size: 10.5pt;
}

QTabWidget#workspaceTabs::pane {
    border: 0;
    margin-top: 14px;
}

QTabBar::tab {
    color: $muted;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 6px 16px;
    margin-right: 6px;
    min-height: 24px;
    font-weight: 600;
}

QTabBar::tab:hover {
    background: $hover;
}

QTabBar::tab:selected {
    color: $tab_text;
    background: $tab_selected;
}

QTabBar::tab:focus {
    border-color: $focus;
}

QFrame[card="true"] {
    background: $surface;
    border: 1px solid $border;
    border-radius: 14px;
}

QFrame#statusPanel {
    background: $status_panel;
    border: 1px solid $border;
    border-radius: 12px;
}

QLabel {
    background: transparent;
    color: $text;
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
QLabel[role="status"][state="working"] { color: $tab_text; }
QLabel[role="status"][state="success"] { color: $success; }
QLabel[role="status"][state="warning"] { color: $warning; }
QLabel[role="status"][state="error"] { color: $error; }

QLineEdit, QDateEdit, QComboBox {
    background: $field;
    color: $text;
    border: 1px solid $control_border;
    border-radius: 8px;
    min-height: 22px;
    padding: 7px 10px;
    selection-background-color: $primary;
    selection-color: $on_primary;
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
    min-height: 23px;
    background: $surface;
    color: $text;
    border: 2px solid $border;
    border-radius: 8px;
    padding: 7px 14px;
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


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(size / 48, size / 48)

        painter.setPen(QPen(QColor("#358473"), 1))
        painter.setBrush(QColor("#106454"))
        painter.drawRoundedRect(QRectF(1, 1, 46, 46), 12, 12)

        paper = QPainterPath()
        paper.moveTo(17, 11)
        paper.lineTo(26, 11)
        paper.lineTo(33, 18)
        paper.lineTo(33, 34)
        paper.quadTo(33, 36, 31, 36)
        paper.lineTo(17, 36)
        paper.quadTo(15, 36, 15, 34)
        paper.lineTo(15, 13)
        paper.quadTo(15, 11, 17, 11)
        paper.closeSubpath()
        painter.setBrush(QColor("#F2FFF9"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(paper)

        fold = QPainterPath(QPointF(26, 11))
        fold.lineTo(26, 18)
        fold.lineTo(33, 18)
        fold.closeSubpath()
        painter.setBrush(QColor("#8FDCBA"))
        painter.drawPath(fold)

        arrow_pen = QPen(QColor("#106454"))
        arrow_pen.setWidthF(2.25)
        arrow_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(arrow_pen)
        painter.drawLine(QPointF(24, 20.5), QPointF(24, 30.5))
        painter.drawLine(QPointF(20.3, 26.8), QPointF(24, 30.5))
        painter.drawLine(QPointF(27.7, 26.8), QPointF(24, 30.5))
        painter.end()
        icon.addPixmap(pixmap)
    return icon
