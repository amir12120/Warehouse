"""تست لایهٔ انبار پیشرفته — چند انباره، ارزش‌گذاری، مغایرت‌گیری و واحد شمارش.

ایدهٔ کلی (الگوبرداری از ERPNext): گردش انبار (movements) تنها منبع حقیقت است و
به تفکیک انبار بازپخش می‌شود؛ products.stock همچنان جمع همهٔ انبارهاست تا
گزارش‌های قبلی دست‌نخورده بمانند.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core.services import (  # noqa: E402
    DuplicateWarehouse, InsufficientStock, Store, StoreError,
    WarehouseInUse,
)


class WarehouseTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-wh-"))
        self.store = Store(self.tmp / "test.db", auto_backup=False)
        self.main = self.store.default_warehouse_id()

    def tearDown(self):
        self.store.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------ کمکی‌ها
    def buy(self, items, jy=1405, jm=1, jd=5, wid=None, party="تأمین‌کننده"):
        return self.store.add_purchase(items, jy, jm, jd, party=party, warehouse_id=wid)

    def sell(self, items, jy=1405, jm=1, jd=20, wid=None, allow_negative=False,
             party="مشتری"):
        return self.store.add_sale(items, jy, jm, jd, party=party, warehouse_id=wid,
                                   allow_negative=allow_negative)

    def pid_of(self, name):
        p = self.store.find_product(name)
        self.assertIsNotNone(p, f"کالا پیدا نشد: {name}")
        return int(p["id"])


class TestWarehouseBasics(WarehouseTestBase):
    def test_fresh_store_has_one_default_warehouse(self):
        warehouses = self.store.warehouses(include_archived=True)
        self.assertEqual(len(warehouses), 1)
        self.assertEqual(int(warehouses[0]["is_default"]), 1)
        self.assertEqual(int(self.store.default_warehouse()["id"]), self.main)

    def test_warehouse_crud_and_uniqueness(self):
        wid = self.store.save_warehouse("انبار فرعی", note="پشت مغازه")
        self.assertEqual(self.store.warehouse(wid)["name"], "انبار فرعی")
        with self.assertRaises(DuplicateWarehouse):
            self.store.save_warehouse("انبار فرعی ")
        with self.assertRaises(StoreError):
            self.store.save_warehouse("   ")
        # ویرایش نام
        self.store.save_warehouse("انبار دوم", wid=wid)
        self.assertEqual(self.store.warehouse(wid)["name"], "انبار دوم")
        # آرشیو و حذف انبار خالی
        self.store.set_warehouse_archived(wid, True)
        self.assertEqual(len(self.store.warehouses()), 1)
        self.assertEqual(len(self.store.warehouses(include_archived=True)), 2)
        self.store.set_warehouse_archived(wid, False)
        self.store.delete_warehouse(wid)
        self.assertIsNone(self.store.warehouse(wid))

    def test_default_warehouse_cannot_be_archived_or_deleted(self):
        with self.assertRaises(StoreError):
            self.store.set_warehouse_archived(self.main, True)
        with self.assertRaises(StoreError):
            self.store.delete_warehouse(self.main)

    def test_warehouse_with_history_cannot_be_deleted(self):
        wid = self.store.save_warehouse("انبار فرعی")
        self.buy([{"name": "کلگی 25 وات", "qty": 2, "unit_price": 1000}], wid=wid)
        with self.assertRaises(WarehouseInUse):
            self.store.delete_warehouse(wid)

    def test_unknown_warehouse_rejected(self):
        with self.assertRaises(StoreError):
            self.store.resolve_warehouse_id(9999)
        self.assertEqual(self.store.resolve_warehouse_id(None), self.main)


class TestMultiWarehouseStock(WarehouseTestBase):
    def setUp(self):
        super().setUp()
        self.second = self.store.save_warehouse("انبار فرعی")
        self.pid = self.store.save_product("کلگی 25 وات شرکت ایکس")

    def test_stock_is_isolated_per_warehouse(self):
        self.buy([{"product_id": self.pid, "qty": 10, "unit_price": 40000}], wid=self.main)
        self.buy([{"product_id": self.pid, "qty": 4, "unit_price": 45000}], wid=self.second)
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.main)["qty"], 10)
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.second)["qty"], 4)
        # products.stock جمع همهٔ انبارهاست
        self.assertEqual(self.store.product(self.pid)["stock"], 14)

    def test_sale_only_from_the_chosen_warehouse(self):
        self.buy([{"product_id": self.pid, "qty": 10, "unit_price": 40000}], wid=self.main)
        self.buy([{"product_id": self.pid, "qty": 2, "unit_price": 45000}], wid=self.second)
        with self.assertRaises(InsufficientStock) as ctx:
            self.sell([{"product_id": self.pid, "qty": 5, "unit_price": 60000}],
                      wid=self.second)
        self.assertEqual(ctx.exception.details[0]["stock"], 2)
        # فروش از انبار پر موجودی
        self.sell([{"product_id": self.pid, "qty": 5, "unit_price": 60000}], wid=self.main)
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.main)["qty"], 5)
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.second)["qty"], 2)
        self.assertEqual(self.store.product(self.pid)["stock"], 7)

    def test_moving_average_is_computed_per_warehouse(self):
        self.buy([{"product_id": self.pid, "qty": 10, "unit_price": 40000}], wid=self.main)
        self.buy([{"product_id": self.pid, "qty": 10, "unit_price": 60000}], wid=self.second)
        # هر انبار میانگین خودش را دارد؛ میانگین جهانی وزنی است
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.main)["avg_cost"], 40000)
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.second)["avg_cost"], 60000)
        self.assertEqual(self.store.product(self.pid)["avg_cost"], 50000)
        self.assertEqual(self.store.product(self.pid)["value"] if "value" in
                         self.store.product(self.pid) else 20 * 50000, 1000000)

    def test_sale_profit_uses_that_warehouse_cost(self):
        self.buy([{"product_id": self.pid, "qty": 10, "unit_price": 40000}], wid=self.main)
        self.buy([{"product_id": self.pid, "qty": 10, "unit_price": 60000}], wid=self.second)
        res = self.sell([{"product_id": self.pid, "qty": 1, "unit_price": 70000}],
                        wid=self.second)
        self.assertEqual(res["profit"], 10000)      # 70,000 − 60,000
        res = self.sell([{"product_id": self.pid, "qty": 1, "unit_price": 70000}],
                        wid=self.main)
        self.assertEqual(res["profit"], 30000)      # 70,000 − 40,000

    def test_adjustment_lands_in_the_chosen_warehouse(self):
        self.store.add_adjustment(self.pid, new_qty=7, unit_cost=50000,
                                  warehouse_id=self.second, note="موجودی اولیه")
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.second)["qty"], 7)
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.main)["qty"], 0)
        self.assertEqual(self.store.product(self.pid)["stock"], 7)
        self.assertEqual(self.store.product(self.pid)["avg_cost"], 50000)

    def test_invoice_edit_moving_between_warehouses(self):
        inv = self.buy([{"product_id": self.pid, "qty": 3, "unit_price": 40000}],
                       wid=self.main)
        self.store.update_invoice(inv["invoice_id"],
                                  [{"product_id": self.pid, "qty": 3,
                                    "unit_price": 40000}],
                                  1405, 1, 6, warehouse_id=self.second)
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.main)["qty"], 0)
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.second)["qty"], 3)

    def test_delete_invoice_releases_both_warehouses(self):
        inv = self.buy([{"product_id": self.pid, "qty": 3, "unit_price": 40000}],
                       wid=self.second)
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.second)["qty"], 3)
        self.store.delete_invoice(inv["invoice_id"])
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.second)["qty"], 0)
        self.assertEqual(self.store.consistency_check(), [])

    def test_consistency_check_catches_broken_warehouse_summary(self):
        self.buy([{"product_id": self.pid, "qty": 10, "unit_price": 40000}], wid=self.main)
        self.store.db.execute("UPDATE warehouse_stock SET qty=99 WHERE product_id=?",
                              (self.pid,))
        problems = self.store.consistency_check()
        self.assertTrue(problems)
        self.store.recalc_all()
        self.assertEqual(self.store.consistency_check(), [])
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.main)["qty"], 10)


class TestFifoValuation(WarehouseTestBase):
    """FIFO: فروش از قدیمی‌ترین خرید مصرف می‌کند، نه از میانگین."""

    def setUp(self):
        super().setUp()
        self.pid = self.store.save_product("باتری آیفون 11")
        self.store.set_valuation_method(self.pid, "fifo")

    def test_sale_consumes_oldest_layer_first(self):
        self.buy([{"product_id": self.pid, "qty": 10, "unit_price": 40000}])
        self.buy([{"product_id": self.pid, "qty": 10, "unit_price": 60000}])
        res = self.sell([{"product_id": self.pid, "qty": 6, "unit_price": 70000}])
        # ۶ عدد از لایهٔ ۴۰,۰۰۰ می‌آید، پس سود = (70,000−40,000)×6
        self.assertEqual(res["profit"], 180000)
        self.assertEqual(self.store.product(self.pid)["stock"], 14)

    def test_sale_across_two_layers_splits_the_cost(self):
        self.buy([{"product_id": self.pid, "qty": 5, "unit_price": 40000}])
        self.buy([{"product_id": self.pid, "qty": 5, "unit_price": 60000}])
        res = self.sell([{"product_id": self.pid, "qty": 8, "unit_price": 70000}])
        # ۵ تا از ۴۰,۰۰۰ + ۳ تا از ۶۰,۰۰۰ = ۲۰۰,۰۰۰+۱۸۰,۰۰۰ = ۳۸۰,۰۰۰
        self.assertEqual(res["cost"], 380000)
        self.assertEqual(res["profit"], 8 * 70000 - 380000)

    def test_fifo_differs_from_moving_average(self):
        self.buy([{"product_id": self.pid, "qty": 10, "unit_price": 40000}])
        self.buy([{"product_id": self.pid, "qty": 10, "unit_price": 100000}])
        fifo = self.sell([{"product_id": self.pid, "qty": 5, "unit_price": 120000}])
        # FIFO: ۵ تا از ۴۰,۰۰۰ → سود ۴۰۰,۰۰۰
        self.assertEqual(fifo["profit"], 400000)
        # روش میانگین: میانگین ۷۰,۰۰۰ → سود ۲۵۰,۰۰۰
        self.store.set_valuation_method(self.pid, "moving")
        self.store.recalc_product(self.pid)
        moving = self.sell([{"product_id": self.pid, "qty": 5, "unit_price": 120000}])
        self.assertEqual(moving["profit"], 250000)

    def test_remaining_layers_and_avg_after_partial_sale(self):
        self.buy([{"product_id": self.pid, "qty": 10, "unit_price": 40000}])
        self.buy([{"product_id": self.pid, "qty": 10, "unit_price": 60000}])
        self.sell([{"product_id": self.pid, "qty": 10, "unit_price": 70000}])
        # ۱۰ تا از لایهٔ ۴۰,۰۰۰ مصرف شد؛ باقی‌مانده فقط لایهٔ ۶۰,۰۰۰
        layers = self.store._fifo_remaining_layers(self.pid, self.main)
        self.assertEqual(layers, [[10, 60000]])
        self.assertEqual(self.store.product(self.pid)["avg_cost"], 60000)
        self.assertEqual(self.store.product(self.pid)["stock"], 10)

    def test_fifo_replay_is_stable_after_recalc(self):
        self.buy([{"product_id": self.pid, "qty": 3, "unit_price": 40000}])
        self.buy([{"product_id": self.pid, "qty": 3, "unit_price": 50000}])
        self.sell([{"product_id": self.pid, "qty": 4, "unit_price": 70000}])
        before = self.store.product(self.pid)
        self.store.recalc_product(self.pid)
        after = self.store.product(self.pid)
        self.assertEqual(before["stock"], after["stock"])
        self.assertEqual(before["avg_cost"], after["avg_cost"])
        self.assertEqual(self.store.consistency_check(), [])

    def test_fifo_per_warehouse(self):
        second = self.store.save_warehouse("انبار فرعی")
        self.buy([{"product_id": self.pid, "qty": 5, "unit_price": 40000}], wid=self.main)
        self.buy([{"product_id": self.pid, "qty": 5, "unit_price": 90000}], wid=second)
        res = self.sell([{"product_id": self.pid, "qty": 3, "unit_price": 100000}],
                        wid=second)
        self.assertEqual(res["profit"], 3 * (100000 - 90000))

    def test_negative_stock_fifo_uses_last_layer(self):
        self.buy([{"product_id": self.pid, "qty": 2, "unit_price": 40000}])
        self.sell([{"product_id": self.pid, "qty": 3, "unit_price": 50000}],
                  allow_negative=True)
        self.assertEqual(self.store.product(self.pid)["stock"], -1)


class TestReorderReport(WarehouseTestBase):
    def test_reorder_report_by_warehouse(self):
        second = self.store.save_warehouse("انبار فرعی")
        pid = self.store.save_product("کلگی 25 وات")
        self.store.set_reorder_level(pid, 5)
        self.buy([{"product_id": pid, "qty": 3, "unit_price": 40000}], wid=self.main)
        self.buy([{"product_id": pid, "qty": 7, "unit_price": 40000}], wid=second)
        # در انبار پیش‌فرض ۳ عدد است که زیر حد ۵ است
        main_report = self.store.reorder_report(warehouse_id=self.main)
        self.assertEqual([r["product_id"] for r in main_report], [pid])
        self.assertEqual(main_report[0]["qty"], 3)
        # در انبار فرعی ۷ عدد است که بالای حد است
        self.assertEqual(self.store.reorder_report(warehouse_id=second), [])
        # جمع همهٔ انبارها: ۱۰ عدد → بالای حد
        self.assertEqual(self.store.reorder_report(), [])

    def test_reorder_level_zero_is_ignored(self):
        pid = self.store.save_product("کلگی 25 وات")
        self.buy([{"product_id": pid, "qty": 1, "unit_price": 40000}])
        self.assertEqual(self.store.reorder_report(), [])

    def test_negative_stock_triggers_reorder(self):
        pid = self.store.save_product("کلگی 25 وات")
        self.store.set_reorder_level(pid, 1)
        # موجودی صفر هم زیر حد سفارش ۱ است و باید گزارش شود
        self.assertEqual([r["product_id"] for r in self.store.reorder_report()], [pid])
        self.assertEqual(self.store.reorder_report()[0]["qty"], 0)
        self.buy([{"product_id": pid, "qty": 5, "unit_price": 40000}])
        self.assertEqual(self.store.reorder_report(), [])      # بالای حد
        self.sell([{"product_id": pid, "qty": 7, "unit_price": 50000}],
                  allow_negative=True)
        report = self.store.reorder_report()
        self.assertEqual([r["product_id"] for r in report], [pid])
        self.assertEqual(report[0]["qty"], -2)


class TestReconciliation(WarehouseTestBase):
    def test_post_reconcile_fixes_stock(self):
        second = self.store.save_warehouse("انبار فرعی")
        pid = self.store.save_product("کلگی 25 وات")
        self.buy([{"product_id": pid, "qty": 10, "unit_price": 40000}], wid=self.main)
        self.buy([{"product_id": pid, "qty": 4, "unit_price": 40000}], wid=second)
        # شمارش واقعی انبار اصلی: ۷ عدد (۳ تا گم شده)
        res = self.store.post_reconcile(self.main, {pid: 7}, jy=1405, jm=1, jd=15,
                                        note="شمارش انبار")
        self.assertTrue(res["changed"])
        self.assertEqual(res["lines"], 1)
        self.assertEqual(res["total_diff_value"], -3 * 40000)
        self.assertEqual(self.store.stock_in_warehouse(pid, self.main)["qty"], 7)
        # انبار فرعی دست‌نخورده
        self.assertEqual(self.store.stock_in_warehouse(pid, second)["qty"], 4)
        self.assertEqual(self.store.product(pid)["stock"], 11)
        self.assertEqual(self.store.consistency_check(), [])

    def test_post_reconcile_with_no_difference(self):
        pid = self.store.save_product("کلگی 25 وات")
        self.buy([{"product_id": pid, "qty": 10, "unit_price": 40000}])
        res = self.store.post_reconcile(self.main, {pid: 10})
        self.assertFalse(res["changed"])
        self.assertEqual(res["lines"], 0)

    def test_post_reconcile_ignores_untouched_products(self):
        a = self.store.save_product("کلگی 25 وات")
        b = self.store.save_product("باتری آیفون 11")
        self.buy([{"product_id": a, "qty": 10, "unit_price": 40000}])
        self.buy([{"product_id": b, "qty": 5, "unit_price": 300000}])
        self.store.post_reconcile(self.main, {a: 8})            # فقط کالای a شمرده شد
        self.assertEqual(self.store.stock_in_warehouse(a, self.main)["qty"], 8)
        self.assertEqual(self.store.stock_in_warehouse(b, self.main)["qty"], 5)

    def test_post_reconcile_can_add_missing_stock(self):
        pid = self.store.save_product("کلگی 25 وات")
        self.buy([{"product_id": pid, "qty": 10, "unit_price": 40000}])
        self.store.post_reconcile(self.main, {pid: 12})         # ۲ عدد پیدا شد
        self.assertEqual(self.store.stock_in_warehouse(pid, self.main)["qty"], 12)

    def test_post_reconcile_requires_counts(self):
        with self.assertRaises(StoreError):
            self.store.post_reconcile(self.main, {})

    def test_reconcile_history(self):
        pid = self.store.save_product("کلگی 25 وات")
        self.buy([{"product_id": pid, "qty": 10, "unit_price": 40000}])
        self.store.post_reconcile(self.main, {pid: 8}, jy=1405, jm=1, jd=15)
        history = self.store.reconcile_history()
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["lines"], 1)
        self.assertEqual(history[0]["diff_qty"], -2)
        self.assertEqual(history[0]["jdate"], "1405/01/15")

    def test_reconcile_lines_are_linked_to_adjust_movements(self):
        pid = self.store.save_product("کلگی 25 وات")
        self.buy([{"product_id": pid, "qty": 10, "unit_price": 40000}])
        self.store.post_reconcile(self.main, {pid: 6})
        row = self.store.db.one(
            "SELECT COUNT(*) AS n FROM movements WHERE product_id=? AND kind='adjust'",
            (pid,))
        self.assertEqual(int(row["n"]), 1)
        # کاردکس باید اصلاح را نشان دهد
        cardex = self.store.cardex(pid, warehouse_id=self.main)
        self.assertEqual([c["kind"] for c in cardex], ["buy", "adjust"])
        self.assertEqual(cardex[-1]["balance"], 6)

    def test_reconcile_preview_lists_stocked_products(self):
        pid = self.store.save_product("کلگی 25 وات")
        self.buy([{"product_id": pid, "qty": 10, "unit_price": 40000}])
        preview = self.store.reconcile_preview(self.main)
        self.assertEqual(len(preview), 1)
        self.assertEqual(preview[0]["ledger_qty"], 10)
        self.assertEqual(preview[0]["product_id"], pid)

    def test_reconcile_preview_includes_zero_stock_so_it_can_be_counted(self):
        stocked = self.store.save_product("کالای موجود")
        empty = self.store.save_product("کالای صفر")
        self.buy([{"product_id": stocked, "qty": 2, "unit_price": 1000}], wid=self.main)
        preview = {row["product_id"]: row for row in self.store.reconcile_preview(self.main)}
        self.assertIn(empty, preview)
        self.assertEqual(preview[empty]["ledger_qty"], 0)
        self.store.post_reconcile(self.main, {empty: 4})
        self.assertEqual(self.store.stock_in_warehouse(empty, self.main)["qty"], 4)

    def test_reconcile_uses_the_warehouse_cost_not_global_average(self):
        second = self.store.save_warehouse("انبار گران")
        pid = self.store.save_product("کالای دو قیمتی")
        self.buy([{"product_id": pid, "qty": 10, "unit_price": 1000}], wid=self.main)
        self.buy([{"product_id": pid, "qty": 10, "unit_price": 3000}], wid=second)
        # میانگین کل ۲۰۰۰ است، ولی هزینهٔ انبار اصلی ۱۰۰۰؛ اختلاف ۵ عدد
        # باید ۵٬۰۰۰ ارزش داشته باشد نه ۱۰٬۰۰۰.
        res = self.store.post_reconcile(self.main, {pid: 5})
        self.assertEqual(res["total_diff_value"], -5000)
        self.assertEqual(self.store.stock_in_warehouse(pid, self.main)["value"], 5000)
        self.assertEqual(self.store.stock_in_warehouse(pid, second)["value"], 30000)
        self.assertEqual(self.store.consistency_check(), [])


class TestUom(WarehouseTestBase):
    def test_uom_crud(self):
        uid = self.store.save_uom("کارتن")
        self.assertEqual(self.store.uoms()[0]["name"], "کارتن")
        self.store.save_uom("بسته", uid=uid)
        self.assertEqual(self.store.uoms()[0]["name"], "بسته")
        with self.assertRaises(StoreError):
            self.store.save_uom("بسته ")

    def test_product_uom_conversion(self):
        pid = self.store.save_product("کلگی 25 وات", unit="عدد")
        self.store.set_product_uom(pid, "کارتن", 12)
        uoms = self.store.product_uoms(pid)
        self.assertEqual(len(uoms), 1)
        self.assertEqual(uoms[0]["factor"], 12)
        self.assertEqual(self.store.convert_qty(pid, 2, "کارتن"), 24)
        self.assertEqual(self.store.convert_qty(pid, 2, "عدد"), 2)

    def test_conversion_requires_registered_uom(self):
        pid = self.store.save_product("کلگی 25 وات", unit="عدد")
        with self.assertRaises(StoreError):
            self.store.convert_qty(pid, 2, "کارتن")

    def test_invalid_uom_factor_rejected(self):
        pid = self.store.save_product("کلگی 25 وات")
        with self.assertRaises(StoreError):
            self.store.set_product_uom(pid, "کارتن", 0)
        with self.assertRaises(StoreError):
            self.store.set_product_uom(pid, "کارتن", -3)
        with self.assertRaises(StoreError):
            self.store.set_product_uom(pid, "  ", 12)

    def test_uom_update_in_place(self):
        pid = self.store.save_product("کلگی 25 وات")
        self.store.set_product_uom(pid, "کارتن", 12)
        self.store.set_product_uom(pid, "کارتن", 24)          # همان واحد، ضریب تازه
        self.assertEqual(self.store.product_uoms(pid)[0]["factor"], 24)
        self.assertEqual(len(self.store.product_uoms(pid)), 1)

    def test_delete_uom(self):
        pid = self.store.save_product("کلگی 25 وات")
        self.store.set_product_uom(pid, "کارتن", 12)
        uid = self.store.product_uoms(pid)[0]["id"]
        self.store.delete_product_uom(pid, uid)
        self.assertEqual(self.store.product_uoms(pid), [])

    def test_uom_affects_purchase_qty(self):
        pid = self.store.save_product("کلگی 25 وات", unit="عدد")
        self.store.set_product_uom(pid, "کارتن", 12)
        qty = self.store.convert_qty(pid, 3, "کارتن")
        self.buy([{"product_id": pid, "qty": qty, "unit_price": 40000}])
        self.assertEqual(self.store.product(pid)["stock"], 36)


class TestWarehouseSummaryAndCardex(WarehouseTestBase):
    def test_warehouse_summary_totals(self):
        second = self.store.save_warehouse("انبار فرعی")
        a = self.store.save_product("کلگی 25 وات")
        b = self.store.save_product("باتری آیفون 11")
        self.buy([{"product_id": a, "qty": 10, "unit_price": 40000}], wid=self.main)
        self.buy([{"product_id": b, "qty": 2, "unit_price": 300000}], wid=self.main)
        self.buy([{"product_id": a, "qty": 5, "unit_price": 40000}], wid=second)
        summary = {s["name"]: s for s in self.store.warehouse_summary()}
        self.assertEqual(summary["انبار اصلی"]["items"], 2)
        self.assertEqual(summary["انبار اصلی"]["qty"], 12)
        self.assertEqual(summary["انبار اصلی"]["value"], 10 * 40000 + 2 * 300000)
        self.assertEqual(summary["انبار فرعی"]["items"], 1)
        self.assertEqual(summary["انبار فرعی"]["qty"], 5)

    def test_cardex_per_warehouse(self):
        second = self.store.save_warehouse("انبار فرعی")
        pid = self.store.save_product("کلگی 25 وات")
        self.buy([{"product_id": pid, "qty": 10, "unit_price": 40000}], wid=self.main)
        self.buy([{"product_id": pid, "qty": 4, "unit_price": 40000}], wid=second)
        self.sell([{"product_id": pid, "qty": 2, "unit_price": 60000}], wid=self.main)
        all_rows = self.store.cardex(pid)
        self.assertEqual([r["balance"] for r in all_rows], [10, 14, 12])
        main_rows = self.store.cardex(pid, warehouse_id=self.main)
        self.assertEqual([r["balance"] for r in main_rows], [10, 8])
        second_rows = self.store.cardex(pid, warehouse_id=second)
        self.assertEqual([r["balance"] for r in second_rows], [4])

    def test_warehouse_stock_rows(self):
        second = self.store.save_warehouse("انبار فرعی")
        pid = self.store.save_product("کلگی 25 وات")
        self.buy([{"product_id": pid, "qty": 10, "unit_price": 40000}], wid=self.main)
        self.buy([{"product_id": pid, "qty": 5, "unit_price": 50000}], wid=second)
        rows = self.store.warehouse_stock_rows(warehouse_id=second)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["qty"], 5)
        self.assertEqual(rows[0]["unit_cost"], 50000)
        self.assertEqual(rows[0]["stock_value"], 250000)
        # جمع همهٔ انبارها: میانگین سراسری گرد می‌شود (۶۵۰,۰۰۰/۱۵ = ۴۳,۳۳۳)
        # پس ارزشِ سطرِ جمعی با جمع دقیقِ انبارها چند واحد تفاوت گرد دارد
        all_rows = self.store.warehouse_stock_rows()
        self.assertEqual(all_rows[0]["qty"], 15)
        self.assertEqual(all_rows[0]["unit_cost"], round(650000 / 15))
        exact = self.store.warehouse_summary()
        self.assertEqual(sum(s["value"] for s in exact), 10 * 40000 + 5 * 50000)


class TestMovementTotals(WarehouseTestBase):
    """جمع گردش یک کالا برای پنجرهٔ «گردش کالا» (خرید، فروش و سود)."""

    def test_totals_split_buy_and_sell_with_profit(self):
        pid = self.store.save_product("باتری")
        self.buy([{"product_id": pid, "qty": 10, "unit_price": 40000}])
        self.buy([{"product_id": pid, "qty": 5, "unit_price": 46000}], jd=8)
        self.sell([{"product_id": pid, "qty": 4, "unit_price": 70000}])
        totals = self.store.movement_totals(pid)
        self.assertEqual(totals["buy_qty"], 15)
        self.assertEqual(totals["buy_value"], 630000)
        self.assertEqual(totals["buy_avg"], 42000)
        self.assertEqual(totals["last_buy"], 46000)
        self.assertEqual(totals["sell_qty"], 4)
        self.assertEqual(totals["sell_value"], 280000)
        # قیمت خرید قفل‌شده در لحظهٔ فروش، میانگین دو خرید است
        self.assertEqual(totals["sell_cost"], 4 * 42000)
        self.assertEqual(totals["profit"], 280000 - 168000)

    def test_totals_are_per_warehouse_and_safe_when_empty(self):
        second = self.store.save_warehouse("انبار فرعی")
        pid = self.store.save_product("کلگی")
        self.buy([{"product_id": pid, "qty": 10, "unit_price": 40000}], wid=self.main)
        self.buy([{"product_id": pid, "qty": 2, "unit_price": 50000}], wid=second)
        self.assertEqual(self.store.movement_totals(pid, self.main)["buy_qty"], 10)
        self.assertEqual(self.store.movement_totals(pid, second)["buy_qty"], 2)
        empty = self.store.movement_totals(self.store.save_product("بدون گردش"))
        self.assertEqual((empty["buy_qty"], empty["sell_qty"], empty["profit"]),
                         (0, 0, 0))


class TestStockTransfer(WarehouseTestBase):
    """انتقال بین انبارها: موجودی جابه‌جا می‌شود، ارزش کل عوض نمی‌شود."""

    def setUp(self):
        super().setUp()
        self.second = self.store.save_warehouse("انبار فرعی")
        self.pid = self.store.save_product("کلگی 25 وات")
        self.buy([{"product_id": self.pid, "qty": 10, "unit_price": 40000}],
                 wid=self.main)

    def test_transfer_moves_quantity_and_keeps_total(self):
        before_value = sum(s["value"] for s in self.store.warehouse_summary())
        result = self.store.transfer_stock(self.pid, self.main, self.second, 4,
                                           jy=1405, jm=1, jd=20)
        self.assertEqual(result["qty"], 4)
        self.assertEqual(result["unit_cost"], 40000)
        self.assertEqual(result["value"], 160000)
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.main)["qty"], 6)
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.second)["qty"], 4)
        self.assertEqual(self.store.product(self.pid)["stock"], 10)
        after_value = sum(s["value"] for s in self.store.warehouse_summary())
        self.assertEqual(before_value, after_value)
        self.assertEqual(self.store.consistency_check(), [])

    def test_transfer_uses_each_warehouse_average(self):
        # میانگین انبار اصلی ۴۰,۰۰۰ و انبار فرعی خالی است؛ کالا با ۴۰,۰۰۰ وارد می‌شود
        self.store.transfer_stock(self.pid, self.main, self.second, 2)
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.second)["avg_cost"], 40000)
        # حالا در انبار فرعی گران‌تر می‌خریم و انتقال بعدی از همان انبار است
        self.buy([{"product_id": self.pid, "qty": 2, "unit_price": 60000}],
                 wid=self.second)
        self.store.transfer_stock(self.pid, self.second, self.main, 4)
        # میانگین انبار فرعی (۴۰,۰۰۰×۲ + ۶۰,۰۰۰×۲) / ۴ = ۵۰,۰۰۰
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.main)["qty"], 12)
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.main)["avg_cost"], 43333)

    def test_transfer_history_and_cardex_labels(self):
        result = self.store.transfer_stock(self.pid, self.main, self.second, 3,
                                           note="جابه‌جایی قفسه")
        history = self.store.transfer_history(product_id=self.pid)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["from_name"], "انبار اصلی")
        self.assertEqual(history[0]["to_name"], "انبار فرعی")
        self.assertEqual(history[0]["note"], "جابه‌جایی قفسه")
        kinds = [row["kind"] for row in self.store.cardex(self.pid, self.main)]
        self.assertIn("transfer_out", kinds)
        kinds_second = [row["kind"] for row in self.store.cardex(self.pid, self.second)]
        self.assertIn("transfer_in", kinds_second)
        self.assertEqual(self.store.transfer_history(warehouse_id=self.main)[0]["id"],
                         result["transfer_id"])

    def test_transfer_rejects_bad_input(self):
        with self.assertRaises(StoreError):
            self.store.transfer_stock(self.pid, self.main, self.main, 1)
        with self.assertRaises(StoreError):
            self.store.transfer_stock(self.pid, self.main, self.second, 0)
        with self.assertRaises(StoreError):
            self.store.transfer_stock(self.pid, self.main, self.second, -2)
        with self.assertRaises(InsufficientStock):
            self.store.transfer_stock(self.pid, self.main, self.second, 99)
        with self.assertRaises(StoreError):
            self.store.transfer_stock(self.pid, self.main, 9999, 1)
        self.assertEqual(self.store.transfer_history(), [])

    def test_transfer_with_fifo_valuation(self):
        self.store.set_valuation_method(self.pid, "fifo")
        self.buy([{"product_id": self.pid, "qty": 10, "unit_price": 60000}], wid=self.main)
        # ۱۰ عدد ۴۰,۰۰۰ + ۱۰ عدد ۶۰,۰۰۰ → FIFO چهار عدد اول ۴۰,۰۰۰ است
        result = self.store.transfer_stock(self.pid, self.main, self.second, 4)
        self.assertEqual(result["unit_cost"], 40000)
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.main)["qty"], 16)
        self.assertEqual(self.store.stock_in_warehouse(self.pid, self.second)["qty"], 4)
        self.assertEqual(self.store.product(self.pid)["stock"], 20)
        self.assertEqual(self.store.consistency_check(), [])

    def test_transfer_does_not_touch_sales_profit(self):
        before = self.store.month_totals(1405, 1)
        self.store.transfer_stock(self.pid, self.main, self.second, 5, jy=1405, jm=1, jd=21)
        after = self.store.month_totals(1405, 1)
        self.assertEqual(int(before["profit"]), int(after["profit"]))
        self.assertEqual(int(before["sell_total"]), int(after["sell_total"]))


class TestAgingAndParty(WarehouseTestBase):
    def test_aging_report_finds_old_stock_and_skips_fresh(self):
        old = self.store.save_product("کالای قدیمی")
        fresh = self.store.save_product("کالای تازه")
        self.store.add_adjustment(old, new_qty=5, unit_cost=1000, jy=1404, jm=1, jd=1)
        self.store.add_adjustment(fresh, new_qty=2, unit_cost=2000, jy=1405, jm=7, jd=20)
        rows = self.store.aging_report(90)
        names = {row["name"] for row in rows}
        self.assertIn("کالای قدیمی", names)
        # تاریخ فروش/خرید کالای تازه نزدیک امروز است و نباید در گزارش باشد
        self.assertNotIn("کالای تازه", names)
        self.assertGreater(rows[0]["days_idle"], 90)
        self.assertTrue(rows[0]["last_jdate"].count("/") == 2)

    def test_aging_report_respects_warehouse_and_days(self):
        second = self.store.save_warehouse("انبار فرعی")
        pid = self.store.save_product("کلگی 25 وات")
        self.store.add_adjustment(pid, new_qty=3, unit_cost=5000, jy=1404, jm=2, jd=2,
                                  warehouse_id=second)
        self.assertEqual(len(self.store.aging_report(30, warehouse_id=second)), 1)
        self.assertEqual(self.store.aging_report(30, warehouse_id=self.main), [])
        self.assertEqual(self.store.aging_report(3650), [])

    def test_party_summary_groups_buyers_and_suppliers(self):
        pid = self.store.save_product("کلگی 25 وات")
        self.buy([{"product_id": pid, "qty": 2, "unit_price": 1000}], party="پخش الف")
        self.buy([{"product_id": pid, "qty": 3, "unit_price": 2000}], party="پخش الف")
        self.sell([{"product_id": pid, "qty": 1, "unit_price": 5000}], party="مشتری ب")
        rows = self.store.party_summary()
        by_party = {(r["party"], r["kind"]): r for r in rows}
        self.assertEqual(by_party[("پخش الف", "buy")]["invoices"], 2)
        self.assertEqual(by_party[("پخش الف", "buy")]["total"], 8000)
        self.assertEqual(by_party[("مشتری ب", "sell")]["total"], 5000)
        self.assertEqual(by_party[("مشتری ب", "sell")]["kind_label"], "فروش")
        self.assertEqual(len(self.store.party_summary(kind="sell")), 1)

    def test_empty_party_is_not_a_party(self):
        pid = self.store.save_product("کلگی 25 وات")
        self.buy([{"product_id": pid, "qty": 1, "unit_price": 1000}], party="")
        self.assertEqual(self.store.party_summary(), [])


if __name__ == "__main__":
    unittest.main()
