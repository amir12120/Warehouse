# -*- coding: utf-8 -*-
"""همگام‌سازی نوبتی اطلاعات بین دو رایانه، بدون سرور و بدون اجارهٔ فضا.

هر رایانه در یک «پوشهٔ مشترک» (پوشهٔ OneDrive، Google Drive، درایو شبکه یا
پوشهٔ Syncthing) یک نسخهٔ کامل و سالم از فایل اطلاعات می‌گذارد. هنگام باز شدن
برنامه، اگر نسخهٔ رایانهٔ دیگر تازه‌تر از نسخهٔ این رایانه باشد، پیش از ورود به
برنامه بازگردانی می‌شود؛ هنگام بستن هم نسخهٔ تازه در همان پوشه گذاشته می‌شود.
نتیجه: با روشن کردن هر لپ‌تاپ، اول اطلاعات لپ‌تاپ دیگر گرفته می‌شود و بعد
برنامه باز می‌شود.

قاعده‌های ایمنی (مهم):
- فایل اطلاعات هرگز خام و مستقیم کپی نمی‌شود؛ با API پشتیبان‌گیری SQLite
  («backup») یک نسخهٔ یکپارچه ساخته می‌شود، بعد با فایل موقت و rename جابه‌جا
  می‌شود تا انتقال نیمه‌کاره جای نسخهٔ سالم را نگیرد.
- هش SHA-256 در فایل توضیحات (manifest) ثبت می‌شود و پیش از بازگردانی بررسی
  می‌گردد؛ فایل نیمه‌سینک‌شده یا خراب هرگز بازگردانی نمی‌شود.
- پیش از هر بازگردانی، از اطلاعات فعلی یک پشتیبان در پوشهٔ backups گرفته می‌شود.
- شمارندهٔ «نسل» و شناسهٔ رایانه بیرون از فایل اطلاعات (در پوشهٔ دادهٔ همین
  رایانه) نگه داشته می‌شوند؛ پس با بازگردانی نسخهٔ رایانهٔ دیگر عوض نمی‌شوند و
  دو رایانه هم‌شناسه نمی‌شوند.
- «قفل مالکیت» جلوی این را می‌گیرد که دو رایانه هم‌زمان باز باشند و اطلاعات
  تازهٔ یکی، اطلاعات تازه‌تر دیگری را از بین ببرد.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import shutil
import socket
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from .. import VERSION
from .db import SCHEMA_VERSION, default_db_path, inspect_db

# نام فایل‌ها در پوشهٔ مشترک (هر دو رایانه همین نام‌ها را می‌بینند)
SNAPSHOT_NAME = "AmirHesab-sync.db"
MANIFEST_NAME = "AmirHesab-sync.json"
OWNER_NAME = "AmirHesab-active.json"

# فایل‌های محلی همین رایانه (هیچ‌وقت با رایانهٔ دیگر رد و بدل نمی‌شوند)
CONFIG_NAME = "sync-config.json"
STATE_NAME = "sync-state.json"

MANIFEST_FORMAT = 1
# اگر رایانهٔ دیگر کمتر از این تعداد ثانیه پیش «باز است» گفته باشد، هم‌زمان
# حساب می‌شود و بازگردانی خودکار انجام نمی‌شود.
LEASE_SECONDS = 180
CHUNK = 1024 * 1024


class SyncError(Exception):
    """خطای قابل نمایش به کاربر در همگام‌سازی."""


# ---------------------------------------------------------------- ابزار فایل
def _now_text() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _read_json(path: Optional[Path]) -> Dict[str, Any]:
    if path is None:
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_json(path: Path, data: Dict[str, Any]) -> None:
    """نوشتن اتمیک: فایل موقت، بعد rename؛ خواننده هیچ‌وقت فایل نیمه‌کاره نمی‌بیند."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    text = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(CHUNK)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def _snapshot_copy(source: Path, target: Path) -> Path:
    """یک نسخهٔ یکپارچه از فایل اطلاعات می‌سازد (حتی وقتی برنامه باز است)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.unlink()
    src = sqlite3.connect(str(source))
    try:
        dst = sqlite3.connect(str(target))
        try:
            src.backup(dst)
            dst.commit()
        finally:
            dst.close()
    finally:
        src.close()
    return target


def _remove_sidecars(db_path: Path) -> None:
    for suffix in ("-wal", "-shm"):
        side = Path(str(db_path) + suffix)
        try:
            side.unlink()
        except OSError:
            pass


def _db_dir(db_path: Optional[Path]) -> Path:
    path = Path(db_path) if db_path else default_db_path()
    return path.parent


# --------------------------------------------------------- تنظیمات این رایانه
def _config_path(db_path) -> Path:
    return _db_dir(db_path) / CONFIG_NAME


def _state_path(db_path) -> Path:
    return _db_dir(db_path) / STATE_NAME


def load_config(db_path=None) -> Dict[str, Any]:
    """تنظیمات همگام‌سازی همین رایانه (محلی؛ با رایانهٔ دیگر جابه‌جا نمی‌شود)."""
    path = _config_path(db_path)
    cfg = _read_json(path)
    changed = False
    if not cfg.get("device_id"):
        cfg["device_id"] = uuid.uuid4().hex
        changed = True
    if not cfg.get("device_name"):
        cfg["device_name"] = socket.gethostname() or "این رایانه"
        changed = True
    if "folder" not in cfg:
        cfg["folder"] = ""
        changed = True
    if "enabled" not in cfg:
        cfg["enabled"] = False
        changed = True
    if changed:
        try:
            _write_json(path, cfg)
        except OSError:
            pass
    return cfg


def save_config(db_path=None, **changes) -> Dict[str, Any]:
    cfg = load_config(db_path)
    cfg.update({k: v for k, v in changes.items() if k in ("folder", "enabled", "device_name")})
    cfg["enabled"] = bool(cfg.get("enabled"))
    cfg["folder"] = str(cfg.get("folder") or "").strip().strip('"')
    _write_json(_config_path(db_path), cfg)
    return cfg


def load_state(db_path=None) -> Dict[str, Any]:
    state = _read_json(_state_path(db_path))
    state.setdefault("generation", 0)
    state.setdefault("last_pull_at", "")
    state.setdefault("last_pull_from", "")
    state.setdefault("last_push_at", "")
    state.setdefault("last_error", "")
    return state


def _save_state(db_path, state: Dict[str, Any]) -> None:
    try:
        _write_json(_state_path(db_path), state)
    except OSError:
        pass


def shared_folder(cfg: Dict[str, Any]) -> Optional[Path]:
    raw = str(cfg.get("folder") or "").strip().strip('"')
    return Path(raw) if raw else None


def folder_problem(cfg: Dict[str, Any]) -> str:
    """اگر پوشهٔ مشترک آمادهٔ استفاده نیست، دلیلش را برمی‌گرداند."""
    folder = shared_folder(cfg)
    if folder is None:
        return "پوشهٔ همگام‌سازی انتخاب نشده است."
    if not folder.exists():
        return f"پوشهٔ همگام‌سازی پیدا نشد: {folder}"
    if not folder.is_dir():
        return f"مسیر همگام‌سازی پوشه نیست: {folder}"
    return ""


# ------------------------------------------------------------ نسخهٔ رایانهٔ دیگر
def read_manifest(folder: Optional[Path]) -> Dict[str, Any]:
    if folder is None:
        return {}
    return _read_json(folder / MANIFEST_NAME)


def read_owner(folder: Optional[Path]) -> Dict[str, Any]:
    if folder is None:
        return {}
    return _read_json(folder / OWNER_NAME)


def _owner_is_active(owner: Dict[str, Any], cfg: Dict[str, Any], now: float) -> bool:
    if not owner:
        return False
    if str(owner.get("device_id") or "") == str(cfg.get("device_id") or ""):
        return False
    try:
        heartbeat = float(owner.get("heartbeat") or 0)
    except (TypeError, ValueError):
        return False
    return (now - heartbeat) < LEASE_SECONDS


# -------------------------------------------------------------------- ارسال
def publish(db_path=None, shop_name: str = "") -> Dict[str, Any]:
    """نسخهٔ تازهٔ همین رایانه را در پوشهٔ مشترک می‌گذارد."""
    path = Path(db_path) if db_path else default_db_path()
    if not path.exists() or path.stat().st_size == 0:
        raise SyncError("فایل اطلاعات ساخته نشده است؛ چیزی برای ارسال نیست.")
    cfg = load_config(path)
    problem = folder_problem(cfg)
    if problem:
        raise SyncError(problem)
    folder = shared_folder(cfg)
    assert folder is not None
    state = load_state(path)
    previous = read_manifest(folder)
    generation = max(int(state.get("generation") or 0),
                     int(previous.get("generation") or 0)) + 1

    part = folder / (SNAPSHOT_NAME + ".part")
    try:
        _snapshot_copy(path, part)
        digest = _sha256(part)
        size = part.stat().st_size
        os.replace(part, folder / SNAPSHOT_NAME)
    except OSError as exc:
        raise SyncError(f"ارسال به پوشهٔ مشترک ممکن نشد: {exc}") from exc
    finally:
        try:
            part.unlink()
        except OSError:
            pass

    info = inspect_db(folder / SNAPSHOT_NAME)
    manifest = {
        "format": MANIFEST_FORMAT,
        "generation": generation,
        "device_id": str(cfg.get("device_id") or ""),
        "device_name": str(cfg.get("device_name") or "این رایانه"),
        "created_at": _now_text(),
        "sha256": digest,
        "size": size,
        "schema_version": int(info.get("schema_version") or 0),
        "app_version": VERSION,
        "shop_name": str(shop_name or ""),
    }
    try:
        _write_json(folder / MANIFEST_NAME, manifest)
    except OSError as exc:
        raise SyncError(f"نوشتن فایل توضیحات همگام‌سازی ممکن نشد: {exc}") from exc

    state.update({
        "generation": generation,
        "last_push_at": manifest["created_at"],
        "last_error": "",
    })
    _save_state(path, state)
    return {"action": "pushed", "generation": generation, "folder": str(folder),
            "manifest": manifest}


# -------------------------------------------------------------------- دریافت
def pull(db_path=None, force: bool = False,
         allow_active: bool = False) -> Dict[str, Any]:
    """اگر نسخهٔ رایانهٔ دیگر تازه‌تر است، آن را جای اطلاعات این رایانه می‌گذارد.

    ``force`` یعنی حتی اگر نسل‌ها برابر باشند هم نسخهٔ پوشه گرفته شود.
    ``allow_active`` یعنی کاربر پذیرفته با بودن رایانهٔ دیگر ادامه دهد.
    """
    path = Path(db_path) if db_path else default_db_path()
    cfg = load_config(path)
    problem = folder_problem(cfg)
    if problem:
        raise SyncError(problem)
    folder = shared_folder(cfg)
    assert folder is not None
    manifest = read_manifest(folder)
    if not manifest:
        return {"action": "empty", "folder": str(folder)}
    state = load_state(path)
    generation = int(manifest.get("generation") or 0)
    if str(manifest.get("device_id") or "") == str(cfg.get("device_id") or ""):
        return {"action": "self", "generation": generation}
    if not force and generation <= int(state.get("generation") or 0):
        return {"action": "current", "generation": generation}

    snapshot = folder / SNAPSHOT_NAME
    if not snapshot.exists():
        raise SyncError("نسخهٔ رایانهٔ دیگر در پوشهٔ مشترک پیدا نشد؛ "
                        "کمی بعد دوباره برنامه را باز کن.")
    expected = str(manifest.get("sha256") or "")
    if expected:
        actual = _sha256(snapshot)
        if actual != expected:
            raise SyncError("فایل همگام‌سازی کامل نیست (هش نمی‌خواند). "
                            "اگر پوشه با OneDrive یا Syncthing جابه‌جا می‌شود، "
                            "صبر کن سینک تمام شود و دوباره برنامه را باز کن.")

    info = inspect_db(snapshot)
    if not info.get("readable"):
        raise SyncError("فایل همگام‌سازی خوانده نشد: " + str(info.get("error") or "خراب است."))
    if str(info.get("integrity") or "") not in ("ok", ""):
        raise SyncError("فایل همگام‌سازی سالم نیست (بررسی سلامت رد شد).")
    remote_schema = int(info.get("schema_version") or 0)
    if remote_schema > SCHEMA_VERSION:
        raise SyncError("اطلاعات رایانهٔ دیگر با نسخهٔ جدیدتری از برنامه ساخته شده است. "
                        "اول برنامه را روی این رایانه به‌روزرسانی کن.")
    remote_size = int(manifest.get("size") or 0)
    if remote_size and snapshot.stat().st_size != remote_size:
        raise SyncError("حجم فایل همگام‌سازی با توضیحاتش نمی‌خواند؛ "
                        "انتقال فایل کامل نشده است.")

    owner = read_owner(folder)
    if not allow_active and _owner_is_active(owner, cfg, time.time()):
        return {"action": "busy", "generation": generation,
                "device_name": str(owner.get("device_name") or "رایانهٔ دیگر")}

    # پشتیبان از اطلاعات فعلی، پیش از هر تغییری
    if path.exists() and path.stat().st_size > 0:
        safety_dir = path.parent / "backups"
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        try:
            _snapshot_copy(path, safety_dir / f"amirhesab-before-sync-{stamp}.db")
        except (OSError, sqlite3.Error) as exc:
            raise SyncError(f"پشتیبان‌گیری پیش از همگام‌سازی ممکن نشد: {exc}") from exc

    incoming = path.with_name(path.name + ".incoming")
    try:
        shutil.copy2(snapshot, incoming)
        _remove_sidecars(path)
        os.replace(incoming, path)
    except OSError as exc:
        raise SyncError(f"جایگزینی اطلاعات با نسخهٔ رایانهٔ دیگر ممکن نشد: {exc}") from exc
    finally:
        try:
            incoming.unlink()
        except OSError:
            pass
    _remove_sidecars(path)

    state.update({
        "generation": generation,
        "last_pull_at": _now_text(),
        "last_pull_from": str(manifest.get("device_name") or "رایانهٔ دیگر"),
        "last_error": "",
    })
    _save_state(path, state)
    return {"action": "pulled", "generation": generation,
            "device_name": str(manifest.get("device_name") or "رایانهٔ دیگر"),
            "shop_name": str(manifest.get("shop_name") or ""),
            "created_at": str(manifest.get("created_at") or "")}


def startup_sync(db_path=None) -> Dict[str, Any]:
    """همگام‌سازی خودکار پیش از باز شدن پنجرهٔ برنامه؛ هیچ‌وقت استثنا نمی‌دهد."""
    path = Path(db_path) if db_path else default_db_path()
    try:
        cfg = load_config(path)
        if not cfg.get("enabled"):
            return {"action": "off"}
        if folder_problem(cfg):
            return {"action": "off"}
        return pull(path)
    except SyncError as exc:
        return {"action": "error", "message": str(exc)}
    except Exception as exc:  # noqa: BLE001 - باز شدن برنامه نباید به‌خاطر سینک بخوابد
        return {"action": "error", "message": f"همگام‌سازی انجام نشد: {exc}"}


# --------------------------------------------------------------- قفل مالکیت
def claim_active(db_path=None) -> Dict[str, Any]:
    """اعلام «این رایانه باز است» تا رایانهٔ دیگر خودکار داده را عوض نکند."""
    path = Path(db_path) if db_path else default_db_path()
    cfg = load_config(path)
    if not cfg.get("enabled") or folder_problem(cfg):
        return {"foreign_active": False}
    folder = shared_folder(cfg)
    assert folder is not None
    now = time.time()
    owner = read_owner(folder)
    foreign_active = _owner_is_active(owner, cfg, now)
    data = {
        "device_id": str(cfg.get("device_id") or ""),
        "device_name": str(cfg.get("device_name") or "این رایانه"),
        "started_at": _now_text(),
        "heartbeat": now,
    }
    try:
        _write_json(folder / OWNER_NAME, data)
    except OSError:
        pass
    return {"foreign_active": foreign_active,
            "other_name": str(owner.get("device_name") or "")}


def heartbeat(db_path=None) -> bool:
    """تازه نگه داشتن قفل مالکیت در طول باز بودن برنامه."""
    path = Path(db_path) if db_path else default_db_path()
    cfg = load_config(path)
    if not cfg.get("enabled") or folder_problem(cfg):
        return False
    folder = shared_folder(cfg)
    assert folder is not None
    now = time.time()
    owner = read_owner(folder)
    mine = str(owner.get("device_id") or "") == str(cfg.get("device_id") or "")
    if not mine and _owner_is_active(owner, cfg, now):
        # رایانهٔ دیگری همین حالا باز است؛ قفلش را پاک نمی‌کنیم.
        return False
    try:
        _write_json(folder / OWNER_NAME, {
            "device_id": str(cfg.get("device_id") or ""),
            "device_name": str(cfg.get("device_name") or "این رایانه"),
            "started_at": str(owner.get("started_at") or _now_text()) if mine else _now_text(),
            "heartbeat": now,
        })
    except OSError:
        return False
    return True


def release_active(db_path=None) -> None:
    path = Path(db_path) if db_path else default_db_path()
    cfg = load_config(path)
    folder = shared_folder(cfg)
    if folder is None:
        return
    owner = read_owner(folder)
    if str(owner.get("device_id") or "") != str(cfg.get("device_id") or ""):
        return
    try:
        (folder / OWNER_NAME).unlink()
    except OSError:
        pass


# ------------------------------------------------------------------- گزارش
def status(db_path=None) -> Dict[str, Any]:
    """وضعیت خوانا برای صفحهٔ تنظیمات."""
    path = Path(db_path) if db_path else default_db_path()
    cfg = load_config(path)
    state = load_state(path)
    folder = shared_folder(cfg)
    manifest = read_manifest(folder)
    owner = read_owner(folder)
    return {
        "config": cfg,
        "state": state,
        "manifest": manifest,
        "owner": owner,
        "folder": str(folder) if folder else "",
        "folder_problem": folder_problem(cfg),
        "other_active": _owner_is_active(owner, cfg, time.time()),
        "other_name": str(owner.get("device_name") or "") if _owner_is_active(
            owner, cfg, time.time()) else "",
    }


__all__ = [
    "SyncError", "SNAPSHOT_NAME", "MANIFEST_NAME", "OWNER_NAME", "LEASE_SECONDS",
    "load_config", "save_config", "load_state", "shared_folder", "folder_problem",
    "read_manifest", "read_owner", "publish", "pull", "startup_sync",
    "claim_active", "heartbeat", "release_active", "status",
]
