"""ساخت آیکون برنامه از همان لوگوی برنامه (build/amir.ico و docs/icon.png).

اجرا:  .venv\\Scripts\\python.exe tools\\make_icon.py
خروجی: build/amir.ico و docs/icon.png

نکتهٔ مهم: این فایل قبلاً یک طرح جداگانه (جعبهٔ آبی + میله‌های سبز) می‌کشید و
آیکون ویندوز با لوگوی داخل برنامه یکی نبود؛ کاربر آیکون قدیمی را روی دسکتاپ
می‌دید. حالا آیکون فقط از ``make_logo.build_image()`` ساخته می‌شود، پس آیکون
دسکتاپ، نوار وظیفه و لوگوی سرصفحه همیشه یک شکل‌اند.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
DOCS = ROOT / "docs"

# اندازه‌های استاندارد ویندوز: ۱۶ برای نوار عنوان، ۲۴/۳۲ برای دسکتاپ،
# ۴۸ برای «همهٔ برنامه‌ها»، ۶۴/۱۲۸/۲۵۶ برای نمایشگرهای پرتراکم و Alt+Tab.
ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128),
             (256, 256)]


def build_image() -> Image.Image:
    """لوگوی برنامه را از سازندهٔ اصلی لوگو می‌گیرد (یک منبع حقیقت)."""
    # tools/ در sys.path نیست، پس مسیرش را صریح اضافه می‌کنیم.
    tools_dir = str(Path(__file__).resolve().parent)
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    from make_logo import build_image as build_logo

    return build_logo()


def main() -> int:
    BUILD.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)
    image = build_image()
    if image.mode != "RGBA":
        image = image.convert("RGBA")

    image.resize((256, 256), Image.LANCZOS).save(DOCS / "icon.png")
    # ico با همهٔ اندازه‌ها؛ ویندوز برای هر جا اندازهٔ خودش را برمی‌دارد.
    image.save(BUILD / "amir.ico", sizes=ICO_SIZES)
    print("آیکون از لوگو ساخته شد:", BUILD / "amir.ico")
    return 0


if __name__ == "__main__":
    sys.exit(main())
