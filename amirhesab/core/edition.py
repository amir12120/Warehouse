# -*- coding: utf-8 -*-
"""نسخهٔ دمو: مهلت آزمایشی ۷ روزهٔ گره‌خورده به همین ویندوز.

نسخهٔ دمو از همان کد نسخهٔ اصلی ساخته می‌شود؛ فقط یک نشانهٔ ساخت (``_edition_build``)
داخل exe می‌گوید این بسته دمو است. برای همین پاک‌کردن هیچ فایلی کنار برنامه
دمو بودن آن را عوض نمی‌کند.

مهلت آزمایش از **اولین اجرا روی این ویندوز** شمرده می‌شود و در دو جای مستقل
نگه داشته می‌شود:

* رجیستری کاربر: ``HKCU\\Software\\AmirHesab`` (Edition / TrialStart / InstalledAt)
* فایل لنگر: ``%APPDATA%\\AmirHesab\\install.json``

هیچ‌کدام داخل پوشهٔ دادهٔ برنامه نیستند؛ پس «حذف اطلاعات» یا نصب دوباره مهلت را
از نو شروع نمی‌کند. اگر یکی از دو نسخه دست‌کاری شود، **قدیمی‌ترین** تاریخ شروع
ملاک است تا با پاک‌کردن یک نسخه مهلت تازه به دست نیاید.

پس از پایان مهلت، برنامه دیگر باز نمی‌شود (نه فقط بعضی صفحه‌ها) و تنها راه
ادامه، نسخهٔ اصلی است.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Optional

from .. import APP_FOLDER

DEMO = "demo"
FULL = "full"
DEFAULT_TRIAL_DAYS = 7

ANCHOR_FILE = "install.json"
REG_PATH = r"Software\AmirHesab"
ENV_EDITION = "AMIRHESAB_EDITION"          # برای آزمون/اجرای دستی از سورس
ENV_STATE_DIR = "AMIRHESAB_MACHINE_STATE_DIR"   # تغییر مسیر فایل لنگر در آزمون‌ها
ENV_NO_REGISTRY = "AMIRHESAB_NO_REGISTRY"       # آزمون‌ها نباید رجیستری واقعی را دست بزنند

# نشانهٔ ساخت: فقط در بستهٔ دمو وجود دارد (فایلش با اسکریپت ساخت نوشته و پاک می‌شود).
try:  # pragma: no cover - در نسخهٔ اصلی این ماژول وجود ندارد
    from ._edition_build import EDITION as _BUILD_EDITION  # type: ignore
    from ._edition_build import TRIAL_DAYS as _BUILD_TRIAL_DAYS  # type: ignore
except Exception:  # noqa: BLE001 - نبودنش یعنی نسخهٔ اصلی
    _BUILD_EDITION = ""
    _BUILD_TRIAL_DAYS = DEFAULT_TRIAL_DAYS


def _trial_days(value: Any) -> int:
    try:
        days = int(value)
    except (TypeError, ValueError):
        days = DEFAULT_TRIAL_DAYS
    return max(1, min(days, 365))


def edition() -> str:
    """«demo» یا «full»؛ پیش‌فرض نسخهٔ اصلی است."""
    env = str(os.environ.get(ENV_EDITION) or "").strip().lower()
    if env in (DEMO, FULL):
        return env
    build = str(_BUILD_EDITION or "").strip().lower()
    if build in (DEMO, FULL):
        return build
    return FULL


def is_demo() -> bool:
    return edition() == DEMO


def trial_days() -> int:
    env = str(os.environ.get("AMIRHESAB_TRIAL_DAYS") or "").strip()
    if env:
        return _trial_days(env)
    return _trial_days(_BUILD_TRIAL_DAYS)


# ------------------------------------------------------------------ وضعیت ماشین
def _registry_enabled() -> bool:
    if os.name != "nt":
        return False
    flag = str(os.environ.get(ENV_NO_REGISTRY) or "").strip().lower()
    return flag not in ("1", "true", "yes", "on")


def _read_registry() -> Dict[str, str]:
    if not _registry_enabled():
        return {}
    try:
        import winreg
    except ImportError:  # pragma: no cover - فقط ویندوز
        return {}
    out: Dict[str, str] = {}
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATH) as key:
            for name in ("Edition", "TrialStart", "InstalledAt"):
                try:
                    out[name] = str(winreg.QueryValueEx(key, name)[0] or "")
                except OSError:
                    continue
    except OSError:
        return {}
    return out


def _write_registry(values: Dict[str, str]) -> None:
    if not _registry_enabled():
        return
    try:
        import winreg
    except ImportError:  # pragma: no cover
        return
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_PATH) as key:
            for name, value in values.items():
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, str(value))
    except OSError:
        pass


def anchor_path() -> Path:
    override = str(os.environ.get(ENV_STATE_DIR) or "").strip()
    if override:
        return Path(override) / ANCHOR_FILE
    base = (os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
            or str(Path.home()))
    return Path(base) / APP_FOLDER / ANCHOR_FILE


def _read_anchor() -> Dict[str, Any]:
    try:
        data = json.loads(anchor_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_anchor(values: Dict[str, Any]) -> None:
    path = anchor_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(path.name + ".tmp")
        temp.write_text(json.dumps(values, ensure_ascii=False, sort_keys=True),
                        encoding="utf-8")
        os.replace(temp, path)
    except OSError:
        pass


def machine_state() -> Dict[str, str]:
    """وضعیت ثبت‌شدهٔ همین ویندوز، از هر دو منبع (قدیمی‌ترین تاریخ شروع ملاک است)."""
    registry = _read_registry()
    anchor = _read_anchor()
    edition_value = str(registry.get("Edition") or anchor.get("edition") or "").lower()
    starts = [str(value).strip() for value in
              (registry.get("TrialStart"), anchor.get("trial_start")) if value]
    installed = [str(value).strip() for value in
                 (registry.get("InstalledAt"), anchor.get("installed_at")) if value]
    return {
        "edition": edition_value if edition_value in (DEMO, FULL) else "",
        "trial_start": min(starts) if starts else "",
        "installed_at": min(installed) if installed else "",
    }


def set_install(edition_value: str, *, trial_start: str = "", keep_trial: bool = True) -> Dict[str, str]:
    """ثبت نصب روی این ویندوز (نصب‌کننده یا اولین اجرا).

    ``keep_trial`` تاریخ شروع موجود را نگه می‌دارد؛ اگر تاریخ تازه قدیمی‌تر باشد
    هم همان قدیمی‌ترین می‌ماند تا نصب دوباره مهلت را از نو شروع نکند.
    """
    value = str(edition_value or "").strip().lower()
    if value not in (DEMO, FULL):
        value = FULL
    state = machine_state()
    start = str(trial_start or "").strip()
    if keep_trial and state.get("trial_start"):
        start = min([state["trial_start"], start]) if start else state["trial_start"]
    stamp = datetime.now().replace(microsecond=0).isoformat(" ")
    values = {"Edition": value, "TrialStart": start,
              "InstalledAt": state.get("installed_at") or stamp}
    _write_registry(values)
    _write_anchor({"edition": value, "trial_start": start,
                   "installed_at": values["InstalledAt"]})
    return machine_state()


def clear_install(*, keep_trial: bool = True) -> None:
    """حذف نشانهٔ نصب (هنگام حذف نسخهٔ اصلی)؛ تاریخ مهلت دمو به‌صورت پیش‌فرض می‌ماند."""
    state = machine_state()
    keep = state.get("trial_start", "") if keep_trial else ""
    _write_registry({"Edition": "", "TrialStart": keep,
                     "InstalledAt": state.get("installed_at", "")})
    _write_anchor({"edition": "", "trial_start": keep,
                   "installed_at": state.get("installed_at", "")})


# ------------------------------------------------------------------ مهلت دمو
def _parse_day(text: Any) -> Optional[date]:
    value = str(text or "").strip()[:10]
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def trial_start() -> Optional[date]:
    return _parse_day(machine_state().get("trial_start"))


def trial_state(today: Optional[date] = None) -> Dict[str, Any]:
    """وضعیت مهلت: روزهای مانده و قفل‌بودن."""
    day = today or date.today()
    if not is_demo():
        return {"demo": False, "locked": False, "started": False, "trial_days": 0,
                "first_seen": "", "last_day": "", "days_left": 0, "message": ""}
    days = trial_days()
    start = trial_start()
    if start is None:
        return {"demo": True, "locked": False, "started": False, "trial_days": days,
                "first_seen": "", "last_day": "", "days_left": days, "message": ""}
    last_day = start + timedelta(days=days - 1)
    left = (last_day - day).days + 1
    locked = day > last_day
    return {
        "demo": True,
        "locked": locked,
        "started": True,
        "trial_days": days,
        "first_seen": start.isoformat(),
        "last_day": last_day.isoformat(),
        "days_left": max(0, left),
        "message": ("مهلت آزمایشی تمام شده است." if locked
                    else f"{max(0, left)} روز از مهلت آزمایشی باقی مانده است."),
    }


def ensure_started(today: Optional[date] = None) -> Dict[str, Any]:
    """اولین اجرای دمو: تاریخ شروع را روی همین ویندوز ثبت می‌کند."""
    if not is_demo():
        return trial_state(today)
    day = (today or date.today()).isoformat()
    state = trial_state(today)
    if not state["started"]:
        set_install(DEMO, trial_start=day, keep_trial=True)
        state = trial_state(today)
    return state


def days_left_text(state: Optional[Dict[str, Any]] = None) -> str:
    info = state or trial_state()
    if not info.get("demo"):
        return ""
    if info.get("locked"):
        return "مهلت آزمایشی تمام شده"
    return f"{info.get('days_left', 0)} روز از دورهٔ آزمایشی باقی مانده"


def lock_message(state: Optional[Dict[str, Any]] = None) -> str:
    """متن فارسی صفحهٔ قفل پس از پایان مهلت آزمایشی."""
    info = state or trial_state()
    last = info.get("last_day") or ""
    lines = ["مهلت استفاده از نسخهٔ آزمایشی این برنامه به پایان رسیده است.", ""]
    if last:
        lines.append(f"آخرین روز مهلت: {last}")
    lines += [
        "",
        "برای ادامهٔ کار باید نسخهٔ اصلی برنامه را نصب کنید (با کد لایسنس).",
        "با نصب نسخهٔ اصلی روی همین ویندوز، این نسخهٔ آزمایشی خودکار حذف "
        "می‌شود و جای آن را می‌گیرد.",
        "",
        "اطلاعاتی که در نسخهٔ آزمایشی ثبت کرده‌اید پاک نشده است؛ هنگام نصب "
        "نسخهٔ اصلی همان اطلاعات در دسترس خواهد بود.",
    ]
    return "\n".join(lines)


__all__ = ["DEMO", "FULL", "DEFAULT_TRIAL_DAYS", "edition", "is_demo", "trial_days",
           "machine_state", "set_install", "clear_install", "trial_start",
           "trial_state", "ensure_started", "days_left_text", "lock_message",
           "anchor_path"]
