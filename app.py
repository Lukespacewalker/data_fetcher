import sys
from pathlib import Path

from PySide6.QtCore import QDate, QLocale, QObject, QSize, Qt, QThread, QUrl, Signal, Slot
from PySide6.QtGui import QCloseEvent, QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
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
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from modules.appearance import app_icon, apply_appearance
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
        self.settings_path = settings_path
        try:
            settings = ConnectionSettings.load(settings_path)
            initial_message = "บันทึกการตั้งค่าเพื่อใช้ครั้งถัดไป"
            initial_state = "idle"
        except (OSError, ValueError):
            settings = ConnectionSettings()
            initial_message = "อ่านไฟล์ตั้งค่าไม่ได้ กรุณากรอกและบันทึกใหม่"
            initial_state = "warning"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 10, 0, 0)
        panel, content = card()
        layout.addWidget(panel)
        layout.addStretch()

        content.addWidget(label("ตั้งค่า MySQL", "section"))
        intro = label("ใช้บัญชีที่มีสิทธิ์อ่านฐานข้อมูล HosXP", "muted")
        intro.setWordWrap(True)
        content.addWidget(intro)
        content.addSpacing(6)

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
    def __init__(self, connection: ConnectionPage, templates: list[Path], output_dir: Path):
        super().__init__()
        self.connection = connection
        self.output_dir = output_dir
        self._thread = None
        self._job = None
        self._result_file = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 10, 0, 0)
        layout.setSpacing(14)
        form_panel, form = card()
        layout.addWidget(form_panel, 3)
        status_panel, status = card()
        status_panel.setObjectName("statusPanel")
        layout.addWidget(status_panel, 2)

        form.addWidget(label("เงื่อนไขการค้นหา", "section"))
        self.complaint = QLineEdit()
        self.complaint.setPlaceholderText("เช่น ตรวจสุขภาพประจำปี")
        self.complaint.textChanged.connect(self.refresh_search)
        self.complaint.returnPressed.connect(self.start_export)
        form.addWidget(field("อาการสำคัญ (Chief complaint)", self.complaint))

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
        form.addStretch()
        self.search = button("ค้นหาและส่งออก Excel", "primary")
        self.search.clicked.connect(self.start_export)
        form.addWidget(self.search)
        QWidget.setTabOrder(self.complaint, self.start_date)
        QWidget.setTabOrder(self.start_date, self.limit_dates)
        QWidget.setTabOrder(self.limit_dates, self.end_date)
        QWidget.setTabOrder(self.end_date, self.template)
        QWidget.setTabOrder(self.template, self.search)

        status.addWidget(label("ผลการส่งออก", "section"))
        self.status_title = label("", "status")
        self.status_title.setWordWrap(True)
        status.addWidget(self.status_title)
        self.details = label("", "muted")
        self.details.setWordWrap(True)
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        status.addWidget(self.details)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setAccessibleName("กำลังค้นหาและสร้างไฟล์ Excel")
        self.progress.hide()
        status.addWidget(self.progress)
        status.addStretch()
        self.open_file = button("เปิดไฟล์ Excel")
        self.open_file.clicked.connect(self.open_result)
        self.open_file.hide()
        status.addWidget(self.open_file)
        self.open_folder = button("เปิดโฟลเดอร์ผลลัพธ์")
        self.open_folder.setEnabled(self.output_dir.is_dir())
        self.open_folder.clicked.connect(self.open_output_folder)
        status.addWidget(self.open_folder)

        if templates:
            self.show_status("idle", "พร้อมค้นหา", "เลือกเงื่อนไขแล้วกดค้นหาและส่งออก Excel")
        else:
            self.show_status("warning", "ไม่พบเทมเพลต", "เพิ่มไฟล์ .xlsx ในโฟลเดอร์ templates แล้วเปิดโปรแกรมใหม่")
        self.refresh_search()

    def show_status(self, state, title, detail):
        set_status(self.status_title, state, title)
        self.details.setText(detail)
        self.details.setToolTip(detail)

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
            self.show_status("error", "ตรวจสอบการเชื่อมต่อ", error + " ในแท็บการเชื่อมต่อ")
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
        self.setMinimumSize(660, 465)
        available = self.screen().availableGeometry()
        self.resize(min(936, available.width() - 32), min(620, available.height() - 50))

        workspace = QWidget()
        workspace.setObjectName("workspace")
        layout = QVBoxLayout(workspace)
        layout.setContentsMargins(22, 20, 22, 22)
        layout.setSpacing(12)
        self.setCentralWidget(workspace)

        hero = QFrame()
        hero.setObjectName("hero")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(21, 16, 21, 16)
        hero_layout.setSpacing(15)
        mark = QLabel()
        mark.setPixmap(self.windowIcon().pixmap(QSize(48, 48), self.devicePixelRatioF()))
        mark.setFixedSize(49, 49)
        hero_layout.addWidget(mark)
        title_block = QVBoxLayout()
        title_block.setSpacing(2)
        title = label("Data Fetcher")
        title.setObjectName("heroTitle")
        subtitle = label("ดึงข้อมูลจาก HosXP เป็นไฟล์ Excel")
        subtitle.setObjectName("heroSubtitle")
        title_block.addWidget(title)
        title_block.addWidget(subtitle)
        hero_layout.addLayout(title_block, 1)
        layout.addWidget(hero)

        self.connection_page = ConnectionPage(settings_path)
        self.export_page = ExportPage(self.connection_page, templates, output_dir)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("workspaceTabs")
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(scroll_page(self.export_page), "ค้นหาและส่งออก")
        self.tabs.addTab(scroll_page(self.connection_page), "การเชื่อมต่อ")
        layout.addWidget(self.tabs, 1)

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
