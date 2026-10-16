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

SCHEMA_VERSION = 3

# تعداد پشتیبان‌های «قبل از مهاجرت» که نگه داشته می‌شود
MIGRATION_BACKUP_KEEP = 5

# ------------------------------------------------------------------ جدول‌ها

CASH_ENTRIES_TABLE = """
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
)"""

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
""" + CASH_ENTRIES_TABLE + ";\n" + ";\n".join(CASH_ENTRIES_INDEXES) + ";\n"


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


# نگاشت: از نسخه → (توضیح فارسی، تابع مهاجرت)
MIGRATIONS: Dict[int, Tuple[str, Callable[[sqlite3.Connection], None]]] = {
    1: ("افزودن دفتر خدمات و هزینه‌ها", _migrate_1_to_2),
    2: ("افزودن قیمت فروش پیشفروش", _migrate_2_to_3),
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
                      "cash_entries"):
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
            self.conn.executescript(SCHEMA)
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
            for table in ("products", "invoices", "cash_entries", "adjust"))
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
    "SCHEMA", "SCHEMA_VERSION", "CASH_ENTRIES_TABLE", "CASH_ENTRIES_INDEXES",
    "MIGRATIONS", "MigrationError", "DataTooNewError", "Database", "add_column_if_missing",
    "migration_chain", "data_dir", "default_db_path", "backups_dir", "list_backups",
    "inspect_db", "data_info_text",
]
