"""سربرگ همهٔ چاپ‌ها: نام فروشگاه، لوگوی بارگذاری‌شده و نوار اسکرول خوانا."""
from __future__ import annotations

import base64
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core import assets, jalali, printing  # noqa: E402
from amirhesab.core.services import Store, StoreError  # noqa: E402
from amirhesab.ui.theme import Fmt  # noqa: E402


class ShopHeaderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-prints-"))
        self.store = Store(self.tmp / "shop.db", auto_backup=False)
        self.store.set_setting("shop_name", "فروشگاه نمونه امیر")
        self.store.set_setting("shop_phone", "02112345678")
        self.store.set_setting("shop_address", "تهران، خیابان نمونه")
        self.fmt = Fmt(self.store)
        jy, jm, jd = jalali.today()
        self.store.add_purchase(
            [{"name": "کالای چاپ", "qty": 3, "unit_price": 50000}],
            jy, jm, jd, party="تأمین‌کننده چاپ")
        product = self.store.products()[0]
        sale = self.store.add_sale(
            [{"product_id": product["id"], "qty": 1, "unit_price": 90000}],
            jy, jm, jd, party="مشتری چاپ", paid=0)
        self.invoice = self.store.invoice(int(sale["invoice_id"]))
        self.lines = self.store.invoice_lines(int(sale["invoice_id"]))

    def tearDown(self):
        self.store.close()

    def test_every_print_uses_the_shop_name(self):
        self.assertIn("فروشگاه نمونه امیر",
                      printing.invoice_html(self.invoice, self.lines, self.store, self.fmt))
        statement = self.store.party_ledger("مشتری چاپ")
        self.assertIn("فروشگاه نمونه امیر",
                      printing.statement_html(statement, self.store, self.fmt))
        self.assertIn("فروشگاه نمونه امیر",
                      printing.inventory_html(self.store.products(), self.fmt, self.store))
        self.assertIn("فروشگاه نمونه امیر",
                      printing.party_list_html(self.store.party_balances(), self.fmt,
                                               self.store))
        self.assertIn("فروشگاه نمونه امیر",
                      printing.till_html([], {"balance": 0, "in_total": 0,
                                              "out_total": 0}, self.fmt, self.store))

    def test_uploaded_logo_is_printed_everywhere(self):
        source = assets.logo_png(24) or assets.logo_png(32)
        if not source:
            self.skipTest("لوگوی پیش‌فرض در پروژه نیست")
        saved = self.store.set_shop_logo(source)
        self.assertTrue(saved.is_file())
        self.assertEqual(self.store.shop_logo_path(), saved)
        payload = base64.b64encode(saved.read_bytes()).decode("ascii")
        for html in (
            printing.invoice_html(self.invoice, self.lines, self.store, self.fmt),
            printing.statement_html(self.store.party_ledger("مشتری چاپ"), self.store,
                                    self.fmt),
            printing.inventory_html(self.store.products(), self.fmt, self.store),
            printing.till_html([], {"balance": 0, "in_total": 0, "out_total": 0},
                               self.fmt, self.store),
        ):
            self.assertIn(payload, html)
        # لوگوی سفارشی باید کنار نام فروشگاه در سربرگ باشد.
        html = printing.invoice_html(self.invoice, self.lines, self.store, self.fmt)
        self.assertLess(html.index("brand-logo"), html.index("فروشگاه نمونه امیر"))

    def test_logo_can_be_removed_and_bad_files_are_rejected(self):
        source = assets.logo_png(24) or assets.logo_png(32)
        if not source:
            self.skipTest("لوگوی پیش‌فرض در پروژه نیست")
        self.store.set_shop_logo(source)
        self.store.clear_shop_logo()
        self.assertFalse(self.store.shop_logo_path())
        bad = self.tmp / "logo.exe"
        bad.write_bytes(b"not an image")
        with self.assertRaises(StoreError):
            self.store.set_shop_logo(bad)


class ScrollBarStyleTest(unittest.TestCase):
    def test_scrollbars_are_visible_in_both_themes(self):
        from amirhesab.qt.style import qss
        from amirhesab.ui import theme

        previous = theme.mode()
        try:
            for mode in ("light", "dark"):
                theme.set_mode(mode)
                style = qss()
                primary = theme.COLORS["primary"]
                track = theme.COLORS["card_alt"]
                self.assertIn("width: 14px", style, mode)
                self.assertIn(f"background: {primary}", style, mode)
                self.assertIn(f"background: {track}", style, mode)
        finally:
            theme.set_mode(previous)


if __name__ == "__main__":
    unittest.main()
