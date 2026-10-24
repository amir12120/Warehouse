"""تست رابط دکمهٔ به‌روزرسانی: بررسی، دانلود، پشتیبان، آماده‌سازی و بستن برنامه.

شبکه و نصب واقعی شبیه‌سازی می‌شوند تا تست سریع و بی‌خطر بماند؛ خودِ دانلود و
نصب‌کننده در ``test_updater.py`` جداگانه آزمایش شده‌اند.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import time
import tkinter
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab import VERSION  # noqa: E402
from amirhesab.core import updater  # noqa: E402


def _display_available() -> bool:
    try:
        root = tkinter.Tk()
        root.withdraw()
        root.destroy()
        return True
    except tkinter.TclError:
        return False


@unittest.skipUnless(_display_available(), "پنجرهٔ گرافیکی در دسترس نیست")
class UpdateButtonTest(unittest.TestCase):
    def setUp(self):
        from amirhesab.ui.app import AmirApp
        from amirhesab.ui import tab_settings

        self.tab_settings = tab_settings
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-update-ui-"))
        self.app = AmirApp(db_path=self.tmp / "test.db", start_hidden=True)
        self.tab = self.app.tabs["settings"]
        self.calls = {}
        self.errors = []
        self.messages = []

        def fake_confirm(*_args, **_kwargs):
            self.calls["confirm"] = self.calls.get("confirm", 0) + 1
            return True

        def fake_info(_parent, title, message, *_args, **_kwargs):
            self.messages.append((title, message))

        def fake_error(_parent, title, message, *_args, **_kwargs):
            self.errors.append((title, message))

        self.patches = [
            mock.patch.object(tab_settings, "confirm", fake_confirm),
            mock.patch.object(tab_settings, "info", fake_info),
            mock.patch.object(tab_settings, "error", fake_error),
            mock.patch.object(self.app, "quit_app",
                              side_effect=lambda: self.calls.__setitem__("quit", True)),
            mock.patch.object(updater, "is_frozen", return_value=True),
        ]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in reversed(self.patches):
            patch.stop()
        try:
            self.app.on_close()
        except Exception:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def pump(self, predicate, timeout=8.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.app.root.update()
            if predicate():
                return True
            time.sleep(0.05)
        return False

    def release_info(self, version="9.9.9", notes="تغییرات آزمایشی"):
        return {"version": updater.parse_version(version), "tag": f"v{version}",
                "name": "آزمایشی", "notes": notes,
                "url": "https://github.com/example/x.zip", "asset_id": 1,
                "size": 10, "published_at": "", "source": "api"}

    def test_up_to_date_does_not_download(self):
        with mock.patch.object(updater, "fetch_latest",
                               return_value=self.release_info(VERSION)):
            self.tab.start_update()
            self.assertTrue(self.pump(lambda: not self.tab._update_busy))
        self.assertIn("به‌روز", str(self.tab.update_status.cget("text")))
        self.assertNotIn("download", self.calls)
        self.assertTrue(self.messages)

    def test_new_version_downloads_backs_up_and_relaunches(self):
        def fake_download(url, dest, expected_size=0, progress=None,
                          timeout=60.0, asset_id=0):
            dest = Path(dest)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"fake")
            self.calls.update(url=url, asset_id=asset_id)
            if progress:
                progress(2, 2)
            return dest

        def fake_backup(_store, version):
            self.calls["backup"] = version
            return self.tmp / "backup.db"

        def fake_prepare(_zip, version, app_pid=None, install_dir=None):
            self.calls["prepare"] = version
            return {"helper": self.tmp / "helper.ps1", "exe": self.tmp / "app.exe",
                    "app_pid": 1, "setup_dir": self.tmp, "log": self.tmp / "log"}

        def fake_launch(_prepared):
            self.calls["launch"] = True
            return object()

        with mock.patch.object(updater, "fetch_latest",
                               return_value=self.release_info()), \
             mock.patch.object(updater, "download", side_effect=fake_download), \
             mock.patch.object(updater, "backup_before_update", side_effect=fake_backup), \
             mock.patch.object(updater, "prepare_update", side_effect=fake_prepare), \
             mock.patch.object(updater, "launch_helper", side_effect=fake_launch):
            self.tab.start_update()
            self.assertTrue(self.pump(lambda: self.calls.get("quit"), timeout=10))

        self.assertTrue(self.calls.get("url", "").endswith(".zip"))
        self.assertEqual(updater.parse_version(self.calls.get("backup")), (9, 9, 9))
        self.assertEqual(updater.parse_version(self.calls.get("prepare")), (9, 9, 9))
        self.assertTrue(self.calls.get("launch"))
        self.assertFalse(self.errors, f"خطاهای ناخواسته: {self.errors}")
        self.assertEqual(str(self.tab.update_button.cget("state")), "normal")


if __name__ == "__main__":
    unittest.main()
