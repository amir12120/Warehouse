"""سربرگ فاکتور و صورت‌حساب: نام فروشگاه، تاریخ/شماره در چپ، بدهی قبلی."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core import jalali, printing  # noqa: E402
from amirhesab.core.services import Store  # noqa: E402
from amirhesab.ui.theme import Fmt  # noqa: E402


class InvoiceHeaderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-header-"))
        self.store = Store(self.tmp / "header.db", auto_backup=False)
        self.store.set_setting("shop_name", "موبایل امیر")
        self.store.set_setting("shop_phone", "09120000000")
        self.fmt = Fmt(self.store)
        jy, jm, jd = jalali.today()
        self.store.add_purchase(
            [{"name": "کالای سربرگ", "qty": 10, "unit_price": 10000}],
            jy, jm, jd, party="تأمین‌کننده سربرگ")
        product = self.store.products()[0]
        self.jy, self.jm, self.jd = jy, jm, jd
        # فروش نسیه (paid=0) تا بدهی قبلی واقعاً روی حساب بماند.
        first = self.store.add_sale(
            [{"product_id": product["id"], "qty": 1, "unit_price": 300000}],
            jy, jm, jd, party="مشتری سربرگ", paid=0)
        self.first_id = int(first["invoice_id"])
        second = self.store.add_sale(
            [{"product_id": product["id"], "qty": 1, "unit_price": 170000}],
            jy, jm, jd, party="مشتری سربرگ", paid=0)
        self.second_id = int(second["invoice_id"])

    def tearDown(self):
        self.store.close()

    def test_previous_balance_and_account_total(self):
        self.assertEqual(self.store.party_balance_before(
            "مشتری سربرگ", self.store.invoice(self.first_id)["gdate"],
            invoice_id=self.first_id), 0)
        prior = self.store.party_balance_before(
            "مشتری سربرگ", self.store.invoice(self.second_id)["gdate"],
            invoice_id=self.second_id)
        self.assertEqual(prior, 300000)

        invoice = self.store.invoice(self.second_id)
        html = printing.invoice_html(
            invoice, self.store.invoice_lines(self.second_id), self.store, self.fmt)
        self.assertIn("بدهی قبلی", html)
        self.assertIn("جمع حساب مشتری", html)
        self.assertIn(self.fmt.money_t(300000), html)
        self.assertIn(self.fmt.money_t(470000), html)

    def test_invoice_header_uses_shop_name_and_left_side_date(self):
        invoice = self.store.invoice(self.second_id)
        html = printing.invoice_html(
            invoice, self.store.invoice_lines(self.second_id), self.store, self.fmt)
        self.assertIn("موبایل امیر", html)
        self.assertIn("brand-side", html)
        # شماره و تاریخ در بلوک سمت چپ سربرگ آمده‌اند، نه در جدول مشخصات.
        self.assertLess(html.index("brand-side"), html.index("شمارهٔ فاکتور"))
        self.assertLess(html.index("brand-side"), html.index("تاریخ:"))

    def test_statement_header_uses_shop_name_and_print_date(self):
        statement = self.store.party_ledger("مشتری سربرگ")
        html = printing.statement_html(statement, self.store, self.fmt)
        self.assertIn("موبایل امیر", html)
        self.assertIn("تاریخ چاپ", html)
        self.assertLess(html.index("brand-side"), html.index("تاریخ چاپ"))
        self.assertNotIn("برنامه حسابداری", html)


if __name__ == "__main__":
    unittest.main()
