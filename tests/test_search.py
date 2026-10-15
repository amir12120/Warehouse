"""تست موتور پیشنهاد کالا — دقیقاً همان مثال‌های کاربر."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core.ptext import normalize  # noqa: E402
from amirhesab.core.search import find_by_norm, has_exact, search_products  # noqa: E402


def P(pid, name, brand="", category="", stock=0, avg_cost=0, last=0):
    return {
        "id": pid, "name": name, "norm": normalize(name), "brand": brand,
        "category": category, "stock": stock, "avg_cost": avg_cost,
        "last_buy_price": last, "archived": 0,
    }


PRODUCTS = [
    P(1, "کلگی 25 وات شرکت ایکس", "شرکت ایکس", "کلگی", stock=5, last=45000),
    P(2, "کلگی 25 وات شرکت وای", "شرکت وای", "کلگی", stock=9, last=52000),
    P(3, "کلگی 18 وات شرکت ایکس", "شرکت ایکس", "کلگی", stock=3, last=38000),
    P(4, "کلگی 45 وات", "", "کلگی", stock=0, last=61000),
    P(5, "باتری آیفون 11", "اپل", "باتری", stock=12, last=320000),
    P(6, "کلگی ۲۵ وات شرکت زد", "شرکت زد", "کلگی", stock=2, last=47000),
]


class TestSearch(unittest.TestCase):
    def test_single_word_lists_all(self):
        names = [r["product"]["name"] for r in search_products(PRODUCTS, "کلگی")]
        self.assertEqual(len(names), 5)
        self.assertIn("کلگی 45 وات", names)
        self.assertNotIn("باتری آیفون 11", names)

    def test_two_words_across_companies(self):
        names = [r["product"]["name"] for r in search_products(PRODUCTS, "25 وات")]
        self.assertIn("کلگی 25 وات شرکت ایکس", names)
        self.assertIn("کلگی 25 وات شرکت وای", names)
        self.assertIn("کلگی ۲۵ وات شرکت زد", names)
        self.assertNotIn("کلگی 18 وات شرکت ایکس", names)

    def test_watt_written_as_w(self):
        names = [r["product"]["name"] for r in search_products(PRODUCTS, "25W")]
        self.assertEqual(len(names), 3)

    def test_full_name_picks_exact(self):
        res = search_products(PRODUCTS, "کلگی 25 وات شرکت ایکس")
        self.assertTrue(res)
        self.assertTrue(res[0]["exact"])
        self.assertEqual(res[0]["product"]["id"], 1)

    def test_new_product_not_found(self):
        res = search_products(PRODUCTS, "کلگی 25 وات شرکت ماکان")
        self.assertEqual(res, [])
        self.assertFalse(has_exact(PRODUCTS, "کلگی 25 وات شرکت ماکان"))

    def test_exact_with_different_digits(self):
        self.assertTrue(has_exact(PRODUCTS, "کلگی ۲۵ وات شرکت ایکس"))
        self.assertTrue(has_exact(PRODUCTS, "کلگی 25 وات شرکت ایکس"))
        self.assertIs(find_by_norm(PRODUCTS, "کلگی ۲۵ وات شرکت ایکس")["id"], 1)

    def test_empty_query(self):
        self.assertEqual(search_products(PRODUCTS, ""), [])
        self.assertEqual(search_products(PRODUCTS, "   "), [])

    def test_ordering_prefers_phrase_match(self):
        res = search_products(PRODUCTS, "کلگی 25")
        self.assertTrue(res[0]["product"]["name"].startswith("کلگی 25"))
        # کالای «کلگی 18 وات» نباید بیاید چون ۲۵ ندارد
        self.assertNotIn("کلگی 18 وات شرکت ایکس", [r["product"]["name"] for r in res])


if __name__ == "__main__":
    unittest.main()
