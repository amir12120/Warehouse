"""تست تاریخ شمسی: لنگرهای شناخته‌شده + مقایسهٔ روز‌به‌روز با jdatetime."""

from __future__ import annotations

import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core import jalali  # noqa: E402


class TestAnchors(unittest.TestCase):
    def test_known_dates(self):
        cases = [
            ((1979, 2, 11), (1357, 11, 22)),
            ((2000, 1, 1), (1378, 10, 11)),
            ((2021, 3, 21), (1400, 1, 1)),
            ((2026, 3, 21), (1405, 1, 1)),
            ((2026, 10, 14), (1405, 7, 22)),
        ]
        for greg, shamsi in cases:
            self.assertEqual(jalali.to_jalali(greg), shamsi, msg=f"{greg} → شمسی")
            self.assertEqual(jalali.to_gregorian(*shamsi), dt.date(*greg), msg=f"{shamsi} → میلادی")

    def test_month_names(self):
        self.assertEqual(jalali.month_name(1), "فروردین")
        self.assertEqual(jalali.month_name(12), "اسفند")
        self.assertEqual(jalali.ym_label(1405, 7, fa=False), "مهر 1405")

    def test_parse_inputs(self):
        self.assertEqual(jalali.parse_j("1405/07/22"), (1405, 7, 22))
        self.assertEqual(jalali.parse_j("۱۴۰۵-۷-۲۲"), (1405, 7, 22))
        self.assertEqual(jalali.parse_j("1405.07.22"), (1405, 7, 22))
        self.assertEqual(jalali.parse_j("14050722"), (1405, 7, 22))
        self.assertEqual(jalali.parse_j("1405/07"), (1405, 7, 1))
        self.assertIsNone(jalali.parse_j("1405/13/01"))
        self.assertIsNone(jalali.parse_j("کلگی"))
        self.assertIsNone(jalali.parse_j(""))
        self.assertIsNone(jalali.parse_j("1405/12/30"))  # ۱۴۰۵ کبیسه نیست

    def test_month_bounds(self):
        start, end = jalali.month_bounds_iso(1405, 7)
        self.assertEqual(start, "2026-09-23")
        self.assertEqual(end, "2026-10-22")
        jy, jm = jalali.ym_from_iso_text("2026-10-14")
        self.assertEqual((jy, jm), (1405, 7))


class TestAgainstReference(unittest.TestCase):
    """مقایسهٔ روز‌به‌روز با jdatetime روی ۱۳۰۰ تا ۱۴۲۰."""

    def test_full_range(self):
        try:
            import jdatetime
        except ImportError:  # pragma: no cover
            self.skipTest("jdatetime نصب نیست")
            return

        day = dt.date(1921, 3, 21)      # ۱ فروردین ۱۳۰۰
        end = dt.date(2041, 3, 20)      # پایان ۱۴۱۹
        count = 0
        while day <= end:
            jy, jm, jd = jalali.to_jalali(day)
            ref = jdatetime.date.fromgregorian(date=day)
            self.assertEqual((jy, jm, jd), (ref.year, ref.month, ref.day),
                             msg=f"اختلاف در {day}")
            back = jalali.to_gregorian(jy, jm, jd)
            self.assertEqual(back, day, msg=f"برگشت نادرست برای {jy}/{jm}/{jd}")
            day += dt.timedelta(days=1)
            count += 1
        self.assertGreater(count, 43000)

    def test_leap_years(self):
        try:
            import jdatetime
        except ImportError:  # pragma: no cover
            self.skipTest("jdatetime نصب نیست")
            return
        for jy in range(1300, 1421):
            days = (jdatetime.date(jy + 1, 1, 1) - jdatetime.date(jy, 1, 1)).days
            self.assertEqual(jalali.is_leap(jy), days == 366, msg=f"کبیسهٔ {jy}")
            self.assertEqual(jalali.month_length(jy, 12),
                             30 if jalali.is_leap(jy) else 29)

    def test_weekday(self):
        day = dt.date(2026, 1, 1)
        for _ in range(400):
            jy, jm, jd = jalali.to_jalali(day)
            # در پایتون دوشنبه=۰ ... یکشنبه=۶ ؛ در تقویم ما شنبه=۰
            expected = (day.weekday() - 5) % 7
            self.assertEqual(jalali.weekday(jy, jm, jd), expected, msg=f"{day}")
            self.assertEqual(jalali.weekday_name(jy, jm, jd), jalali.WEEKDAYS[expected])
            day += dt.timedelta(days=1)


if __name__ == "__main__":
    unittest.main()
