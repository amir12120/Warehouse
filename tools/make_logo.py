"""ساخت لوگوی «امیرحساب»: مکعب سه‌بعدی انبار + میله‌های سود، با حلقهٔ نئونی.

اجرا:  .venv\\Scripts\\python.exe tools\\make_logo.py
خروجی: assets/logo.svg و assets/logo-{24,32,48,64,128,512}.png

لوگو یک نشان مربعِ گوشه‌گرد است: گرادیان سرمه‌ای، حلقهٔ فیروزه‌ای و یک مکعب
ایزومتریک که سه میلهٔ سفید روبه‌بالا (سود) روی وجه چپش نشسته‌اند. متن ندارد تا
در ۲۴ پیکسل هم خوانا بماند و در چاپ سیاه‌وسفید هم شکلش حفظ شود.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
SIZE = 1024

INK_TOP = (10, 18, 28, 255)        # سرمه‌ای تیره (بالا)
INK_BOTTOM = (21, 52, 84, 255)     # آبی سرمه‌ای (پایین)
NEON = (34, 211, 238, 255)         # فیروزه‌ای نئونی
LEFT_FACE = (47, 109, 240, 255)
RIGHT_FACE = (24, 62, 128, 255)
TOP_FACE = (34, 211, 238, 255)
WHITE = (255, 255, 255, 255)
GREEN = (52, 211, 153, 255)

PNG_SIZES = (24, 32, 48, 64, 128, 512)


def _vertical_gradient(size: int, top, bottom) -> Image.Image:
    image = Image.new("RGBA", (size, size), top)
    draw = ImageDraw.Draw(image)
    for y in range(size):
        ratio = y / max(size - 1, 1)
        color = tuple(int(round(a + (b - a) * ratio)) for a, b in zip(top, bottom))
        draw.line([(0, y), (size, y)], fill=color)
    return image


def build_image() -> Image.Image:
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    grad = _vertical_gradient(SIZE, INK_TOP, INK_BOTTOM)

    # قاب گوشه‌گرد با گرادیان
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, SIZE - 1, SIZE - 1],
                                            radius=int(SIZE * 0.235), fill=255)
    image.paste(grad, (0, 0), mask)
    draw = ImageDraw.Draw(image)

    # حلقهٔ نئونی داخلی
    draw.rounded_rectangle([26, 26, SIZE - 27, SIZE - 27],
                           radius=int(SIZE * 0.215), outline=NEON, width=12)

    # مکعب ایزومتریک
    top = (512, 236)
    left = (222, 396)
    right = (802, 396)
    mid = (512, 548)
    bottom_l = (222, 690)
    bottom_r = (802, 690)
    bottom = (512, 830)
    draw.polygon([top, right, mid, left], fill=TOP_FACE)
    draw.polygon([left, mid, bottom, bottom_l], fill=LEFT_FACE)
    draw.polygon([right, mid, bottom, bottom_r], fill=RIGHT_FACE)

    # سه میلهٔ سود (روی وجه چپ) با سرِ گرد
    for index, (cx, top_y) in enumerate(((330, 560), (446, 600), (562, 640))):
        width = 46
        bar_top = top_y
        bar_bottom = 760 if index < 2 else 760
        color = WHITE if index < 2 else GREEN
        draw.rounded_rectangle([cx - width // 2, bar_top, cx + width // 2, bar_bottom],
                               radius=width // 2, fill=color)

    # برق کوچک روی لبهٔ بالا (حس نور)
    draw.rounded_rectangle([120, 96, 330, 116], radius=10, fill=(255, 255, 255, 90))
    return image


def _icon_canvas(size: int, background=(21, 52, 84, 255)) -> tuple:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([0, 0, size - 1, size - 1], radius=int(size * 0.28),
                           fill=background)
    return image, draw


def build_calculator_icon(size: int = 48) -> Image.Image:
    """آیکون ماشین‌حساب: نمایشگر و چهار کلید، خوانا در ۲۴ پیکسل."""
    image, draw = _icon_canvas(size)
    pad = int(size * 0.18)
    screen_h = int(size * 0.2)
    draw.rounded_rectangle([pad, pad, size - pad, pad + screen_h],
                           radius=max(2, int(size * 0.05)), fill=NEON)
    key = int(size * 0.18)
    start_y = pad + screen_h + int(size * 0.1)
    for row in range(2):
        for col in range(3):
            x = pad + col * (key + int(size * 0.05))
            y = start_y + row * (key + int(size * 0.05))
            draw.rounded_rectangle([x, y, x + key, y + key],
                                   radius=max(2, int(size * 0.04)), fill=WHITE)
    return image


def build_theme_icon(size: int = 48, sun: bool = False) -> Image.Image:
    """آیکون تم: ماه (برای رفتن به حالت تیره) یا خورشید (برگشت به روشن)."""
    image, draw = _icon_canvas(size)
    center = size / 2
    if sun:
        radius = size * 0.2
        draw.ellipse([center - radius, center - radius, center + radius,
                      center + radius], fill=(251, 191, 36, 255))
        for step in range(8):
            import math
            angle = step * math.pi / 4
            inner = radius * 1.45
            outer = radius * 2.0
            draw.line([(center + math.cos(angle) * inner, center + math.sin(angle) * inner),
                       (center + math.cos(angle) * outer, center + math.sin(angle) * outer)],
                      fill=(251, 191, 36, 255), width=max(2, int(size * 0.06)))
    else:
        radius = size * 0.26
        draw.ellipse([center - radius, center - radius + size * 0.02,
                      center + radius, center + radius + size * 0.02],
                     fill=(226, 236, 250, 255))
        # برشِ هلال با یک دایرهٔ هم‌رنگ پس‌زمینه
        offset = radius * 0.55
        draw.ellipse([center - radius + offset, center - radius,
                      center + radius + offset, center + radius],
                     fill=(21, 52, 84, 255))
    return image


def write_svg(path: Path) -> None:
    path.write_text(f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SIZE} {SIZE}"
     role="img" aria-label="لوگوی امیرحساب">
  <defs>
    <linearGradient id="badge" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#0a121c"/>
      <stop offset="1" stop-color="#153454"/>
    </linearGradient>
  </defs>
  <rect x="0" y="0" width="{SIZE}" height="{SIZE}" rx="240" fill="url(#badge)"/>
  <rect x="26" y="26" width="{SIZE - 52}" height="{SIZE - 52}" rx="220"
        fill="none" stroke="#22d3ee" stroke-width="12"/>
  <polygon points="512,236 802,396 512,548 222,396" fill="#22d3ee"/>
  <polygon points="222,396 512,548 512,830 222,690" fill="#2f6df0"/>
  <polygon points="802,396 512,548 512,830 802,690" fill="#183e80"/>
  <g fill="#ffffff">
    <rect x="307" y="560" width="46" height="200" rx="23"/>
    <rect x="423" y="600" width="46" height="160" rx="23"/>
  </g>
  <rect x="539" y="640" width="46" height="120" rx="23" fill="#34d399"/>
</svg>
""", encoding="utf-8")


def main() -> int:
    ASSETS.mkdir(parents=True, exist_ok=True)
    image = build_image()
    for size in PNG_SIZES:
        target = ASSETS / f"logo-{size}.png"
        image.resize((size, size), Image.LANCZOS).save(target)
    image.resize((512, 512), Image.LANCZOS).save(ASSETS / "logo.png")
    write_svg(ASSETS / "logo.svg")
    # آیکون‌های کوچک نوار بالا (به‌جای ایموجی که در فونت Tk رندر نمی‌شود)
    for size in (24, 48):
        build_calculator_icon(48).resize((size, size), Image.LANCZOS).save(
            ASSETS / f"icon-calc-{size}.png")
        build_theme_icon(48, sun=False).resize((size, size), Image.LANCZOS).save(
            ASSETS / f"icon-moon-{size}.png")
        build_theme_icon(48, sun=True).resize((size, size), Image.LANCZOS).save(
            ASSETS / f"icon-sun-{size}.png")
    print("لوگو ساخته شد:", ASSETS / "logo.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
