# -*- coding: utf-8 -*-
"""شروع تمام‌صفحه و اعلام به‌روزرسانی هنگام باز شدن برنامه.

کاربر خواسته است برنامه همیشه تمام‌صفحه باز شود و اگر نسخهٔ تازه‌ای منتشر شده
باشد همان موقع خبر بدهد، کد لایسنس بخواهد، دانلود/نصب کند و فایل دانلودی را
بعد از نصب پاک کند.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
import zipfile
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

    # ------------------------------------------- بزرگ‌شده (نه تمام‌صفحهٔ بی‌قاب)
    def test_run_opens_the_window_maximized(self):
        calls = {}

        original_exec = self.app.app.exec
        self.app._start_hidden = False          # حالت اجرای واقعی کاربر
        self.app.root.showFullScreen = lambda *a, **k: calls.setdefault("full", True)
        self.app.root.showMaximized = lambda *a, **k: calls.setdefault("max", True)
        self.app.app.exec = lambda *a, **k: 0
        try:
            self.app.run()
        finally:
            self.app.app.exec = original_exec
        # تمام‌صفحهٔ بدون قاب، دکمه‌های کوچک‌کردن/بستن ویندوز را پنهان می‌کرد.
        self.assertFalse(calls.get("full", False),
                         "پنجره نباید بی‌قاب و تمام‌صفحه باز شود")
        self.assertTrue(calls.get("max"), "پنجرهٔ اصلی باید بزرگ‌شده باز شود")

    def test_hidden_startup_is_kept_for_self_tests(self):
        calls = {}
        original_exec = self.app.app.exec
        self.app.root.showMaximized = lambda *a, **k: calls.setdefault("max", True)
        self.app.root.show = lambda *a, **k: calls.setdefault("plain", True)
        self.app.app.exec = lambda *a, **k: 0
        try:
            self.app.run()                      # start_hidden=True
        finally:
            self.app.app.exec = original_exec
        self.assertTrue(calls.get("plain"))
        self.assertFalse(calls.get("max", False))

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

    def test_update_dialog_marks_an_expired_version(self):
        from amirhesab.qt.update_prompt import StartupUpdateDialog

        dialog = StartupUpdateDialog(
            None, {"version": (1, 19, 0), "notes": ""},
            {"active": True, "request_code": "AAAA-BBBB"},
            {"expired": True, "grace_days": 14, "days_left": 0,
             "started_at": "2026-11-29T08:00", "deadline": "2026-12-13T08:00"})
        self.addCleanup(dialog.deleteLater)
        self.assertTrue(dialog.expired)
        self.assertFalse(dialog.install)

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

    @unittest.skipUnless(sys.platform == "win32", "فرایند کمکی فقط روی ویندوز")
    def test_helper_process_really_runs_the_script(self):
        """فرایند کمکی باید واقعاً اسکریپت را اجرا کند، نه بی‌صدا بسته شود.

        با پرچم DETACHED_PROCESS، پاورشل با کد خروج ۰ برمی‌گشت و هیچ خطی اجرا
        نمی‌شد؛ نتیجه‌اش همین بود که برنامه بسته می‌شد ولی نسخهٔ قبلی می‌ماند.
        """
        import time as _time

        from amirhesab.core import updater

        work = Path(tempfile.mkdtemp(prefix="ah-spawn-"))
        script = work / "probe.ps1"
        marker = work / "marker.txt"
        script.write_text('param([string]$Marker)\nSet-Content -Path $Marker -Value "ok"\n',
                          encoding="utf-8-sig")
        process = updater._spawn(
            [updater._powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", str(script), "-Marker", str(marker)], work)
        deadline = _time.time() + 25
        while _time.time() < deadline and not marker.exists():
            _time.sleep(0.2)
        self.assertTrue(marker.exists(), "فرایند کمکی اجرا نشد")
        self.assertEqual(marker.read_text(encoding="utf-8-sig").strip(), "ok")
        process.wait(timeout=25)

    @unittest.skipUnless(sys.platform == "win32", "نصب خودکار فقط روی ویندوز")
    def test_launch_helper_reports_a_helper_that_never_started(self):
        """اگر اسکریپت کمکی گزارشش را ننوشت، کاربر باید خطا ببیند (سکوت ممنوع)."""
        from amirhesab.core import licensing, updater

        work = Path(tempfile.mkdtemp(prefix="ah-helper-"))
        prepared = {"helper": work / "apply_update.ps1", "setup_dir": work,
                    "exe": work / "AmirHesab.exe", "log": work / "update.log",
                    "app_pid": os.getpid(), "zip": str(work / "setup.zip")}

        class _Dummy:
            def poll(self):
                return 0

        original_spawn, original_wait = updater._spawn, updater.STARTUP_WAIT
        original_consume = licensing.consume
        updater._spawn = lambda *a, **k: _Dummy()
        updater.STARTUP_WAIT = 0
        licensing.consume = lambda: {}
        try:
            with self.assertRaises(updater.UpdateError):
                updater.launch_helper(prepared)
        finally:
            updater._spawn, updater.STARTUP_WAIT = original_spawn, original_wait
            licensing.consume = original_consume

    @unittest.skipUnless(sys.platform == "win32", "نصب خودکار فقط روی ویندوز")
    def test_helper_actually_runs_the_silent_installer(self):
        """زنجیرهٔ واقعی (helper + نصب‌کنندهٔ بی‌صدا) باید تا آخر اجرا شود.

        بستهٔ ساختگی است و نصب‌کنندهٔ داخلش فقط یک فایل نشانه می‌سازد؛ هیچ
        تغییری در نصب واقعی ویندوز انجام نمی‌شود.
        """
        import time as _time

        from amirhesab.core import licensing, updater

        work = Path(tempfile.mkdtemp(prefix="ah-e2e-"))
        staging = work / "staging"
        (staging / "app").mkdir(parents=True)
        (staging / "app" / "AmirHesab.exe").write_bytes(b"stub")
        marker = work / "installed.txt"
        (staging / "install.ps1").write_text(
            'param([switch]$Silent)\n'
            f'Set-Content -Path "{marker}" -Value "silent=$Silent"\n'
            'exit 0\n', encoding="utf-8-sig")
        archive = work / "AmirHesab-Setup-9.9.9-win-x64.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            for item in sorted(staging.rglob("*")):
                if item.is_file():
                    zf.write(item, item.relative_to(staging).as_posix())
        target = work / "Programs"   # مقصد ساختگی؛ برنامهٔ نصب‌شده دست نمی‌خورد
        target.mkdir()
        original_license = updater._require_license
        original_consume = licensing.consume
        updater._require_license = lambda: None
        licensing.consume = lambda: {}
        try:
            prepared = updater.prepare_update(archive, "9.9.9", app_pid=999_999,
                                              install_dir=target)
            self.assertFalse(Path(prepared["log"]).exists())
            updater.launch_helper(prepared)
            self.assertTrue(Path(prepared["log"]).exists(), "اسکریپت کمکی اجرا نشد")
            # ویندوز بلافاصله بعد از ساخت فایل، مدتی آن را برای خواندن قفل
            # می‌کند؛ پس هم منتظر محتوا می‌مانیم و هم قفل کوتاه را تحمل می‌کنیم.
            def _read_text(path, seconds):
                stop = _time.time() + seconds
                while True:
                    try:
                        return path.read_text(encoding="utf-8-sig")
                    except (PermissionError, FileNotFoundError):
                        if _time.time() >= stop:
                            raise
                        _time.sleep(0.2)

            deadline = _time.time() + 120
            marker_text = ""
            while _time.time() < deadline and marker_text.strip() != "silent=True":
                try:
                    marker_text = _read_text(marker, 5)
                except (PermissionError, FileNotFoundError):
                    marker_text = ""
                if marker_text.strip() != "silent=True":
                    _time.sleep(0.25)
            self.assertEqual(marker_text.strip(), "silent=True",
                             "نصب‌کنندهٔ بی‌صدا اجرا نشد")
            log_path = Path(prepared["log"])
            log_text = _read_text(log_path, 30)
            self.assertIn("اجرای نصب‌کنندهٔ بی‌صدا", log_text)
            # خط "کد خروج" کمی بعد از پایان نصب‌کننده نوشته می‌شود.
            deadline = _time.time() + 60
            while _time.time() < deadline:
                log_text = _read_text(log_path, 10)
                if "تمام شد" in log_text:
                    break
                _time.sleep(0.25)
            self.assertIn("با کد 0 تمام شد", log_text)
        finally:
            updater._require_license = original_license
            licensing.consume = original_consume
            shutil.rmtree(work, ignore_errors=True)
            shutil.rmtree(Path(tempfile.gettempdir()) / "AmirHesabUpdate-9.9.9",
                            ignore_errors=True)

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
