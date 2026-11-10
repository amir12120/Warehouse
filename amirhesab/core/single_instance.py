"""قفل «یک نسخه در هر رایانه» برای برنامه.

اگر برنامه همین حالا روی این رایانه باز باشد، اجرای دوباره باید با پیام روشن
بسته شود، نه اینکه دو نسخه هم‌زمان روی همان فایل اطلاعات بنویسند.

در ویندوز از یک **Mutex نام‌دار** استفاده می‌شود: mutex به فرایند وابسته است و
اگر برنامه به هر دلیلی (حتی بسته‌شدن ناگهانی) تمام شود، ویندوز خودش آن را آزاد
می‌کند؛ پس هیچ فایل قفلی نمی‌ماند که برنامه را برای همیشه قفل کند. روی سیستم‌های
غیرویندوزی، یک فایل قفل در پوشهٔ موقت با شناسهٔ فرایند استفاده می‌شود.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any, Optional

MUTEX_NAME = "AmirHesab-SingleInstance"
ERROR_ALREADY_EXISTS = 183


def _acquire_windows(name: str):
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    handle = kernel32.CreateMutexW(None, False, f"Local\\{name}")
    if not handle:
        # اگر ساخت mutex ممکن نشد، جلوی باز شدن برنامه را نمی‌گیریم.
        return False
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(handle)
        return None
    return handle


def _release_windows(handle) -> None:
    try:
        import ctypes
        ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle(handle)
    except Exception:  # noqa: BLE001 - آزادسازی نباید برنامه را بشکند
        pass


def _lock_path(name: str) -> Path:
    return Path(tempfile.gettempdir()) / f"{name}.lock"


def _acquire_posix(name: str):
    path = _lock_path(name)
    try:
        if path.exists():
            try:
                pid = int(path.read_text(encoding="utf-8").strip() or 0)
            except (OSError, ValueError):
                pid = 0
            if pid == os.getpid():
                # همین فرایند قبلاً قفل را گرفته؛ گرفتن دوباره یعنی نسخهٔ دوم.
                return None
            if pid:
                try:
                    os.kill(pid, 0)
                    return None
                except OSError:
                    pass
            path.unlink(missing_ok=True)
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.write(fd, str(os.getpid()).encode("ascii"))
        os.close(fd)
        return path
    except FileExistsError:
        return None


def acquire(name: str = MUTEX_NAME) -> Optional[Any]:
    """قفل را بگیر.

    ``None`` یعنی برنامه همین حالا باز است. در غیر این صورت یک «دستگیره» برمی‌گردد
    که باید تا پایان اجرا نگه داشته و در پایان با :func:`release` آزاد شود.
    """
    if os.name == "nt":
        return _acquire_windows(name)
    return _acquire_posix(name)


def release(handle) -> None:
    if not handle:
        return
    if os.name == "nt":
        _release_windows(handle)
        return
    try:
        Path(handle).unlink(missing_ok=True)
    except OSError:
        pass


def already_running_message(app_name: str = "امیرحساب") -> str:
    return (f"{app_name} همین حالا باز است.\n\n"
            "برای اینکه اطلاعات فروشگاه هم‌زمان از دو پنجره تغییر نکند، فقط یک "
            "نسخه از برنامه می‌تواند باز باشد. همان پنجرهٔ باز را ببندید یا از "
            "نوار وظیفه به آن برگردید.")


__all__ = ["MUTEX_NAME", "acquire", "release", "already_running_message"]
