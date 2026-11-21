"""انتخاب مشتری در فاکتور فروش Qt و نمایش ماندهٔ حساب او.

سناریوی واقعی: دو مشتری با نام‌های شبیه هم داریم؛ کاربر بخشی از نام را می‌نویسد،
فهرست هر دو را نشان می‌دهد، یکی را انتخاب می‌کند و فاکتور باید به حساب همان
مشتری ثبت شود — نه یک نام تازه.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import PySide6  # noqa: F401
    HAS_QT = True
except Exception:  # noqa: BLE001
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class SaleCustomerPickerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def setUp(self):
        from amirhesab.core import jalali
        from amirhesab.qt import app as qt_app_module

        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-sale-"))
        self.app = qt_app_module.QtApp(
            db_path=self.tmp / "test.db", start_hidden=True,
            user={"username": "admin", "name": "مدیر", "role": "owner"})
        store = self.app.store
        store.save_party("محمد حسینی", kind="customer", phone="09121112233",
                         opening_balance=120000)
        store.save_party("مریم حسینی‌نژاد", kind="customer", opening_balance=0)
        store.save_party("رضا کریمی", kind="customer", opening_balance=50000)
        jy, jm, jd = jalali.today()
        store.add_purchase([{"name": "کالای تست فروش", "qty": 5,
                             "unit_price": 100000}], jy, jm, jd,
                           party="تأمین‌کننده")
        self.sale = self.app.tabs["sale"]
        self.sale.refresh()

    def tearDown(self):
        try:
            self.app.on_close()
        except Exception:  # noqa: BLE001
            pass

    def _completion_names(self, prefix: str):
        completer = self.sale.party_entry.completer()
        completer.setCompletionPrefix(prefix)
        model = completer.completionModel()
        return [model.index(row, 0).data() for row in range(model.rowCount())]

    def test_partial_name_lists_similar_customers(self):
        names = self._completion_names("حسینی")
        self.assertIn("محمد حسینی", names)
        self.assertIn("مریم حسینی‌نژاد", names)
        self.assertNotIn("رضا کریمی", names)

    def test_choice_fills_exact_customer_name(self):
        self.sale.party_entry.set_name("مریم حسینی‌نژاد")
        self.assertEqual(self.sale.party_entry.text(), "مریم حسینی‌نژاد")

    def test_invoice_is_saved_to_the_picked_customer(self):
        self.sale.party_entry.set_name("محمد حسینی")
        self.sale.product_entry.setEditText("کالای تست فروش")
        self.sale.qty.set_value(1)
        self.sale.price.set_value(200000)
        self.sale.add_line()
        self.assertEqual(len(self.sale.lines), 1)

        with mock.patch("amirhesab.qt.tab_sale.info"), \
                mock.patch("amirhesab.qt.tab_sale.warn"), \
                mock.patch("amirhesab.qt.tab_sale.error"):
            self.sale.save()

        invoices = self.app.store.list_invoices(kind="sell")
        self.assertEqual(len(invoices), 1)
        self.assertEqual(invoices[0]["party"], "محمد حسینی")
        # ۱۲۰٬۰۰۰ ماندهٔ قبلی + ۲۰۰٬۰۰۰ فروشِ نسیه (دریافتی صفر)
        self.assertEqual(self.app.store.party_balance("محمد حسینی"), 320000)

    def test_payment_dialog_shows_the_customer_balance(self):
        from amirhesab.qt.dialogs import PaymentDialog

        dialog = PaymentDialog(None, self.app.store, self.app.fmt,
                               direction="in", party="محمد حسینی")
        try:
            hint = dialog.hint.text()
            self.assertIn("محمد حسینی", hint)
            self.assertIn("طلب داریم", hint)
        finally:
            dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
