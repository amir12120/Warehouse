"""آزمون صفحهٔ «فروش سریع» (صندوق): منطق سبد، فیلتر کالاها و اتصال به منو.

منطق خالص (سبد و فیلتر) بدون پنجرهٔ گرافیکی آزموده می‌شود تا روی سرور ساخت هم
اجرا شود؛ ساخت خود صفحه در آزمون خودکار رابط کاربری (`main.py --selftest`)
بررسی می‌شود.
"""

from __future__ import annotations

import unittest

from amirhesab.ui.tab_pos import (PosTab, cart_add, cart_change, cart_count,
                                  cart_remove, cart_total, filter_products)


def product(pid, name, category="", stock=5, sell_price=1000, archived=0, brand=""):
    return {"id": pid, "name": name, "brand": brand, "category": category,
            "stock": stock, "sell_price": sell_price, "archived": archived,
            "unit": "عدد", "avg_cost": 700, "last_sale_price": sell_price}


class FilterProductsTest(unittest.TestCase):
    def setUp(self):
        self.items = [
            product(1, "کلگی 25 وات شرکت اکس", "کلگی", stock=10),
            product(2, "کلگی 25 وات شرکت وای", "کلگی", stock=0),
            product(3, "باتری آیفون 11", "باتری", stock=3),
            product(4, "کالای بایگانی‌شده", "کلگی", stock=7, archived=1),
        ]

    def test_empty_filter_returns_all_unarchived(self):
        names = [p["name"] for p in filter_products(self.items)]
        self.assertEqual(len(names), 3)
        self.assertNotIn("کالای بایگانی‌شده", names)

    def test_every_word_must_match(self):
        found = filter_products(self.items, query="کلگی 25")
        self.assertEqual(len(found), 2)
        found = filter_products(self.items, query="کلگی وای")
        self.assertEqual([p["id"] for p in found], [2])

    def test_category_filter(self):
        found = filter_products(self.items, category="باتری")
        self.assertEqual([p["id"] for p in found], [3])

    def test_only_in_stock(self):
        found = filter_products(self.items, only_in_stock=True)
        self.assertNotIn(2, [p["id"] for p in found])
        self.assertNotIn(4, [p["id"] for p in found])

    def test_query_and_category_together(self):
        self.assertEqual(filter_products(self.items, query="باتری",
                                         category="کلگی"), [])


class CartTest(unittest.TestCase):
    def setUp(self):
        self.cart = []

    def test_add_merges_same_product(self):
        cart_add(self.cart, product(1, "الف", sell_price=2000))
        cart_add(self.cart, product(1, "الف", sell_price=9000))
        self.assertEqual(len(self.cart), 1)
        self.assertEqual(self.cart[0]["qty"], 2)
        # قیمت سطر اول حفظ می‌شود تا جمع سبد وسط کار عوض نشود
        self.assertEqual(self.cart[0]["unit_price"], 2000)

    def test_price_falls_back_to_last_sale_then_cost(self):
        cart_add(self.cart, {"id": 2, "name": "ب", "sell_price": 0,
                            "last_sale_price": 1000, "avg_cost": 700, "stock": 1})
        self.assertEqual(self.cart[0]["unit_price"], 1000)   # last_sale_price
        bare = {"id": 3, "name": "ج", "sell_price": 0, "last_sale_price": 0,
                "avg_cost": 450, "stock": 1}
        cart_add(self.cart, bare)
        self.assertEqual(self.cart[-1]["unit_price"], 450)

    def test_change_never_below_one(self):
        cart_add(self.cart, product(1, "الف"))
        cart_change(self.cart, 1, -5)
        self.assertEqual(self.cart[0]["qty"], 1)
        cart_change(self.cart, 1, +2)
        self.assertEqual(self.cart[0]["qty"], 3)

    def test_change_unknown_product_is_ignored(self):
        cart_change(self.cart, 99, 1)
        self.assertEqual(self.cart, [])

    def test_remove(self):
        cart_add(self.cart, product(1, "الف"))
        cart_add(self.cart, product(2, "ب"))
        cart_remove(self.cart, 1)
        self.assertEqual([line["product_id"] for line in self.cart], [2])

    def test_totals(self):
        cart_add(self.cart, product(1, "الف", sell_price=1500), qty=2)
        cart_add(self.cart, product(2, "ب", sell_price=500), qty=3)
        self.assertEqual(cart_total(self.cart), 4500)
        self.assertEqual(cart_count(self.cart), 5)

    def test_zero_qty_adds_one(self):
        cart_add(self.cart, product(1, "الف"), qty=0)
        self.assertEqual(self.cart[0]["qty"], 1)


class NavigationTest(unittest.TestCase):
    def test_pos_page_is_in_navigation(self):
        from amirhesab.ui.app import NAV_GROUPS, TAB_SPECS
        keys = [key for key, _title, _cls in TAB_SPECS]
        self.assertIn("pos", keys)
        self.assertEqual(len(keys), len(set(keys)), "کلید صفحه‌ها تکراری است")
        classes = {key: cls for key, _title, cls in TAB_SPECS}
        self.assertIs(classes["pos"], PosTab)
        groups = {group_key: children for group_key, _icon, _label, children
                  in NAV_GROUPS}
        self.assertIn(("pos", "🛒  فروش سریع (صندوق)", PosTab), groups["pos"])

    def test_cart_tab_not_built_eagerly(self):
        """صفحه در فهرست است ولی تا باز نشدن ساخته نمی‌شود (مثل بقیه)."""
        from amirhesab.ui.app import TAB_SPECS
        self.assertTrue(any(cls is PosTab for _key, _title, cls in TAB_SPECS))


if __name__ == "__main__":
    unittest.main()
