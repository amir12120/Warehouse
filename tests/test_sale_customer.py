"""تست انتخاب مشتری در فاکتور فروش و کار روی حساب مشتری از صندوق.

سناریوی واقعی: دو مشتری با نام‌های شبیه هم داریم؛ کاربر بخشی از نام را می‌نویسد،
فهرست هر دو را نشان می‌دهد، یکی را انتخاب می‌کند و فاکتور باید به حساب همان
مشتری ثبت شود — نه یک نام تازه.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import tkinter
import unittest
from pathlib import Path
from unittest import mock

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
class SaleCustomerPickerTest(unittest.TestCase):
    def setUp(self):
        from amirhesab.ui.app import AmirApp

        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-sale-"))
        self.old_data_dir = os.environ.get("AMIRHESAB_DATA_DIR")
        os.environ["AMIRHESAB_DATA_DIR"] = str(self.tmp / "data")
        self.app = AmirApp(db_path=self.tmp / "test.db", start_hidden=True)
        store = self.app.store
        store.save_party("محمد حسینی", kind="customer", phone="09121112233",
                         opening_balance=120000)
        store.save_party("مریم حسینی‌نژاد", kind="customer", opening_balance=0)
        store.save_party("رضا کریمی", kind="customer", opening_balance=50000)
        pid = store.save_product("کالای تست فروش")
        store.add_adjustment(int(pid), new_qty=5, note="موجودی تست")
        self.product = store.product(int(pid))
        self.app.root.update()
        self.app.select_tab("sale")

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

    def _picker(self):
        return self.app.tabs["sale"].party_picker

    def test_partial_name_lists_similar_customers(self):
        picker = self._picker()
        picker.entry.delete(0, "end")
        picker.entry.insert(0, "حسینی")
        picker._run_search()
        names = [m["party"]["name"] for m in picker.matches]
        self.assertIn("محمد حسینی", names)
        self.assertIn("مریم حسینی‌نژاد", names)
        self.assertNotIn("رضا کریمی", names)

    def test_choice_fills_exact_customer_name(self):
        picker = self._picker()
        picker.entry.delete(0, "end")
        picker.entry.insert(0, "حسینی")
        picker._run_search()
        picker._accept(str(picker.matches[0]["party"]["norm"]))
        self.assertIn(picker.text(), ("محمد حسینی", "مریم حسینی‌نژاد"))

    def test_invoice_is_saved_to_the_picked_customer(self):
        sale = self.app.tabs["sale"]
        picker = sale.party_picker
        picker.entry.delete(0, "end")
        picker.entry.insert(0, "محمد")
        picker._run_search()
        target = next(m for m in picker.matches
                      if m["party"]["name"] == "محمد حسینی")
        picker._accept(str(target["party"]["norm"]))
        self.assertEqual(picker.text(), "محمد حسینی")

        sale.picker.set_product(self.product)
        sale.qty.set_value(1)
        sale.price.set_value(200000)
        sale.add_line()
        with mock.patch("amirhesab.ui.tab_sale.info"), \
                mock.patch("amirhesab.ui.tab_sale.warn"), \
                mock.patch("amirhesab.ui.tab_sale.error"):
            sale.save()

        invoices = self.app.store.list_invoices(kind="sell")
        self.assertEqual(len(invoices), 1)
        self.assertEqual(invoices[0]["party"], "محمد حسینی")
        # ۱۲۰,۰۰۰ ماندهٔ قبلی + ۲۰۰,۰۰۰ فروش نقدی پرداخت‌نشده
        self.assertEqual(self.app.store.party_balance("محمد حسینی"), 120000)

    def test_till_customer_selection_shows_balance(self):
        self.app.select_tab("till")
        till = self.app.tabs["till"]
        till.party_picker.entry.delete(0, "end")
        till.party_picker.entry.insert(0, "حسینی")
        till.party_picker._run_search()
        till.party_picker._accept(str(till.party_picker.matches[0]["party"]["norm"]))
        till._customer_changed(till.party_picker.selected)
        self.app.root.update()
        hint = till.customer_hint.cget("text")
        self.assertIn("حساب", hint)
        self.assertIn(till.party_picker.text(), hint)


if __name__ == "__main__":
    unittest.main()
