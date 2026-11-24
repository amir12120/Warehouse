"""دکمه‌های به‌روزرسانی در صفحهٔ تنظیمات Qt: بررسی، دانلود، پشتیبان و بستن.

شبکه و نصب واقعی شبیه‌سازی می‌شوند تا تست سریع و بی‌خطر بماند؛ خودِ دانلود و
نصب‌کننده در ``test_updater.py`` جداگانه آزمایش شده‌اند.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from amirhesab import VERSION  # noqa: E402
from amirhesab.core import licensing, updater  # noqa: E402
from license_fixture import (activate_test_license, make_test_license,  # noqa: E402
                             restore_data_dir, stop_patches)

try:
    import PySide6  # noqa: F401
    HAS_QT = True
except Exception:  # noqa: BLE001
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class UpdateSettingsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def setUp(self):
        from amirhesab.qt import app as qt_app_module
        from amirhesab.qt import tab_settings

        self.tab_settings = tab_settings
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-update-ui-"))
        # دانلود و نصب نسخهٔ جدید فقط با لایسنس معتبر باز می‌شود؛ برای تست
        # همین شرایط با کلید آزمایشی ساخته می‌شود.
        self.previous_data_dir = os.environ.get("AMIRHESAB_DATA_DIR")
        self.license_patches = activate_test_license(self.tmp / "data")
        self.app = qt_app_module.QtApp(
            db_path=self.tmp / "test.db", start_hidden=True,
            user={"username": "admin", "name": "مدیر", "role": "owner"})
        self.tab = self.app.tabs["settings"]
        self.calls = {}
        self.messages = []
        self.errors = []

        self.patches = [
            mock.patch.object(tab_settings, "info",
                              lambda _parent, title, text, *a, **k:
                              self.messages.append((title, text))),
            mock.patch.object(tab_settings, "warn",
                              lambda _parent, title, text, *a, **k:
                              self.messages.append((title, text))),
            mock.patch.object(tab_settings, "error",
                              lambda _parent, title, text, *a, **k:
                              self.errors.append((title, text))),
            mock.patch.object(self.app, "on_close",
                              side_effect=lambda: self.calls.__setitem__("close", True)),
        ]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in reversed(self.patches):
            patch.stop()
        try:
            self.app.store.close()
        except Exception:  # noqa: BLE001
            pass
        self.app.root.close()
        stop_patches(self.license_patches)
        restore_data_dir(self.previous_data_dir)

    def release_info(self, version="9.9.9", notes="تغییرات آزمایشی"):
        return {"version": updater.parse_version(version), "tag": f"v{version}",
                "name": "آزمایشی", "notes": notes,
                "url": "https://github.com/example/x.zip", "asset_id": 1,
                "size": 10, "published_at": "", "source": "api"}

    def test_up_to_date_does_not_offer_install(self):
        with mock.patch.object(updater, "fetch_latest",
                               return_value=self.release_info(VERSION)):
            self.tab.check_update()

        self.assertIn("به‌روز", self.tab.update_label.text())
        self.assertFalse(self.tab.install_btn.isEnabled())

    def test_new_version_enables_the_install_button(self):
        with mock.patch.object(updater, "fetch_latest",
                               return_value=self.release_info()):
            self.tab.check_update()

        self.assertIn("نسخهٔ تازه", self.tab.update_label.text())
        self.assertIn("9.9.9", self.tab.update_label.text())
        self.assertTrue(self.tab.install_btn.isEnabled())
        self.assertIn("تغییرات آزمایشی", self.tab.update_notes.text())

    def test_without_a_license_the_update_is_blocked(self):
        licensing.license_path().unlink()
        self.tab._refresh_license()
        self.assertFalse(self.tab.check_btn.isEnabled())
        with mock.patch.object(updater, "fetch_latest") as fetch:
            self.tab.check_update()
        self.assertFalse(fetch.called, "بدون لایسنس نباید بررسی نسخه انجام شود")
        self.assertFalse(self.tab.install_btn.isEnabled())
        self.assertTrue(self.messages)
        self.assertIn("لایسنس", self.messages[-1][0])

    def test_license_activation_shows_the_status_and_enables_the_check(self):
        state = licensing.status()
        self.assertTrue(state["active"])
        self.assertTrue(self.tab.check_btn.isEnabled())
        self.assertIn("فعال", self.tab.license_label.text())
        self.assertIn(state["request_code"], self.tab.license_code.text())

    def test_activating_a_key_from_settings_unlocks_the_update(self):
        licensing.license_path().unlink()
        self.tab._refresh_license()
        self.assertFalse(self.tab.check_btn.isEnabled())
        key = make_test_license(customer="آزمون تنظیمات")
        with mock.patch("PySide6.QtWidgets.QInputDialog.getMultiLineText",
                        return_value=(key, True)):
            self.tab.activate_license()
        self.assertTrue(licensing.status()["active"])
        self.assertTrue(self.tab.check_btn.isEnabled())
        self.assertIn("آزمون تنظیمات", self.tab.license_label.text())

    @unittest.skipUnless(os.name == "nt", "شروع نصب به‌روزرسانی فقط روی ویندوز")
    def test_the_installed_update_says_the_key_was_used(self):
        """پس از شروع نصب، پیام باید روشن بگوید کلید مصرف شده است."""
        def fake_download(url, dest, expected_size=0, progress=None,
                          timeout=60.0, asset_id=0):
            dest = Path(dest)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"fake")
            return dest

        with mock.patch.object(updater, "fetch_latest",
                               return_value=self.release_info()), \
             mock.patch.object(updater, "download", side_effect=fake_download), \
             mock.patch.object(updater, "backup_before_update",
                               side_effect=lambda *a: self.tmp / "b.db"), \
             mock.patch.object(updater, "prepare_update",
                               side_effect=lambda *a, **k: {"helper": "h"}), \
             mock.patch.object(updater, "launch_helper", side_effect=lambda p: object()):
            self.tab.check_update()
            self.tab.install_update()

        titles = [title for title, _text in self.messages]
        self.assertIn("نصب شروع شد", titles)
        text = dict(self.messages)["نصب شروع شد"]
        self.assertIn("مصرف شد", text)

    def test_failed_check_reports_and_keeps_the_button_disabled(self):
        with mock.patch.object(updater, "fetch_latest",
                               side_effect=RuntimeError("اینترنت قطع است")):
            self.tab.check_update()

        self.assertFalse(self.tab.install_btn.isEnabled())
        self.assertIn("اینترنت قطع است", self.tab.update_notes.text())
        self.assertTrue(self.messages)

    @unittest.skipUnless(os.name == "nt", "نصب خودکار به‌روزرسانی فقط روی ویندوز")
    def test_install_downloads_backs_up_and_closes_the_app(self):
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
            self.tab.check_update()
            self.tab.install_update()

        self.assertTrue(self.calls.get("url", "").endswith(".zip"))
        self.assertEqual(updater.parse_version(self.calls.get("backup")), (9, 9, 9))
        self.assertEqual(updater.parse_version(self.calls.get("prepare")), (9, 9, 9))
        self.assertTrue(self.calls.get("launch"))
        self.assertTrue(self.calls.get("close"),
                        "بعد از آماده‌سازی نصب، برنامه باید بسته شود")
        self.assertFalse(self.errors, f"خطاهای ناخواسته: {self.errors}")


if __name__ == "__main__":
    unittest.main()
