"""تست برگشت از فروش/خرید، چک، گزارش روزانه، پشتیبان تاریخ‌دار و نمایش موبایلی."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core import db as db_module, jalali, printing, sounds  # noqa: E402
from amirhesab.core.lanserver import LanServer, make_token  # noqa: E402
from amirhesab.core.services import Store, StoreError  # noqa: E402
from amirhesab.ui.theme import Fmt  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-new-"))
        self.store = Store(self.tmp / "test.db", auto_backup=False)

    def tearDown(self):
        self.store.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_stock(self, qty=10, price=100):
        pid = self.store.save_product("کالای تست", sell_price=150)
        self.store.add_purchase([{"product_id": pid, "qty": qty,
                                  "unit_price": price}], 1405, 8, 1,
                                party="تأمین‌کننده تست", paid=0)
        return pid


class TestReturns(Base):
    def test_schema_has_returns_and_cheques(self):
        self.assertEqual(self.store.db.schema_version, db_module.SCHEMA_VERSION)
        tables = {r[0] for r in self.store.db.query(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertIn("returns", tables)
        self.assertIn("return_lines", tables)
        self.assertIn("cheques", tables)

    def test_sell_return_restores_stock_and_customer_credit(self):
        pid = self.make_stock()
        self.store.add_sale([{"product_id": pid, "qty": 3, "unit_price": 150}],
                            1405, 8, 2, party="مشتری تست", paid=0)
        before = int(self.store.month_totals(1405, 8)["profit"])
        result = self.store.add_return(
            "sell_return", [{"product_id": pid, "qty": 1, "unit_price": 150}],
            1405, 8, 3, party="مشتری تست", refund=50)
        self.assertEqual(result["total"], 150)
        self.assertEqual(result["profit"], -50)
        self.assertEqual(self.store.product(pid)["stock"], 8)
        # ۴۵۰ فروش − ۱۵۰ برگشت + ۵۰ پول نقدِ پس‌داده = ۳۵۰ بدهی مشتری
        self.assertEqual(self.store.party_balance("مشتری تست"), 350)
        self.assertEqual(int(self.store.month_totals(1405, 8)["profit"]), before - 50)
        self.assertEqual(int(self.store.month_totals(1405, 8)["return_total"]), 150)
        ledger = self.store.party_ledger("مشتری تست")
        kinds = [row["kind"] for row in ledger["rows"]]
        self.assertIn("return", kinds)
        self.assertEqual(ledger["closing"], 350)
        self.assertEqual(sum(1 for row in ledger["rows"] if row["kind"] == "payment"), 1)

    def test_buy_return_removes_stock_and_supplier_credit(self):
        pid = self.make_stock(qty=10, price=100)
        result = self.store.add_return(
            "buy_return", [{"product_id": pid, "qty": 4, "unit_price": 100}],
            1405, 8, 3, party="تأمین‌کننده تست", refund=100)
        self.assertEqual(result["total"], 400)
        self.assertEqual(self.store.product(pid)["stock"], 6)
        # خرید نسیه ۱۰۰۰ بدهی، برگشت ۴۰۰ کم می‌کند و ۱۰۰ پول دریافتی هم
        # بدهی را بیشتر می‌کند: ۸۰۰−۱۰۰ = ۷۰۰ بدهی به تأمین‌کننده
        self.assertEqual(self.store.party_balance("تأمین‌کننده تست"), -700)
        self.assertEqual(self.store.cash_balance(), 100)

    def test_buy_return_needs_stock(self):
        pid = self.make_stock(qty=2)
        with self.assertRaises(Exception):
            self.store.add_return(
                "buy_return", [{"product_id": pid, "qty": 5, "unit_price": 100}],
                1405, 8, 3, party="تأمین‌کننده تست")

    def test_delete_return_reverses_everything(self):
        pid = self.make_stock()
        self.store.add_sale([{"product_id": pid, "qty": 2, "unit_price": 150}],
                            1405, 8, 2, party="مشتری تست", paid=0)
        result = self.store.add_return(
            "sell_return", [{"product_id": pid, "qty": 1, "unit_price": 150}],
            1405, 8, 3, party="مشتری تست", refund=30)
        balance_after = self.store.party_balance("مشتری تست")
        self.store.delete_return(result["return_id"])
        self.assertEqual(self.store.product(pid)["stock"], 8)
        self.assertEqual(self.store.party_balance("مشتری تست"), balance_after + 120)
        self.assertEqual(self.store.list_returns(), [])
        self.assertEqual(self.store.consistency_check(), [])

    def test_return_number_is_unique_and_sequential(self):
        pid = self.make_stock()
        first = self.store.add_return(
            "sell_return", [{"product_id": pid, "qty": 1, "unit_price": 150}],
            1405, 8, 3, party="مشتری تست")
        second = self.store.add_return(
            "sell_return", [{"product_id": pid, "qty": 1, "unit_price": 150}],
            1405, 8, 4, party="مشتری تست")
        self.assertNotEqual(first["return_no"], second["return_no"])
        self.assertIn("1405", second["return_no"])


class TestCheques(Base):
    def test_cheque_lifecycle_affects_cash_only_when_cleared(self):
        pid = self.make_stock()
        self.store.add_sale([{"product_id": pid, "qty": 2, "unit_price": 150}],
                            1405, 8, 2, party="مشتری چک", paid=0)
        cheque = self.store.add_cheque("in", 200, 1405, 8, 20, party="مشتری چک",
                                       bank="ملت", serial="1234")
        self.assertEqual(cheque["status"], "open")
        self.assertEqual(self.store.cash_balance(), 0)
        self.assertEqual(self.store.party_balance("مشتری چک"), 300)
        self.store.set_cheque_status(cheque["id"], "cleared")
        self.assertEqual(self.store.cash_balance(), 200)
        self.assertEqual(self.store.party_balance("مشتری چک"), 100)
        self.store.set_cheque_status(cheque["id"], "open")
        self.assertEqual(self.store.cash_balance(), 0)
        self.assertEqual(self.store.party_balance("مشتری چک"), 300)
        self.store.delete_cheque(cheque["id"])
        self.assertEqual(self.store.list_cheques(), [])

    def test_cheque_reminder_and_edit(self):
        cheque = self.store.add_cheque("out", 500, 1405, 8, 9, party="تأمین‌کننده",
                                       bank="صادرات", serial="55")
        rows = self.store.cheque_reminders(days=3650)
        self.assertEqual(len(rows), 1)
        self.store.update_cheque(cheque["id"], "out", 700, 1405, 8, 10,
                                 party="تأمین‌کننده", bank="صادرات", serial="55")
        self.assertEqual(int(self.store.cheque(cheque["id"])["amount"]), 700)
        self.store.set_cheque_status(cheque["id"], "cleared")
        with self.assertRaises(StoreError):
            self.store.update_cheque(cheque["id"], "out", 800, 1405, 8, 10,
                                     party="تأمین‌کننده")


class TestReportsAndBackup(Base):
    def test_daily_and_weekly_series_include_returns_and_expenses(self):
        pid = self.make_stock()
        jy, jm, jd = jalali.today()
        self.store.add_sale([{"product_id": pid, "qty": 2, "unit_price": 150}],
                            jy, jm, jd, party="مشتری", paid=150)
        self.store.add_cash_entry("expense", "اجاره", 40, jy, jm, jd)
        self.store.add_return("sell_return",
                              [{"product_id": pid, "qty": 1, "unit_price": 150}],
                              jy, jm, jd, party="مشتری")
        days = self.store.daily_profit_series(3)
        day = days[-1]
        self.assertEqual(day["sell_total"], 300)
        self.assertEqual(day["return_total"], 150)
        self.assertEqual(day["expense"], 40)
        self.assertEqual(day["net_profit"], 100 + (-50) - 40)
        weeks = self.store.weekly_profit_series(1)
        self.assertEqual(len(weeks), 1)
        self.assertEqual(weeks[0]["net_profit"], 10)

    def test_backup_on_close_uses_jalali_date_and_24h_time(self):
        self.make_stock()
        folder = self.tmp / "backup-target"
        self.store.set_setting("backup_dir", str(folder))
        self.store.set_setting("backup_on_close", "1")
        target = self.store.backup_on_close()
        self.assertIsNotNone(target)
        self.assertTrue(target.exists())
        self.assertEqual(target.parent, folder)
        self.assertRegex(target.name,
                         r"^AmirHesab-backup-1\d{3}-\d{2}-\d{2}-\d{2}-\d{2}\.db$")
        # خاموش‌بودن تنظیم مانع پشتیبان دستی نمی‌شود
        self.store.set_setting("backup_on_close", "0")
        self.assertIsNone(self.store.backup_on_close())
        manual = self.store.backup_on_close(force=True)
        self.assertIsNotNone(manual)
        self.assertTrue(manual.exists())

    def test_service_received_less_than_amount_goes_to_account(self):
        result = self.store.add_cash_entry(
            "service", "تعمیر نمایشگر", 350000, 1405, 8, 9,
            party="مشتری خدمات", received=150000)
        self.assertEqual(result["due"], 200000)
        self.assertEqual(self.store.party_balance("مشتری خدمات"), 200000)
        ledger = self.store.party_ledger("مشتری خدمات")
        self.assertEqual(ledger["closing"], 200000)
        self.assertEqual(ledger["service_total"], 350000)
        self.assertEqual(ledger["receipt_total"], 150000)


class TestLanAndPrinting(Base):
    def test_lan_server_requires_token_and_returns_sales(self):
        pid = self.make_stock()
        self.store.add_sale([{"product_id": pid, "qty": 1, "unit_price": 150}],
                            1405, 8, 2, party="مشتری موبایل", paid=150)
        token = make_token()
        server = LanServer(self.store.db_path(), token, 0)
        self.assertTrue(server.start(), server.error)
        try:
            base = f"http://127.0.0.1:{server.port}"
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(base + "/api/summary", timeout=5)
            self.assertEqual(ctx.exception.code, 403)
            with urllib.request.urlopen(base + "/api/summary?t=" + token,
                                        timeout=10) as response:
                payload = json.loads(response.read().decode("utf-8"))
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["shop"], self.store.shop_name())
            with urllib.request.urlopen(base + "/api/sales?days=7&t=" + token,
                                        timeout=10) as response:
                sales = json.loads(response.read().decode("utf-8"))
            self.assertEqual(sales["invoices"][0]["total"], 150)
            with urllib.request.urlopen(base + "/?t=" + token,
                                        timeout=10) as response:
                page = response.read().decode("utf-8")
            self.assertIn("فروش امروز", page)
            self.assertNotIn("__TOKEN__", page)
        finally:
            server.stop()

    def test_thermal_html_and_send_links(self):
        pid = self.make_stock()
        invoice = self.store.add_sale(
            [{"product_id": pid, "qty": 1, "unit_price": 150}], 1405, 8, 2,
            party="مشتری واتساپ", paid=100)
        party = self.store.party_by_name("مشتری واتساپ")
        self.store.save_party("مشتری واتساپ", kind="customer",
                              phone="09123456789", party_id=party["id"])
        doc = self.store.invoice(invoice["invoice_id"])
        lines = self.store.invoice_lines(invoice["invoice_id"])
        fmt = Fmt(self.store)
        thermal = printing.thermal_invoice_html(doc, lines, self.store, fmt)
        self.assertIn("80mm", thermal)
        link = printing.whatsapp_link(doc, lines, self.store, fmt)
        self.assertIn("wa.me/989123456789", link)
        self.assertIn("%D9%81", link)          # متن فارسی URL-encode شده
        message = printing.invoice_message(doc, lines, self.store, fmt)
        self.assertIn("مشتری واتساپ", message)
        self.assertIn("مانده", message)

    def test_sounds_files_are_generated(self):
        previous = os.environ.get("AMIRHESAB_DATA_DIR")
        os.environ["AMIRHESAB_DATA_DIR"] = str(self.tmp / "sound-data")
        try:
            startup, shutdown = sounds.ensure_files()
            self.assertTrue(startup.exists() and startup.stat().st_size > 1000)
            self.assertTrue(shutdown.exists() and shutdown.stat().st_size > 1000)
            self.assertTrue(re.match(r"^RIFF",
                                     startup.read_bytes()[:4].decode("latin-1")))
        finally:
            if previous is None:
                os.environ.pop("AMIRHESAB_DATA_DIR", None)
            else:
                os.environ["AMIRHESAB_DATA_DIR"] = previous


if __name__ == "__main__":
    unittest.main()
