"""قفل ورود برنامه با رمز عددی (PIN).

هدف: بدون رمز، هیچ‌کس نتواند برنامه را روی رایانهٔ مغازه باز کند و اطلاعات فروش و
سود را ببیند. رمز با **PBKDF2-HMAC-SHA256** و نمک تصادفی ذخیره می‌شود؛ یعنی
متن رمز هیچ‌وقت در فایل اطلاعات نوشته نمی‌شود و از روی فایل هم قابل خواندن نیست.

قاعده‌ها:
- رمز فقط رقم است و حداقل ۴ رقم (تا ۱۲ رقم).
- تغییر یا برداشتن رمز، رمز فعلی را می‌خواهد.
- اگر رمز را فراموش کردی، با پارامتر خط فرمان `--reset-pin` می‌توانی روی همین
  رایانه بازنش کنی (کسی که به فایل اطلاعات دسترسی دارد، در هر حال مالک اطلاعات است).

هزینهٔ محاسبه: ۱۲۰٬۰۰۰ دور PBKDF2 روی رایانهٔ مغازه حدود ۰٫۱ ثانیه است — برای
کاربر سریع و برای حدس‌زدنِ رمز چهاررقمی کند.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Any, Dict, Optional

MIN_PIN_LENGTH = 4
MAX_PIN_LENGTH = 12
PBKDF2_ITERATIONS = 120_000

# کلیدهای ذخیره‌سازی در جدول meta
KEY_SALT = "pin_salt"
KEY_HASH = "pin_hash"
KEY_ITERATIONS = "pin_iterations"
KEY_SET_AT = "pin_set_at"


class PinError(Exception):
    """رمز وارد‌شده یا رمز جدید نامعتبر است."""


def normalize_pin(pin: Any) -> str:
    """ارقام فارسی/عربی را لاتین می‌کند و فاصله‌ها را می‌گیرد."""
    text = str(pin or "").strip()
    try:
        from .ptext import to_latin_digits
        text = to_latin_digits(text)
    except Exception:
        pass
    return text.replace(" ", "").replace("-", "")


def is_valid_pin(pin: Any) -> bool:
    text = normalize_pin(pin)
    return text.isdigit() and MIN_PIN_LENGTH <= len(text) <= MAX_PIN_LENGTH


def pin_problem(pin: Any) -> str:
    """پیام فارسی خطای رمز نامعتبر (برای نمایش به کاربر)."""
    text = normalize_pin(pin)
    if not text:
        return "رمز را وارد کنید."
    if not text.isdigit():
        return "رمز باید فقط رقم باشد (۰ تا ۹)."
    if len(text) < MIN_PIN_LENGTH:
        return f"رمز باید حداقل {MIN_PIN_LENGTH} رقم باشد."
    if len(text) > MAX_PIN_LENGTH:
        return f"رمز نمی‌تواند بیشتر از {MAX_PIN_LENGTH} رقم باشد."
    return ""


def make_hash(pin: Any, salt_hex: Optional[str] = None,
              iterations: int = PBKDF2_ITERATIONS) -> Dict[str, str]:
    """ساخت نمک و هش برای یک رمز تازه."""
    text = normalize_pin(pin)
    if not is_valid_pin(text):
        raise PinError(pin_problem(text) or "رمز نامعتبر است.")
    salt = salt_hex or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", text.encode("utf-8"),
                                 bytes.fromhex(salt), int(iterations))
    return {KEY_SALT: salt, KEY_HASH: digest.hex(), KEY_ITERATIONS: str(int(iterations))}


def check_hash(pin: Any, salt_hex: Any, hash_hex: Any, iterations: Any) -> bool:
    """مقایسهٔ امن رمز وارد‌شده با هش ذخیره‌شده."""
    try:
        iterations = int(iterations or PBKDF2_ITERATIONS)
    except (TypeError, ValueError):
        iterations = PBKDF2_ITERATIONS
    if not salt_hex or not hash_hex:
        return False
    try:
        digest = hashlib.pbkdf2_hmac("sha256", normalize_pin(pin).encode("utf-8"),
                                     bytes.fromhex(str(salt_hex)), iterations)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), str(hash_hex))


# ------------------------------------------------------------- کاربران و نقش‌ها
MIN_PASSWORD_LENGTH = 4
MAX_PASSWORD_LENGTH = 128

ROLE_LABELS = {"owner": "مدیر اصلی", "admin": "ادمین", "user": "کاربر"}
ROLE_ORDER = ("owner", "admin", "user")


def normalize_username(value: Any) -> str:
    """نام کاربری: فاصله‌های دوطرف گرفته می‌شود، حروف بزرگ/کوچک یکی می‌شوند."""
    return str(value or "").strip()


def username_key(value: Any) -> str:
    """کلید یکتای نام کاربری (بدون فاصله، حروف کوچک)."""
    return "".join(normalize_username(value).split()).casefold()


def normalize_password(value: Any) -> str:
    """رمز وارد‌شده را نرمال می‌کند.

    رمزهایی که فقط رقم (و فاصله) دارند مثل رمز قدیمی نرمال می‌شوند تا همان
    رمزی که کاربر قبلاً می‌شناخت، به‌عنوان رمز حساب هم کار کند.
    """
    raw = str(value or "").strip()
    if raw and all(ch.isdigit() or ch in " -" for ch in raw):
        return normalize_pin(raw)
    return raw


def password_problem(password: Any) -> str:
    """پیام فارسی خطای رمز نامعتبر (خالی = معتبر)."""
    text = normalize_password(password)
    if not text:
        return "رمز را وارد کنید."
    if len(text) < MIN_PASSWORD_LENGTH:
        return f"رمز باید حداقل {MIN_PASSWORD_LENGTH} نویسه باشد."
    if len(text) > MAX_PASSWORD_LENGTH:
        return f"رمز نمی‌تواند بیشتر از {MAX_PASSWORD_LENGTH} نویسه باشد."
    return ""


def username_problem(username: Any) -> str:
    text = normalize_username(username)
    if not text:
        return "نام کاربری را وارد کنید."
    if len(text) < 3:
        return "نام کاربری باید حداقل ۳ نویسه باشد."
    if len(text) > 32:
        return "نام کاربری نمی‌تواند بیشتر از ۳۲ نویسه باشد."
    if any(ch.isspace() for ch in text):
        return "نام کاربری نباید فاصله داشته باشد."
    return ""


def make_password(password: Any) -> Dict[str, str]:
    """نمک و هش تازه برای یک رمز کاربر."""
    text = normalize_password(password)
    if password_problem(text):
        raise PinError(password_problem(text))
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", text.encode("utf-8"),
                                 bytes.fromhex(salt), PBKDF2_ITERATIONS)
    return {KEY_SALT: salt, KEY_HASH: digest.hex(),
            KEY_ITERATIONS: str(PBKDF2_ITERATIONS)}


def check_password(password: Any, salt_hex: Any, hash_hex: Any,
                   iterations: Any = PBKDF2_ITERATIONS) -> bool:
    """مقایسهٔ امن رمز وارد‌شده با هش ذخیره‌شدهٔ کاربر."""
    try:
        rounds = int(iterations or PBKDF2_ITERATIONS)
    except (TypeError, ValueError):
        rounds = PBKDF2_ITERATIONS
    if not salt_hex or not hash_hex:
        return False
    try:
        digest = hashlib.pbkdf2_hmac("sha256", normalize_password(password).encode("utf-8"),
                                     bytes.fromhex(str(salt_hex)), rounds)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), str(hash_hex))


def can_manage_users(user: Optional[Dict[str, Any]]) -> bool:
    """آیا این کاربر می‌تواند کاربر بسازد یا کاربران را عوض کند؟"""
    return str((user or {}).get("role") or "") == "owner"


def can_access_settings(user: Optional[Dict[str, Any]]) -> bool:
    """آیا این کاربر به تنظیمات، پشتیبان‌گیری و دیتابیس دسترسی دارد؟"""
    return str((user or {}).get("role") or "") == "owner"


def role_label(role: Any) -> str:
    return ROLE_LABELS.get(str(role or ""), str(role or ""))


__all__ = ["MIN_PIN_LENGTH", "MAX_PIN_LENGTH", "PBKDF2_ITERATIONS", "PinError",
           "KEY_SALT", "KEY_HASH", "KEY_ITERATIONS", "KEY_SET_AT",
           "normalize_pin", "is_valid_pin", "pin_problem", "make_hash", "check_hash",
           "MIN_PASSWORD_LENGTH", "MAX_PASSWORD_LENGTH", "ROLE_LABELS", "ROLE_ORDER",
           "normalize_username", "username_key", "normalize_password",
           "password_problem", "username_problem", "make_password", "check_password",
           "can_manage_users", "can_access_settings", "role_label"]
