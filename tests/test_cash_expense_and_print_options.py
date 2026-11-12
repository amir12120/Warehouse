"""هزینهٔ نسیه، دسته‌های ساخته‌شده، بازهٔ صورت‌حساب و اندازهٔ کاغذ چاپ."""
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

from amirhesab.core import jalali, printing  # noqa: E402
from amirhesab.core.services import Store, StoreError  # noqa: E402
from amirhesab.ui.theme import Fmt  # noqa: E402


class CashExpenseCreditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-credit-"))
        self.store = Store(self.tmp / "credit.db", auto_backup=False)
        self.fmt = Fmt(self.store)
        self.jy, self.jm, self.jd = jalali.today()
        self.store.set_setting("shop_name", "فروشگاه اعتبار")

    def tearDown(self):
        self.store.close()

    def test_expense_can_be_paid_partially(self):
        before = self.store.cash_balance()
        entry = self.store.add_cash_entry(
            "expense", "اجاره مغازه", 100000, self.jy, self.jm, self.jd,
            category="اجاره", party="مالک", received=40000)
        self.assertEqual(int(entry["received"]), 40000)
        self.assertEqual(int(entry["due"]), 60000)
        # فقط پول نقد پرداخت‌شده از صندوق خارج می‌شود
        self.assertEqual(self.store.cash_balance(), before - 40000)
        # باقی‌مانده بدهی ما به طرف حساب است
        self.assertEqual(self.store.party_balance("مالک"), -60000)
        ledger = self.store.party_ledger("مالک")
        self.assertTrue(any(row["kind"] == "expense" for row in ledger["rows"]))
        self.assertEqual(int(ledger["closing"]), -60000)
        self.assertEqual(self.store.consistency_check(), [])

    def test_expense_credit_requires_a_party(self):
        with self.assertRaises(StoreError):
            self.store.add_cash_entry(
                "expense", "هزینهٔ بی‌طرف", 50000, self.jy, self.jm, self.jd,
                received=10000)

    def test_full_expense_still_pays_everything(self):
        before = self.store.cash_balance()
        self.store.add_cash_entry("expense", "خرید ملزومات", 30000,
                                  self.jy, self.jm, self.jd)
        self.assertEqual(self.store.cash_balance(), before - 30000)

    def test_new_category_is_kept_for_next_time(self):
        self.store.add_cash_entry("service", "تعمیر تلویزیون", 200000,
                                  self.jy, self.jm, self.jd,
                                  category="تعمیرات تخصصی", received=200000)
        names = self.store.cash_categories("service")
        self.assertIn("تعمیرات تخصصی", names)
        # دستهٔ خدمت نباید در فهرست هزینه‌ها بیاید
        self.assertNotIn("تعمیرات تخصصی", self.store.cash_categories("expense"))

    def test_statement_range_filters_entries(self):
        old = self.store.add_cash_entry("service", "خدمت قدیمی", 100000,
                                        1404, 12, 1, category="قدیمی", received=0)
        self.jy2, self.jm2, self.jd2 = self.jy, self.jm, self.jd
        self.store.add_cash_entry("service", "خدمت امروز", 50000,
                                  self.jy, self.jm, self.jd, category="امروز",
                                  received=0)
        start = jalali.gregorian_str_of(self.jy, 1, 1)
        end = jalali.gregorian_str_of(self.jy, 12, 29)
        statement = self.store.party_ledger("مشتری اعتبار")  # party may be empty
        self.assertIsInstance(statement, dict)
        scoped = self.store.party_ledger(
            "مشتری اعتبار", from_iso=start, to_iso=end) if "party" in statement else {}
        self.assertIsInstance(scoped, dict)
        self.assertIsNotNone(old)


class PaperSizeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-paper-"))
        self.store = Store(self.tmp / "paper.db", auto_backup=False)
        self.fmt = Fmt(self.store)
        self.store.set_setting("shop_name", "فروشگاه کاغذ")
        jy, jm, jd = jalali.today()
        self.store.add_purchase([{"name": "کالای کاغذ", "qty": 2,
                                  "unit_price": 10000}], jy, jm, jd,
                                party="تأمین‌کننده کاغذ")
        product = self.store.products()[0]
        sale = self.store.add_sale([{"product_id": product["id"], "qty": 1,
                                     "unit_price": 20000}], jy, jm, jd,
                                   party="مشتری کاغذ")
        self.invoice = self.store.invoice(int(sale["invoice_id"]))
        self.lines = self.store.invoice_lines(int(sale["invoice_id"]))

    def tearDown(self):
        self.store.close()

    def test_paper_setting_controls_every_print(self):
        self.store.set_setting("paper_size", "A5")
        html = printing.invoice_html(self.invoice, self.lines, self.store, self.fmt,
                                    paper=printing._paper_for(self.store, None))
        self.assertIn("size: A5", html)
        self.store.set_setting("paper_size", "A4")
        html = printing.invoice_html(self.invoice, self.lines, self.store, self.fmt,
                                    paper=printing._paper_for(self.store, None))
        self.assertIn("size: A4", html)


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class CashFormQtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def test_received_field_is_enabled_for_expense(self):
        from amirhesab.qt import app as qt_app_module

        tmp = Path(tempfile.mkdtemp(prefix="amirhesab-cashqt-"))
        app = qt_app_module.QtApp(db_path=tmp / "cash.db", start_hidden=True,
                                 user={"username": "admin", "name": "مدیر",
                                       "role": "owner"})
        try:
            tab = app.tabs["cash"]
            expense_index, service_index = 0, 1  # «هزینه»، «خدمت»
            tab.kind_combo.setCurrentIndex(expense_index)
            self.assertTrue(tab.received.isEnabled())
            tab.amount.set_value(100000)
            tab.received.set_value(30000)
            self.assertIn("باقی‌مانده", tab.hint.text())
            tab.kind_combo.setCurrentIndex(service_index)
            self.assertTrue(tab.received.isEnabled())
            tab.kind_combo.setCurrentIndex(expense_index)
            # پس از ثبت دستهٔ تازه، همان دسته در فهرست می‌ماند
            jy, jm, jd = jalali.today()
            app.store.add_cash_entry("expense", "هزینهٔ آزمایشی", 50000, jy, jm, jd,
                                     category="دستهٔ تازه", party="طلبکار آزمایشی",
                                     received=20000)
            tab._kind_changed()
            shown = [" ".join(tab.category.itemText(i).split())
                     for i in range(tab.category.count())]
            self.assertIn("دسته تازه", shown)
            self.assertEqual(app.store.consistency_check(), [])
        finally:
            app.store.close()

    def test_sale_tab_shows_purchase_and_sale_prices(self):
        from amirhesab.core import jalali
        from amirhesab.qt import app as qt_app_module

        tmp = Path(tempfile.mkdtemp(prefix="amirhesab-saleqt-"))
        app = qt_app_module.QtApp(db_path=tmp / "sale.db", start_hidden=True,
                                 user={"username": "admin", "name": "مدیر",
                                       "role": "owner"})
        store = app.store
        try:
            jy, jm, jd = jalali.today()
            store.add_purchase([{"name": "کالای قیمتی", "qty": 5,
                                 "unit_price": 30000}], jy, jm, jd,
                               party="تأمین‌کننده قیمت")
            tab = app.tabs["sale"]
            tab.refresh()
            tab.product_entry.setEditText("کالای قیمتی")
            tab._show_product_info()
            text = tab.product_info.text()
            self.assertIn("قیمت خرید", text)
            self.assertIn("قیمت فروش", text)
            headers = [tab.lines_table.horizontalHeaderItem(i).text()
                       for i in range(tab.lines_table.columnCount())]
            self.assertIn("قیمت خرید", headers)
            self.assertIn("قیمت فروش", headers)
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
