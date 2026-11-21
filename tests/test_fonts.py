"""تست انتخاب فونت و بررسی پوشش گلیف‌ها.

این تست‌ها به فونت نصب‌شده وابسته نیستند (منطق انتخاب با تابع بررسیِ ساختگی
آزمایش می‌شود)؛ بخش «فونت‌های واقعی» فقط روی ویندوز اجرا می‌شود.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core import fontcheck  # noqa: E402


class TestCandidates(unittest.TestCase):
    def test_legacy_display_fonts_are_not_candidates(self):
        """فونت‌های نمایشی قدیمی نباید فونت رابط شوند.

        B Nazanin روی بعضی سیستم‌ها نصب است ولی ۲۸۸ گلیف دارد: نه حروف لاتین،
        نه جداکنندهٔ هزارگان (٬)، نه بولت (•) و نه منهای ریاضی (−) را رسم می‌کند؛
        انتخابش یعنی رابط دو‌فونتی و اعداد ناخوانا.
        """
        for legacy in fontcheck.LEGACY_DISPLAY_FONTS:
            self.assertNotIn(legacy, fontcheck.CANDIDATES)

    def test_windows_fallbacks_are_last(self):
        self.assertEqual(fontcheck.CANDIDATES[-1], fontcheck.FALLBACK_FAMILY)
        self.assertIn("Tahoma", fontcheck.CANDIDATES)

    def test_required_text_has_no_emoji_but_has_app_characters(self):
        # ایموجی‌ها با فونت ایموجی ویندوز کشیده می‌شوند؛ لازم نیست فونت متن داشته باشد
        for char in fontcheck.REQUIRED_TEXT:
            self.assertLess(ord(char), 0x2600, f"ایموجی در فهرست لازم‌ها: {char!r}")
        for char in "0123456789۰۱۲۳۴۵۶۷۸۹,٬٫،«»؟%\u200c":
            self.assertIn(char, fontcheck.REQUIRED_TEXT)


class TestChooseFamily(unittest.TestCase):
    def test_picks_the_first_candidate_that_has_every_character(self):
        seen: list[str] = []

        def verify(family: str, _required: str):
            seen.append(family)
            if family == "B Nazanin":
                return False, "۶۰ نویسه را ندارد (مثل A B C D)"
            return True, fontcheck.COMPLETE

        family, note = fontcheck.choose_family(
            {"B Nazanin", "Tahoma"}, ("Vazirmatn", "B Nazanin", "Tahoma"), verify
        )
        self.assertEqual(family, "Tahoma")
        self.assertEqual(note, fontcheck.COMPLETE)
        self.assertEqual(seen, ["B Nazanin", "Tahoma"])  # نصب‌نشده‌ها بررسی نمی‌شوند

    def test_installed_font_that_cannot_be_verified_is_still_used(self):
        family, note = fontcheck.choose_family(
            {"Vazirmatn"}, ("Vazirmatn",), lambda _f, _r: (True, fontcheck.UNVERIFIED)
        )
        self.assertEqual(family, "Vazirmatn")
        self.assertEqual(note, fontcheck.UNVERIFIED)

    def test_when_everything_is_missing_falls_back_with_reason(self):
        family, note = fontcheck.choose_family(
            {"B Nazanin"}, ("B Nazanin",), lambda _f, _r: (False, "۶۰ نویسه را ندارد")
        )
        self.assertEqual(family, fontcheck.FALLBACK_FAMILY)
        self.assertIn("B Nazanin", note)

    def test_verify_errors_do_not_break_startup(self):
        def boom(_family: str, _required: str):
            raise RuntimeError("فونت خراب")

        family, _note = fontcheck.choose_family({"SomeFont"}, ("SomeFont",), boom)
        self.assertEqual(family, "SomeFont")

    def test_no_font_installed_at_all(self):
        family, note = fontcheck.choose_family(set(), fontcheck.CANDIDATES)
        self.assertEqual(family, fontcheck.FALLBACK_FAMILY)
        self.assertIn("پیدا نشد", note)


class TestCmapReader(unittest.TestCase):
    def test_missing_file_is_not_an_error(self):
        missing = Path("__این_فایل_نیست__.ttf")
        self.assertEqual(fontcheck.cmap_codepoints(missing), set())
        self.assertEqual(fontcheck.missing_chars(missing), [])

    def test_unreadable_file_is_not_an_error(self):
        broken = Path(__file__).resolve().parent / "__broken_font__.ttf"
        broken.write_bytes(b"not a font at all")
        try:
            self.assertEqual(fontcheck.cmap_codepoints(broken), set())
            self.assertTrue(fontcheck.verify_family("Whatever")[0])
        finally:
            broken.unlink()
            fontcheck._CMAP_CACHE.clear()


class TestBundledFonts(unittest.TestCase):
    """فونت همراه برنامه باید باشد، کامل باشد و مجوزش هم همراه باشد."""

    def test_bundled_font_is_shipped(self):
        fonts = fontcheck.bundled_fonts()
        self.assertIn("Vazirmatn", fonts, "فونت همراه برنامه (Vazirmatn) پیدا نشد")
        for family, path in fonts.items():
            self.assertTrue(path.is_file(), f"{family}: {path} نیست")

    def test_bundled_font_covers_every_character(self):
        fonts = fontcheck.bundled_fonts()
        self.assertTrue(fonts, "هیچ فونت همراهی وجود ندارد")
        for family, path in fonts.items():
            self.assertEqual(fontcheck.missing_chars(path), [],
                             f"فونت همراه {family} این نویسه‌ها را ندارد")

    def test_bundled_font_license_ships_with_it(self):
        # مجوز OFL1.1 اجازهٔ توزیع می‌دهد به شرط همراه بودن متن مجوز
        self.assertTrue((fontcheck.bundled_dir() / "OFL.txt").is_file(),
                        "متن مجوز OFL همراه فونت‌ها نیست")

    def test_bundled_font_is_verified_not_unverified(self):
        """فونت همراه باید با فایل واقعی‌اش بررسی شود، نه با نام."""
        path = fontcheck.font_file("Vazirmatn")
        self.assertIsNotNone(path)
        self.assertEqual(path.name, "Vazirmatn-Regular.ttf")
        ok, why = fontcheck.verify_family("Vazirmatn")
        self.assertTrue(ok)
        self.assertEqual(why, fontcheck.COMPLETE)

    def test_registration_never_raises(self):
        self.assertIsInstance(fontcheck.register_bundled(), list)
        self.assertIsInstance(fontcheck.register_private([Path("__نیست__.ttf")]), list)

    def test_missing_bundled_folder_is_harmless(self):
        """اگر پوشهٔ فونت‌ها نباشد (کپی ناقص)، برنامه نباید خطا بدهد."""
        from unittest import mock

        with mock.patch.object(fontcheck, "bundled_dir", return_value=Path("__نیست__")):
            fontcheck._BUNDLED_CACHE = None
            try:
                self.assertEqual(fontcheck.bundled_files(), [])
                self.assertEqual(fontcheck.bundled_fonts(), {})
                self.assertEqual(fontcheck.register_bundled(), [])
            finally:
                fontcheck._BUNDLED_CACHE = None


@unittest.skipUnless(sys.platform == "win32", "بررسی فونت‌های واقعی فقط روی ویندوز")
class TestRealFonts(unittest.TestCase):
    def test_tahoma_covers_every_character_the_ui_draws(self):
        path = fontcheck.font_file("Tahoma")
        if path is None:
            self.skipTest("Tahoma پیدا نشد")
        self.assertEqual(fontcheck.missing_chars(path), [])

    def test_legacy_display_font_is_rejected(self):
        path = fontcheck.font_file("B Nazanin")
        if path is None:
            self.skipTest("B Nazanin نصب نیست")
        self.assertFalse(fontcheck.covers(path))
        ok, why = fontcheck.verify_family("B Nazanin")
        self.assertFalse(ok)
        self.assertIn("نویسه", why)

    def test_qt_stylesheet_prefers_the_bundled_persian_font(self):
        """استایل Qt باید Vazirmatn را اول بگذارد و به فونت‌های ویندوز عقب‌نشینی کند."""
        from amirhesab.qt.style import qss

        css = qss()
        self.assertIn('font-family: "Vazirmatn"', css)
        self.assertIn("Tahoma", css)
        self.assertLess(css.index("Vazirmatn"), css.index("Tahoma"))
        self.assertIn("sans-serif", css)

    def test_bundled_font_covers_every_character_the_ui_draws(self):
        """فونت همراه برنامه باید همهٔ ارقام، جداکننده‌ها و نشانه‌های رابط را داشته باشد."""
        bundled = fontcheck.bundled_files()
        if not bundled:
            self.skipTest("فونت همراه برنامه (assets/fonts) پیدا نشد")
        for path in bundled:
            self.assertEqual(fontcheck.missing_chars(path), [],
                             f"فونت {path.name} همهٔ نویسه‌های رابط را ندارد")


if __name__ == "__main__":
    unittest.main()
