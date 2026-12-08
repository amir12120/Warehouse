"""دیتابیس SQLite برنامه: ساخت، مهاجرت (به‌روزرسانی) و پشتیبان‌گیری.

طراحی داده:
- products         : کارت هر کالا + مقادیر خلاصهٔ انبار (موجودی، میانگین خرید، آخرین قیمت‌ها)
- invoices         : سربرگ فاکتور خرید/فروش
- invoice_lines    : سطرهای فاکتور (با عکس‌برداری از قیمت خرید برای محاسبهٔ سود)
- movements        : همهٔ گردش‌های انبار (منبع حقیقت برای موجودی و میانگین قیمت)
- adjust           : اصلاح موجودی و موجودی اولیه
- cash_entries     : دفتر خدمات (درآمد بدون کالا) و هزینه‌ها (اجاره، آب، برق، …)
- meta             : تنظیمات، شمارهٔ نسخهٔ ساختار و نسخهٔ برنامه

موجودی و میانگین قیمت با «بازپخش» حرکات (movements) به ترتیب ثبت بازسازی می‌شوند؛
پس اشتباه در ثبت همیشه قابل جبران است.

=== به‌روزرسانی در نسخه‌های بعدی (مهم) ===
اطلاعات کاربر بیرون از پوشهٔ برنامه نگه‌داری می‌شود (پوشهٔ داده در ویندوز:
%LOCALAPPDATA%\\AmirHesab)، پس تعویض فایل برنامه هیچ‌وقت اطلاعات را پاک نمی‌کند.

اگر ساختار جدول‌ها تغییر کند:
  ۱) SCHEMA_VERSION را یکی زیاد کنید (مثلاً ۲ → ۳).
  ۲) تابع مهاجرت `_migrate_2_to_3(conn)` را بنویسید و در MIGRATIONS ثبت کنید.
  ۳) در تابع مهاجرت فقط «افزودنی» باشید: CREATE TABLE/INDEX IF NOT EXISTS یا
     add_column_if_missing(). هرگز جدول یا ستون را حذف/تغییرنام ندهید.
  ۴) اگر ستون‌های جدول موجود را وسیع‌تر می‌کنید (مثل CHECK)، جدول را بازسازی کنید
     ولی داده‌ها را کامل کپی کنید (نمونهٔ الگو: docs/UPDATE.md).
  ۵) تست مهاجرت را در tests/test_migrations.py با یک دیتابیس نسخهٔ قبل پرشده اجرا کنید.

هنگام باز شدن برنامه، اگر نسخهٔ فایل اطلاعات قدیمی‌تر از برنامه باشد:
  • اول یک پشتیبان خودکار از فایل اطلاعات گرفته می‌شود
    (پوشهٔ backups با نام amirhesab-before-vN-to-vM-تاریخ.db)،
  • بعد همهٔ مهاجرت‌ها در یک «تراکنش» اجرا می‌شوند؛ اگر جایی خطا بدهد همه‌چیز
    به حالت قبل برمی‌گردد و هیچ داده‌ای نیمه‌کاره تغییر نمی‌کند.
"""

from __future__ import annotations

import datetime as _dt
import os
import shutil
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

from .. import APP_FOLDER, DB_FILENAME, VERSION

SCHEMA_VERSION = 12

# تعداد پشتیبان‌های «قبل از مهاجرت» که نگه داشته می‌شود
MIGRATION_BACKUP_KEEP = 5

# ------------------------------------------------------------------ انبارها
# چند انباره: هر گردش انبار (movements/adjust) به انبار خودش نسبت داده می‌شود
# و ماندهٔ هر (انبار، کالا) در warehouse_stock نگه داشته می‌شود؛ products.stock
# همچنان «جمع همهٔ انبارها» است تا گزارش‌های قبلی دست‌نخورده بمانند.
WAREHOUSES_TABLE = """
CREATE TABLE IF NOT EXISTS warehouses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    norm        TEXT    NOT NULL UNIQUE,
    is_default  INTEGER NOT NULL DEFAULT 0,
    archived    INTEGER NOT NULL DEFAULT 0,
    note        TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
)"""

# انبار پیش‌فرض: نصب تازه و مهاجرت هر دو باید دقیقاً یکی بسازند
DEFAULT_WAREHOUSE_NAME = "انبار اصلی"

WAREHOUSE_STOCK_TABLE = """
CREATE TABLE IF NOT EXISTS warehouse_stock (
    warehouse_id INTEGER NOT NULL REFERENCES warehouses(id) ON DELETE CASCADE,
    product_id   INTEGER NOT NULL REFERENCES products(id)   ON DELETE CASCADE,
    qty          INTEGER NOT NULL DEFAULT 0,
    avg_cost     INTEGER NOT NULL DEFAULT 0,
    value        INTEGER NOT NULL DEFAULT 0,
    updated_at   TEXT    NOT NULL DEFAULT (datetime('now','localtime')),
    PRIMARY KEY (warehouse_id, product_id)
)"""

WAREHOUSE_STOCK_INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_wh_stock_product ON warehouse_stock(product_id)",
)

# واحد شمارش و تبدیل آن به واحد پایهٔ کالا (مثلاً هر کارتن ۱۲ عدد)
UOM_TABLES = """
CREATE TABLE IF NOT EXISTS uom (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    name   TEXT    NOT NULL,
    norm   TEXT    NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS product_uom (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    name       TEXT    NOT NULL,
    norm       TEXT    NOT NULL,
    factor     REAL    NOT NULL DEFAULT 1,
    UNIQUE (product_id, norm)
)"""

# مغایرت‌گیری شمارش انبار: هر سطر، اختلافِ ثبت‌شده با دفتر انبار است و از روی
# آن یک حرکت «adjust» ساخته می‌شود تا دفتر (movements) تنها منبع حقیقت بماند.
RECONCILE_TABLES = """
CREATE TABLE IF NOT EXISTS reconcile (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),
    gdate        TEXT    NOT NULL,
    jdate        TEXT    NOT NULL,
    jyear        INTEGER NOT NULL,
    jmonth       INTEGER NOT NULL,
    note         TEXT    NOT NULL DEFAULT '',
    created_at   TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS reconcile_lines (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    reconcile_id INTEGER NOT NULL REFERENCES reconcile(id) ON DELETE CASCADE,
    product_id   INTEGER NOT NULL REFERENCES products(id),
    ledger_qty   INTEGER NOT NULL,
    counted_qty  INTEGER NOT NULL,
    diff         INTEGER NOT NULL,
    unit_cost    INTEGER NOT NULL DEFAULT 0,
    adjust_id    INTEGER
);

CREATE INDEX IF NOT EXISTS idx_reconcile_wh ON reconcile(warehouse_id, id);
CREATE INDEX IF NOT EXISTS idx_reconcile_lines ON reconcile_lines(reconcile_id)"""

# انتقال کالا بین انبارها: هر انتقال دو گردش «adjust» (خروج از مبدأ و ورود به
# مقصد) می‌سازد و همین جدول پیوند آن دو را نگه می‌دارد تا کاردکس بتواند سطرها
# را «انتقال» نشان دهد. هیچ جدول موجودی تغییر نمی‌کند (فقط افزودنی).
STOCK_TRANSFERS_TABLE = """
CREATE TABLE IF NOT EXISTS stock_transfers (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id        INTEGER NOT NULL REFERENCES products(id),
    from_warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),
    to_warehouse_id   INTEGER NOT NULL REFERENCES warehouses(id),
    qty               INTEGER NOT NULL,
    unit_cost         INTEGER NOT NULL DEFAULT 0,
    gdate             TEXT    NOT NULL,
    jdate             TEXT    NOT NULL,
    jyear             INTEGER NOT NULL,
    jmonth            INTEGER NOT NULL,
    note              TEXT    NOT NULL DEFAULT '',
    out_adjust_id     INTEGER,
    in_adjust_id      INTEGER,
    created_at        TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_transfer_product ON stock_transfers(product_id, id);
CREATE INDEX IF NOT EXISTS idx_transfer_out ON stock_transfers(out_adjust_id);
CREATE INDEX IF NOT EXISTS idx_transfer_in ON stock_transfers(in_adjust_id)
"""

# ------------------------------------------------------------------ جدول‌ها

CASH_ENTRIES_TABLE = """
CREATE TABLE IF NOT EXISTS cash_entries (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT    NOT NULL CHECK (kind IN ('expense','service')),
    title       TEXT    NOT NULL,
    category    TEXT    NOT NULL DEFAULT '',
    amount      INTEGER NOT NULL DEFAULT 0,
    cash_amount INTEGER NOT NULL DEFAULT 0,
    party       TEXT    NOT NULL DEFAULT '',
    party_norm  TEXT    NOT NULL DEFAULT '',
    invoice_no  TEXT    NOT NULL DEFAULT '',
    note        TEXT    NOT NULL DEFAULT '',
    gdate       TEXT    NOT NULL,
    jdate       TEXT    NOT NULL,
    jyear       INTEGER NOT NULL,
    jmonth      INTEGER NOT NULL,
    cash_effect INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
)"""

# ------------------------------------------------------------------ طرف حساب
# هر مشتری یا تأمین‌کننده یک رکورد دارد. «ماندهٔ اولیه» مثبت یعنی از او طلب
# داریم و منفی یعنی به او بدهکاریم. اصل گردش از فاکتورها و پرداخت‌ها ساخته
# می‌شود تا با ویرایش یا حذف آن‌ها خودبه‌خود درست بماند.
PARTIES_TABLES = """
CREATE TABLE IF NOT EXISTS parties (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT    NOT NULL,
    norm            TEXT    NOT NULL UNIQUE,
    kind            TEXT    NOT NULL DEFAULT 'both'
                    CHECK (kind IN ('customer','supplier','both')),
    phone           TEXT    NOT NULL DEFAULT '',
    address         TEXT    NOT NULL DEFAULT '',
    note            TEXT    NOT NULL DEFAULT '',
    party_group     TEXT    NOT NULL DEFAULT '',
    opening_balance INTEGER NOT NULL DEFAULT 0,
    archived        INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_parties_kind ON parties(kind);
CREATE INDEX IF NOT EXISTS idx_parties_archived ON parties(archived)
"""

# ------------------------------------------------------------------ برگشت از فروش/خرید
# برگشت از فروش: مشتری کالا را برمی‌گرداند؛ موجودی زیاد و حساب مشتری بستانکار می‌شود.
# برگشت از خرید: کالا به تأمین‌کننده برمی‌گردد؛ موجودی کم و حساب تأمین‌کننده بدهکار می‌شود.
# رقم‌ها همیشه مثبت ذخیره می‌شوند و «نوع» جهت اثر را مشخص می‌کند.
RETURNS_TABLES = """
CREATE TABLE IF NOT EXISTS returns (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    kind                TEXT    NOT NULL CHECK (kind IN ('sell_return','buy_return')),
    original_invoice_id INTEGER,
    gdate               TEXT    NOT NULL,
    jdate               TEXT    NOT NULL,
    jyear               INTEGER NOT NULL,
    jmonth              INTEGER NOT NULL,
    party               TEXT    NOT NULL DEFAULT '',
    party_norm          TEXT    NOT NULL DEFAULT '',
    return_no           TEXT    NOT NULL DEFAULT '',
    note                TEXT    NOT NULL DEFAULT '',
    total               INTEGER NOT NULL DEFAULT 0,
    total_cost          INTEGER NOT NULL DEFAULT 0,
    profit              INTEGER NOT NULL DEFAULT 0,
    refund              INTEGER NOT NULL DEFAULT 0,
    payment_id          INTEGER,
    warehouse_id        INTEGER NOT NULL DEFAULT 1,
    created_at          TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_returns_ym ON returns(kind, jyear, jmonth);
CREATE INDEX IF NOT EXISTS idx_returns_party ON returns(party_norm);
CREATE INDEX IF NOT EXISTS idx_returns_gdate ON returns(gdate);

CREATE TABLE IF NOT EXISTS return_lines (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    return_id   INTEGER NOT NULL REFERENCES returns(id) ON DELETE CASCADE,
    product_id  INTEGER NOT NULL REFERENCES products(id),
    qty         INTEGER NOT NULL,
    unit_price  INTEGER NOT NULL,
    unit_cost   INTEGER NOT NULL DEFAULT 0,
    total       INTEGER NOT NULL,
    profit      INTEGER NOT NULL DEFAULT 0,
    invoice_id  INTEGER,
    invoice_no  TEXT    NOT NULL DEFAULT '',
    invoice_jdate TEXT  NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_return_lines_return ON return_lines(return_id);
CREATE INDEX IF NOT EXISTS idx_return_lines_product ON return_lines(product_id)
"""

# ------------------------------------------------------------------ چک‌ها
# چک دریافتی از مشتری یا چک پرداختی به تأمین‌کننده. تا وقتی وضعیت «در جریان»
# است در صندوق اثری ندارد؛ با «وصول شد» یک دریافت/پرداخت واقعی ساخته می‌شود.
CHEQUES_TABLES = """
CREATE TABLE IF NOT EXISTS cheques (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    direction   TEXT    NOT NULL CHECK (direction IN ('in','out')),
    party       TEXT    NOT NULL DEFAULT '',
    party_norm  TEXT    NOT NULL DEFAULT '',
    amount      INTEGER NOT NULL DEFAULT 0,
    gdate       TEXT    NOT NULL,
    jdate       TEXT    NOT NULL,
    jyear       INTEGER NOT NULL,
    jmonth      INTEGER NOT NULL,
    bank        TEXT    NOT NULL DEFAULT '',
    serial      TEXT    NOT NULL DEFAULT '',
    status      TEXT    NOT NULL DEFAULT 'open'
                CHECK (status IN ('open','cleared','returned','canceled')),
    note        TEXT    NOT NULL DEFAULT '',
    payment_id  INTEGER,
    cleared_gdate TEXT  NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_cheques_status ON cheques(status, gdate);
CREATE INDEX IF NOT EXISTS idx_cheques_party ON cheques(party_norm)
"""

# ------------------------------------------------------------------ پرداخت‌ها
# هر دریافت از مشتری، پرداخت به تأمین‌کننده یا واریز/برداشت صندوق یک ردیف
# اینجاست. cash_effect=0 یعنی این پول قبلاً (پیش از فعال شدن صندوق) جابه‌جا
# شده و نباید دوباره در ماندهٔ صندوق حساب شود.
PAYMENTS_TABLES = """
CREATE TABLE IF NOT EXISTS payments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    direction   TEXT    NOT NULL CHECK (direction IN ('in','out')),
    amount      INTEGER NOT NULL DEFAULT 0,
    gdate       TEXT    NOT NULL,
    jdate       TEXT    NOT NULL,
    jyear       INTEGER NOT NULL,
    jmonth      INTEGER NOT NULL,
    party       TEXT    NOT NULL DEFAULT '',
    party_norm  TEXT    NOT NULL DEFAULT '',
    invoice_id  INTEGER,
    source      TEXT    NOT NULL DEFAULT 'manual',
    method      TEXT    NOT NULL DEFAULT 'cash',
    cash_effect INTEGER NOT NULL DEFAULT 1,
    invoice_no  TEXT    NOT NULL DEFAULT '',
    note        TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_payments_date ON payments(gdate);
CREATE INDEX IF NOT EXISTS idx_payments_party ON payments(party_norm);
CREATE INDEX IF NOT EXISTS idx_payments_invoice ON payments(invoice_id)
"""

CASH_ENTRIES_INDEXES = (
    "CREATE INDEX IF NOT EXISTS idx_cash_ym ON cash_entries(jyear, jmonth)",
    "CREATE INDEX IF NOT EXISTS idx_cash_kind ON cash_entries(kind)",
    "CREATE INDEX IF NOT EXISTS idx_cash_gdate ON cash_entries(gdate)",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS products (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT    NOT NULL,
    norm            TEXT    NOT NULL UNIQUE,
    brand           TEXT    NOT NULL DEFAULT '',
    category        TEXT    NOT NULL DEFAULT '',
    unit            TEXT    NOT NULL DEFAULT 'عدد',
    note            TEXT    NOT NULL DEFAULT '',
    stock           INTEGER NOT NULL DEFAULT 0,
    avg_cost        INTEGER NOT NULL DEFAULT 0,
    last_buy_price  INTEGER NOT NULL DEFAULT 0,
    last_sale_price INTEGER NOT NULL DEFAULT 0,
    sell_price      INTEGER NOT NULL DEFAULT 0,
    reorder_level   INTEGER NOT NULL DEFAULT 0,
    valuation_method TEXT   NOT NULL DEFAULT 'moving',
    archived        INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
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
    party_norm  TEXT    NOT NULL DEFAULT '',
    invoice_no  TEXT    NOT NULL DEFAULT '',
    note        TEXT    NOT NULL DEFAULT '',
    total       INTEGER NOT NULL DEFAULT 0,
    total_cost  INTEGER NOT NULL DEFAULT 0,
    profit      INTEGER NOT NULL DEFAULT 0,
    discount    INTEGER NOT NULL DEFAULT 0,
    shipping    INTEGER NOT NULL DEFAULT 0,
    paid        INTEGER NOT NULL DEFAULT 0,
    warehouse_id INTEGER NOT NULL DEFAULT 1,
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
    warehouse_id INTEGER NOT NULL DEFAULT 1,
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
    return_id   INTEGER,
    note        TEXT    NOT NULL DEFAULT '',
    warehouse_id INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_mov_product ON movements(product_id, id);
CREATE INDEX IF NOT EXISTS idx_mov_invoice ON movements(invoice_id);
CREATE INDEX IF NOT EXISTS idx_mov_invoice ON movements(invoice_id);
""" + CASH_ENTRIES_TABLE + ";\n" + ";\n".join(CASH_ENTRIES_INDEXES) + ";\n"

# ساختار نصب تازه: همان جدول‌های قبلی + انبارها + واحدها + مغایرت‌گیری
SCHEMA_V4 = (SCHEMA
             + ";\n" + WAREHOUSES_TABLE
             + ";\n" + WAREHOUSE_STOCK_TABLE
             + ";\n" + ";\n".join(WAREHOUSE_STOCK_INDEXES)
             + ";\n" + UOM_TABLES
             + ";\n" + RECONCILE_TABLES
             + ";\n")

# ساختار نصب تازه: همهٔ جدول‌های نسخهٔ ۴ + انتقال بین انبارها
SCHEMA_V5 = SCHEMA_V4 + STOCK_TRANSFERS_TABLE + ";\n"

# ساختار نصب تازه: نسخهٔ ۵ + طرف حساب‌ها و پرداخت‌ها (صندوق و دفتر مشتری)
SCHEMA_V6 = (SCHEMA_V5 + ";\n" + PARTIES_TABLES + ";\n" + PAYMENTS_TABLES
             + ";\n")

# ------------------------------------------------------------------ کاربران
# چند کاربره: هر کاربر نام کاربری و رمز خودش را دارد و نقش او سطح دسترسی را
# تعیین می‌کند. رمز فقط به‌صورت هش PBKDF2 با نمک تصادفی ذخیره می‌شود؛ متن رمز
# هیچ‌وقت در فایل اطلاعات نوشته نمی‌شود.
#   owner : مدیر اصلی — همهٔ دسترسی‌ها (تنظیمات، پشتیبان/دیتابیس، مدیریت کاربران)
#   admin : ادمین — بدون تنظیمات/دیتابیس و بدون مدیریت کاربران
#   user  : کاربر — مثل ادمین (بعداً می‌توان محدودیت بیشتری اضافه کرد)
USERS_TABLE = """
CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    username    TEXT    NOT NULL UNIQUE,
    norm        TEXT    NOT NULL UNIQUE,
    name        TEXT    NOT NULL DEFAULT '',
    role        TEXT    NOT NULL DEFAULT 'admin'
                CHECK (role IN ('owner','admin','user')),
    salt        TEXT    NOT NULL,
    hash        TEXT    NOT NULL,
    iterations  INTEGER NOT NULL DEFAULT 120000,
    active      INTEGER NOT NULL DEFAULT 1,
    must_change INTEGER NOT NULL DEFAULT 0,
    last_login  TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
)
"""

# ساختار نصب تازه: نسخهٔ ۶ + برگشت از فروش/خرید و دفتر چک
SCHEMA_V8 = (SCHEMA_V6 + ";\n" + RETURNS_TABLES + ";\n" + CHEQUES_TABLES
             + ";\n")

# ساختار نصب تازه: نسخهٔ ۹ + جدول کاربران
SCHEMA_V10 = SCHEMA_V8 + ";\n" + USERS_TABLE + ";\n"


# ------------------------------------------------------------------ خطاها

class MigrationError(Exception):
    """مهاجرت ساختار دیتابیس شکست خورد (هیچ تغییری ثبت نشد)."""

    def __init__(self, message: str, *, from_version: int = 0, to_version: int = 0,
                 backup: Optional[Path] = None, cause: Optional[BaseException] = None):
        self.from_version = from_version
        self.to_version = to_version
        self.backup = Path(backup) if backup else None
        self.cause = cause
        super().__init__(message)


class DataTooNewError(Exception):
    """فایل اطلاعات توسط نسخهٔ جدیدتری از برنامه ساخته شده است."""

    def __init__(self, db_version: int, app_version: int):
        self.db_version = db_version
        self.app_version = app_version
        super().__init__(
            f"ساختار فایل اطلاعات نسخهٔ {db_version} است ولی این برنامه تا نسخهٔ "
            f"{app_version} را می‌شناسد.")


class AppVersionTooNewError(Exception):
    """فایل اطلاعات با نسخهٔ جدیدتری از این برنامه باز شده است.

    این خطا جلوی برگشتن به نسخهٔ قدیمی را می‌گیرد: حتی اگر پوشهٔ برنامه با یک
    بستهٔ قدیمی عوض شود، نسخهٔ قدیمی نمی‌تواند اطلاعاتی را که نسخهٔ تازه‌تر باز
    کرده است باز کند (قفل دوم، مستقل از ``install-state.json``).
    """

    def __init__(self, data_version: str, app_version: str):
        self.data_version = str(data_version)
        self.app_version = str(app_version)
        super().__init__(
            f"این فایل اطلاعات آخرین بار با نسخهٔ {self.data_version} برنامه باز "
            f"شده است و این برنامه نسخهٔ {self.app_version} است. برای اینکه اطلاعات "
            "خراب نشود، نسخهٔ قدیمی اجازهٔ باز کردن آن را ندارد؛ نسخهٔ تازه را نصب کنید.")


def app_version_in_file(conn: sqlite3.Connection) -> str:
    """آخرین نسخهٔ برنامه‌ای که این فایل اطلاعات را باز کرده ('' اگر نباشد)."""
    try:
        row = conn.execute(
            "SELECT value FROM meta WHERE key='app_version'").fetchone()
    except sqlite3.Error:
        return ""
    return str(row[0]) if row and row[0] else ""


def _guard_app_version(conn: sqlite3.Connection) -> None:
    """اگر فایل با نسخهٔ جدیدتری باز شده باشد، اجازهٔ ادامه نمی‌دهد."""
    recorded = app_version_in_file(conn)
    if not recorded:
        return
    # import محلی: نسخه‌قفل خودش به همین ماژول وابسته است (جلوگیری از حلقه)
    from .versionlock import override_active, parse_version

    if override_active():
        return
    if parse_version(recorded) > parse_version(VERSION):
        raise AppVersionTooNewError(recorded, VERSION)


# ------------------------------------------------------------------ ابزار مهاجرت

def add_column_if_missing(conn: sqlite3.Connection, table: str, column: str,
                          declaration: str) -> bool:
    """ستون را فقط اگر نبود اضافه می‌کند (برای مهاجرت‌های افزودنی).

    خروجی True یعنی ستون تازه ساخته شد، False یعنی از قبل بود.
    """
    existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column in existing:
        return False
    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")
    return True


def _migrate_1_to_2(conn: sqlite3.Connection) -> None:
    """۱ → ۲ : افزودن دفتر «خدمات و هزینه‌ها» (فقط افزودنی)."""
    conn.execute(CASH_ENTRIES_TABLE)
    for sql in CASH_ENTRIES_INDEXES:
        conn.execute(sql)


def _migrate_2_to_3(conn: sqlite3.Connection) -> None:
    """۲ → ۳ : افزودن قیمت فروش پیشفروش به کالاها."""
    add_column_if_missing(conn, "products", "sell_price", "INTEGER NOT NULL DEFAULT 0")


def _migrate_4_to_5(conn: sqlite3.Connection) -> None:
    """۴ → ۵ : افزودن جدول انتقال بین انبارها (فقط افزودنی).

    هیچ جدول یا ستونی حذف/تغییرنام نمی‌شود؛ فقط یک جدول تازه برای نگه‌داشتن
    پیوند دو گردشِ هر انتقال ساخته می‌شود تا کاردکس بتواند آن‌ها را از اصلاح
    موجودی تشخیص دهد.
    """
    for ddl in _split_sql(STOCK_TRANSFERS_TABLE):
        conn.execute(ddl)


def _migrate_5_to_6(conn: sqlite3.Connection) -> None:
    """۵ → ۶ : طرف حساب‌ها، پرداخت‌ها، صندوق و مبلغ پرداختی فاکتور.

    فقط افزودنی است. برای اینکه ماندهٔ صندوق از روز نصب نسخهٔ جدید شروع شود،
    هزینه/خدمات و فاکتورهای قبلی «بی‌اثر بر صندوق» علامت می‌خورند؛ در عوض
    ماندهٔ هر طرف حساب از همان ابتدا کامل و قابل ردیابی است.
    """
    added_paid = add_column_if_missing(conn, "invoices", "paid",
                                       "INTEGER NOT NULL DEFAULT 0")
    added_norm = add_column_if_missing(conn, "invoices", "party_norm",
                                       "TEXT NOT NULL DEFAULT ''")
    added_cash = add_column_if_missing(conn, "cash_entries", "cash_effect",
                                       "INTEGER NOT NULL DEFAULT 1")
    for ddl in _split_sql(PARTIES_TABLES) + _split_sql(PAYMENTS_TABLES):
        conn.execute(ddl)

    if added_cash:
        # گردش‌های قدیمی صندوق در «ماندهٔ اولیه» کاربر لحاظ می‌شوند؛ وگرنه
        # با نصب نسخهٔ جدید، صندوق یک‌باره منفی یا غیرواقعی می‌شد.
        conn.execute("UPDATE cash_entries SET cash_effect=0")

    # ساخت طرف حساب از نام‌های موجود در فاکتورها (بدون حذف هیچ نامی)
    kind_rows = conn.execute(
        "SELECT party, GROUP_CONCAT(DISTINCT kind) AS kinds FROM invoices "
        "WHERE TRIM(party)<>'' GROUP BY party").fetchall()
    for row in kind_rows:
        name = str(row[0] or "").strip()
        norm = normalize_key(name)
        if not norm:
            continue
        kinds = str(row[1] or "")
        has_sell = "sell" in kinds
        has_buy = "buy" in kinds
        kind = "both" if has_sell and has_buy else ("customer" if has_sell else "supplier")
        conn.execute("INSERT INTO parties(name, norm, kind) VALUES(?, ?, ?) "
                     "ON CONFLICT(norm) DO NOTHING", (name, norm, kind))
        if added_norm:
            conn.execute("UPDATE invoices SET party_norm=? WHERE party=?", (norm, name))
    if added_norm:
        conn.execute("UPDATE invoices SET party_norm='' WHERE party_norm IS NULL")

    # فاکتورهای قبلی به‌طور پیش‌فرض «تسویه‌شده» در نظر گرفته می‌شوند تا دفتر
    # مشتری از روز اول درست باشد؛ اما اثرشان روی صندوق صفر است.
    invoices = conn.execute(
        "SELECT id, kind, total, gdate, jdate, jyear, jmonth, party, invoice_no "
        "FROM invoices ORDER BY id").fetchall()
    for inv in invoices:
        inv_id, inv_kind, total = int(inv[0]), str(inv[1]), int(inv[2] or 0)
        direction = "in" if inv_kind == "sell" else "out"
        party = str(inv[7] or "").strip()
        conn.execute(
            "INSERT INTO payments(direction, amount, gdate, jdate, jyear, jmonth, "
            "party, party_norm, invoice_id, source, method, cash_effect, invoice_no, note) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, 'settled', 'cash', 0, ?, ?)",
            (direction, total, inv[3], inv[4], int(inv[5]), int(inv[6]), party,
             normalize_key(party), inv_id, str(inv[8] or ""),
             "تسویهٔ قبلی — پیش از فعال شدن صندوق"))
        if added_paid:
            conn.execute("UPDATE invoices SET paid=? WHERE id=?", (total, inv_id))


def _migrate_7_to_8(conn: sqlite3.Connection) -> None:
    """۷ → ۸ : برگشت از فروش/خرید و دفتر چک (فقط افزودنی).

    هیچ جدول یا ستونی حذف نمی‌شود؛ سندهای قبلی دست‌نخورده می‌مانند و
    گزارش‌ها تا زمانی که برگشتی ثبت نشده باشد دقیقاً مثل قبل هستند.
    """
    for ddl in _split_sql(RETURNS_TABLES) + _split_sql(CHEQUES_TABLES):
        conn.execute(ddl)
    # پیوند هر گردش انبار با سند برگشت، تا حذف سند بتواند دقیقاً همان
    # گردش‌ها را برگرداند (به‌جای حدس زدن از روی توضیح).
    add_column_if_missing(conn, "movements", "return_id", "INTEGER")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_mov_return ON movements(return_id)")


def _seed_default_warehouse(conn: sqlite3.Connection) -> None:
    """ساخت انبار پیش‌فرض (فقط اگر هیچ انباری نباشد)."""
    conn.execute("INSERT INTO warehouses(name, norm, is_default) VALUES(?, ?, 1) "
                 "ON CONFLICT(norm) DO NOTHING",
                 (DEFAULT_WAREHOUSE_NAME, normalize_key(DEFAULT_WAREHOUSE_NAME)))
    # اگر انباری از قبل هست ولی هیچ‌کدام پیش‌فرض نیست، اولینِ آن‌ها پیش‌فرض می‌شود
    has_default = conn.execute("SELECT 1 FROM warehouses WHERE is_default=1 LIMIT 1").fetchone()
    if not has_default:
        conn.execute("UPDATE warehouses SET is_default=1 "
                     "WHERE id=(SELECT MIN(id) FROM warehouses)")


def _migrate_3_to_4(conn: sqlite3.Connection) -> None:
    """۳ → ۴ : چند انباره، واحد شمارش و مغایرت‌گیری.

    فقط افزودنی است: جدول‌های تازه، ستون‌های تازه و پر شدن warehouse_stock از
    روی همان گردش‌های موجود؛ هیچ داده‌ای حذف یا تغییرنام داده نمی‌شود.
    """
    conn.execute(WAREHOUSES_TABLE)
    conn.execute(WAREHOUSE_STOCK_TABLE)
    for sql in WAREHOUSE_STOCK_INDEXES:
        conn.execute(sql)
    # executescript یک COMMIT ضمنی می‌زند و تراکنش اتمیک مهاجرت را می‌شکند؛
    # پس هر جدول را تک‌تک با execute می‌سازیم
    for ddl in _split_sql(UOM_TABLES) + _split_sql(RECONCILE_TABLES):
        conn.execute(ddl)

    _seed_default_warehouse(conn)
    default_id = int(conn.execute("SELECT id FROM warehouses WHERE is_default=1").fetchone()[0])

    add_column_if_missing(conn, "movements", "warehouse_id",
                          f"INTEGER NOT NULL DEFAULT {default_id}")
    add_column_if_missing(conn, "adjust", "warehouse_id",
                          f"INTEGER NOT NULL DEFAULT {default_id}")
    add_column_if_missing(conn, "products", "reorder_level",
                          "INTEGER NOT NULL DEFAULT 0")
    add_column_if_missing(conn, "products", "valuation_method",
                          "TEXT NOT NULL DEFAULT 'moving'")
    # شماره فاکتور به انبار نسبت داده می‌شود تا گزارش‌های انباری قابل تفکیک باشند
    add_column_if_missing(conn, "invoices", "warehouse_id",
                          f"INTEGER NOT NULL DEFAULT {default_id}")

    # پر کردن خلاصهٔ موجودی هر انبار از روی گردش‌های قدیمی (همه در انبار پیش‌فرض)
    conn.execute("""
        INSERT INTO warehouse_stock(warehouse_id, product_id, qty, avg_cost, value)
        SELECT ? , m.product_id,
               SUM(m.qty_delta),
               COALESCE((SELECT p.avg_cost FROM products p WHERE p.id=m.product_id), 0),
               SUM(m.qty_delta) * COALESCE((SELECT p.avg_cost FROM products p WHERE p.id=m.product_id), 0)
        FROM movements m GROUP BY m.product_id
    """, (default_id,))
    # کالاهای بدون گردش هم باید سطری در خلاصهٔ انبار پیش‌فرض داشته باشند
    conn.execute("""
        INSERT INTO warehouse_stock(warehouse_id, product_id, qty, avg_cost, value)
        SELECT ?, p.id, 0, 0, 0 FROM products p
        WHERE NOT EXISTS (SELECT 1 FROM warehouse_stock w
                          WHERE w.product_id=p.id AND w.warehouse_id=?)
    """, (default_id, default_id))


def normalize_key(value: str) -> str:
    """کلید نرمال برای نام انبار/واحد (با حذف فاصلهٔ اضافه و اعراب)."""
    text = str(value or "").strip()
    return "".join(text.split()).casefold()


def _split_sql(script: str) -> List[str]:
    """تفکیک چند دستور DDL به تک‌تک دستورها (بدون executescript)."""
    return [part.strip() for part in script.split(";") if part.strip()]


def _migrate_6_to_7(conn: sqlite3.Connection) -> None:
    """۶ → ۷ : تخفیف و هزینهٔ ارسال فاکتور فروش + مبلغ دریافتی خدمت.

    فقط افزودنی است. برای سندهای قبلی:
    * تخفیف و هزینهٔ ارسال صفر می‌ماند (جمع فاکتورهای قدیمی عوض نمی‌شود)،
    * «مبلغ دریافتی» هر خدمت برابر مبلغ کامل آن گذاشته می‌شود؛ یعنی خدمت‌های
      قبلی کاملاً نقدی فرض می‌شوند و بدهی تازه‌ای برای کسی ساخته نمی‌شود.
    """
    add_column_if_missing(conn, "invoices", "discount",
                          "INTEGER NOT NULL DEFAULT 0")
    add_column_if_missing(conn, "invoices", "shipping",
                          "INTEGER NOT NULL DEFAULT 0")
    added_cash_amount = add_column_if_missing(conn, "cash_entries", "cash_amount",
                                              "INTEGER NOT NULL DEFAULT 0")
    add_column_if_missing(conn, "cash_entries", "party_norm",
                          "TEXT NOT NULL DEFAULT ''")
    if added_cash_amount:
        conn.execute("UPDATE cash_entries SET cash_amount=amount")
    for row in conn.execute(
            "SELECT id, party FROM cash_entries WHERE TRIM(party)<>''").fetchall():
        conn.execute("UPDATE cash_entries SET party_norm=? WHERE id=?",
                     (normalize_key(str(row[1] or "")), int(row[0])))


def _migrate_11_to_12(conn: sqlite3.Connection) -> None:
    """۱۱ → ۱۲ : فاکتور مبدأ هر سطر برگشت.

    چون یک سند برگشت می‌تواند چند کالا از فاکتورهای مختلف داشته باشد، شماره و
    تاریخ فاکتور مبدأ روی خودِ سطر ذخیره می‌شود تا در چاپ سند برگشت دیده شود.
    فقط ستون‌های افزودنی است و سندهای قبلی خالی می‌مانند؛ هیچ مانده یا موجودی‌ای
    عوض نمی‌شود.
    """
    add_column_if_missing(conn, "return_lines", "invoice_id", "INTEGER")
    add_column_if_missing(conn, "return_lines", "invoice_no",
                          "TEXT NOT NULL DEFAULT ''")
    add_column_if_missing(conn, "return_lines", "invoice_jdate",
                          "TEXT NOT NULL DEFAULT ''")


def _migrate_10_to_11(conn: sqlite3.Connection) -> None:
    """۱۰ → ۱۱ : قفل یک‌طرفه و ایندکس دفتر گردش.

    از این نسخه به بعد ساختار اطلاعات ۱۱ است؛ برنامه‌های نسخهٔ ۱۰ (۱.۱۸.۱ و
    قدیمی‌تر) با دیدن نسخهٔ ۱۱ می‌فهمند فایل جدیدتر است و بازش نمی‌کنند. تنها
    تغییر داده‌ای یک ایندکس افزودنی برای بازمحاسبهٔ سریع‌تر سود از دفتر گردش‌هاست؛
    هیچ سند، مانده یا موجودی‌ای عوض نمی‌شود.
    """
    conn.execute("CREATE INDEX IF NOT EXISTS idx_mov_invoice ON movements(invoice_id)")


def _migrate_9_to_10(conn: sqlite3.Connection) -> None:
    """۹ → ۱۰ : چند کاربره با نام کاربری و رمز.

    جدول کاربران خالی ساخته می‌شود؛ سپس Store حساب پیش‌فرض مدیر اصلی را با
    نام کاربری ``admin`` و رمز ``1111`` و پرچم «تغییر اجباری در اولین ورود»
    می‌سازد. رمز PIN نسخهٔ قبل دیگر برای ورود استفاده نمی‌شود. هیچ سند، مانده یا
    موجودی‌ای دست نمی‌خورد.
    """
    for statement in _split_sql(USERS_TABLE):
        conn.execute(statement)


def _migrate_8_to_9(conn: sqlite3.Connection) -> None:
    """۸ → ۹ : گروه طرف حساب (مشتری/تأمین‌کننده).

    فقط یک ستون افزودنی است؛ گروه خالی یعنی «بدون گروه» و هیچ سند یا مانده‌ای
    عوض نمی‌شود.
    """
    add_column_if_missing(conn, "parties", "party_group", "TEXT NOT NULL DEFAULT ''")


# نگاشت: از نسخه → (توضیح فارسی، تابع مهاجرت)
MIGRATIONS: Dict[int, Tuple[str, Callable[[sqlite3.Connection], None]]] = {
    1: ("افزودن دفتر خدمات و هزینه‌ها", _migrate_1_to_2),
    2: ("افزودن قیمت فروش پیشفروش", _migrate_2_to_3),
    3: ("چند انباره + واحد شمارش + مغایرت‌گیری", _migrate_3_to_4),
    4: ("انتقال کالا بین انبارها", _migrate_4_to_5),
    5: ("طرف حساب‌ها، صندوق و دفتر بدهکار/بستانکار", _migrate_5_to_6),
    6: ("تخفیف و هزینهٔ ارسال فاکتور، مبلغ دریافتی خدمت", _migrate_6_to_7),
    7: ("برگشت از فروش/خرید و دفتر چک", _migrate_7_to_8),
    8: ("گروه طرف حساب", _migrate_8_to_9),
    9: ("چند کاربره: نام کاربری، رمز و نقش", _migrate_9_to_10),
    10: ("قفل یک‌طرفهٔ نسخه + ایندکس دفتر گردش", _migrate_10_to_11),
    11: ("فاکتور مبدأ هر سطر برگشت", _migrate_11_to_12),
}


def migration_chain(from_version: int) -> List[Tuple[int, str]]:
    """فهرست مهاجرت‌هایی که برای رسیدن به نسخهٔ فعلی لازم است."""
    return [(v, MIGRATIONS[v][0]) for v in sorted(MIGRATIONS)
            if from_version <= v < SCHEMA_VERSION]


def _meta_set(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute("INSERT INTO meta(key, value) VALUES(?, ?) "
                 "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (key, str(value)))


def _now_stamp() -> str:
    return _dt.datetime.now().strftime("%Y%m%d-%H%M%S")


# ------------------------------------------------------------------ مسیرها

def data_dir() -> Path:
    """پوشهٔ داده در ویندوز: %LOCALAPPDATA%\\AmirHesab (قابل تغییر با AMIRHESAB_DATA_DIR)."""
    override = os.environ.get("AMIRHESAB_DATA_DIR")
    if override:
        p = Path(override)
        p.mkdir(parents=True, exist_ok=True)
        return p
    base = (os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
            or str(Path.home()))
    p = Path(base) / APP_FOLDER
    p.mkdir(parents=True, exist_ok=True)
    return p


def default_db_path() -> Path:
    return data_dir() / DB_FILENAME


def backups_dir() -> Path:
    p = data_dir() / "backups"
    p.mkdir(parents=True, exist_ok=True)
    return p


def list_backups() -> List[Path]:
    """همهٔ فایل‌های پشتیبان (روزانه و قبل از به‌روزرسانی) به ترتیب زمان."""
    try:
        files = list(backups_dir().glob("amirhesab-*.db"))
    except OSError:
        return []
    return sorted(files, key=lambda p: p.stat().st_mtime)


def inspect_db(path: str | Path) -> Dict[str, Any]:
    """خواندن اطلاعات یک فایل دیتابیس، بدون هیچ تغییری در آن.

    برای ابزار به‌روزرسانی، عیب‌یابی و تست‌ها: تعداد رکوردها، نسخهٔ ساختار و
    نتیجهٔ بررسی سلامت فایل.
    """
    p = Path(path)
    out: Dict[str, Any] = {"path": str(p), "exists": p.exists(), "readable": False,
                           "schema_version": 0, "app_version": "", "meta": {},
                           "tables": [], "counts": {}, "integrity": "", "error": ""}
    if not p.exists():
        out["error"] = "فایل اطلاعات پیدا نشد."
        return out
    try:
        con = sqlite3.connect(f"{p.resolve().as_uri()}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        out["error"] = f"فایل باز نشد: {exc}"
        return out
    try:
        out["tables"] = sorted(r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"))
        out["integrity"] = str(con.execute("PRAGMA integrity_check").fetchone()[0])
        if "meta" in out["tables"]:
            out["meta"] = {r[0]: r[1] for r in con.execute("SELECT key, value FROM meta")}
        try:
            out["schema_version"] = int(out["meta"].get("schema_version", 0) or 0)
        except (TypeError, ValueError):
            out["schema_version"] = 0
        out["app_version"] = out["meta"].get("app_version", "") or ""
        for table in ("products", "invoices", "invoice_lines", "movements", "adjust",
                      "cash_entries", "parties", "payments"):
            if table in out["tables"]:
                out["counts"][table] = int(
                    con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        out["readable"] = True
    except sqlite3.Error as exc:
        out["error"] = f"خواندن اطلاعات ممکن نشد: {exc}"
    finally:
        con.close()
    return out


# ------------------------------------------------------------------ کلاس پایه

class Database:
    """اتصال SQLite با ساخت خودکار جداول و مهاجرت خودکار نسخه‌ها."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        # کنترل کامل تراکنش‌ها دست خودمان است تا مهاجرت ساختار «اتمی» باشد
        # (یا کامل انجام شود یا هیچ‌کدام از تغییرها ثبت نشود).
        self.conn.isolation_level = None
        self.conn.execute("PRAGMA foreign_keys=ON")
        # درخواست‌های موبایل و خود برنامه ممکن است هم‌زمان بخوانند/بنویسند؛
        # کمی صبر به‌جای خطای «database is locked».
        self.conn.execute("PRAGMA busy_timeout=5000")
        try:
            self.conn.execute("PRAGMA journal_mode=WAL")
        except sqlite3.DatabaseError:
            pass
        self.schema_version = 0
        self.applied_migrations: List[str] = []
        self.migration_backup: Optional[Path] = None
        self.created_fresh = False
        self._prepare_schema()

    # ------------------------------------------------------------ ساخت/مهاجرت
    def _table_names(self) -> List[str]:
        return [r[0] for r in self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")]

    def read_schema_version(self) -> int:
        if "meta" not in self._table_names():
            return 0
        row = self.conn.execute(
            "SELECT value FROM meta WHERE key='schema_version'").fetchone()
        try:
            return int(row[0]) if row and row[0] is not None else 0
        except (TypeError, ValueError):
            return 0

    def _prepare_schema(self) -> None:
        tables = self._table_names()
        if not tables:
            # نصب تازه: ساخت کامل ساختار نسخهٔ فعلی
            self.conn.executescript(SCHEMA_V10)
            _seed_default_warehouse(self.conn)
            _meta_set(self.conn, "schema_version", SCHEMA_VERSION)
            _meta_set(self.conn, "app_version", VERSION)
            _meta_set(self.conn, "data_created_at",
                      _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            self.schema_version = SCHEMA_VERSION
            self.created_fresh = True
            return

        version = self.read_schema_version()
        if version == 0:
            # دیتابیس قدیمی که نسخه ثبت نکرده است؛ مهاجرت‌ها افزودنی‌اند و ضرری ندارند.
            version = 1
        if version > SCHEMA_VERSION:
            raise DataTooNewError(version, SCHEMA_VERSION)

        if "meta" not in tables:
            self.conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, "
                              "value TEXT)")
        self.schema_version = version
        if version == SCHEMA_VERSION:
            _guard_app_version(self.conn)
            _meta_set(self.conn, "app_version", VERSION)
            return

        steps = migration_chain(version)
        missing = [v for v in range(version, SCHEMA_VERSION) if v not in MIGRATIONS]
        if missing or not steps:
            raise MigrationError(
                "برای رسیدن به نسخهٔ جدید ساختار، مسیر به‌روزرسانی کامل نیست. "
                f"(نسخهٔ فعلی {version}، نسخهٔ برنامه {SCHEMA_VERSION})",
                from_version=version, to_version=SCHEMA_VERSION)

        # پشتیبان قبل از هر تغییر ساختار
        try:
            self.migration_backup = backups_dir() / (
                f"amirhesab-before-v{version}to-v{SCHEMA_VERSION}-{_now_stamp()}.db")
            self.backup_to(self.migration_backup)
        except Exception as exc:      # بدون پشتیبان، مهاجرت انجام نمی‌شود
            raise MigrationError(
                f"گرفتن پشتیبان قبل از به‌روزرسانی ممکن نشد: {exc}",
                from_version=version, to_version=SCHEMA_VERSION, cause=exc)

        applied: List[str] = []
        try:
            self.conn.execute("BEGIN")
            for step_version, description in steps:
                function = MIGRATIONS[step_version][1]
                function(self.conn)
                applied.append(f"v{step_version}→v{step_version + 1}: {description}")
                _meta_set(self.conn, "schema_version", str(step_version + 1))
            _meta_set(self.conn, "last_migration",
                      "؛ ".join(applied) + " — "
                      + _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            _meta_set(self.conn, "migration_count", str(
                int(self.meta_value("migration_count", 0) or 0) + len(applied)))
            _meta_set(self.conn, "app_version", VERSION)
            self.conn.execute("COMMIT")
        except Exception as exc:
            try:
                self.conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise MigrationError(
                "به‌روزرسانی ساختار اطلاعات انجام نشد؛ همه‌چیز به حالت قبل "
                f"برگشت و اطلاعات دست‌نخورده است. ({exc})",
                from_version=version, to_version=SCHEMA_VERSION,
                backup=self.migration_backup, cause=exc)

        self.schema_version = SCHEMA_VERSION
        self.applied_migrations = applied
        try:
            self.prune_migration_backups()
        except OSError:
            pass

    def migration_summary(self) -> str:
        """توضیح وضعیت مهاجرت برای نمایش در تنظیمات."""
        if self.applied_migrations:
            return "ساختار اطلاعات به‌روزرسانی شد: " + "؛ ".join(self.applied_migrations)
        return "ساختار اطلاعات با این نسخهٔ برنامه هماهنگ است."

    # ------------------------------------------------------------ تراکنش
    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """اجرای چند تغییر به‌صورت یکجا: یا همه ثبت می‌شوند یا هیچ‌کدام.

        ثبت فاکتور چند سطر دارد؛ اگر وسط کار خطایی رخ دهد نباید فاکتور
        نیمه‌کاره در فایل اطلاعات بماند. داخل این بلوک باید از self.conn
        استفاده شود (نه execute که خودش commit می‌کند).
        """
        self.conn.execute("BEGIN")
        try:
            yield self.conn
        except BaseException:
            try:
                self.conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        else:
            self.conn.execute("COMMIT")

    # ------------------------------------------------------------ ابزارها
    def execute(self, sql: str, params=()):
        cur = self.conn.execute(sql, params)
        self.conn.commit()
        return cur

    def query(self, sql: str, params=()):
        return self.conn.execute(sql, params).fetchall()

    def one(self, sql: str, params=()):
        return self.conn.execute(sql, params).fetchone()

    def value(self, sql: str, params=(), default=None):
        row = self.one(sql, params)
        if row is None:
            return default
        val = row[0]
        return default if val is None else val

    def meta_value(self, key: str, default: Any = None) -> Any:
        row = self.one("SELECT value FROM meta WHERE key=?", (key,))
        return default if row is None else row[0]

    def set_meta(self, key: str, value: Any) -> None:
        _meta_set(self.conn, key, "" if value is None else str(value))

    def close(self):
        try:
            self.conn.commit()
        except sqlite3.Error:
            pass
        self.conn.close()

    # ------------------------------------------------------------ پشتیبان
    def backup_to(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn.commit()
        dest = sqlite3.connect(str(path))
        try:
            self.conn.backup(dest)
        finally:
            dest.close()
        return path

    def auto_backup(self, keep: int = 10) -> Path | None:
        """یک نسخهٔ پشتیبان روزانه در پوشهٔ backups نگه می‌دارد."""
        if not self.path.exists() or self.path.stat().st_size == 0:
            return None
        # دیتابیس خالی (بدون هیچ دادهٔ واقعی) پشتیبان‌گیری نمی‌خواهد
        has_data = any(
            self.conn.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
            for table in ("products", "invoices", "cash_entries", "adjust", "parties",
                          "payments"))
        if not has_data:
            return None
        stamp = _dt.datetime.now().strftime("%Y%m%d")
        target = backups_dir() / f"amirhesab-{stamp}.db"
        if not target.exists():
            self.backup_to(target)
        # فقط پشتیبان‌های روزانه هرس می‌شوند؛ پشتیبان‌های «قبل از به‌روزرسانی» دست‌نخورده می‌مانند
        files = sorted(backups_dir().glob("amirhesab-[0-9]*.db"))
        for old in files[:-keep]:
            try:
                old.unlink()
            except OSError:
                pass
        return target

    def prune_migration_backups(self, keep: int = MIGRATION_BACKUP_KEEP) -> List[Path]:
        """نگه‌داشتن چند پشتیبان آخر «قبل از به‌روزرسانی»."""
        files = sorted(backups_dir().glob("amirhesab-before-*.db"),
                       key=lambda p: p.stat().st_mtime)
        removed = []
        for old in files[:-keep]:
            try:
                old.unlink()
                removed.append(old)
            except OSError:
                pass
        return removed

    def restore_from(self, backup_path: str | Path) -> None:
        """بازگردانی: فایل پشتیبان جای دیتابیس فعلی می‌نشیند (نیاز به بستن برنامه)."""
        backup_path = Path(backup_path)
        if not backup_path.exists():
            raise FileNotFoundError(str(backup_path))
        self.conn.commit()
        self.conn.close()
        for suffix in ("-wal", "-shm"):
            side = Path(str(self.path) + suffix)
            if side.exists():
                side.unlink()
        shutil.copy2(backup_path, self.path)


# ------------------------------------------------------------------ گزارش متنی

def data_info_text(path: str | Path | None = None) -> str:
    """گزارش خوانا از وضعیت فایل اطلاعات (برای تنظیمات و خط فرمان)."""
    target = Path(path) if path else default_db_path()
    info = inspect_db(target)
    lines = [f"فایل اطلاعات: {info['path']}"]
    if not info["exists"]:
        return "\n".join(lines + ["وضعیت: فایل هنوز ساخته نشده است."])
    if not info["readable"]:
        return "\n".join(lines + [f"وضعیت: قابل خواندن نیست — {info['error']}"])
    lines.append(f"نسخهٔ ساختار اطلاعات: {info['schema_version']} "
                 f"(این برنامه: {SCHEMA_VERSION})")
    if info["app_version"]:
        lines.append(f"آخرین نسخهٔ برنامه که این فایل را باز کرده: {info['app_version']}")
    if info["meta"].get("last_migration"):
        lines.append("آخرین به‌روزرسانی ساختار: " + str(info["meta"]["last_migration"]))
    if info["meta"].get("data_created_at"):
        lines.append("تاریخ ساخت فایل اطلاعات: " + str(info["meta"]["data_created_at"]))
    counts = info["counts"]
    lines.append("تعداد رکوردها: " + "، ".join(f"{k}: {v}" for k, v in counts.items()))
    lines.append(f"سلامت فایل: {info['integrity']}")
    ready = migration_chain(info["schema_version"])
    if ready:
        lines.append("به‌روزرسانی‌های در انتظار: "
                     + "؛ ".join(f"v{v}→v{v + 1} ({d})" for v, d in ready))
    else:
        lines.append("به‌روزرسانی در انتظار: ندارد")
    try:
        backups = list_backups()
        lines.append(f"پشتیبان‌ها: {len(backups)} فایل در {backups_dir()}")
    except OSError:
        pass
    return "\n".join(lines)


__all__ = [
    "SCHEMA", "SCHEMA_V4", "SCHEMA_V5", "SCHEMA_V6", "SCHEMA_V8", "SCHEMA_V10",
    "USERS_TABLE", "SCHEMA_VERSION",
    "RETURNS_TABLES", "CHEQUES_TABLES",
    "CASH_ENTRIES_TABLE", "CASH_ENTRIES_INDEXES", "PARTIES_TABLES", "PAYMENTS_TABLES",
    "WAREHOUSES_TABLE", "WAREHOUSE_STOCK_TABLE",
    "WAREHOUSE_STOCK_INDEXES", "UOM_TABLES", "RECONCILE_TABLES", "STOCK_TRANSFERS_TABLE",
    "DEFAULT_WAREHOUSE_NAME", "normalize_key", "_split_sql",
    "MIGRATIONS", "MigrationError", "DataTooNewError", "AppVersionTooNewError",
    "app_version_in_file", "Database", "add_column_if_missing",
    "migration_chain", "data_dir", "default_db_path", "backups_dir", "list_backups",
    "inspect_db", "data_info_text",
]
