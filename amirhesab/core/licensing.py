# -*- coding: utf-8 -*-
"""لایسنس برنامه: کلید امضاشده که فقط روی یک رایانه کار می‌کند.

هدف: دکمهٔ «دانلود و نصب نسخهٔ جدید» و خودِ دانلود/نصب فقط روی رایانه‌ای انجام
شود که برایش کد لایسنس صادر شده است؛ پس یک نسخه از برنامه را نمی‌توان روی
رایانه‌های دیگر به‌روزرسانی کرد.

چطور کار می‌کند:

۱. برنامه از مشخصهٔ یکتای ویندوز (``MachineGuid``) یک شناسهٔ ۱۲۸ بیتی می‌سازد و
   آن را به‌صورت «کد درخواست» خوانا نشان می‌دهد.
۲. فروشنده با ابزار ``tools/license_tool.py`` و کلید خصوصی خودش، برای همان کد
   یک متن لایسنس امضا می‌کند: ``AHES1.<payload>.<signature>``.
۳. برنامه با کلید عمومیِ داخل خودش امضا را بررسی می‌کند، شناسهٔ رایانه را
   مقایسه می‌کند و تاریخ پایان را می‌سنجد. کلید خصوصی هیچ‌وقت در برنامه نیست.

امضا RSA با PKCS#1 v1.5 و SHA-256 است و فقط برای *بررسی* در برنامه پیاده شده؛
بنابراین ساختن لایسنس بدون کلید خصوصی فروشنده ممکن نیست. فایل لایسنس بیرون از
پوشهٔ برنامه و در پوشهٔ دادهٔ ویندوز نگه داشته می‌شود تا با نصب دوباره یا
بازیابی اطلاعات جابه‌جا نشود.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import platform
import uuid
from datetime import date
from typing import Any, Dict, Optional

from .db import data_dir

LICENSE_FILE = "license.json"
# شناسهٔ کلیدهای مصرف‌شده؛ جدا از فایل لایسنس نگه داشته می‌شود تا پاک‌کردن
# فایل لایسنس، کلید مصرف‌شده را دوباره زنده نکند.
USED_FILE = "license-used.json"
PREFIX = "AHES1"
# مقدار «رایانه» در لایسنس‌های آزاد: به هیچ رایانه‌ای گره نمی‌خورند و روی
# اولین رایانه‌ای که کلید در آن ثبت شود کار می‌کنند (بدون کد درخواست).
ANY_MACHINE = "*"

# کلید عمومی فروشنده (فقط برای بررسی امضا). کلید خصوصی در مخزن نیست.
PUBLIC_KEY_N = int(
    "92b938ab7073fb43198e045804f4882edbe7dfa858b423fe4b46a4ab646530ee0336af0bb70608cf56c4"
    "50a6b9f8785a362461d01e34feb1b5681618d038e53e139dcc2028c00d44202aa87ab2dd4a17ac4d74ba"
    "ac13e065da10d9697126a43f2cc966ee9b5d1a67139aae6c001aa1ebc6f6339a28e0e313b7382fc9c2a61"
    "723486bbd0222e19a93e35d2b792df99b30947a77971983a72e08cdae5133e9293220b2e3eb077cdfb40c"
    "0f4923cf5f08455bf2ef9f040d7445947c590088a1fe1afb2831e278bd3d9d3d98482fe3e31f56231632"
    "222b85aec4a964087967481b74638dd44f26d4219e84ccca836a617354ede3a5c3f9a6edc7c2aedb82425"
    "4471d", 16)
PUBLIC_KEY_E = 65537

# پیشوند DigestInfo برای SHA-256 در PKCS#1 v1.5
_SHA256_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")
_MIN_RSA_BYTES = 62          # کوچک‌ترین کلیدی که این امضا در آن جا می‌شود


class LicenseError(Exception):
    """کد لایسنس نامعتبر است یا برای این رایانه صادر نشده است."""


# ------------------------------------------------------------------ شناسهٔ رایانه
def _machine_guid() -> str:
    """شناسهٔ یکتای نصب ویندوز؛ با تغییر نام رایانه یا شبکه عوض نمی‌شود."""
    if os.name != "nt":
        return ""
    try:
        import winreg
    except ImportError:                      # pragma: no cover - فقط ویندوز
        return ""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SOFTWARE\Microsoft\Cryptography", 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
            value, _kind = winreg.QueryValueEx(key, "MachineGuid")
        return str(value or "").strip()
    except OSError:
        return ""


def machine_id() -> str:
    """شناسهٔ ۳۲ نویسه‌ای (هگز) همین رایانه؛ ورودی کد درخواست و لایسنس."""
    guid = _machine_guid()
    if guid:
        seed = "AmirHesab|" + guid
    else:                                    # رایانهٔ غیرویندوزی یا بدون دسترسی
        seed = "AmirHesab|" + platform.node() + "|" + f"{uuid.getnode():012x}"
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]


def request_code(machine: Optional[str] = None) -> str:
    """کد درخواست خوانا (گروه‌های چهارنویسه‌ای) برای فرستادن به فروشنده."""
    raw = bytes.fromhex(machine or machine_id())
    text = base64.b32encode(raw).decode("ascii").rstrip("=")
    return "-".join(text[index:index + 4] for index in range(0, len(text), 4))


def parse_request_code(text: Any) -> str:
    """کد درخواستِ چسبانده‌شده را به شناسهٔ رایانه برمی‌گرداند."""
    compact = "".join(ch for ch in str(text or "").upper() if ch.isalnum())
    if not compact:
        raise LicenseError("کد درخواست خالی است.")
    # چسباندن دستی کد، ۰ و ۱ را با O و I اشتباه می‌گیرد؛ اصلاح می‌کنیم.
    compact = compact.replace("0", "O").replace("1", "I")
    try:
        raw = base64.b32decode(compact + "=" * (-len(compact) % 8))
    except Exception:
        raise LicenseError("کد درخواست قابل خواندن نیست؛ دوباره کپی کنید.")
    if len(raw) != 16:
        raise LicenseError("کد درخواست کامل نیست؛ همهٔ نویسه‌ها را کپی کنید.")
    return raw.hex()


# ------------------------------------------------------------------ امضای RSA
def rsa_key_bytes(n: int) -> int:
    return (int(n).bit_length() + 7) // 8


def _emsa_pkcs1_v15_sha256(message: bytes, size: int) -> bytes:
    encoded = _SHA256_DIGEST_INFO + hashlib.sha256(message).digest()
    if size < len(encoded) + 11:
        raise LicenseError("کلید امضا برای این داده کوتاه است.")
    pad = b"\xff" * (size - len(encoded) - 3)
    return b"\x00\x01" + pad + b"\x00" + encoded


def verify_signature(message: bytes, signature: bytes,
                     n: Optional[int] = None, e: Optional[int] = None) -> bool:
    """بررسی امضای RSA/PKCS#1 v1.5-SHA256؛ هر ناسازگاری یعنی «نامعتبر»."""
    modulus = int(PUBLIC_KEY_N if n is None else n)
    exponent = int(PUBLIC_KEY_E if e is None else e)
    if modulus <= 0 or exponent <= 0:
        return False
    size = rsa_key_bytes(modulus)
    if size < _MIN_RSA_BYTES or len(signature) != size:
        return False
    value = int.from_bytes(signature, "big")
    if not 0 < value < modulus:
        return False
    actual = pow(value, exponent, modulus).to_bytes(size, "big")
    try:
        expected = _emsa_pkcs1_v15_sha256(message, size)
    except LicenseError:
        return False
    return hmac.compare_digest(actual, expected)


def sign_message(message: bytes, n: int, d: int) -> bytes:
    """امضای داده با کلید خصوصی؛ فقط ابزار فروشنده از آن استفاده می‌کند."""
    size = rsa_key_bytes(n)
    value = int.from_bytes(_emsa_pkcs1_v15_sha256(message, size), "big")
    return pow(value, int(d), int(n)).to_bytes(size, "big")


# ------------------------------------------------------------------ ساخت و بررسی
def license_payload(machine: str, *, customer: str = "", expires: str = "",
                    license_id: str = "") -> Dict[str, str]:
    return {
        "v": 1,
        "m": str(machine or "").strip() or ANY_MACHINE,
        "c": str(customer or ""),
        "i": str(license_id or uuid.uuid4().hex[:8]),
        "d": date.today().isoformat(),
        "x": str(expires or ""),
    }


def make_license(machine: str, n: int, d: int, *, customer: str = "",
                 expires: str = "", license_id: str = "") -> str:
    """ساخت متن لایسنس امضاشده (برای ابزار فروشنده)."""
    payload = license_payload(machine, customer=customer, expires=expires,
                              license_id=license_id)
    body = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")
    signature = sign_message(body, n, d)
    return f"{PREFIX}.{_b64encode(body)}.{_b64encode(signature)}"


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64decode(text: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(str(text) + "=" * (-len(str(text)) % 4))
    except Exception:
        raise LicenseError("کد لایسنس قابل خواندن نیست؛ کامل و بدون تغییر بچسبانید.")


def verify_license(text: Any, *, machine: Optional[str] = None,
                   today: Optional[date] = None) -> Dict[str, Any]:
    """اعتبارسنجی کامل: امضا، وابستگی به رایانه و تاریخ پایان."""
    parts = str(text or "").strip().split(".")
    if len(parts) != 3 or parts[0].strip().upper() != PREFIX:
        raise LicenseError("این متن، کد لایسنس امیرحساب نیست.")
    body = _b64decode(parts[1])
    signature = _b64decode(parts[2])
    if not verify_signature(body, signature):
        raise LicenseError("امضای کد لایسنس معتبر نیست؛ کد را کامل و بدون تغییر بچسبانید.")
    try:
        payload = json.loads(body.decode("utf-8"))
    except Exception:
        raise LicenseError("محتوای کد لایسنس قابل خواندن نیست.")
    try:
        version = int(payload.get("v") or 0) if isinstance(payload, dict) else 0
    except (TypeError, ValueError):
        version = 0
    if version != 1:
        raise LicenseError("نسخهٔ این کد لایسنس پشتیبانی نمی‌شود.")
    licensed = str(payload.get("m") or "")
    expected = str(machine or machine_id())
    if licensed != ANY_MACHINE and licensed != expected:
        raise LicenseError("این لایسنس برای رایانهٔ دیگری صادر شده است.")
    expires = str(payload.get("x") or "").strip()
    if expires:
        try:
            until = date.fromisoformat(expires)
        except ValueError:
            raise LicenseError("تاریخ پایان لایسنس قابل خواندن نیست.")
        if (today or date.today()) > until:
            raise LicenseError(f"اعتبار این لایسنس در {expires} تمام شده است.")
    return payload


# ------------------------------------------------------------------ ذخیره و وضعیت
def license_path():
    return data_dir() / LICENSE_FILE


def used_path():
    return data_dir() / USED_FILE


def used_ids() -> tuple:
    """شناسهٔ کلیدهایی که قبلاً به نصب رسیده‌اند."""
    try:
        data = json.loads(used_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ()
    if isinstance(data, list):
        return tuple(str(item) for item in data)
    return ()


def _remember_used(license_id: str) -> None:
    ids = list(used_ids())
    if not license_id or license_id in ids:
        return
    ids.append(license_id)
    path = used_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(ids, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, path)


def activate(text: Any) -> Dict[str, Any]:
    """ثبت کد لایسنس روی همین رایانه (پس از بررسی کامل).

    هر کلید فقط یک‌بار به نصب می‌رسد؛ کلید مصرف‌شده دوباره پذیرفته نمی‌شود.
    """
    payload = verify_license(text)
    if str(payload.get("i") or "") in used_ids():
        raise LicenseError("این کد لایسنس قبلاً استفاده شده است؛ از فروشنده کد تازه"
                           " بگیرید.")
    path = license_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(str(text).strip(), encoding="utf-8")
    os.replace(temp, path)
    return payload


def stored_text() -> str:
    try:
        path = license_path()
        return path.read_text(encoding="utf-8") if path.is_file() else ""
    except OSError:
        return ""


def current() -> Dict[str, Any]:
    """محتوای لایسنس ثبت‌شده؛ اگر نباشد یا معتبر نباشد خطا می‌دهد."""
    text = stored_text()
    if not text:
        raise LicenseError("لایسنس روی این رایانه ثبت نشده است.")
    payload = verify_license(text)
    if str(payload.get("i") or "") in used_ids():
        raise LicenseError("این کد لایسنس قبلاً استفاده شده است؛ از فروشنده کد تازه"
                           " بگیرید.")
    return payload


def consume() -> Dict[str, Any]:
    """کلید را مصرف می‌کند (هنگام شروع نصب نسخهٔ جدید).

    از این لحظه همین کلید دیگر پذیرفته نمی‌شود و برای نصب بعدی کلید تازه لازم
    است. اگر دانلود یا شروع نصب شکست بخورد، مصرف انجام نمی‌شود.
    """
    payload = current()
    _remember_used(str(payload.get("i") or ""))
    try:
        license_path().unlink()
    except OSError:
        pass
    return payload


def status() -> Dict[str, Any]:
    """وضعیت لایسنس برای نمایش در تنظیمات."""
    state: Dict[str, Any] = {
        "active": False, "customer": "", "expires": "", "issued": "",
        "license_id": "", "used": len(used_ids()), "any_machine": False,
        "request_code": request_code(), "message": "", "path": str(license_path()),
    }
    text = stored_text()
    if not text:
        state["message"] = ("لایسنس ثبت نشده است؛ برای دریافت نسخهٔ جدید، کد لایسنس "
                            "این رایانه را از فروشنده بگیرید و ثبت کنید.")
        return state
    try:
        payload = verify_license(text)
    except LicenseError as exc:
        state["message"] = str(exc)
        return state
    if str(payload.get("i") or "") in used_ids():
        # فایل لایسنس دستی برگردانده شده است؛ کلید مصرف‌شده دوباره زنده نمی‌شود.
        state["message"] = ("این کد لایسنس قبلاً مصرف شده است؛ برای به‌روزرسانی"
                            " بعدی از فروشنده کد تازه بگیرید.")
        return state
    state.update(active=True, customer=str(payload.get("c") or ""),
                 expires=str(payload.get("x") or ""), issued=str(payload.get("d") or ""),
                 license_id=str(payload.get("i") or ""),
                 any_machine=str(payload.get("m") or "") == ANY_MACHINE)
    message = "لایسنس فعال است (یک‌بارمصرف"
    message += "، بدون گره به رایانه)" if state["any_machine"] else ")"
    if state["customer"]:
        message += f" — {state['customer']}"
    message += (f" — تا {state['expires']}" if state["expires"]
                else " — بدون تاریخ پایان")
    message += " — با شروع نصب نسخهٔ جدید مصرف می‌شود."
    state["message"] = message
    return state


def require() -> Dict[str, Any]:
    """برای مسیرهای دانلود/نصب: بدون لایسنس معتبر خطای فارسی می‌دهد."""
    state = status()
    if not state["active"]:
        raise LicenseError(
            f"{state['message']}\n\nکد درخواست این رایانه:\n{state['request_code']}")
    return state


__all__ = ["LICENSE_FILE", "USED_FILE", "PREFIX", "ANY_MACHINE", "PUBLIC_KEY_N",
           "PUBLIC_KEY_E",
           "LicenseError", "machine_id", "request_code", "parse_request_code",
           "rsa_key_bytes", "verify_signature", "sign_message", "license_payload",
           "make_license", "verify_license", "license_path", "used_path", "used_ids",
           "activate", "stored_text", "current", "consume", "status", "require"]
