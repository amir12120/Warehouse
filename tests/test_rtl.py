"""تست جهت پاراگراف راست‌به‌چپ (rtl) برای متن‌های ترکیبی فارسی و انگلیسی."""

from __future__ import annotations

import sys
import tkinter
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.ui.rtl import (MARKS, RLE, has_rtl, install, rtl,  # noqa: E402
                              strip_marks)


def _display_available() -> bool:
    try:
        root = tkinter.Tk()
        root.withdraw()
        root.destroy()
        return True
    except tkinter.TclError:
        return False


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


@unittest.skipUnless(_display_available(), "پنجرهٔ گرافیکی در دسترس نیست")
class TestWidgetPatching(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tkinter import ttk

        cls.tk = tkinter
        cls.ttk = ttk
        cls.root = tkinter.Tk()
        cls.root.withdraw()
        install()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except cls.tk.TclError:
            pass

    def test_label_text_is_wrapped_and_readable(self):
        label = self.ttk.Label(self.root, text="iPhone 13 گوشی")
        self.assertTrue(label.cget("text").startswith(RLE))
        self.assertEqual(strip_marks(label.cget("text")), "iPhone 13 گوشی")
        label.configure(text="Samsung گلکسی A54")
        self.assertEqual(strip_marks(label.cget("text")), "Samsung گلکسی A54")

    def test_treeview_cells_and_headings_are_wrapped(self):
        tree = self.ttk.Treeview(self.root, columns=("a",), show="headings")
        tree.heading("a", text="نام کالا")
        self.assertEqual(strip_marks(tree.heading("a", "text")), "نام کالا")
        tree.insert("", "end", values=("iPhone 13 گوشی",))
        stored = tree.item(tree.get_children()[0], "values")
        self.assertEqual(strip_marks(stored[0]), "iPhone 13 گوشی")

    def test_entry_text_is_never_touched(self):
        """متن ورودی کاربر نباید نویسهٔ جهت بگیرد (وگرنه جست‌وجو و ذخیره خراب می‌شود)."""
        entry = self.tk.Entry(self.root)
        entry.insert(0, "iPhone 13 گوشی")
        self.assertEqual(entry.get(), "iPhone 13 گوشی")


if __name__ == "__main__":
    unittest.main()
