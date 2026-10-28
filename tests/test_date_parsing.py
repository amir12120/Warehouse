"""تست ورودی دستی تاریخ در کادرهای تاریخ.

کاربر تاریخ را گاهی سال‌آخر (05/08/1405) یا با ارقام فارسی/نشانه‌های جهت‌نما
می‌نویسد؛ قبلاً چنین ورودی‌ای «نامعتبر» می‌شد و فیلتر بازه ظاهراً کار نمی‌کرد.
"""

from amirhesab.core import jalali


def test_year_first_and_year_last_are_the_same_date():
    assert jalali.parse_j("1405/08/05") == (1405, 8, 5)
    assert jalali.parse_j("05/08/1405") == (1405, 8, 5)
    assert jalali.parse_j("5/8/1405") == (1405, 8, 5)


def test_persian_digits_and_separators_are_accepted():
    assert jalali.parse_j("۱۴۰۵/۸/۵") == (1405, 8, 5)
    assert jalali.parse_j("1405-08-05") == (1405, 8, 5)
    assert jalali.parse_j("1405.08.05") == (1405, 8, 5)
    assert jalali.parse_j("14050805") == (1405, 8, 5)


def test_bidi_and_zero_width_marks_do_not_break_the_date():
    assert jalali.parse_j("\u200f1405/08/05\u200f") == (1405, 8, 5)
    assert jalali.parse_j("\u200c1405/08/05\u200c") == (1405, 8, 5)


def test_two_part_date_means_first_of_that_month():
    assert jalali.parse_j("1405/08") == (1405, 8, 1)


def test_invalid_dates_stay_invalid():
    assert jalali.parse_j("") is None
    assert jalali.parse_j("1405/13/01") is None
    assert jalali.parse_j("1405/12/30") is None   # ۱۴۰۵ کبیسه نیست
    assert jalali.parse_j("hello") is None
