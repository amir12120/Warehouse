"""تست‌های «به‌روزرسانی بی‌خطر» برنامه.

هدف اصلی: اگر ساختار اطلاعات در نسخه‌های بعدی تغییر کند، اطلاعات قبلی کاربر
هیچ‌وقت از دست نرود. برای همین، ساختار نسخهٔ ۱ به‌صورت «یخ‌زده» همین‌جا نگه داشته
شده و یک دیتابیس واقعی نسخهٔ ۱ ساخته و بعد با برنامهٔ جدید باز می‌شود.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab import VERSION  # noqa: E402
from amirhesab.core import db as db_module  # noqa: E402
from amirhesab.core.services import Store  # noqa: E402

# ---------------------------------------------------------------------------
# ساختار دقیق نسخهٔ ۱ (همان چیزی که در نسخهٔ ۱.۰.۰ منتشر شد) — یخ‌زده
# ---------------------------------------------------------------------------
SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS products (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL,
    norm          TEXT    NOT NULL UNIQUE,
    brand         TEXT    NOT NULL DEFAULT '',
    category      TEXT    NOT NULL DEFAULT '',
    unit          TEXT    NOT NULL DEFAULT 'عدد',
    note          TEXT    NOT NULL DEFAULT '',
    stock         INTEGER NOT NULL DEFAULT 0,
    avg_cost      INTEGER NOT NULL DEFAULT 0,
    last_buy_price  INTEGER NOT NULL DEFAULT 0,
    last_sale_price INTEGER NOT NULL DEFAULT 0,
    archived      INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_products_archived ON products(archived);

CREATE TABLE IF NOT EXISTS invoices (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT    NOT NULL CHECK (kind IN ('buy','sell')),
    gdate       TEXT    NOT NULL,
    jdate       TEXT    NOT NULL,
    jyear       INTEGER NOT NULL,
    jmonth      INTEGER NOT NULL,
    party       TEXT    NOT NULL DEFAULT '',
    invoice_no  TEXT    NOT NULL DEFAULT '',
    note        TEXT    NOT NULL DEFAULT '',
    total       INTEGER NOT NULL DEFAULT 0,
    total_cost  INTEGER NOT NULL DEFAULT 0,
    profit      INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_invoices_ym ON invoices(kind, jyear, jmonth);
CREATE INDEX IF NOT EXISTS idx_invoices_gdate ON invoices(gdate);

CREATE TABLE IF NOT EXISTS invoice_lines (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id  INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
    product_id  INTEGER NOT NULL REFERENCES products(id),
    qty         INTEGER NOT NULL,
    unit_price  INTEGER NOT NULL,
    unit_cost   INTEGER NOT NULL DEFAULT 0,
    total       INTEGER NOT NULL,
    profit      INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_lines_invoice ON invoice_lines(invoice_id);
CREATE INDEX IF NOT EXISTS idx_lines_product ON invoice_lines(product_id);

CREATE TABLE IF NOT EXISTS adjust (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id  INTEGER NOT NULL REFERENCES products(id),
    qty_delta   INTEGER NOT NULL,
    unit_cost   INTEGER NOT NULL DEFAULT 0,
    gdate       TEXT    NOT NULL,
    jdate       TEXT    NOT NULL,
    jyear       INTEGER NOT NULL,
    jmonth      INTEGER NOT NULL,
    note        TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS movements (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id  INTEGER NOT NULL REFERENCES products(id),
    kind        TEXT    NOT NULL CHECK (kind IN ('buy','sell','adjust')),
    qty_delta   INTEGER NOT NULL,
    unit_price  INTEGER NOT NULL DEFAULT 0,
    unit_cost   INTEGER NOT NULL DEFAULT 0,
    gdate       TEXT    NOT NULL,
    jdate       TEXT    NOT NULL,
    jyear       INTEGER NOT NULL,
    jmonth      INTEGER NOT NULL,
    invoice_id  INTEGER,
    adjust_id   INTEGER,
    note        TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_mov_product ON movements(product_id, id);
CREATE INDEX IF NOT EXISTS idx_mov_invoice ON movements(invoice_id);
"""

# ---------------------------------------------------------------------------
# ساختار دقیق نسخهٔ ۳ — یخ‌زده (همان چیزی که قبل از چندانباره منتشر شد)
# ---------------------------------------------------------------------------
SCHEMA_V3 = SCHEMA_V1.replace(
    "last_sale_price INTEGER NOT NULL DEFAULT 0,",
    "last_sale_price INTEGER NOT NULL DEFAULT 0,\n    sell_price      INTEGER NOT NULL DEFAULT 0,")
SCHEMA_V3 += """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS cash_entries (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT    NOT NULL CHECK (kind IN ('expense','service')),
    title       TEXT    NOT NULL,
    category    TEXT    NOT NULL DEFAULT '',
    amount      INTEGER NOT NULL DEFAULT 0,
    party       TEXT    NOT NULL DEFAULT '',
    invoice_no  TEXT    NOT NULL DEFAULT '',
    note        TEXT    NOT NULL DEFAULT '',
    gdate       TEXT    NOT NULL,
    jdate       TEXT    NOT NULL,
    jyear       INTEGER NOT NULL,
    jmonth      INTEGER NOT NULL,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);
"""


class MigrationTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-migrate-"))
        self.prev_env = os.environ.get("AMIRHESAB_DATA_DIR")
        os.environ["AMIRHESAB_DATA_DIR"] = str(self.tmp / "data")
        self.db_path = self.tmp / "amirhesab.db"

    def tearDown(self):
        if self.prev_env is None:
            os.environ.pop("AMIRHESAB_DATA_DIR", None)
        else:
            os.environ["AMIRHESAB_DATA_DIR"] = self.prev_env
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------ کمکی‌ها
    def make_v1_database(self, products=2, invoices=1) -> Path:
        """یک دیتابیس واقعی نسخهٔ ۱ با داده می‌سازد (مثل اطلاعات کاربر)."""
        con = sqlite3.connect(str(self.db_path))
        con.executescript(SCHEMA_V1)
        con.execute("INSERT INTO meta(key, value) VALUES('schema_version', '1')")
        con.execute("INSERT INTO meta(key, value) VALUES('shop_name', 'موبایل امیر')")
        for index in range(products):
            con.execute(
                "INSERT INTO products(name, norm, brand, category, stock, avg_cost,"
                " last_buy_price) VALUES(?, ?, 'اکس', 'کلگی', 10, 45000, 45000)",
                (f"کلگی 25 وات {index}", f"کلگی 25 وات {index}"))
        if invoices:
            con.execute(
                "INSERT INTO invoices(kind, gdate, jdate, jyear, jmonth, party, total)"
                " VALUES('buy','2026-10-14','1405/07/22',1405,7,'پخش تست',450000)")
            con.execute(
                "INSERT INTO invoice_lines(invoice_id, product_id, qty, unit_price,"
                " unit_cost, total) VALUES(1, 1, 10, 45000, 0, 450000)")
            con.execute(
                "INSERT INTO movements(product_id, kind, qty_delta, unit_price, gdate,"
                " jdate, jyear, jmonth, invoice_id)"
                " VALUES(1, 'buy', 10, 45000, '2026-10-14', '1405/07/22', 1405, 7, 1)")
        con.commit()
        con.close()
        return self.db_path


class RestoreOldBackupTest(MigrationTestBase):
    """پشتیبان قدیمی روی نصب تازه بازگردانده و سپس خودکار به‌روزرسانی می‌شود."""

    def test_v1_backup_restored_on_fresh_install_is_migrated(self):
        old = self.make_v1_database(products=2, invoices=1)
        backup = self.tmp / "AmirHesab-backup-old.db"
        shutil.copy2(old, backup)
        fresh_dir = self.tmp / "fresh"
        fresh_dir.mkdir()

        fresh = Store(fresh_dir / "amirhesab.db", auto_backup=False, auto_repair=False)
        self.assertEqual(fresh.db.read_schema_version(), db_module.SCHEMA_VERSION)
        fresh.restore_from(backup)
        fresh.close()

        reopened = Store(fresh_dir / "amirhesab.db", auto_backup=False, auto_repair=False)
        try:
            self.assertEqual(reopened.db.read_schema_version(), db_module.SCHEMA_VERSION)
            self.assertEqual(reopened.setting("shop_name"), "موبایل امیر")
            self.assertEqual(reopened.db.value("SELECT COUNT(*) FROM products"), 2)
            self.assertEqual(reopened.db.value("SELECT COUNT(*) FROM invoices"), 1)
        finally:
            reopened.close()


class TestFreshInstall(MigrationTestBase):
    def test_new_database_is_latest_version(self):
        store = Store(self.db_path, auto_backup=False)
        try:
            self.assertEqual(store.db.schema_version, db_module.SCHEMA_VERSION)
            self.assertEqual(store.db.applied_migrations, [])
            self.assertTrue(store.db.created_fresh)
            tables = store.db._table_names()
            self.assertIn("cash_entries", tables)
            self.assertEqual(store.db.value(
                "SELECT value FROM meta WHERE key='app_version'"), VERSION)
            self.assertEqual(store.db.value(
                "SELECT value FROM meta WHERE key='data_created_at'") is not None, True)
        finally:
            store.close()


class TestMigrationFromV1(MigrationTestBase):
    def test_v1_data_survives_migration(self):
        self.make_v1_database(products=2)
        before = db_module.inspect_db(self.db_path)
        self.assertEqual(before["schema_version"], 1)
        self.assertNotIn("cash_entries", before["tables"])

        store = Store(self.db_path, auto_backup=False)
        try:
            self.assertEqual(store.db.schema_version, db_module.SCHEMA_VERSION)
            self.assertTrue(store.db.applied_migrations)
            # داده‌های قبلی دست‌نخورده
            self.assertEqual(len(store.products()), 2)
            product = store.find_product("کلگی 25 وات 0")
            self.assertIsNotNone(product)
            self.assertEqual(int(product["stock"]), 10)
            self.assertEqual(int(product["avg_cost"]), 45000)
            invoices = store.list_invoices(kind="buy")
            self.assertEqual(len(invoices), 1)
            self.assertEqual(int(invoices[0]["total"]), 450000)
            self.assertEqual(len(store.invoice_lines(int(invoices[0]["id"]))), 1)
            self.assertEqual(store.db.value("SELECT COUNT(*) FROM movements"), 1)
            # تنظیم‌های قبلی هم مانده‌اند
            self.assertEqual(store.shop_name(), "موبایل امیر")
            # جدول تازه ساخته شده و کار می‌کند
            result = store.add_cash_entry("expense", "اجاره مغازه", 5000000, 1405, 7, 1)
            self.assertTrue(result["id"])
            month = store.month_totals(1405, 7)
            self.assertEqual(int(month["expense_total"]), 5000000)
            self.assertEqual(int(month["net_profit"]), -5000000)
            self.assertEqual(store.consistency_check(), [])
        finally:
            store.close()

        self.assertEqual(db_module.inspect_db(self.db_path)["schema_version"],
                         db_module.SCHEMA_VERSION)

    def test_backup_is_taken_before_migration(self):
        self.make_v1_database()
        store = Store(self.db_path, auto_backup=False)
        try:
            backup = store.db.migration_backup
            self.assertIsNotNone(backup)
            self.assertTrue(backup.exists())
            self.assertIn(f"before-v1to-v{db_module.SCHEMA_VERSION}", backup.name)
            # پشتیبان هنوز ساختار نسخهٔ ۱ است (یعنی واقعاً حالت قبل از تغییر)
            self.assertEqual(db_module.inspect_db(backup)["schema_version"], 1)
        finally:
            store.close()

    def test_second_open_does_not_migrate_again(self):
        self.make_v1_database()
        first = Store(self.db_path, auto_backup=False)
        first.close()
        backups_after_first = len(db_module.list_backups())
        second = Store(self.db_path, auto_backup=False)
        try:
            self.assertEqual(second.db.applied_migrations, [])
            self.assertIsNone(second.db.migration_backup)
            self.assertEqual(len(db_module.list_backups()), backups_after_first)
            self.assertEqual(len(second.products()), 2)
        finally:
            second.close()

    def test_store_without_version_meta_is_upgraded(self):
        """دیتابیس قدیمی بدون کلید نسخه (فرض نسخهٔ ۱)."""
        self.make_v1_database()
        con = sqlite3.connect(str(self.db_path))
        con.execute("DELETE FROM meta WHERE key='schema_version'")
        con.commit()
        con.close()
        store = Store(self.db_path, auto_backup=False)
        try:
            self.assertEqual(store.db.schema_version, db_module.SCHEMA_VERSION)
            self.assertEqual(len(store.products()), 2)
        finally:
            store.close()


class TestMigrationFromV3(MigrationTestBase):
    """۳ → ۴ : چند انباره + واحد شمارش + مغایرت‌گیری روی دادهٔ واقعی."""

    def make_v3_database(self, products=2) -> Path:
        """دیتابیس واقعی نسخهٔ ۳ با گردش انبار (بدون ستون‌های انبار)."""
        con = sqlite3.connect(str(self.db_path))
        con.executescript(SCHEMA_V3)
        con.execute("INSERT INTO meta(key, value) VALUES('schema_version', '3')")
        con.execute("INSERT INTO meta(key, value) VALUES('shop_name', 'موبایل امیر')")
        for index in range(products):
            con.execute(
                "INSERT INTO products(name, norm, brand, category, unit, stock, avg_cost,"
                " last_buy_price) VALUES(?, ?, 'اکس', 'کلگی', 'عدد', 10, 45000, 45000)",
                (f"کلگی 25 وات {index}", f"کلگی 25 وات {index}"))
        con.execute(
            "INSERT INTO invoices(kind, gdate, jdate, jyear, jmonth, party, total)"
            " VALUES('buy','2026-10-14','1405/07/22',1405,7,'پخش تست',450000)")
        con.execute(
            "INSERT INTO movements(product_id, kind, qty_delta, unit_price, gdate,"
            " jdate, jyear, jmonth, invoice_id)"
            " VALUES(1, 'buy', 10, 45000, '2026-10-14', '1405/07/22', 1405, 7, 1)")
        con.commit()
        con.close()
        return self.db_path

    def test_v3_data_survives_and_lands_in_default_warehouse(self):
        self.make_v3_database(products=2)
        before = db_module.inspect_db(self.db_path)
        self.assertEqual(before["schema_version"], 3)
        self.assertNotIn("warehouses", before["tables"])

        store = Store(self.db_path, auto_backup=False)
        try:
            self.assertEqual(store.db.schema_version, db_module.SCHEMA_VERSION)
            # داده‌های قبلی دست‌نخورده
            self.assertEqual(len(store.products()), 2)
            product = store.find_product("کلگی 25 وات 0")
            self.assertEqual(int(product["stock"]), 10)
            self.assertEqual(int(product["avg_cost"]), 45000)
            # انبار پیش‌فرض ساخته شده و همهٔ گردش‌ها به آن نسبت داده شده‌اند
            warehouses = store.warehouses(include_archived=True)
            self.assertEqual(len(warehouses), 1)
            default_wh = store.default_warehouse()
            self.assertEqual(int(default_wh["is_default"]), 1)
            self.assertEqual(store.stock_in_warehouse(int(product["id"]),
                                                      int(default_wh["id"]))["qty"], 10)
            # ستون warehouse_id روی گردش‌ها اضافه شده
            row = store.db.one("SELECT warehouse_id FROM movements WHERE id=1")
            self.assertEqual(int(row["warehouse_id"]), int(default_wh["id"]))
            # قابلیت‌های تازه بلافاصله کار می‌کنند
            second = store.save_warehouse("انبار فرعی")
            self.store_buy_in(store, int(product["id"]), second, 5, 50000)
            self.assertEqual(store.stock_in_warehouse(int(product["id"]), second)["qty"], 5)
            self.assertEqual(store.product(int(product["id"]))["stock"], 15)
            self.assertEqual(store.consistency_check(), [])
        finally:
            store.close()

    @staticmethod
    def store_buy_in(store, pid, wid, qty, price):
        """ثبت خرید در انبار دلخواه (برای تست مهاجرت)."""
        from amirhesab.core import jalali as _jalali
        gdate = _jalali.gregorian_str_of(1405, 7, 23)
        jdate = _jalali.format_j(1405, 7, 23)
        with store._tx():
            cur = store._x(
                "INSERT INTO invoices(kind, gdate, jdate, jyear, jmonth, party, invoice_no,"
                " note, total, warehouse_id) VALUES('buy', ?, ?, ?, ?, '', '', '', ?, ?)",
                (gdate, jdate, 1405, 7, qty * price, wid))
            invoice_id = int(cur.lastrowid)
            store._x(
                "INSERT INTO movements(product_id, kind, qty_delta, unit_price, unit_cost,"
                " gdate, jdate, jyear, jmonth, invoice_id, note, warehouse_id)"
                " VALUES(?, 'buy', ?, ?, 0, ?, ?, ?, ?, ?, '', ?)",
                (pid, qty, price, gdate, jdate, 1405, 7, invoice_id, wid))
            store._recalc_with(pid)

    def test_v3_products_without_movements_get_a_stock_row(self):
        self.make_v3_database(products=2)
        # کالای دوم گردشی ندارد؛ باید بعد از مهاجرت سطر خالی در انبار پیش‌فرض بگیرد
        con = sqlite3.connect(str(self.db_path))
        con.execute("DELETE FROM movements WHERE product_id=2")
        con.execute("UPDATE products SET stock=0, avg_cost=0 WHERE id=2")
        con.commit()
        con.close()
        store = Store(self.db_path, auto_backup=False)
        try:
            wid = store.default_warehouse_id()
            self.assertEqual(store.stock_in_warehouse(2, wid)["qty"], 0)
            self.assertEqual(store.consistency_check(), [])
        finally:
            store.close()

    def test_migration_is_idempotent_and_additive(self):
        self.make_v3_database()
        first = Store(self.db_path, auto_backup=False)
        first.close()
        second = Store(self.db_path, auto_backup=False)
        try:
            self.assertEqual(second.db.applied_migrations, [])
            self.assertEqual(len(second.warehouses(include_archived=True)), 1)
        finally:
            second.close()


class TestMigrationFromV4(MigrationTestBase):
    """۴ → ۵ : فقط جدول انتقال بین انبارها اضافه می‌شود (بدون تغییر داده)."""

    def make_v4_database(self) -> Path:
        """دیتابیس نسخهٔ ۵ می‌سازیم و با برداشتن جدول تازه، آن را به حالت ۴ برمی‌گردانیم."""
        store = Store(self.db_path, auto_backup=False)
        try:
            pid = store.save_product("کلگی 25 وات")
            store.add_purchase([{"product_id": pid, "qty": 10, "unit_price": 45000}],
                               1405, 7, 22, party="پخش تست")
            store.add_sale([{"product_id": pid, "qty": 2, "unit_price": 60000}],
                           1405, 7, 23, party="مشتری تست")
        finally:
            store.close()
        con = sqlite3.connect(str(self.db_path))
        con.execute("DROP TABLE stock_transfers")
        con.execute("UPDATE meta SET value='4' WHERE key='schema_version'")
        con.execute("UPDATE meta SET value='1.2.3' WHERE key='app_version'")
        con.commit()
        con.close()
        return self.db_path

    def test_v4_data_survives_and_transfer_table_is_added(self):
        self.make_v4_database()
        before = db_module.inspect_db(self.db_path)
        self.assertEqual(before["schema_version"], 4)
        self.assertNotIn("stock_transfers", before["tables"])
        self.assertEqual(before["counts"]["products"], 1)
        self.assertEqual(before["counts"]["invoices"], 2)

        store = Store(self.db_path, auto_backup=False)
        try:
            self.assertEqual(store.db.schema_version, db_module.SCHEMA_VERSION)
            self.assertIn("stock_transfers", store.db._table_names())
            self.assertEqual(len(store.products()), 1)
            self.assertEqual(len(store.list_invoices()), 2)
            self.assertEqual(int(store.product(1)["stock"]), 8)
            self.assertEqual(store.consistency_check(), [])
            # جدول تازه بلافاصله کار می‌کند
            second = store.save_warehouse("انبار فرعی")
            result = store.transfer_stock(1, store.default_warehouse_id(), second, 3)
            self.assertEqual(int(result["qty"]), 3)
            self.assertEqual(store.stock_in_warehouse(1, second)["qty"], 3)
            self.assertEqual(store.consistency_check(), [])
        finally:
            store.close()

        backup = next((b for b in db_module.list_backups()
                       if f"before-v4to-v{db_module.SCHEMA_VERSION}" in b.name), None)
        self.assertIsNotNone(backup)
        self.assertEqual(db_module.inspect_db(backup)["schema_version"], 4)

    def test_second_open_does_not_migrate_v4_again(self):
        self.make_v4_database()
        first = Store(self.db_path, auto_backup=False)
        first.close()
        second = Store(self.db_path, auto_backup=False)
        try:
            self.assertEqual(second.db.applied_migrations, [])
            self.assertEqual(second.db.schema_version, db_module.SCHEMA_VERSION)
        finally:
            second.close()


class TestMigrationFromV5(MigrationTestBase):
    """۵ → ۶ : طرف حساب‌ها، پرداخت‌ها و صندوق بدون از دست رفتن داده."""

    def make_v5_database(self) -> Path:
        store = Store(self.db_path, auto_backup=False)
        try:
            store.add_purchase(
                [{"name": "کالای قدیمی", "qty": 10, "unit_price": 1000}],
                1405, 4, 5, party="تأمین‌کنندهٔ قدیمی")
            pid = int(store.find_product("کالای قدیمی")["id"])
            store.add_sale([{"product_id": pid, "qty": 2, "unit_price": 1500}],
                           1405, 4, 20, party="مشتری قدیمی")
            store.add_cash_entry("service", "خدمت قدیمی", 5000, 1405, 4, 21)
        finally:
            store.close()
        con = sqlite3.connect(str(self.db_path))
        con.execute("DROP TABLE parties")
        con.execute("DROP TABLE payments")
        for table, column in (("invoices", "paid"), ("invoices", "party_norm"),
                              ("cash_entries", "cash_effect")):
            con.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
        con.execute("UPDATE meta SET value='5' WHERE key='schema_version'")
        con.execute("UPDATE meta SET value='1.3.1' WHERE key='app_version'")
        con.commit()
        con.close()
        return self.db_path

    def test_v5_upgrade_creates_ledgers_and_keeps_cash_neutral(self):
        self.make_v5_database()
        before = db_module.inspect_db(self.db_path)
        self.assertEqual(before["schema_version"], 5)
        self.assertNotIn("parties", before["tables"])
        self.assertNotIn("payments", before["tables"])
        self.assertEqual(before["counts"]["products"], 1)
        self.assertEqual(before["counts"]["invoices"], 2)

        store = Store(self.db_path, auto_backup=False)
        try:
            self.assertEqual(store.db.schema_version, db_module.SCHEMA_VERSION)
            self.assertIn("parties", store.db._table_names())
            self.assertIn("payments", store.db._table_names())
            # هیچ داده‌ای پاک نشده است
            self.assertEqual(len(store.products()), 1)
            self.assertEqual(len(store.list_invoices()), 2)
            self.assertEqual(len(store.list_cash_entries()), 1)
            # طرف حساب‌ها از نام‌های قبلی ساخته شده‌اند
            supplier = store.party_by_name("تأمین‌کنندهٔ قدیمی")
            customer = store.party_by_name("مشتری قدیمی")
            self.assertIsNotNone(supplier)
            self.assertIsNotNone(customer)
            self.assertEqual(supplier["kind"], "supplier")
            self.assertEqual(customer["kind"], "customer")
            # فاکتورهای قبلی تسویه‌شده‌اند و مانده صفر دارند
            self.assertEqual(store.party_balance("تأمین‌کنندهٔ قدیمی"), 0)
            self.assertEqual(store.party_balance("مشتری قدیمی"), 0)
            self.assertEqual(store.cash_balance(), 0)
            # اثر گردش‌های قدیمی روی صندوق صفر شده است
            self.assertEqual(
                int(store.db.value("SELECT COALESCE(SUM(cash_effect),0) FROM payments",
                                   (), 0)), 0)
            self.assertEqual(
                int(store.db.value("SELECT COALESCE(SUM(cash_effect),0) "
                                   "FROM cash_entries", (), 0)), 0)
            self.assertEqual(store.consistency_check(), [])
        finally:
            store.close()

        backup = next((b for b in db_module.list_backups()
                       if f"before-v5to-v{db_module.SCHEMA_VERSION}" in b.name), None)
        self.assertIsNotNone(backup)
        self.assertEqual(db_module.inspect_db(backup)["schema_version"], 5)


class TestMigrationFromV6(MigrationTestBase):
    """۶ → ۷ : تخفیف/هزینهٔ ارسال فاکتور و «مبلغ دریافتی» خدمت."""

    def make_v6_database(self) -> Path:
        """دیتابیس تازه را به حالت ۶ می‌برد (ستون‌های تازه را برمی‌دارد)."""
        store = Store(self.db_path, auto_backup=False)
        try:
            pid = int(store.save_product("کالای نسخهٔ شش"))
            store.add_purchase([{"product_id": pid, "qty": 5, "unit_price": 1000}],
                               1405, 5, 1, party="تأمین‌کنندهٔ قدیمی")
            store.add_sale([{"product_id": pid, "qty": 2, "unit_price": 1500}],
                           1405, 5, 2, party="مشتری قدیمی")
            store.add_cash_entry("service", "خدمت قدیمی", 5000, 1405, 5, 3,
                                 party="مشتری قدیمی")
        finally:
            store.close()
        con = sqlite3.connect(str(self.db_path))
        for table, column in (("invoices", "discount"), ("invoices", "shipping"),
                              ("cash_entries", "cash_amount"),
                              ("cash_entries", "party_norm")):
            con.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
        con.execute("UPDATE meta SET value='6' WHERE key='schema_version'")
        con.execute("UPDATE meta SET value='1.6.0' WHERE key='app_version'")
        con.commit()
        con.close()
        return self.db_path

    def test_v6_upgrade_adds_new_columns_without_changing_money(self):
        self.make_v6_database()
        before = db_module.inspect_db(self.db_path)
        self.assertEqual(before["schema_version"], 6)

        store = Store(self.db_path, auto_backup=False)
        try:
            self.assertEqual(store.db.schema_version, db_module.SCHEMA_VERSION)
            # هیچ داده‌ای پاک نشده و جمع فاکتورهای قبلی عوض نشده است
            self.assertEqual(len(store.products()), 1)
            invoice = store.list_invoices(kind="sell")[0]
            self.assertEqual(int(invoice["total"]), 3000)
            self.assertEqual(int(invoice["discount"]), 0)
            self.assertEqual(int(invoice["shipping"]), 0)
            # خدمت قدیمی کاملاً نقدی فرض می‌شود؛ نه بدهی تازه، نه پول ناگهانی
            entry = store.list_cash_entries()[0]
            self.assertEqual(int(entry["amount"]), 5000)
            self.assertEqual(int(entry["cash_amount"]), 5000)
            self.assertEqual(entry["party_norm"], db_module.normalize_key("مشتری قدیمی"))
            self.assertEqual(store.party_balance("مشتری قدیمی"), 0)
            self.assertEqual(store.consistency_check(), [])
            # بعد از مهاجرت، خدمتِ نیمه‌نقدی درست کار می‌کند
            store.add_cash_entry("service", "تعمیر تازه", 100000, 1405, 6, 1,
                                 party="مشتری قدیمی", received=40000)
            self.assertEqual(store.party_balance("مشتری قدیمی"), 60000)
        finally:
            store.close()


class TestMigrationSafety(MigrationTestBase):
    def test_failed_migration_rolls_back_everything(self):
        """اگر مهاجرت خطا بدهد، نه ساختار و نه داده تغییر نمی‌کند."""
        self.make_v1_database()

        def broken(conn):
            conn.execute("CREATE TABLE IF NOT EXISTS broken_table (id INTEGER)")
            conn.execute("INSERT INTO broken_table(id) VALUES(1)")
            raise RuntimeError("شبیه‌سازی خطای نیمه‌کاره")

        original = dict(db_module.MIGRATIONS)
        db_module.MIGRATIONS[1] = ("مهاجرت خراب برای تست", broken)
        try:
            with self.assertRaises(db_module.MigrationError) as ctx:
                db_module.Database(self.db_path)
            self.assertEqual(ctx.exception.from_version, 1)
            self.assertEqual(ctx.exception.backup is not None, True)
        finally:
            db_module.MIGRATIONS.clear()
            db_module.MIGRATIONS.update(original)

        info = db_module.inspect_db(self.db_path)
        self.assertEqual(info["schema_version"], 1)          # نسخه عوض نشده
        self.assertNotIn("broken_table", info["tables"])     # ساختار نیمه‌کاره نساخته
        self.assertNotIn("cash_entries", info["tables"])
        self.assertEqual(info["counts"]["products"], 2)      # داده سالم
        self.assertEqual(info["integrity"], "ok")

        # و بعد از رفع مشکل، برنامه بدون هیچ مشکلی به‌روزرسانی می‌شود
        store = Store(self.db_path, auto_backup=False)
        try:
            self.assertEqual(store.db.schema_version, db_module.SCHEMA_VERSION)
            self.assertEqual(len(store.products()), 2)
        finally:
            store.close()

    def test_data_too_new_is_refused(self):
        span = Store(self.db_path, auto_backup=False)
        span.close()
        con = sqlite3.connect(str(self.db_path))
        con.execute("UPDATE meta SET value=? WHERE key='schema_version'",
                    (str(db_module.SCHEMA_VERSION + 5),))
        con.commit()
        con.close()
        with self.assertRaises(db_module.DataTooNewError) as ctx:
            db_module.Database(self.db_path)
        self.assertEqual(ctx.exception.db_version, db_module.SCHEMA_VERSION + 5)
        # فایل دست‌نخورده مانده است
        self.assertEqual(db_module.inspect_db(self.db_path)["schema_version"],
                         db_module.SCHEMA_VERSION + 5)

    def test_missing_migration_step_is_reported(self):
        self.make_v1_database()
        original = dict(db_module.MIGRATIONS)
        db_module.MIGRATIONS.clear()
        try:
            with self.assertRaises(db_module.MigrationError):
                db_module.Database(self.db_path)
        finally:
            db_module.MIGRATIONS.update(original)
        self.assertEqual(db_module.inspect_db(self.db_path)["schema_version"], 1)


class TestAdditiveHelper(MigrationTestBase):
    def test_add_column_if_missing_is_safe_and_idempotent(self):
        store = Store(self.db_path, auto_backup=False)
        try:
            conn = store.db.conn
            self.assertTrue(db_module.add_column_if_missing(
                conn, "products", "supplier", "TEXT NOT NULL DEFAULT ''"))
            self.assertFalse(db_module.add_column_if_missing(
                conn, "products", "supplier", "TEXT NOT NULL DEFAULT ''"))
            # ستون تازه اضافه شده و داده‌های قبلی سالم‌اند
            store.save_product("کلگی 25 وات")
            store.db.execute("UPDATE products SET supplier='پخش مرکزی' WHERE id=1")
            row = store.db.one("SELECT name, supplier FROM products WHERE id=1")
            self.assertEqual(row["name"], "کلگی 25 وات")
            self.assertEqual(row["supplier"], "پخش مرکزی")
            # بقیهٔ ستون‌ها هم دست‌نخورده مانده‌اند
            self.assertEqual(store.db.value("SELECT COUNT(*) FROM products"), 1)
        finally:
            store.close()

    def test_migration_chain_is_complete(self):
        chain = db_module.migration_chain(1)
        self.assertEqual([v for v, _desc in chain], list(range(1, db_module.SCHEMA_VERSION)))
        self.assertEqual(db_module.migration_chain(db_module.SCHEMA_VERSION), [])


class TestInspectDatabase(MigrationTestBase):
    def test_inspect_does_not_change_the_file(self):
        self.make_v1_database()
        info = db_module.inspect_db(self.db_path)
        self.assertEqual(info["schema_version"], 1)
        self.assertEqual(info["counts"]["products"], 2)
        self.assertEqual(info["meta"]["shop_name"], "موبایل امیر")
        self.assertEqual(info["integrity"], "ok")
        # دوباره خواندن نباید چیزی را مهاجرت کند
        info2 = db_module.inspect_db(self.db_path)
        self.assertEqual(info2["schema_version"], 1)
        self.assertNotIn("cash_entries", info2["tables"])

    def test_inspect_missing_file(self):
        info = db_module.inspect_db(self.tmp / "nothing.db")
        self.assertFalse(info["exists"])
        self.assertFalse(info["readable"])
        self.assertTrue(info["error"])

    def test_data_info_text_mentions_versions_and_backup(self):
        self.make_v1_database()
        text = db_module.data_info_text(self.db_path)
        self.assertIn("نسخهٔ ساختار اطلاعات", text)
        self.assertIn("v1→v2", text)          # به‌روزرسانی در انتظار
        self.assertIn("سلامت فایل: ok", text)


if __name__ == "__main__":
    unittest.main()
