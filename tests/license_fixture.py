# -*- coding: utf-8 -*-
"""کمکیِ تست‌ها: راه‌اندازی یک لایسنس آزمایشی معتبر.

کلید خصوصی واقعیِ فروشنده هیچ‌وقت در مخزن نیست، پس تست‌ها یک جفت کلید
آزمایشی ۵۱۲ بیتی دارند و هنگام تست، کلید عمومیِ ماژول ``licensing`` را با کلید
عمومی آزمایشی جایگزین می‌کنند. بدین ترتیب همان مسیر واقعی امضا و بررسی
آزموده می‌شود، بدون آنکه رازِ فروشنده در مخزن بیاید.
"""

from __future__ import annotations

import os
from pathlib import Path
from unittest import mock

from amirhesab.core import licensing

TEST_KEY_N = int(
    "cbeb5c05d35bb85f61efd034ab78d55e0c097cb5cef9ea0cfb62a003350dcfb5816"
    "5acd62a960704da14043075542507c7696b2e16b3aede5ba031140d395d71", 16)
TEST_KEY_D = int(
    "c3f3667a329ff08bb790ba81e2443ac424ccf909bbda6b0e0e82b7405dbae7d"
    "bcb5eddd1355dddf9c7478f319374c5ab4e8274a65152fc500dc18e2cc50381", 16)
TEST_KEY_E = 65537


def make_test_license(machine: str = "", **kwargs) -> str:
    """متن لایسنس امضاشده با کلید آزمایشی برای همین رایانه."""
    return licensing.make_license(machine or licensing.machine_id(),
                                  TEST_KEY_N, TEST_KEY_D, **kwargs)


def activate_test_license(data_dir: Path):
    """پوشهٔ داده را موقت می‌کند، کلید عمومی آزمایشی می‌گذارد و لایسنس می‌نویسد.

    فهرست patch‌های شروع‌شده را برمی‌گرداند تا تست در tearDown آن‌ها را ببندد.
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    os.environ["AMIRHESAB_DATA_DIR"] = str(data_dir)
    patches = [mock.patch.object(licensing, "PUBLIC_KEY_N", TEST_KEY_N),
               mock.patch.object(licensing, "PUBLIC_KEY_E", TEST_KEY_E)]
    for patch in patches:
        patch.start()
    licensing.activate(make_test_license())
    return patches


def stop_patches(patches) -> None:
    for patch in reversed(patches):
        patch.stop()


def restore_data_dir(previous) -> None:
    if previous is None:
        os.environ.pop("AMIRHESAB_DATA_DIR", None)
    else:
        os.environ["AMIRHESAB_DATA_DIR"] = previous
