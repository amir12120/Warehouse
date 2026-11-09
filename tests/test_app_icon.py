"""تست یکسان‌بودن آیکون ویندوز با لوگوی برنامه.

ریشهٔ یک باگ واقعی: ``tools/make_icon.py`` طرحی جدا از لوگو می‌کشید، پس آیکون
دسکتاپ و نوار وظیفه با لوگوی داخل برنامه یکی نبود و کاربر آیکون قدیمی می‌دید.
این تست‌ها همان ناهم‌خوانی را می‌گیرند.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"


def _pil_available() -> bool:
    try:
        import PIL  # noqa: F401
        return True
    except Exception:
        return False


@unittest.skipUnless(_pil_available(), "Pillow نصب نیست")
class AppIconMatchesLogoTest(unittest.TestCase):
    def test_icon_is_built_from_the_logo_not_a_separate_design(self):
        """سازندهٔ آیکون باید از لوگو استفاده کند، نه طرح مستقل خودش."""
        source = (TOOLS / "make_icon.py").read_text(encoding="utf-8")
        self.assertIn("make_logo", source,
                      "make_icon.py باید آیکون را از make_logo بسازد")
        # طرح قدیمی (جعبهٔ آبی + میله‌های سبز) نباید برگردد
        for stale in ("BLUE_DARK", "GREEN = (26, 178, 108"):
            self.assertNotIn(stale, source,
                             f"طرح قدیمی آیکون در make_icon.py مانده: {stale}")

    def test_icon_and_logo_images_are_identical(self):
        """تصویر آیکون باید همان تصویر لوگو باشد (پیکسل‌به‌پیکسل)."""
        sys.path.insert(0, str(TOOLS))
        import make_icon
        import make_logo

        icon_image = make_icon.build_image()
        logo_image = make_logo.build_image()
        self.assertEqual(icon_image.size, logo_image.size)
        self.assertEqual(icon_image.mode, logo_image.mode)
        self.assertEqual(icon_image.tobytes(), logo_image.tobytes(),
                         "تصویر آیکون با لوگو یکی نیست")

    def test_ico_file_has_the_sizes_windows_needs(self):
        """فایل .ico باید اندازه‌های استاندارد ویندوز را داشته باشد."""
        from PIL import Image

        ico = ROOT / "build" / "amir.ico"
        if not ico.is_file():
            self.skipTest("build/amir.ico ساخته نشده است")
        with Image.open(ico) as image:
            sizes = set(image.info.get("sizes", []))
        for needed in ((16, 16), (32, 32), (48, 48), (256, 256)):
            self.assertIn(needed, sizes,
                          f"اندازهٔ {needed} در amir.ico نیست: {sorted(sizes)}")

    def test_bundled_logo_pngs_exist_at_every_size(self):
        """همهٔ اندازه‌های لوگو که برنامه در سرصفحه/پنجره استفاده می‌کند."""
        for size in (24, 32, 48, 64, 128, 512):
            path = ROOT / "assets" / f"logo-{size}.png"
            self.assertTrue(path.is_file(), f"لوگوی {size} پیکسلی نیست")


if __name__ == "__main__":
    unittest.main()
