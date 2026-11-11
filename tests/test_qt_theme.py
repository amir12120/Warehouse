"""خوانایی رنگ‌ها در حالت روز/شب و رفتار ویجت‌های ورودی و انتخاب.

این تست‌ها از قبل جلوی اشکال «متن سفید روی زمینهٔ سفید» و «اعداد تیره در
حالت شب» و همچنین پر شدن بی‌دلیل فیلتر تاریخ را می‌گیرند.
"""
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


class PaletteContrastTest(unittest.TestCase):
    def test_nav_buttons_and_tables_follow_the_palette(self):
        from amirhesab.qt.style import qss
        from amirhesab.ui import theme

        previous = theme.mode()
        try:
            for mode in ("light", "dark"):
                theme.set_mode(mode)
                style = qss()
                text = theme.COLORS["text"]
                card = theme.COLORS["card"]
                self.assertIn(f"color: {text}", style, mode)
                self.assertIn(f"background: {card}", style, mode)
                # منوی بالا نباید رنگ ثابت و مخصوص یک حالت داشته باشد.
                self.assertNotIn("#d5e4f5", style, mode)
                self.assertNotIn("#9fb3c8", style, mode)
        finally:
            theme.set_mode(previous)

    def test_light_and_dark_text_colors_are_different(self):
        from amirhesab.ui import theme

        previous = theme.mode()
        try:
            theme.set_mode("light")
            light = theme.COLORS["text"]
            light_bg = theme.COLORS["bg"]
            theme.set_mode("dark")
            dark = theme.COLORS["text"]
            dark_bg = theme.COLORS["bg"]
        finally:
            theme.set_mode(previous)
        self.assertNotEqual(light.lower(), light_bg.lower())
        self.assertNotEqual(dark.lower(), dark_bg.lower())
        self.assertNotEqual(light.lower(), dark.lower())


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class InputWidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.app = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def test_filter_date_entries_start_empty(self):
        from amirhesab.qt.widgets import DateEntry

        empty = DateEntry(allow_empty=True)
        self.assertIsNone(empty.get())
        self.assertEqual(empty.entry.text().strip(), "")
        filled = DateEntry()
        self.assertIsNotNone(filled.get())
        empty.close()
        filled.close()

    def test_party_picker_suggests_while_typing(self):
        import tempfile
        from PySide6.QtCore import Qt
        from amirhesab.core.services import Store
        from amirhesab.qt.widgets import PartyPicker

        tmp = Path(tempfile.mkdtemp(prefix="amirhesab-picker-"))
        store = Store(tmp / "picker.db", auto_backup=False)
        try:
            store.save_party("مشتری الف", kind="customer")
            store.save_party("تأمین‌کننده ب", kind="supplier")
            picker = PartyPicker(None, store=store, kind=None)
            completer = picker.completer()
            self.assertIsNotNone(completer)
            self.assertEqual(completer.filterMode(), Qt.MatchContains)
            self.assertEqual(completer.caseSensitivity(), Qt.CaseInsensitive)
            self.assertGreaterEqual(completer.model().rowCount(), 2)
            picker.close()
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
