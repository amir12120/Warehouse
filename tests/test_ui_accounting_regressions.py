"""رگرسیون‌های رابط کاربری که مستقیماً روی مانده/موجودی اثر می‌گذارند.

* «افزودن اعتبار به حساب مشتری» در صندوق باید پرداخت به مشتری باشد، نه دریافت.
* ویرایش خدمتِ تمام‌نسیه نباید مبلغ دریافتی صفر را به مبلغ کامل تبدیل کند.
* نمایش «موجودی پس از فروش» در دو سطر هم‌نام باید تجمعی باشد.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import tkinter
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _display_available() -> bool:
    try:
        root = tkinter.Tk()
        root.withdraw()
        root.destroy()
        return True
    except tkinter.TclError:
        return False


@unittest.skipUnless(_display_available(), "پنجرهٔ گرافیکی در دسترس نیست")
class AccountingUiRegressionTest(unittest.TestCase):
    def setUp(self):
        from amirhesab.ui.app import AmirApp

        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-ui-reg-"))
        self.old_data_dir = os.environ.get("AMIRHESAB_DATA_DIR")
        os.environ["AMIRHESAB_DATA_DIR"] = str(self.tmp / "data")
        self.app = AmirApp(db_path=self.tmp / "test.db", start_hidden=True)
        self.store = self.app.store
        self.fmt = self.app.fmt
        self.app.root.update()

    def tearDown(self):
        try:
            self.app.on_close()
        except Exception:
            pass
        if self.old_data_dir is None:
            os.environ.pop("AMIRHESAB_DATA_DIR", None)
        else:
            os.environ["AMIRHESAB_DATA_DIR"] = self.old_data_dir
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_paying_a_customer_is_recorded_as_pay_customer(self):
        from amirhesab.ui.tab_parties import PaymentDialog

        self.store.save_party("مشتری اعتبار", kind="customer")
        dialog = PaymentDialog(self.app.tabs["till"], self.store, self.fmt,
                               direction="out", party="مشتری اعتبار",
                               party_kind="customer")
        dialog.amount.set_value(5000)
        dialog.note_entry.insert(0, "اعتبار هدیه")
        dialog._save()
        self.assertTrue(dialog.result)
        self.assertEqual(dialog.result["source"], "pay_customer")
        # پرداخت به مشتری پول را از صندوق خارج و حساب او را بدهکار می‌کند.
        self.assertEqual(self.store.party_balance("مشتری اعتبار"), 5000)
        self.assertEqual(self.store.cash_balance(), -5000)

    def test_customer_payout_does_not_offer_purchase_invoices(self):
        """پرداخت به مشتری سند جداست و نباید فاکتور خرید هم‌نام را نشان دهد."""
        from amirhesab.ui.tab_parties import PaymentDialog

        pid = self.store.save_product("کالای هم‌نام")
        self.store.add_purchase(
            [{"product_id": int(pid), "qty": 1, "unit_price": 1000}],
            1405, 1, 10, party="طرف حساب دو نقش", paid=1000)
        dialog = PaymentDialog(self.app.tabs["till"], self.store, self.fmt,
                               direction="out", party="طرف حساب دو نقش",
                               party_kind="customer")
        self.assertEqual(tuple(dialog.invoice_combo["values"]), ("بدون فاکتور",))
        dialog.destroy()

    def test_selecting_an_invoice_keeps_a_partial_amount(self):
        """انتخاب فاکتور نباید مبلغ پرداخت جزئی را به ماندهٔ کامل عوض کند."""
        from amirhesab.ui.tab_parties import PaymentDialog

        pid = self.store.save_product("کالای تأمین‌کننده")
        self.store.add_purchase(
            [{"product_id": int(pid), "qty": 100, "unit_price": 76500}],
            1405, 8, 20, party="بذر افکن", paid=0)
        self.assertEqual(self.store.party_balance("بذر افکن"), -7650000)
        dialog = PaymentDialog(self.app.tabs["till"], self.store, self.fmt,
                               direction="out", party="بذر افکن")
        dialog.amount.set_value(2650000)
        # کاربر فاکتور بازِ تأمین‌کننده را از فهرست انتخاب می‌کند.
        dialog.invoice_combo.set(tuple(dialog.invoice_combo["values"])[1])
        dialog._invoice_changed()
        self.assertEqual(dialog.amount.get_value(0), 2650000)
        dialog._save()
        # پرداخت جزئی: حساب تأمین‌کننده نباید کامل تسویه شود.
        self.assertEqual(self.store.party_balance("بذر افکن"), -5000000)

    def test_editing_a_fully_credit_service_keeps_received_zero(self):
        result = self.store.add_cash_entry(
            "service", "تعمیر نسیه", 10000, 1405, 1, 20,
            party="مشتری نسیه", received=0)
        tab = self.app.tabs["cash"]
        tab._load_entry({"__entry_id": result["id"]})
        self.assertEqual(tab.amount.get_value(0), 10000)
        self.assertEqual(tab.received.get_value(0), 0)
        tab.clear_form()

    def test_stock_after_sale_is_cumulative_for_duplicate_lines(self):
        pid = self.store.save_product("کالای تکراری")
        self.store.add_adjustment(int(pid), new_qty=10, unit_cost=1000,
                                  note="موجودی تست")
        tab = self.app.tabs["sale"]
        tab.clear_all()
        tab.lines = [
            {"product_id": int(pid), "name": "کالای تکراری", "qty": 2,
             "unit_price": 2000, "cost": 1000, "latest_buy": 0,
             "allow_negative": False},
            {"product_id": int(pid), "name": "کالای تکراری", "qty": 3,
             "unit_price": 2000, "cost": 1000, "latest_buy": 0,
             "allow_negative": False},
        ]
        tab._render_lines()
        self.app.root.update()
        first = tab.tree._raw["0"]
        second = tab.tree._raw["1"]
        self.assertEqual(int(first["stock_raw"]), 8)
        self.assertEqual(int(second["stock_raw"]), 5)
        tab.clear_all()


if __name__ == "__main__":
    unittest.main()
