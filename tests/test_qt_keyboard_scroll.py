# -*- coding: utf-8 -*-
"""بالا و پایین رفتن فهرست‌ها و صفحه‌ها با کلیدهای جهت‌نما."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import PySide6  # noqa: F401
    HAS_QT = True
except Exception:  # noqa: BLE001
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class KeyboardScrollTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def setUp(self):
        from PySide6.QtWidgets import QApplication

        from amirhesab.qt import app as qt_app_module

        self.qapp = QApplication.instance()
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-keys-"))
        self.app = qt_app_module.QtApp(
            db_path=self.tmp / "k.db", start_hidden=True,
            user={"username": "admin", "name": "مدیر", "role": "owner"})
        self.app.root.resize(900, 380)
        self.app.root.show()
        for index in range(60):
            self.app.store.save_product(
                f"کالای نمونهٔ {index}", brand="نمونه", category="نمونه",
                sell_price=1000 + index)
        self.qapp.processEvents()

    def tearDown(self):
        self.app.root.close()

    def test_inventory_list_takes_the_arrow_keys(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication, QTableWidget

        self.app.select_tab("inventory")
        QApplication.processEvents()
        page = self.app.tabs["inventory"]
        page.refresh()
        QApplication.processEvents()

        self.assertIsInstance(QApplication.focusWidget(), QTableWidget,
                              "بعد از باز شدن «کالاها» فوکوس باید روی فهرست باشد")
        tree = page.tree
        self.assertTrue(tree.hasFocus())
        self.assertGreater(tree.rowCount(), 10)

        for _ in range(15):
            QTest.keyClick(QApplication.focusWidget(), Qt.Key_Down)
        QApplication.processEvents()
        row_after_down = tree.currentRow()
        self.assertGreaterEqual(row_after_down, 14)
        self.assertGreater(tree.verticalScrollBar().value(), 0,
                           "با جهت‌نما فهرست باید اسکرول شود")

        for _ in range(10):
            QTest.keyClick(QApplication.focusWidget(), Qt.Key_Up)
        QApplication.processEvents()
        self.assertLess(tree.currentRow(), row_after_down)

    def test_page_scrolls_with_arrow_and_page_keys(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QApplication

        from amirhesab.qt.widgets import ScrollPage

        self.app.select_tab("inventory")
        QApplication.processEvents()
        scroll = self.app.tabs.container("inventory")
        self.assertIsInstance(scroll, ScrollPage)
        bar = scroll.verticalScrollBar()
        self.assertGreater(bar.maximum(), 0, "در پنجرهٔ کوچک صفحه باید اسکرول داشته باشد")

        scroll.setFocus()
        QApplication.processEvents()
        QTest.keyClick(scroll, Qt.Key_Down)
        QTest.keyClick(scroll, Qt.Key_Down)
        QApplication.processEvents()
        self.assertEqual(bar.value(), 2 * bar.singleStep())

        QTest.keyClick(scroll, Qt.Key_End)
        QApplication.processEvents()
        self.assertEqual(bar.value(), bar.maximum())
        QTest.keyClick(scroll, Qt.Key_Home)
        QApplication.processEvents()
        self.assertEqual(bar.value(), bar.minimum())


if __name__ == "__main__":
    unittest.main()
