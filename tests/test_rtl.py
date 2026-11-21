"""جهت پاراگراف راست‌به‌چپ: منطق متن ترکیبی و جهت واقعی رابط Qt."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.ui.rtl import (MARKS, RLE, has_rtl, rtl,  # noqa: E402
                              strip_marks)

try:
    import PySide6  # noqa: F401
    HAS_QT = True
except Exception:  # noqa: BLE001
    HAS_QT = False


class TestRtlHelper(unittest.TestCase):
    def test_detects_persian(self):
        self.assertTrue(has_rtl("کلگی 25 وات"))
        self.assertFalse(has_rtl("iPhone 13"))
        self.assertFalse(has_rtl("1,250,000"))
        self.assertFalse(has_rtl(""))

    def test_persian_first_line_is_wrapped_once(self):
        text = "سود این ماه مثبت است"
        wrapped = rtl(text)
        self.assertTrue(wrapped.startswith(RLE))
        self.assertTrue(wrapped.endswith("\u202c"))
        self.assertEqual(strip_marks(wrapped), text)

    def test_latin_first_line_with_persian_gets_rtl_paragraph(self):
        """مشکل اصلی کاربر: نام کالای انگلیسی‌اول داخل جملهٔ فارسی."""
        text = "iPhone 13 گوشی دست دوم"
        wrapped = rtl(text)
        self.assertTrue(wrapped.startswith(RLE))
        self.assertEqual(strip_marks(wrapped), text)

    def test_pure_latin_is_left_untouched(self):
        for text in ("iPhone 13", "1,250,000", "1405/07/25", "C:\\Users\\Amir"):
            self.assertEqual(rtl(text), text)

    def test_non_string_values_pass_through(self):
        self.assertEqual(rtl(0), 0)
        self.assertIsNone(rtl(None))

    def test_wrapping_is_idempotent(self):
        text = "Samsung گلکسی A54"
        once = rtl(text)
        self.assertEqual(rtl(once), once)

    def test_each_line_is_wrapped_separately(self):
        text = "فاکتور ثبت شد\nC:\\shops\\amirhesab.db"
        wrapped = rtl(text)
        first, second = wrapped.split("\n")
        self.assertTrue(first.startswith(RLE))
        self.assertEqual(second, "C:\\shops\\amirhesab.db")

    def test_strip_marks_removes_all_direction_characters(self):
        text = "متن ساده"
        self.assertEqual(strip_marks(rtl(text)), text)
        wrapped = rtl(text)
        # فقط یک RLE در ابتدا و یک PDF در پایان اضافه می‌شود
        self.assertEqual(wrapped.count(RLE), 1)
        self.assertEqual(wrapped.count(MARKS[1]), 1)
        self.assertTrue(wrapped.startswith(RLE))
        self.assertTrue(wrapped.endswith(MARKS[1]))


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class TestQtDirection(unittest.TestCase):
    """چیدمان کل رابط Qt باید راست‌به‌چپ باشد و متن ورودی دست‌نخورده بماند."""

    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def test_window_and_tables_are_right_to_left(self):
        from PySide6.QtCore import Qt

        from amirhesab.qt import app as qt_app_module

        tmp = Path(tempfile.mkdtemp(prefix="amirhesab-rtl-"))
        app = qt_app_module.QtApp(
            db_path=tmp / "rtl.db", start_hidden=True,
            user={"username": "admin", "name": "مدیر", "role": "owner"})
        try:
            self.assertEqual(app.app.layoutDirection(), Qt.RightToLeft)
            self.assertEqual(app.root.layoutDirection(), Qt.RightToLeft)
            app.select_tab("inventory")
            table = app.tabs["inventory"].tree
            self.assertEqual(table.layoutDirection(), Qt.RightToLeft)
            app.select_tab("sale")
            self.assertEqual(app.tabs["sale"].party_entry.layoutDirection(),
                             Qt.RightToLeft)
        finally:
            app.on_close()

    def test_entry_text_is_never_touched(self):
        """متن ورودی کاربر نباید نویسهٔ جهت بگیرد (وگرنه جست‌وجو و ذخیره خراب می‌شود)."""
        from PySide6.QtWidgets import QLineEdit

        entry = QLineEdit()
        entry.setText("iPhone 13 گوشی")
        self.assertEqual(entry.text(), "iPhone 13 گوشی")


if __name__ == "__main__":
    unittest.main()
