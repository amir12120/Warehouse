"""تست جداکنندهٔ سه‌رقمی زندهٔ کادرهای مبلغ («3000» → «3,000»)."""

from __future__ import annotations

import sys
import tkinter
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core.ptext import format_thousands  # noqa: E402


def _display_available() -> bool:
    try:
        root = tkinter.Tk()
        root.withdraw()
        root.destroy()
        return True
    except tkinter.TclError:
        return False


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


@unittest.skipUnless(_display_available(), "بدون نمایشگر گرافیکی")
class TestMoneyEntryLiveGrouping(unittest.TestCase):
    def setUp(self):
        self.root = tkinter.Tk()
        self.root.withdraw()
        from amirhesab.ui.widgets import MoneyEntry, QtyEntry

        self.MoneyEntry = MoneyEntry
        self.QtyEntry = QtyEntry

    def tearDown(self):
        self.root.destroy()

    def _type(self, entry, text: str) -> str:
        """مثل تایپ کاربر: متن اضافه می‌شود و بعد شمارنده‌ها مرتب می‌شوند."""
        entry.insert("end", text)
        entry._on_key_release()
        return entry.get()

    def test_typing_groups_digits(self):
        entry = self.MoneyEntry(self.root, value=0)
        entry.delete(0, "end")
        self.assertEqual(self._type(entry, "3"), "3")
        self.assertEqual(self._type(entry, "0"), "30")
        self.assertEqual(self._type(entry, "0"), "300")
        self.assertEqual(self._type(entry, "0"), "3,000")
        self.assertEqual(self._type(entry, "0"), "30,000")
        self.assertEqual(entry.get_value(), 30000)

    def test_persian_digits_are_normalized_while_typing(self):
        entry = self.MoneyEntry(self.root, value=0)
        entry.delete(0, "end")
        self.assertEqual(self._type(entry, "۲۵۰۰۰"), "25,000")
        self.assertEqual(entry.get_value(), 25000)

    def test_value_is_grouped_when_program_sets_it(self):
        entry = self.MoneyEntry(self.root, value=1250000)
        self.assertEqual(entry.get(), "1,250,000")
        entry.set_value(-4500)
        self.assertEqual(entry.get(), "-4,500")
        self.assertEqual(entry.get_value(), -4500)

    def test_focus_out_leaves_a_grouped_number(self):
        entry = self.MoneyEntry(self.root, value=0)
        entry.delete(0, "end")
        entry.insert(0, "1250000")
        entry._on_focus_out()
        self.assertEqual(entry.get(), "1,250,000")

    def test_quantity_entry_has_no_separator(self):
        entry = self.QtyEntry(self.root, value=1200)
        self.assertEqual(entry.get(), "1200")
        entry.delete(0, "end")
        entry.insert(0, "1200")
        entry._on_key_release()
        self.assertEqual(entry.get(), "1200")
        self.assertEqual(entry.get_value(), 1200)


if __name__ == "__main__":
    unittest.main()
