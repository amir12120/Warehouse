"""تست منطق انبار و سود — سناریوی واقعی مغازهٔ موبایل."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core import jalali  # noqa: E402
from amirhesab.core.services import (  # noqa: E402
    DuplicateProduct, InsufficientStock, Store, StoreError,
)


class StoreTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-test-"))
        self.store = Store(self.tmp / "test.db", auto_backup=False)

    def tearDown(self):
        self.store.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------ کمکی‌ها
    def buy(self, items, jy=1405, jm=1, jd=5, party="تأمین‌کننده"):
        return self.store.add_purchase(items, jy, jm, jd, party=party)

    def sell(self, items, jy=1405, jm=1, jd=20, party="مشتری", allow_negative=False):
        return self.store.add_sale(items, jy, jm, jd, party=party,
                                   allow_negative=allow_negative)

    def pid_of(self, name):
        p = self.store.find_product(name)
        self.assertIsNotNone(p, f"کالا پیدا نشد: {name}")
        return int(p["id"])


class TestProducts(StoreTestBase):
    def test_create_and_find(self):
        pid = self.store.save_product("کلگی 25 وات شرکت ایکس", brand="شرکت ایکس",
                                      category="کلگی")
        self.assertTrue(pid)
        found = self.store.find_product("کلگی ۲۵ وات شرکت ایکس")
        self.assertEqual(int(found["id"]), pid)
        self.assertTrue(self.store.has_exact("کلگی 25 وات شرکت ایکس"))

    def test_duplicate_name_rejected(self):
        self.store.save_product("باتری آیفون 11")
        with self.assertRaises(DuplicateProduct):
            self.store.save_product("باتری ایفون 11 ")  # هم‌ارز نرمال‌سازی‌شده

    def test_rename_and_archive(self):
        pid = self.store.save_product("کلگی 25 وات")
        self.store.save_product("کلگی 25 وات شرکت ایکس", pid=pid)
        self.assertEqual(self.store.product(pid)["name"], "کلگی 25 وات شرکت ایکس")
        self.store.set_archived(pid, True)
        self.assertTrue(self.store.product(pid)["archived"])


class TestPurchase(StoreTestBase):
    def test_purchase_updates_stock_and_average_cost(self):
        res = self.buy([{"name": "کلگی 25 وات شرکت ایکس", "qty": 10, "unit_price": 40000}])
        self.assertEqual(res["total"], 400000)
        self.assertEqual(len(res["new_products"]), 1)
        pid = res["invoice_id"] and self.pid_of("کلگی 25 وات شرکت ایکس")
        p = self.store.product(pid)
        self.assertEqual(p["stock"], 10)
        self.assertEqual(p["avg_cost"], 40000)
        self.assertEqual(p["last_buy_price"], 40000)

        # خرید دوم گران‌تر → میانگین وزنی
        self.buy([{"product_id": pid, "qty": 10, "unit_price": 60000}])
        p = self.store.product(pid)
        self.assertEqual(p["stock"], 20)
        self.assertEqual(p["avg_cost"], 50000)
        self.assertEqual(p["last_buy_price"], 60000)

    def test_existing_product_reused_not_duplicated(self):
        self.buy([{"name": "کلگی 25 وات شرکت ایکس", "qty": 5, "unit_price": 45000}])
        before = len(self.store.products())
        res = self.buy([{"name": "کلگی ۲۵ وات شرکت ایکس", "qty": 5, "unit_price": 45000}])
        self.assertEqual(res["new_products"], [])
        self.assertEqual(len(self.store.products()), before)
        self.assertEqual(self.store.product(self.pid_of("کلگی 25 وات شرکت ایکس"))["stock"], 10)

    def test_new_product_created_automatically(self):
        self.buy([{"name": "کلگی 25 وات شرکت ایکس", "qty": 2, "unit_price": 45000}])
        res = self.buy([{"name": "کلگی 25 وات شرکت ماکان", "qty": 3, "unit_price": 47000}])
        self.assertEqual(res["new_products"], ["کلگی 25 وات شرکت ماکان"])
        self.assertEqual(len(self.store.products()), 2)
        self.assertEqual(self.store.product(self.pid_of("کلگی 25 وات شرکت ماکان"))["stock"], 3)

    def test_invalid_lines(self):
        with self.assertRaises(StoreError):
            self.buy([])
        with self.assertRaises(StoreError):
            self.buy([{"name": "کلگی", "qty": 0, "unit_price": 1000}])
        with self.assertRaises(StoreError):
            self.buy([{"name": "کلگی", "qty": 1, "unit_price": -5}])


class TestSale(StoreTestBase):
    def setUp(self):
        super().setUp()
        self.buy([{"name": "کلگی 25 وات شرکت ایکس", "qty": 10, "unit_price": 40000}])
        self.pid = self.pid_of("کلگی 25 وات شرکت ایکس")

    def test_sale_reduces_stock_and_records_profit(self):
        res = self.sell([{"product_id": self.pid, "qty": 3, "unit_price": 60000}])
        self.assertEqual(res["total"], 180000)
        self.assertEqual(res["profit"], 60000)       # (60000-40000)*3
        p = self.store.product(self.pid)
        self.assertEqual(p["stock"], 7)
        self.assertEqual(p["last_sale_price"], 60000)
        self.assertEqual(p["avg_cost"], 40000)       # فروش میانگین خرید را تغییر نمی‌دهد

    def test_monthly_profit_report(self):
        self.sell([{"product_id": self.pid, "qty": 3, "unit_price": 60000}], jy=1405, jm=1)
        self.sell([{"product_id": self.pid, "qty": 2, "unit_price": 55000}], jy=1405, jm=2)
        m1 = self.store.month_totals(1405, 1)
        m2 = self.store.month_totals(1405, 2)
        self.assertEqual(m1["profit"], 60000)
        self.assertEqual(m2["profit"], 30000)
        self.assertEqual(m1["sell_total"], 180000)
        months = self.store.months_summary()
        self.assertEqual([(m["jyear"], m["jmonth"]) for m in months], [(1405, 2), (1405, 1)])
        self.assertEqual(self.store.month_totals(1405, 3)["profit"], 0)

    def test_profit_uses_cost_at_sale_time(self):
        self.sell([{"product_id": self.pid, "qty": 1, "unit_price": 60000}])   # سود 20,000
        self.buy([{"product_id": self.pid, "qty": 10, "unit_price": 50000}])   # میانگین می‌شود
        self.sell([{"product_id": self.pid, "qty": 1, "unit_price": 60000}])   # سود کمتر
        entries = self.store.month_entries(1405, 1)
        # فروش دوم با میانگین جدید: round((9*40000 + 10*50000)/19) = 45263 → سود 14737
        self.assertEqual([e["profit"] for e in entries], [14737, 20000])

    def test_not_enough_stock(self):
        with self.assertRaises(InsufficientStock) as ctx:
            self.sell([{"product_id": self.pid, "qty": 20, "unit_price": 60000}])
        self.assertEqual(ctx.exception.details[0]["stock"], 10)
        self.assertEqual(self.store.product(self.pid)["stock"], 10)   # دست‌نخورده

    def test_allow_negative_stock(self):
        res = self.sell([{"product_id": self.pid, "qty": 12, "unit_price": 60000}],
                        allow_negative=True)
        self.assertTrue(res["negative"])
        self.assertEqual(self.store.product(self.pid)["stock"], -2)

    def test_sale_requires_existing_product(self):
        with self.assertRaises(StoreError):
            self.sell([{"product_id": None, "qty": 1, "unit_price": 60000}])


class TestInvoiceAndReports(StoreTestBase):
    def setUp(self):
        super().setUp()
        self.buy([{"name": "کلگی 25 وات شرکت ایکس", "qty": 10, "unit_price": 40000},
                  {"name": "باتری آیفون 11", "qty": 5, "unit_price": 300000}],
                 jy=1405, jm=1, jd=5, party="پخش مرکزی")
        self.a = self.pid_of("کلگی 25 وات شرکت ایکس")
        self.b = self.pid_of("باتری آیفون 11")
        self.sell([{"product_id": self.a, "qty": 1, "unit_price": 55000},
                   {"product_id": self.b, "qty": 1, "unit_price": 350000}],
                  jy=1405, jm=1, jd=20, party="آقای رضایی")

    def test_invoice_details(self):
        sales = self.store.list_invoices(kind="sell")
        self.assertEqual(len(sales), 1)
        inv = sales[0]
        self.assertEqual(inv["total"], 405000)
        self.assertEqual(inv["profit"], 65000)          # 15,000 + 50,000
        lines = self.store.invoice_lines(inv["id"])
        self.assertEqual(len(lines), 2)
        self.assertEqual(self.store.list_invoices(kind="buy")[0]["party"], "پخش مرکزی")
        self.assertEqual(len(self.store.list_invoices(text="باتری")), 2)

    def test_month_report_breakdown(self):
        per_product = self.store.month_products(1405, 1)
        self.assertEqual([p["name"] for p in per_product],
                         ["باتری آیفون 11", "کلگی 25 وات شرکت ایکس"])
        self.assertEqual(sum(p["profit"] for p in per_product), 65000)
        self.assertEqual(self.store.month_totals(1405, 1)["buy_total"], 1900000)

    def test_overview_dashboard(self):
        jy, jm, jd = jalali.today()
        self.sell([{"product_id": self.a, "qty": 1, "unit_price": 55000}],
                  jy=jy, jm=jm, jd=jd)
        ov = self.store.overview()
        self.assertEqual(ov["product_count"], 2)
        self.assertEqual(ov["today"]["profit"], 15000)        # 55,000 − 40,000
        self.assertEqual(ov["month"]["profit"], 15000)        # ماه جاری شمسی
        self.assertEqual(ov["last_month"]["profit"], 0)
        self.assertEqual(ov["inventory_value"], 8 * 40000 + 4 * 300000)
        self.assertEqual(ov["low_stock_count"], 0)
        self.assertEqual(self.store.month_totals(1405, 1)["profit"], 65000)  # ماه‌های قبل

    def test_delete_sale_invoice_reverts_everything(self):
        inv = self.store.list_invoices(kind="sell")[0]
        self.store.delete_invoice(inv["id"])
        self.assertEqual(self.store.product(self.a)["stock"], 10)
        self.assertEqual(self.store.product(self.b)["stock"], 5)
        self.assertEqual(self.store.month_totals(1405, 1)["profit"], 0)
        self.assertEqual(self.store.list_invoices(kind="sell"), [])
        self.assertEqual(self.store.consistency_check(), [])

    def test_delete_purchase_recalculates_average(self):
        self.buy([{"product_id": self.a, "qty": 10, "unit_price": 60000}], jd=10)
        # میانگین متحرک با احتساب فروشِ بین دو خرید: round(960000/19) = 50526
        self.assertEqual(self.store.product(self.a)["avg_cost"], 50526)
        buy2 = self.store.list_invoices(kind="buy")[0]      # فاکتور 60,000
        self.store.delete_invoice(buy2["id"])
        p = self.store.product(self.a)
        self.assertEqual(p["stock"], 9)                     # ۱۰ خرید − ۱ فروش
        self.assertEqual(p["avg_cost"], 40000)
        self.assertEqual(p["last_buy_price"], 40000)
        self.assertEqual(self.store.consistency_check(), [])

    def test_history_running_balance(self):
        hist = self.store.product_history(self.a)
        self.assertEqual([h["balance"] for h in hist], [10, 9])
        self.assertEqual([h["kind"] for h in hist], ["buy", "sell"])


class TestAdjustAndMaintenance(StoreTestBase):
    def test_initial_stock_and_correction(self):
        pid = self.store.save_product("کلگی 45 وات")
        res = self.store.add_adjustment(pid, new_qty=4, unit_cost=60000,
                                        note="موجودی اولیه")
        self.assertEqual(res["delta"], 4)
        self.assertEqual(self.store.product(pid)["stock"], 4)
        self.assertEqual(self.store.product(pid)["avg_cost"], 60000)
        self.store.add_adjustment(pid, new_qty=3, note="شمارش انبار")
        self.assertEqual(self.store.product(pid)["stock"], 3)
        hist = self.store.product_history(pid)
        self.assertEqual(len(hist), 2)

    def test_recalc_repairs_broken_cache(self):
        pid = self.store.save_product("باتری آیفون 12")
        self.store.add_adjustment(pid, new_qty=7, unit_cost=1000)
        self.store.db.execute("UPDATE products SET stock=99 WHERE id=?", (pid,))
        self.store._invalidate()
        self.assertTrue(self.store.consistency_check())
        self.store.recalc_all()
        self.assertEqual(self.store.product(pid)["stock"], 7)
        self.assertEqual(self.store.consistency_check(), [])

    def test_backup_and_restore(self):
        self.buy([{"name": "کلگی 25 وات", "qty": 1, "unit_price": 10000}])
        backup = self.store.backup_to(self.tmp / "backup.db")
        self.assertTrue(backup.exists())
        before = len(self.store.products())
        self.store.save_product("کالای اضافه")
        self.assertEqual(len(self.store.products()), before + 1)
        self.store.restore_from(backup)
        again = Store(self.tmp / "test.db", auto_backup=False)
        names = [p["name"] for p in again.products()]
        self.assertNotIn("کالای اضافه", names)
        again.close()

    def test_exports(self):
        self.buy([{"name": "کلگی 25 وات شرکت ایکس", "qty": 4, "unit_price": 40000}])
        self.sell([{"product_id": self.pid_of("کلگی 25 وات شرکت ایکس"), "qty": 1,
                    "unit_price": 60000}])
        inv_csv = self.store.export_inventory_csv(self.tmp / "inv.csv")
        sales_csv = self.store.export_sales_csv(self.tmp / "sales.csv")
        text = inv_csv.read_text(encoding="utf-8-sig")
        self.assertIn("کلگی 25 وات شرکت ایکس", text)
        self.assertIn("60000", sales_csv.read_text(encoding="utf-8-sig"))

    def test_settings_roundtrip(self):
        self.assertEqual(self.store.shop_name(), "فروشگاه موبایل امیر")
        self.store.set_setting("shop_name", "موبایل امیر")
        self.assertEqual(self.store.shop_name(), "موبایل امیر")
        self.assertTrue(self.store.use_fa_digits())

    def test_sorting_inventory(self):
        self.buy([{"name": "کلگی 25 وات شرکت ایکس", "qty": 10, "unit_price": 40000},
                  {"name": "باتری آیفون 11", "qty": 2, "unit_price": 300000}])
        by_stock = [p["name"] for p in self.store.inventory_rows(sort="stock", desc=True)]
        self.assertEqual(by_stock[0], "کلگی 25 وات شرکت ایکس")
        by_cost = [p["name"] for p in self.store.inventory_rows(sort="avg_cost", desc=True)]
        self.assertEqual(by_cost[0], "باتری آیفون 11")
        filtered = self.store.inventory_rows(query="25 وات")
        self.assertEqual([p["name"] for p in filtered], ["کلگی 25 وات شرکت ایکس"])
        self.assertEqual(self.store.inventory_rows(sort="value")[0]["value"],
                         10 * 40000)


class TestCashAndServices(StoreTestBase):
    """خدمات (درآمد بدون کالا) و هزینه‌ها (اجاره، آب و برق، …) و سود خالص ماه."""

    def setUp(self):
        super().setUp()
        self.buy([{"name": "کلگی 25 وات شرکت ایکس", "qty": 10, "unit_price": 40000}],
                 jy=1405, jm=7, jd=10)
        self.pid = self.pid_of("کلگی 25 وات شرکت ایکس")
        self.sell([{"product_id": self.pid, "qty": 2, "unit_price": 60000}],
                  jy=1405, jm=7, jd=12)                      # سود کالا: 40,000

    def expense(self, title="اجاره مغازه", amount=5_000_000, **kw):
        return self.store.add_cash_entry("expense", title, amount, 1405, 7, 1, **kw)

    def service(self, title="تعمیر نمایشگر", amount=350_000, **kw):
        return self.store.add_cash_entry("service", title, amount, 1405, 7, 13, **kw)

    def test_expense_is_subtracted_from_month_net_profit(self):
        self.expense(category="اجاره", party="مالک")
        month = self.store.month_totals(1405, 7)
        self.assertEqual(int(month["profit"]), 40000)          # سود کالا دست‌نخورده
        self.assertEqual(int(month["expense_total"]), 5000000)
        self.assertEqual(int(month["expense_count"]), 1)
        self.assertEqual(int(month["net_profit"]), 40000 - 5000000)

    def test_service_is_added_to_month_income(self):
        self.service(category="تعمیرات و تعویض قطعه", party="آقای رضایی")
        month = self.store.month_totals(1405, 7)
        self.assertEqual(int(month["service_total"]), 350000)
        self.assertEqual(int(month["service_count"]), 1)
        self.assertEqual(int(month["net_profit"]), 40000 + 350000)

    def test_net_profit_combines_goods_services_and_expenses(self):
        self.service()
        self.expense()
        month = self.store.month_totals(1405, 7)
        self.assertEqual(int(month["net_profit"]), 40000 + 350000 - 5000000)
        self.assertEqual(self.store.consistency_check(), [])

    def test_cash_entries_do_not_touch_inventory(self):
        stock_before = int(self.store.product(self.pid)["stock"])
        self.expense()
        self.service()
        self.assertEqual(int(self.store.product(self.pid)["stock"]), stock_before)
        self.assertEqual(self.store.inventory_value(), stock_before * 40000)
        self.assertEqual(self.store.db.value("SELECT COUNT(*) FROM movements"), 2)

    def test_list_filters_and_search(self):
        self.expense(category="اجاره")
        self.service(category="فلش و نرم‌افزار", party="شرکت پارس")
        self.store.add_cash_entry("expense", "قبض برق", 120000, 1405, 6, 5,
                                  category="آب و برق و گاز")
        self.assertEqual(len(self.store.list_cash_entries()), 3)
        self.assertEqual(len(self.store.list_cash_entries(kind="expense")), 2)
        self.assertEqual(len(self.store.list_cash_entries(kind="service")), 1)
        self.assertEqual(len(self.store.list_cash_entries(jy=1405, jm=7)), 2)
        self.assertEqual(len(self.store.list_cash_entries(jy=1405, jm=6)), 1)
        self.assertEqual(len(self.store.list_cash_entries(text="پارس")), 1)
        self.assertEqual(len(self.store.list_cash_entries(text="برق")), 1)
        # جست‌وجو با ارقام فارسی هم پیدا می‌کند
        self.assertEqual(len(self.store.list_cash_entries(text="قبض ۱۲۳")), 0)
        entries = self.store.list_cash_entries(kind="expense")
        self.assertEqual([e["signed_amount"] for e in entries], [-5000000, -120000])
        self.assertEqual([e["jdate"] for e in entries], ["1405/07/01", "1405/06/05"])

    def test_update_and_delete(self):
        entry = self.service()
        updated = self.store.update_cash_entry(
            entry["id"], "service", "تعمیر نمایشگر و باتری", 500000, 1405, 7, 14)
        self.assertEqual(int(updated["amount"]), 500000)
        self.assertEqual(int(self.store.month_totals(1405, 7)["service_total"]), 500000)
        self.assertEqual(self.store.cash_entry(entry["id"])["title"],
                         "تعمیر نمایشگر و باتری")
        # جابه‌جایی به ماه دیگر: اثرش از ماه قبل برداشته می‌شود
        self.store.update_cash_entry(entry["id"], "service", "تعمیر نمایشگر", 500000,
                                     1405, 8, 2)
        self.assertEqual(int(self.store.month_totals(1405, 7)["service_total"]), 0)
        self.assertEqual(int(self.store.month_totals(1405, 8)["service_total"]), 500000)
        self.store.delete_cash_entry(entry["id"])
        self.assertIsNone(self.store.cash_entry(entry["id"]))
        self.assertEqual(int(self.store.month_totals(1405, 8)["net_profit"]), 0)

    def test_validation(self):
        with self.assertRaises(StoreError):
            self.store.add_cash_entry("expense", "", 1000, 1405, 7, 1)
        with self.assertRaises(StoreError):
            self.store.add_cash_entry("expense", "اجاره", 0, 1405, 7, 1)
        with self.assertRaises(StoreError):
            self.store.add_cash_entry("expense", "اجاره", -5, 1405, 7, 1)
        with self.assertRaises(StoreError):
            self.store.add_cash_entry("خرید", "چیز", 1000, 1405, 7, 1)
        with self.assertRaises(StoreError):
            self.store.update_cash_entry(999, "expense", "چیز", 1000, 1405, 7, 1)

    def test_month_with_only_expenses_appears_in_reports(self):
        self.store.add_cash_entry("expense", "اجاره مغازه", 3000000, 1405, 5, 3)
        months = self.store.months_summary()
        self.assertEqual([(m["jyear"], m["jmonth"]) for m in months], [(1405, 7), (1405, 5)])
        self.assertEqual(int(months[1]["profit"]), 0)
        self.assertEqual(int(months[1]["net_profit"]), -3000000)
        self.assertEqual(int(self.store.month_totals(1405, 5)["expense_total"]), 3000000)
        self.assertIn(1405, self.store.years())
        per_year = self.store.months_summary(1405)
        self.assertEqual(len(per_year), 2)
        self.assertEqual(self.store.months_summary(1404), [])

    def test_reports_detail_lists_cash_entries(self):
        self.expense(category="اجاره")
        self.service(category="فلش و نرم‌افزار")
        entries = self.store.month_cash_entries(1405, 7)
        self.assertEqual([e["kind"] for e in entries], ["service", "expense"])
        self.assertEqual(entries[0]["kind_label"], "خدمت")
        self.assertEqual(self.store.month_cash_totals(1405, 7)["expense_total"], 5000000)
        self.assertEqual(self.store.month_cash_totals(1405, 4)["expense_total"], 0)

    def test_day_summary_and_overview_include_cash(self):
        jy, jm, jd = jalali.today()
        self.store.add_cash_entry("expense", "اجاره", 1000000, jy, jm, jd)
        self.store.add_cash_entry("service", "تعمیر", 200000, jy, jm, jd)
        today = self.store.day_summary()
        self.assertEqual(int(today["expense_total"]), 1000000)
        self.assertEqual(int(today["service_total"]), 200000)
        self.assertEqual(int(today["net_profit"]), -800000)
        ov = self.store.overview()
        goods = int(self.store.month_totals(jy, jm)["profit"])
        self.assertEqual(int(ov["month"]["net_profit"]), goods - 800000)
        self.assertEqual(int(ov["last_month"]["expense_total"]), 0)
        self.assertEqual(ov["product_count"], 1)

    def test_cash_entries_do_not_mix_with_invoice_lists(self):
        self.expense()
        self.assertEqual(len(self.store.list_invoices()), 2)      # فقط خرید و فروش
        kinds = [r["kind"] for r in self.store.db.query("SELECT kind FROM invoices")]
        self.assertEqual(sorted(set(kinds)), ["buy", "sell"])

    def test_export_cash_csv(self):
        self.expense(category="اجاره")
        self.service(category="تعمیرات")
        path = self.store.export_cash_csv(self.tmp / "cash.csv", jy=1405, jm=7)
        text = path.read_text(encoding="utf-8-sig")
        self.assertIn("اجاره مغازه", text)
        self.assertIn("تعمیر نمایشگر", text)
        self.assertIn("5000000", text.replace(",", ""))
        self.assertEqual(len(text.strip().splitlines()), 3)
        empty = self.store.export_cash_csv(self.tmp / "empty.csv", jy=1400, jm=1)
        self.assertEqual(len(empty.read_text(encoding="utf-8-sig").strip().splitlines()), 1)
        # خروجی با همان فیلترهای فهرست گرفته می‌شود (نوع و جست‌وجو)
        expenses = self.store.export_cash_csv(self.tmp / "exp.csv", jy=1405, jm=7,
                                              kind="expense")
        exp_text = expenses.read_text(encoding="utf-8-sig")
        self.assertIn("اجاره مغازه", exp_text)
        self.assertNotIn("تعمیر نمایشگر", exp_text)
        self.assertEqual(len(exp_text.strip().splitlines()), 2)
        searched = self.store.export_cash_csv(self.tmp / "search.csv", jy=1405, jm=7,
                                              text="تعمیر")
        search_text = searched.read_text(encoding="utf-8-sig")
        self.assertIn("تعمیر نمایشگر", search_text)
        self.assertNotIn("اجاره مغازه", search_text)
        self.assertEqual(len(search_text.strip().splitlines()), 2)


class TestEmptyStore(StoreTestBase):
    """برنامه باید در اولین اجرا (دیتابیس خالی) بدون خطا بالا بیاید."""

    def test_dashboard_queries_on_empty_database(self):
        self.assertEqual(self.store.products(), [])
        self.assertEqual(self.store.list_invoices(), [])
        self.assertEqual(self.store.months_summary(), [])
        self.assertEqual(self.store.inventory_rows(), [])
        self.assertEqual(self.store.inventory_value(), 0)
        ov = self.store.overview()
        self.assertEqual(ov["product_count"], 0)
        self.assertEqual(ov["today"]["profit"], 0)
        self.assertEqual(ov["month"]["profit"], 0)
        self.assertEqual(ov["low_stock_count"], 0)
        self.assertEqual(self.store.month_totals(1405, 1)["profit"], 0)
        self.assertEqual(self.store.month_products(1405, 1), [])
        self.assertEqual(self.store.month_entries(1405, 1), [])
        self.assertEqual(self.store.consistency_check(), [])
        self.assertEqual(self.store.list_cash_entries(), [])
        self.assertEqual(self.store.month_cash_entries(1405, 1), [])
        self.assertEqual(self.store.month_cash_totals(1405, 1)["expense_total"], 0)
        self.assertEqual(
            self.store.month_totals(1405, 1)["net_profit"], 0)
        self.assertTrue(self.store.years())
        self.assertEqual(self.store.search("کلگی"), [])
        self.assertIsNone(self.store.find_product("چیزی که نیست"))


class TestResetToDefaults(StoreTestBase):
    """بازگرداندن کامل باید پشتیبان بگیرد و هیچ ردیفی از داده‌های قبلی باقی نگذارد."""

    def test_reset_backs_up_and_clears_everything(self):
        pid = self.store.save_product("کالای بازگردانی")
        self.buy([{"product_id": pid, "qty": 4, "unit_price": 1000}], party="تأمین‌کننده")
        self.sell([{"product_id": pid, "qty": 1, "unit_price": 2000}],
                  party="مشتری", allow_negative=True)
        self.store.save_party("مشتری بازگردانی", kind="customer")
        backup = self.store.reset_to_defaults()

        self.assertTrue(backup.exists(), "پشتیبان قبل از بازگردانی ساخته نشد")
        self.assertGreater(backup.stat().st_size, 0)
        for table in ("products", "invoices", "parties", "payments", "cash_entries",
                      "movements", "warehouse_stock"):
            self.assertEqual(
                int(self.store.db.value(f"SELECT COUNT(*) FROM {table}", (), 0)), 0,
                f"{table} پس از بازگردانی خالی نشد")
        self.assertEqual(self.store.cash_balance(), 0)
        self.assertEqual([w["name"] for w in self.store.warehouses()], ["انبار اصلی"])
        self.assertEqual(self.store.default_warehouse()["name"], "انبار اصلی")
        self.assertEqual(self.store.consistency_check(), [])


class TestJalaliInStore(StoreTestBase):
    def test_dates_are_stored_consistently(self):
        self.buy([{"name": "کلگی 25 وات", "qty": 1, "unit_price": 1000}],
                 jy=1405, jm=7, jd=22)
        inv = self.store.list_invoices(kind="buy")[0]
        self.assertEqual(inv["jdate"], "1405/07/22")
        self.assertEqual(inv["gdate"], "2026-10-14")
        self.assertEqual((inv["jyear"], inv["jmonth"]), (1405, 7))
        self.assertEqual(jalali.ym_from_iso_text(inv["gdate"]), (1405, 7))


if __name__ == "__main__":
    unittest.main()
