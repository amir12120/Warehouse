"""گزارش بازهٔ دلخواه: جمع‌ها، سرفصل هزینه‌ها، ماه‌ها و برگهٔ چاپی."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core import jalali, printing  # noqa: E402
from amirhesab.core.services import Store  # noqa: E402
from amirhesab.ui.theme import Fmt  # noqa: E402


class PeriodReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-period-"))
        self.store = Store(self.tmp / "p.db", auto_backup=False)
        self.fmt = Fmt(self.store)
        self.store.save_product("کالای الف")
        self.pid = int(self.store.find_product("کالای الف")["id"])
        self.store.add_purchase([{"product_id": self.pid, "qty": 10, "unit_price": 1000}],
                                1405, 4, 1, party="تأمین‌کننده")
        self.store.add_sale([{"product_id": self.pid, "qty": 4, "unit_price": 2000}],
                            1405, 4, 10, party="مشتری الف")
        self.store.add_sale([{"product_id": self.pid, "qty": 3, "unit_price": 2500}],
                            1405, 5, 5, party="مشتری ب")
        self.store.add_cash_entry("expense", "قبض برق", 5000, 1405, 4, 12, category="قبض")
        self.store.add_cash_entry("expense", "اجاره مغازه", 20000, 1405, 4, 15,
                                  category="اجاره مغازه")
        self.store.add_cash_entry("service", "تعمیر گوشی", 8000, 1405, 5, 2,
                                  category="تعمیرات")

    def tearDown(self):
        self.store.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _month_report(self, jm):
        return self.store.period_report(*jalali.month_bounds_iso(1405, jm))

    def test_month_totals(self):
        report = self._month_report(4)
        self.assertEqual(report["sell_total"], 8000)
        self.assertEqual(report["sell_count"], 1)
        self.assertEqual(report["gross_profit"], 4000)      # (2000-1000) × 4
        self.assertEqual(report["expense_total"], 25000)
        self.assertEqual(report["expense_count"], 2)
        self.assertEqual(report["service_total"], 0)
        self.assertEqual(report["net_sales"], 8000)
        self.assertEqual(report["net_profit"], 4000 - 25000)

    def test_expenses_grouped_by_category_with_totals(self):
        report = self._month_report(4)
        categories = [item["category"] for item in report["expenses"]]
        self.assertEqual(categories, ["اجاره مغازه", "قبض"])   # از بزرگ به کوچک
        amounts = {item["category"]: item["amount"] for item in report["expenses"]}
        self.assertEqual(amounts["اجاره مغازه"], 20000)
        self.assertEqual(amounts["قبض"], 5000)
        self.assertEqual(sum(amounts.values()), report["expense_total"])
        self.assertEqual(len(report["expense_items"]), 2)

    def test_range_spanning_two_months(self):
        start = jalali.month_bounds_iso(1405, 4)[0]
        end = jalali.month_bounds_iso(1405, 5)[1]
        report = self.store.period_report(start, end)
        self.assertEqual(report["sell_total"], 8000 + 7500)
        self.assertEqual(report["service_total"], 8000)
        self.assertEqual(report["expense_total"], 25000)
        self.assertEqual(len(report["months"]), 2)
        self.assertEqual([item["jmonth"] for item in report["months"]], [4, 5])
        self.assertEqual(report["gross_profit"], 4000 + 4500)
        self.assertEqual(report["net_profit"], 4000 + 4500 + 8000 - 25000)
        self.assertTrue(report["series"])
        sold_days = [day for day in report["series"] if day["sell_total"]]
        self.assertEqual(len(sold_days), 2)

    def test_documents_and_products(self):
        report = self.store.period_report(*jalali.month_bounds_iso(1405, 4))
        # دو فاکتور (یک خرید و یک فروش) + دو هزینه
        self.assertEqual(len(report["documents"]), 4)
        kinds = {doc["kind_label"] for doc in report["documents"]}
        self.assertEqual(kinds, {"فروش", "خرید", "هزینه"})
        self.assertEqual(len(report["products"]), 1)
        self.assertEqual(report["products"][0]["name"], "کالای الف")
        self.assertEqual(report["products"][0]["qty"], 4)

    def test_reversed_bounds_are_normalised(self):
        start, end = jalali.month_bounds_iso(1405, 4)
        report = self.store.period_report(end, start)
        self.assertEqual(report["from_iso"], start)
        self.assertEqual(report["to_iso"], end)

    def test_year_bounds_cover_the_whole_year(self):
        start, end = self.store.year_bounds_iso(1405)
        self.assertEqual(start, jalali.gregorian_str_of(1405, 1, 1))
        last_day = jalali.month_length(1405, 12)
        self.assertEqual(end, jalali.gregorian_str_of(1405, 12, last_day))
        report = self.store.period_report(start, end)
        self.assertEqual(report["sell_total"], 15500)

    def test_long_range_falls_back_to_monthly_series(self):
        report = self.store.period_report("2024-01-01", "2026-12-31")
        self.assertEqual(report["series"], [])
        self.assertTrue(report["months"])

    def test_print_html_has_categories_and_totals(self):
        report = self._month_report(4)
        summary = printing.report_html(report, self.fmt, self.store, detailed=False)
        self.assertIn("اجاره مغازه", summary)
        self.assertIn("جمع کل", summary)
        self.assertIn("اجاره مغازه", printing.report_html(
            report, self.fmt, self.store, detailed=True))
        detailed = printing.report_html(report, self.fmt, self.store, detailed=True)
        self.assertIn("ریز هزینه‌ها بر اساس سرفصل", detailed)
        self.assertIn("فهرست اسناد دوره", detailed)


if __name__ == "__main__":
    unittest.main()
