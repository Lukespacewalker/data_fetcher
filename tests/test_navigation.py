import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QBoxLayout, QTabWidget

from app import MainWindow
from modules.appearance import apply_appearance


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
