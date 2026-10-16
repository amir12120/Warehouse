# -*- mode: python ; coding: utf-8 -*-
"""تنظیمات ساخت برنامه با PyInstaller (نسخهٔ ویندوزی، بدون کنسول)."""

from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
ICON = ROOT / "build" / "amir.ico"

block_cipher = None

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    # فونت فارسی همراه برنامه (Vazirmatn، مجوز OFL) تا رابط روی هر ویندوزی
    # — حتی بدون فونت فارسی نصب‌شده — یکدست و خوانا باشد.
    datas=[(str(ROOT / "assets" / "fonts"), "fonts")],
    hiddenimports=["amirhesab", "amirhesab.core", "amirhesab.ui"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        # کتابخانه‌هایی که برنامه از آن‌ها استفاده نمی‌کند و فقط حجم را زیاد می‌کنند
        "numpy", "PIL", "jdatetime", "pytest", "setuptools", "pip",
        "requests", "flask", "werkzeug", "jinja2", "matplotlib", "scipy",
        "pandas", "sqlite3.test", "tkinter.test", "test", "unittest.test",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="AmirHesab",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # برنامهٔ گرافیکی؛ پنجرهٔ سیاه باز نمی‌شود
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICON) if ICON.exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="AmirHesab",
)
