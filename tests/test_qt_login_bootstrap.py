"""رگرسیون: پنجرهٔ ورود Qt باید پس از ساخته شدن QApplication ساخته شود.

در نسخهٔ بسته‌بندی‌شده، ساخت پنجرهٔ ورود پیش از QApplication باعث می‌شد Qt با
خطای «QWidget: Must construct a QApplication before a QWidget» بی‌درنگ بسته
شود و برنامه هیچ پنجره‌ای نشان ندهد.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:  # PySide6 وابستگی زمان اجرا است؛ در محیط بدون آن این تست رد می‌شود.
    import PySide6  # noqa: F401

    HAS_QT = True
except Exception:  # noqa: BLE001
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class QtLoginBootstrapTest(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-qt-login-"))

    def test_login_dialog_can_be_built_without_a_prior_qapplication(self):
        from PySide6.QtWidgets import QApplication

        from amirhesab.core.services import Store
        from amirhesab.qt.login import LoginDialog, ensure_qt_app

        app = ensure_qt_app()
        self.assertIsInstance(app, QApplication)
        store = Store(self.tmp / "login.db", auto_backup=False)
        try:
            dialog = LoginDialog(store)
            self.assertIsNotNone(dialog)
            dialog.destroy()
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
