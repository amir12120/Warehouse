"""ساخت آیکون برنامه: جعبهٔ انبار + نمودار سود.

اجرا:  .venv\\Scripts\\python.exe tools\\make_icon.py
خروجی: build/amir.ico و docs/icon.png
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

# خروجی UTF-8 تا چاپ متن فارسی روی کنسول‌های غیرفارسی خطا ندهد
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
DOCS = ROOT / "docs"
SIZE = 1024

BLUE = (30, 111, 235, 255)
BLUE_DARK = (20, 82, 178, 255)
WHITE = (255, 255, 255, 255)
GREEN = (26, 178, 108, 255)


def rounded(size, radius, color):
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=color)
    return image


def build_image() -> Image.Image:
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    base = rounded(SIZE, int(SIZE * 0.22), BLUE)
    image.alpha_composite(base)
    draw = ImageDraw.Draw(image)

    # نوار تیرهٔ پایین برای حس عمق
    draw.rounded_rectangle([0, int(SIZE * 0.78), SIZE, SIZE], radius=int(SIZE * 0.22),
                           fill=BLUE_DARK)
    draw.rectangle([0, int(SIZE * 0.78), SIZE, int(SIZE * 0.86)], fill=BLUE_DARK)

    # جعبهٔ سفید (انبار)
    box = [int(SIZE * 0.20), int(SIZE * 0.30), int(SIZE * 0.80), int(SIZE * 0.72)]
    draw.rounded_rectangle(box, radius=int(SIZE * 0.05), fill=WHITE)
    # نوارِ درِ جعبه
    draw.rectangle([int(SIZE * 0.20), int(SIZE * 0.42), int(SIZE * 0.80), int(SIZE * 0.47)],
                   fill=BLUE)
    draw.rectangle([int(SIZE * 0.44), int(SIZE * 0.30), int(SIZE * 0.56), int(SIZE * 0.72)],
                   fill=BLUE)

    # نمودار سود (میله‌های سبز روی نوار پایین)
    bars = [(0.24, 0.62), (0.37, 0.53), (0.50, 0.44), (0.63, 0.34)]
    width = int(SIZE * 0.085)
    for index, (x, top) in enumerate(bars):
        left = int(SIZE * x)
        draw.rounded_rectangle(
            [left, int(SIZE * top), left + width, int(SIZE * 0.92)],
            radius=int(width / 2), fill=GREEN if index < len(bars) - 1 else WHITE)
    return image


def main() -> int:
    BUILD.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)
    image = build_image()
    image.resize((256, 256), Image.LANCZOS).save(DOCS / "icon.png")
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    image.save(BUILD / "amir.ico", sizes=sizes)
    print("آیکون ساخته شد:", BUILD / "amir.ico")
    return 0


if __name__ == "__main__":
    sys.exit(main())
