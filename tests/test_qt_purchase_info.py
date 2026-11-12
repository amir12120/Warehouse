"""راهنمای ثبت فاکتور خرید: آخرین قیمت خرید و موجودی قبل از خرید."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import PySide6  # noqa: F401
    HAS_QT = True
except Exception:  # noqa: BLE001
    HAS_QT = False

from amirhesab.core import jalali  # noqa: E402


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class PurchaseHintTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def setUp(self):
        from amirhesab.qt import app as qt_app_module

        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-purchase-"))
        self.app = qt_app_module.QtApp(db_path=self.tmp / "purchase.db",
                                      start_hidden=True,
                                      user={"username": "admin", "name": "مدیر",
                                            "role": "owner"})
        self.store = self.app.store
        self.store.set_setting("shop_name", "فروشگاه خرید")
        self.jy, self.jm, self.jd = jalali.today()
        self.store.add_purchase([{"name": "کالای تکراری", "qty": 4,
                                  "unit_price": 25000}], self.jy, self.jm, self.jd,
                               party="تأمین‌کننده")
        self.tab = self.app.tabs["purchase"]

    def tearDown(self):
        self.app.store.close()

    def test_second_purchase_shows_last_price_and_stock(self):
        self.store.add_purchase([{"product_id": self.store.products()[0]["id"],
                                  "qty": 2, "unit_price": 31000}],
                               self.jy, self.jm, self.jd, party="تأمین‌کننده")
        self.tab.refresh()
        self.tab.product_entry.setEditText("کالای تکراری")
        self.tab._show_product_info()
        text = self.tab.hint_label.text()
        self.assertIn("آخرین قیمت خرید", text)
        self.assertIn("۳۱,۰۰۰", text)  # آخرین قیمت، نه میانگین قدیمی
        self.assertIn("موجودی قبل از خرید", text)
        self.assertIn("۶ عدد", text)

    def test_brand_new_product_shows_nothing(self):
        self.tab.refresh()
        self.tab.product_entry.setEditText("کالای بی‌سابقه")
        self.tab._show_product_info()
        self.assertEqual(self.tab.hint_label.text(), "")

    def test_typing_the_name_updates_the_hint(self):
        self.tab.refresh()
        self.tab.product_entry.setEditText("کالای تکراری")
        # بدون فراخوانی دستی متد، همان تایپ باید برچسب را پر کند
        self.assertIn("آخرین قیمت خرید", self.tab.hint_label.text())
        self.assertIn("موجودی قبل از خرید", self.tab.hint_label.text())


if __name__ == "__main__":
    unittest.main()
