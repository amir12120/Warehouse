# -*- coding: utf-8 -*-
"""آزمون قفل نسخه: بعد از به‌روزرسانی، نسخهٔ قدیمی روی رایانه اجرا نمی‌شود."""

import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from amirhesab import VERSION
from amirhesab.core import db, updater, versionlock
from amirhesab.core.services import Store

ROOT = Path(__file__).resolve().parents[1]


class VersionLockTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wh-verlock-"))
        patcher = mock.patch.dict(os.environ, {"AMIRHESAB_DATA_DIR": str(self.tmp)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))

    def test_first_run_records_the_current_version(self):
        self.assertEqual(versionlock.minimum(), "")
        state = versionlock.guard()
        self.assertEqual(versionlock.minimum(), VERSION)
        self.assertEqual(state["version"], VERSION)
        # پوشهٔ داده ساخته می‌شود، ولی خود فایل اطلاعات دست نمی‌خورد.
        self.assertFalse((self.tmp / "amirhesab.db").exists())

    def test_older_version_is_refused_after_an_update(self):
        versionlock.record("1.18.0")
        with self.assertRaises(versionlock.OldVersionError) as ctx:
            versionlock.guard("1.17.3")
        self.assertIn("1.17.3", str(ctx.exception))
        self.assertIn("1.18.0", str(ctx.exception))

    def test_newer_or_equal_version_is_allowed_and_raises_the_bar(self):
        versionlock.record("1.17.3")
        versionlock.guard("1.18.1")
        self.assertEqual(versionlock.minimum(), "1.18.1")
        versionlock.guard("1.18.1")
        self.assertEqual(versionlock.minimum(), "1.18.1")

    def test_record_never_lowers_the_minimum(self):
        versionlock.record("1.18.1")
        self.assertEqual(versionlock.record("1.17.3"), "1.18.1")
        self.assertEqual(versionlock.minimum(), "1.18.1")

    def test_corrupt_state_file_does_not_block_the_app(self):
        versionlock.state_path().write_text("این یک json نیست", encoding="utf-8")
        versionlock.guard()
        saved = json.loads(versionlock.state_path().read_text(encoding="utf-8"))
        self.assertEqual(saved["version"], VERSION)

    def test_bom_in_the_state_file_is_tolerated(self):
        # نصب‌کننده ویندوز ممکن است فایل را با BOM بنویسد
        versionlock.state_path().write_text('\ufeff{"version": "1.18.1"}',
                                            encoding="utf-8")
        self.assertEqual(versionlock.minimum(), "1.18.1")
        self.assertRaises(versionlock.OldVersionError, versionlock.check, "1.18.0")

    def test_state_file_is_outside_the_database(self):
        # با بازیابی پشتیبان یا نصب دوباره، این فایل برنمی‌گردد/عوض نمی‌شود.
        versionlock.record("1.18.1")
        self.assertEqual(versionlock.state_path().parent, self.tmp)
        self.assertNotEqual(versionlock.state_path().suffix, ".db")
        self.assertTrue(versionlock.state_path().is_file())

    def test_support_override_releases_the_lock_for_one_run(self):
        versionlock.record("1.18.1")
        with mock.patch.dict(os.environ, {versionlock.OVERRIDE_ENV: "1"}):
            versionlock.guard("1.0.0")
        # override فقط همان اجرا را باز می‌کند و سقف ثبت‌شده را پایین نمی‌آورد
        self.assertEqual(versionlock.minimum(), "1.18.1")
        self.assertRaises(versionlock.OldVersionError, versionlock.check, "1.0.0")

    def test_parse_version_handles_prefixes_and_short_values(self):
        self.assertEqual(versionlock.parse_version("v1.18.1"), (1, 18, 1))
        self.assertEqual(versionlock.parse_version("1.18"), (1, 18, 0))
        self.assertEqual(versionlock.parse_version(""), (0, 0, 0))


class DataFileGuardTest(unittest.TestCase):
    """قفل دوم: فایل اطلاعاتی که نسخهٔ تازه‌تر باز کرده، با نسخهٔ قدیمی باز نمی‌شود."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wh-dbguard-"))
        patcher = mock.patch.dict(os.environ, {"AMIRHESAB_DATA_DIR": str(self.tmp)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.db_path = self.tmp / "amirhesab.db"

    def _stamp(self, version):
        conn = sqlite3.connect(self.db_path)
        conn.execute("UPDATE meta SET value=? WHERE key='app_version'", (version,))
        conn.commit()
        conn.close()

    def test_newer_stamp_blocks_an_older_build(self):
        Store(self.db_path, auto_backup=False).close()
        self._stamp("99.0.0")
        with self.assertRaises(db.AppVersionTooNewError):
            Store(self.db_path, auto_backup=False)

    def test_same_build_opens_and_refreshes_the_stamp(self):
        Store(self.db_path, auto_backup=False).close()
        self._stamp("1.0.0")
        Store(self.db_path, auto_backup=False).close()
        conn = sqlite3.connect(self.db_path)
        value = conn.execute(
            "SELECT value FROM meta WHERE key='app_version'").fetchone()[0]
        conn.close()
        self.assertEqual(value, VERSION)

    def test_support_override_releases_the_database_lock(self):
        Store(self.db_path, auto_backup=False).close()
        self._stamp("99.0.0")
        with mock.patch.dict(os.environ, {versionlock.OVERRIDE_ENV: "1"}):
            Store(self.db_path, auto_backup=False).close()


class DowngradeGuardsTest(unittest.TestCase):
    """هیچ راهی برای برگشتن به نسخهٔ قدیمی نمانده باشد."""

    def test_updater_refuses_an_older_or_equal_package(self):
        with mock.patch.object(updater, "_require_license", return_value=None):
            for version in ("1.0.0", "1.17.3", VERSION):
                with self.assertRaises(updater.UpdateError):
                    updater.prepare_update(Path("بستهٔ-ناموجود.zip"), version)

    def test_installer_refuses_to_install_an_older_package(self):
        text = (ROOT / "installer" / "install.ps1").read_text(encoding="utf-8")
        self.assertIn("Downgrading is not supported", text)
        self.assertIn("([version]$Version) -lt ([version]$OldVersion)", text)

    def test_installer_stamps_the_new_version_right_after_copying_the_files(self):
        text = (ROOT / "installer" / "install.ps1").read_text(encoding="utf-8")
        copy_at = text.index("Copy-Item -Path (Join-Path $Source '*')")
        stamp_at = text.index("install-state.json")
        shortcut_at = text.index("Creating the Start-menu shortcut")
        self.assertLess(copy_at, stamp_at)
        self.assertLess(stamp_at, shortcut_at)

    def test_app_start_checks_the_version_lock(self):
        text = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn("versionlock.guard()", text)
        self.assertIn("OldVersionError", text)
        self.assertIn("AppVersionTooNewError", text)


if __name__ == "__main__":
    unittest.main()
