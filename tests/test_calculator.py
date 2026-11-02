"""تست ماشین‌حساب: ارزیابی امن عبارت، درصد، تقسیم بر صفر و قالب نتیجه."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.ui.calculator import evaluate, format_result  # noqa: E402


class CalculatorTest(unittest.TestCase):
    def test_basic_operations(self):
        self.assertEqual(evaluate("2+3"), 5)
        self.assertEqual(evaluate("10-4"), 6)
        self.assertEqual(evaluate("6*7"), 42)
        self.assertEqual(evaluate("9/2"), 4.5)

    def test_persian_digits_and_operators(self):
        self.assertEqual(evaluate("۲+۳"), 5)
        self.assertEqual(evaluate("۵×۴"), 20)
        self.assertEqual(evaluate("۸÷۲"), 4)
        self.assertEqual(evaluate("۱۰−۴"), 6)

    def test_percent_is_division_by_hundred(self):
        self.assertAlmostEqual(evaluate("50%"), 0.5)
        self.assertAlmostEqual(evaluate("200*10%"), 20.0)

    def test_invalid_expressions_return_none(self):
        for bad in ("", "2+", "abc", "2//3", "__import__('os')", "1/0", "2**99999"):
            self.assertIsNone(evaluate(bad), f"عبارت نامعتبر بود ولی نتیجه داد: {bad}")

    def test_format_result_hides_noise(self):
        self.assertEqual(format_result(56.0, fa=False), "56")
        self.assertEqual(format_result(1234.0, fa=False), "1,234")
        self.assertEqual(format_result(0.5, fa=False), "0.5")


if __name__ == "__main__":
    unittest.main()
