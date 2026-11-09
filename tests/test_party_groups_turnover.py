"""آزمون گروه طرف حساب و گزارش گردش موجودی (ویژگی‌های تازهٔ ۱.۱۴.۰).

این دو قابلیت از پروژهٔ FreeAmir الگو گرفته‌اند: دسته‌بندی مشتریان/تأمین‌کنندگان
در گروه‌ها و گزارشی که کالاهای کم‌گردش و راکد (سرمایهٔ خواب‌رفته) را نشان می‌دهد.
"""

from __future__ import annotations

import csv
import shutil
import tempfile
import unittest
from pathlib import Path

from amirhesab.core import jalali
from amirhesab.core.services import Store


class BaseStoreTest(unittest.TestCase):
    """یک فروشگاه آزمون با دو کالا، یک خرید و یک فروش."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-turnover-"))
        self.store = Store(self.tmp / "test.db", auto_backup=False)
        self.jy, self.jm, self.jd = jalali.today()
        self.store.add_purchase([
            {"name": "کالای گردش", "category": "دستهٔ الف", "qty": 10,
             "unit_price": 45000},
            {"name": "کالای راکد", "category": "دستهٔ ب", "qty": 2,
             "unit_price": 10000},
        ], self.jy, self.jm, self.jd, party="تأمین‌کنندهٔ آزمون")
        self.gardesh = int(self.store.find_product("کالای گردش")["id"])
        self.rakd = int(self.store.find_product("کالای راکد")["id"])
        self.store.add_sale([{"product_id": self.gardesh, "qty": 3,
                              "unit_price": 60000}],
                            self.jy, self.jm, self.jd, party="مشتری آزمون")

    def tearDown(self):
        try:
            self.store.close()
        except Exception:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)


class PartyGroupTest(BaseStoreTest):
    def test_group_is_saved_and_listed(self):
        party = self.store.save_party("مشتری همکار", party_group="همکار")
        self.assertEqual(party["party_group"], "همکار")
        self.assertIn("همکار", self.store.party_groups())

    def test_group_filter_and_update(self):
        first = self.store.save_party("مشتری الف", party_group="همکار")
        self.store.save_party("مشتری ب", party_group="عمده")
        self.assertEqual([p["name"] for p in self.store.parties(group="همکار")],
                         ["مشتری الف"])
        self.store.save_party("مشتری الف", party_id=int(first["id"]),
                             party_group="عمده")
        self.assertEqual([p["name"] for p in self.store.parties(group="همکار")], [])
        self.assertEqual(len(self.store.parties(group="عمده")), 2)
        self.assertEqual(self.store.party(int(first["id"]))["party_group"], "عمده")

    def test_groups_are_unique_and_sorted(self):
        self.store.save_party("مشتری ۱", party_group="همکار")
        self.store.save_party("مشتری ۲", party_group="همکار")
        self.store.save_party("مشتری ۳", party_group="")
        self.store.save_party("مشتری ۴", party_group="آزمایشی")
        self.assertEqual(self.store.party_groups(), ["آزمایشی", "همکار"])

    def test_csv_has_group_column(self):
        self.store.save_party("مشتری همکار", party_group="همکار")
        rows = self.store.party_balances()
        group_of = {str(p["norm"]): str(p.get("party_group") or "")
                    for p in self.store.parties(include_archived=True)}
        for row in rows:
            row["party_group"] = group_of.get(str(row["norm"]), "")
        path = self.store.export_parties_csv(self.tmp / "parties.csv", rows)
        text = path.read_text(encoding="utf-8-sig")
        header = text.splitlines()[0]
        self.assertIn("گروه", header)
        self.assertIn("همکار", text)


class InventoryTurnoverTest(BaseStoreTest):
    def _row(self, name):
        return next(r for r in self.store.inventory_turnover() if r["name"] == name)

    def test_sold_stock_and_profit(self):
        row = self._row("کالای گردش")
        self.assertEqual(row["sold"], 3)
        self.assertEqual(row["bought"], 10)
        self.assertEqual(row["stock"], 7)
        self.assertEqual(row["sell_total"], 180000)
        self.assertEqual(row["profit"], 45000)
        self.assertEqual(row["days_idle"], 0)

    def test_never_sold_product_comes_first(self):
        rows = self.store.inventory_turnover()
        self.assertEqual(rows[0]["name"], "کالای راکد")
        self.assertIsNone(rows[0]["days_idle"])
        self.assertEqual(rows[0]["sold"], 0)
        self.assertEqual(rows[0]["turnover"], 0)

    def test_period_filter_limits_sales(self):
        other_month = self.jm % 12 + 1
        rows = self.store.inventory_turnover(jy=self.jy, jm=other_month)
        row = next(r for r in rows if r["name"] == "کالای گردش")
        self.assertEqual(row["sold"], 0)
        # «آخرین فروش» و روزهای بی‌حرکتی عمداً همه‌زمانی‌اند؛ بازه فقط تعداد
        # فروش همان دوره را محدود می‌کند.
        self.assertNotEqual(row["last_sale"], "")
        self.assertEqual(row["days_idle"], 0)

    def test_archived_products_are_hidden(self):
        self.store.set_archived(self.rakd, True)
        names = [r["name"] for r in self.store.inventory_turnover()]
        self.assertNotIn("کالای راکد", names)

    def test_export_csv(self):
        path = self.store.export_turnover_csv(self.tmp / "turnover.csv")
        with path.open(encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.reader(fh))
        self.assertIn("کالا", rows[0])
        names = [r[0] for r in rows[1:]]
        self.assertIn("کالای گردش", names)


if __name__ == "__main__":
    unittest.main()
