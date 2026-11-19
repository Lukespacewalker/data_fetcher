import sys
from pathlib import Path

from PySide6.QtCore import QDate, QEvent, QLocale, QObject, QSize, Qt, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QCloseEvent, QDesktopServices, QPalette, QResizeEvent
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from modules.appearance import app_icon, apply_appearance, interface_icon
from modules.settings import ConnectionSettings


def label(text: str, role: str = "") -> QLabel:
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if role:
        widget.setProperty("role", role)
    return widget


def card() -> tuple[QFrame, QVBoxLayout]:
    panel = QFrame()
    panel.setProperty("card", True)
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(22, 20, 22, 20)
    layout.setSpacing(12)
    return panel, layout


def page_layout(page: QWidget, title: str, subtitle: str) -> QVBoxLayout:
    layout = QVBoxLayout(page)
    layout.setContentsMargins(0, 17, 0, 10)
    layout.setSpacing(12)
    header = QVBoxLayout()
    header.setSpacing(4)
    header.addWidget(label(title, "pageTitle"))
    description = label(subtitle, "muted")
    description.setWordWrap(True)
    header.addWidget(description)
    layout.addLayout(header)
    layout.addSpacing(2)
    return layout


def field(title: str, control: QWidget) -> QWidget:
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)
    caption = label(title, "field")
    caption.setBuddy(control)
    control.setAccessibleName(title)
    layout.addWidget(caption)
    layout.addWidget(control)
    return widget


def button(text: str, role: str = "secondary") -> QPushButton:
    control = QPushButton(text)
    control.setProperty("role", role)
    return control


def set_status(widget: QLabel, state: str, message: str) -> None:
    widget.setText(message)
    widget.setProperty("state", state)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def date_picker() -> QDateEdit:
    picker = QDateEdit(QDate.currentDate())
    picker.setLocale(QLocale("en_GB"))
    picker.setDisplayFormat("dd/MM/yyyy")
    picker.setCalendarPopup(True)
    return picker


def scroll_page(page: QWidget) -> QScrollArea:
    area = QScrollArea()
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidgetResizable(True)
    area.setWidget(page)
    area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return area


class ExportJob(QObject):
    completed = Signal(str, str)

    def __init__(self, settings, template, complaint, start, end, output_dir):
        super().__init__()
        self.settings = settings
        self.template = template
        self.complaint = complaint
        self.start = start
        self.end = end
        self.output_dir = output_dir

    @Slot()
    def run(self):
        try:
            state, detail = self.export()
        except Exception:
            state = "error"
            detail = "เกิดข้อผิดพลาดระหว่างสร้างไฟล์ กรุณาตรวจสอบเทมเพลตและลองใหม่"
        self.completed.emit(state, detail)

    def export(self) -> tuple[str, str]:
        from sqlalchemy.exc import DBAPIError, SQLAlchemyError

        from modules.fetcher import Fetcher, NoMatchesError

        settings = self.settings
        fetcher = None
        try:
            fetcher = Fetcher(
                settings.username, settings.password, settings.mysqlAddress, settings.port, settings.database
            )
            try:
                fetcher.change_template(self.template)
            except Exception:
                return "error", "อ่านเทมเพลตไม่ได้ กรุณาตรวจสอบว่าเป็นไฟล์ .xlsx ที่เปิดได้"
            name = fetcher.get_data(self.complaint, self.start, self.end, output_dir=self.output_dir)
        except NoMatchesError:
            return "warning", "ลองปรับอาการสำคัญหรือช่วงวันที่แล้วค้นหาอีกครั้ง"
        except DBAPIError as error:
            if getattr(error.orig, "errno", None) in {1044, 1045, 1049, 2002, 2003, 2005, 2006, 2013, 2055}:
                return "error", "เชื่อมต่อ MySQL ไม่สำเร็จ กรุณาตรวจสอบการตั้งค่าการเชื่อมต่อ"
            return "error", "อ่านข้อมูลจาก HosXP ไม่สำเร็จ กรุณาตรวจสอบการเชื่อมต่อและสิทธิ์การอ่านฐานข้อมูล"
        except SQLAlchemyError:
            return "error", "อ่านข้อมูลจาก HosXP ไม่สำเร็จ กรุณาตรวจสอบการตั้งค่า MySQL"
        except OSError:
            return "error", "บันทึกไฟล์ไม่ได้ กรุณาปิดไฟล์ Excel ที่เปิดอยู่และตรวจสอบสิทธิ์ในโฟลเดอร์ผลลัพธ์"
        else:
            return "success", name
        finally:
            if fetcher is not None:
                fetcher.close()


class ConnectionPage(QWidget):
    def __init__(self, settings_path: Path):
        super().__init__()
        self.setObjectName("connectionPage")
        self.settings_path = settings_path
        try:
            settings = ConnectionSettings.load(settings_path)
            initial_message = "บันทึกการตั้งค่าเพื่อใช้ครั้งถัดไป"
            initial_state = "idle"
        except (OSError, ValueError):
            settings = ConnectionSettings()
            initial_message = "อ่านไฟล์ตั้งค่าไม่ได้ กรุณากรอกและบันทึกใหม่"
            initial_state = "warning"

        layout = page_layout(self, "ตั้งค่า", "ใช้บัญชีที่มีสิทธิ์อ่านฐานข้อมูล HosXP")
        panel, content = card()
        layout.addWidget(panel)
        layout.addStretch()

        content.addWidget(label("ตั้งค่า MySQL", "section"))

        self.address = QLineEdit(settings.mysqlAddress)
        self.address.setPlaceholderText("เช่น 127.0.0.1")
        self.port = QLineEdit(settings.port)
        self.port.setPlaceholderText("3306")
        self.database = QLineEdit(settings.database)
        self.database.setPlaceholderText("เช่น hos")
        self.username = QLineEdit(settings.username)
        self.password = QLineEdit(settings.password)
        self.password.setEchoMode(QLineEdit.EchoMode.Password)

        form = QGridLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(14)
        form.setColumnStretch(0, 3)
        form.setColumnStretch(1, 3)
        form.setColumnStretch(2, 2)
        form.addWidget(field("ที่อยู่เซิร์ฟเวอร์", self.address), 0, 0, 1, 2)
        form.addWidget(field("พอร์ต", self.port), 0, 2)
        form.addWidget(field("ชื่อฐานข้อมูล", self.database), 1, 0)
        form.addWidget(field("ชื่อผู้ใช้", self.username), 1, 1)
        form.addWidget(field("รหัสผ่าน", self.password), 1, 2)
        content.addLayout(form)

        content.addSpacing(10)
        footer = QHBoxLayout()
        self.notice = label("", "status")
        self.notice.setWordWrap(True)
        set_status(self.notice, initial_state, initial_message)
        footer.addWidget(self.notice, 1)
        self.save_button = button("บันทึกการตั้งค่า", "primary")
        self.save_button.clicked.connect(self.save_settings)
        footer.addWidget(self.save_button)
        content.addLayout(footer)
        for control in (self.address, self.port, self.database, self.username, self.password):
            control.textEdited.connect(self.mark_edited)

    def connection_settings(self) -> ConnectionSettings:
        return ConnectionSettings(
            mysqlAddress=self.address.text().strip(),
            port=self.port.text().strip(),
            username=self.username.text(),
            password=self.password.text(),
            database=self.database.text().strip(),
        )

    @Slot()
    def mark_edited(self):
        set_status(self.notice, "idle", "ใช้ค่าที่แก้ไขได้ทันที กดบันทึกเพื่อใช้ครั้งถัดไป")

    @Slot()
    def save_settings(self):
        settings = self.connection_settings()
        error = settings.validation_error()
        if error:
            set_status(self.notice, "error", error)
            return
        try:
            settings.save(self.settings_path)
        except OSError:
            set_status(self.notice, "error", "บันทึกการตั้งค่าไม่ได้ กรุณาตรวจสอบสิทธิ์ของโฟลเดอร์โปรแกรม")
        else:
            set_status(self.notice, "success", "บันทึกการตั้งค่าแล้ว")


class ExportPage(QWidget):
    result_changed = Signal()

    def __init__(self, connection: ConnectionPage, templates: list[Path], output_dir: Path):
        super().__init__()
        self.setObjectName("searchPage")
        self.connection = connection
        self.output_dir = output_dir
        self._thread = None
        self._job = None
        self._result_file = None

        layout = page_layout(self, "ดึงข้อมูล", "ค้นหาข้อมูลจาก HosXP และส่งออกเป็นไฟล์ Excel")
        form_panel, form = card()
        self.form_layout = form
        layout.addWidget(form_panel)

        self.form_heading = label("เงื่อนไขการค้นหา", "section")
        form.addWidget(self.form_heading)
        self.complaint = QLineEdit()
        self.complaint.setPlaceholderText("เช่น ตรวจสุขภาพประจำปี")
        self.complaint.textChanged.connect(self.refresh_search)
        self.complaint.returnPressed.connect(self.start_export)
        form.addWidget(field("อาการสำคัญ", self.complaint))

        self.start_date = date_picker()
        self.end_date = date_picker()
        self.end_date.setEnabled(False)
        self.end_date.setMinimumDate(self.start_date.date())
        self.start_date.dateChanged.connect(self.end_date.setMinimumDate)
        dates = QHBoxLayout()
        dates.setSpacing(12)
        dates.addWidget(field("วันที่เริ่มต้น", self.start_date), 1)
        dates.addWidget(field("วันที่สิ้นสุด", self.end_date), 1)
        form.addLayout(dates)
        self.limit_dates = QCheckBox("ระบุวันที่สิ้นสุด")
        self.limit_dates.toggled.connect(self.end_date.setEnabled)
        form.addWidget(self.limit_dates)

        self.template = QComboBox()
        for path in templates:
            self.template.addItem(path.name, path)
        self.template.setEnabled(bool(templates))
        form.addWidget(field("เทมเพลต Excel", self.template))
        form.addSpacing(2)
        self.search = button("ค้นหาและส่งออก Excel", "primary")
        self.search.clicked.connect(self.start_export)
        form.addWidget(self.search, 0, Qt.AlignmentFlag.AlignLeft)
        QWidget.setTabOrder(self.complaint, self.start_date)
        QWidget.setTabOrder(self.start_date, self.limit_dates)
        QWidget.setTabOrder(self.limit_dates, self.end_date)
        QWidget.setTabOrder(self.end_date, self.template)
        QWidget.setTabOrder(self.template, self.search)

        self.result_panel, result = card()
        self.result_panel.setObjectName("statusPanel")
        result.setContentsMargins(17, 13, 17, 13)
        self.result_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.result_row.setSpacing(12)
        result.addLayout(self.result_row)
        layout.addWidget(self.result_panel)
        layout.addStretch()

        summary = QHBoxLayout()
        summary.setSpacing(11)
        self.result_mark = QLabel()
        self.result_mark.setObjectName("resultMark")
        self.result_mark.setFixedSize(22, 22)
        summary.addWidget(self.result_mark, 0, Qt.AlignmentFlag.AlignTop)
        status = QVBoxLayout()
        status.setSpacing(3)
        summary.addLayout(status, 1)
        self.result_row.addLayout(summary, 1)

        self.status_title = label("", "status")
        self.status_title.setWordWrap(True)
        status.addWidget(self.status_title)
        self.details = label("", "muted")
        self.details.setWordWrap(True)
        self.details.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        status.addWidget(self.details)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setAccessibleName("กำลังค้นหาและสร้างไฟล์ Excel")
        self.progress.hide()
        status.addWidget(self.progress)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.result_row.addLayout(actions)
        self.open_file = button("เปิดไฟล์ Excel")
        self.open_file.clicked.connect(self.open_result)
        self.open_file.hide()
        actions.addWidget(self.open_file)
        self.open_folder = button("เปิดโฟลเดอร์")
        self.open_folder.setEnabled(self.output_dir.is_dir())
        self.open_folder.clicked.connect(self.open_output_folder)
        actions.addWidget(self.open_folder)

        if templates:
            self.show_status("idle", "ยังไม่มีผลการค้นหา", "ไฟล์ Excel จะถูกบันทึกในโฟลเดอร์ outputs")
        else:
            self.show_status("warning", "ไม่พบเทมเพลต", "เพิ่มไฟล์ .xlsx ในโฟลเดอร์ templates แล้วเปิดโปรแกรมใหม่")
        self.update_icons()
        self.refresh_search()

    def show_status(self, state, title, detail):
        set_status(self.status_title, state, title)
        self.details.setText(detail)
        self.details.setToolTip(detail)
        self.update_result_icon()
        self.result_changed.emit()

    def update_result_icon(self):
        color = self.status_title.palette().color(QPalette.ColorRole.WindowText)
        icon = interface_icon(self.status_title.property("state"), color)
        self.result_mark.setPixmap(icon.pixmap(QSize(22, 22), self.devicePixelRatioF()))

    def update_icons(self):
        palette = self.palette()
        ink = palette.color(QPalette.ColorRole.WindowText)
        on_accent = palette.color(QPalette.ColorRole.HighlightedText)
        self.search.setIcon(interface_icon("export", on_accent))
        self.open_file.setIcon(interface_icon("open-file", ink))
        self.open_folder.setIcon(interface_icon("folder", ink))
        self.update_result_icon()

    def changeEvent(self, event: QEvent):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.PaletteChange, QEvent.Type.StyleChange) and hasattr(self, "open_folder"):
            self.update_icons()

    def resizeEvent(self, event: QResizeEvent):
        super().resizeEvent(event)
        direction = QBoxLayout.Direction.TopToBottom if event.size().width() < 690 else QBoxLayout.Direction.LeftToRight
        self.result_row.setDirection(direction)

    def set_short_layout(self, short: bool):
        if self.form_heading.isHidden() == short:
            return
        self.form_heading.setHidden(short)
        self.layout().setContentsMargins(0, 7 if short else 17, 0, 10)
        self.layout().setSpacing(8 if short else 12)
        inset = 11 if short else 20
        self.form_layout.setContentsMargins(22, inset, 22, inset)
        self.form_layout.setSpacing(6 if short else 12)

    def is_running(self):
        return self._thread is not None

    @Slot()
    def refresh_search(self):
        self.search.setEnabled(
            not self.is_running() and bool(self.complaint.text().strip()) and self.template.currentIndex() >= 0
        )

    @Slot()
    def start_export(self):
        if not self.search.isEnabled():
            return
        settings = self.connection.connection_settings()
        error = settings.validation_error()
        if error:
            self.show_status("error", "ตรวจสอบการเชื่อมต่อ", error + " ในหน้าตั้งค่า")
            return

        self._result_file = None
        self.open_file.hide()
        self.progress.show()
        self.search.setText("กำลังส่งออก…")
        self.show_status("working", "กำลังค้นหา", "ระบบกำลังอ่านข้อมูลจาก HosXP และเตรียมไฟล์ Excel")
        self._thread = QThread(self)
        self._job = ExportJob(
            settings, self.template.currentData(), self.complaint.text(),
            self.start_date.date(), self.end_date.date() if self.limit_dates.isChecked() else None,
            self.output_dir,
        )
        self._job.moveToThread(self._thread)
        self._thread.started.connect(self._job.run)
        self._job.completed.connect(self.show_outcome)
        self._job.completed.connect(self._thread.quit)
        self._thread.finished.connect(self._job.deleteLater)
        self._thread.finished.connect(self.finish_export)
        self.refresh_search()
        self._thread.start()

    @Slot(str, str)
    def show_outcome(self, state, detail):
        if state == "success":
            self._result_file = self.output_dir / detail
            self.show_status(state, "ส่งออกสำเร็จ", detail)
            self.open_file.show()
        elif state == "warning":
            self.show_status(state, "ไม่พบข้อมูล", detail)
        else:
            self.show_status(state, "ส่งออกไม่สำเร็จ", detail)

    @Slot()
    def finish_export(self):
        self._thread.wait()
        self._thread.deleteLater()
        self._thread = None
        self._job = None
        self.progress.hide()
        self.search.setText("ค้นหาและส่งออก Excel")
        self.open_folder.setEnabled(self.output_dir.is_dir())
        self.refresh_search()

    @Slot()
    def open_result(self):
        if self._result_file and self._result_file.is_file():
            if QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._result_file))):
                return
        self.show_status("error", "เปิดไฟล์ไม่ได้", "ตรวจสอบไฟล์ในโฟลเดอร์ผลลัพธ์")

    @Slot()
    def open_output_folder(self):
        if self.output_dir.is_dir() and QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.output_dir))):
            return
        self.show_status("error", "เปิดโฟลเดอร์ไม่ได้", str(self.output_dir))


class MainWindow(QMainWindow):
    def __init__(self, settings_path: Path, templates: list[Path], output_dir: Path):
        super().__init__()
        self.setWindowTitle("Data Fetcher · HosXP")
        self.setMinimumSize(590, 430)
        available = self.screen().availableGeometry()
        self.resize(min(960, available.width() - 32), min(663, available.height() - 50))

        workspace = QWidget()
        workspace.setObjectName("workspace")
        layout = QVBoxLayout(workspace)
        layout.setContentsMargins(22, 10, 22, 12)
        self.setCentralWidget(workspace)

        self.connection_page = ConnectionPage(settings_path)
        self.export_page = ExportPage(self.connection_page, templates, output_dir)
        self.export_view = scroll_page(self.export_page)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("workspaceTabs")
        self.tabs.setTabPosition(QTabWidget.TabPosition.North)
        self.tabs.setDocumentMode(True)
        self.tabs.setIconSize(QSize(16, 16))
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.tabBar().setExpanding(False)
        self.tabs.addTab(self.export_view, "ดึงข้อมูล")
        self.tabs.addTab(scroll_page(self.connection_page), "ตั้งค่า")
        layout.addWidget(self.tabs, 1)
        self.update_nav_icons()
        self.export_page.result_changed.connect(self.schedule_result_reveal)

    def update_nav_icons(self):
        ink = self.palette().color(QPalette.ColorRole.WindowText)
        self.tabs.setTabIcon(0, interface_icon("export", ink))
        self.tabs.setTabIcon(1, interface_icon("connection", ink))

    def changeEvent(self, event: QEvent):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.PaletteChange, QEvent.Type.StyleChange) and hasattr(self, "tabs"):
            self.update_nav_icons()

    def resizeEvent(self, event: QResizeEvent):
        super().resizeEvent(event)
        if hasattr(self, "export_page"):
            self.export_page.set_short_layout(event.size().height() < 505)

    @Slot()
    def schedule_result_reveal(self):
        QTimer.singleShot(0, self.reveal_result)

    def reveal_result(self):
        if self.tabs.currentWidget() is self.export_view:
            self.export_view.ensureWidgetVisible(self.export_page.result_panel, 0, 8)

    def closeEvent(self, event: QCloseEvent):
        if self.export_page.is_running():
            event.ignore()
            self.tabs.setCurrentIndex(0)
            if self.export_page.status_title.property("state") == "working":
                self.export_page.show_status("working", "กำลังค้นหา", "กรุณารอให้การส่งออกเสร็จก่อนปิดโปรแกรม")
        else:
            super().closeEvent(event)


def find_templates(app_dir: Path, resource_dir: Path) -> list[Path]:
    templates = {}
    for directory in dict.fromkeys((app_dir, resource_dir)):
        for path in (directory / "templates").glob("*.xlsx"):
            if path.is_file() and not path.name.startswith("~$"):
                templates.setdefault(path.name.casefold(), path)
    return sorted(templates.values(), key=lambda path: path.name.casefold())


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Data Fetcher")
    app.setWindowIcon(app_icon())
    hints = app.styleHints()

    def set_color_scheme(scheme):
        apply_appearance(app, scheme == Qt.ColorScheme.Dark)

    set_color_scheme(hints.colorScheme())
    hints.colorSchemeChanged.connect(set_color_scheme)
    resource_dir = Path(__file__).resolve().parent
    frozen = getattr(sys, "frozen", False)
    app_dir = Path(sys.executable).resolve().parent if frozen else resource_dir
    settings_path = app_dir / ("config.json" if frozen else "config.local.json")
    window = MainWindow(settings_path, find_templates(app_dir, resource_dir), app_dir / "outputs")
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
