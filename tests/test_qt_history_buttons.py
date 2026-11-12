"""دکمه‌های تاریخچهٔ فاکتورها و طرف حساب‌ها: حذف چاپ حرارتی و کلید حذف دسته‌ای."""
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
class HistoryButtonsTest(unittest.TestCase):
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

        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-buttons-"))
        self.app = qt_app_module.QtApp(db_path=self.tmp / "buttons.db", start_hidden=True,
                                      user={"username": "admin", "name": "مدیر",
                                            "role": "owner"})
        self.store = self.app.store
        self.store.set_setting("shop_name", "فروشگاه دکمه‌ها")
        jy, jm, jd = jalali.today()
        self.store.add_purchase([{"name": "کالای پیام", "qty": 3,
                                  "unit_price": 10000}], jy, jm, jd, party="تأمین‌کننده")
        product = self.store.products()[0]
        sale = self.store.add_sale([{"product_id": product["id"], "qty": 1,
                                     "unit_price": 20000}], jy, jm, jd,
                                   party="مشتری بدون شماره")
        self.invoice_id = int(sale["invoice_id"])

    def tearDown(self):
        self.app.store.close()

    def _buttons(self, tab):
        from PySide6.QtWidgets import QPushButton

        return [b.text() for b in tab.findChildren(QPushButton)]

    def test_thermal_print_button_is_gone(self):
        tab = self.app.tabs["history"]
        labels = self._buttons(tab)
        self.assertFalse(any("حرارتی" in text for text in labels))
        self.assertFalse(hasattr(tab, "print_thermal"))
        self.assertTrue(any("چاپ فاکتور" in text for text in labels))

    def test_whatsapp_without_phone_copies_the_message(self):
        from amirhesab.qt import tab_history

        tab = self.app.tabs["history"]
        tab.refresh()
        calls = []
        original = tab_history.warn
        tab_history.warn = lambda *args, **kwargs: calls.append(args)
        try:
            tab.send_whatsapp(self.store.invoice(self.invoice_id))
        finally:
            tab_history.warn = original
        self.assertTrue(calls, "باید پیام روشن‌گری دربارهٔ نبود شماره نشان داده شود")
        clipboard = self.qapp.clipboard().text()
        self.assertIn("فروشگاه دکمه‌ها", clipboard)
        self.assertIn("جمع کل", clipboard)

    def test_sms_copies_the_message(self):
        from amirhesab.qt import tab_history

        tab = self.app.tabs["history"]
        tab.refresh()
        calls = []
        original = tab_history.info
        tab_history.info = lambda *args, **kwargs: calls.append(args)
        try:
            tab.send_sms(self.store.invoice(self.invoice_id))
        finally:
            tab_history.info = original
        self.assertTrue(calls)
        self.assertIn("جمع کل", self.qapp.clipboard().text())

    def test_bulk_delete_button_is_gone(self):
        tab = self.app.tabs["parties"]
        labels = self._buttons(tab)
        self.assertFalse(any("بدون گردش" in text for text in labels))
        self.assertFalse(hasattr(tab, "purge_unused"))
        self.assertTrue(any(text.strip().endswith("حذف") for text in labels))


if __name__ == "__main__":
    unittest.main()
