"""تست به‌روزرسان: نسخه‌ها، انتخاب فایل انتشار، دانلود، باز کردن امن و آماده‌سازی نصب."""

from __future__ import annotations

import http.server
import os
import shutil
import socket
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from amirhesab.core import updater  # noqa: E402
from license_fixture import (activate_test_license, restore_data_dir,  # noqa: E402
                             stop_patches)


def make_zip(path: Path, *, extra: dict | None = None) -> Path:
    """ساخت بستهٔ نصب آزمایشی با ساختار واقعی انتشار."""
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("install.ps1", "param([switch]$Silent)\n")
        archive.writestr("install.cmd", "@echo off\n")
        archive.writestr("app/AmirHesab.exe", b"fake-exe")
        archive.writestr("README-نصب.txt", "راهنما")
        for name, data in (extra or {}).items():
            archive.writestr(name, data)
    return path


class TestVersions(unittest.TestCase):
    def test_parse_version_variants(self):
        self.assertEqual(updater.parse_version("v1.3.0"), (1, 3, 0))
        self.assertEqual(updater.parse_version("1.10.2"), (1, 10, 2))
        self.assertEqual(updater.parse_version("Release v2.0.1-beta"), (2, 0, 1))

    def test_invalid_version_raises_persian_error(self):
        with self.assertRaises(updater.UpdateError):
            updater.parse_version("آخرین نسخه")

    def test_newer_compares_numerically_not_as_text(self):
        self.assertTrue(updater.is_newer("1.10.0", "1.9.9"))
        self.assertFalse(updater.is_newer("1.2.3", "1.2.3"))
        self.assertFalse(updater.is_newer("1.2.2", "1.2.3"))

    def test_version_text(self):
        self.assertEqual(updater.version_text((1, 3, 0)), "1.3.0")

    def test_tuple_version_is_accepted(self):
        self.assertTrue(updater.is_newer((1, 4, 0), "1.3.9"))
        self.assertEqual(updater.parse_version((2, 0, 1)), (2, 0, 1))


class TestReleasePayload(unittest.TestCase):
    def payload(self, names):
        return {
            "tag_name": "v1.4.2",
            "name": "Release 1.4.2",
            "body": "یادداشت نسخه",
            "published_at": "2026-10-25T00:00:00Z",
            "assets": [{"name": n, "id": 1000 + i, "browser_download_url":
                        f"https://github.com/amir12120/Warehouse/releases/download/v1.4.2/{n}",
                        "size": 100 + i} for i, n in enumerate(names)],
        }

    def test_prefers_the_exact_setup_asset(self):
        info = updater._release_from_json(self.payload(
            ["other.zip", "AmirHesab-Setup-1.4.2-win-x64.zip"]))
        self.assertEqual(info["version"], (1, 4, 2))
        self.assertEqual(info["size"], 101)
        self.assertEqual(info["asset_id"], 1001)
        self.assertTrue(info["url"].endswith("AmirHesab-Setup-1.4.2-win-x64.zip"))
        self.assertEqual(info["notes"], "یادداشت نسخه")

    def test_falls_back_to_any_setup_zip(self):
        info = updater._release_from_json(self.payload(["AmirHesab-Setup-1.4.2.zip"]))
        self.assertTrue(info["url"].endswith(".zip"))

    def test_release_without_zip_is_reported(self):
        with self.assertRaises(updater.UpdateError):
            updater._release_from_json(self.payload(["source.tar.gz"]))


class TestTokenDiscovery(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-token-"))
        self.previous = os.environ.get("AMIRHESAB_DATA_DIR")
        os.environ["AMIRHESAB_DATA_DIR"] = str(self.tmp)

    def tearDown(self):
        if self.previous is None:
            os.environ.pop("AMIRHESAB_DATA_DIR", None)
        else:
            os.environ["AMIRHESAB_DATA_DIR"] = self.previous
        os.environ.pop(updater.TOKEN_ENV, None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_token_is_read_from_local_file_without_printing(self):
        (self.tmp / "github_token.txt").write_text("file-token\n", encoding="utf-8")
        self.assertEqual(updater._token(), "file-token")

    def test_environment_variable_wins(self):
        (self.tmp / "github_token.txt").write_text("file-token", encoding="utf-8")
        os.environ[updater.TOKEN_ENV] = "env-token"
        self.assertEqual(updater._token(), "env-token")

    def test_missing_token_is_empty(self):
        self.assertEqual(updater._token(), "")

    def test_auth_header_only_goes_to_github(self):
        request = updater._request("https://api.github.com/x", 5, token="secret")
        self.assertEqual(request.get_header("Authorization"), "Bearer secret")
        other = updater._request("https://evil.example.com/x", 5, token="secret")
        self.assertIsNone(other.get_header("Authorization"))

    def test_asset_url_uses_api_when_id_is_known(self):
        self.assertEqual(updater.API_ASSET.format(asset_id=42),
                         "https://api.github.com/repos/amir12120/Warehouse/releases/assets/42")


class _ZipHandler(http.server.BaseHTTPRequestHandler):
    zip_bytes = b""
    fail = False

    def do_GET(self):                      # noqa: N802 - نام ثابت کتابخانه
        if self.fail:
            self.send_error(500, "boom")
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Length", str(len(self.zip_bytes)))
        self.end_headers()
        self.wfile.write(self.zip_bytes)

    def log_message(self, *_args):
        pass


class DownloadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-updater-"))
        cls.zip_path = make_zip(cls.tmp / "setup.zip")
        _ZipHandler.zip_bytes = cls.zip_path.read_bytes()
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _ZipHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        # دانلود فقط با لایسنس معتبر انجام می‌شود؛ لایسنس آزمایشی می‌گذاریم.
        self.data_dir = Path(tempfile.mkdtemp(prefix="amirhesab-download-license-"))
        self.previous_data_dir = os.environ.get("AMIRHESAB_DATA_DIR")
        self.license_patches = activate_test_license(self.data_dir)

    def tearDown(self):
        stop_patches(self.license_patches)
        restore_data_dir(self.previous_data_dir)
        shutil.rmtree(self.data_dir, ignore_errors=True)

    def url(self, name="setup.zip"):
        return f"http://127.0.0.1:{self.port}/{name}"

    def test_only_trusted_https_hosts_are_allowed(self):
        with self.assertRaises(updater.UpdateError):
            updater._check_url("http://github.com/x.zip")
        with self.assertRaises(updater.UpdateError):
            updater._check_url("https://evil.example.com/x.zip")
        updater._check_url("https://github.com/x.zip")

    def test_download_reports_progress_and_verifies_zip(self):
        target = self.tmp / "downloaded.zip"
        seen = []
        with mock.patch.object(updater, "_ALLOWED_HOSTS", ("127.0.0.1",)), \
                mock.patch.object(updater, "_ALLOWED_SCHEMES", ("http",)):
            updater.download(self.url(), target, expected_size=len(_ZipHandler.zip_bytes),
                             progress=lambda done, total: seen.append((done, total)))
        self.assertTrue(target.is_file())
        self.assertEqual(target.read_bytes(), _ZipHandler.zip_bytes)
        self.assertTrue(seen)
        self.assertEqual(seen[-1][0], len(_ZipHandler.zip_bytes))
        self.assertFalse(target.with_name(target.name + ".part").exists())

    def test_size_mismatch_is_rejected(self):
        target = self.tmp / "wrong-size.zip"
        with mock.patch.object(updater, "_ALLOWED_HOSTS", ("127.0.0.1",)), \
                mock.patch.object(updater, "_ALLOWED_SCHEMES", ("http",)):
            with self.assertRaises(updater.UpdateError):
                updater.download(self.url(), target, expected_size=5)
        self.assertFalse(target.exists())

    def test_non_zip_payload_is_rejected(self):
        target = self.tmp / "not-a-zip.zip"
        with mock.patch.object(updater, "_ALLOWED_HOSTS", ("127.0.0.1",)), \
                mock.patch.object(updater, "_ALLOWED_SCHEMES", ("http",)):
            _ZipHandler.zip_bytes = b"<html>not a zip</html>"
            try:
                with self.assertRaises(updater.UpdateError):
                    updater.download(self.url(), target)
            finally:
                _ZipHandler.zip_bytes = self.zip_path.read_bytes()
        self.assertFalse(target.exists())

    def test_network_failure_has_friendly_message(self):
        # پورت بسته: اتصال برقرار نمی‌شود
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        with mock.patch.object(updater, "_ALLOWED_HOSTS", ("127.0.0.1",)), \
                mock.patch.object(updater, "_ALLOWED_SCHEMES", ("http",)):
            with self.assertRaises(updater.UpdateError) as ctx:
                updater.download(f"http://127.0.0.1:{port}/x.zip",
                                 self.tmp / "none.zip", timeout=2)
        self.assertIn("دانلود", str(ctx.exception))


class ExtractTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-extract-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_extract_and_verify_package(self):
        archive = make_zip(self.tmp / "setup.zip")
        root = updater.extract(archive, self.tmp / "out")
        updater.verify_package(root)
        self.assertTrue((root / "app" / "AmirHesab.exe").is_file())

    def test_path_traversal_is_blocked(self):
        archive = self.tmp / "evil.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("../outside.txt", "bad")
        with self.assertRaises(updater.UpdateError):
            updater.extract(archive, self.tmp / "safe")
        self.assertFalse((self.tmp / "outside.txt").exists())

    def test_absolute_path_is_blocked(self):
        archive = self.tmp / "absolute.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("C:/Windows/evil.txt", "bad")
        with self.assertRaises(updater.UpdateError):
            updater.extract(archive, self.tmp / "safe2")

    def test_incomplete_package_is_rejected(self):
        archive = self.tmp / "incomplete.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("install.ps1", "x")
        root = updater.extract(archive, self.tmp / "out2")
        with self.assertRaises(updater.UpdateError):
            updater.verify_package(root)


# بستهٔ آزمون باید از نسخهٔ جاری تازه‌تر باشد؛ به‌روزرسانی رو به جلوست و نسخهٔ
# قدیمی‌تر یا مساوی عمداً رد می‌شود.
NEWER_VERSION = "9.9.9"


class PrepareUpdateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-prepare-"))
        self.archive = make_zip(self.tmp / "setup.zip")
        self.previous_data_dir = os.environ.get("AMIRHESAB_DATA_DIR")
        self.license_patches = activate_test_license(
            Path(tempfile.mkdtemp(prefix="amirhesab-prepare-license-")))

    def tearDown(self):
        prepared_dir = Path(tempfile.gettempdir()) / f"AmirHesabUpdate-{NEWER_VERSION}"
        shutil.rmtree(prepared_dir, ignore_errors=True)
        stop_patches(self.license_patches)
        restore_data_dir(self.previous_data_dir)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_prepare_builds_helper_with_pid_and_paths(self):
        prepared = updater.prepare_update(self.archive, NEWER_VERSION, app_pid=4321,
                                          install_dir=self.tmp / "install")
        self.assertTrue(Path(prepared["helper"]).is_file())
        text = Path(prepared["helper"]).read_text(encoding="utf-8-sig")
        self.assertIn("$AppPid", text)
        self.assertIn("-Silent", text)
        self.assertIn("Start-Process", text)
        self.assertEqual(prepared["app_pid"], 4321)
        self.assertEqual(prepared["exe"], self.tmp / "install" / "AmirHesab.exe")
        self.assertTrue((Path(prepared["setup_dir"]) / "install.ps1").is_file())

    def test_helper_launch_requires_windows(self):
        prepared = updater.prepare_update(self.archive, NEWER_VERSION, install_dir=self.tmp)
        if sys.platform != "win32":
            with self.assertRaises(updater.UpdateError):
                updater.launch_helper(prepared)


class InstallerTest(unittest.TestCase):
    def test_silent_installer_has_no_blocking_prompt(self):
        path = Path(__file__).resolve().parents[1] / "installer" / "install.ps1"
        text = path.read_text(encoding="utf-8-sig")
        self.assertIn("param([switch]$Silent", text)
        self.assertIn("-Silent", text)
        # در مسیر بی‌صدا (به‌روزرسانی از داخل برنامه) هیچ پرسشی نباید باشد:
        # پرسش‌های لایسنس و «باز کردن برنامه» فقط در شاخهٔ غیر بی‌صدا هستند.
        silent_at = text.index("if ($Silent) {")
        license_else = text.index("} else {", silent_at)
        self.assertNotIn("Read-Host", text[silent_at:license_else])
        self.assertLess(license_else, text.index("Read-Host '   License key"))
        self.assertIn("if (-not $Silent) { Read-Host", text)
        self.assertTrue(text.rstrip().endswith("exit 0"))


if __name__ == "__main__":
    unittest.main()
