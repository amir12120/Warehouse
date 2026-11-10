"""آزمون کاربران، نقش‌ها، تغییر اجباری رمز اولین ورود و قفل یک‌نسخه."""

from __future__ import annotations

import shutil
import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path

from amirhesab.core import db as db_module
from amirhesab.core import security, single_instance
from amirhesab.core.services import Store, StoreError


class DefaultAdminTest(unittest.TestCase):
    """اولین اجرا: admin/1111 و تغییر اجباری در ورود اول."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-default-admin-"))
        self.store = Store(self.tmp / "test.db", auto_backup=False)

    def tearDown(self):
        try:
            self.store.close()
        except Exception:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_fresh_database_gets_default_owner(self):
        owner = self.store.owner()
        self.assertIsNotNone(owner)
        self.assertEqual(owner["username"], "admin")
        self.assertEqual(owner["role"], "owner")
        self.assertEqual(int(owner["must_change"]), 1)
        self.assertIsNotNone(self.store.authenticate("admin", "1111"))
        self.assertIsNone(self.store.authenticate("admin", "0000"))
        self.assertIn("users", self.store.db._table_names())

    def test_first_login_change_clears_the_flag(self):
        owner = self.store.owner()
        updated = self.store.complete_account_setup(
            int(owner["id"]), "amir", "رمز-تازه-۹۹")
        self.assertEqual(updated["username"], "amir")
        self.assertEqual(int(updated["must_change"]), 0)
        self.assertIsNotNone(self.store.authenticate("amir", "رمز-تازه-۹۹"))
        self.assertIsNone(self.store.authenticate("admin", "1111"))
        self.assertIsNone(self.store.authenticate("amir", "1111"))

    def test_default_account_is_created_only_once(self):
        self.assertIsNone(self.store.ensure_default_admin())
        self.assertEqual(len(self.store.users()), 1)

    def test_username_change_must_stay_unique(self):
        self.store.add_user("فروشنده", "5678")
        owner = self.store.owner()
        with self.assertRaises(StoreError):
            self.store.complete_account_setup(int(owner["id"]), "فروشنده", "1234")

    def test_staying_on_the_default_credentials_is_rejected(self):
        owner = self.store.owner()
        with self.assertRaises(StoreError):
            self.store.complete_account_setup(int(owner["id"]), "admin", "1111")
        # عوض کردن فقط یکی از دو مورد کافی است
        updated = self.store.complete_account_setup(int(owner["id"]), "admin", "2222")
        self.assertEqual(int(updated["must_change"]), 0)

    def test_update_user_can_clear_the_change_flag(self):
        owner = self.store.owner()
        self.store.update_user(int(owner["id"]), must_change=False)
        self.assertEqual(int(self.store.owner()["must_change"]), 0)

    def test_short_password_is_rejected(self):
        owner = self.store.owner()
        with self.assertRaises(StoreError):
            self.store.complete_account_setup(int(owner["id"]), "amir", "12")

    def test_schema_version_is_current(self):
        self.assertGreaterEqual(db_module.SCHEMA_VERSION, 10)
        self.assertEqual(self.store.db.schema_version, db_module.SCHEMA_VERSION)


class UserAccountTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-users-"))
        self.store = Store(self.tmp / "test.db", auto_backup=False)
        # این آزمون‌ها از فهرست خالی کاربران شروع می‌کنند.
        self.store.db.execute("DELETE FROM users")

    def tearDown(self):
        try:
            self.store.close()
        except Exception:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_first_run_creates_the_owner(self):
        owner = self.store.create_owner("admin", "1234", name="مدیر اصلی")
        self.assertEqual(owner["role"], "owner")
        self.assertTrue(self.store.has_users())
        self.assertIsNotNone(self.store.authenticate("admin", "1234"))
        self.assertIsNone(self.store.authenticate("admin", "0000"))
        self.assertIsNone(self.store.authenticate("کسی", "1234"))

    def test_only_one_owner_can_be_created(self):
        self.store.create_owner("admin", "1234")
        with self.assertRaises(StoreError):
            self.store.create_owner("admin2", "4321")

    def test_usernames_are_case_insensitive_and_unique(self):
        self.store.create_owner("Admin", "1234")
        self.assertIsNotNone(self.store.authenticate("admin", "1234"))
        self.assertIsNotNone(self.store.authenticate("ADMIN", "1234"))
        with self.assertRaises(StoreError):
            self.store.add_user("admin", "5678")

    def test_admins_and_users_get_no_owner_permissions(self):
        owner = self.store.create_owner("admin", "1234")
        admin = self.store.add_user("فروشنده", "5678", role="admin")
        user = self.store.add_user("صندوق‌دار", "8765", role="user")
        self.assertTrue(security.can_manage_users(owner))
        self.assertTrue(security.can_access_settings(owner))
        for account in (admin, user):
            self.assertFalse(security.can_manage_users(account))
            self.assertFalse(security.can_access_settings(account))
            self.assertEqual(account["role_label"],
                             security.role_label(account["role"]))

    def test_role_owner_is_not_allowed_through_add_user(self):
        self.store.create_owner("admin", "1234")
        with self.assertRaises(StoreError):
            self.store.add_user("دیگری", "1234", role="owner")

    def test_password_rules_and_change(self):
        self.store.create_owner("admin", "1234")
        self.store.add_user("حسابدار", "1234")
        user = self.store.user_by_username("حسابدار")
        with self.assertRaises(StoreError):
            self.store.add_user("کوتاه", "12")
        self.store.set_user_password(int(user["id"]), "تازه-۹۹")
        self.assertIsNotNone(self.store.authenticate("حسابدار", "تازه-۹۹"))
        self.assertIsNone(self.store.authenticate("حسابدار", "1234"))

    def test_inactive_user_cannot_log_in(self):
        self.store.create_owner("admin", "1234")
        rider = self.store.add_user("راننده", "1234")
        self.store.update_user(int(rider["id"]), active=False)
        self.assertIsNone(self.store.authenticate("راننده", "1234"))
        self.store.update_user(int(rider["id"]), active=True)
        self.assertIsNotNone(self.store.authenticate("راننده", "1234"))

    def test_owner_cannot_be_demoted_or_disabled(self):
        owner = self.store.create_owner("admin", "1234")
        with self.assertRaises(StoreError):
            self.store.update_user(int(owner["id"]), role="admin")
        with self.assertRaises(StoreError):
            self.store.update_user(int(owner["id"]), active=False)
        with self.assertRaises(StoreError):
            self.store.delete_user(int(owner["id"]))

    def test_update_name_and_username(self):
        self.store.create_owner("admin", "1234")
        worker = self.store.add_user("کارگر", "1234", name="کارگر قدیمی")
        self.store.update_user(int(worker["id"]), username="انباردار",
                               name="انباردار")
        updated = self.store.user(int(worker["id"]))
        self.assertEqual(updated["username"], "انباردار")
        self.assertEqual(updated["name"], "انباردار")
        self.assertIsNotNone(self.store.authenticate("انباردار", "1234"))

    def test_public_user_has_no_password_fields(self):
        self.store.create_owner("admin", "1234")
        for account in self.store.users():
            self.assertNotIn("hash", account)
            self.assertNotIn("salt", account)

    def test_last_login_is_recorded(self):
        owner = self.store.create_owner("admin", "1234")
        self.store.authenticate("admin", "1234")
        self.assertTrue(self.store.user(int(owner["id"]))["last_login"])


class LegacyPinMigrationTest(unittest.TestCase):
    """مهاجرت از نسخهٔ ۹: حساب پیش‌فرض admin/1111 با تغییر اجباری."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-users-migrate-"))
        self.path = self.tmp / "test.db"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_old_pin_does_not_block_the_default_login(self):
        store = Store(self.path, auto_backup=False)
        store.set_pin("9876")
        store.close()

        con = sqlite3.connect(str(self.path))
        con.execute("DROP TABLE users")
        con.execute("UPDATE meta SET value='9' WHERE key='schema_version'")
        con.commit()
        con.close()

        store = Store(self.path, auto_backup=False)
        try:
            self.assertTrue(store.has_users())
            owner = store.owner()
            self.assertEqual(owner["username"], "admin")
            self.assertEqual(owner["role"], "owner")
            self.assertEqual(int(owner["must_change"]), 1)
            self.assertIsNotNone(store.authenticate("admin", "1111"))
            self.assertIsNone(store.authenticate("admin", "9876"))
        finally:
            store.close()

    def test_migration_without_pin_gets_default_admin(self):
        store = Store(self.path, auto_backup=False)
        store.close()
        con = sqlite3.connect(str(self.path))
        con.execute("DROP TABLE users")
        con.execute("UPDATE meta SET value='9' WHERE key='schema_version'")
        con.commit()
        con.close()

        store = Store(self.path, auto_backup=False)
        try:
            self.assertIsNotNone(store.authenticate("admin", "1111"))
            self.assertEqual(int(store.owner()["must_change"]), 1)
        finally:
            store.close()


class SingleInstanceTest(unittest.TestCase):
    def test_second_instance_is_refused_until_release(self):
        name = "AmirHesab-Test-" + uuid.uuid4().hex[:10]
        first = single_instance.acquire(name)
        self.assertTrue(first)
        try:
            self.assertIsNone(single_instance.acquire(name))
        finally:
            single_instance.release(first)
        again = single_instance.acquire(name)
        self.assertTrue(again)
        single_instance.release(again)

    def test_message_is_in_persian(self):
        text = single_instance.already_running_message("امیرحساب")
        self.assertIn("باز است", text)

    def test_posix_lock_refuses_second_acquire_in_same_process(self):
        """CI لینوکس همین فرایند را دو بار acquire می‌کند؛ قفل نباید آزاد شود."""
        name = "AmirHesab-Posix-" + uuid.uuid4().hex[:10]
        first = single_instance._acquire_posix(name)
        self.assertTrue(first)
        try:
            self.assertIsNone(single_instance._acquire_posix(name))
        finally:
            single_instance.release(first)


if __name__ == "__main__":
    unittest.main()
