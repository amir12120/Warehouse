# -*- coding: utf-8 -*-
"""دکمهٔ «تسویه» در کارت پایین فاکتور فروش.

قبلاً بالای دکمهٔ ذخیره فقط برچسب «تسویه» بود و کلیک روی آن هیچ کاری نمی‌کرد.
حالا با کلیک، جمع فاکتور (کالاها − تخفیف + ارسال) در «دریافتی» گذاشته می‌شود
تا ماندهٔ فاکتور صفر شود.
"""
import os
import tempfile
import unittest
from pathlib import Path

from amirhesab.core import jalali


class SaleSettleQtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def _app(self, prefix: str):
        from amirhesab.qt import app as qt_app_module

        tmp = Path(tempfile.mkdtemp(prefix=prefix))
        return qt_app_module.QtApp(
            db_path=tmp / "sale-settle.db", start_hidden=True,
            user={"username": "admin", "name": "مدیر", "role": "owner"})

    def test_settle_button_fills_received_amount(self):
        app = self._app("amirhesab-settle-")
        try:
            jy, jm, jd = jalali.today()
            app.store.add_purchase(
                [{"name": "کالای تسویه", "qty": 10, "unit_price": 50000}],
                jy, jm, jd, party="تأمین‌کننده")
            tab = app.tabs["sale"]
            tab.refresh()
            tab.product_entry.setEditText("کالای تسویه")
            tab.qty.set_value(2)
            tab.price.set_value(80000)
            tab.add_line()
            tab.discount.set_value(10000)
            tab.shipping.set_value(5000)
            tab.paid.set_value(0)
            self.assertEqual(tab.paid.get_value(0), 0)

            tab.settle_btn.click()

            self.assertEqual(tab._total(), 155000)
            self.assertEqual(tab.paid.get_value(0), 155000)
            self.assertIn("تسویه شد", tab.remaining_label.text())

            # تخفیف عوض شود، دوباره یک کلیک مبلغ تازه را می‌گذارد
            tab.discount.set_value(60000)
            tab.settle_btn.click()
            self.assertEqual(tab.paid.get_value(0), tab._total())
            self.assertEqual(tab.paid.get_value(0), 105000)
        finally:
            app.store.close()


if __name__ == "__main__":
    unittest.main()
