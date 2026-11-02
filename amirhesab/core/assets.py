"""دسترسی به فایل‌های همراه برنامه (لوگو و تصاویر).

در اجرا از سورس، فایل‌ها در ``assets/`` کنار پروژه‌اند و در نسخهٔ بسته‌بندی‌شده
PyInstaller آن‌ها را در ``_MEIPASS/assets`` می‌گذارد. هر جای برنامه که به لوگو
نیاز دارد باید از این‌جا مسیرش را بگیرد تا هر دو حالت کار کند.
"""

from __future__ import annotations

import base64
import sys
from pathlib import Path
from typing import Optional

# مسیرهایی که ممکن است فایل‌های همراه در آن‌ها باشند (به ترتیب اولویت)
_CACHE: dict[str, Optional[Path]] = {}


def assets_dir() -> Path:
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base) / "assets"
    return Path(__file__).resolve().parents[2] / "assets"


def asset_path(name: str) -> Optional[Path]:
    """مسیر فایل همراه برنامه، یا ``None`` اگر موجود نباشد."""
    if name in _CACHE:
        return _CACHE[name]
    found: Optional[Path] = None
    for folder in (assets_dir(), Path(__file__).resolve().parents[2] / "assets"):
        candidate = folder / name
        if candidate.is_file():
            found = candidate
            break
    _CACHE[name] = found
    return found


def logo_png(size: int = 64) -> Optional[Path]:
    """لوگوی PNG در اندازهٔ نزدیک به درخواست (برای هدر و پنجرهٔ ورود)."""
    sizes = (24, 32, 48, 64, 128, 512)
    closest = min(sizes, key=lambda value: abs(value - int(size)))
    return asset_path(f"logo-{closest}.png") or asset_path("logo.png")


def logo_data_uri() -> str:
    """لوگو به‌صورت data URI برای جاسازی در HTML چاپی (بدون فایل جانبی)."""
    path = asset_path("logo-128.png") or asset_path("logo.png")
    if not path:
        return ""
    try:
        payload = base64.b64encode(path.read_bytes()).decode("ascii")
    except OSError:
        return ""
    return f"data:image/png;base64,{payload}"
