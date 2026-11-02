"""آزمون‌های انیمیشن: شمارش عدد و نرم‌سازی حرکت.

این آزمون‌ها به پنجره نیاز ندارند؛ فقط منطق قالب‌بندی و پیکربندی بررسی می‌شود
تا شمارش اعداد روی کارت‌های داشبورد هیچ‌وقت رقم یا جداکننده را خراب نکند.
"""

import unittest

from amirhesab.ui import anim


class NumberAnimationTest(unittest.TestCase):
    def test_finds_the_number_inside_a_formatted_text(self):
        self.assertEqual(anim.number_span("۴٬۵۹۰٬۰۰۰ تومان"), (0, 9))
        self.assertEqual(anim.number_span("سود ۶۰٬۰۰۰ تومان"), (4, 10))
        self.assertIsNone(anim.number_span("بدون عدد"))

    def test_reads_persian_and_latin_digits(self):
        self.assertEqual(anim._digits_to_int("۴٬۵۹۰٬۰۰۰"), 4590000)
        self.assertEqual(anim._digits_to_int("1,234,567"), 1234567)
        self.assertEqual(anim._digits_to_int("-۲٬۲۹۵"), -2295)
        self.assertIsNone(anim._digits_to_int("—"))

    def test_formats_with_the_same_digits_and_separator(self):
        self.assertEqual(anim._format_like("۴٬۵۹۰٬۰۰۰", 1234567), "۱٬۲۳۴٬۵۶۷")
        self.assertEqual(anim._format_like("1,234", 12), "12")
        self.assertEqual(anim._format_like("۴۵۹", 0), "۰")

    def test_negative_numbers_keep_their_sign(self):
        self.assertEqual(anim._format_like("-۲٬۲۹۵٬۰۰۰", -2295000), "-۲٬۲۹۵٬۰۰۰")

    def test_easing_goes_from_zero_to_one(self):
        for easing in (anim.ease_out_cubic, anim.ease_in_out):
            self.assertAlmostEqual(easing(0.0), 0.0, places=6)
            self.assertAlmostEqual(easing(1.0), 1.0, places=6)
            self.assertGreater(easing(0.5), 0.0)
            self.assertLess(easing(0.5), 1.0)

    def test_tween_is_cheap_and_cancellable(self):
        # بدون ویجت هم باید بی‌خطا ساخته و لغو شود (تست‌های غیرگرافیکی).
        class FakeWidget:
            def after(self, delay, callback):
                return "job"

            def after_cancel(self, job):
                pass

        tween = anim.Tween(FakeWidget(), 0, 10, duration=100)
        self.assertEqual(tween.value, 0.0)
        tween.cancel()          # لغو بدون شروع، نباید خطا بدهد

    def test_pulse_and_shimmer_construct_without_a_window(self):
        pulse = anim.Pulse()
        pulse.cancel()
        class FakeCanvas:
            def after(self, delay, callback):
                return "job"

            def after_cancel(self, job):
                pass

            def delete(self, item):
                pass
        shimmer = anim.Shimmer(FakeCanvas(), width_of=lambda: 100,
                               color=lambda: "#ffffff")
        shimmer.stop()


if __name__ == "__main__":
    unittest.main()
