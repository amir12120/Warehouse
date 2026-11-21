"""ورودی تاریخ شمسی در رابط Qt: مقدار پیش‌فرض، اعتبارسنجی و پنجرهٔ تقویم."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core import jalali  # noqa: E402

try:
    import PySide6  # noqa: F401
    HAS_QT = True
except Exception:  # noqa: BLE001
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class DateEntryCalendarTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def test_today_is_filled_by_default_and_parsed(self):
        from amirhesab.qt.widgets import DateEntry

        entry = DateEntry()
        self.assertEqual(entry.get(), jalali.today())
        self.assertTrue(entry.is_valid())

    def test_allow_empty_starts_blank_and_accepts_a_date(self):
        from amirhesab.qt.widgets import DateEntry

        entry = DateEntry(allow_empty=True)
        self.assertIsNone(entry.get())
        self.assertTrue(entry.is_valid(), "کادر بازهٔ خالی باید معتبر باشد")

        entry.set(1405, 3, 5)
        self.assertEqual(entry.get(), (1405, 3, 5))
        entry.clear()
        self.assertIsNone(entry.get())

    def test_invalid_text_is_marked_and_a_valid_date_clears_it(self):
        from amirhesab.qt.widgets import DateEntry

        entry = DateEntry()
        entry.entry.setText("1405/13/40")
        self.assertIn("border", entry.entry.styleSheet())
        self.assertFalse(entry.is_valid())

        entry.set(1405, 3, 5)
        self.assertEqual(entry.entry.styleSheet(), "")
        self.assertTrue(entry.is_valid())

    def test_on_change_runs_when_the_text_changes(self):
        from amirhesab.qt.widgets import DateEntry

        changes = []
        entry = DateEntry(allow_empty=True, on_change=lambda: changes.append(True))
        entry.set(1405, 3, 5)
        self.assertTrue(changes)

    def test_calendar_dialog_picks_a_day(self):
        """دکمهٔ تقویم باید پنجره باز کند و روز انتخاب‌شده را بگذارد."""
        from PySide6.QtWidgets import QDialog, QPushButton, QSpinBox

        from amirhesab.qt.widgets import DateEntry

        changes = []
        entry = DateEntry(allow_empty=True, on_change=lambda: changes.append(True))
        entry.clear()

        def fake_exec(dialog, *args, **kwargs):
            spins = dialog.findChildren(QSpinBox)
            spins[0].setValue(1404)
            spins[1].setValue(3)
            spins[2].setValue(12)
            button = next(button for button in dialog.findChildren(QPushButton)
                          if button.text() == "انتخاب")
            button.click()
            return 0

        with mock.patch.object(QDialog, "exec", fake_exec):
            entry.open_calendar()

        self.assertEqual(entry.get(), (1404, 3, 12))
        self.assertTrue(changes)


if __name__ == "__main__":
    unittest.main()
