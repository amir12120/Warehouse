"""جداکنندهٔ سه‌رقمی زندهٔ کادرهای مبلغ در رابط Qt («3000» → «3,000»)."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core.ptext import format_thousands  # noqa: E402

try:
    import PySide6  # noqa: F401
    HAS_QT = True
except Exception:  # noqa: BLE001
    HAS_QT = False


class TestFormatThousands(unittest.TestCase):
    def test_groups_every_three_digits(self):
        self.assertEqual(format_thousands(3000), "3,000")
        self.assertEqual(format_thousands(300), "300")
        self.assertEqual(format_thousands(1250000), "1,250,000")
        self.assertEqual(format_thousands(0), "0")

    def test_negative_and_text_inputs(self):
        self.assertEqual(format_thousands(-45000), "-45,000")
        self.assertEqual(format_thousands("۲,۵۰۰,۰۰۰"), "2,500,000")
        self.assertEqual(format_thousands("3,000"), "3,000")
        self.assertEqual(format_thousands(None), "None")
        self.assertEqual(format_thousands("—"), "—")

    def test_persian_digits_option(self):
        self.assertEqual(format_thousands(3000, fa=True), "۳,۰۰۰")


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class TestMoneyEntryLiveGrouping(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def test_typing_groups_digits(self):
        from amirhesab.qt.widgets import MoneyEntry

        entry = MoneyEntry(value=0)
        typed = ""
        # مثل تایپ کاربر: هر رقم به انتهای متن اضافه می‌شود و کادر خودش
        # جداکننده را می‌گذارد.
        for digit, expected in (("3", "3"), ("0", "30"), ("0", "300"),
                                ("0", "3,000"), ("0", "30,000")):
            typed += digit
            entry._on_edit(typed)
            self.assertEqual(entry.text(), expected)
        self.assertEqual(entry.get_value(0), 30000)

    def test_programmatic_values_are_grouped(self):
        from amirhesab.qt.widgets import MoneyEntry

        entry = MoneyEntry(value=1250000)
        self.assertEqual(entry.text(), "1,250,000")
        self.assertEqual(entry.get_value(0), 1250000)

        entry.set_value(45000)
        self.assertEqual(entry.text(), "45,000")
        self.assertEqual(entry.get_value(0), 45000)

        entry.set_value(0)
        self.assertEqual(entry.text(), "")
        self.assertEqual(entry.get_value(0), 0)
        self.assertEqual(entry.get_value(7), 7)

    def test_quantity_entry_takes_numbers(self):
        from amirhesab.qt.widgets import QtyEntry

        entry = QtyEntry(value=12)
        self.assertEqual(entry.get_value(0), 12)
        entry._on_edit("120")
        self.assertEqual(entry.get_value(0), 120)


if __name__ == "__main__":
    unittest.main()
