# -*- coding: utf-8 -*-
"""جزئیات فاکتور (جمع تعداد/ارزش + جست‌وجو) و جست‌وجوی کالا از وسطِ نام.

سه نیاز کاربر اینجا تثبیت می‌شود:

* پنجرهٔ جزئیات فاکتور جمع تعداد و جمع ارزش اقلام را می‌نویسد و پنل جست‌وجو
  همان جمع‌ها را برای اقلام هم‌خوان نشان می‌دهد («کابل» ← فقط کابل‌ها).
* در فاکتور فروش و خرید، نوشتن بخشی از نام (از وسط نام) کالا را پیدا می‌کند.
* جمع تعداد و ارزش فهرست انبار هم با جست‌وجو به‌روز می‌شود.
"""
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

from amirhesab.core import jalali  # noqa: E402


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class InvoiceDetailAndSearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ["AMIRHESAB_SKIP_UPDATE_CHECK"] = "1"
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def setUp(self):
        from PySide6.QtWidgets import QMessageBox

        from amirhesab.qt import app as qt_app_module

        self.warnings = []
        self._warn = QMessageBox.warning
        QMessageBox.warning = staticmethod(
            lambda parent, title, text, *a, **k: self.warnings.append((title, text)))
        self._info = QMessageBox.information
        QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)

        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-details-"))
        self.app = qt_app_module.QtApp(
            db_path=self.tmp / "details.db", start_hidden=True,
            user={"username": "admin", "name": "مدیر", "role": "owner"})
        self.store = self.app.store
        self.fmt = self.app.fmt
        self.jy, self.jm, self.jd = jalali.today()
        self.store.add_purchase([
            {"name": "کابل شارژ تایپ سی", "brand": "انکر", "category": "کابل",
             "qty": 10, "unit_price": 50000},
            {"name": "شارژر ۲۰ وات", "brand": "انکر", "category": "شارژر",
             "qty": 5, "unit_price": 200000},
        ], self.jy, self.jm, self.jd, party="تأمین‌کنندهٔ تست")
        self.kabel = self.store.find_product("کابل شارژ تایپ سی")
        self.charger = self.store.find_product("شارژر ۲۰ وات")
        saved = self.store.add_sale([
            {"product_id": int(self.kabel["id"]), "qty": 3, "unit_price": 90000},
            {"product_id": int(self.charger["id"]), "qty": 2, "unit_price": 260000},
        ], self.jy, self.jm, self.jd, party="مشتری تست")
        self.invoice_id = int(saved["invoice_id"] if isinstance(saved, dict) else saved)

    def tearDown(self):
        from PySide6.QtWidgets import QMessageBox

        QMessageBox.warning = self._warn
        QMessageBox.information = self._info
        self.app.store.close()

    # ------------------------------------------------------------------ کمکی
    def _detail(self):
        from amirhesab.qt.dialogs import InvoiceDetailDialog

        dialog = InvoiceDetailDialog(None, self.store, self.fmt, self.invoice_id)
        self.addCleanup(dialog.deleteLater)
        return dialog

    # ------------------------------------------------ ۱) جزئیات فاکتور
    def test_detail_shows_total_quantity_and_value(self):
        dialog = self._detail()
        text = dialog.total_label.text()
        self.assertIn("جمع تعداد", text)
        self.assertIn(self.fmt.qty(5), text)          # ۳ کابل + ۲ شارژر
        self.assertIn("جمع ارزش", text)
        self.assertIn(self.fmt.money_t(3 * 90000 + 2 * 260000), text)

    def test_search_panel_filters_quantity_and_value_of_matching_items(self):
        dialog = self._detail()
        self.assertEqual(dialog.tree.rowCount(), 2)
        dialog.search.setText("کابل")
        filtered = dialog.filter_label.text()
        self.assertIn(self.fmt.qty(3), filtered)          # فقط تعداد کابل‌ها
        self.assertIn("یافت\u200cشده", filtered)
        self.assertIn(self.fmt.money_t(3 * 90000), filtered)
        self.assertEqual(dialog.tree.rowCount(), 1)
        # جمع کل فاکتور با جست‌وجو عوض نمی‌شود
        self.assertIn(self.fmt.qty(5), dialog.total_label.text())

    def test_search_without_match_says_so(self):
        dialog = self._detail()
        dialog.search.setText("یخچال")
        self.assertEqual(dialog.tree.rowCount(), 0)
        self.assertIn("نیست", dialog.filter_label.text())

    # ------------------------------------------------ ۲) جست‌وجوی کالا
    def test_product_picker_matches_middle_of_name(self):
        from amirhesab.qt.widgets import ProductPicker

        picker = ProductPicker(None, store=self.store)
        self.addCleanup(picker.deleteLater)
        picker.set_name("کابل")
        completer = picker.completer()
        self.assertIsNotNone(completer)
        completer.setCompletionPrefix("کابل")
        self.assertGreaterEqual(completer.completionCount(), 1)

    def test_resolve_finds_unique_partial_and_reports_ambiguity(self):
        from amirhesab.qt.widgets import ProductPicker

        picker = ProductPicker(None, store=self.store)
        self.addCleanup(picker.deleteLater)
        picker.set_name("تایپ سی")                    # از وسط نام
        product, matches = picker.resolve()
        self.assertEqual(matches, 1)
        self.assertEqual(product["name"], "کابل شارژ تایپ سی")

        picker.set_name("انکر")                       # برند هر دو کالا
        product, matches = picker.resolve()
        self.assertIsNone(product)
        self.assertEqual(matches, 2)

    def test_sale_tab_adds_line_with_partial_name(self):
        sale = self.app.tabs["sale"]
        sale.product_entry.set_name("تایپ سی")
        sale.qty.set_value(2)
        sale.add_line()
        self.assertEqual(self.warnings, [], "نباید پیام خطا بدهد")
        self.assertEqual(len(sale.lines), 1)
        self.assertEqual(sale.lines[0]["product_name"], "کابل شارژ تایپ سی")

    def test_sale_tab_asks_to_pick_when_name_is_ambiguous(self):
        sale = self.app.tabs["sale"]
        sale.product_entry.set_name("انکر")
        sale.qty.set_value(1)
        sale.add_line()
        self.assertEqual(len(sale.lines), 0)
        self.assertTrue(self.warnings)
        self.assertIn("چند کالا", self.warnings[0][0])

    # ------------------------------------------------ ۵) فاصلهٔ برچسب‌ها
    def test_invoice_form_labels_use_spaced_field_label(self):
        from PySide6.QtWidgets import QHBoxLayout, QLabel

        from amirhesab.qt.style import qss

        self.assertIn("QLabel#fieldLabel", qss())
        self.assertIn("padding", qss())

        sale = self.app.tabs["sale"]
        labels = [lab.text() for lab in sale.findChildren(QLabel)
                  if lab.objectName() == "fieldLabel"]
        for text in ("کالا:", "تعداد:", "قیمت فروش:", "تاریخ:", "مشتری:"):
            self.assertIn(text, labels)

        purchase = self.app.tabs["purchase"]
        labels = [lab.text() for lab in purchase.findChildren(QLabel)
                  if lab.objectName() == "fieldLabel"]
        for text in ("کالا:", "تعداد:", "قیمت خرید:", "دسته/نوع:"):
            self.assertIn(text, labels)

        # فاصلهٔ افقی ردیف ورودی فاکتور فروش نباید صفر باشد
        for layout in sale.findChildren(QHBoxLayout):
            if layout.indexOf(sale.product_entry) >= 0 and layout.indexOf(sale.qty) >= 0:
                self.assertGreaterEqual(layout.spacing(), 8)
                break
        else:  # pragma: no cover - ساختار ویجت‌ها عوض شده است
            self.fail("ردیف ورودی فاکتور فروش پیدا نشد")

    # ------------------------------------------------ ۶) جمع فهرست انبار
    def test_inventory_summary_follows_the_search(self):
        inventory = self.app.tabs["inventory"]
        inventory.refresh()
        self.assertIn("کل انبار", inventory.summary.text())

        inventory.search_entry.setText("کابل")
        inventory.refresh()
        text = inventory.summary.text()
        self.assertIn("کابل", text)
        self.assertIn("تعداد کالا", text)
        # موجودی کابل‌ها بعد از فروش ۳ عدد = ۷
        kabel = self.store.find_product("کابل شارژ تایپ سی")
        stock = int(kabel["stock"])
        self.assertIn(self.fmt.qty(stock), text)
        self.assertIn(self.fmt.money_t(stock * int(kabel["avg_cost"])), text)


if __name__ == "__main__":
    unittest.main()
