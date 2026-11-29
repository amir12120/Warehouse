# -*- coding: utf-8 -*-
"""قفل نسخه: بعد از هر به‌روزرسانی، نسخهٔ قدیمی روی همین رایانه اجرا نمی‌شود.

شمارهٔ «کمترین نسخهٔ مجاز» در پوشهٔ دادهٔ ویندوز
(``%LOCALAPPDATA%\\AmirHesab\\install-state.json``) نگه داشته می‌شود؛ یعنی
بیرون از پوشهٔ برنامه و بیرون از فایل اطلاعات. پس با نصب دوبارهٔ برنامه،
بازیابی پشتیبان یا اجرای یک exe قدیمی از پوشهٔ دیگری، آن نسخه باز نمی‌شود و
کاربر باید نسخهٔ تازه را نصب کند.

اگر نیاز شد نسخهٔ قدیمی‌تری را عمداً اجرا کنید (پشتیبانی/عیب‌یابی)، متغیر
محیطی ``AMIRHESAB_ALLOW_OLD_VERSION=1`` این قفل را برای همان اجرا باز می‌کند.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from .. import VERSION
from .db import data_dir

STATE_FILE = "install-state.json"
# فقط برای پشتیبانی: اجرای عمدی نسخهٔ قدیمی‌تر
OVERRIDE_ENV = "AMIRHESAB_ALLOW_OLD_VERSION"


class OldVersionError(Exception):
    """نسخهٔ در حال اجرا از نسخهٔ ثبت‌شده روی این رایانه قدیمی‌تر است."""

    def __init__(self, running: str, minimum: str):
        self.running = str(running)
        self.minimum = str(minimum)
        super().__init__(
            f"این نسخه ({self.running}) از نسخه‌ای که روی این رایانه نصب شده "
            f"({self.minimum}) قدیمی‌تر است و اجرا نمی‌شود. لطفاً نسخهٔ تازه را "
            "نصب کنید.")


def parse_version(value: Any) -> Tuple[int, int, int]:
    """«1.18.1» یا «v1.18.1» → (۱، ۱۸، ۱)."""
    text = str(value or "").strip().lstrip("vV")
    numbers = []
    for part in text.split(".")[:3]:
        digits = "".join(ch for ch in part if ch.isdigit())
        numbers.append(int(digits) if digits else 0)
    while len(numbers) < 3:
        numbers.append(0)
    return (numbers[0], numbers[1], numbers[2])


def state_path() -> Path:
    return data_dir() / STATE_FILE


def _read() -> Dict[str, Any]:
    try:
        # utf-8-sig: فایل را با یا بدون BOM می‌خواند (نصب‌کننده آن را می‌نویسد)
        data = json.loads(state_path().read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def minimum() -> str:
    """کمترین نسخهٔ مجاز روی این رایانه ('' یعنی هنوز چیزی ثبت نشده)."""
    return str(_read().get("version") or "")


def status() -> Dict[str, Any]:
    data = _read()
    return {"version": VERSION, "minimum": str(data.get("version") or ""),
            "updated_at": str(data.get("updated_at") or ""),
            "path": str(state_path())}


def override_active() -> bool:
    return str(os.environ.get(OVERRIDE_ENV) or "").strip().lower() in (
        "1", "true", "yes", "on")


def check(running: str = VERSION) -> None:
    """اگر نسخهٔ در حال اجرا از ثبت‌شده قدیمی‌تر باشد خطا می‌دهد."""
    recorded = minimum()
    if not recorded or override_active():
        return
    if parse_version(running) < parse_version(recorded):
        raise OldVersionError(running, recorded)


def record(version: str = VERSION) -> str:
    """نسخهٔ اجراشده را به‌عنوان کمترین نسخهٔ مجاز ثبت می‌کند (هرگز پایین نمی‌آید)."""
    current = minimum()
    if current and parse_version(version) < parse_version(current):
        return current
    payload = {"version": str(version),
               "updated_at": _dt.datetime.now().isoformat(timespec="seconds")}
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, path)
    return str(version)


def guard(running: str = VERSION) -> Dict[str, Any]:
    """کنترل در شروع برنامه: نسخهٔ قدیمی رد می‌شود و نسخهٔ تازه ثبت می‌گردد."""
    check(running)
    record(running)
    return status()


# ------------------------------------------------------------------ مهلت نسخه
# نسخهٔ قدیمی عمداً بی‌پایان کار نمی‌کند: از لحظه‌ای که نسخهٔ تازه‌تر روی گیت‌هاب
# منتشر می‌شود، حداکثر ``GRACE_DAYS`` روز وقت هست و بعد برنامه فقط با نسخهٔ
# تازه باز می‌شود. تاریخ انتشار از خودِ گیت‌هاب خوانده می‌شود؛ اگر در دسترس
# نبود (نسخهٔ «web» تاریخ ندارد) مهلت از اولین باری که آن نسخه دیده شده شمرده
# می‌شود تا اگر اینترنت هم قطع شود شمارش عقب نیفتد.
GRACE_DAYS = 14
GRACE_ENV = "AMIRHESAB_UPDATE_GRACE_DAYS"
WATCH_FILE = "update-watch.json"


def grace_days() -> int:
    """مهلت پیش‌فرض (روز)؛ برای آزمون یا پشتیبانی با متغیر محیطی قابل تغییر."""
    raw = str(os.environ.get(GRACE_ENV) or "").strip()
    if raw:
        try:
            value = int(raw)
        except ValueError:
            value = -1
        if value >= 0:
            return value
    return GRACE_DAYS


def watch_path() -> Path:
    """فایل یادداشت «نسخهٔ تازه‌تر دیده شد»، بیرون از پوشهٔ برنامه."""
    return data_dir() / WATCH_FILE


def _read_watch() -> Dict[str, Any]:
    try:
        data = json.loads(watch_path().read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _moment(value: Any) -> Optional[_dt.datetime]:
    """تاریخ ISO (با Z یا بدون آن) → datetime محلی و بدون منطقهٔ زمانی."""
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = _dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            return _dt.datetime.combine(_dt.date.fromisoformat(text[:10]),
                                        _dt.time())
        except ValueError:
            return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def _norm(version: Any) -> str:
    return ".".join(str(part) for part in parse_version(version))


def deadline_state(version: Any, released_at: Any = "", first_seen: Any = "",
                   now: Optional[_dt.datetime] = None) -> Dict[str, Any]:
    """وضعیت مهلت نسخهٔ ``version`` نسبت به نسخهٔ در حال اجرا."""
    now = now or _dt.datetime.now()
    days = grace_days()
    start = _moment(released_at) or _moment(first_seen) or now
    end = start + _dt.timedelta(days=days)
    left = (end - now).total_seconds()
    days_left = 0
    if left > 0:
        days_left = int((left + 86399) // 86400)
    return {
        "version": _norm(version),
        "grace_days": days,
        "started_at": start.isoformat(timespec="minutes"),
        "deadline": end.isoformat(timespec="minutes"),
        "days_left": days_left,
        "expired": bool(now >= end),
    }


def note_release(version: Any, released_at: Any = "",
                 now: Optional[_dt.datetime] = None) -> Dict[str, Any]:
    """نسخهٔ تازه‌تر را ثبت می‌کند و مهلتش را برمی‌گرداند.

    این تابع هر بار در شروع برنامه (و در «بررسی نسخهٔ جدید» تنظیمات) صدا زده
    می‌شود تا تاریخ اولین مشاهده محفوظ بماند و مهلت هیچ‌وقت از نو شروع نشود.
    """
    now = now or _dt.datetime.now()
    text = _norm(version)
    if parse_version(text) <= parse_version(VERSION):
        return {"version": text, "grace_days": grace_days(), "expired": False,
                "days_left": None, "started_at": "", "deadline": ""}
    data = _read_watch()
    same = str(data.get("version") or "") == text
    first_seen = str(data.get("first_seen") or "") if same else ""
    if not first_seen:
        first_seen = now.isoformat(timespec="seconds")
    released = str(released_at or (data.get("released_at") if same else "") or "")
    payload = {"version": text, "released_at": released, "first_seen": first_seen}
    try:
        path = watch_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(path.name + ".tmp")
        temp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, path)
    except OSError:
        pass
    return deadline_state(text, released, first_seen, now)


def watch_info(now: Optional[_dt.datetime] = None) -> Dict[str, Any]:
    """آخرین نسخهٔ دیده‌شده و وضعیت مهلتش (بدون تغییر فایل)."""
    data = _read_watch()
    version = str(data.get("version") or "")
    if not version:
        return {}
    return deadline_state(version, str(data.get("released_at") or ""),
                          str(data.get("first_seen") or ""), now)


def update_required(now: Optional[_dt.datetime] = None) -> Dict[str, Any]:
    """اگر مهلت نسخهٔ در حال اجرا تمام شده باشد، وضعیت مهلت را برمی‌گرداند.

    وقتی خروجی خالی است یعنی هنوز می‌توان با این نسخه کار کرد.
    """
    state = watch_info(now)
    if not state or state.get("expired") is not True:
        return {}
    if parse_version(state.get("version")) <= parse_version(VERSION):
        return {}
    return state


__all__ = ["STATE_FILE", "OVERRIDE_ENV", "OldVersionError", "parse_version",
           "state_path", "minimum", "status", "override_active", "check",
           "record", "guard", "GRACE_DAYS", "GRACE_ENV", "WATCH_FILE",
           "grace_days", "watch_path", "deadline_state", "note_release",
           "watch_info", "update_required"]
