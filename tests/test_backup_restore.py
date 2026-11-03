"""آزمون‌های پشتیبان‌گیری کامل و بازیابی رمز ورود.

هدف: اطمینان از این‌که یک فایل پشتیبان، «همه چیز» را با خود می‌برد — کالا،
فاکتور، طرف حساب، صندوق، تنظیمات فروشگاه و حتی رمز ورود — و وقتی همان فایل
روی یک نصب تازه (ویندوز جدید) بازگردانده می‌شود، برنامه بدون هیچ کاری با همان
اطلاعات و همان رمز بالا می‌آید.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from amirhesab.core import security  # noqa: E402
from amirhesab.core.db import SCHEMA_VERSION, inspect_db  # noqa: E402
from amirhesab.core.services import Store  # noqa: E402


class BackupRestoreRoundTrip(unittest.TestCase):
    """یک نسخهٔ پشتیبان باید همهٔ اطلاعات و تنظیمات را کامل برگرداند."""

    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="amirhesab-backup-"))
        self.old_dir = self.base / "old"
        self.old_dir.mkdir()
        self.store = Store(self.old_dir / "amirhesab.db", auto_backup=False)

    def tearDown(self):
        try:
            self.store.close()
        except Exception:
            pass
        shutil.rmtree(self.base, ignore_errors=True)

    def _fill(self):
        store = self.store
        store.set_setting("shop_name", "فروشگاه امیر")
        store.set_setting("shop_phone", "09120000000")
        store.set_setting("shop_address", "تهران، بازار موبایل")
        store.set_setting("fa_digits", "1")
        store.set_pin("9876")
        store.save_party("مشتری نمونه")
        store.add_purchase([{"name": "کلگی 25 وات", "qty": 10, "unit_price": 50000}],
                           1405, 8, 1, party="تأمین‌کننده")
        pid = int(store.find_product("کلگی 25 وات")["id"])
        store.add_sale([{"product_id": pid, "qty": 2, "unit_price": 80000}],
                       1405, 8, 2, party="مشتری نمونه", paid=100000)
        store.set_cash_opening(150000, "موجودی اولیه")
        return store

    def test_backup_holds_data_settings_and_pin(self):
        self._fill()
        target = self.base / "AmirHesab-backup-1405-08-09-23-59.db"
        self.store.backup_to(target)
        report = inspect_db(target)
        self.assertTrue(report["readable"])
        self.assertEqual(report["integrity"], "ok")
        self.assertEqual(report["schema_version"], SCHEMA_VERSION)
        self.assertTrue(report["meta"].get(security.KEY_HASH), "رمز ورود در پشتیبان نیست")
        self.assertEqual(report["meta"].get("shop_name"), "فروشگاه امیر")
        self.assertEqual(report["counts"]["products"], 1)
        self.assertEqual(report["counts"]["invoices"], 2)

    def test_restore_on_fresh_install_brings_everything_back(self):
        self._fill()
        backup = self.base / "backup.db"
        self.store.backup_to(backup)
        expected_no = self.store.peek_invoice_no("sale", 1405)
        self.store.close()

        # نصب تازه: یک دیتابیس خالی تازه ساخته می‌شود، بعد فایل پشتیبان می‌نشیند
        fresh_dir = self.base / "fresh"
        fresh_dir.mkdir()
        fresh = Store(fresh_dir / "amirhesab.db", auto_backup=False)
        self.assertFalse(fresh.has_pin())
        self.assertEqual(fresh.db.value("SELECT COUNT(*) FROM invoices"), 0)
        fresh.backup_to(self.base / "قبل-از-بازگردانی.db")
        fresh.restore_from(backup)
        fresh.close()

        # باز شدن دوبارهٔ برنامه روی همان مسیر (مثل اجرای بعدی برنامه)
        reopened = Store(fresh_dir / "amirhesab.db", auto_backup=False)
        try:
            self.assertTrue(reopened.has_pin(), "رمز ورود از پشتیبان برنگشت")
            self.assertTrue(reopened.verify_pin("9876"))
            self.assertFalse(reopened.verify_pin("1234"))
            self.assertEqual(reopened.setting("shop_name"), "فروشگاه امیر")
            self.assertEqual(reopened.setting("shop_phone"), "09120000000")
            self.assertEqual(reopened.setting("shop_address"), "تهران، بازار موبایل")
            self.assertEqual(reopened.setting("fa_digits"), "1")
            self.assertEqual(reopened.db.value("SELECT COUNT(*) FROM products"), 1)
            self.assertEqual(reopened.db.value("SELECT COUNT(*) FROM invoices"), 2)
            self.assertEqual(reopened.peek_invoice_no("sale", 1405), expected_no,
                             "شمارهٔ سند بعدی باید بعد از بازگردانی ادامه پیدا کند")
            customer = reopened.party_by_name("مشتری نمونه")
            self.assertIsNotNone(customer)
            self.assertEqual(reopened.cash_opening(), 150000)
        finally:
            reopened.close()

    def test_backup_can_be_restored_on_top_of_other_data(self):
        self._fill()
        backup = self.base / "backup.db"
        self.store.backup_to(backup)
        self.store.close()

        other = Store(self.base / "other.db", auto_backup=False)
        other.save_product("کالای دیگر")
        other.set_setting("shop_name", "فروشگاه دیگر")
        other.restore_from(backup)
        other.close()

        reopened = Store(self.base / "other.db", auto_backup=False)
        try:
            self.assertEqual(reopened.setting("shop_name"), "فروشگاه امیر")
            self.assertIsNone(reopened.find_product("کالای دیگر"))
            self.assertTrue(reopened.verify_pin("9876"))
        finally:
            reopened.close()

    def test_backup_file_is_a_single_self_contained_file(self):
        """هیچ فایل کنارِ پشتیبان لازم نیست (بدون -wal و -shm)."""
        self._fill()
        target = self.base / "backup.db"
        self.store.backup_to(target)
        self.assertFalse(Path(str(target) + "-wal").exists())
        self.assertFalse(Path(str(target) + "-shm").exists())
        # فایل به تنهایی و بدون برنامه هم قابل خواندن است
        self.assertEqual(inspect_db(target)["integrity"], "ok")

    def test_corrupt_file_is_not_accepted(self):
        broken = self.base / "broken.db"
        broken.write_bytes(b"this is not a database")
        report = inspect_db(broken)
        self.assertFalse(report["readable"])


class PinRecoveryCommand(unittest.TestCase):
    """فرمان خط فرمان بازیابی رمز: رمز فراموش‌شده به یک رمز تازه تغییر می‌کند."""

    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="amirhesab-pin-"))
        self.data_dir = self.base / "data"
        self.data_dir.mkdir()
        self.store = Store(self.data_dir / "amirhesab.db", auto_backup=False)
        self.store.set_setting("shop_name", "فروشگاه امیر")
        self.store.set_pin("9876")
        self.store.add_purchase([{"name": "کلگی 25 وات", "qty": 3, "unit_price": 1000}],
                                1405, 8, 1, party="تأمین‌کننده")
        self.store.close()

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def _run(self, *args):
        out_file = self.base / "out.txt"
        if out_file.exists():
            out_file.unlink()
        env = dict(os.environ)
        env["AMIRHESAB_DATA_DIR"] = str(self.data_dir)
        env["AMIRHESAB_OUTPUT_FILE"] = str(out_file)
        proc = subprocess.run([sys.executable, str(ROOT / "main.py"), *args],
                              cwd=str(ROOT), env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=180)
        output = (out_file.read_text(encoding="utf-8") if out_file.exists() else "")
        return proc.returncode, output + (proc.stdout or "")

    def test_set_pin_changes_the_forgotten_pin(self):
        code, output = self._run("--set-pin", "0000")
        self.assertEqual(code, 0, output)
        self.assertIn("0000", output)
        store = Store(self.data_dir / "amirhesab.db", auto_backup=False)
        try:
            self.assertTrue(store.verify_pin("0000"), "رمز به 0000 تغییر نکرد")
            self.assertFalse(store.verify_pin("9876"))
            # اطلاعات فروشگاه دست‌نخورده می‌ماند
            self.assertEqual(store.setting("shop_name"), "فروشگاه امیر")
            self.assertEqual(store.db.value("SELECT COUNT(*) FROM products"), 1)
        finally:
            store.close()

    def test_set_pin_accepts_the_equals_form(self):
        code, output = self._run("--set-pin=1234")
        self.assertEqual(code, 0, output)
        store = Store(self.data_dir / "amirhesab.db", auto_backup=False)
        try:
            self.assertTrue(store.verify_pin("1234"))
        finally:
            store.close()

    def test_set_pin_rejects_a_short_pin(self):
        code, output = self._run("--set-pin", "12")
        self.assertEqual(code, 2, output)
        store = Store(self.data_dir / "amirhesab.db", auto_backup=False)
        try:
            self.assertTrue(store.verify_pin("9876"), "رمز قبلی نباید عوض شود")
        finally:
            store.close()

    def test_reset_pin_still_removes_the_pin(self):
        code, output = self._run("--reset-pin")
        self.assertEqual(code, 0, output)
        store = Store(self.data_dir / "amirhesab.db", auto_backup=False)
        try:
            self.assertFalse(store.has_pin())
            self.assertEqual(store.setting("shop_name"), "فروشگاه امیر")
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
