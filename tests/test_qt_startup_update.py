# -*- coding: utf-8 -*-
"""شروع تمام‌صفحه و اعلام به‌روزرسانی هنگام باز شدن برنامه.

کاربر خواسته است برنامه همیشه تمام‌صفحه باز شود و اگر نسخهٔ تازه‌ای منتشر شده
باشد همان موقع خبر بدهد، کد لایسنس بخواهد، دانلود/نصب کند و فایل دانلودی را
بعد از نصب پاک کند.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import PySide6  # noqa: F401
    HAS_QT = True
except Exception:  # noqa: BLE001
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class StartupAndUpdateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ["AMIRHESAB_SKIP_UPDATE_CHECK"] = "1"
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def setUp(self):
        from PySide6.QtWidgets import QMessageBox

        from amirhesab.qt import app as qt_app_module

        self.warnings = []
        self._warn = QMessageBox.warning
        QMessageBox.warning = staticmethod(
            lambda parent, title, text, *a, **k: self.warnings.append((title, text)))
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-startup-"))
        self.app = qt_app_module.QtApp(
            db_path=self.tmp / "startup.db", start_hidden=True,
            user={"username": "admin", "name": "مدیر", "role": "owner"})

    def tearDown(self):
        from PySide6.QtWidgets import QMessageBox

        QMessageBox.warning = self._warn
        self.app.store.close()

    # ------------------------------------------------------------ تمام‌صفحه
    def test_run_opens_the_window_full_screen(self):
        calls = {}

        def fake_full_screen():
            calls["full"] = True

        original_exec = self.app.app.exec
        self.app._start_hidden = False          # حالت اجرای واقعی کاربر
        self.app.root.showFullScreen = fake_full_screen
        self.app.app.exec = lambda *a, **k: 0
        try:
            self.app.run()
        finally:
            self.app.app.exec = original_exec
        self.assertTrue(calls.get("full"), "پنجرهٔ اصلی باید تمام‌صفحه باز شود")

    def test_hidden_startup_is_kept_for_self_tests(self):
        calls = {}
        original_exec = self.app.app.exec
        self.app.root.showFullScreen = lambda *a, **k: calls.setdefault("full", True)
        self.app.root.show = lambda *a, **k: calls.setdefault("plain", True)
        self.app.app.exec = lambda *a, **k: 0
        try:
            self.app.run()                      # start_hidden=True
        finally:
            self.app.app.exec = original_exec
        self.assertTrue(calls.get("plain"))
        self.assertFalse(calls.get("full", False))

    # -------------------------------------------------- گفت‌وگوی به‌روزرسانی
    def test_update_dialog_requires_license_when_inactive(self):
        from amirhesab.qt.update_prompt import StartupUpdateDialog

        dialog = StartupUpdateDialog(
            None, {"version": (1, 18, 9), "notes": "رفع باگ"},
            {"active": False, "request_code": "AAAA-BBBB"})
        self.addCleanup(dialog.deleteLater)
        dialog.accept()
        self.assertFalse(dialog.install)
        self.assertTrue(self.warnings, "بدون کد لایسنس نباید نصب شروع شود")

        dialog.license_edit.setText("AHES1.payload.signature")
        dialog.accept()
        self.assertTrue(dialog.install)
        self.assertEqual(dialog.license_text, "AHES1.payload.signature")

    def test_update_dialog_needs_no_new_key_when_license_is_active(self):
        from amirhesab.qt.update_prompt import StartupUpdateDialog

        dialog = StartupUpdateDialog(
            None, {"version": (1, 18, 9), "notes": ""},
            {"active": True, "request_code": "AAAA-BBBB"})
        self.addCleanup(dialog.deleteLater)
        dialog.accept()
        self.assertTrue(dialog.install)
        self.assertEqual(dialog.license_text, "")

    def test_check_can_be_switched_off_for_tests_and_other_platforms(self):
        from amirhesab.qt import update_prompt

        self.assertFalse(update_prompt.enabled())        # env در setUpClass
        with mock.patch.dict(os.environ, {"AMIRHESAB_SKIP_UPDATE_CHECK": ""}):
            self.assertEqual(update_prompt.enabled(), sys.platform == "win32")

    # ------------------------------------------------------------ دانلود/نصب
    def test_update_check_does_not_need_a_license(self):
        from amirhesab.core import updater

        payload = {"tag_name": "v9.9.9", "name": "", "body": "",
                   "assets": [{"name": "AmirHesab-Setup-9.9.9-win-x64.zip",
                               "browser_download_url": "https://github.com/x/y.zip",
                               "id": 1, "size": 120}]}

        def refuse():
            raise updater.UpdateError("لایسنس لازم است")

        with mock.patch.object(updater, "_fetch_json", lambda *a, **k: payload), \
                mock.patch.object(updater, "_require_license", refuse):
            info = updater.fetch_latest(5, need_license=False)
            self.assertEqual(info["version"], (9, 9, 9))
            with self.assertRaises(updater.UpdateError):
                updater.fetch_latest(5)                  # مسیر عادی: لایسنس می‌خواهد

    def test_helper_script_deletes_the_downloaded_package(self):
        from amirhesab.core import updater

        self.assertIn("[string]$ZipPath", updater._HELPER)
        self.assertIn("Remove-Item -LiteralPath $ZipPath", updater._HELPER)
        self.assertIn("$SetupDir", updater._HELPER)

    def test_cleanup_removes_leftover_downloads(self):
        from amirhesab.core import updater

        folder = updater.download_dir()
        folder.mkdir(parents=True, exist_ok=True)
        archive = folder / "AmirHesab-Setup-9.9.9-win-x64.zip"
        archive.write_bytes(b"zip")
        work = Path(tempfile.gettempdir()) / "AmirHesabUpdate-9.9.9"
        work.mkdir(parents=True, exist_ok=True)
        (work / "package.txt").write_text("x", encoding="utf-8")

        updater.cleanup_downloads()

        self.assertFalse(archive.exists())
        self.assertFalse(work.exists())


if __name__ == "__main__":
    unittest.main()
