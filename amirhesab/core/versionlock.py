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
from typing import Any, Dict, Tuple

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


__all__ = ["STATE_FILE", "OVERRIDE_ENV", "OldVersionError", "parse_version",
           "state_path", "minimum", "status", "override_active", "check",
           "record", "guard"]
