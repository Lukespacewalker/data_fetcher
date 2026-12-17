import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from mysql.connector.errors import NotSupportedError, ProgrammingError
from PySide6.QtCore import QDeadlineTimer, QPoint, Qt
from PySide6.QtGui import QPalette, QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QBoxLayout, QLabel, QStyle, QStyleOptionSlider, QTabWidget
from sqlalchemy.exc import DBAPIError

from app import ExportJob, MainWindow
from modules.appearance import app_icon, apply_appearance
from modules.healthinsight_template import TEMPLATE_NAME, read_template
from modules.settings import ConnectionSettings
from modules.version import VERSION
from test_healthinsight_template import DICTIONARY, make_template


class NavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.name != "nt":
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])
        apply_appearance(cls.app, False)

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name)
        self.path = path
        self.window = MainWindow(path / "config.json", [path / "test.xlsx"], path / "outputs")
        self.addCleanup(self.window.close)
        self.window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.window.show()
        self.app.processEvents()

    def test_two_top_pages_remain_keyboard_accessible_at_both_sizes(self):
        tabs = self.window.tabs
        page = self.window.export_page
        page.complaint.setText("sample")
        for width, height in ((960, 663), (590, 430)):
            with self.subTest(width=width):
                self.window.resize(width, height)
                self.app.processEvents()
                self.assertEqual(tabs.tabPosition(), QTabWidget.TabPosition.North)
                self.assertEqual([tabs.tabText(index) for index in range(tabs.count())], ["ดึงข้อมูล", "ตั้งค่า"])
                QTest.keyClick(tabs.tabBar(), Qt.Key.Key_Right)
                self.assertTrue(self.window.connection_page.isVisible())
                QTest.keyClick(tabs.tabBar(), Qt.Key.Key_Left)
                self.assertTrue(page.isVisible())
                self.assertEqual(page.complaint.text(), "sample")

    def test_title_bar_reserves_space_for_caption_buttons_at_minimum_width(self):
        window = self.window
        window.setWindowIcon(app_icon())
        with patch("app.install_window_chrome", return_value=True), patch("app.caption_height", return_value=48):
            window.enable_windows_chrome(False)
        window.resize(590, 478)
        self.app.processEvents()

        row = window.caption_row
        buttons = (window.caption_minimize, window.caption_maximize, window.caption_close)
        self.assertEqual(row.height(), 48)
        self.assertEqual(window.tabs.y(), row.height())
        self.assertFalse(window.caption_icon.pixmap().isNull())
        self.assertGreaterEqual(window.caption_title.font().pointSizeF(), 12)
        self.assertLess(window.caption_title.geometry().right(), buttons[0].x())
        version = window.caption_version
        self.assertEqual(version.text(), f"v{VERSION}")
        self.assertEqual(version.x(), window.caption_title.x())
        self.assertGreater(version.y(), window.caption_title.geometry().bottom())
        self.assertLess(version.geometry().bottom(), row.height())
        self.assertLess(version.geometry().right(), buttons[0].x())
        self.assertEqual(row.width() - buttons[0].x(), 138)
        for button in buttons:
            self.assertEqual((button.y(), button.width(), button.height()), (0, 46, 32))

    def test_result_below_form_with_actions_visible_in_a_compact_window(self):
        self.window.resize(590, 430)
        self.app.processEvents()
        page = self.window.export_page
        pane = self.window.export_view
        pane.verticalScrollBar().setValue(0)
        search_bottom = page.search.mapTo(pane.viewport(), QPoint(0, page.search.height())).y()
        self.assertLessEqual(search_bottom, pane.viewport().height())
        detail = "output_" + "example" * 20 + ".xlsx"
        page.show_outcome("success", detail)
        self.app.processEvents()

        self.assertEqual(page.result_row.direction(), QBoxLayout.Direction.TopToBottom)
        button_bottom = page.search.mapTo(page, QPoint(0, page.search.height())).y()
        self.assertGreater(page.result_panel.y(), button_bottom)
        self.assertEqual(page.details.text(), detail)
        self.assertEqual(pane.horizontalScrollBar().maximum(), 0)
        bottom = page.open_file.mapTo(pane.viewport(), QPoint(0, page.open_file.height())).y()
        self.assertLessEqual(bottom, pane.viewport().height())

    def test_export_with_import_issues_keeps_result_actions_available(self):
        self.window.resize(590, 430)
        page = self.window.export_page
        connection = self.window.connection_page
        connection.address.setText("127.0.0.1")
        connection.username.setText("reader")
        connection.database.setText("test")
        page.complaint.setText("sample")
        output = self.path / "outputs" / "report.xlsx"
        output.parent.mkdir()
        output.touch()

        with (
            patch.object(self.window.template_controls, "validate_selection", return_value=b"fixture"),
            patch("modules.fetcher.Fetcher") as constructor,
        ):
            fetcher = constructor.return_value
            fetcher.export_data.return_value = SimpleNamespace(filename=output.name, issue_count=3)
            page.start_export()
            deadline = QDeadlineTimer(4000)
            while page.is_running() and not deadline.hasExpired():
                QTest.qWait(10)
            self.assertFalse(page.is_running())
            fetcher.export_data.assert_called_once()

        self.assertEqual(page.status_title.property("state"), "warning")
        self.assertEqual(page.status_title.text(), "ส่งออกสำเร็จ มีรายการที่ต้องตรวจสอบ")
        self.assertEqual(page.details.text(), "ตรวจสอบ 3 รายการในชีต Import Issues\nreport.xlsx")
        viewport = self.window.export_view.viewport()
        for action in (page.open_file, page.open_folder):
            self.assertTrue(action.isVisible() and action.isEnabled())
            self.assertGreaterEqual(action.mapTo(viewport, QPoint()).y(), 0)
            self.assertLessEqual(action.mapTo(viewport, QPoint(0, action.height())).y(), viewport.height())
        with patch("app.QDesktopServices.openUrl", return_value=True) as open_url:
            page.open_file.click()
            self.assertEqual(Path(open_url.call_args.args[0].toLocalFile()), output)

        connection.port.setText("invalid")
        page.start_export()
        self.assertEqual(page.status_title.property("state"), "error")
        self.assertFalse(page.open_file.isVisible())
        self.assertIsNone(page._result_file)
        self.assertTrue(page.open_folder.isEnabled())

    def test_exports_explain_unsupported_mysql_auth_without_exposing_driver_details(self):
        settings = ConnectionSettings("127.0.0.1", "3306", "reader", "fixture-password", "test")
        job = ExportJob(settings, self.path / "test.xlsx", "sample", None, None, self.path / "outputs")
        cases = (
            (
                NotSupportedError("Authentication plugin 'fixture-plugin' is not supported"),
                "โปรแกรมรุ่นนี้ไม่รองรับวิธียืนยันตัวตนที่บัญชี MySQL ใช้",
            ),
            (
                NotSupportedError("Fixture TLS error"),
                "อ่านข้อมูลจาก HosXP ไม่สำเร็จ กรุณาตรวจสอบการเชื่อมต่อและสิทธิ์การอ่านฐานข้อมูล",
            ),
            (
                ProgrammingError("Fixture access denied", errno=1045),
                "เชื่อมต่อ MySQL ไม่สำเร็จ กรุณาตรวจสอบการตั้งค่าการเชื่อมต่อ",
            ),
        )
        for original, message in cases:
            with self.subTest(message=message), patch("modules.fetcher.Fetcher") as constructor:
                constructor.return_value.export_data.side_effect = DBAPIError(
                    "fixture query", {"password": "fixture-password"}, original
                )
                self.assertEqual(job.export(), ("error", message, 0))
                constructor.return_value.close.assert_called_once()

    def test_compact_settings_scrollbar_thumb_clears_the_resize_edge(self):
        self.window.resize(590, 430)
        self.window.tabs.setCurrentIndex(1)
        self.app.processEvents()
        view = self.window.tabs.currentWidget()
        bar = view.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0)

        option = QStyleOptionSlider()
        bar.initStyleOption(option)
        thumb = bar.style().subControlRect(
            QStyle.ComplexControl.CC_ScrollBar, option, QStyle.SubControl.SC_ScrollBarSlider, bar
        )
        self.assertEqual(thumb.width(), 12)
        right = bar.mapTo(view, thumb.topRight()).x()
        self.assertGreaterEqual(view.width() - right - 1, 8)

        bar.setValue(bar.maximum())
        template = self.window.template_controls
        bottom = template.mapTo(view.viewport(), QPoint(0, template.height())).y()
        self.assertLessEqual(bottom, view.viewport().height())

    def test_brand_credit_fits_to_the_right_of_both_top_tabs(self):
        tabs = self.window.tabs
        bar = tabs.tabBar()
        panel = tabs.cornerWidget(Qt.Corner.TopRightCorner)
        credits = panel.findChild(QLabel, "appCredits")
        logo = panel.findChild(QLabel, "quackHonkLogo")
        self.assertFalse(logo.pixmap().isNull())
        rendered_credit = QTextDocument()
        rendered_credit.setHtml(credits.text())
        self.assertEqual(
            rendered_credit.toPlainText().splitlines(),
            ["โดย Quack & Honk", "พัฒนาโดย นพ.สุทธิศักดิ์"],
        )

        for width in (590, 960):
            self.window.resize(width, 478)
            for page in (0, 1):
                with self.subTest(width=width, page=page):
                    tabs.setCurrentIndex(page)
                    self.app.processEvents()
                    self.assertTrue(panel.isVisible())
                    self.assertEqual(panel.geometry().right(), tabs.rect().right())
                    self.assertLess(bar.geometry().right(), panel.x())
                    self.assertGreaterEqual(credits.width(), credits.sizeHint().width())
                    self.assertGreaterEqual(panel.y(), bar.y())
                    self.assertLessEqual(panel.geometry().bottom(), bar.geometry().bottom())
                    credit_bottom = panel.y() + max(credits.geometry().bottom(), logo.geometry().bottom())
                    self.assertGreaterEqual(bar.geometry().bottom() - credit_bottom, 6)

    def test_top_pane_draws_one_short_centered_indicator(self):
        bar = self.window.tabs.tabBar()
        self.assertEqual(bar.height(), 48)
        for index in (0, 1):
            with self.subTest(selected_page=index):
                self.window.tabs.setCurrentIndex(index)
                rect = bar.tabRect(index)
                snapshot = bar.grab()
                ratio = snapshot.devicePixelRatio()
                image = snapshot.toImage()
                accent = bar.palette().color(QPalette.ColorRole.Highlight)
                y = round((rect.bottom() - 4.5) * ratio)
                xs = [x for x in range(image.width()) if image.pixelColor(x, y) == accent]
                self.assertAlmostEqual(len(xs) / ratio, 16, delta=2)
                self.assertAlmostEqual((xs[0] + xs[-1]) / (2 * ratio), rect.center().x(), delta=1.5)

    def test_healthinsight_check_blocks_stale_selection_and_installs_verified_file(self):
        selected = self.path / "test.xlsx"
        old = make_template()
        selected.write_bytes(old)
        latest = make_template(tuple(reversed(DICTIONARY)))
        page = self.window.export_page
        controls = self.window.template_controls
        for name, value in (("address", "127.0.0.1"), ("username", "reader"), ("database", "test")):
            getattr(self.window.connection_page, name).setText(value)
        page.complaint.setText("sample")

        with patch("app.download_template", return_value=(latest, read_template(latest))):
            controls.start_check()
            deadline = QDeadlineTimer(4000)
            while controls.is_checking() and not deadline.hasExpired():
                QTest.qWait(10)
        self.assertFalse(controls.is_checking())
        self.assertEqual(controls.notice.property("state"), "warning")
        self.assertEqual(selected.read_bytes(), old)
        self.assertEqual(controls.reference_path.read_bytes(), latest)
        page.start_export()
        self.assertFalse(page.is_running())
        self.assertEqual(page.status_title.property("state"), "warning")

        controls.install_latest()
        self.assertEqual(page.template.currentText(), TEMPLATE_NAME)
        self.assertEqual(controls.install_path.read_bytes(), latest)
        self.assertEqual(controls.validate_selection(controls.install_path), latest)
