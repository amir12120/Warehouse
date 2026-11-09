"""تست ظاهر: کامل بودن پالت‌ها، کنتراست خوانایی و گام‌های بزرگ‌نمایی.

این تست‌ها بدون پنجرهٔ گرافیکی هم اجرا می‌شوند (فقط پالت و تابع‌های خالص)، پس
روی سرور ساخت هم کار می‌کنند و مانع برگشتن رنگ‌های کم‌کنتراست می‌شوند.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.ui import theme  # noqa: E402

# حداقل کنتراست متن روی پس‌زمینه بر اساس WCAG AA برای متن معمولی
MIN_CONTRAST = 4.5


def _luminance(color: str) -> float:
    value = color.lstrip("#")
    channels = []
    for index in (0, 2, 4):
        channel = int(value[index:index + 2], 16) / 255
        channels.append(channel / 12.92 if channel <= 0.03928
                        else ((channel + 0.055) / 1.055) ** 2.4)
    red, green, blue = channels
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast_ratio(first: str, second: str) -> float:
    light, dark = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


class PaletteTest(unittest.TestCase):
    def test_both_palettes_define_the_same_keys(self):
        light = set(theme.PALETTES["light"])
        dark = set(theme.PALETTES["dark"])
        self.assertEqual(light, dark, "کلیدهای پالت روشن و تیره باید یکی باشند")
        for key in ("bg", "card", "text", "muted", "primary", "line", "neon"):
            self.assertIn(key, light)

    def test_text_is_readable_on_backgrounds(self):
        for name, palette in theme.PALETTES.items():
            pairs = (("text", "card"), ("text", "bg"), ("muted", "card"),
                     ("muted", "bg"), ("on_primary", "primary"),
                     ("ok", "card"), ("bad", "card"),
                     # سرصفحه در هر دو حالت تیره است؛ متن دکمه‌هایش باید روشن باشد
                     ("on_header", "header_2"), ("on_header", "header_1"),
                     # متن دکمهٔ شبح/لینکی روی کارت (ماشین‌حساب و …)
                     ("link", "card"))
            for foreground, background in pairs:
                ratio = contrast_ratio(palette[foreground], palette[background])
                self.assertGreaterEqual(
                    ratio, MIN_CONTRAST,
                    f"کنتراست {foreground}/{background} در پالت {name} کم است: "
                    f"{ratio:.1f}")

    def test_scrollbar_is_dark_and_distinct_in_both_modes(self):
        """نوار اسکرول باید تیره و از زمینه/کارت متمایز باشد، در هر دو حالت.

        قبلاً در حالت روشن تقریباً هم‌رنگ زمینه بود و در حالت شب روی کارت
        تیره گم می‌شد؛ این تست جلوی برگشتن آن را می‌گیرد.
        """
        for name, palette in theme.PALETTES.items():
            for key in ("scroll", "scroll_hover", "scroll_active",
                        "scroll_trough", "scroll_arrow"):
                self.assertIn(key, palette, f"کلید {key} در پالت {name} نیست")
            # بدنهٔ نوار باید از پس‌زمینه و کارت جدا دیده شود (حداقل ~۲:۱)
            for background in ("bg", "card"):
                ratio = contrast_ratio(palette["scroll"], palette[background])
                self.assertGreaterEqual(
                    ratio, 2.0,
                    f"نوار اسکرول در پالت {name} روی {background} گم می‌شود: "
                    f"{ratio:.1f}")
            # فلش‌ها باید روی بدنهٔ نوار خوانا باشند
            for state in ("scroll", "scroll_hover", "scroll_active"):
                ratio = contrast_ratio(palette["scroll_arrow"], palette[state])
                self.assertGreaterEqual(
                    ratio, 3.0,
                    f"فلش اسکرول در پالت {name} روی {state} خوانا نیست: {ratio:.1f}")
            # حالت‌های هاور/کلیک باید از حالت عادی پرکنتراست‌تر باشند
            self.assertGreater(
                contrast_ratio(palette["scroll_hover"], palette["card"]),
                contrast_ratio(palette["scroll"], palette["card"]),
                f"هاور نوار اسکرول در پالت {name} از حالت عادی جدا نمی‌شود")

    def test_switching_mode_updates_the_live_style_palette_in_place(self):
        original = theme.mode()
        try:
            try:
                reference = theme.COLORS
                theme.set_mode("dark")
                self.assertEqual(theme.mode(), "dark")
                self.assertIs(theme.COLORS, reference, "دیکشنری رنگ‌ها نباید جابه‌جا شود")
                self.assertEqual(theme.COLORS["bg"], theme.PALETTES["dark"]["bg"])
                theme.set_mode("light")
                self.assertEqual(theme.COLORS["bg"], theme.PALETTES["light"]["bg"])
            finally:
                theme.set_mode(original)
        finally:
            theme.set_mode(original)

    def test_font_scale_is_clamped_and_steps_are_ordered(self):
        original = theme.scale()
        try:
            self.assertGreater(theme.set_scale(99), 0)
            self.assertLessEqual(theme.scale(), theme.MAX_SCALE)
            self.assertGreaterEqual(theme.set_scale(0.01), theme.MIN_SCALE)
            theme.set_scale(1.0)
            bigger = theme.step_scale(+1)
            self.assertGreater(bigger, 1.0)
            smaller = theme.step_scale(-1)
            self.assertLess(smaller, bigger)
            self.assertAlmostEqual(theme.step_scale(-1), 0.85)
            self.assertGreaterEqual(theme.fonts()["base"][1], 7)
        finally:
            theme.set_scale(original)


class NumberToWordsTest(unittest.TestCase):
    def test_persian_amount_words(self):
        from amirhesab.core.ptext import number_to_words_fa

        self.assertEqual(number_to_words_fa(0), "صفر")
        self.assertEqual(number_to_words_fa(1000), "هزار")
        self.assertEqual(number_to_words_fa(7500), "هفت هزار و پانصد")
        self.assertEqual(number_to_words_fa(1234567),
                         "یک میلیون و دویست و سی و چهار هزار و پانصد و شصت و هفت")
        self.assertEqual(number_to_words_fa(-3000), "منفی سه هزار")
        self.assertEqual(number_to_words_fa(""), "صفر")


if __name__ == "__main__":
    unittest.main()
