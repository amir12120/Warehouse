"""بررسی و انتخاب فونت: فقط فونتی که همهٔ نویسه‌های رابط را واقعاً رسم می‌کند.

چرا لازم است: بعضی سیستم‌ها فونت‌های «نمایشیِ» قدیمی فارسی مثل B Nazanin را
دارند که فقط ۲۸۸ گلیف دارد و نه جداکنندهٔ هزارگان (٬)، نه بولت (•)، نه منهای
ریاضی (−) را رسم می‌کند. برنامه قبلاً فقط *نام* فونت را با فهرست مقایسه می‌کرد،
پس همان فونت کل رابط را می‌گرفت و اعداد و نشانه‌ها به فونت دیگری می‌افتادند
(یا خالی می‌ماندند): همان «تداخل اعداد با فونت فارسی».

راه‌حل: جدول cmap فایل فونت خوانده می‌شود و فونتی پذیرفته می‌شود که تمام
نویسه‌های زیر را داشته باشد. هیچ وابستگی بیرونی لازم نیست (فقط کتابخانهٔ
استاندارد) و روی سیستم‌هایی که فونت را نمی‌توان پیدا کرد، انتخاب قدیمی
(فقط بر اساس نام) ادامه پیدا می‌کند.
"""

from __future__ import annotations

import os
import struct
import sys
from pathlib import Path
from typing import Callable, Iterable, Optional, Sequence, Tuple

# ------------------------------------------------------------------ نویسه‌ها

_PERSIAN = (
    "آابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی"
    "ءأؤإئءیىكةۀ"
)
_LATIN = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"

# نویسه‌هایی که رابط کاربری واقعاً چاپ می‌کند: ارقام (هر دو شکل)، حروف فارسی و
# لاتین، جداکننده‌ها و نشانه‌های آماری. ایموجی‌ها (⚠️ 🔒 ✅) عمداً نیستند چون
# ویندوز آن‌ها را با فونت ایموجی خودش می‌کشد و لازم نیست فونت متن داشته باشد.
REQUIRED_TEXT = (
    _LATIN
    + "۰۱۲۳۴۵۶۷۸۹"
    + "٠١٢٣٤٥٦٧٨٩"
    + _PERSIAN
    + "\u200c"                     # نیم‌فاصله
    + ",،٫٬./:-()«»!؟%٪×+•−—–‹›…"
)

# فونت‌هایی که به ترتیب اولویت آزمایش می‌شوند: اول فونت‌های فارسیِ مدرن، بعد
# فونت‌های ویندوز که فارسی، لاتین و نشانه‌ها را کامل دارند.
CANDIDATES = (
    "Vazirmatn", "Vazirmatn UI", "Vazir", "IRANSansX", "IRANSans",
    "Sahel", "Shabnam", "IRANYekan", "Noto Naskh Arabic",
    "Segoe UI", "Tahoma",
)

# فونت‌های نمایشیِ قدیمی فارسی: چند صد گلیف دارند، حروف لاتین و نشانه‌هایی مثل
# ٬ • − را ندارند و ارقام لاتین را هم فارسی می‌کشند؛ برای رابط کاربری مناسب
# نیستند و عمداً در CANDIDATES نیستند.
LEGACY_DISPLAY_FONTS = ("B Nazanin", "B Titr", "B Lotus", "B Zar", "B Badr",
                        "Traditional Arabic", "Arabic Typesetting")

FALLBACK_FAMILY = "Tahoma"

# توضیح‌های وضعیت (در تنظیمات و آزمون خودکار نمایش داده می‌شوند)
COMPLETE = "همهٔ نویسه‌ها بررسی شد"
UNVERIFIED = "پوشش گلیف بررسی نشد"

# ------------------------------------------------------------------ فایل فونت

def font_dirs() -> list[Path]:
    """پوشه‌هایی که ویندوز فونت‌ها را در آن‌ها نگه می‌دارد."""
    dirs: list[Path] = []
    windir = os.environ.get("WINDIR") or r"C:\Windows"
    dirs.append(Path(windir) / "Fonts")
    local = os.environ.get("LOCALAPPDATA")
    if local:
        # فونت‌هایی که کاربر بدون دسترسی مدیر نصب می‌کند (معمولاً فونت‌های فارسی)
        dirs.append(Path(local) / "Microsoft" / "Windows" / "Fonts")
    return dirs


def _registry_fonts() -> dict[str, str]:
    """نگاشت «نام فونت (TrueType)» → فایل، از رجیستری ویندوز."""
    if sys.platform != "win32":
        return {}
    import winreg

    out: dict[str, str] = {}
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(
                hive, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"
            ) as key:
                index = 0
                while True:
                    try:
                        name, value, _kind = winreg.EnumValue(key, index)
                    except OSError:
                        break
                    out[str(name)] = str(value)
                    index += 1
        except OSError:
            continue
    return out


_REGISTRY = None

# ------------------------------------------------------- فونت همراه برنامه

_BUNDLED_CACHE: Optional[list[Path]] = None


def bundled_dir() -> Path:
    """پوشهٔ فونت‌های همراه برنامه.

    در نسخهٔ بسته‌بندی‌شده، PyInstaller فایل‌ها را در ``_MEIPASS/fonts`` می‌گذارد و
    در اجرا از سورس، کنار خود پروژه در ``assets/fonts``.
    """
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / "fonts"
    return Path(__file__).resolve().parents[2] / "assets" / "fonts"


def bundled_files() -> list[Path]:
    """همهٔ فایل‌های فونت همراه برنامه (وزن‌های معمولی و بولد)."""
    global _BUNDLED_CACHE
    if _BUNDLED_CACHE is None:
        folder = bundled_dir()
        found: list[Path] = []
        if folder.is_dir():
            found = sorted(
                path for path in folder.iterdir()
                if path.suffix.lower() in (".ttf", ".ttc", ".otf")
            )
        _BUNDLED_CACHE = found
    return list(_BUNDLED_CACHE)


def bundled_fonts() -> dict[str, Path]:
    """نگاشت «نام خانواده» → فایل فونت همراه برنامه (مثلاً Vazirmatn).

    نمایندهٔ هر خانواده وزن معمولی (Regular) است؛ اگر نبود، اولین فایل همان خانواده.
    """
    out: dict[str, Path] = {}
    for path in bundled_files():
        family = path.stem.split("-")[0].strip()
        if not family:
            continue
        current = out.get(family)
        regular, current_regular = "regular" in path.stem.lower(), bool(
            current and "regular" in current.stem.lower()
        )
        if current is None or (regular and not current_regular):
            out[family] = path
    return out


def font_file(family: str) -> Optional[Path]:
    """فایل فونت یک خانوادهٔ فونت؛ اگر پیدا نشد None."""
    global _REGISTRY
    bundled = bundled_fonts().get(str(family).strip())
    if bundled is not None:
        return bundled
    if _REGISTRY is None:
        try:
            _REGISTRY = _registry_fonts()
        except Exception:  # noqa: BLE001 - نبود رجیستری نباید برنامه را ببندد
            _REGISTRY = {}
    needle = str(family).strip().lower().replace(" ", "")
    for name, value in _REGISTRY.items():
        base = name.split("(")[0].strip().lower().replace(" ", "")
        if base == needle:
            candidate = Path(value)
            if not candidate.is_absolute():
                for folder in font_dirs():
                    if (folder / candidate).is_file():
                        return folder / candidate
            elif candidate.is_file():
                return candidate
    # لااقل با نام فایل بگرد (بعضی فونت‌های نصب‌شدهٔ کاربر در رجیستری نیستند)
    for folder in font_dirs():
        if not folder.is_dir():
            continue
        plain = needle.replace("-", "") 
        for entry in folder.glob("*.tt[fc]"):
            stem = entry.stem.lower().replace(" ", "").replace("-", "")
            if stem == plain or stem.startswith(plain):
                return entry
    return None


# ------------------------------------------------------------------ پوشش گلیف

_CMAP_CACHE: dict[Path, set[int]] = {}


def cmap_codepoints(path: Path) -> set[int]:
    """کدپوینت‌هایی که فونت گلیف دارد (جدول cmap، فرمت ۴ یا ۱۲)."""
    path = Path(path)
    if path in _CMAP_CACHE:
        return _CMAP_CACHE[path]
    codes: set[int] = set()
    try:
        data = path.read_bytes()
    except OSError:
        _CMAP_CACHE[path] = codes
        return codes
    if len(data) < 12:
        _CMAP_CACHE[path] = codes
        return codes
    table_count = struct.unpack(">H", data[4:6])[0]
    cmap_offset = None
    for index in range(table_count):
        record = 12 + index * 16
        if data[record:record + 4] == b"cmap":
            cmap_offset = struct.unpack(">I", data[record + 8:record + 12])[0]
            break
    if cmap_offset is None:
        _CMAP_CACHE[path] = codes
        return codes
    sub_count = struct.unpack(">H", data[cmap_offset + 2:cmap_offset + 4])[0]
    subtables = []
    for index in range(sub_count):
        record = cmap_offset + 4 + index * 8
        platform, encoding, offset = struct.unpack(">HHI", data[record:record + 8])
        subtables.append((platform, encoding, cmap_offset + offset))
    best = None
    for wanted in ((3, 10), (3, 1), (0, 4), (0, 3), (0, 6), (0, 1), (0, 0)):
        for platform, encoding, offset in subtables:
            if (platform, encoding) == wanted:
                best = offset
                break
        if best is not None:
            break
    if best is None:
        _CMAP_CACHE[path] = codes
        return codes
    fmt = struct.unpack(">H", data[best:best + 2])[0]
    try:
        if fmt == 4:
            seg_x2 = struct.unpack(">H", data[best + 6:best + 8])[0]
            segments = seg_x2 // 2
            ends = struct.unpack(f">{segments}H", data[best + 14:best + 14 + seg_x2])
            starts = struct.unpack(
                f">{segments}H", data[best + 16 + seg_x2:best + 16 + 2 * seg_x2]
            )
            for start, end in zip(starts, ends):
                if start != 0xFFFF:
                    codes.update(range(start, min(end, 0xFFFE) + 1))
        elif fmt == 12:
            groups = struct.unpack(">I", data[best + 12:best + 16])[0]
            for index in range(groups):
                record = best + 16 + index * 12
                start, end, _glyph = struct.unpack(">III", data[record:record + 12])
                codes.update(range(start, end + 1))
    except struct.error:
        codes = set()
    _CMAP_CACHE[path] = codes
    return codes


def missing_chars(path: Path, text: str = REQUIRED_TEXT) -> list[str]:
    """نویسه‌هایی از ``text`` که فونت گلیفشان را ندارد (بدون تکرار، مرتب)."""
    codes = cmap_codepoints(path)
    if not codes:
        return []
    seen: list[str] = []
    for char in text:
        if char not in seen and ord(char) not in codes:
            seen.append(char)
    return seen


def covers(path: Path, text: str = REQUIRED_TEXT) -> bool:
    return not missing_chars(path, text)


def verify_family(family: str, required: str = REQUIRED_TEXT) -> Tuple[bool, str]:
    """(قابل‌استفاده؟, دلیل) برای یک خانوادهٔ فونت نصب‌شده.

    اگر فایل فونت پیدا نشود نمی‌توان بررسی کرد؛ در آن حالت خوش‌بینانه پذیرفته
    می‌شود تا انتخاب قبلی (فقط نام‌محور) روی سیستم‌های ناشناس از کار نیفتد.
    """
    path = font_file(family)
    if path is None:
        return True, UNVERIFIED
    missing = missing_chars(path, required)
    if missing:
        shown = " ".join(missing[:4])
        return False, f"{len(missing)} نویسه را ندارد (مثل {shown})"
    return True, COMPLETE


# ------------------------------------------------------------------ انتخاب

def choose_family(
    installed: Iterable[str],
    candidates: Sequence[str],
    verify: Callable[[str, str], Tuple[bool, str]] = verify_family,
    required: str = REQUIRED_TEXT,
) -> Tuple[str, str]:
    """اولین فونت نصب‌شده‌ای که همهٔ نویسه‌ها را دارد؛ وگرنه فونت فالبک.

    خروجی: (نام خانواده, توضیح). توضیح در تنظیمات و عیب‌یابی نمایش داده می‌شود.
    """
    available = {str(name) for name in installed}
    rejected: list[str] = []
    for name in candidates:
        if name not in available:
            continue
        try:
            ok, why = verify(name, required)
        except Exception:  # noqa: BLE001 - بررسی فونت نباید برنامه را ببندد
            ok, why = True, "verify-error"
        if ok:
            return name, why
        rejected.append(f"{name} ({why})")
    if rejected:
        return FALLBACK_FAMILY, "فونتی با پوشش کامل نبود: " + "، ".join(rejected)
    return FALLBACK_FAMILY, "فونت فارسی نصب‌شده‌ای پیدا نشد"


# ------------------------------------------------------------------ بارگذاری

_BUNDLED_REGISTERED = False


def register_bundled() -> list[str]:
    """فونت‌های همراه برنامه را برای همین اجرا فعال کن (یک‌بار).

    روی ویندوز با ``AddFontResourceExW`` و پرچم ``FR_PRIVATE`` فونت فقط در همین
    اجرا فعال می‌شود؛ نه نصب دستی لازم است و نه دسترسی مدیر. بعد از این کار،
    خانوادهٔ فونت در Tk دیده می‌شود و برنامه همان فونت کامل را برمی‌دارد.
    """
    global _BUNDLED_REGISTERED
    if _BUNDLED_REGISTERED:
        return []
    added = register_private(bundled_files())
    if added:
        _BUNDLED_REGISTERED = True
    return added


def register_private(paths: Iterable[Path]) -> list[str]:
    """ثبت فونت‌های همراه برنامه برای همین اجرا (بدون نیاز به نصب و دسترسی مدیر).

    روی ویندوز از AddFontResourceExW با پرچم FR_PRIVATE استفاده می‌کند تا فونت
    فقط در همین اجرا و برای همین کاربر فعال باشد. خروجی: نام فایل‌هایی که ثبت شدند.
    """
    if sys.platform != "win32":
        return []
    import ctypes

    FR_PRIVATE = 0x10
    added: list[str] = []
    for path in paths:
        path = Path(path)
        if not path.is_file():
            continue
        try:
            count = ctypes.windll.gdi32.AddFontResourceExW(
                str(path), FR_PRIVATE, 0
            )
        except Exception:  # noqa: BLE001
            continue
        if count:
            added.append(path.name)
    return added
