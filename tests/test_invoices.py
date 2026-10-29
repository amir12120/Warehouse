"""تست فاکتورها: شمارهٔ خودکار، ویرایش، حذف، قیمت خرید جدید و رمز ورود.

سناریوی پایانی همان چیزی است که کاربر خواسته: چند کالا با فاکتور خرید وارد انبار
شود، بخشی از موجودی فروخته شود و بعد موجودی انبار و سود و «نتیجهٔ ویرایش/حذف»
با عدد بررسی شود.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core import jalali, security  # noqa: E402
from amirhesab.core.services import InsufficientStock, Store, StoreError  # noqa: E402


class InvoiceTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-invoice-"))
        self.store = Store(self.tmp / "test.db", auto_backup=False)

    def tearDown(self):
        self.store.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def buy(self, items, jy=1405, jm=1, jd=5, party="تأمین‌کننده", invoice_no=""):
        return self.store.add_purchase(items, jy, jm, jd, party=party,
                                       invoice_no=invoice_no)

    def sell(self, items, jy=1405, jm=1, jd=20, party="مشتری", allow_negative=False,
             invoice_no=""):
        return self.store.add_sale(items, jy, jm, jd, party=party,
                                   allow_negative=allow_negative, invoice_no=invoice_no)

    def pid_of(self, name: str) -> int:
        found = self.store.find_product(name)
        self.assertIsNotNone(found, f"کالا پیدا نشد: {name}")
        return int(found["id"])


# ---------------------------------------------------------------- شمارهٔ خودکار

class TestInvoiceNumbering(InvoiceTestBase):
    def test_numbers_are_automatic_and_unique_per_kind(self):
        first = self.buy([{"name": "کالای الف", "qty": 1, "unit_price": 100}])
        second = self.buy([{"name": "کالای ب", "qty": 1, "unit_price": 100}])
        sale = self.sell([{"product_id": self.pid_of("کالای الف"), "qty": 1,
                           "unit_price": 200}])
        expense = self.store.add_cash_entry("expense", "اجاره", 1000, 1405, 1, 3)
        service = self.store.add_cash_entry("service", "تعمیر", 2000, 1405, 1, 4)

        numbers = [first["invoice_no"], second["invoice_no"], sale["invoice_no"],
                   expense["invoice_no"], service["invoice_no"]]
        self.assertEqual(len(set(numbers)), len(numbers), "شمارهٔ تکراری صادر شد")
        self.assertTrue(first["invoice_no"].startswith("خرید-1405-"))
        self.assertTrue(sale["invoice_no"].startswith("فروش-1405-"))
        self.assertTrue(expense["invoice_no"].startswith("هزینه-1405-"))
        self.assertTrue(service["invoice_no"].startswith("خدمت-1405-"))
        self.assertEqual(first["invoice_no"].endswith("0001"), True)
        self.assertEqual(second["invoice_no"].endswith("0002"), True)

    def test_deleted_number_is_never_reused(self):
        first = self.buy([{"name": "کالای الف", "qty": 1, "unit_price": 100}])
        second = self.buy([{"name": "کالای ب", "qty": 1, "unit_price": 100}])
        self.store.delete_invoice(int(second["invoice_id"]))
        third = self.buy([{"name": "کالای ج", "qty": 1, "unit_price": 100}])
        self.assertNotEqual(third["invoice_no"], second["invoice_no"])
        self.assertEqual(third["invoice_no"], "خرید-1405-0003")
        self.assertEqual(first["invoice_no"], "خرید-1405-0001")

    def test_numbers_are_separate_per_year(self):
        a = self.buy([{"name": "کالای الف", "qty": 1, "unit_price": 100}], jy=1405)
        b = self.buy([{"name": "کالای ب", "qty": 1, "unit_price": 100}], jy=1406)
        self.assertIn("1405-0001", a["invoice_no"])
        self.assertIn("1406-0001", b["invoice_no"])

    def test_manual_number_is_kept(self):
        result = self.buy([{"name": "کالای الف", "qty": 1, "unit_price": 100}],
                          invoice_no="۱۲۳۴۵")
        self.assertEqual(result["invoice_no"], "12345")


# ---------------------------------------------------------------- ویرایش فاکتور

class TestInvoiceEditing(InvoiceTestBase):
    def test_edit_purchase_updates_stock_and_average(self):
        result = self.buy([{"name": "کلگی", "qty": 10, "unit_price": 1000}])
        pid = self.pid_of("کلگی")
        self.store.update_invoice(int(result["invoice_id"]),
                                  [{"product_id": pid, "qty": 20, "unit_price": 1200}],
                                  1405, 1, 6, party="اصلاح‌شده")
        product = self.store.product(pid)
        self.assertEqual(int(product["stock"]), 20)
        self.assertEqual(int(product["avg_cost"]), 1200)
        invoice = self.store.invoice(int(result["invoice_id"]))
        self.assertEqual(int(invoice["total"]), 24000)
        self.assertEqual(invoice["party"], "اصلاح‌شده")
        self.assertEqual(self.store.consistency_check(), [])

    def test_edit_sale_updates_stock_and_profit(self):
        purchase = self.buy([{"name": "کلگی", "qty": 10, "unit_price": 1000}])
        pid = self.pid_of("کلگی")
        sale = self.sell([{"product_id": pid, "qty": 3, "unit_price": 1500}])
        self.assertEqual(int(self.store.month_totals(1405, 1)["profit"]), 1500)

        self.store.update_invoice(int(sale["invoice_id"]),
                                  [{"product_id": pid, "qty": 5, "unit_price": 1600}],
                                  1405, 1, 21)
        product = self.store.product(pid)
        self.assertEqual(int(product["stock"]), 5)          # ۱۰ خرید − ۵ فروش
        self.assertEqual(int(self.store.month_totals(1405, 1)["profit"]), 3000)
        lines = self.store.invoice_lines(int(sale["invoice_id"]))
        self.assertEqual(len(lines), 1)
        self.assertEqual(int(lines[0]["qty"]), 5)
        self.assertEqual(int(lines[0]["profit"]), 3000)
        self.assertEqual(self.store.consistency_check(), [])
        self.assertEqual(int(purchase["total"]), 10000)

    def test_edit_sale_can_add_and_remove_lines(self):
        self.buy([{"name": "کلگی", "qty": 10, "unit_price": 1000},
                  {"name": "باتری", "qty": 10, "unit_price": 2000}])
        klg, bat = self.pid_of("کلگی"), self.pid_of("باتری")
        sale = self.sell([{"product_id": klg, "qty": 1, "unit_price": 1500}])
        self.store.update_invoice(
            int(sale["invoice_id"]),
            [{"product_id": klg, "qty": 2, "unit_price": 1500},
             {"product_id": bat, "qty": 3, "unit_price": 2500}],
            1405, 1, 22, note="سطر تازه اضافه شد")
        self.assertEqual(int(self.store.product(klg)["stock"]), 8)
        self.assertEqual(int(self.store.product(bat)["stock"]), 7)
        month = self.store.month_totals(1405, 1)
        self.assertEqual(int(month["profit"]), 1000 + 1500)   # (۵۰۰×۲) + (۵۰۰×۳)
        self.assertEqual(self.store.consistency_check(), [])

    def test_edit_sale_without_stock_is_rejected_atomically(self):
        self.buy([{"name": "کلگی", "qty": 5, "unit_price": 1000}])
        pid = self.pid_of("کلگی")
        sale = self.sell([{"product_id": pid, "qty": 2, "unit_price": 1500}])
        with self.assertRaises(InsufficientStock):
            self.store.update_invoice(int(sale["invoice_id"]),
                                      [{"product_id": pid, "qty": 50, "unit_price": 1500}],
                                      1405, 1, 23)
        # هیچ‌چیز نباید تغییر کرده باشد (تراکنش برگشت خورده است)
        self.assertEqual(int(self.store.product(pid)["stock"]), 3)
        lines = self.store.invoice_lines(int(sale["invoice_id"]))
        self.assertEqual(int(lines[0]["qty"]), 2)
        self.assertEqual(self.store.consistency_check(), [])

    def test_edit_keeps_invoice_number(self):
        result = self.buy([{"name": "کلگی", "qty": 1, "unit_price": 1000}])
        number = result["invoice_no"]
        self.store.update_invoice(int(result["invoice_id"]),
                                  [{"product_id": self.pid_of("کلگی"), "qty": 2,
                                    "unit_price": 1000}], 1405, 1, 7)
        invoice = self.store.invoice(int(result["invoice_id"]))
        self.assertEqual(invoice["invoice_no"], number)

    def test_edit_unknown_invoice_is_rejected(self):
        with self.assertRaises(StoreError):
            self.store.update_invoice(9999, [{"name": "چیزی", "qty": 1,
                                              "unit_price": 100}], 1405, 1, 1)

    def test_edit_keeps_separate_payments_and_their_documents(self):
        """ویرایش فاکتور نباید دریافت‌های بعدیِ صندوق را با تاریخ/سند تازه بازنویسی کند."""
        self.buy([{"name": "کالای اقساط", "qty": 10, "unit_price": 1000}])
        pid = self.pid_of("کالای اقساط")
        sale = self.store.add_sale(
            [{"product_id": pid, "qty": 2, "unit_price": 2000}],
            1405, 1, 20, party="مشتری اقساط", paid=500)
        first = self.store.add_payment(
            "in", 300, 1405, 1, 21, party="مشتری اقساط",
            invoice_id=int(sale["invoice_id"]), source="receive", note="قسط اول")
        second = self.store.add_payment(
            "in", 200, 1405, 1, 22, party="مشتری اقساط",
            invoice_id=int(sale["invoice_id"]), source="receive", note="قسط دوم")
        self.store.update_invoice(
            int(sale["invoice_id"]),
            [{"product_id": pid, "qty": 3, "unit_price": 2000}],
            1405, 2, 2, party="مشتری اقساط", paid=1200)
        invoice_id = int(sale["invoice_id"])
        self.assertEqual(self.store.invoice_paid(invoice_id), 1200)
        self.assertEqual(self.store.party_balance("مشتری اقساط"), 4800)
        mine = [p for p in self.store.list_payments()
                if int(p.get("invoice_id") or 0) == invoice_id]
        separate = [p for p in mine if p["source"] == "receive"]
        self.assertEqual(len(separate), 2)
        self.assertEqual({p["id"] for p in separate}, {first["id"], second["id"]})
        self.assertEqual({p["note"] for p in separate}, {"قسط اول", "قسط دوم"})
        self.assertEqual({p["jdate"] for p in separate}, {"1405/01/21", "1405/01/22"})
        # سهم پرداخت همراه فاکتور با جمع تازه هماهنگ می‌شود، نه اسناد بعدی.
        auto = [p for p in mine if p["source"] == "invoice"]
        self.assertEqual(len(auto), 1)
        self.assertEqual(int(auto[0]["amount"]), 700)
        self.assertEqual(self.store.consistency_check(), [])

    def test_delete_invoice_with_separate_payment_is_blocked(self):
        self.buy([{"name": "کالای حذف", "qty": 10, "unit_price": 1000}])
        pid = self.pid_of("کالای حذف")
        sale = self.store.add_sale(
            [{"product_id": pid, "qty": 2, "unit_price": 2000}],
            1405, 1, 20, party="مشتری حذف", paid=0)
        payment = self.store.add_payment(
            "in", 1000, 1405, 1, 21, party="مشتری حذف",
            invoice_id=int(sale["invoice_id"]), source="receive", note="دریافت جدا")
        with self.assertRaises(StoreError):
            self.store.delete_invoice(int(sale["invoice_id"]))
        # خود فاکتور و سند دریافتی باید دست‌نخورده بمانند
        self.assertIsNotNone(self.store.invoice(int(sale["invoice_id"])))
        self.assertIsNotNone(self.store.payment(int(payment["id"])))
        self.store.delete_payment(int(payment["id"]))
        self.store.delete_invoice(int(sale["invoice_id"]))
        self.assertIsNone(self.store.invoice(int(sale["invoice_id"])))

    def test_edit_cannot_lower_total_below_separate_payments(self):
        self.buy([{"name": "کالای کفایت", "qty": 10, "unit_price": 1000}])
        pid = self.pid_of("کالای کفایت")
        sale = self.store.add_sale(
            [{"product_id": pid, "qty": 2, "unit_price": 2000}],
            1405, 1, 20, party="مشتری کفایت", paid=0)
        invoice_id = int(sale["invoice_id"])
        self.store.add_payment(
            "in", 3000, 1405, 1, 21, party="مشتری کفایت",
            invoice_id=invoice_id, source="receive", note="دریافت بزرگ")
        with self.assertRaises(StoreError):
            self.store.update_invoice(
                invoice_id, [{"product_id": pid, "qty": 1, "unit_price": 2000}],
                1405, 1, 22, party="مشتری کفایت", paid=2000)
        # ویرایش ناموفق نباید فاکتور، موجودی یا اسناد را تغییر دهد.
        invoice = self.store.invoice(invoice_id)
        self.assertEqual(int(invoice["total"]), 4000)
        self.assertEqual(int(self.store.product(pid)["stock"]), 8)
        self.assertEqual(self.store.invoice_paid(invoice_id), 3000)
        self.assertEqual(self.store.consistency_check(), [])


# ---------------------------------------------------------------- حذف فاکتور

class TestInvoiceDeletion(InvoiceTestBase):
    def test_delete_sale_restores_stock_and_profit(self):
        self.buy([{"name": "کلگی", "qty": 10, "unit_price": 1000}])
        pid = self.pid_of("کلگی")
        sale = self.sell([{"product_id": pid, "qty": 4, "unit_price": 1500}])
        self.assertEqual(int(self.store.product(pid)["stock"]), 6)
        self.assertEqual(int(self.store.month_totals(1405, 1)["profit"]), 2000)

        self.store.delete_invoice(int(sale["invoice_id"]))
        self.assertEqual(int(self.store.product(pid)["stock"]), 10)
        self.assertEqual(int(self.store.month_totals(1405, 1)["profit"]), 0)
        self.assertEqual(self.store.invoice_lines(int(sale["invoice_id"])), [])
        self.assertEqual(self.store.consistency_check(), [])

    def test_delete_purchase_removes_stock(self):
        purchase = self.buy([{"name": "کلگی", "qty": 10, "unit_price": 1000}])
        pid = self.pid_of("کلگی")
        self.store.delete_invoice(int(purchase["invoice_id"]))
        self.assertEqual(int(self.store.product(pid)["stock"]), 0)
        self.assertEqual(int(self.store.month_totals(1405, 1)["buy_total"]), 0)
        self.assertEqual(self.store.consistency_check(), [])

    def test_delete_purchase_used_by_sale_keeps_stock_consistent(self):
        purchase = self.buy([{"name": "کلگی", "qty": 10, "unit_price": 1000}])
        pid = self.pid_of("کلگی")
        self.sell([{"product_id": pid, "qty": 4, "unit_price": 1500}])
        self.store.delete_invoice(int(purchase["invoice_id"]))
        # موجودی منفی می‌شود ولی محاسبات باید سازگار بمانند
        self.assertEqual(int(self.store.product(pid)["stock"]), -4)
        self.assertEqual(self.store.consistency_check(), [])


# ------------------------------------------------------- قیمت خرید و حذف کالا

class TestBuyPriceAndProductDeletion(InvoiceTestBase):
    def test_buy_price_info_reports_change(self):
        self.buy([{"name": "کلگی", "qty": 5, "unit_price": 1000}])
        pid = self.pid_of("کلگی")
        info = self.store.buy_price_info(pid)
        self.assertFalse(info["changed"])
        self.assertEqual(info["latest_price"], 1000)

        self.buy([{"product_id": pid, "qty": 5, "unit_price": 1400}])
        info = self.store.buy_price_info(pid)
        self.assertTrue(info["changed"])
        self.assertEqual(info["latest_price"], 1400)
        self.assertEqual(info["previous_price"], 1000)
        self.assertEqual(info["avg_cost"], 1200)          # میانگین وزنی
        self.assertTrue(info["differs_from_avg"])
        self.assertEqual([h["unit_price"] for h in info["history"]], [1400, 1000])

    def test_delete_product_without_history(self):
        pid = self.store.save_product("کالای بدون سابقه")
        result = self.store.delete_product(pid)
        self.assertEqual(result["name"], "کالای بدون سابقه")
        self.assertIsNone(self.store.product(pid))

    def test_delete_product_with_history_is_refused(self):
        self.buy([{"name": "کلگی", "qty": 5, "unit_price": 1000}])
        pid = self.pid_of("کلگی")
        with self.assertRaises(StoreError):
            self.store.delete_product(pid)
        self.assertIsNotNone(self.store.product(pid))

    def test_delete_product_after_deleting_its_only_invoice(self):
        purchase = self.buy([{"name": "کلگی", "qty": 5, "unit_price": 1000}])
        pid = self.pid_of("کلگی")
        self.store.delete_invoice(int(purchase["invoice_id"]))
        self.store.delete_product(pid)
        self.assertIsNone(self.store.product(pid))


# --------------------------------------------------------------- رمز ورود

class TestPin(InvoiceTestBase):
    def test_pin_lifecycle(self):
        self.assertFalse(self.store.has_pin())
        self.store.set_pin("۱۲۳۴")                 # ارقام فارسی هم پذیرفته می‌شود
        self.assertTrue(self.store.has_pin())
        self.assertTrue(self.store.verify_pin("1234"))
        self.assertFalse(self.store.verify_pin("9999"))
        self.assertFalse(self.store.verify_pin(""))

    def test_short_pin_is_rejected(self):
        with self.assertRaises(StoreError):
            self.store.set_pin("123")
        with self.assertRaises(StoreError):
            self.store.set_pin("abcd")
        self.assertFalse(self.store.has_pin())

    def test_change_and_clear_need_current_pin(self):
        self.store.set_pin("1234")
        with self.assertRaises(StoreError):
            self.store.set_pin("5678", current_pin="0000")
        self.store.set_pin("5678", current_pin="1234")
        self.assertTrue(self.store.verify_pin("5678"))
        self.assertFalse(self.store.verify_pin("1234"))
        with self.assertRaises(StoreError):
            self.store.clear_pin("1234")
        self.store.clear_pin("5678")
        self.assertFalse(self.store.has_pin())

    def test_pin_is_not_stored_in_plain_text(self):
        self.store.set_pin("4321")
        stored = self.store.db.meta_value(security.KEY_HASH, "")
        self.assertNotIn("4321", str(stored))
        self.assertEqual(len(str(stored)), 64)     # خروجی SHA-256
        self.assertTrue(security.is_valid_pin("4321"))


# ------------------------------------------------------ سناریوی کامل مغازه

class TestShopScenario(InvoiceTestBase):
    """سناریوی خواسته‌شده: خرید چند کالا، فروش بخشی، بررسی موجودی و سود."""

    def test_end_to_end_inventory_and_profit(self):
        # ۱) فاکتور خرید با چهار کالا (دو تا تازه، دو تا با خرید دوم)
        first = self.buy([
            {"name": "کلگی 25 وات ماکان", "brand": "ماکان", "category": "کلگی",
             "qty": 10, "unit_price": 47000},
            {"name": "شارژر تایپ سی انکر", "brand": "انکر", "category": "شارژر",
             "qty": 6, "unit_price": 175000},
            {"name": "باتری آیفون 12", "brand": "اپل", "category": "باتری",
             "qty": 4, "unit_price": 320000},
        ], jy=1405, jm=1, jd=3, party="پخش البرز")
        self.assertEqual(int(first["total"]), 10 * 47000 + 6 * 175000 + 4 * 320000)

        # کالاهای فاکتور خرید همان لحظه در انبار دیده می‌شوند
        inventory = {row["name"]: row for row in self.store.inventory_rows()}
        self.assertEqual(int(inventory["کلگی 25 وات ماکان"]["stock"]), 10)
        for name in ("کلگی 25 وات ماکان", "شارژر تایپ سی انکر", "باتری آیفون 12"):
            self.assertIn(name, inventory, "کالای ثبت‌شده با فاکتور خرید در انبار نیست")

        # و در جست‌وجوی فاکتور فروش پیدا می‌شوند
        self.assertTrue(self.store.search("کلگی"))
        self.assertTrue(self.store.search("25 وات"))
        self.assertTrue(self.store.search("شارژر"))

        # ۲) خرید دوم همان کلگی با قیمت جدید (باید در فروش هشدار داده شود)
        self.buy([{"product_id": self.pid_of("کلگی 25 وات ماکان"), "qty": 10,
                   "unit_price": 52000}], jy=1405, jm=1, jd=10, party="پخش البرز")
        klg = self.pid_of("کلگی 25 وات ماکان")
        product = self.store.product(klg)
        self.assertEqual(int(product["stock"]), 20)
        self.assertEqual(int(product["avg_cost"]), 49500)     # (۴۷۰۰۰+۵۲۰۰۰)÷۲
        self.assertTrue(self.store.buy_price_info(klg)["changed"])

        # ۳) فروش بخشی از موجودی
        sale = self.sell([
            {"product_id": klg, "qty": 6, "unit_price": 65000},
            {"product_id": self.pid_of("شارژر تایپ سی انکر"), "qty": 2,
             "unit_price": 240000},
        ], jy=1405, jm=1, jd=15, party="مشتری حضوری")
        expected_profit = (65000 - 49500) * 6 + (240000 - 175000) * 2
        self.assertEqual(int(sale["profit"]), expected_profit)
        self.assertEqual(int(self.store.product(klg)["stock"]), 14)
        self.assertEqual(int(self.store.product(self.pid_of("شارژر تایپ سی انکر"))["stock"]), 4)

        # ۴) خدمات و هزینه‌ها روی سود خالص ماه
        self.store.add_cash_entry("service", "تعمیر نمایشگر", 350000, 1405, 1, 16)
        self.store.add_cash_entry("expense", "اجاره مغازه", 5000000, 1405, 1, 1)
        month = self.store.month_totals(1405, 1)
        self.assertEqual(int(month["profit"]), expected_profit)
        self.assertEqual(int(month["net_profit"]), expected_profit + 350000 - 5000000)

        # ۵) ویرایش فاکتور فروش: تعداد ۶ → ۴ (موجودی و سود باید اصلاح شود)
        self.store.update_invoice(int(sale["invoice_id"]), [
            {"product_id": klg, "qty": 4, "unit_price": 65000},
            {"product_id": self.pid_of("شارژر تایپ سی انکر"), "qty": 2, "unit_price": 240000},
        ], 1405, 1, 15, party="مشتری حضوری")
        new_profit = (65000 - 49500) * 4 + (240000 - 175000) * 2
        self.assertEqual(int(self.store.month_totals(1405, 1)["profit"]), new_profit)
        self.assertEqual(int(self.store.product(klg)["stock"]), 16)
        self.assertEqual(self.store.consistency_check(), [])

        # ۶) حذف فاکتور فروش: موجودی و سود به حالت قبل برمی‌گردد
        self.store.delete_invoice(int(sale["invoice_id"]))
        self.assertEqual(int(self.store.product(klg)["stock"]), 20)
        self.assertEqual(int(self.store.month_totals(1405, 1)["profit"]), 0)
        self.assertEqual(int(self.store.month_totals(1405, 1)["net_profit"]),
                         350000 - 5000000)
        # ارزش انبار = مجموع موجودی × میانگین خرید
        expected_value = (20 * 49500 + 6 * 175000 + 4 * 320000)
        self.assertEqual(self.store.inventory_value(), expected_value)
        self.assertEqual(self.store.consistency_check(), [])

    def test_today_scenario_uses_today_date(self):
        jy, jm, jd = jalali.today()
        result = self.buy([{"name": "کالای امروز", "qty": 2, "unit_price": 5000}],
                          jy=jy, jm=jm, jd=jd)
        self.assertIn(str(jy), result["invoice_no"])
        self.assertEqual(int(self.store.month_totals(jy, jm)["buy_total"]), 10000)


class TestSaleExtras(InvoiceTestBase):
    """تخفیف، هزینهٔ ارسال و «مبلغ دریافتی» فاکتور فروش (خواستهٔ کاربر).

    * مبلغ دریافتی صفر = فاکتور تمام نسیه
    * مبلغ دریافتی برابر جمع = تمام نقدی
    * هر مبلغی که دریافت شود از حساب مشتری کم می‌شود
    """

    def setUp(self):
        super().setUp()
        self.buy([{"name": "کالای تخفیف", "qty": 10, "unit_price": 1000}])
        self.pid = self.pid_of("کالای تخفیف")

    def sale(self, **kwargs):
        return self.store.add_sale(
            [{"product_id": self.pid, "qty": 2, "unit_price": 2000}],
            1405, 1, 20, party="مشتری تخفیف", **kwargs)

    def test_discount_and_shipping_change_total_and_profit(self):
        result = self.sale(discount=500, shipping=300, paid=0)
        self.assertEqual(int(result["subtotal"]), 4000)
        self.assertEqual(int(result["total"]), 3800)
        # سود کالا ۲×۱۰۰۰ = ۲۰۰۰؛ منهای تخفیف و به‌علاوهٔ کرایهٔ دریافتی
        self.assertEqual(int(result["profit"]), 1800)
        invoice = self.store.invoice(int(result["invoice_id"]))
        self.assertEqual(int(invoice["discount"]), 500)
        self.assertEqual(int(invoice["shipping"]), 300)
        self.assertEqual(int(invoice["total"]), 3800)

    def test_zero_received_is_full_credit(self):
        result = self.sale(paid=0)
        self.assertEqual(int(result["remaining"]), 4000)
        self.assertEqual(self.store.party_balance("مشتری تخفیف"), 4000)
        self.assertEqual(self.store.cash_balance(), -10000)   # فقط خرید نقدی قبلی

    def test_received_equal_to_total_is_full_cash(self):
        result = self.sale(paid=4000)
        invoice_id = int(result["invoice_id"])
        self.assertEqual(self.store.invoice_paid(invoice_id), 4000)
        self.assertEqual(self.store.invoice_remaining(invoice_id), 0)
        self.assertEqual(self.store.party_balance("مشتری تخفیف"), 0)

    def test_partial_received_reduces_customer_debt(self):
        result = self.sale(discount=1000, paid=1500)
        invoice_id = int(result["invoice_id"])
        self.assertEqual(int(result["total"]), 3000)
        self.assertEqual(self.store.invoice_remaining(invoice_id), 1500)
        self.assertEqual(self.store.party_balance("مشتری تخفیف"), 1500)

    def test_more_received_than_total_is_rejected(self):
        with self.assertRaises(StoreError):
            self.sale(discount=1000, paid=4000)

    def test_bad_extras_are_rejected(self):
        with self.assertRaises(StoreError):
            self.sale(discount=5000)
        with self.assertRaises(StoreError):
            self.sale(discount=-1)
        with self.assertRaises(StoreError):
            self.sale(shipping=-1)

    def test_editing_invoice_keeps_extras_when_not_given(self):
        result = self.sale(discount=500, shipping=250, paid=0)
        invoice_id = int(result["invoice_id"])
        self.store.update_invoice(
            invoice_id, [{"product_id": self.pid, "qty": 2, "unit_price": 2000}],
            1405, 1, 20, party="مشتری تخفیف", paid=0)
        invoice = self.store.invoice(invoice_id)
        self.assertEqual(int(invoice["discount"]), 500)
        self.assertEqual(int(invoice["shipping"]), 250)
        self.assertEqual(int(invoice["total"]), 3750)

    def test_editing_invoice_applies_new_extras(self):
        result = self.sale(paid=0)
        invoice_id = int(result["invoice_id"])
        self.store.update_invoice(
            invoice_id, [{"product_id": self.pid, "qty": 2, "unit_price": 2000}],
            1405, 1, 20, party="مشتری تخفیف", paid=1000, discount=1000, shipping=0)
        self.assertEqual(int(self.store.invoice(invoice_id)["total"]), 3000)
        self.assertEqual(self.store.invoice_paid(invoice_id), 1000)
        self.assertEqual(self.store.party_balance("مشتری تخفیف"), 2000)

    def test_purchase_invoice_has_no_discount(self):
        invoice = self.store.list_invoices(kind="buy")[0]
        self.assertEqual(int(invoice["discount"]), 0)
        self.assertEqual(int(invoice["shipping"]), 0)
        self.assertEqual(int(invoice["total"]), 10000)


class TestFifoSaleCost(InvoiceTestBase):
    def test_duplicate_product_lines_consume_fifo_layers_in_order(self):
        self.buy([{"name": "کالای لایه‌ای", "qty": 10, "unit_price": 100}])
        self.buy([{"name": "کالای لایه‌ای", "qty": 10, "unit_price": 200}])
        pid = self.pid_of("کالای لایه‌ای")
        self.store.set_valuation_method(pid, "fifo")
        sale = self.store.add_sale(
            [{"product_id": pid, "qty": 10, "unit_price": 1000},
             {"product_id": pid, "qty": 5, "unit_price": 1000}],
            1405, 1, 20, party="مشتری لایه‌ای")
        lines = self.store.invoice_lines(int(sale["invoice_id"]))
        # سطر اول لایهٔ ۱۰۰ را تمام می‌کند؛ سطر دوم باید از لایهٔ ۲۰۰ بردارد.
        self.assertEqual([int(line["unit_cost"]) for line in lines], [100, 200])
        self.assertEqual(int(sale["profit"]), (1000 - 100) * 10 + (1000 - 200) * 5)
        self.assertEqual(int(self.store.product(pid)["stock"]), 5)
        self.assertEqual(self.store.consistency_check(), [])

    def test_editing_duplicate_lines_recalculates_fifo_costs(self):
        self.buy([{"name": "کالای ویرایشی", "qty": 10, "unit_price": 100}])
        self.buy([{"name": "کالای ویرایشی", "qty": 10, "unit_price": 200}])
        self.buy([{"name": "کالای ویرایشی", "qty": 10, "unit_price": 300}])
        pid = self.pid_of("کالای ویرایشی")
        self.store.set_valuation_method(pid, "fifo")
        sale = self.store.add_sale(
            [{"product_id": pid, "qty": 5, "unit_price": 1000}],
            1405, 1, 20, party="مشتری ویرایشی", paid=0)
        invoice_id = int(sale["invoice_id"])
        self.store.update_invoice(
            invoice_id,
            [{"product_id": pid, "qty": 10, "unit_price": 1000},
             {"product_id": pid, "qty": 5, "unit_price": 1000}],
            1405, 1, 20, party="مشتری ویرایشی", paid=0)
        lines = self.store.invoice_lines(invoice_id)
        self.assertEqual([int(line["unit_cost"]) for line in lines], [100, 200])
        self.assertEqual(int(self.store.invoice(invoice_id)["profit"]),
                         (1000 - 100) * 10 + (1000 - 200) * 5)
        self.assertEqual(self.store.consistency_check(), [])


class TestPrintedInvoice(InvoiceTestBase):
    """چاپ فاکتور با جزئیات (اقلام، تخفیف، ارسال، مانده) و ردیف‌های یک‌درمیان."""

    class _Fmt:
        """قالب‌بند ساده برای تست (بدون وابستگی به پنجره)."""

        @staticmethod
        def money(value) -> str:
            return f"{int(value or 0):,}"

        @classmethod
        def money_t(cls, value) -> str:
            return f"{cls.money(value)} تومان"

        @staticmethod
        def qty(value) -> str:
            return f"{int(value or 0)}"

        @staticmethod
        def date(value) -> str:
            return str(value or "")

    def test_invoice_html_shows_every_detail(self):
        from amirhesab.core import printing

        self.buy([{"name": "کالای چاپی", "qty": 10, "unit_price": 1000}])
        pid = self.pid_of("کالای چاپی")
        result = self.store.add_sale(
            [{"product_id": pid, "qty": 2, "unit_price": 2000},
             {"product_id": pid, "qty": 1, "unit_price": 3000}],
            1405, 1, 20, party="مشتری چاپی", note="تحویل درب مغازه",
            paid=4500, discount=500, shipping=1000)
        invoice = self.store.invoice(int(result["invoice_id"]))
        lines = self.store.invoice_lines(int(result["invoice_id"]))
        html = printing.invoice_html(invoice, lines, self.store, self._Fmt)

        self.assertIn("کالای چاپی", html)
        self.assertIn("تحویل درب مغازه", html)
        self.assertIn("جمع کالاها", html)
        self.assertIn("تخفیف", html)
        self.assertIn("هزینهٔ ارسال", html)
        self.assertIn("پرداخت‌شده", html)
        self.assertIn("مانده (بدهی طرف حساب)", html)
        # ردیف‌های اقلام یک‌درمیان رنگی چاپ می‌شوند (جدول با خط دور هر خانه نیست)
        self.assertIn('class="zebra"', html)
        self.assertIn("nth-child(even)", html)
        self.assertIn("7,500 تومان", html)   # جمع فاکتور = ۷۰۰۰ − ۵۰۰ + ۱۰۰۰
        self.assertIn("4,500 تومان", html)   # پرداخت‌شده
        self.assertIn("3,000 تومان", html)   # مانده


if __name__ == "__main__":
    unittest.main()
