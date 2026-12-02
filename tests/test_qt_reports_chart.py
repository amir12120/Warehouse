"""تب گزارش‌های Qt: ناوبری سال/ماه/بازهٔ دلخواه، نمودار و چاپ."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import PySide6  # noqa: F401
    HAS_QT = True
except Exception:  # pragma: no cover - محیط بدون Qt
    HAS_QT = False


class FakeApp:
    """حداقل‌چیزهایی که تب گزارش‌ها از پنجرهٔ اصلی می‌خواهد."""

    def __init__(self, store):
        from amirhesab.ui.theme import Fmt

        self.store = store
        self.fmt = Fmt(store)
        self.status = ""

    def select_tab(self, key):
        self.last_tab = key

    def set_status(self, text):
        self.status = str(text)


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class ReportsTabTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app

        try:
            cls.app = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001 - لینوکس بدون کتابخانه‌های Qt
            raise unittest.SkipTest(f"ساخت QApplication در این محیط ممکن نیست: {exc}")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-qt-reports-"))
        from amirhesab.core.services import Store

        self.store = Store(self.tmp / "r.db", auto_backup=False)
        self.store.save_product("کالای الف")
        pid = int(self.store.find_product("کالای الف")["id"])
        self.store.add_purchase([{"product_id": pid, "qty": 10, "unit_price": 1000}],
                                1405, 4, 1)
        self.store.add_sale([{"product_id": pid, "qty": 4, "unit_price": 2000}],
                            1405, 4, 10, party="مشتری")
        self.store.add_cash_entry("expense", "اجاره مغازه", 20000, 1405, 4, 15,
                                  category="اجاره مغازه")
        self.store.add_cash_entry("expense", "قبض برق", 5000, 1405, 4, 12, category="قبض")
        self.tab = None

    def tearDown(self):
        if self.tab is not None:
            self.tab.deleteLater()
        self.store.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _tab(self):
        from amirhesab.qt.tab_reports import ReportsTab

        self.tab = ReportsTab(None, FakeApp(self.store))
        return self.tab

    def test_builds_and_shows_period(self):
        tab = self._tab()
        self.assertTrue(tab.report)
        # ماه جاری داده ندارد؛ تب باید خودکار روی آخرین ماه دارای داده باز شود
        self.assertEqual((tab.year_value, tab.month_value), (1405, 4))
        self.assertEqual(tab.report["gross_profit"], 4000)
        self.assertIn("۴", tab.kpi["gross_profit"].text())
        categories = [tab.expense_tree.item(row, 0).text()
                      for row in range(tab.expense_tree.rowCount())]
        self.assertEqual(categories, ["اجاره مغازه", "قبض"])

    def test_month_selection_changes_period(self):
        tab = self._tab()
        tab.month_combo.setCurrentIndex(4)   # تیر
        self.assertEqual(tab.month_value, 4)
        self.assertEqual(tab.report["sell_total"], 8000)
        self.assertEqual(tab.report["expense_total"], 25000)

    def test_custom_range_from_entries(self):
        tab = self._tab()
        tab.from_entry.set(1405, 4, 1)
        tab.to_entry.set(1405, 4, 20)
        tab.apply_custom_range()
        self.assertEqual(tab.report["from_jdate"], "1405/04/01")
        self.assertEqual(tab.report["to_jdate"], "1405/04/20")
        self.assertIn("بازهٔ دلخواه", tab.hint.text())
        tab.clear_custom_range()
        self.assertIsNone(tab.custom_range)
        self.assertEqual(int(tab.year_value), 1405)

    def test_all_chart_modes_draw(self):
        tab = self._tab()
        mode_combo = tab.mode_combo
        self.assertTrue(tab.chart.has_data())
        for index in range(mode_combo.count()):
            mode_combo.setCurrentIndex(index)
            self.assertTrue(tab.chart.series, f"نمودار حالت {index} سری ندارد")
            self.assertTrue(tab.chart.values)
            pixmap = tab.chart.grab()
            self.assertFalse(pixmap.isNull())
        for index in range(tab.gran_combo.count()):
            tab.gran_combo.setCurrentIndex(index)
            self.assertTrue(tab.chart.labels or tab.report["months"] == [])

    def test_print_dialog_offers_summary_and_details(self):
        from PySide6.QtWidgets import QPushButton

        from amirhesab.qt.tab_reports import PrintReportDialog

        tab = self._tab()
        dialog = PrintReportDialog(tab, tab.report["label"])
        labels = [button.text() for button in dialog.findChildren(QPushButton)]
        self.assertTrue(any("خلاصه" in label for label in labels), labels)
        self.assertTrue(any("جزئیات" in label for label in labels), labels)
        dialog.close()

    def test_html_report_builds(self):
        from amirhesab.core import printing

        tab = self._tab()
        html = printing.report_html(tab.report, tab.fmt, self.store, detailed=True)
        self.assertIn("اجاره مغازه", html)


if __name__ == "__main__":
    unittest.main()
