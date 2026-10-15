"""تست نرمال‌سازی متن/عدد فارسی."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core import ptext  # noqa: E402


class TestNormalize(unittest.TestCase):
    def test_digits_and_letters(self):
        self.assertEqual(ptext.normalize("کلگی ۲۵ وات"), ptext.normalize("کلگي 25 وات"))
        self.assertEqual(ptext.normalize("كتاب"), "کتاب")
        self.assertEqual(ptext.normalize("باتری ١٢"), "باتری 12")

    def test_zero_width_and_spaces(self):
        # نیم‌فاصله (‌) و فاصله‌های اضافه باید حذف شوند
        self.assertEqual(ptext.normalize("کلگی  نیم‌فاصله"),
                         "کلگی نیمفاصله")
        self.assertEqual(ptext.normalize("کلگی‌25"), "کلگی25")
        self.assertEqual(ptext.normalize("  کلگی   25  وات  "), "کلگی 25 وات")
        self.assertEqual(ptext.normalize("کلـگی"), "کلگی")   # کشیده

    def test_casefold(self):
        self.assertEqual(ptext.normalize("USB Cable"), "usb cable")

    def test_clean_display_keeps_name(self):
        self.assertEqual(ptext.clean_display_name("  کلگی   ۲۵ وات "), "کلگی 25 وات")


class TestTokens(unittest.TestCase):
    def test_watt_synonyms(self):
        self.assertEqual(ptext.tokens("25 وات"), ["25", "w"])
        self.assertEqual(ptext.tokens("25W"), ["25", "w"])
        self.assertEqual(ptext.tokens("25w"), ["25", "w"])
        self.assertEqual(ptext.tokens("کلگی 25 وات"), ["کلگی", "25", "w"])
        self.assertEqual(ptext.tokens("آمپر 2"), ["a", "2"])
        self.assertEqual(ptext.tokens(""), [])

    def test_search_hay(self):
        self.assertEqual(ptext.search_hay("کلگی 25 وات"), "کلگی 25 w")


class TestNumbers(unittest.TestCase):
    def test_parse_int(self):
        self.assertEqual(ptext.parse_int("۱٬۲۵۰٬۰۰۰"), 1250000)
        self.assertEqual(ptext.parse_int("1,250,000 تومان"), 1250000)
        self.assertEqual(ptext.parse_int(" 25 "), 25)
        self.assertEqual(ptext.parse_int("012"), 12)
        self.assertEqual(ptext.parse_int(45000), 45000)
        self.assertIsNone(ptext.parse_int(""))
        self.assertIsNone(ptext.parse_int(None))
        self.assertIsNone(ptext.parse_int("کلگی"))
        self.assertEqual(ptext.parse_int("کلگی", 0), 0)

    def test_format(self):
        self.assertEqual(ptext.format_num(1250000), "1,250,000")
        self.assertEqual(ptext.format_num(1250000, fa=True), "۱٬۲۵۰٬۰۰۰")
        self.assertEqual(ptext.format_num(0), "0")
        self.assertEqual(ptext.fa_digits("1405/07/22"), "۱۴۰۵/۰۷/۲۲")


if __name__ == "__main__":
    unittest.main()
