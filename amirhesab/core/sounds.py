"""صدای روشن/خاموش شدن برنامه (بدون فایل صوتی بیرونی).

دو فایل WAV کوتاه در پوشهٔ داده ساخته می‌شود: یکی آهنگ صعودی برای وقتی رمز
درست وارد می‌شود و برنامه باز می‌شود، یکی نزولی برای بستن برنامه. با
``winsound`` ویندوز پخش می‌شوند و هیچ وابستگی اضافه‌ای لازم نیست. اگر صدا در
تنظیمات خاموش شده باشد یا ویندوز نباشد، بی‌صدا رد می‌شود.
"""

from __future__ import annotations

import math
import os
import struct
import sys
import wave
from pathlib import Path
from typing import Optional

SAMPLE_RATE = 22050


def _sounds_dir() -> Path:
    try:
        from .db import data_dir
        folder = data_dir() / "sounds"
    except Exception:
        folder = Path(os.environ.get("TEMP", ".")) / "AmirHesab" / "sounds"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _write_tone(path: Path, notes, gap: float = 0.02) -> Path:
    """نوشتن یک ملودی کوتاه؛ notes = [(فرکانس, مدت), …]."""
    frames = bytearray()
    for frequency, duration in notes:
        count = max(int(SAMPLE_RATE * duration), 1)
        for index in range(count):
            # پاکت نرم در ابتدا و انتهای هر نُت تا کلیک شنیده نشود
            fade = min(index / (SAMPLE_RATE * 0.015), 1.0,
                       (count - index) / (SAMPLE_RATE * 0.04))
            fade = max(min(fade, 1.0), 0.0)
            value = math.sin(2 * math.pi * frequency * index / SAMPLE_RATE)
            value += 0.35 * math.sin(2 * math.pi * frequency * 2 * index / SAMPLE_RATE)
            value *= 0.28 * fade
            frames.extend(struct.pack("<h", int(max(-1.0, min(value, 1.0)) * 32767)))
        gap_count = int(SAMPLE_RATE * gap)
        frames.extend(b"\x00\x00" * gap_count)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(bytes(frames))
    return path


def ensure_files() -> tuple[Path, Path]:
    folder = _sounds_dir()
    startup = folder / "startup.wav"
    shutdown = folder / "shutdown.wav"
    if not startup.exists():
        _write_tone(startup, [(523.25, 0.13), (659.25, 0.13), (783.99, 0.13),
                              (1046.50, 0.34)], gap=0.015)
    if not shutdown.exists():
        _write_tone(shutdown, [(783.99, 0.16), (659.25, 0.16), (523.25, 0.18),
                               (392.00, 0.42)], gap=0.02)
    return startup, shutdown


def _enabled(store, key: str) -> bool:
    if os.environ.get("AMIRHESAB_DISABLE_SOUND"):
        return False
    try:
        return str(store.setting(key, "1")) == "1"
    except Exception:
        return True


def _play(path: Path, wait: bool = False) -> None:
    if not sys.platform.startswith("win"):
        return
    try:
        import winsound
        flags = winsound.SND_FILENAME | (0 if wait else winsound.SND_ASYNC)
        winsound.PlaySound(str(path), flags)
    except Exception:
        # بی‌صدا شکست بخورد؛ هیچ‌وقت باز/بسته شدن برنامه را خراب نکند
        pass


def play_startup(store=None) -> None:
    if store is not None and not _enabled(store, "sound_startup"):
        return
    try:
        startup, _ = ensure_files()
        _play(startup)
    except Exception:
        pass


def play_shutdown(store=None, wait: bool = True) -> None:
    if store is not None and not _enabled(store, "sound_shutdown"):
        return
    try:
        _, shutdown = ensure_files()
        _play(shutdown, wait=wait)
    except Exception:
        pass


def play_test(store=None, which: str = "startup") -> Path:
    """پخش آزمایشی از تنظیمات؛ مسیر فایل ساخته‌شده را برمی‌گرداند."""
    startup, shutdown = ensure_files()
    target = startup if which == "startup" else shutdown
    _play(target)
    return target
