"""رگرسیون تقویم شمسی در ورودی‌های تاریخ.

مشکل واقعی: پنجرهٔ تقویم ساخته و «mapped» می‌شد، ولی چون overrideredirect بود
و صریحاً بالا نمی‌آمد، پشت پنجره (خصوصاً پنجرهٔ مودال گردش حساب که grab_set
دارد) پنهان می‌ماند؛ کاربر فکر می‌کرد دکمهٔ تقویم کار نمی‌کند. این تست همان
مسیر واقعی دکمه را اجرا می‌کند و دیده‌شدن تقویم را می‌سنجد.
"""

from __future__ import annotations

import sys
import tkinter
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core import jalali  # noqa: E402
from amirhesab.ui.theme import apply as apply_theme  # noqa: E402
from amirhesab.ui.widgets import DateEntry  # noqa: E402


def _display_available() -> bool:
    try:
        root = tkinter.Tk()
        root.withdraw()
        root.destroy()
        return True
    except tkinter.TclError:
        return False


def _exists(widget) -> bool:
    try:
        return bool(widget is not None and widget.winfo_exists())
    except tkinter.TclError:
        return False


@unittest.skipUnless(_display_available(), "بدون نمایشگر گرافیکی")
class DateEntryCalendarTest(unittest.TestCase):
    # یک روت برای همهٔ تست‌های این کلاس: ساخت/حذف مکرر Tk در یک پروسه
    # (مخصوصاً بعد از تست‌های گرافیکی دیگر) گاهی Tcl را ناپایدار می‌کند.
    @classmethod
    def setUpClass(cls):
        cls.root = tkinter.Tk()
        cls.root.geometry("760x420+80+80")
        apply_theme(cls.root)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except tkinter.TclError:
            pass

    def setUp(self):
        for child in list(self.root.winfo_children()):
            child.destroy()
        self.root.update()

    def _make(self, parent):
        entry = DateEntry(parent, allow_empty=True, width=12)
        entry.pack(pady=30, padx=30)
        parent.update()
        return entry

    def test_calendar_button_opens_a_visible_jalali_calendar(self):
        entry = self._make(self.root)
        entry.btn.invoke()
        self.root.update()
        popup = entry._popup
        self.assertTrue(_exists(popup), "پنجرهٔ تقویم ساخته نشد")
        self.assertTrue(popup.winfo_ismapped(), "تقویم روی صفحه نقشه نشد")
        self.assertGreater(popup.winfo_width(), 100)
        self.assertGreater(popup.winfo_height(), 100)
        # رگرسیون اصلی: بدون topmost، تقویم پشت پنجره می‌ماند.
        self.assertEqual(int(popup.attributes("-topmost")), 1,
                         "تقویم topmost نیست و ممکن است پشت پنجره بماند")
        self.assertGreater(popup.winfo_rootx(), self.root.winfo_rootx())
        self.assertGreater(popup.winfo_rooty(), self.root.winfo_rooty())
        self.assertLessEqual(
            popup.winfo_rootx() + popup.winfo_width(),
            self.root.winfo_screenwidth(),
            "تقویم از لبهٔ راست صفحه بیرون زده است")
        self.assertLessEqual(
            popup.winfo_rooty() + popup.winfo_height(),
            self.root.winfo_screenheight(),
            "تقویم از پایین صفحه بیرون زده است")

    def test_it_works_inside_a_modal_dialog_with_grab(self):
        dialog = tkinter.Toplevel(self.root)
        dialog.geometry("600x320+120+120")
        dialog.transient(self.root)
        dialog.update()
        dialog.grab_set()          # همان کاری که StatementDialog می‌کند
        entry = self._make(dialog)
        entry.btn.invoke()
        dialog.update()
        popup = entry._popup
        self.assertTrue(_exists(popup))
        self.assertEqual(int(popup.attributes("-topmost")), 1,
                         "تقویم داخل پنجرهٔ مودال پشت آن پنهان می‌ماند")
        self.assertGreaterEqual(
            popup.winfo_rooty(),
            entry.winfo_rooty() + entry.winfo_height() - 2,
            "تقویم زیر کادر تاریخ باز نشد")
        dialog.destroy()

    def test_picking_a_day_sets_the_date_and_closes_the_calendar(self):
        changes = []
        entry = DateEntry(self.root, allow_empty=True, width=12,
                          on_change=lambda: changes.append(True))
        entry.pack(pady=30, padx=30)
        self.root.update()
        entry.btn.invoke()
        self.root.update()
        popup = entry._popup
        popup._pick(15)
        self.root.update()
        self.assertEqual(entry.get()[2], 15)
        self.assertFalse(_exists(popup), "تقویم بعد از انتخاب روز بسته نشد")
        self.assertTrue(changes, "on_change بعد از انتخاب تاریخ صدا زده نشد")

    def test_second_click_closes_the_open_calendar(self):
        entry = self._make(self.root)
        entry.btn.invoke()
        self.root.update()
        popup = entry._popup
        self.assertTrue(_exists(popup))
        entry.btn.invoke()
        self.root.update()
        self.assertFalse(_exists(popup), "کلیک دوباره تقویم را نبست")
        self.assertIsNone(entry._popup)

    def test_empty_range_fields_allow_clearing(self):
        entry = self._make(self.root)
        entry.clear()
        self.assertIsNone(entry.get())
        self.assertTrue(entry.is_valid(), "کادر بازهٔ خالی باید معتبر باشد")
        entry.set(*jalali.today())
        self.assertIsNotNone(entry.get())


if __name__ == "__main__":
    unittest.main()
