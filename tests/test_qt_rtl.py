"""راست‌به‌چپ واقعی و متن‌های ترکیبی فارسی/انگلیسی در رابط Qt."""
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
except Exception:
    HAS_QT = False


class MixedTextTest(unittest.TestCase):
    """متن ترکیبی نباید دست‌کاری شود و باید راست‌به‌چپ تشخیص داده شود."""

    def test_mixed_text_is_kept_verbatim(self):
        from amirhesab.ui import rtl
        samples = [
            "کلگی 25 وات شرکت اکس",
            "iPhone 11 باتری",
            "کابل USB-C ۲ متری",
            "شارژر 20W",
            "Samsung Galaxy A54 — قاب",
        ]
        for text in samples:
            self.assertEqual(rtl.strip_marks(text), text)
            self.assertTrue(rtl.has_rtl(text), text)

    def test_latin_only_text_is_not_flagged_as_rtl(self):
        from amirhesab.ui import rtl
        self.assertFalse(rtl.has_rtl("USB-C 20W"))
        self.assertFalse(rtl.has_rtl(""))

    def test_money_and_dates_stay_readable(self):
        from amirhesab.ui.theme import Fmt
        # Fmt فقط برای قالب‌بندی عدد/تاریخ به Store نیاز دارد؛ یک شیء ساده کافی است.
        class Store:
            def use_fa_digits(self):
                return True

        fmt = Fmt(Store())
        self.assertEqual(fmt.money(1234567), "۱,۲۳۴,۵۶۷")
        self.assertEqual(fmt.date("1405/08/20"), "۱۴۰۵/۰۸/۲۰")


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class QtDirectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.app = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001 - محیط بدون کتابخانه‌های Qt
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def test_qt_application_is_right_to_left(self):
        from PySide6.QtCore import Qt
        self.assertEqual(self.app.layoutDirection(), Qt.RightToLeft)

    def test_dialogs_and_tabs_are_right_to_left(self):
        from PySide6.QtCore import Qt
        from amirhesab.core.services import Store
        from amirhesab.qt import dialogs

        tmp = Path(tempfile.mkdtemp(prefix="amirhesab-rtl-"))
        store = Store(tmp / "rtl.db", auto_backup=False)
        try:
            dialog = dialogs.PartyFormDialog(None, store, None)
            self.assertEqual(dialog.layoutDirection(), Qt.RightToLeft)
            dialog.close()
            payment = dialogs.PaymentDialog(None, store, None, party="مشتری")
            self.assertEqual(payment.layoutDirection(), Qt.RightToLeft)
            payment.close()
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
