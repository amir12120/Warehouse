"""ماشین‌حساب باید با صفحه‌کلید فیزیکی هم کار کند."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import PySide6  # noqa: F401
    HAS_QT = True
except Exception:  # noqa: BLE001
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class CalculatorKeyboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.app = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def _calc(self):
        from amirhesab.qt.calculator import CalculatorDialog
        return CalculatorDialog(None, use_fa=False)

    def _type(self, calc, text):
        from PySide6.QtTest import QTest
        QTest.keyClicks(calc, text)

    def _key(self, calc, key):
        from PySide6.QtTest import QTest
        QTest.keyClick(calc, key)

    def test_typing_and_enter_compute_the_result(self):
        from PySide6.QtCore import Qt
        calc = self._calc()
        try:
            self._type(calc, "12+3")
            self.assertEqual(calc.expr, "12+3")
            self._key(calc, Qt.Key_Return)
            self.assertEqual(calc.display.text(), "15")
        finally:
            calc.deleteLater()

    def test_multiply_divide_and_backspace(self):
        from PySide6.QtCore import Qt
        calc = self._calc()
        try:
            self._type(calc, "6*7")
            self._key(calc, Qt.Key_Return)
            self.assertEqual(calc.display.text(), "42")
            self._key(calc, Qt.Key_Backspace)
            self.assertEqual(calc.display.text(), "4")
            self._type(calc, "2/6")
            self._key(calc, Qt.Key_Return)
            self.assertEqual(calc.display.text(), "7")
        finally:
            calc.deleteLater()

    def _send_text(self, calc, text, key):
        """QTest.keyClicks فقط ASCII می‌فرستد؛ برای ارقام فارسی رویداد متنی
        می‌سازیم تا همان مسیر صفحه‌کلید واقعی آزمایش شود."""
        from PySide6.QtCore import QEvent, Qt
        from PySide6.QtGui import QKeyEvent
        from PySide6.QtWidgets import QApplication

        QApplication.sendEvent(calc, QKeyEvent(QEvent.KeyPress, key, Qt.NoModifier, text))

    def test_persian_digits_and_escape(self):
        from PySide6.QtCore import Qt
        calc = self._calc()
        try:
            self._send_text(calc, "۵", Qt.Key_5)
            self._send_text(calc, "*", Qt.Key_Asterisk)
            self._send_text(calc, "۶", Qt.Key_6)
            self._key(calc, Qt.Key_Return)
            self.assertEqual(calc.display.text(), "30")
            self._key(calc, Qt.Key_Escape)
            self.assertEqual(calc.display.text(), "0")
        finally:
            calc.deleteLater()


if __name__ == "__main__":
    unittest.main()
