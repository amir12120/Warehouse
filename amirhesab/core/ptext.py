"""نرمال‌سازی متن فارسی و ابزارهای عددی.

هدف: وقتی کاربر «کلگی ۲۵ وات» تایپ می‌کند و روی برچسب جنس «کلگی 25W» نوشته شده،
یا جایی با «ي/ك» عربی تایپ شده، برنامه همان کالا را پیدا کند.
نرمال‌سازی فقط برای *جست‌وجو و کلید یکتایی* است؛ نام نمایشی دست‌نخورده می‌ماند.
"""

from __future__ import annotations

import re
import unicodedata
from typing import List, Optional

# ------------------------------------------------------------------ ارقام

_FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"
_LATIN_DIGITS = "0123456789"

_FA2EN = {ord(f): l for f, l in zip(_FA_DIGITS, _LATIN_DIGITS)}
_FA2EN.update({ord(a): l for a, l in zip(_AR_DIGITS, _LATIN_DIGITS)})
_EN2FA = {ord(l): f for f, l in zip(_FA_DIGITS, _LATIN_DIGITS)}

# نویسه‌های بی‌اثر: نیم‌فاصله، جهت‌نما، کشیده، اعراب
_ZERO_WIDTH = dict.fromkeys(
    [0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0xFEFF, 0x0640,
     0x064B, 0x064C, 0x064D, 0x064E, 0x064F, 0x0650, 0x0651, 0x0652,
     0x0653, 0x0654, 0x0655, 0x0670], None)

# یکسان‌سازی حروف عربی/فارسی
_CHAR_MAP = {
    "ي": "ی", "ى": "ی", "ﻯ": "ی", "ﻰ": "ی",
    "ك": "ک", "ﻙ": "ک",
    "ة": "ه", "ۀ": "ه", "ﻩ": "ه",
    "أ": "ا", "إ": "ا", "ٱ": "ا", "آ": "ا",
    "ؤ": "و", "ئ": "ی",
    "٫": "", "٬": "", "،": " ",
}

# هم‌معنی‌ها برای جست‌وجو (روی توکن‌ها اعمال می‌شود، نه روی نام نمایشی)
SYNONYMS = {
    "وات": "w",
    "واط": "w",
    "آمپر": "a",
    "امپر": "a",
    "میلی‌امپر": "ma",
    "میلی": "m",
    "ولت": "v",
    "اینچ": "in",
    "ساعت": "h",
}


def to_latin_digits(text: str) -> str:
    """همهٔ ارقام فارسی/عربی → ارقام لاتین."""
    return str(text).translate(_FA2EN)


def fa_digits(text) -> str:
    """ارقام لاتین → ارقام فارسی (برای نمایش)."""
    return str(text).translate(_EN2FA)


def normalize(text) -> str:
    """نرمال‌سازی یک‌بار و برای همیشه (هم برای نام کالا و هم برای پرس‌وجو)."""
    if text is None:
        return ""
    s = str(text)
    s = unicodedata.normalize("NFKC", s)
    s = to_latin_digits(s)
    s = s.translate(_ZERO_WIDTH)
    s = "".join(_CHAR_MAP.get(ch, ch) for ch in s)
    s = s.casefold()
    s = re.sub(r"\s+", " ", s)
    return s.strip()


_DIGIT_LETTER = re.compile(r"(?<=\d)(?=[^\d\s])|(?<=[^\d\s])(?=\d)")


def tokens(text) -> List[str]:
    """توکن‌های جست‌وجو با هم‌معنی‌ها؛ «25W» و «25 وات» هر دو → ['25','w']"""
    s = normalize(text)
    if not s:
        return []
    s = _DIGIT_LETTER.sub(" ", s)
    out = []
    for tok in s.split():
        out.append(SYNONYMS.get(tok, tok))
    return out


def search_hay(text) -> str:
    """رشتهٔ آمادهٔ جست‌وجو (توکن‌ها با فاصله) برای مقایسهٔ substring."""
    return " ".join(tokens(text))


# ------------------------------------------------------------------ اعداد

def format_thousands(value, fa: bool = False, sep: str = ",") -> str:
    """عدد را با جداکنندهٔ هر سه رقم از راست می‌نویسد: 3000 → «3,000».

    هنگام تایپ قیمت در برنامه استفاده می‌شود تا کاربر صفرها را اشتباه نشمارد.
    علامت منفی سرجایش می‌ماند و اگر ورودی عدد نباشد، دست‌نخورده برمی‌گردد.
    """
    try:
        number = int(parse_int(value, None))
    except (TypeError, ValueError):
        return str(value)
    if number is None:
        return str(value)
    text = f"{abs(number):,}".replace(",", sep)
    if number < 0:
        text = "-" + text
    return fa_digits(text) if fa else text


def parse_int(text, default: Optional[int] = None) -> Optional[int]:
    """ورودی کاربر (با ارقام فارسی، کاما، فاصله) → عدد صحیح.

    «۱٬۲۵۰٬۰۰۰ تومان» و «۱,۲۵۰,۰۰۰» و «1250000» و « 1,250,000 » هر چهار یک
    نتیجه می‌دهند؛ هم جداکنندهٔ عربی (٬) و هم کاما پذیرفته می‌شود تا عددهایی که
    نسخه‌های قبلی برنامه یا کاربر با صفحه‌کلید فارسی وارد کرده، درست خوانده شوند.
    """
    if text is None:
        return default
    if isinstance(text, int):
        return text
    s = to_latin_digits(str(text))
    s = s.replace(",", "").replace(" ", "").replace("\u00a0", "")
    s = re.sub(r"[^\d\-]", "", s)
    if s in ("", "-"):
        return default
    try:
        return int(s)
    except ValueError:
        return default


def format_num(value, fa: bool = False) -> str:
    """عدد با جداکنندهٔ هزارگان: 1,250,000 (یا ۱,۲۵۰,۰۰۰)

    وقتی «اعداد فارسی» روشن است فقط *ارقام* فارسی می‌شوند و جداکننده همان کاما
    می‌ماند. جداکنندهٔ عربی «٬» (U+066C) قبلاً چاپ می‌شد، ولی خیلی از فونت‌ها
    (مثلاً B Nazanin با ۲۸۸ گلیف) این نویسه را ندارند و ویندوز آن را از فونت
    دیگری می‌کشد؛ نتیجه، عددِ دو‌فونتی و ناخوانا بود. حالا تمام نویسه‌های خروجی
    این تابع در هر فونتی رسم می‌شوند.
    """
    if value is None:
        return "0"
    try:
        n = int(value)
    except (TypeError, ValueError):
        return str(value)
    negative = n < 0
    out = f"{abs(n):,}"
    if fa:
        out = fa_digits(out)
    return ("-" if negative else "") + out


def format_qty(value, fa: bool = False) -> str:
    return format_num(value, fa)


def normalize_name_key(name) -> str:
    """کلید یکتایی کالا: «کلگی ۲۵ وات» == «کلگی 25 وات»"""
    return normalize(name)


def clean_display_name(name) -> str:
    """نام نمایشی: فاصله‌های اضافه حذف، بقیه دست‌نخورده."""
    s = str(name or "")
    s = to_latin_digits(s)
    s = s.translate(_ZERO_WIDTH)
    s = re.sub(r"\s+", " ", s).strip()
    return s
