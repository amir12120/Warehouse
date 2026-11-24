"""کنترل و هماهنگ‌سازی سود فروش با دفتر خرید.

سناریوی واقعی: فاکتور خرید ثبت می‌شود، بعد فاکتور فروش، بعد قیمت خرید همان
کالا در فاکتور خرید کم می‌شود. سود فروش باید با بهای تازه اصلاح شود.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core.services import Store  # noqa: E402


class ProfitSyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-profit-"))
        self.store = Store(self.tmp / "test.db", auto_backup=False)

    def tearDown(self):
        self.store.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------ کمکی‌ها
    def buy(self, qty, price, jd=1, party="تأمین‌کننده"):
        return self.store.add_purchase(
            [{"product_id": self.pid(), "qty": qty, "unit_price": price}]
            if self.store.find_product("کالای آزمون") else
            [{"name": "کالای آزمون", "qty": qty, "unit_price": price}],
            1405, 1, jd, party=party)

    def pid(self):
        product = self.store.find_product("کالای آزمون")
        return int(product["id"]) if product else 0

    def sell(self, qty, price, jd=2, party="مشتری"):
        return self.store.add_sale(
            [{"product_id": self.pid(), "qty": qty, "unit_price": price}],
            1405, 1, jd, party=party)

    def edit_buy(self, invoice_id, qty, price):
        self.store.update_invoice(
            int(invoice_id),
            [{"product_id": self.pid(), "qty": qty, "unit_price": price}],
            1405, 1, 1, party="تأمین‌کننده")

    def invoice(self, invoice_id):
        return self.store.invoice(int(invoice_id))

    def line(self, invoice_id):
        return self.store.invoice_lines(int(invoice_id))[0]

    # ------------------------------------------------------------ تست‌ها
    def test_editing_buy_price_resyncs_the_sale_profit(self):
        buy_invoice = self.buy(10, 100000)
        sale = self.sell(2, 150000)
        self.assertEqual(int(self.invoice(sale["invoice_id"])["profit"]), 100000)

        self.edit_buy(buy_invoice["invoice_id"], 10, 80000)

        invoice = self.invoice(sale["invoice_id"])
        self.assertEqual(int(invoice["total_cost"]), 160000)
        self.assertEqual(int(invoice["profit"]), 140000)
        self.assertEqual(int(self.line(sale["invoice_id"])["unit_cost"]), 80000)
        self.assertEqual(int(self.store.month_totals(1405, 1)["profit"]), 140000)
        self.assertEqual(self.store.consistency_check(), [])
        self.assertEqual(self.store.sale_cost_drift(), [])

    def test_raising_the_buy_price_lowers_the_profit(self):
        buy_invoice = self.buy(10, 100000)
        sale = self.sell(2, 150000)
        self.edit_buy(buy_invoice["invoice_id"], 10, 120000)
        self.assertEqual(int(self.invoice(sale["invoice_id"])["profit"]), 60000)
        self.assertEqual(int(self.invoice(sale["invoice_id"])["total_cost"]), 240000)

    def test_editing_the_buy_invoice_keeps_the_ledger_order(self):
        buy_invoice = self.buy(10, 100000)
        self.sell(2, 150000)
        self.edit_buy(buy_invoice["invoice_id"], 10, 90000)
        rows = [dict(r) for r in self.store.db.query(
            "SELECT kind, unit_price FROM movements ORDER BY id")]
        self.assertEqual([row["kind"] for row in rows], ["buy", "sell"])
        self.assertEqual(int(rows[0]["unit_price"]), 90000)

    def test_editing_the_buy_quantity_resyncs_the_profit(self):
        buy_invoice = self.buy(10, 100000)
        sale = self.sell(4, 150000)
        self.assertEqual(int(self.invoice(sale["invoice_id"])["profit"]), 200000)

        self.edit_buy(buy_invoice["invoice_id"], 6, 100000)

        self.assertEqual(int(self.invoice(sale["invoice_id"])["profit"]), 200000)
        self.assertEqual(int(self.store.product(self.pid())["stock"]), 2)
        self.assertEqual(self.store.consistency_check(), [])
        self.assertEqual(self.store.sale_cost_drift(), [])

    def test_fifo_purchase_edit_revalues_the_sale(self):
        first_buy = self.buy(10, 100000)
        self.store.set_valuation_method(self.pid(), "fifo")
        self.buy(10, 200000, jd=2)
        sale = self.sell(5, 250000, jd=3)
        self.assertEqual(int(self.invoice(sale["invoice_id"])["total_cost"]), 500000)
        self.assertEqual(int(self.invoice(sale["invoice_id"])["profit"]), 750000)

        self.edit_buy(first_buy["invoice_id"], 10, 50000)

        self.assertEqual(int(self.invoice(sale["invoice_id"])["total_cost"]), 250000)
        self.assertEqual(int(self.invoice(sale["invoice_id"])["profit"]), 1000000)
        self.assertEqual(self.store.sale_cost_drift(), [])

    def test_same_product_lines_keep_their_own_fifo_cost(self):
        self.store.add_purchase([{"name": "کالای آزمون", "qty": 10, "unit_price": 100000}],
                                1405, 1, 1)
        self.store.set_valuation_method(self.pid(), "fifo")
        self.store.add_purchase([{"product_id": self.pid(), "qty": 10,
                                  "unit_price": 300000}], 1405, 1, 2)
        sale = self.store.add_sale(
            [{"product_id": self.pid(), "qty": 10, "unit_price": 500000},
             {"product_id": self.pid(), "qty": 4, "unit_price": 500000}], 1405, 1, 3)
        costs = [int(line["unit_cost"]) for line in self.store.invoice_lines(sale["invoice_id"])]
        self.assertEqual(costs, [100000, 300000])
        self.assertEqual(self.store.sale_cost_drift(), [])

    def test_sell_return_follows_the_new_cost(self):
        buy_invoice = self.buy(10, 100000)
        sale = self.sell(4, 150000)
        sell_return = self.store.add_return(
            "sell_return", [{"product_id": self.pid(), "qty": 1, "unit_price": 150000}],
            1405, 1, 3, party="مشتری", original_invoice_id=sale["invoice_id"])
        self.assertEqual(int(self.store.return_doc(sell_return["return_id"])["profit"]), -50000)

        self.edit_buy(buy_invoice["invoice_id"], 10, 70000)

        self.assertEqual(int(self.invoice(sale["invoice_id"])["profit"]), 320000)
        self.assertEqual(int(self.store.return_doc(sell_return["return_id"])["profit"]), -80000)
        self.assertEqual(self.store.consistency_check(), [])
        self.assertEqual(self.store.sale_cost_drift(), [])

    def test_editing_a_sale_invoice_uses_the_historical_cost(self):
        self.buy(10, 100000)
        sale = self.sell(5, 200000)
        self.buy(10, 300000, jd=3)
        self.assertEqual(int(self.store.product(self.pid())["avg_cost"]), 233333)

        self.store.update_invoice(
            int(sale["invoice_id"]),
            [{"product_id": self.pid(), "qty": 6, "unit_price": 200000}], 1405, 1, 2)

        self.assertEqual(int(self.line(sale["invoice_id"])["unit_cost"]), 100000)
        self.assertEqual(int(self.invoice(sale["invoice_id"])["profit"]), 600000)
        self.assertEqual(self.store.sale_cost_drift(), [])

    def test_deleting_a_buy_invoice_resyncs_the_sale(self):
        buy_invoice = self.buy(5, 100000)
        sale = self.sell(2, 150000)
        self.store.delete_invoice(buy_invoice["invoice_id"])
        invoice = self.invoice(sale["invoice_id"])
        self.assertEqual(int(invoice["total_cost"]), 0)
        self.assertEqual(int(invoice["profit"]), 300000)
        self.assertEqual(self.store.sale_cost_drift(), [])
        self.assertEqual(self.store.consistency_check(), [])

    def test_control_reports_and_repairs_a_stale_line(self):
        self.buy(10, 100000)
        sale = self.sell(2, 150000)
        self.store.db.execute(
            "UPDATE invoice_lines SET unit_cost=?, profit=? WHERE invoice_id=?",
            (1, (150000 - 1) * 2, int(sale["invoice_id"])))

        drift = self.store.sale_cost_drift()
        self.assertEqual(len(drift), 1)
        self.assertEqual(int(drift[0]["old_cost"]), 1)
        self.assertEqual(int(drift[0]["unit_cost"]), 100000)
        self.assertTrue(any("سود فاکتور" in problem
                            for problem in self.store.consistency_check()))

        report = self.store.sync_sale_costs(apply=False)
        self.assertEqual(report["lines"], 1)
        self.assertEqual(int(self.line(sale["invoice_id"])["unit_cost"]), 1)   # بدون تغییر

        result = self.store.sync_sale_costs()
        self.assertEqual(int(result["lines"]), 1)
        self.assertEqual(int(self.line(sale["invoice_id"])["unit_cost"]), 100000)
        self.assertEqual(int(self.invoice(sale["invoice_id"])["profit"]), 100000)
        self.assertEqual(self.store.sale_cost_drift(), [])
        self.assertEqual(self.store.consistency_check(), [])

    def test_opening_the_program_repairs_a_stale_line(self):
        self.buy(10, 100000)
        sale = self.sell(2, 150000)
        self.store.db.execute(
            "UPDATE invoice_lines SET unit_cost=1 WHERE invoice_id=?",
            (int(sale["invoice_id"]),))
        path = self.store.db.path
        self.store.close()

        reopened = Store(path, auto_backup=False)
        try:
            self.assertEqual(int(reopened.invoice_lines(sale["invoice_id"])[0]["unit_cost"]),
                             100000)
            self.assertEqual(reopened.sale_cost_drift(), [])
        finally:
            reopened.close()
        # برای tearDown یک اتصال باز نگه می‌داریم
        self.store = Store(path, auto_backup=False, auto_repair=False)


if __name__ == "__main__":
    unittest.main()
