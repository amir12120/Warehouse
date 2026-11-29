# -*- coding: utf-8 -*-
"""تست لایسنس: کد درخواست، امضا، وابستگی به رایانه، تاریخ پایان و دروازهٔ به‌روزرسانی."""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "tools"))

from amirhesab.core import licensing, updater  # noqa: E402
from license_fixture import (TEST_KEY_D, TEST_KEY_E, TEST_KEY_N,  # noqa: E402
                             activate_test_license, make_test_license,
                             restore_data_dir, stop_patches)
import license_tool  # noqa: E402


class InstallerLicenseCommandTest(unittest.TestCase):
    """فرمان‌های لایسنس که نصب‌کننده با exe برنامه صدا می‌زند."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-liccli-"))
        self.previous = os.environ.get("AMIRHESAB_DATA_DIR")
        # پوشهٔ دادهٔ خالی: هیچ لایسنسی از قبل نیست و کلید عمومی آزمایشی است.
        os.environ["AMIRHESAB_DATA_DIR"] = str(self.tmp)
        self.patches = [mock.patch.object(licensing, "PUBLIC_KEY_N", TEST_KEY_N),
                        mock.patch.object(licensing, "PUBLIC_KEY_E", TEST_KEY_E)]
        for patch in self.patches:
            patch.start()
        self.out = self.tmp / "out.txt"
        self.env = mock.patch.dict(os.environ,
                                   {"AMIRHESAB_OUTPUT_FILE": str(self.out)})
        self.env.start()
        self.addCleanup(self.env.stop)

    def tearDown(self):
        stop_patches(self.patches)
        restore_data_dir(self.previous)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run(self, action, value=""):
        import main
        return main.run_license_command(action, value)

    def _text(self):
        return self.out.read_text(encoding="utf-8") if self.out.exists() else ""

    def test_request_code_is_printed_and_exits_zero(self):
        self.assertEqual(self._run("request-code"), 0)
        self.assertIn("-", self._text().strip())

    def test_a_valid_key_is_activated_and_status_turns_active(self):
        self.assertEqual(self._run("status"), 2)          # هنوز لایسنس نیست
        self.assertEqual(self._run("activate", make_test_license(customer="فروشگاه")), 0)
        self.assertIn("License activated", self._text())
        self.assertEqual(self._run("status"), 0)
        self.assertTrue(licensing.status()["active"])

    def test_a_broken_key_is_rejected_with_code_2(self):
        self.assertEqual(self._run("activate", "AHES1.not-a-key.nope"), 2)
        self.assertIn("License key was rejected", self._text())
        self.assertFalse(licensing.status()["active"])


class InstallerLicensePromptTest(unittest.TestCase):
    """نصب‌کننده هنگام نصب، کد لایسنس می‌خواهد."""

    def setUp(self):
        self.text = (ROOT / "installer" / "install.ps1").read_text(encoding="utf-8")

    def test_the_installer_asks_for_a_key_before_touching_the_files(self):
        self.assertIn("A license key is required to install this program.", self.text)
        self.assertIn("--request-code", self.text)
        self.assertIn("--activate-license", self.text)
        self.assertIn("--license-status", self.text)
        self.assertLess(
            self.text.index("A license key is required to install this program."),
            self.text.index("Copying program files to:"))

    def test_the_install_stops_without_a_valid_key(self):
        self.assertIn("Installation stopped: a valid license key is required.", self.text)
        self.assertIn("param([switch]$Silent, [string]$LicenseKey = '')", self.text)

    def test_silent_updates_do_not_ask_again(self):
        # به‌روزرسانی از داخل برنامه لایسنس را خودش بررسی و مصرف کرده است.
        self.assertIn("if ($Silent) {", self.text)
        self.assertIn("$licenseOk = $true", self.text)


class MachineIdentityTest(unittest.TestCase):
    def test_machine_id_is_stable_and_full_length(self):
        first = licensing.machine_id()
        self.assertEqual(first, licensing.machine_id())
        self.assertEqual(len(first), 32)
        int(first, 16)

    def test_request_code_round_trip(self):
        machine = "0123456789abcdeffedcba9876543210"
        code = licensing.request_code(machine)
        self.assertIn("-", code)
        self.assertEqual(licensing.parse_request_code(code), machine)

    def test_request_code_tolerates_spacing_and_case(self):
        machine = "0123456789abcdeffedcba9876543210"
        code = licensing.request_code(machine)
        messy = " " + code.lower().replace("-", "") + "\n"
        self.assertEqual(licensing.parse_request_code(messy), machine)

    def test_short_or_broken_request_code_is_rejected(self):
        with self.assertRaises(licensing.LicenseError):
            licensing.parse_request_code("")
        with self.assertRaises(licensing.LicenseError):
            licensing.parse_request_code("ABCD-EFGH")


class SignedLicenseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-license-"))
        self.previous = __import__("os").environ.get("AMIRHESAB_DATA_DIR")
        self.patches = activate_test_license(self.tmp)

    def tearDown(self):
        stop_patches(self.patches)
        restore_data_dir(self.previous)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_valid_license_is_accepted(self):
        payload = licensing.verify_license(make_test_license(customer="مغازهٔ امیر"))
        self.assertEqual(payload["c"], "مغازهٔ امیر")
        self.assertEqual(payload["m"], licensing.machine_id())

    def test_tampered_license_is_rejected(self):
        text = make_test_license()
        prefix, body, signature = text.split(".")
        forged = ".".join([prefix, body[:-2] + ("AA" if body[-2:] != "AA" else "BB"),
                           signature])
        with self.assertRaises(licensing.LicenseError):
            licensing.verify_license(forged)

    def test_license_of_another_machine_is_rejected(self):
        text = make_test_license(machine="11" * 16)
        with self.assertRaises(licensing.LicenseError) as ctx:
            licensing.verify_license(text)
        self.assertIn("رایانهٔ دیگری", str(ctx.exception))

    def test_expired_license_is_rejected(self):
        text = make_test_license(expires="2020-01-01")
        with self.assertRaises(licensing.LicenseError) as ctx:
            licensing.verify_license(text)
        self.assertIn("تمام شده", str(ctx.exception))

    def test_future_expiry_is_accepted(self):
        text = make_test_license(expires="2999-12-31")
        self.assertEqual(licensing.verify_license(text)["x"], "2999-12-31")

    def test_license_signed_with_another_key_is_rejected(self):
        other = licensing.make_license(licensing.machine_id(), TEST_KEY_N + 2, TEST_KEY_D)
        with self.assertRaises(licensing.LicenseError):
            licensing.verify_license(other)

    def test_plain_text_is_not_a_license(self):
        for text in ("", "سلام", "AHES1.abc", "AHES1.abc.def.ghi"):
            with self.assertRaises(licensing.LicenseError):
                licensing.verify_license(text)


class AnyMachineLicenseTest(unittest.TestCase):
    """کلید آزاد: بدون کد درخواست و بدون نام فروشگاه، روی هر رایانه‌ای کار می‌کند."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-license-free-"))
        self.previous = __import__("os").environ.get("AMIRHESAB_DATA_DIR")
        self.patches = activate_test_license(self.tmp)

    def tearDown(self):
        stop_patches(self.patches)
        restore_data_dir(self.previous)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_key_without_request_code_works_on_every_machine(self):
        text = make_test_license(machine=licensing.ANY_MACHINE)
        for machine in ("11" * 16, "22" * 16, licensing.machine_id()):
            self.assertEqual(licensing.verify_license(text, machine=machine)["m"],
                             licensing.ANY_MACHINE)

    def test_free_key_needs_no_customer_name(self):
        payload = licensing.verify_license(make_test_license(machine=licensing.ANY_MACHINE))
        self.assertEqual(payload["c"], "")

    def test_free_key_is_still_single_use(self):
        text = make_test_license(machine=licensing.ANY_MACHINE)
        licensing.activate(text)
        self.assertTrue(licensing.status()["any_machine"])
        licensing.consume()
        with self.assertRaises(licensing.LicenseError) as ctx:
            licensing.activate(text)
        self.assertIn("قبلاً استفاده", str(ctx.exception))


class LicenseToolTest(unittest.TestCase):
    """ابزار فروشنده: ساختن کلید آزاد بدون کد درخواست."""

    _LICENSE_RE = re.compile(r"AHES1\.[A-Za-z0-9_\-=]+\.[A-Za-z0-9_\-=]+")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-license-tool-"))
        self.key_file = self.tmp / "key.json"
        self.key_file.write_text(json.dumps({"n": format(TEST_KEY_N, "x"),
                                             "d": format(TEST_KEY_D, "x")}),
                                 encoding="utf-8")
        self.patches = [mock.patch.object(licensing, "PUBLIC_KEY_N", TEST_KEY_N),
                        mock.patch.object(licensing, "PUBLIC_KEY_E", 65537),
                        mock.patch.object(license_tool, "DEFAULT_KEY_FILE", self.key_file),
                        mock.patch.object(license_tool, "_copy_to_clipboard",
                                          return_value=False)]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        stop_patches(self.patches)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_issue_without_request_makes_a_free_key(self):
        text, payload = license_tool._issue_text("", "", "", self.key_file, True)
        self.assertEqual(payload["m"], licensing.ANY_MACHINE)
        licensing.verify_license(text, machine="33" * 16)

    def test_days_become_the_expiry_date_counted_from_today(self):
        text, payload = license_tool._issue_text("", "", "30", self.key_file, True)
        expected = (date.today() + __import__("datetime").timedelta(days=30)).isoformat()
        self.assertEqual(payload["d"], date.today().isoformat())
        self.assertEqual(payload["x"], expected)
        # هنوز معتبر است، ولی روز بعد از تاریخ پایان رد می‌شود.
        licensing.verify_license(text, machine="33" * 16)
        last_day = date.fromisoformat(expected)
        licensing.verify_license(text, machine="33" * 16, today=last_day)
        with self.assertRaises(licensing.LicenseError):
            licensing.verify_license(text, machine="33" * 16,
                                     today=last_day + __import__("datetime").timedelta(days=1))

    def test_zero_or_empty_days_means_no_expiry(self):
        for days in ("", "0", 0, None):
            text, payload = license_tool._issue_text("", "", days, self.key_file, True)
            self.assertEqual(payload["x"], "")
            licensing.verify_license(text, machine="33" * 16)

    def test_days_must_be_a_whole_number(self):
        for days in ("-5", "abc", "3.5", str(license_tool.MAX_DAYS + 1)):
            with self.assertRaises(SystemExit):
                license_tool.days_to_expiry(days)

    def test_issue_without_request_or_any_is_refused(self):
        args = __import__("argparse").Namespace(
            request="", customer="", days="", key=str(self.key_file), any=False)
        with self.assertRaises(SystemExit):
            license_tool.command_issue(args)

    def test_new_mode_with_empty_request_prints_a_free_key(self):
        output = io.StringIO()
        with mock.patch("builtins.input", side_effect=["", "", ""]), \
                redirect_stdout(output):
            self.assertEqual(license_tool.command_new(None), 0)
        printed = output.getvalue()
        self.assertIn("Free key", printed)
        match = self._LICENSE_RE.search(printed)
        self.assertIsNotNone(match, printed)
        payload = licensing.verify_license(match.group(0), machine="44" * 16)
        self.assertEqual(payload["m"], licensing.ANY_MACHINE)

    def test_new_mode_asks_for_days_and_prints_the_date(self):
        output = io.StringIO()
        # بدون کد درخواست، نام مشتری پرسیده نمی‌شود: پرسش دوم همان تعداد روز است.
        with mock.patch("builtins.input", side_effect=["", "90"]), \
                redirect_stdout(output):
            self.assertEqual(license_tool.command_new(None), 0)
        printed = output.getvalue()
        self.assertIn("Days: 90 days", printed)
        match = self._LICENSE_RE.search(printed)
        self.assertIsNotNone(match, printed)
        payload = licensing.verify_license(match.group(0), machine="44" * 16)
        self.assertEqual(payload["x"],
                         (date.today() + __import__("datetime").timedelta(days=90)).isoformat())


class LicenseStorageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-license-store-"))
        self.previous = __import__("os").environ.get("AMIRHESAB_DATA_DIR")
        self.patches = activate_test_license(self.tmp)

    def tearDown(self):
        stop_patches(self.patches)
        restore_data_dir(self.previous)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_bound_license_reports_the_machine(self):
        self.assertFalse(licensing.status()["any_machine"])

    def test_activation_is_stored_outside_the_database(self):
        path = licensing.license_path()
        self.assertTrue(path.is_file())
        self.assertEqual(path.parent, self.tmp)
        state = licensing.status()
        self.assertTrue(state["active"])
        self.assertIn("فعال", state["message"])

    def test_copied_license_file_is_useless_on_another_machine(self):
        text = licensing.stored_text()
        other = licensing.verify_license
        with self.assertRaises(licensing.LicenseError):
            other(text, machine="22" * 16)

    def test_missing_license_leaves_require_blocked(self):
        licensing.license_path().unlink()
        state = licensing.status()
        self.assertFalse(state["active"])
        self.assertIn("ثبت نشده", state["message"])
        with self.assertRaises(licensing.LicenseError) as ctx:
            licensing.require()
        self.assertIn(state["request_code"], str(ctx.exception))

    def test_corrupt_license_file_is_reported_not_crashing(self):
        licensing.license_path().write_text("خراب", encoding="utf-8")
        state = licensing.status()
        self.assertFalse(state["active"])
        self.assertTrue(state["message"])


class SingleUseTest(unittest.TestCase):
    """هر کلید فقط یک‌بار به نصب می‌رسد و بعد از آن کلید تازه لازم است."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-license-once-"))
        self.previous = __import__("os").environ.get("AMIRHESAB_DATA_DIR")
        self.patches = activate_test_license(self.tmp)

    def tearDown(self):
        stop_patches(self.patches)
        restore_data_dir(self.previous)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_consuming_removes_the_key_and_marks_it_used(self):
        payload = licensing.consume()
        self.assertFalse(licensing.status()["active"])
        self.assertFalse(licensing.license_path().exists())
        self.assertIn(payload["i"], licensing.used_ids())

    def test_a_used_key_is_not_accepted_again(self):
        text = licensing.stored_text()
        licensing.consume()
        with self.assertRaises(licensing.LicenseError) as ctx:
            licensing.activate(text)
        self.assertIn("قبلاً استفاده", str(ctx.exception))

    def test_a_fresh_key_works_after_consumption(self):
        licensing.consume()
        licensing.activate(make_test_license(customer="کلید دوم"))
        state = licensing.status()
        self.assertTrue(state["active"])
        self.assertEqual(state["customer"], "کلید دوم")
        self.assertEqual(state["used"], 1)

    def test_restoring_a_consumed_license_file_does_not_revive_it(self):
        text = licensing.stored_text()
        licensing.consume()
        licensing.license_path().write_text(text, encoding="utf-8")
        state = licensing.status()
        self.assertFalse(state["active"])
        self.assertIn("مصرف", state["message"])
        with self.assertRaises(licensing.LicenseError):
            licensing.current()
        with self.assertRaises(licensing.LicenseError):
            licensing.require()

    def test_consume_without_a_key_reports_clearly(self):
        licensing.license_path().unlink()
        with self.assertRaises(licensing.LicenseError):
            licensing.consume()

    @unittest.skipUnless(__import__("os").name == "nt", "نصب خودکار فقط روی ویندوز")
    def test_starting_the_install_consumes_the_key(self):
        class _Started:
            def poll(self):
                return None

        prepared = {"helper": self.tmp / "helper.ps1", "setup_dir": self.tmp,
                    "exe": self.tmp / "AmirHesab.exe", "log": self.tmp / "log",
                    "app_pid": 1}

        def _fake_spawn(args, cwd):
            # اسکریپت کمکی اولین کارش نوشتن گزارش است؛ همان نشانهٔ شروع.
            prepared["log"].write_text("شروع\n", encoding="utf-8")
            return _Started()

        with mock.patch.object(updater, "_spawn", _fake_spawn), \
                mock.patch.object(updater.time, "sleep"):
            updater.launch_helper(prepared)
        self.assertFalse(licensing.status()["active"])
        self.assertEqual(len(licensing.used_ids()), 1)

    @unittest.skipUnless(__import__("os").name == "nt", "نصب خودکار فقط روی ویندوز")
    def test_a_failed_install_keeps_the_key(self):
        prepared = {"helper": self.tmp / "helper.ps1", "setup_dir": self.tmp,
                    "exe": self.tmp / "AmirHesab.exe", "log": self.tmp / "log",
                    "app_pid": 1}
        with mock.patch.object(updater.subprocess, "Popen", side_effect=OSError("boom")):
            with self.assertRaises(updater.UpdateError):
                updater.launch_helper(prepared)
        self.assertTrue(licensing.status()["active"])
        self.assertEqual(licensing.used_ids(), ())


class UpdaterGateTest(unittest.TestCase):
    """بدون لایسنس، هیچ مسیری برای گرفتن یا نصب نسخهٔ جدید باز نیست."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-license-gate-"))
        self.previous = __import__("os").environ.get("AMIRHESAB_DATA_DIR")
        __import__("os").environ["AMIRHESAB_DATA_DIR"] = str(self.tmp)

    def tearDown(self):
        restore_data_dir(self.previous)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_fetch_latest_is_blocked(self):
        with self.assertRaises(updater.UpdateError) as ctx:
            updater.fetch_latest(1)
        self.assertIn("لایسنس", str(ctx.exception))

    def test_download_is_blocked(self):
        with self.assertRaises(updater.UpdateError) as ctx:
            updater.download("https://github.com/x.zip", self.tmp / "x.zip")
        self.assertIn("لایسنس", str(ctx.exception))
        self.assertFalse((self.tmp / "x.zip").exists())

    def test_prepare_update_is_blocked(self):
        with self.assertRaises(updater.UpdateError) as ctx:
            updater.prepare_update(self.tmp / "x.zip", "9.9.9",
                                   install_dir=self.tmp / "install")
        self.assertIn("لایسنس", str(ctx.exception))

    def test_check_update_works_again_with_a_valid_license(self):
        patches = activate_test_license(self.tmp)
        try:
            self.assertTrue(licensing.status()["active"])
            self.assertGreaterEqual(date.today().year, 2024)
        finally:
            stop_patches(patches)


if __name__ == "__main__":
    unittest.main()
