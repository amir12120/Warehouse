"""رگرسیون‌های رابط Qt که مستقیماً روی مانده/صندوق اثر می‌گذارند.

* «پرداخت به مشتری» باید پرداخت باشد، نه دریافت.
* پرداخت به مشتری نباید فاکتورهای خرید هم‌نام را نشان دهد.
* انتخاب فاکتور نباید مبلغ پرداخت جزئی را به ماندهٔ کامل عوض کند.
* ویرایش خدمتِ تمام‌نسیه نباید دریافتی صفر را به مبلغ کامل تبدیل کند.
"""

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
except Exception:  # noqa: BLE001
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class AccountingUiRegressionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def setUp(self):
        from amirhesab.core.services import Store
        from amirhesab.ui.theme import Fmt

        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-ui-reg-"))
        self.store = Store(self.tmp / "test.db", auto_backup=False)
        self.fmt = Fmt(self.store)

    def tearDown(self):
        try:
            self.store.close()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_paying_a_customer_is_recorded_as_pay_customer(self):
        from amirhesab.qt.dialogs import PaymentDialog

        self.store.save_party("مشتری اعتبار", kind="customer")
        dialog = PaymentDialog(None, self.store, self.fmt, direction="out",
                               party="مشتری اعتبار", party_kind="customer")
        try:
            dialog.amount.set_value(5000)
            dialog.note_entry.setText("اعتبار هدیه")
            dialog._save()
            self.assertIsNotNone(dialog.result)
            self.assertEqual(dialog.result["source"], "pay_customer")
        finally:
            dialog.deleteLater()
        # پرداخت به مشتری پول را از صندوق خارج و حساب او را بدهکار می‌کند.
        self.assertEqual(self.store.party_balance("مشتری اعتبار"), 5000)
        self.assertEqual(self.store.cash_balance(), -5000)

    def test_customer_payout_does_not_offer_purchase_invoices(self):
        """پرداخت به مشتری سند جداست و نباید فاکتور خرید هم‌نام را نشان دهد."""
        from amirhesab.qt.dialogs import PaymentDialog

        pid = self.store.save_product("کالای هم‌نام")
        self.store.add_purchase(
            [{"product_id": int(pid), "qty": 1, "unit_price": 1000}],
            1405, 1, 10, party="طرف حساب دو نقش", paid=0)
        dialog = PaymentDialog(None, self.store, self.fmt, direction="out",
                               party="طرف حساب دو نقش", party_kind="customer")
        try:
            self.assertEqual(dialog.invoice_combo.count(), 1)
            self.assertEqual(dialog.invoice_combo.itemText(0), "بدون فاکتور")
        finally:
            dialog.deleteLater()

    def test_selecting_an_invoice_keeps_a_partial_amount(self):
        """انتخاب فاکتور نباید مبلغ پرداخت جزئی را به ماندهٔ کامل عوض کند."""
        from amirhesab.qt.dialogs import PaymentDialog

        pid = self.store.save_product("کالای تأمین‌کننده")
        self.store.add_purchase(
            [{"product_id": int(pid), "qty": 100, "unit_price": 76500}],
            1405, 8, 20, party="بذر افکن", paid=0)
        self.assertEqual(self.store.party_balance("بذر افکن"), -7650000)

        dialog = PaymentDialog(None, self.store, self.fmt, direction="out",
                               party="بذر افکن")
        try:
            dialog.amount.set_value(2650000)
            # کاربر فاکتور بازِ تأمین‌کننده را از فهرست انتخاب می‌کند.
            self.assertGreater(dialog.invoice_combo.count(), 1)
            dialog.invoice_combo.setCurrentIndex(1)
            self.assertEqual(dialog.amount.get_value(0), 2650000)
            dialog._save()
        finally:
            dialog.deleteLater()

        # پرداخت جزئی: حساب تأمین‌کننده نباید کامل تسویه شود.
        self.assertEqual(self.store.party_balance("بذر افکن"), -5000000)

    def test_editing_a_fully_credit_service_keeps_received_zero(self):
        from amirhesab.qt.dialogs import CashRowDialog

        result = self.store.add_cash_entry(
            "service", "تعمیر نسیه", 10000, 1405, 1, 20,
            party="مشتری نسیه", received=0)
        dialog = CashRowDialog(None, self.store, self.fmt, int(result["id"]))
        try:
            self.assertEqual(dialog.amount.get_value(0), 10000)
            self.assertEqual(dialog.received.get_value(0), 0)
        finally:
            dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
