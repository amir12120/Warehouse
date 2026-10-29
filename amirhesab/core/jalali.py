"""قلب تبدیل تاریخ شمسی (جلالی) ↔ میلادی.

الگوریتم استاندارد جلالی (بر پایهٔ الگوریتم خیام/بیرشک، همان روش jalaali-js) است
و با کتابخانهٔ مرجع jdatetime در تست‌ها مقایسه می‌شود تا هیچ انحرافی نداشته باشد.
همهٔ تاریخ‌های ذخیره‌شده در انبار به‌صورت میلادی (ISO) نگه داشته می‌شوند و فقط
برای نمایش و ورودی کاربر از تاریخ شمسی استفاده می‌کنیم.
"""

from __future__ import annotations

import datetime as _dt
import re
from typing import Optional, Tuple

MONTHS = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]

# شنبه = ۰ ... جمعه = ۶
WEEKDAYS = ["شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه"]

_BREAKS = [
    -61, 9, 38, 199, 426, 686, 756, 818, 1111, 1181, 1210,
    1635, 2060, 2097, 2192, 2262, 2324, 2394, 2456, 3178,
]


# نکتهٔ مهم: الگوریتم مرجع از تقسیم «کوتاه‌کننده» (مثل ~~ در جاوااسکریپت) استفاده
# می‌کند، نه تقسیم کف. برای ماه‌های ژانویه تا مارس و سپتامبر تا دسامبر میلادی
# اعداد منفی پیش می‌آید و تفاوت این دو، جواب را یک سال جابه‌جا می‌کند.
def _div(a: int, b: int) -> int:
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


def _mod(a: int, b: int) -> int:
    return a - _div(a, b) * b


def jal_cal(jy: int):
    """اطلاعات تقویمی سال شمسی: (leap, gy, march).

    leap == 0 یعنی سال کبیسه است (مطابق jalaali-js).
    gy سال میلادی متناظر، march روز شروع فروردین در ماه مارس است.
    """
    if jy < _BREAKS[0] or jy >= _BREAKS[-1]:
        raise ValueError(f"سال شمسی خارج از محدودهٔ پشتیبانی: {jy}")
    gy = jy + 621
    leap_j = -14
    jp = _BREAKS[0]
    jump = 0
    for jm in _BREAKS[1:]:
        jump = jm - jp
        if jy < jm:
            break
        leap_j += _div(jump, 33) * 8 + _div(_mod(jump, 33), 4)
        jp = jm
    n = jy - jp
    leap_j += _div(n, 33) * 8 + _div(_mod(n, 33) + 3, 4)
    if _mod(jump, 33) == 4 and jump - n == 4:
        leap_j += 1
    leap_g = _div(gy, 4) - _div((_div(gy, 100) + 1) * 3, 4) - 150
    march = 20 + leap_j - leap_g
    if jump - n < 6:
        n = n - jump + _div(jump + 4, 33) * 33
    leap = _mod(_mod(n + 1, 33) - 1, 4)
    if leap == -1:
        leap = 4
    return leap, gy, march


def g2d(gy: int, gm: int, gd: int) -> int:
    """شمارهٔ روز جولیَن از تاریخ میلادی."""
    d = (
        _div((gy + _div(gm - 8, 6) + 100100) * 1461, 4)
        + _div(153 * _mod(gm + 9, 12) + 2, 5)
        + gd
        - 34840408
    )
    d = d - _div(_div(gy + 100100 + _div(gm - 8, 6), 100) * 3, 4) + 752
    return d


def d2g(jdn: int) -> Tuple[int, int, int]:
    """تاریخ میلادی از شمارهٔ روز جولیَن."""
    j = 4 * jdn + 139361631
    j = j + _div(_div(4 * jdn + 183187720, 146097) * 3, 4) * 4 - 3908
    i = _div(_mod(j, 1461), 4) * 5 + 308
    gd = _div(_mod(i, 153), 5) + 1
    gm = _mod(_div(i, 153), 12) + 1
    gy = _div(j, 1461) - 100100 + _div(8 - gm, 6)
    return gy, gm, gd


def j2d(jy: int, jm: int, jd: int) -> int:
    """شمارهٔ روز جولیَن از تاریخ شمسی."""
    _, gy, march = jal_cal(jy)
    return g2d(gy, 3, march) + (jm - 1) * 31 - _div(jm, 7) * (jm - 7) + jd - 1


def d2j(jdn: int) -> Tuple[int, int, int]:
    """تاریخ شمسی از شمارهٔ روز جولیَن."""
    gy, _, _ = d2g(jdn)
    jy = gy - 621
    leap, gy2, march = jal_cal(jy)
    jdn1f = g2d(gy2, 3, march)
    k = jdn - jdn1f
    if k >= 0:
        if k <= 185:
            return jy, 1 + _div(k, 31), _mod(k, 31) + 1
        k -= 186
    else:
        jy -= 1
        k += 179
        if leap == 1:
            k += 1
    return jy, 7 + _div(k, 30), _mod(k, 30) + 1


# ---------------------------------------------------------------- API عمومی


def is_leap(jy: int) -> bool:
    """آیا سال شمسی کبیسه است؟"""
    return jal_cal(jy)[0] == 0


def month_length(jy: int, jm: int) -> int:
    """تعداد روزهای ماه شمسی."""
    if jm <= 6:
        return 31
    if jm <= 11:
        return 30
    return 30 if is_leap(jy) else 29


def to_jalali(value) -> Tuple[int, int, int]:
    """تاریخ میلادی (date/datetime یا تاپل) → تاریخ شمسی."""
    if isinstance(value, _dt.datetime):
        value = value.date()
    if isinstance(value, _dt.date):
        gy, gm, gd = value.year, value.month, value.day
    else:
        gy, gm, gd = value
    return d2j(g2d(gy, gm, gd))


def to_gregorian(jy: int, jm: int, jd: int) -> _dt.date:
    """تاریخ شمسی → date میلادی."""
    gy, gm, gd = d2g(j2d(jy, jm, jd))
    return _dt.date(gy, gm, gd)


def today() -> Tuple[int, int, int]:
    """تاریخ شمسی امروز."""
    return to_jalali(_dt.date.today())


def ym_today() -> Tuple[int, int]:
    jy, jm, _ = today()
    return jy, jm


def format_j(jy: int, jm: int, jd: int, fa: bool = False) -> str:
    """قالب استاندارد نمایش: 1405/07/22"""
    out = f"{jy:04d}/{jm:02d}/{jd:02d}"
    if fa:
        from .ptext import fa_digits
        return fa_digits(out)
    return out


def g_str(value) -> str:
    """تاریخ میلادی به شکل YYYY-MM-DD (برای ذخیره در دیتابیس و مرتب‌سازی)."""
    if isinstance(value, _dt.datetime):
        value = value.date()
    if isinstance(value, _dt.date):
        return value.isoformat()
    return str(value)


def parse_g(value: str) -> _dt.date:
    return _dt.date.fromisoformat(str(value)[:10])


def gregorian_str_of(jy: int, jm: int, jd: int) -> str:
    return to_gregorian(jy, jm, jd).isoformat()


def gdate_today_iso() -> str:
    """تاریخ امروز به شکل میلادی ISO (برای ذخیره/فیلتر)."""
    return _dt.date.today().isoformat()


_SLASHES = re.compile(r"[\/\-\.,\s]+")

# نویسه‌های جهت‌نما/نیم‌فاصله که بعضی صفحه‌کلیدها یا کپی‌کردن از PDF/پیام
# وارد کادر تاریخ می‌کنند و اگر حذف نشوند، عدد سالم هم «تاریخ نامعتبر» می‌شود.
_DATE_NOISE = dict.fromkeys(
    [0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x202A, 0x202B, 0x202C,
     0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069, 0xFEFF])


def parse_j(text: str) -> Optional[Tuple[int, int, int]]:
    """ورودی کاربر → تاریخ شمسی؛ تا حد امکان بخشنده است.

    نمونه‌های قابل قبول: 1405/07/22 ، ۱۴۰۵-۷-۲۲ ، 1405.07.22 ، 14050722
    و ترتیب روز/ماه/سال 22/07/1405 (چون خیلی‌ها تاریخ را این‌طور می‌نویسند).
    """
    if text is None:
        return None
    s = str(text).strip().translate(_DATE_NOISE)
    if not s:
        return None
    from .ptext import to_latin_digits

    s = to_latin_digits(s)
    parts = [p for p in _SLASHES.split(s) if p]
    if len(parts) == 1 and len(parts[0]) == 8 and parts[0].isdigit():
        parts = [parts[0][:4], parts[0][4:6], parts[0][6:]]
    if len(parts) == 2:  # 1405/07 → روز اول ماه
        parts = [parts[0], parts[1], "1"]
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    # اگر سال در قسمت آخر آمده باشد (22/07/1405) هم بپذیر. سال شمسی چهار
    # رقم است؛ در حالت سال‌اول (1405/07/22) قسمت اول چهاررقمی است و این
    # شرط به آن دست نمی‌زند.
    if len(parts[0]) <= 2 and len(parts[2]) == 4:
        jy, jm, jd = int(parts[2]), int(parts[1]), int(parts[0])
    else:
        jy, jm, jd = (int(p) for p in parts)
    if jm < 1 or jm > 12:
        return None
    # سال‌های خارج از محدودهٔ تقویم (مثلاً وقتی کاربر «9999» می‌نویسد) نباید
    # از month_length خطا بدهند؛ برای فیلتر و تاریخ‌سنجی فقط «نامعتبر» است.
    if not 1 <= jy < 3178:
        return None
    if jd < 1 or jd > month_length(jy, jm):
        return None
    return jy, jm, jd


def month_name(jm: int) -> str:
    return MONTHS[jm - 1] if 1 <= jm <= 12 else ""


def ym_label(jy: int, jm: int, fa: bool = False) -> str:
    """برچسب ماه برای گزارش‌ها: «مهر ۱۴۰۵»"""
    name = month_name(jm)
    if fa:
        from .ptext import fa_digits
        return f"{name} {fa_digits(str(jy))}"
    return f"{name} {jy}"


def weekday(jy: int, jm: int, jd: int) -> int:
    """۰ = شنبه ... ۶ = جمعه"""
    return (j2d(jy, jm, jd) + 2) % 7


def weekday_name(jy: int, jm: int, jd: int) -> str:
    return WEEKDAYS[weekday(jy, jm, jd)]


def pretty(jy: int, jm: int, jd: int, fa: bool = False) -> str:
    """نمایش خوانا: «چهارشنبه ۲۲ مهر ۱۴۰۵»"""
    text = f"{weekday_name(jy, jm, jd)} {jd} {month_name(jm)} {jy}"
    if fa:
        from .ptext import fa_digits
        return fa_digits(text)
    return text


def add_months(jy: int, jm: int, delta: int) -> Tuple[int, int]:
    """جابه‌جایی ماه‌ها (برای دکمه‌های ماه قبل/بعد در تقویم)."""
    index = (jy * 12 + (jm - 1)) + delta
    return index // 12, index % 12 + 1


def month_bounds_iso(jy: int, jm: int) -> Tuple[str, str]:
    """بازهٔ میلادی یک ماه شمسی: (اول ماه، آخر ماه) برای فیلترهای SQL."""
    start = to_gregorian(jy, jm, 1)
    nxt_y, nxt_m = add_months(jy, jm, 1)
    end = to_gregorian(nxt_y, nxt_m, 1) - _dt.timedelta(days=1)
    return start.isoformat(), end.isoformat()


def ym_from_iso_text(iso_text: str) -> Tuple[int, int]:
    """از تاریخ میلادی متنی → (سال شمسی، ماه شمسی)"""
    d = parse_g(iso_text)
    jy, jm, _ = to_jalali(d)
    return jy, jm
