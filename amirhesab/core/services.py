"""منطق اصلی برنامه (بدون هیچ وابستگی به رابط کاربری).

همهٔ محاسبه‌های انبار و سود اینجا انجام می‌شود تا هم رابط کاربری ساده بماند و هم
بتوان با تست‌های خودکار درستی‌شان را ثابت کرد.
"""

from __future__ import annotations

import csv
import datetime as _dt
import shutil
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

from .. import VERSION
from . import jalali, security
from .db import (DEFAULT_WAREHOUSE_NAME, SCHEMA_VERSION, Database, backups_dir,
                 normalize_key)
from .ptext import (clean_display_name, format_num, normalize, normalize_name_key,
                    to_latin_digits)
from .search import find_by_norm, has_exact, search_products

SETTING_DEFAULTS = {
    "shop_name": "فروشگاه موبایل امیر",
    # مشخصات تماس فروشگاه روی سربرگ فاکتور چاپی (خالی = چاپ نشدن)
    "shop_phone": "",
    "shop_address": "",
    # ظاهر برنامه: حالت رنگی و ضریب بزرگ‌نمایی متن
    "theme_mode": "light",
    "ui_scale": "1",
    "fa_digits": "1",          # نمایش اعداد فارسی
    "low_stock": "2",          # آستانهٔ هشدار کم‌موجودی
    # پشتیبان خودکار هنگام بستن برنامه: مسیر خالی = پوشهٔ backups پیش‌فرض
    "backup_on_close": "1",
    "backup_dir": "",
    "sound_startup": "1",
    "sound_shutdown": "1",
    # نمایش موبایلی روی شبکهٔ محلی (فقط خواندنی)
    "lan_enabled": "0",
    "lan_port": "8765",
    "lan_token": "",
}

# روش ارزش‌گذاری انبار (مثل ERPNext): میانگین متحرک یا اولین ورود، اولین خروج
VALUATION_METHODS = {"moving": "میانگین متحرک", "fifo": "اولین ورود، اولین خروج"}
DEFAULT_VALUATION = "moving"


CASH_KINDS = {"expense": "هزینه", "service": "خدمت"}

# ---------------------------------------------------------------- طرف حساب‌ها
PARTY_KINDS = {"customer": "مشتری", "supplier": "تأمین‌کننده",
               "both": "مشتری و تأمین‌کننده"}
PAYMENT_METHODS = {"cash": "نقدی", "card": "کارت‌خوان",
                   "transfer": "کارت به کارت / حواله", "cheque": "چک",
                   "other": "سایر"}
PAYMENT_SOURCES = {"invoice": "همراه فاکتور", "receive": "دریافت از مشتری",
                   "pay": "پرداخت به تأمین‌کننده",
                   "pay_customer": "پرداخت به مشتری",
                   "deposit": "واریز به صندوق",
                   "withdraw": "برداشت از صندوق", "settled": "تسویهٔ قبلی",
                   "return": "تسویهٔ برگشت کالا",
                   "cheque": "وصول چک",
                   "manual": "ثبت دستی"}

# دسته‌های پیشنهادی؛ کاربر هر عنوان دیگری هم می‌تواند بنویسد
EXPENSE_CATEGORIES = ("اجاره", "آب و برق و گاز", "تلفن و اینترنت", "حقوق و دستمزد",
                      "حمل و نقل", "لوازم مصرفی", "تعمیرات مغازه", "تبلیغات و بنر",
                      "مالیات و عوارض", "کارمزد بانکی", "سایر")
SERVICE_CATEGORIES = ("تعمیرات و تعویض قطعه", "نصب و راه‌اندازی", "فلش و نرم‌افزار",
                      "مشاوره و راهنمایی", "کمیسیون و کارمزد", "آموزش", "سایر")


def categories_for(kind: str) -> tuple:
    return EXPENSE_CATEGORIES if kind == "expense" else SERVICE_CATEGORIES


# ---------------------------------------------------------------- شمارهٔ اسناد
# پیش‌شمارهٔ اسناد: خرید، فروش، هزینه و خدمت — هر نوع شماره‌گذاری جداگانه دارد
INVOICE_PREFIXES = {"buy": "خرید", "sell": "فروش", "expense": "هزینه",
                    "service": "خدمت", "sell_return": "برگشت‌فروش",
                    "buy_return": "برگشت‌خرید"}

# جدولی که هر نوع سند در آن ذخیره می‌شود؛ ستون شمارهٔ اسناد برگشتی جداست.
_INVOICE_TABLES = {"buy": "invoices", "sell": "invoices",
                   "expense": "cash_entries", "service": "cash_entries",
                   "sell_return": "returns", "buy_return": "returns"}
_NUMBER_COLUMNS = {"returns": "return_no"}

RETURN_KINDS = {"sell_return": "برگشت از فروش", "buy_return": "برگشت از خرید"}
CHEQUE_STATUSES = {"open": "در جریان", "cleared": "وصول شد",
                   "returned": "برگشتی", "canceled": "ابطال"}


class StoreError(Exception):
    """خطای منطقی قابل نمایش به کاربر."""


class DuplicateProduct(StoreError):
    pass


class InsufficientStock(StoreError):
    def __init__(self, details: List[Dict[str, Any]]):
        self.details = details
        names = "، ".join(f"{d['name']} (موجودی {d['stock']}، درخواست {d['qty']})"
                          for d in details)
        super().__init__("موجودی انبار کافی نیست: " + names)


class DuplicateWarehouse(StoreError):
    pass


class WarehouseInUse(StoreError):
    pass


class Store:
    """دسترسی یکجا به داده‌ها و محاسبه‌ها."""

    def __init__(self, db_path: str | Path | None = None, auto_backup: bool = True,
                 auto_repair: bool = True):
        self.db = Database(db_path)
        self._products: Optional[List[Dict[str, Any]]] = None
        self._settings: Dict[str, str] = {}
        if auto_backup:
            try:
                self.db.auto_backup()
            except Exception:      # پشتیبان‌گیری نباید جلوی باز شدن برنامه را بگیرد
                pass
        if auto_repair:
            try:
                if self.consistency_check():
                    self.recalc_all()
                # سود فروش‌های ثبت‌شده هم اگر با دفتر خرید نمی‌خواند، یک‌بار
                # هماهنگ می‌شود (مثلاً بعد از ارتقا از نسخهٔ قبل).
                if self.sale_cost_drift():
                    self.sync_sale_costs()
            except Exception:
                pass
        # اولین اجرا: حساب پیش‌فرض مدیر اصلی (admin / 1111) ساخته می‌شود و
        # برنامه در اولین ورود، کاربر را مجبور به عوض کردن آن می‌کند.
        try:
            self.ensure_default_admin()
        except Exception:      # نباید جلوی باز شدن برنامه را بگیرد
            pass

    def close(self):
        self.db.close()

    # ------------------------------------------------------------ تراکنش
    def _x(self, sql: str, params=()):
        """اجرای یک دستور داخل تراکنش (بدون commit خودکار)."""
        return self.db.conn.execute(sql, params)

    @contextmanager
    def _tx(self):
        """تراکنش نوشتن + پاک کردن حافظهٔ کالاها در هر حالت.

        داخل تراکنش، مقادیر هنوز commit نشده دیده می‌شوند؛ اگر خطایی رخ دهد و
        تراکنش برگردد، حافظه هم باید خالی شود تا مقدار «ثبت‌نشده» در برنامه
        نماند.
        """
        try:
            with self.db.transaction():
                yield
        finally:
            self._invalidate()

    # -------------------------------------------------- شمارهٔ خودکار اسناد
    @staticmethod
    def _format_invoice_no(kind: str, jy: int, seq: int) -> str:
        return f"{INVOICE_PREFIXES.get(kind, kind)}-{int(jy)}-{int(seq):04d}"

    def _next_seq_key(self, kind: str, jy: int) -> str:
        return f"invoice_seq_{kind}_{int(jy)}"

    def peek_invoice_no(self, kind: str, jy: int) -> str:
        """شماره‌ای که سند بعدی این نوع می‌گیرد (فقط برای نمایش در فرم)."""
        key = self._next_seq_key(kind, jy)
        try:
            seq = int(self.db.meta_value(key, 0) or 0)
        except (TypeError, ValueError):
            seq = 0
        return self._format_invoice_no(kind, jy, seq + 1)

    def _allocate_invoice_no(self, kind: str, jy: int) -> str:
        """شمارهٔ یکتای بعدی برای این نوع سند (داخل تراکنش جاری).

        شمارنده در meta نگه داشته می‌شود، پس حتی اگر سندی حذف شود شماره‌اش
        دوباره به سند جدید داده نمی‌شود و هیچ‌وقت شمارهٔ تکراری پیش نمی‌آید.
        """
        table = _INVOICE_TABLES.get(kind)
        if not table:
            raise StoreError("نوع سند نامعتبر است.")
        key = self._next_seq_key(kind, jy)
        try:
            seq = int(self.db.meta_value(key, 0) or 0)
        except (TypeError, ValueError):
            seq = 0
        number_column = _NUMBER_COLUMNS.get(table, "invoice_no")
        while True:
            seq += 1
            candidate = self._format_invoice_no(kind, jy, seq)
            row = self._x(f"SELECT 1 FROM {table} WHERE {number_column}=?",
                          (candidate,)).fetchone()
            if not row:
                break
        self._x("INSERT INTO meta(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(seq)))
        return candidate

    def invoice_numbers(self, kind: str, limit: int = 5) -> List[str]:
        """آخرین شماره‌های صادرشدهٔ یک نوع سند (برای نمایش در تنظیمات)."""
        table = _INVOICE_TABLES.get(kind)
        if not table:
            return []
        number_column = _NUMBER_COLUMNS.get(table, "invoice_no")
        rows = self.db.query(
            f"SELECT {number_column} AS no FROM {table} WHERE {number_column}<>'' "
            "ORDER BY id DESC LIMIT ?", (int(limit),))
        return [str(r["no"]) for r in rows]

    # ------------------------------------------------------------ تنظیمات
    def setting(self, key: str, default: str | None = None) -> str:
        if key not in self._settings:
            row = self.db.one("SELECT value FROM meta WHERE key=?", (key,))
            self._settings[key] = row[0] if row else SETTING_DEFAULTS.get(key, default)
        value = self._settings.get(key)
        return SETTING_DEFAULTS.get(key, default) if value is None else value

    def set_setting(self, key: str, value: str) -> None:
        self._settings[key] = str(value)
        self.db.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)),
        )

    def reset_to_defaults(self) -> Path:
        """همهٔ داده‌های برنامه را به حالت کارخانه بازمی‌گرداند.

        پیش از پاک‌سازی یک پشتیبان کامل گرفته می‌شود؛ بعد همهٔ جدول‌های داده
        (کالا، فاکتور، طرف حساب، پرداخت، صندوق، انبار و تنظیمات) خالی و
        ساختار و انبار پیش‌فرض دوباره ساخته می‌شوند. مسیر فایل پشتیبان برگردانده
        می‌شود تا کاربر بداند در صورت پشیمانی از کجا می‌تواند بازگرداند.
        """
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        # پشتیبان کنار خود فایل اطلاعات (نه در مسیر پیش‌فرض) تا در تست و در
        # نصب‌های با مسیر سفارشی همیشه همان داده‌ای باشد که پاک می‌شود.
        backup_dir = self.db.path.parent / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup = backup_dir / f"amirhesab-before-reset-{stamp}.db"
        self.db.backup_to(backup)

        conn = self.db.conn
        tables = [str(row[0]) for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%'")]
        # خاموش کردن موقت کلیدهای خارجی تا پاک‌سازی همهٔ جدول‌ها مستقل از
        # ترتیب و بدون خطای ارجاع انجام شود.
        conn.execute("PRAGMA foreign_keys=OFF")
        try:
            with self.db.transaction():
                for table in tables:
                    safe_table = table.replace('"', '""')
                    conn.execute(f'DELETE FROM "{safe_table}"')
                if conn.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' "
                        "AND name='sqlite_sequence'").fetchone():
                    conn.execute("DELETE FROM sqlite_sequence")
                now = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                for key, value in (("schema_version", SCHEMA_VERSION),
                                   ("app_version", VERSION),
                                   ("data_created_at", now)):
                    conn.execute(
                        "INSERT INTO meta(key, value) VALUES(?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (key, str(value)))
                conn.execute(
                    "INSERT INTO warehouses(name, norm, is_default) VALUES(?, ?, 1)",
                    (DEFAULT_WAREHOUSE_NAME, normalize_key(DEFAULT_WAREHOUSE_NAME)))
        finally:
            conn.execute("PRAGMA foreign_keys=ON")
            self._settings = {}
            self._invalidate()
        return backup

    def shop_name(self) -> str:
        return self.setting("shop_name") or ""

    def shop_logo_path(self) -> Optional[Path]:
        """مسیر لوگوی بارگذاری‌شدهٔ فروشگاه؛ اگر تنظیم نشده باشد ``None``."""
        raw = str(self.setting("shop_logo", "") or "").strip()
        if not raw:
            return None
        path = Path(raw)
        if not path.is_absolute():
            path = self.db_path().parent / path
        return path if path.is_file() else None

    def set_shop_logo(self, source: str | Path) -> Path:
        """ذخیرهٔ لوگوی فروشگاه کنار فایل اطلاعات و برگرداندن مسیر آن."""
        source = Path(source)
        if not source.is_file():
            raise StoreError("فایل لوگو پیدا نشد.")
        ext = source.suffix.lower() or ".png"
        if ext not in (".png", ".jpg", ".jpeg", ".bmp", ".webp"):
            raise StoreError("فقط تصویر PNG، JPG، BMP یا WEBP پذیرفته می‌شود.")
        target = self.db_path().parent / f"shop-logo{ext}"
        try:
            for old in self.db_path().parent.glob("shop-logo.*"):
                if old != target:
                    old.unlink(missing_ok=True)
            shutil.copyfile(source, target)
        except OSError as exc:
            raise StoreError(f"ذخیرهٔ لوگو ممکن نشد: {exc}") from exc
        self.set_setting("shop_logo", target.name)
        return target

    def clear_shop_logo(self) -> None:
        """برداشتن لوگوی سفارشی و برگشت به لوگوی پیش‌فرض برنامه."""
        self.set_setting("shop_logo", "")
        try:
            for old in self.db_path().parent.glob("shop-logo.*"):
                old.unlink(missing_ok=True)
        except OSError:
            pass

    def shop_phone(self) -> str:
        """شمارهٔ تماس فروشگاه برای سربرگ فاکتور (خالی = نمایش داده نشود)."""
        return str(self.setting("shop_phone", "") or "").strip()

    def shop_address(self) -> str:
        """نشانی فروشگاه برای سربرگ فاکتور (خالی = نمایش داده نشود)."""
        return str(self.setting("shop_address", "") or "").strip()

    def use_fa_digits(self) -> bool:
        return self.setting("fa_digits", "1") == "1"

    def low_stock(self) -> int:
        try:
            return int(self.setting("low_stock", "2") or 2)
        except ValueError:
            return 2

    # ------------------------------------------------------------ انبارها
    def warehouses(self, include_archived: bool = False) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM warehouses"
        if not include_archived:
            sql += " WHERE archived=0"
        sql += " ORDER BY is_default DESC, name"
        return [dict(r) for r in self.db.query(sql)]

    def warehouse(self, wid: int) -> Optional[Dict[str, Any]]:
        row = self.db.one("SELECT * FROM warehouses WHERE id=?", (int(wid),))
        return dict(row) if row else None

    def default_warehouse(self) -> Dict[str, Any]:
        row = self.db.one("SELECT * FROM warehouses WHERE is_default=1")
        if row:
            return dict(row)
        row = self.db.one("SELECT * FROM warehouses ORDER BY id LIMIT 1")
        if row:
            return dict(row)
        # آخرین راه: ساخت انبار پیش‌فرض (فقط اگر واقعاً هیچ انباری نباشد)
        wid = self.save_warehouse("انبار اصلی", set_default=True)
        return dict(self.db.one("SELECT * FROM warehouses WHERE id=?", (wid,)))

    def default_warehouse_id(self) -> int:
        return int(self.default_warehouse()["id"])

    def resolve_warehouse_id(self, warehouse_id: Optional[int] = None) -> int:
        """تبدیل ورودی اختیاری به شناسهٔ انبار معتبر؛ None یعنی انبار پیش‌فرض."""
        if warehouse_id is None:
            return self.default_warehouse_id()
        row = self.db.one("SELECT id FROM warehouses WHERE id=?", (int(warehouse_id),))
        if not row:
            raise StoreError("انبار انتخاب‌شده پیدا نشد.")
        return int(warehouse_id)

    def save_warehouse(self, name: str, note: str = "", wid: Optional[int] = None,
                       set_default: bool = False) -> int:
        """ساخت یا ویرایش انبار؛ نام تکراری و خالی قابل قبول نیست."""
        display = clean_display_name(name)
        if not display:
            raise StoreError("نام انبار نمی‌تواند خالی باشد.")
        key = normalize_key(display)
        clash = self.db.one("SELECT id, name FROM warehouses WHERE norm=? AND id IS NOT ?",
                            (key, wid))
        if clash:
            raise DuplicateWarehouse(f"انبار دیگری با همین نام ثبت شده است: «{clash['name']}»")
        with self.db.transaction():
            if wid:
                self.db.conn.execute(
                    "UPDATE warehouses SET name=?, norm=?, note=? WHERE id=?",
                    (display, key, note.strip(), int(wid)))
            else:
                cur = self.db.conn.execute(
                    "INSERT INTO warehouses(name, norm, note) VALUES(?, ?, ?)",
                    (display, key, note.strip()))
                wid = int(cur.lastrowid)
            if set_default or not self.db.conn.execute(
                    "SELECT 1 FROM warehouses WHERE is_default=1 LIMIT 1").fetchone():
                self.db.conn.execute("UPDATE warehouses SET is_default=0")
                self.db.conn.execute("UPDATE warehouses SET is_default=1 WHERE id=?",
                                     (int(wid),))
        return int(wid)

    def set_warehouse_archived(self, wid: int, archived: bool) -> None:
        """آرشیو کردن انبار (حذف نمی‌شود؛ فقط از انتخاب کنار می‌رود)."""
        row = self.warehouse(int(wid))
        if not row:
            raise StoreError("انبار پیدا نشد.")
        if archived and row["is_default"]:
            raise StoreError("انبار پیش‌فرض را نمی‌توان آرشیو کرد؛ اول انبار دیگری را "
                             "پیش‌فرض کنید.")
        self.db.execute("UPDATE warehouses SET archived=? WHERE id=?",
                        (1 if archived else 0, int(wid)))

    def delete_warehouse(self, wid: int) -> None:
        """حذف انبار — فقط اگر هیچ گردشی نداشته باشد (مثل حذف کالا)."""
        row = self.warehouse(int(wid))
        if not row:
            raise StoreError("انبار پیدا نشد.")
        if row["is_default"]:
            raise StoreError("انبار پیش‌فرض را نمی‌توان حذف کرد.")
        used = int(self.db.value(
            "SELECT COUNT(*) FROM movements WHERE warehouse_id=?", (int(wid),), 0))
        if used:
            raise WarehouseInUse(
                f"انبار «{row['name']}» در {self.fmt_qty(used)} گردش انبار استفاده شده و "
                "حذفش سابقهٔ فروش و سود را خراب می‌کند.\n\n"
                "به‌جای حذف، «آرشیو» کنید تا از انتخاب‌ها کنار برود ولی سابقه بماند.")
        with self.db.transaction():
            self.db.conn.execute("DELETE FROM warehouse_stock WHERE warehouse_id=?",
                                 (int(wid),))
            self.db.conn.execute("DELETE FROM warehouses WHERE id=?", (int(wid),))

    @staticmethod
    def fmt_qty(value: int) -> str:
        """عدد با جداکنندهٔ هزارگان (برای متن پیام‌ها؛ مثل بقیهٔ برنامه)."""
        return format_num(value)

    def set_default_warehouse(self, wid: int) -> None:
        row = self.warehouse(int(wid))
        if not row:
            raise StoreError("انبار پیدا نشد.")
        with self.db.transaction():
            self.db.conn.execute("UPDATE warehouses SET is_default=0")
            self.db.conn.execute("UPDATE warehouses SET is_default=1 WHERE id=?",
                                 (int(wid),))

    def stock_in_warehouse(self, product_id: int, warehouse_id: int) -> Dict[str, Any]:
        """موجودی و بهای تمام‌شدهٔ یک کالا در یک انبار (از خلاصهٔ warehouse_stock)."""
        row = self.db.one(
            "SELECT qty, avg_cost, value FROM warehouse_stock "
            "WHERE product_id=? AND warehouse_id=?",
            (int(product_id), int(warehouse_id)))
        if not row:
            return {"qty": 0, "avg_cost": 0, "value": 0}
        return {"qty": int(row["qty"]), "avg_cost": int(row["avg_cost"]),
                "value": int(row["value"])}

    def warehouse_stock_rows(self, warehouse_id: Optional[int] = None,
                             include_archived: bool = False) -> List[Dict[str, Any]]:
        """فهرست کالاها با موجودی یک انبار (یا جمع همهٔ انبارها اگر None باشد)."""
        archived_sql = "" if include_archived else " AND p.archived=0"
        if warehouse_id is None:
            rows = self.db.query(
                "SELECT p.*, p.id AS product_id, p.stock AS qty, "
                "       p.avg_cost AS unit_cost, (p.stock * p.avg_cost) AS stock_value "
                "FROM products p WHERE 1=1" + archived_sql + " ORDER BY p.name")
        else:
            rows = self.db.query(
                "SELECT p.*, p.id AS product_id, COALESCE(w.qty, 0) AS qty, "
                "       COALESCE(w.avg_cost, 0) AS unit_cost, "
                "       COALESCE(w.value, 0) AS stock_value "
                "FROM products p LEFT JOIN warehouse_stock w "
                "  ON w.product_id=p.id AND w.warehouse_id=?"
                " WHERE 1=1" + archived_sql + " ORDER BY p.name",
                (int(warehouse_id),))
        return [dict(r) for r in rows]

    def reorder_report(self, warehouse_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """کالاهایی که موجودی‌شان به حد سفارش رسیده یا از آن کمتر است.

        حد سفارش روی کالا (products.reorder_level) ثبت می‌شود و موجودیِ همان
        انبار (یا جمع انبارها) با آن مقایسه می‌شود.
        """
        rows = self.warehouse_stock_rows(warehouse_id=warehouse_id)
        return [r for r in rows
                if int(r.get("reorder_level") or 0) > 0 and int(r["qty"]) <= int(r["reorder_level"])]

    def set_reorder_level(self, product_id: int, level: int) -> None:
        level = max(0, int(level or 0))
        self.db.execute("UPDATE products SET reorder_level=? WHERE id=?",
                        (level, int(product_id)))
        self._invalidate()

    def set_valuation_method(self, product_id: int, method: str) -> None:
        """روش ارزش‌گذاری انبار یک کالا (میانگین متحرک یا FIFO)."""
        method = (method or DEFAULT_VALUATION).strip().lower()
        if method not in VALUATION_METHODS:
            raise StoreError("روش ارزش‌گذاری باید «میانگین متحرک» یا «FIFO» باشد.")
        self.db.execute("UPDATE products SET valuation_method=? WHERE id=?",
                        (method, int(product_id)))
        self._invalidate()

    def warehouse_summary(self) -> List[Dict[str, Any]]:
        """خلاصهٔ هر انبار: تعداد کالا، تعداد کل، ارزش کل."""
        out = []
        for wh in self.warehouses(include_archived=True):
            row = self.db.one(
                "SELECT COUNT(*) AS items, COALESCE(SUM(qty), 0) AS qty, "
                "       COALESCE(SUM(value), 0) AS value "
                "FROM warehouse_stock WHERE warehouse_id=?",
                (int(wh["id"]),))
            d = dict(wh)
            d.update({"items": int(row["items"]), "qty": int(row["qty"]),
                      "value": int(row["value"])})
            out.append(d)
        return out

    def cardex(self, product_id: int, warehouse_id: Optional[int] = None,
               limit: int = 500) -> List[Dict[str, Any]]:
        """کاردکس یک کالا (در یک انبار یا همهٔ انبارها) با ماندهٔ جاری."""
        sql = ("SELECT m.*, i.kind AS inv_kind, i.party AS party, "
               "       t.id AS transfer_id, "
               "       CASE WHEN t.out_adjust_id = m.adjust_id THEN 'out' "
               "            WHEN t.in_adjust_id = m.adjust_id THEN 'in' END AS transfer_dir "
               "FROM movements m "
               "LEFT JOIN invoices i ON i.id = m.invoice_id "
               "LEFT JOIN stock_transfers t "
               "       ON m.adjust_id IN (t.out_adjust_id, t.in_adjust_id) "
               "WHERE m.product_id=?")
        params: List[Any] = [int(product_id)]
        if warehouse_id is not None:
            sql += " AND m.warehouse_id=?"
            params.append(int(warehouse_id))
        sql += " ORDER BY m.id"
        rows = self.db.query(sql, tuple(params))
        out: List[Dict[str, Any]] = []
        balance = 0
        for m in rows:
            qty = int(m["qty_delta"])
            balance += qty
            kind = m["kind"]
            if kind == "adjust" and m["transfer_id"]:
                kind = "transfer_out" if m["transfer_dir"] == "out" else "transfer_in"
            out.append({
                "jdate": m["jdate"], "kind": kind, "qty": qty,
                "unit_price": int(m["unit_price"] or 0),
                "unit_cost": int(m["unit_cost"] or 0),
                "warehouse_id": int(m["warehouse_id"] or 1),
                "party": m["party"] or "", "note": m["note"] or "",
                "transfer_id": m["transfer_id"], "balance": balance,
            })
        return out[-limit:]

    def movement_totals(self, product_id: int,
                        warehouse_id: Optional[int] = None) -> Dict[str, Any]:
        """جمع گردش یک کالا: تعداد/مبلغ خرید، تعداد/مبلغ فروش، سود و آخرین خرید.

        برخلاف ``cardex`` که فهرست نمایشی و محدود می‌دهد، این جمع‌ها روی همهٔ
        دفتر گردش حساب می‌شوند تا فهرست بلندتر از سقف نمایش، آمار را کم نکند.
        سود فروش از قیمت خریدی حساب می‌شود که همان لحظهٔ فروش قفل شده است.
        """
        sql = ("SELECT COALESCE(SUM(CASE WHEN kind='buy' THEN qty_delta END), 0) AS buy_qty, "
               "       COALESCE(SUM(CASE WHEN kind='buy' THEN qty_delta * unit_price END), 0) "
               "                AS buy_value, "
               "       COALESCE(SUM(CASE WHEN kind='sell' THEN -qty_delta END), 0) AS sell_qty, "
               "       COALESCE(SUM(CASE WHEN kind='sell' THEN -qty_delta * unit_price END), 0) "
               "                AS sell_value, "
               "       COALESCE(SUM(CASE WHEN kind='sell' THEN -qty_delta * unit_cost END), 0) "
               "                AS sell_cost "
               "FROM movements WHERE product_id=?")
        params: List[Any] = [int(product_id)]
        if warehouse_id is not None:
            sql += " AND warehouse_id=?"
            params.append(int(warehouse_id))
        row = self.db.one(sql, tuple(params)) or {}
        buy_qty = int(row["buy_qty"] or 0)
        buy_value = int(row["buy_value"] or 0)
        sell_qty = int(row["sell_qty"] or 0)
        sell_value = int(row["sell_value"] or 0)
        sell_cost = int(row["sell_cost"] or 0)
        last_sql = ("SELECT unit_price FROM movements WHERE product_id=? AND kind='buy'"
                    + (" AND warehouse_id=?" if warehouse_id is not None else "")
                    + " ORDER BY id DESC LIMIT 1")
        last = self.db.one(last_sql, tuple(params))
        return {"buy_qty": buy_qty, "buy_value": buy_value,
                "buy_avg": int(round(buy_value / buy_qty)) if buy_qty else 0,
                "sell_qty": sell_qty, "sell_value": sell_value,
                "sell_cost": sell_cost, "profit": sell_value - sell_cost,
                "last_buy": int(last["unit_price"] or 0) if last else 0}

    # ------------------------------------------------------------ مغایرت‌گیری
    def reconcile_preview(self, warehouse_id: int) -> List[Dict[str, Any]]:
        """موجودی دفتری هر کالا در یک انبار — برای شمارش فیزیکی."""
        # کالاهای با موجودی صفر هم می‌آیند تا اگر در شمارش پیدا شدند، بتوان
        # موجودی‌شان را از صفر اضافه کرد.
        rows = self.db.query(
            "SELECT p.id AS product_id, p.name AS name, p.unit AS unit, "
            "       COALESCE(w.qty, 0) AS ledger_qty, COALESCE(w.avg_cost, 0) AS unit_cost "
            "FROM products p LEFT JOIN warehouse_stock w "
            "  ON w.product_id=p.id AND w.warehouse_id=? "
            "WHERE p.archived=0 ORDER BY p.name",
            (int(warehouse_id),))
        return [dict(r) for r in rows]

    def post_reconcile(self, warehouse_id: int, counts: Dict[int, int],
                       jy: Optional[int] = None, jm: Optional[int] = None,
                       jd: Optional[int] = None, note: str = "") -> Dict[str, Any]:
        """ثبت نتیجهٔ شمارش انبار: اختلاف هر کالا به‌صورت یک گردش «adjust" ثبت می‌شود.

        counts: نگاشت product_id → تعداد شمارش‌شدهٔ واقعی. کالاهایی که در counts
        نیایند دست‌نخورده می‌مانند (یعنی شمارش نشده‌اند).
        """
        wid = self.resolve_warehouse_id(warehouse_id)
        if not counts:
            raise StoreError("هیچ شمارشی ثبت نشده است.")
        if jy is None or jm is None or jd is None:
            jy, jm, jd = jalali.today()
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)

        prepared: List[Dict[str, Any]] = []
        for pid_raw, counted_raw in counts.items():
            pid = int(pid_raw)
            counted = int(counted_raw)
            prod = self.product(pid)
            if not prod:
                raise StoreError("کالای انتخاب‌شده در انبار پیدا نشد.")
            ledger = int(self.stock_in_warehouse(pid, wid)["qty"])
            diff = counted - ledger
            if diff == 0:
                continue
            wh_cost = int(self.stock_in_warehouse(pid, wid)["avg_cost"] or 0)
            prepared.append({"product_id": pid, "name": prod["name"],
                             "ledger_qty": ledger, "counted_qty": counted,
                             "diff": diff,
                             "unit_cost": wh_cost or int(prod["avg_cost"] or 0)})
        if not prepared:
            return {"changed": False, "lines": 0, "warehouse_id": wid,
                    "jdate": jdate, "total_diff_value": 0}

        total_diff_value = 0
        with self._tx():
            cur = self._x(
                "INSERT INTO reconcile(warehouse_id, gdate, jdate, jyear, jmonth, note) "
                "VALUES(?, ?, ?, ?, ?, ?)",
                (wid, gdate, jdate, jy, jm, note.strip()))
            rec_id = int(cur.lastrowid)
            for row in prepared:
                cur = self._x(
                    "INSERT INTO adjust(product_id, qty_delta, unit_cost, gdate, jdate, "
                    "jyear, jmonth, note, warehouse_id) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (row["product_id"], row["diff"], row["unit_cost"], gdate, jdate,
                     jy, jm, f"مغایرت‌گیری {jdate}", wid))
                adjust_id = int(cur.lastrowid)
                self._x(
                    "INSERT INTO movements(product_id, kind, qty_delta, unit_price, unit_cost, "
                    "gdate, jdate, jyear, jmonth, adjust_id, note, warehouse_id) "
                    "VALUES(?, 'adjust', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (row["product_id"], row["diff"], row["unit_cost"], row["unit_cost"],
                     gdate, jdate, jy, jm, adjust_id, f"مغایرت‌گیری {jdate}", wid))
                self._x(
                    "INSERT INTO reconcile_lines(reconcile_id, product_id, ledger_qty, "
                    "counted_qty, diff, unit_cost, adjust_id) VALUES(?, ?, ?, ?, ?, ?, ?)",
                    (rec_id, row["product_id"], row["ledger_qty"], row["counted_qty"],
                     row["diff"], row["unit_cost"], adjust_id))
                total_diff_value += row["diff"] * row["unit_cost"]
                self._recalc_with(row["product_id"])
            # شمارش انبار می‌تواند لایه‌های بهای تمام‌شدهٔ FIFO را عوض کند
            self._sync_sale_profits_in_tx({int(r["product_id"]) for r in prepared})
        return {"changed": True, "reconcile_id": rec_id, "lines": len(prepared),
                "warehouse_id": wid, "jdate": jdate, "total_diff_value": total_diff_value}

    def reconcile_history(self, warehouse_id: Optional[int] = None,
                          limit: int = 50) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM reconcile"
        params: List[Any] = []
        if warehouse_id is not None:
            sql += " WHERE warehouse_id=?"
            params.append(int(warehouse_id))
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(int(limit))
        out = []
        for r in self.db.query(sql, tuple(params)):
            d = dict(r)
            d["lines"] = int(self.db.value(
                "SELECT COUNT(*) FROM reconcile_lines WHERE reconcile_id=?",
                (int(r["id"]),), 0))
            d["diff_qty"] = int(self.db.value(
                "SELECT COALESCE(SUM(diff), 0) FROM reconcile_lines WHERE reconcile_id=?",
                (int(r["id"]),), 0))
            out.append(d)
        return out

    # ------------------------------------------------------------ انتقال بین انبارها
    def transfer_stock(self, product_id: int, from_warehouse_id: int,
                       to_warehouse_id: int, qty: int,
                       jy: Optional[int] = None, jm: Optional[int] = None,
                       jd: Optional[int] = None, note: str = "") -> Dict[str, Any]:
        """انتقال کالا از یک انبار به انبار دیگر.

        هر انتقال دو گردش «adjust» می‌سازد: خروج از مبدأ و ورود به مقصد. مبلغ
        انتقال همان بهای تمام‌شدهٔ همان لحظهٔ مبدأ است، پس ارزش کل انبارها
        تغییر نمی‌کند؛ فقط بین دو انبار جابه‌جا می‌شود. دو گردش در یک تراکنش
        نوشته می‌شوند تا هرگز نصفه‌کاره نمانند.
        """
        prod = self.product(int(product_id))
        if not prod:
            raise StoreError("کالا پیدا نشد.")
        qty = int(qty or 0)
        if qty <= 0:
            raise StoreError("تعداد انتقال باید بزرگ‌تر از صفر باشد.")
        from_id = self.resolve_warehouse_id(from_warehouse_id)
        to_id = self.resolve_warehouse_id(to_warehouse_id)
        if from_id == to_id:
            raise StoreError("انبار مبدأ و مقصد نباید یکی باشند.")
        source_qty = int(self.stock_in_warehouse(int(product_id), from_id)["qty"])
        if source_qty < qty:
            raise InsufficientStock([{"name": prod["name"], "qty": qty,
                                      "stock": source_qty}])
        if jy is None or jm is None or jd is None:
            jy, jm, jd = jalali.today()
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)
        unit_cost = self.unit_cost_for_sale(int(product_id), from_id, qty)
        from_name = (self.warehouse(from_id) or {}).get("name", "")
        to_name = (self.warehouse(to_id) or {}).get("name", "")
        out_note = f"انتقال به «{to_name}»"
        in_note = f"انتقال از «{from_name}»"
        with self._tx():
            cur = self._x(
                "INSERT INTO adjust(product_id, qty_delta, unit_cost, gdate, jdate, "
                "jyear, jmonth, note, warehouse_id) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (int(product_id), -qty, unit_cost, gdate, jdate, jy, jm, out_note, from_id))
            out_adjust_id = int(cur.lastrowid)
            self._x(
                "INSERT INTO movements(product_id, kind, qty_delta, unit_price, unit_cost, "
                "gdate, jdate, jyear, jmonth, adjust_id, note, warehouse_id) "
                "VALUES(?, 'adjust', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (int(product_id), -qty, unit_cost, unit_cost, gdate, jdate, jy, jm,
                 out_adjust_id, out_note, from_id))
            cur = self._x(
                "INSERT INTO adjust(product_id, qty_delta, unit_cost, gdate, jdate, "
                "jyear, jmonth, note, warehouse_id) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (int(product_id), qty, unit_cost, gdate, jdate, jy, jm, in_note, to_id))
            in_adjust_id = int(cur.lastrowid)
            self._x(
                "INSERT INTO movements(product_id, kind, qty_delta, unit_price, unit_cost, "
                "gdate, jdate, jyear, jmonth, adjust_id, note, warehouse_id) "
                "VALUES(?, 'adjust', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (int(product_id), qty, unit_cost, unit_cost, gdate, jdate, jy, jm,
                 in_adjust_id, in_note, to_id))
            cur = self._x(
                "INSERT INTO stock_transfers(product_id, from_warehouse_id, "
                "to_warehouse_id, qty, unit_cost, gdate, jdate, jyear, jmonth, note, "
                "out_adjust_id, in_adjust_id) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (int(product_id), from_id, to_id, qty, unit_cost, gdate, jdate, jy, jm,
                 note.strip(), out_adjust_id, in_adjust_id))
            transfer_id = int(cur.lastrowid)
            self._recalc_with(int(product_id))
            # انتقال، موجودی و لایه‌های بهای هر دو انبار را عوض می‌کند
            self._sync_sale_profits_in_tx({int(product_id)})
        return {"transfer_id": transfer_id, "product": prod["name"], "qty": qty,
                "unit_cost": unit_cost, "value": qty * unit_cost,
                "from_warehouse_id": from_id, "to_warehouse_id": to_id,
                "from_name": from_name, "to_name": to_name, "jdate": jdate,
                "stock_in_source": source_qty - qty}

    def transfer_history(self, product_id: Optional[int] = None,
                         warehouse_id: Optional[int] = None,
                         limit: int = 100) -> List[Dict[str, Any]]:
        """تاریخچهٔ انتقال‌ها (برای نمایش در کاردکس/گزارش)."""
        sql = ("SELECT t.*, p.name AS product_name, fw.name AS from_name, "
               "       tw.name AS to_name FROM stock_transfers t "
               "JOIN products p ON p.id=t.product_id "
               "JOIN warehouses fw ON fw.id=t.from_warehouse_id "
               "JOIN warehouses tw ON tw.id=t.to_warehouse_id WHERE 1=1")
        params: List[Any] = []
        if product_id is not None:
            sql += " AND t.product_id=?"
            params.append(int(product_id))
        if warehouse_id is not None:
            sql += " AND (t.from_warehouse_id=? OR t.to_warehouse_id=?)"
            params.extend([int(warehouse_id), int(warehouse_id)])
        sql += " ORDER BY t.id DESC LIMIT ?"
        params.append(int(limit))
        return [dict(r) for r in self.db.query(sql, tuple(params))]

    # ------------------------------------------------------------ موجودی راکد
    def aging_report(self, days: int = 90,
                     warehouse_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """کالاهای دارای موجودی که مدت‌ها هیچ گردشی نداشته‌اند (سرمایهٔ راکد).

        خروجی به تفکیک (انبار، کالا) است تا معلوم باشد کدام انبار خوابیده؛
        مرتب‌سازی از قدیمی‌ترین گردش به جدیدترین.
        """
        days = max(1, int(days or 90))
        try:
            cutoff = (_dt.date.today() - _dt.timedelta(days=days)).isoformat()
        except OverflowError:
            cutoff = ""
        sql = ("SELECT w.product_id, w.warehouse_id, wh.name AS warehouse_name, "
               "       p.name, p.brand, p.unit, w.qty, w.avg_cost, w.value, "
               "       (SELECT MAX(m.gdate) FROM movements m "
               "         WHERE m.product_id=w.product_id "
               "           AND m.warehouse_id=w.warehouse_id) AS last_move "
               "FROM warehouse_stock w "
               "JOIN products p ON p.id=w.product_id "
               "JOIN warehouses wh ON wh.id=w.warehouse_id "
               "WHERE w.qty>0 AND p.archived=0")
        params: List[Any] = []
        if warehouse_id is not None:
            sql += " AND w.warehouse_id=?"
            params.append(int(warehouse_id))
        sql += " ORDER BY w.value DESC"
        out: List[Dict[str, Any]] = []
        today = _dt.date.today()
        for row in self.db.query(sql, tuple(params)):
            d = dict(row)
            last_iso = str(d.get("last_move") or "")
            idle = None
            if last_iso:
                if last_iso >= cutoff:
                    continue
                try:
                    idle = (today - _dt.date.fromisoformat(last_iso)).days
                except ValueError:
                    idle = None
            d["days_idle"] = idle
            if last_iso:
                try:
                    jy, jm, jd = jalali.to_jalali(jalali.parse_g(last_iso))
                    d["last_jdate"] = jalali.format_j(jy, jm, jd)
                except Exception:
                    d["last_jdate"] = last_iso
            else:
                d["last_jdate"] = ""
            out.append(d)
        out.sort(key=lambda r: (-(r["days_idle"] or 0), -int(r["value"] or 0)))
        return out

    # ------------------------------------------------------------ طرف حساب‌ها
    def party_summary(self, kind: Optional[str] = None) -> List[Dict[str, Any]]:
        """خلاصهٔ خرید/فروش هر طرف حساب (تأمین‌کننده یا خریدار)."""
        sql = ("SELECT party, kind, COUNT(*) AS invoices, "
               "       COALESCE(SUM(total), 0) AS total, MAX(gdate) AS last_gdate "
               "FROM invoices WHERE party<>''")
        params: List[Any] = []
        if kind in ("buy", "sell"):
            sql += " AND kind=?"
            params.append(kind)
        sql += " GROUP BY party, kind ORDER BY total DESC, party"
        out = []
        for row in self.db.query(sql, tuple(params)):
            d = dict(row)
            d["kind_label"] = "خرید" if d["kind"] == "buy" else "فروش"
            last = str(d.get("last_gdate") or "")
            if last:
                try:
                    jy, jm, jd = jalali.to_jalali(jalali.parse_g(last))
                    d["last_jdate"] = jalali.format_j(jy, jm, jd)
                except Exception:
                    d["last_jdate"] = last
            else:
                d["last_jdate"] = ""
            out.append(d)
        return out

    # ------------------------------------------------------------ طرف حساب‌ها
    @staticmethod
    def _party_kind_from_invoice(kind: str) -> str:
        return "customer" if kind == "sell" else "supplier"

    @staticmethod
    def _clean_party_name(name: str) -> str:
        """نام طرف حساب را تمیز می‌کند ولی نیم‌فاصله (ZWNJ) را نگه می‌دارد."""
        return " ".join(str(name or "").split()).strip()

    def _ensure_party(self, name: str, kind: str) -> Optional[int]:
        """ساخت طرف حساب در صورت نبودن (داخل تراکنش جاری)."""
        display = self._clean_party_name(name)
        if not display:
            return None
        norm = normalize_key(display)
        row = self._x("SELECT id, kind FROM parties WHERE norm=?", (norm,)).fetchone()
        if row:
            current = str(row["kind"])
            if kind in ("customer", "supplier") and current not in (kind, "both"):
                # یک نام هم خریدار است و هم فروشنده؛ هر دو نقش را نگه می‌داریم.
                self._x("UPDATE parties SET kind='both' WHERE id=?", (int(row["id"]),))
            return int(row["id"])
        cur = self._x("INSERT INTO parties(name, norm, kind) VALUES(?, ?, ?)",
                      (display, norm, kind if kind in PARTY_KINDS else "both"))
        return int(cur.lastrowid)

    def party(self, party_id: int) -> Optional[Dict[str, Any]]:
        row = self.db.one("SELECT * FROM parties WHERE id=?", (int(party_id),))
        if not row:
            return None
        d = dict(row)
        d["kind_label"] = PARTY_KINDS.get(d["kind"], d["kind"])
        return d

    def party_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        norm = normalize_key(self._clean_party_name(name))
        if not norm:
            return None
        row = self.db.one("SELECT * FROM parties WHERE norm=?", (norm,))
        if not row:
            return None
        d = dict(row)
        d["kind_label"] = PARTY_KINDS.get(d["kind"], d["kind"])
        return d

    def parties(self, kind: Optional[str] = None, text: str = "",
                include_archived: bool = False,
                group: Optional[str] = None) -> List[Dict[str, Any]]:
        """فهرست طرف حساب‌ها با فیلتر نوع و جست‌وجو."""
        sql = "SELECT * FROM parties WHERE 1=1"
        params: List[Any] = []
        if not include_archived:
            sql += " AND archived=0"
        if kind in ("customer", "supplier"):
            sql += " AND kind IN (?, 'both')"
            params.append(kind)
        sql += " ORDER BY name"
        rows = [dict(r) for r in self.db.query(sql, tuple(params))]
        needle = normalize(text)
        if needle:
            rows = [r for r in rows
                    if needle in normalize(r["name"])
                    or needle in normalize(r["phone"])]
        if group:
            rows = [r for r in rows if str(r.get("party_group") or "") == str(group)]
        for row in rows:
            row["kind_label"] = PARTY_KINDS.get(row["kind"], row["kind"])
        return rows

    def party_groups(self) -> List[str]:
        """گروه‌های تعریف‌شدهٔ طرف حساب‌ها (برای فیلتر و گزارش)."""
        rows = self.db.query(
            "SELECT DISTINCT party_group FROM parties WHERE TRIM(party_group)<>'' "
            "ORDER BY party_group")
        return [str(r["party_group"]) for r in rows]

    def save_party(self, name: str, kind: str = "both", phone: str = "",
                   address: str = "", note: str = "", opening_balance: int = 0,
                   party_id: Optional[int] = None,
                   party_group: str = "") -> Dict[str, Any]:
        """ساخت یا ویرایش طرف حساب؛ با تغییر نام، سابقه هم به نام تازه می‌رود."""
        display = self._clean_party_name(name)
        if not display:
            raise StoreError("نام طرف حساب نمی‌تواند خالی باشد.")
        if kind not in PARTY_KINDS:
            raise StoreError("نوع طرف حساب باید مشتری، تأمین‌کننده یا هر دو باشد.")
        norm = normalize_key(display)
        try:
            opening = int(opening_balance or 0)
        except (TypeError, ValueError):
            raise StoreError("ماندهٔ اولیه باید عدد باشد.")
        clash = self.db.one("SELECT id FROM parties WHERE norm=? AND id IS NOT ?",
                            (norm, party_id))
        if clash:
            raise StoreError(f"طرف حساب دیگری با همین نام وجود دارد: «{display}»")
        with self._tx():
            if party_id:
                old = self._x("SELECT * FROM parties WHERE id=?", (int(party_id),)).fetchone()
                if not old:
                    raise StoreError("طرف حساب پیدا نشد.")
                old_norm = str(old["norm"])
                self._x(
                    "UPDATE parties SET name=?, norm=?, kind=?, phone=?, address=?, "
                    "note=?, party_group=?, opening_balance=? WHERE id=?",
                    (display, norm, kind, phone.strip(), address.strip(), note.strip(),
                     party_group.strip(), opening, int(party_id)))
                if old_norm != norm:
                    # نام تازه در همهٔ سندهای قبلی هم نوشته می‌شود تا صورت‌حساب
                    # و فهرست بدهکاران یکپارچه بماند.
                    self._x("UPDATE invoices SET party=?, party_norm=? WHERE party_norm=?",
                            (display, norm, old_norm))
                    self._x("UPDATE payments SET party=?, party_norm=? WHERE party_norm=?",
                            (display, norm, old_norm))
                    self._x("UPDATE cash_entries SET party=?, party_norm=? "
                            "WHERE party_norm=?", (display, norm, old_norm))
                    self._x("UPDATE cash_entries SET party=? WHERE party=?",
                            (display, str(old["name"])))
                result_id = int(party_id)
            else:
                cur = self._x(
                    "INSERT INTO parties(name, norm, kind, phone, address, note, "
                    "party_group, opening_balance) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                    (display, norm, kind, phone.strip(), address.strip(), note.strip(),
                     party_group.strip(), opening))
                result_id = int(cur.lastrowid)
        return self.party(result_id) or {}

    def set_party_archived(self, party_id: int, archived: bool) -> None:
        self.db.execute("UPDATE parties SET archived=? WHERE id=?",
                        (1 if archived else 0, int(party_id)))

    def party_usage(self, party_id: int) -> int:
        """تعداد سند/پرداخت/هزینهٔ ثبت‌شده برای یک طرف حساب."""
        row = self.party(party_id)
        if not row:
            return 0
        norm = str(row["norm"])
        return (int(self.db.value("SELECT COUNT(*) FROM invoices WHERE party_norm=?",
                                  (norm,), 0))
                + int(self.db.value("SELECT COUNT(*) FROM payments WHERE party_norm=?",
                                    (norm,), 0))
                + int(self.db.value("SELECT COUNT(*) FROM cash_entries WHERE party_norm=?",
                                    (norm,), 0)))

    def delete_party(self, party_id: int) -> None:
        """حذف طرف حساب فقط وقتی هیچ سابقه‌ای ندارد؛ وگرنه آرشیو می‌شود."""
        row = self.party(party_id)
        if not row:
            raise StoreError("طرف حساب پیدا نشد.")
        norm = str(row["norm"])
        used = (int(self.db.value("SELECT COUNT(*) FROM invoices WHERE party_norm=?",
                                  (norm,), 0))
                + int(self.db.value("SELECT COUNT(*) FROM payments WHERE party_norm=?",
                                    (norm,), 0))
                + int(self.db.value("SELECT COUNT(*) FROM cash_entries WHERE party_norm=?",
                                    (norm,), 0)))
        if used:
            raise StoreError(
                f"«{row['name']}» {used} سابقهٔ فاکتور/پرداخت دارد و حذفش گردش حساب را "
                "خراب می‌کند.\n\nاگر دیگر با او کار نمی‌کنی، دکمهٔ «آرشیو» را بزن؛ "
                "از فهرست کنار می‌رود ولی سابقه‌اش محفوظ می‌ماند.")
        self.db.execute("DELETE FROM parties WHERE id=?", (int(party_id),))

    def party_balances(self, kind: Optional[str] = None, text: str = "",
                       only: Optional[str] = None) -> List[Dict[str, Any]]:
        """ماندهٔ همهٔ طرف حساب‌ها: مثبت = از او طلب داریم، منفی = بدهکاریم."""
        inv = [dict(r) for r in self.db.query(
            "SELECT party, party_norm, kind, total, gdate FROM invoices")]
        pays = [dict(r) for r in self.db.query(
            "SELECT party, party_norm, direction, amount, gdate FROM payments")]
        # خدمت‌هایی که بخشی از مبلغشان نقداً دریافت نشده: باقی‌مانده به حساب
        # طرف حساب اضافه می‌شود، پس در مانده هم باید دیده شود.
        services = [dict(r) for r in self.db.query(
            "SELECT party, party_norm, amount, cash_amount, gdate FROM cash_entries "
            "WHERE kind='service' AND TRIM(party)<>''")]
        # هزینه‌هایی که کامل پرداخت نشده‌اند: باقی‌‌مانده بدهی ما به طرف حساب است.
        expense_dues = [dict(r) for r in self.db.query(
            "SELECT party, party_norm, amount, cash_amount, gdate FROM cash_entries "
            "WHERE kind='expense' AND TRIM(party)<>'' AND amount > cash_amount")]
        returns = [dict(r) for r in self.db.query(
            "SELECT party, party_norm, kind, total, gdate FROM returns")]
        data: Dict[str, Dict[str, Any]] = {}

        def slot(norm: str, name: str) -> Dict[str, Any]:
            row = data.get(norm)
            if row is None:
                row = {"norm": norm, "name": name, "phone": "", "address": "",
                       "kind": "both", "opening_balance": 0, "sell": 0, "buy": 0,
                       "paid_in": 0, "paid_out": 0, "invoice_count": 0,
                       "payment_count": 0, "service_due": 0, "service_count": 0,
                       "expense_due": 0, "expense_count": 0,
                       "sell_return": 0, "buy_return": 0, "return_count": 0,
                       "last_gdate": "", "archived": 0}
                data[norm] = row
            elif name and (not row["name"] or len(name) > len(row["name"])):
                row["name"] = name
            return row

        for row in self.parties(include_archived=True):
            item = slot(str(row["norm"]), str(row["name"]))
            item.update({"phone": row["phone"], "address": row["address"],
                         "kind": row["kind"], "opening_balance": int(row["opening_balance"]),
                         "archived": int(row["archived"]), "party_id": int(row["id"])})
        for row in inv:
            name = self._clean_party_name(row["party"])
            norm = str(row["party_norm"] or "") or normalize_key(name)
            if not norm:
                continue
            item = slot(norm, name)
            if row["kind"] == "sell":
                item["sell"] += int(row["total"] or 0)
                inv_kind = "customer"
            else:
                item["buy"] += int(row["total"] or 0)
                inv_kind = "supplier"
            item["invoice_count"] += 1
            if item.get("inferred_kind") and item["inferred_kind"] != inv_kind:
                item["inferred_kind"] = "both"
            else:
                item.setdefault("inferred_kind", inv_kind)
            item["last_gdate"] = max(str(item["last_gdate"] or ""), str(row["gdate"] or ""))
        for row in pays:
            name = self._clean_party_name(row["party"])
            norm = str(row["party_norm"] or "") or normalize_key(name)
            if not norm:
                continue
            item = slot(norm, name)
            if row["direction"] == "in":
                item["paid_in"] += int(row["amount"] or 0)
            else:
                item["paid_out"] += int(row["amount"] or 0)
            item["payment_count"] += 1
            item["last_gdate"] = max(str(item["last_gdate"] or ""), str(row["gdate"] or ""))
        for row in services:
            name = self._clean_party_name(row["party"])
            norm = str(row["party_norm"] or "") or normalize_key(name)
            if not norm:
                continue
            item = slot(norm, name)
            due = int(row["amount"] or 0) - int(row["cash_amount"] or 0)
            item["service_due"] = int(item["service_due"]) + due
            item["service_count"] = int(item["service_count"]) + 1
            item.setdefault("inferred_kind", "customer")
            item["last_gdate"] = max(str(item["last_gdate"] or ""), str(row["gdate"] or ""))
        for row in expense_dues:
            name = self._clean_party_name(row["party"])
            norm = str(row["party_norm"] or "") or normalize_key(name)
            if not norm:
                continue
            item = slot(norm, name)
            due = int(row["amount"] or 0) - int(row["cash_amount"] or 0)
            item["expense_due"] = int(item["expense_due"]) + due
            item["expense_count"] = int(item["expense_count"]) + 1
            item.setdefault("inferred_kind", "supplier")
            item["last_gdate"] = max(str(item["last_gdate"] or ""), str(row["gdate"] or ""))
        for row in returns:
            name = self._clean_party_name(row["party"])
            norm = str(row["party_norm"] or "") or normalize_key(name)
            if not norm:
                continue
            item = slot(norm, name)
            amount = int(row["total"] or 0)
            if row["kind"] == "sell_return":
                item["sell_return"] += amount
                inferred = "customer"
            else:
                item["buy_return"] += amount
                inferred = "supplier"
            item["return_count"] += 1
            if item.get("inferred_kind") and item["inferred_kind"] != inferred:
                item["inferred_kind"] = "both"
            else:
                item.setdefault("inferred_kind", inferred)
            item["last_gdate"] = max(str(item["last_gdate"] or ""), str(row["gdate"] or ""))

        out: List[Dict[str, Any]] = []
        for norm, item in data.items():
            balance = (int(item["opening_balance"]) + int(item["sell"])
                       - int(item["buy"]) - int(item["paid_in"]) + int(item["paid_out"])
                       + int(item.get("service_due") or 0)
                       - int(item.get("expense_due") or 0)
                       - int(item.get("sell_return") or 0)
                       + int(item.get("buy_return") or 0))
            item["balance"] = balance
            item["receivable"] = max(balance, 0)
            item["payable"] = max(-balance, 0)
            if not item.get("party_id"):
                item["kind"] = item.get("inferred_kind") or "both"
            item["kind_label"] = PARTY_KINDS.get(str(item["kind"]), str(item["kind"]))
            last = str(item["last_gdate"] or "")
            item["last_jdate"] = self._jdate_of_iso(last)
            out.append(item)
        if kind in ("customer", "supplier"):
            out = [r for r in out if r["kind"] in (kind, "both")]
        if only == "receivable":
            out = [r for r in out if int(r["balance"]) > 0]
        elif only == "payable":
            out = [r for r in out if int(r["balance"]) < 0]
        elif only == "settled":
            out = [r for r in out if int(r["balance"]) == 0]
        needle = normalize(text)
        if needle:
            out = [r for r in out if needle in normalize(r["name"])
                   or needle in normalize(r.get("phone", ""))]
        out.sort(key=lambda r: (-abs(int(r["balance"])), normalize(r["name"])))
        return out

    @staticmethod
    def _jdate_of_iso(gdate: str) -> str:
        text = str(gdate or "")
        if not text:
            return ""
        try:
            jy, jm, jd = jalali.to_jalali(jalali.parse_g(text))
            return jalali.format_j(jy, jm, jd)
        except Exception:
            return text

    def party_balance(self, name: str) -> int:
        norm = normalize_key(self._clean_party_name(name))
        for row in self.party_balances():
            if row["norm"] == norm:
                return int(row["balance"])
        return 0

    def receivables_total(self) -> int:
        return sum(int(r["balance"]) for r in self.party_balances()
                   if int(r["balance"]) > 0)

    def payables_total(self) -> int:
        return sum(-int(r["balance"]) for r in self.party_balances()
                   if int(r["balance"]) < 0)

    def party_balance_before(self, name: str, gdate: str,
                             invoice_id: Optional[int] = None) -> int:
        """ماندهٔ طرف حساب پیش از یک تاریخ (برای «بدهی قبلی» در سربرگ فاکتور).

        اگر شناسهٔ فاکتور داده شود، فاکتورهای زودتر از همان فاکتور در همان روز
        هم حساب می‌شوند تا ترتیب چند فاکتور یک‌روزه درست بماند.
        """
        display = self._clean_party_name(name)
        norm = normalize_key(display)
        if not norm:
            return 0
        row = self.party_by_name(display) or {}
        total = int(row.get("opening_balance") or 0)
        total += int(self.db.value(
            "SELECT COALESCE(SUM(CASE WHEN kind='sell' THEN total ELSE -total END), 0) "
            "FROM invoices WHERE party_norm=? AND gdate<?", (norm, gdate), 0))
        if invoice_id:
            total += int(self.db.value(
                "SELECT COALESCE(SUM(CASE WHEN kind='sell' THEN total ELSE -total END), 0) "
                "FROM invoices WHERE party_norm=? AND gdate=? AND id<?",
                (norm, gdate, int(invoice_id)), 0))
        total += int(self.db.value(
            "SELECT COALESCE(SUM(CASE WHEN direction='in' THEN -amount ELSE amount END), 0) "
            "FROM payments WHERE party_norm=? AND gdate<?", (norm, gdate), 0))
        total += int(self.db.value(
            "SELECT COALESCE(SUM(amount - cash_amount), 0) FROM cash_entries "
            "WHERE kind='service' AND party_norm=? AND gdate<?", (norm, gdate), 0))
        # هزینهٔ نسیه: باقی‌ماندهٔ پرداخت‌نشده بدهیِ ما به طرف حساب است.
        total -= int(self.db.value(
            "SELECT COALESCE(SUM(amount - cash_amount), 0) FROM cash_entries "
            "WHERE kind='expense' AND party_norm=? AND gdate<?", (norm, gdate), 0))
        total += int(self.db.value(
            "SELECT COALESCE(SUM(CASE WHEN kind='buy_return' THEN total ELSE -total END), 0) "
            "FROM returns WHERE party_norm=? AND gdate<?", (norm, gdate), 0))
        return total

    def party_balance_after(self, name: str, gdate: str) -> int:
        """ماندهٔ طرف حساب در پایان همان روزِ یک سند (با احتساب خودِ سند).

        برای چاپ فاکتور برگشت لازم است: مشتری بعد از برگشت کالا چقدر بدهکار یا
        بستانکار مانده. سندهای همان روز هم حساب می‌شوند تا عدد پایدار بماند و
        با ثبت سندهای بعدی عوض نشود.
        """
        text = str(gdate or "").strip()
        if not text:
            return self.party_balance(name)
        try:
            day = _dt.date.fromisoformat(text)
        except ValueError:
            return self.party_balance(name)
        next_day = (day + _dt.timedelta(days=1)).isoformat()
        return self.party_balance_before(name, next_day)

    def party_ledger(self, name: str, from_iso: Optional[str] = None,
                     to_iso: Optional[str] = None) -> Dict[str, Any]:
        """صورت‌حساب و گردش حساب یک مشتری/تأمین‌کننده با ماندهٔ شناور."""
        display = self._clean_party_name(name)
        norm = normalize_key(display)
        party_row = self.party_by_name(display) or {}
        opening = int(party_row.get("opening_balance") or 0)
        if not party_row and not norm:
            return {"party": {}, "opening": 0, "closing": 0, "rows": [],
                    "debit_total": 0, "credit_total": 0, "from_iso": from_iso,
                    "to_iso": to_iso, "label": ""}
        if not display:
            display = str(party_row.get("name") or "")

        params: List[Any] = [norm]
        prior = opening
        if from_iso:
            prior += int(self.db.value(
                "SELECT COALESCE(SUM(CASE WHEN kind='sell' THEN total ELSE -total END), 0) "
                "FROM invoices WHERE party_norm=? AND gdate<?", (norm, from_iso), 0))
            prior += int(self.db.value(
                "SELECT COALESCE(SUM(CASE WHEN direction='in' THEN -amount ELSE amount END), 0) "
                "FROM payments WHERE party_norm=? AND gdate<?", (norm, from_iso), 0))
            # باقی‌ماندهٔ خدمت‌های نسیهٔ قبل از بازه هم باید در ماندهٔ ابتدای
            # صورت‌حساب بیاید؛ قبلاً فقط فاکتور و پرداخت حساب می‌شد و مانده
            # ابتدای بازه کمتر از واقعیت بود.
            prior += int(self.db.value(
                "SELECT COALESCE(SUM(amount - cash_amount), 0) FROM cash_entries "
                "WHERE kind='service' AND party_norm=? AND gdate<?",
                (norm, from_iso), 0))
            prior -= int(self.db.value(
                "SELECT COALESCE(SUM(amount - cash_amount), 0) FROM cash_entries "
                "WHERE kind='expense' AND party_norm=? AND gdate<?",
                (norm, from_iso), 0))
            prior += int(self.db.value(
                "SELECT COALESCE(SUM(CASE WHEN kind='buy_return' THEN total ELSE -total END), 0) "
                "FROM returns WHERE party_norm=? AND gdate<?", (norm, from_iso), 0))

        entries: List[Dict[str, Any]] = []
        invoice_sql = ("SELECT id, kind, total, discount, shipping, paid, gdate, jdate, "
                       "invoice_no, note FROM invoices WHERE party_norm=?")
        inv_params: List[Any] = [norm]
        if from_iso:
            invoice_sql += " AND gdate>=?"
            inv_params.append(from_iso)
        if to_iso:
            invoice_sql += " AND gdate<=?"
            inv_params.append(to_iso)
        invoice_rows = self.db.query(invoice_sql, tuple(inv_params))
        items_map = self._invoice_items_map([int(r["id"]) for r in invoice_rows])
        for row in invoice_rows:
            is_sell = row["kind"] == "sell"
            amount = int(row["total"] or 0)
            invoice_id = int(row["id"])
            entries.append({
                "gdate": str(row["gdate"] or ""), "jdate": str(row["jdate"] or ""),
                "kind": "invoice", "kind_label": "فاکتور فروش" if is_sell else "فاکتور خرید",
                "title": (("فروش" if is_sell else "خرید") + " — شمارهٔ "
                          + str(row["invoice_no"] or "—")),
                "ref": str(row["invoice_no"] or ""),
                "debit": amount if is_sell else 0,
                "credit": 0 if is_sell else amount,
                "note": str(row["note"] or ""), "invoice_id": invoice_id,
                "discount": int(row["discount"] or 0),
                "shipping": int(row["shipping"] or 0),
                "paid": int(row["paid"] or 0),
                "items": items_map.get(invoice_id, []),
            })

        return_sql = ("SELECT id, kind, total, refund, gdate, jdate, return_no, note "
                      "FROM returns WHERE party_norm=?")
        return_params: List[Any] = [norm]
        if from_iso:
            return_sql += " AND gdate>=?"
            return_params.append(from_iso)
        if to_iso:
            return_sql += " AND gdate<=?"
            return_params.append(to_iso)
        return_rows = self.db.query(return_sql, tuple(return_params))
        return_items = self._return_items_map([int(r["id"]) for r in return_rows])
        for row in return_rows:
            is_sell_return = row["kind"] == "sell_return"
            amount = int(row["total"] or 0)
            refund = int(row["refund"] or 0)
            bits = [RETURN_KINDS.get(str(row["kind"]), "برگشت")]
            if refund:
                bits.append(f"تسویهٔ نقدی {format_num(refund, fa=False)}")
            if row["note"]:
                bits.append(str(row["note"]))
            entries.append({
                "gdate": str(row["gdate"] or ""), "jdate": str(row["jdate"] or ""),
                "kind": "return",
                "kind_label": RETURN_KINDS.get(str(row["kind"]), "برگشت"),
                "title": (("برگشت از فروش" if is_sell_return else "برگشت از خرید")
                          + " — شمارهٔ " + str(row["return_no"] or "—")),
                "ref": str(row["return_no"] or ""),
                "debit": 0 if is_sell_return else amount,
                "credit": amount if is_sell_return else 0,
                "note": " — ".join(bits),
                "return_id": int(row["id"]),
                "refund": refund,
                "items": return_items.get(int(row["id"]), []),
            })

        pay_sql = ("SELECT id, direction, amount, gdate, jdate, source, method, "
                   "invoice_no, note, invoice_id FROM payments WHERE party_norm=?")
        pay_params: List[Any] = [norm]
        if from_iso:
            pay_sql += " AND gdate>=?"
            pay_params.append(from_iso)
        if to_iso:
            pay_sql += " AND gdate<=?"
            pay_params.append(to_iso)
        for row in self.db.query(pay_sql, tuple(pay_params)):
            amount = int(row["amount"] or 0)
            source = str(row["source"] or "manual")
            label = PAYMENT_SOURCES.get(source, "پرداخت")
            if source == "settled":
                label = "تسویهٔ قبلی"
            elif source == "pay" and str(party_row.get("kind") or "") == "customer":
                # سندهای قدیمیِ پرداخت به مشتری با عنوان تأمین‌کننده چاپ نشوند.
                label = PAYMENT_SOURCES["pay_customer"]
            is_in = row["direction"] == "in"
            entries.append({
                "gdate": str(row["gdate"] or ""), "jdate": str(row["jdate"] or ""),
                "kind": "payment", "kind_label": label,
                "title": label + (f" — {row['invoice_no']}" if row["invoice_no"] else ""),
                "ref": str(row["invoice_no"] or ""),
                "debit": 0 if is_in else amount,
                "credit": amount if is_in else 0,
                "note": str(row["note"] or ""),
                "method": PAYMENT_METHODS.get(str(row["method"] or "cash"), ""),
                "payment_id": int(row["id"]),
            })

        # خدمت‌هایی که برای همین طرف حساب انجام شده‌اند: مبلغ خدمت بدهکار او
        # می‌شود (طلب ما) و مبلغی که نقداً دریافت شده بستانکار؛ پس باقی‌ماندهٔ
        # خدمت به حسابش اضافه می‌ماند.
        service_sql = ("SELECT id, title, category, amount, cash_amount, gdate, jdate, "
                       "invoice_no, note FROM cash_entries "
                       "WHERE kind='service' AND party_norm=?")
        svc_params: List[Any] = [norm]
        if from_iso:
            service_sql += " AND gdate>=?"
            svc_params.append(from_iso)
        if to_iso:
            service_sql += " AND gdate<=?"
            svc_params.append(to_iso)
        for row in self.db.query(service_sql, tuple(svc_params)):
            amount = int(row["amount"] or 0)
            received = int(row["cash_amount"] or 0)
            bits = [f"مبلغ خدمت {format_num(amount, fa=False)}"]
            if received != amount:
                bits.append(f"دریافت نقدی {format_num(received, fa=False)}")
                bits.append("باقی‌مانه به حساب اضافه شد")
            if row["category"]:
                bits.append(str(row["category"]))
            if row["note"]:
                bits.append(str(row["note"]))
            entries.append({
                "gdate": str(row["gdate"] or ""), "jdate": str(row["jdate"] or ""),
                "kind": "service", "kind_label": "خدمت",
                "title": ("خدمت — " + str(row["title"] or "")
                          + (f" — شمارهٔ سند {row['invoice_no']}" if row["invoice_no"] else "")),
                "ref": str(row["invoice_no"] or ""),
                "debit": amount, "credit": received,
                "note": " — ".join(bits),
                "user_note": str(row["note"] or ""),
                "cash_id": int(row["id"]),
                "service_amount": amount, "received": received,
                "items": [],
            })

        # هزینه‌های نسیه: مبلغ هزینه بستانکار طرف حساب و پرداختی نقدی بدهکار او
        # می‌شود؛ پس باقی‌ماندهٔ پرداخت‌نشده در ماندهٔ حساب (منفی = بدهی ما)
        # دیده می‌شود.
        expense_sql = ("SELECT id, title, category, amount, cash_amount, gdate, jdate, "
                       "invoice_no, note FROM cash_entries "
                       "WHERE kind='expense' AND party_norm=? AND amount > cash_amount")
        exp_params: List[Any] = [norm]
        if from_iso:
            expense_sql += " AND gdate>=?"
            exp_params.append(from_iso)
        if to_iso:
            expense_sql += " AND gdate<=?"
            exp_params.append(to_iso)
        for row in self.db.query(expense_sql, tuple(exp_params)):
            amount = int(row["amount"] or 0)
            paid = int(row["cash_amount"] or 0)
            bits = [f"مبلغ هزینه {format_num(amount, fa=False)}",
                    f"پرداخت نقدی {format_num(paid, fa=False)}",
                    f"باقی‌مانده {format_num(amount - paid, fa=False)}"]
            if row["category"]:
                bits.append(str(row["category"]))
            if row["note"]:
                bits.append(str(row["note"]))
            entries.append({
                "gdate": str(row["gdate"] or ""), "jdate": str(row["jdate"] or ""),
                "kind": "expense", "kind_label": "هزینه",
                "title": ("هزینه — " + str(row["title"] or "")
                          + (f" — شمارهٔ سند {row['invoice_no']}" if row["invoice_no"] else "")),
                "ref": str(row["invoice_no"] or ""),
                "debit": paid, "credit": amount,
                "note": " — ".join(bits),
                "user_note": str(row["note"] or ""),
                "cash_id": int(row["id"]),
                "items": [],
            })

        entries.sort(key=lambda r: (r["gdate"], 0 if r["kind"] == "invoice" else 1,
                                    int(r.get("invoice_id") or r.get("payment_id")
                                        or r.get("cash_id") or 0)))
        running = prior
        debit_total = 0
        credit_total = 0
        for entry in entries:
            debit_total += int(entry["debit"])
            credit_total += int(entry["credit"])
            running += int(entry["debit"]) - int(entry["credit"])
            entry["balance"] = running
        label = ("از این طرف حساب طلب داریم" if running > 0 else
                 ("به این طرف حساب بدهکاریم" if running < 0 else "تسویه است"))
        party_info = party_row or {"name": display, "norm": norm, "kind": "both",
                                  "kind_label": "طرف حساب"}
        if party_info and not party_info.get("kind_label"):
            party_info = dict(party_info)
            party_info["kind_label"] = PARTY_KINDS.get(party_info.get("kind", "both"),
                                                       "طرف حساب")
        invoice_total = sum(int(e["debit"]) + int(e["credit"]) for e in entries
                            if e["kind"] == "invoice")
        service_total = sum(int(e["debit"]) for e in entries if e["kind"] == "service")
        return_total = sum(int(e["debit"]) + int(e["credit"]) for e in entries
                           if e["kind"] == "return")
        receipt_total = sum(int(e["credit"]) for e in entries
                            if e["kind"] in ("payment", "service"))
        payment_total = sum(int(e["debit"]) for e in entries if e["kind"] == "payment")
        return {"party": party_info, "opening": prior, "closing": running,
                "rows": entries, "debit_total": debit_total, "credit_total": credit_total,
                "from_iso": from_iso, "to_iso": to_iso, "label": label,
                "invoice_total": invoice_total, "service_total": service_total,
                "return_total": return_total,
                "receipt_total": receipt_total, "payment_total": payment_total}

    def _return_items_map(self, return_ids: Sequence[int]) \
            -> Dict[int, List[Dict[str, Any]]]:
        """اقلام هر سند برگشت (برای گردش حساب و چاپ)."""
        ids = [int(i) for i in return_ids]
        if not ids:
            return {}
        marks = ",".join("?" for _ in ids)
        rows = self.db.query(
            "SELECT l.return_id, l.qty, l.unit_price, l.total, p.name AS product_name "
            "FROM return_lines l JOIN products p ON p.id=l.product_id "
            f"WHERE l.return_id IN ({marks}) ORDER BY l.id", tuple(ids))
        out: Dict[int, List[Dict[str, Any]]] = {}
        for row in rows:
            out.setdefault(int(row["return_id"]), []).append({
                "product_name": str(row["product_name"] or ""),
                "qty": int(row["qty"] or 0),
                "unit_price": int(row["unit_price"] or 0),
                "total": int(row["total"] or 0),
            })
        return out

    def _invoice_items_map(self, invoice_ids: Sequence[int]) \
            -> Dict[int, List[Dict[str, Any]]]:
        """اقلام هر فاکتور (برای گردش حساب و چاپ صورت‌حساب)."""
        ids = [int(i) for i in invoice_ids]
        if not ids:
            return {}
        marks = ",".join("?" for _ in ids)
        rows = self.db.query(
            "SELECT l.invoice_id, l.qty, l.unit_price, l.total, p.name AS product_name "
            "FROM invoice_lines l JOIN products p ON p.id=l.product_id "
            f"WHERE l.invoice_id IN ({marks}) ORDER BY l.id", tuple(ids))
        out: Dict[int, List[Dict[str, Any]]] = {}
        for row in rows:
            out.setdefault(int(row["invoice_id"]), []).append({
                "product_name": str(row["product_name"] or ""),
                "qty": int(row["qty"] or 0),
                "unit_price": int(row["unit_price"] or 0),
                "total": int(row["total"] or 0),
            })
        return out

    # ------------------------------------------------------------ پرداخت‌ها
    def _allocate_payment_no(self, direction: str, jy: int) -> str:
        """شمارهٔ یکتای دریافت/پرداخت (داخل تراکنش جاری)."""
        key = f"payment_seq_{direction}_{int(jy)}"
        try:
            seq = int(self.db.meta_value(key, 0) or 0)
        except (TypeError, ValueError):
            seq = 0
        prefix = "دریافت" if direction == "in" else "پرداخت"
        while True:
            seq += 1
            candidate = f"{prefix}-{int(jy)}-{seq:04d}"
            if not self._x("SELECT 1 FROM payments WHERE invoice_no=?", (candidate,)).fetchone():
                break
        self._x("INSERT INTO meta(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(seq)))
        return candidate

    def invoice_paid(self, invoice_id: int) -> int:
        return int(self.db.value(
            "SELECT COALESCE(SUM(amount), 0) FROM payments WHERE invoice_id=?",
            (int(invoice_id),), 0))

    def invoice_remaining(self, invoice_id: int) -> int:
        inv = self.invoice(invoice_id)
        if not inv:
            return 0
        return max(int(inv["total"]) - self.invoice_paid(invoice_id), 0)

    def _sync_invoice_paid(self, invoice_id: int) -> None:
        self._x("UPDATE invoices SET paid=(SELECT COALESCE(SUM(amount), 0) FROM payments "
                "WHERE invoice_id=?) WHERE id=?", (int(invoice_id), int(invoice_id)))

    def add_payment(self, direction: str, amount: int, jy: int, jm: int, jd: int,
                    party: str = "", invoice_id: Optional[int] = None,
                    method: str = "cash", note: str = "", source: str = "manual",
                    cash_effect: int = 1, invoice_no: str = "",
                    party_kind: Optional[str] = None) -> Dict[str, Any]:
        """ثبت دریافت از مشتری، پرداخت به مشتری/تأمین‌کننده یا واریز/برداشت صندوق."""
        direction = (direction or "").strip()
        if direction not in ("in", "out"):
            raise StoreError("نوع پرداخت باید دریافت یا پرداخت باشد.")
        try:
            value = int(amount or 0)
        except (TypeError, ValueError):
            raise StoreError("مبلغ باید عدد باشد.")
        if value <= 0:
            raise StoreError("مبلغ باید بزرگ‌تر از صفر باشد.")
        if method not in PAYMENT_METHODS:
            method = "cash"
        if source not in PAYMENT_SOURCES:
            source = "manual"
        inv = None
        if invoice_id:
            inv = self.invoice(int(invoice_id))
            if not inv:
                raise StoreError("فاکتور مورد نظر پیدا نشد.")
            expected = "in" if inv["kind"] == "sell" else "out"
            if expected != direction:
                raise StoreError("نوع پرداخت با نوع فاکتور هم‌خوان نیست.")
            remaining = self.invoice_remaining(int(invoice_id))
            if value > remaining:
                raise StoreError(
                    f"ماندهٔ این فاکتور {format_num(remaining, fa=False)} تومان است؛ "
                    "مبلغ بیشتری نمی‌توان به همین فاکتور نسبت داد. برای پیش‌پرداخت، "
                    "پرداخت را بدون انتخاب فاکتور ثبت کنید.")
            if not party:
                party = str(inv.get("party") or "")
        party = self._clean_party_name(party)
        if not party and source in ("receive", "pay", "pay_customer"):
            raise StoreError("نام طرف حساب را وارد کنید.")
        if inv:
            invoice_party = self._clean_party_name(inv.get("party") or "")
            if invoice_party and normalize_key(party) != normalize_key(invoice_party):
                raise StoreError(
                    "این پرداخت باید به حساب همان طرف حساب فاکتور «"
                    f"{invoice_party}» ثبت شود.")
            party_kind = "customer" if inv["kind"] == "sell" else "supplier"
        else:
            if party_kind not in ("customer", "supplier"):
                party_kind = "customer" if direction == "in" else "supplier"
        # پرداخت به مشتری و پرداخت به تأمین‌کننده در دفتر و صورت‌حساب باید
        # عنوان درست داشته باشند، حتی اگر فراخواننده فقط «pay» بفرستد.
        if source == "pay" and party_kind == "customer":
            source = "pay_customer"
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)
        norm = normalize_key(party)
        with self._tx():
            if party:
                self._ensure_party(party, party_kind)
            number = (self._allocate_payment_no(direction, jy)
                      if not invoice_no.strip() else invoice_no.strip())
            cur = self._x(
                "INSERT INTO payments(direction, amount, gdate, jdate, jyear, jmonth, "
                "party, party_norm, invoice_id, source, method, cash_effect, invoice_no, note) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (direction, value, gdate, jdate, int(jy), int(jm), party, norm,
                 int(invoice_id) if invoice_id else None, source, method,
                 1 if cash_effect else 0, number, note.strip()))
            payment_id = int(cur.lastrowid)
            if invoice_id:
                self._sync_invoice_paid(int(invoice_id))
        return {"id": payment_id, "invoice_no": number, "direction": direction,
                "direction_label": "دریافت" if direction == "in" else "پرداخت",
                "amount": value, "party": party, "party_norm": norm,
                "method": method, "method_label": PAYMENT_METHODS[method],
                "source": source, "source_label": PAYMENT_SOURCES[source],
                "jdate": jdate, "gdate": gdate, "invoice_id": invoice_id}

    def payment(self, payment_id: int) -> Optional[Dict[str, Any]]:
        row = self.db.one("SELECT * FROM payments WHERE id=?", (int(payment_id),))
        if not row:
            return None
        d = dict(row)
        d["direction_label"] = "دریافت" if d["direction"] == "in" else "پرداخت"
        d["method_label"] = PAYMENT_METHODS.get(d["method"], d["method"])
        d["source_label"] = PAYMENT_SOURCES.get(d["source"], d["source"])
        d["signed_amount"] = int(d["amount"]) if d["direction"] == "in" else -int(d["amount"])
        return d

    def delete_payment(self, payment_id: int) -> Dict[str, Any]:
        """حذف یک دریافت/پرداخت دستی (برای سندهای همراه فاکتور از ویرایش فاکتور استفاده کن)."""
        row = self.payment(payment_id)
        if not row:
            raise StoreError("پرداخت پیدا نشد.")
        if row["source"] in ("settled", "invoice"):
            raise StoreError(
                "این پرداخت به یک فاکتور گره خورده است. برای تغییر آن، همان فاکتور را "
                "ویرایش کن یا مبلغ دریافتی/پرداختی را در فرم فاکتور اصلاح کن.")
        if row["source"] == "return":
            raise StoreError(
                "این پرداخت مربوط به سند برگشت کالاست. برای تغییر مبلغ برگشتی، "
                "سند برگشت را حذف و دوباره ثبت کن.")
        if row["source"] == "cheque":
            raise StoreError(
                "این پرداخت از وصول چک ساخته شده است. وضعیت چک را در صفحهٔ «چک‌ها» "
                "تغییر بده تا سند صندوق هم اصلاح شود.")
        with self._tx():
            invoice_id = row.get("invoice_id")
            self._x("DELETE FROM payments WHERE id=?", (int(payment_id),))
            if invoice_id:
                self._sync_invoice_paid(int(invoice_id))
        return row

    def update_payment(self, payment_id: int, amount: int, jy: int, jm: int, jd: int,
                       party: Optional[str] = None, method: Optional[str] = None,
                       note: Optional[str] = None,
                       party_kind: Optional[str] = None) -> Dict[str, Any]:
        """ویرایش یک دریافت/پرداخت دستیِ دفتر صندوق (مبلغ، تاریخ، روش، طرف حساب)."""
        row = self.payment(payment_id)
        if not row:
            raise StoreError("این گردش صندوق پیدا نشد.")
        if row["source"] in ("settled", "invoice"):
            raise StoreError(
                "این گردش همراه یک فاکتور ثبت شده است؛ برای اصلاحش همان فاکتور را "
                "ویرایش کن یا مبلغ دریافتی/پرداختی را در فرم فاکتور درست کن.")
        if row["source"] == "return":
            raise StoreError("این گردش مربوط به برگشت کالاست و از همان صفحه قابل "
                             "اصلاح نیست؛ سند برگشت را حذف و دوباره ثبت کن.")
        if row["source"] == "cheque":
            raise StoreError("این گردش از وصول چک ساخته شده است؛ وضعیت چک را "
                             "در صفحهٔ «چک‌ها» تغییر بده.")
        try:
            value = int(amount or 0)
        except (TypeError, ValueError):
            raise StoreError("مبلغ باید عدد باشد.")
        if value <= 0:
            raise StoreError("مبلغ باید بزرگ‌تر از صفر باشد.")
        method = method or str(row.get("method") or "cash")
        if method not in PAYMENT_METHODS:
            method = "cash"
        name = self._clean_party_name(party if party is not None else row.get("party") or "")
        if not name and row["source"] in ("receive", "pay", "pay_customer"):
            raise StoreError("نام طرف حساب را وارد کنید.")
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)
        norm = normalize_key(name)
        new_note = (str(row.get("note") or "") if note is None else str(note).strip())
        if party_kind not in ("customer", "supplier"):
            party_kind = "customer" if row["direction"] == "in" else "supplier"

        invoice_id = row.get("invoice_id")
        invoice = self.invoice(int(invoice_id)) if invoice_id else None
        if invoice_id and not invoice:
            raise StoreError("فاکتور مرتبط با این پرداخت پیدا نشد.")
        if invoice:
            expected = "in" if invoice["kind"] == "sell" else "out"
            if row["direction"] != expected:
                raise StoreError("جهت این پرداخت با نوع فاکتور هم‌خوان نیست.")
            invoice_party = self._clean_party_name(invoice.get("party") or "")
            if invoice_party and norm != normalize_key(invoice_party):
                raise StoreError(
                    "این پرداخت به فاکتور «" + invoice_party + "» گره خورده است؛ "
                    "طرف حسابش را نمی‌توان به نام دیگری عوض کرد.")
            if not name:
                name = invoice_party
                norm = normalize_key(name)
            other_paid = int(self.db.value(
                "SELECT COALESCE(SUM(amount), 0) FROM payments "
                "WHERE invoice_id=? AND id<>?", (int(invoice_id), int(payment_id)), 0))
            allowed = max(int(invoice["total"]) - other_paid, 0)
            if value > allowed:
                raise StoreError(
                    f"ماندهٔ این فاکتور {format_num(allowed, fa=False)} تومان است؛ "
                    "مبلغ بیشتری نمی‌توان به همین فاکتور نسبت داد.")
            party_kind = "customer" if invoice["kind"] == "sell" else "supplier"
        with self._tx():
            if name and norm != str(row.get("party_norm") or ""):
                self._ensure_party(name, party_kind)
            self._x(
                "UPDATE payments SET amount=?, gdate=?, jdate=?, jyear=?, jmonth=?, "
                "party=?, party_norm=?, method=?, note=? WHERE id=?",
                (value, gdate, jdate, int(jy), int(jm), name, norm, method, new_note,
                 int(payment_id)))
            if invoice_id:
                # مبلغ/ماندهٔ فاکتور هم باید با تغییر همین دریافت/پرداخت هماهنگ بماند
                self._sync_invoice_paid(int(invoice_id))
        return self.payment(int(payment_id)) or {}

    def list_payments(self, party_norm: Optional[str] = None,
                      from_iso: Optional[str] = None, to_iso: Optional[str] = None,
                      limit: int = 1000) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM payments WHERE 1=1"
        params: List[Any] = []
        if party_norm:
            sql += " AND party_norm=?"
            params.append(party_norm)
        if from_iso:
            sql += " AND gdate>=?"
            params.append(from_iso)
        if to_iso:
            sql += " AND gdate<=?"
            params.append(to_iso)
        sql += " ORDER BY gdate DESC, id DESC LIMIT ?"
        params.append(int(limit))
        out = [dict(r) for r in self.db.query(sql, tuple(params))]
        for row in out:
            row["direction_label"] = "دریافت" if row["direction"] == "in" else "پرداخت"
            row["method_label"] = PAYMENT_METHODS.get(row["method"], row["method"])
            row["source_label"] = PAYMENT_SOURCES.get(row["source"], row["source"])
            row["signed_amount"] = (int(row["amount"]) if row["direction"] == "in"
                                    else -int(row["amount"]))
        return out

    # ------------------------------------------------------------ صندوق
    def cash_opening(self) -> int:
        try:
            return int(self.db.meta_value("cash_opening", 0) or 0)
        except (TypeError, ValueError):
            return 0

    def cash_opening_note(self) -> str:
        return str(self.db.meta_value("cash_opening_note", "") or "")

    def set_cash_opening(self, amount: int, note: str = "") -> int:
        try:
            value = int(amount or 0)
        except (TypeError, ValueError):
            raise StoreError("ماندهٔ اولیهٔ صندوق باید عدد باشد.")
        with self._tx():
            self._x("INSERT INTO meta(key, value) VALUES('cash_opening', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(value),))
            self._x("INSERT INTO meta(key, value) VALUES('cash_opening_note', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (note.strip(),))
        return value

    def _cash_totals(self, from_iso: Optional[str] = None,
                     to_iso: Optional[str] = None) -> Dict[str, int]:
        where = ""
        params: List[Any] = []
        if from_iso:
            where += " AND gdate>=?"
            params.append(from_iso)
        if to_iso:
            where += " AND gdate<=?"
            params.append(to_iso)
        pay = self.db.one(
            "SELECT COALESCE(SUM(CASE WHEN direction='in' THEN amount END),0) AS in_total,"
            " COALESCE(SUM(CASE WHEN direction='out' THEN amount END),0) AS out_total"
            " FROM payments WHERE cash_effect=1" + where, tuple(params))
        # cash_amount = پولی که واقعاً از/به صندوق رفته است؛ برای خدمتِ نسیه، فقط
        # مبلغ دریافتی وارد صندوق می‌شود نه کل مبلغ خدمت.
        cash = self.db.one(
            "SELECT COALESCE(SUM(CASE WHEN kind='service' THEN cash_amount END),0) AS in_total,"
            " COALESCE(SUM(CASE WHEN kind='expense' THEN cash_amount END),0) AS out_total"
            " FROM cash_entries WHERE cash_effect=1" + where, tuple(params))
        return {"in_total": int(pay["in_total"] or 0) + int(cash["in_total"] or 0),
                "out_total": int(pay["out_total"] or 0) + int(cash["out_total"] or 0)}

    def cash_balance(self) -> int:
        totals = self._cash_totals()
        return self.cash_opening() + totals["in_total"] - totals["out_total"]

    def cash_summary(self, from_iso: Optional[str] = None,
                     to_iso: Optional[str] = None) -> Dict[str, Any]:
        """خلاصهٔ صندوق: موجودی، دریافت/پرداخت بازه و طلب/بدهی کل."""
        opening = self.cash_opening()
        if from_iso:
            opening += int(self.db.value(
                "SELECT COALESCE(SUM(CASE WHEN direction='in' THEN amount ELSE -amount END),0)"
                " FROM payments WHERE cash_effect=1 AND gdate<?", (from_iso,), 0))
            opening += int(self.db.value(
                "SELECT COALESCE(SUM(CASE WHEN kind='service' THEN cash_amount "
                "ELSE -cash_amount END),0)"
                " FROM cash_entries WHERE cash_effect=1 AND gdate<?", (from_iso,), 0))
        totals = self._cash_totals(from_iso, to_iso)
        today_iso = jalali.gdate_today_iso()
        today = self._cash_totals(today_iso, today_iso)
        return {"opening": opening, "in_total": totals["in_total"],
                "out_total": totals["out_total"],
                "balance": opening + totals["in_total"] - totals["out_total"],
                "today_in": today["in_total"], "today_out": today["out_total"],
                "whole_balance": self.cash_balance(),
                "receivables": self.receivables_total(),
                "payables": self.payables_total()}

    def cash_movements(self, from_iso: Optional[str] = None,
                       to_iso: Optional[str] = None, text: str = "",
                       limit: int = 2000) -> List[Dict[str, Any]]:
        """دفتر صندوق: دریافت‌ها، پرداخت‌ها، خدمات، هزینه و واریز/برداشت."""
        entries: List[Dict[str, Any]] = []
        pay_sql = ("SELECT p.id, p.direction, p.amount, p.gdate, p.jdate, p.party, "
                   "p.source, p.method, p.invoice_no, p.note, p.invoice_id, "
                   "pt.kind AS party_kind FROM payments p "
                   "LEFT JOIN parties pt ON pt.norm=p.party_norm "
                   "WHERE p.cash_effect=1")
        pay_params: List[Any] = []
        if from_iso:
            pay_sql += " AND p.gdate>=?"
            pay_params.append(from_iso)
        if to_iso:
            pay_sql += " AND p.gdate<=?"
            pay_params.append(to_iso)
        for row in self.db.query(pay_sql, tuple(pay_params)):
            source = str(row["source"] or "manual")
            is_in = row["direction"] == "in"
            if source == "invoice":
                label = "دریافت فاکتور" if is_in else "پرداخت فاکتور"
            elif source in ("receive", "pay", "pay_customer", "deposit", "withdraw"):
                label = PAYMENT_SOURCES[source]
                # سندهای قدیمیِ «پرداخت» که برای مشتری ثبت شده‌اند، نباید با
                # عنوان تأمین‌کننده نمایش داده شوند.
                if source == "pay" and str(row["party_kind"] or "") == "customer":
                    label = PAYMENT_SOURCES["pay_customer"]
            else:
                label = "دریافت" if is_in else "پرداخت"
            desc = label
            if row["invoice_no"]:
                desc += " — " + str(row["invoice_no"])
            if row["party"]:
                desc += " — " + str(row["party"])
            entries.append({
                "gdate": str(row["gdate"] or ""), "jdate": str(row["jdate"] or ""),
                "kind": "payment", "label": label, "amount": int(row["amount"] or 0),
                "direction": "in" if is_in else "out",
                "signed": int(row["amount"] or 0) if is_in else -int(row["amount"] or 0),
                "party": str(row["party"] or ""),
                "method": PAYMENT_METHODS.get(str(row["method"] or "cash"), ""),
                "description": str(row["note"] or ""), "ref": str(row["invoice_no"] or ""),
                "__seq": int(row["id"] or 0), "source": source,
                "invoice_id": row["invoice_id"], "payment_id": int(row["id"]),
            })
        cash_sql = ("SELECT id, kind, title, category, amount, cash_amount, gdate, jdate, "
                    "party, invoice_no, note FROM cash_entries WHERE cash_effect=1")
        cash_params: List[Any] = []
        if from_iso:
            cash_sql += " AND gdate>=?"
            cash_params.append(from_iso)
        if to_iso:
            cash_sql += " AND gdate<=?"
            cash_params.append(to_iso)
        for row in self.db.query(cash_sql, tuple(cash_params)):
            is_service = row["kind"] == "service"
            label = "درآمد خدمت" if is_service else "هزینه"
            full_amount = int(row["amount"] or 0)
            paid_now = int(row["cash_amount"] or 0)
            if is_service and paid_now != full_amount:
                label = "درآمد خدمت (بخشی نسیه)"
            entries.append({
                "gdate": str(row["gdate"] or ""), "jdate": str(row["jdate"] or ""),
                "kind": "service" if is_service else "expense", "label": label,
                "amount": paid_now if is_service else full_amount,
                "service_amount": full_amount,
                "received": paid_now,
                "direction": "in" if is_service else "out",
                "signed": paid_now if is_service else -full_amount,
                "party": str(row["party"] or ""), "method": "",
                "description": str(row["title"] or ""),
                "ref": str(row["invoice_no"] or ""),
                "__seq": int(row["id"] or 0) + 100000000,
                "source": "service" if is_service else "expense",
                "cash_id": int(row["id"]),
            })
        opening = self.cash_opening()
        if from_iso:
            opening += int(self.db.value(
                "SELECT COALESCE(SUM(CASE WHEN direction='in' THEN amount ELSE -amount END),0)"
                " FROM payments WHERE cash_effect=1 AND gdate<?", (from_iso,), 0))
            opening += int(self.db.value(
                "SELECT COALESCE(SUM(CASE WHEN kind='service' THEN cash_amount "
                "ELSE -cash_amount END),0)"
                " FROM cash_entries WHERE cash_effect=1 AND gdate<?", (from_iso,), 0))
        entries.sort(key=lambda r: (r["gdate"], r["__seq"]))
        running = opening
        for entry in entries:
            running += int(entry["signed"])
            entry["balance"] = running
        needle = normalize(text)
        if needle:
            entries = [e for e in entries
                       if any(needle in normalize(str(e.get(key, "")))
                              for key in ("label", "description", "party", "ref", "method"))]
        if limit:
            entries = entries[-int(limit):]
        return entries

    def export_parties_csv(self, path: str | Path,
                           rows: Optional[List[Dict[str, Any]]] = None) -> Path:
        path = Path(path)
        rows = rows if rows is not None else self.party_balances()
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["نام", "نوع", "گروه", "تلفن", "نشانی", "ماندهٔ اولیه", "جمع فروش",
                        "جمع خرید", "دریافت‌شده", "پرداخت‌شده", "مانده (مثبت=طلب ما)",
                        "آخرین گردش", "یادداشت"])
            for r in rows:
                w.writerow([r["name"], r["kind_label"], r.get("party_group", ""),
                            r.get("phone", ""),
                            r.get("address", ""), r["opening_balance"], r["sell"],
                            r["buy"], r["paid_in"], r["paid_out"], r["balance"],
                            r.get("last_jdate", ""), r.get("note", "")])
        return path

    def inventory_turnover(self, jy: Optional[int] = None,
                           jm: Optional[int] = None) -> List[Dict[str, Any]]:
        """گزارش گردش موجودی: فروش، خرید و روزهای بی‌حرکتی هر کالا.

        «گردش» نسبت تعداد فروش‌رفته به موجودی فعلی است و «روزهای بی‌حرکتی» از
        آخرین فاکتور فروش همان کالا شمرده می‌شود؛ با این دو، کالاهای کم‌گردش و
        راکد — که سرمایه را خوابانده‌اند — پیدا می‌شوند.
        """
        from datetime import date as _date

        period = ""
        params: List[Any] = []
        if jy and jm:
            period = " AND i.jyear=? AND i.jmonth=?"
            params = [int(jy), int(jm)]
        elif jy:
            period = " AND i.jyear=?"
            params = [int(jy)]

        sold = {int(r["product_id"]): dict(r) for r in self.db.query(
            "SELECT l.product_id AS product_id, SUM(l.qty) AS qty,"
            " SUM(l.total) AS sell_total, SUM(l.profit) AS profit"
            " FROM invoice_lines l JOIN invoices i ON i.id=l.invoice_id"
            " WHERE i.kind='sell'" + period + " GROUP BY l.product_id",
            tuple(params))}
        bought = {int(r["product_id"]): int(r["qty"] or 0) for r in self.db.query(
            "SELECT l.product_id AS product_id, SUM(l.qty) AS qty"
            " FROM invoice_lines l JOIN invoices i ON i.id=l.invoice_id"
            " WHERE i.kind='buy'" + period + " GROUP BY l.product_id",
            tuple(params))}
        last_sale = {int(r["product_id"]): str(r["last"])
                     for r in self.db.query(
                         "SELECT l.product_id AS product_id, MAX(i.gdate) AS last"
                         " FROM invoice_lines l JOIN invoices i ON i.id=l.invoice_id"
                         " WHERE i.kind='sell' GROUP BY l.product_id")}
        today = _date.today()
        out: List[Dict[str, Any]] = []
        for product in self.products():
            if int(product.get("archived") or 0):
                continue
            pid = int(product["id"])
            sold_row = sold.get(pid, {})
            sold_qty = int(sold_row.get("qty") or 0)
            stock = int(product.get("stock") or 0)
            last = last_sale.get(pid)
            idle = (today - jalali.parse_g(last)).days if last else None
            out.append({
                "product_id": pid,
                "name": product["name"],
                "category": product.get("category") or "",
                "stock": stock,
                "sold": sold_qty,
                "bought": int(bought.get(pid) or 0),
                "sell_total": int(sold_row.get("sell_total") or 0),
                "profit": int(sold_row.get("profit") or 0),
                "last_sale": last or "",
                "days_idle": idle,
                "turnover": round(sold_qty / stock, 2) if stock > 0 else float(sold_qty),
            })
        # کالاهایی که هرگز فروش نرفته‌اند اول می‌آیند؛ بعد قدیمی‌ترین فروش.
        out.sort(key=lambda r: (r["days_idle"] is not None,
                                -(r["days_idle"] or 0), -int(r["sold"])))
        return out

    def export_turnover_csv(self, path: str | Path,
                            rows: Optional[List[Dict[str, Any]]] = None) -> Path:
        path = Path(path)
        rows = rows if rows is not None else self.inventory_turnover()
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["کالا", "دسته", "موجودی", "فروش‌رفته", "خریداری‌شده",
                             "جمع فروش", "سود", "آخرین فروش", "روزهای بی‌حرکتی",
                             "گردش"])
            for row in rows:
                writer.writerow([row["name"], row["category"], row["stock"],
                                 row["sold"], row["bought"], row["sell_total"],
                                 row["profit"], row["last_sale"],
                                 row["days_idle"] if row["days_idle"] is not None else "",
                                 row["turnover"]])
        return path

    def export_statement_csv(self, path: str | Path, statement: Dict[str, Any]) -> Path:
        path = Path(path)
        party = statement.get("party") or {}
        rows = statement.get("rows") or []
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["صورت‌حساب", party.get("name", "")])
            w.writerow(["ماندهٔ قبل از بازه", statement.get("opening", 0)])
            w.writerow(["تاریخ", "شرح", "بدهکار (طلب ما)", "بستانکار (بدهی ما)",
                        "مانده", "توضیح"])
            for r in rows:
                note = str(r.get("note", "") or "")
                items = r.get("items") or []
                if items:
                    detail = " ، ".join(
                        f"{i.get('product_name', '')} {i.get('qty', 0)}×{i.get('unit_price', 0)}"
                        f"={i.get('total', 0)}" for i in items)
                    note = (note + " | " if note else "") + detail
                w.writerow([r.get("jdate", ""), r.get("title", ""), r.get("debit", 0),
                            r.get("credit", 0), r.get("balance", 0), note])
            w.writerow([])
            is_supplier = str(party.get("kind") or "") == "supplier"
            credit_label = "جمع پرداختی‌ها" if is_supplier else "جمع دریافتی‌ها"
            debit_label = "جمع دریافتی‌ها" if is_supplier else "جمع پرداختی‌ها"
            w.writerow(["جمع فاکتورها", statement.get("invoice_total", 0)])
            w.writerow(["جمع خدمات", statement.get("service_total", 0)])
            w.writerow([credit_label, statement.get("receipt_total", 0)])
            w.writerow([debit_label, statement.get("payment_total", 0)])
            w.writerow(["جمع بدهکار", statement.get("debit_total", 0)])
            w.writerow(["جمع بستانکار", statement.get("credit_total", 0)])
            w.writerow(["ماندهٔ پایانی", statement.get("closing", 0)])
            w.writerow(["وضعیت", statement.get("label", "")])
        return path

    def export_till_csv(self, path: str | Path, from_iso: Optional[str] = None,
                        to_iso: Optional[str] = None, text: str = "") -> Path:
        path = Path(path)
        rows = self.cash_movements(from_iso=from_iso, to_iso=to_iso, text=text)
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["تاریخ", "نوع", "شرح", "طرف حساب", "روش", "دریافت",
                        "پرداخت", "ماندهٔ صندوق", "شمارهٔ سند"])
            for r in rows:
                w.writerow([r.get("jdate", ""), r.get("label", ""),
                            r.get("description", ""), r.get("party", ""),
                            r.get("method", ""),
                            r["amount"] if r["direction"] == "in" else "",
                            r["amount"] if r["direction"] == "out" else "",
                            r.get("balance", 0), r.get("ref", "")])
        return path

    # ------------------------------------------------------------ واحد شمارش
    def uoms(self) -> List[Dict[str, Any]]:
        return [dict(r) for r in self.db.query("SELECT * FROM uom ORDER BY name")]

    def save_uom(self, name: str, uid: Optional[int] = None) -> int:
        """ساخت یا ویرایش واحد شمارش (مثلاً عدد، کارتن، بسته)."""
        display = clean_display_name(name)
        if not display:
            raise StoreError("نام واحد نمی‌تواند خالی باشد.")
        key = normalize_key(display)
        clash = self.db.one("SELECT id FROM uom WHERE norm=? AND id IS NOT ?", (key, uid))
        if clash:
            raise StoreError(f"واحد دیگری با همین نام ثبت شده است: «{display}»")
        if uid:
            self.db.execute("UPDATE uom SET name=?, norm=? WHERE id=?",
                            (display, key, int(uid)))
            return int(uid)
        cur = self.db.execute("INSERT INTO uom(name, norm) VALUES(?, ?)", (display, key))
        return int(cur.lastrowid)

    def set_product_uom(self, product_id: int, name: str, factor: float) -> Dict[str, Any]:
        """ثبت یک واحد شمارش فرعی برای کالا با ضریب تبدیل به واحد پایه.

        مثلاً برای «کلگی» واحد پایه «عدد» است و یک «کارتن» با ضریب ۱۲ ثبت می‌شود؛
        هنگام خرید/فروش می‌توان با این ضریب تبدیل کرد.
        """
        display = clean_display_name(name)
        if not display:
            raise StoreError("نام واحد نمی‌تواند خالی باشد.")
        try:
            factor_value = float(factor)
        except (TypeError, ValueError):
            raise StoreError("ضریب تبدیل باید عدد باشد.")
        if factor_value <= 0:
            raise StoreError("ضریب تبدیل باید بزرگ‌تر از صفر باشد.")
        key = normalize_key(display)
        with self.db.transaction():
            self.db.conn.execute(
                "INSERT INTO product_uom(product_id, name, norm, factor) VALUES(?, ?, ?, ?) "
                "ON CONFLICT(product_id, norm) DO UPDATE SET name=excluded.name, "
                "factor=excluded.factor",
                (int(product_id), display, key, factor_value))
        return {"product_id": int(product_id), "name": display, "factor": factor_value}

    def product_uoms(self, product_id: int) -> List[Dict[str, Any]]:
        return [dict(r) for r in self.db.query(
            "SELECT * FROM product_uom WHERE product_id=? ORDER BY factor, name",
            (int(product_id),))]

    def delete_product_uom(self, product_id: int, uid: int) -> None:
        self.db.execute("DELETE FROM product_uom WHERE id=? AND product_id=?",
                        (int(uid), int(product_id)))

    def convert_qty(self, product_id: int, qty: float, from_uom: str) -> int:
        """تبدیل تعداد از یک واحد شمارش به واحد پایهٔ کالا (عدد صحیح)."""
        key = normalize_key(from_uom)
        base = self.product(int(product_id)) or {}
        base_key = normalize_key(base.get("unit") or "")
        if not key or key == base_key:
            return int(round(qty))
        row = self.db.one("SELECT factor FROM product_uom WHERE product_id=? AND norm=?",
                          (int(product_id), key))
        if not row:
            raise StoreError(f"واحد «{from_uom}» برای این کالا ثبت نشده است.")
        return int(round(float(qty) * float(row["factor"])))

    # ------------------------------------------------------------ رمز ورود
    def has_pin(self) -> bool:
        """آیا برای برنامه رمز ورود گذاشته شده است؟"""
        return bool(self.db.meta_value(security.KEY_HASH))

    def set_pin(self, new_pin: str, current_pin: Optional[str] = None) -> None:
        """گذاشتن یا عوض کردن رمز ورود (رمز عددی، حداقل ۴ رقم)."""
        if self.has_pin() and current_pin is not None and not self.verify_pin(current_pin):
            raise StoreError("رمز فعلی درست نیست.")
        try:
            data = security.make_hash(new_pin)
        except security.PinError as exc:
            raise StoreError(str(exc))
        with self.db.transaction():
            for key, value in data.items():
                self._x("INSERT INTO meta(key, value) VALUES(?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
            self._x("INSERT INTO meta(key, value) VALUES(?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (security.KEY_SET_AT, jalali.gdate_today_iso()))

    def verify_pin(self, pin: str) -> bool:
        """بررسی درستی رمز وارد‌شده."""
        return security.check_hash(
            pin,
            self.db.meta_value(security.KEY_SALT),
            self.db.meta_value(security.KEY_HASH),
            self.db.meta_value(security.KEY_ITERATIONS),
        )

    def clear_pin(self, current_pin: str) -> None:
        """برداشتن رمز (با دانستن رمز فعلی)."""
        if not self.has_pin():
            return
        if not self.verify_pin(current_pin):
            raise StoreError("رمز فعلی درست نیست.")
        with self.db.transaction():
            for key in (security.KEY_SALT, security.KEY_HASH,
                        security.KEY_ITERATIONS, security.KEY_SET_AT):
                self._x("DELETE FROM meta WHERE key=?", (key,))

    def pin_set_at(self) -> str:
        return str(self.db.meta_value(security.KEY_SET_AT, "") or "")

    # ------------------------------------------------------------ کاربران برنامه
    @staticmethod
    def _public_user(row: Any) -> Dict[str, Any]:
        """کاربر بدون نمک و هش رمز (چیزی که به رابط کاربری می‌رود)."""
        user = dict(row)
        user.pop("salt", None)
        user.pop("hash", None)
        user["role_label"] = security.role_label(user.get("role"))
        return user

    def has_users(self) -> bool:
        """آیا هیچ حساب کاربری ساخته شده است؟"""
        row = self.db.one("SELECT COUNT(*) AS total FROM users")
        return int(row["total"] if row else 0) > 0

    def users(self, include_inactive: bool = True) -> List[Dict[str, Any]]:
        sql = ("SELECT * FROM users" if include_inactive else
               "SELECT * FROM users WHERE active=1")
        sql += (" ORDER BY CASE role WHEN 'owner' THEN 0 WHEN 'admin' THEN 1"
                " ELSE 2 END, username")
        return [self._public_user(row) for row in self.db.query(sql)]

    def user(self, user_id: int) -> Optional[Dict[str, Any]]:
        row = self.db.one("SELECT * FROM users WHERE id=?", (int(user_id),))
        return self._public_user(row) if row else None

    def user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        key = security.username_key(username)
        if not key:
            return None
        row = self.db.one("SELECT * FROM users WHERE norm=?", (key,))
        return self._public_user(row) if row else None

    def owner(self) -> Optional[Dict[str, Any]]:
        row = self.db.one("SELECT * FROM users WHERE role='owner' "
                          "ORDER BY id LIMIT 1")
        return self._public_user(row) if row else None

    def _check_username(self, username: str, ignore_id: Optional[int] = None) -> str:
        problem = security.username_problem(username)
        if problem:
            raise StoreError(problem)
        key = security.username_key(username)
        row = self.db.one("SELECT id FROM users WHERE norm=?", (key,))
        if row and int(row["id"]) != int(ignore_id or 0):
            raise StoreError("این نام کاربری قبلاً برای کاربر دیگری ثبت شده است.")
        return security.normalize_username(username)

    def ensure_default_admin(self) -> Optional[Dict[str, Any]]:
        """اگر هیچ کاربری ساخته نشده، حساب پیش‌فرض مدیر اصلی را بساز.

        نام کاربری ``admin`` و رمز ``1111`` است و پرچم «باید عوض شود» دارد؛
        ورود اول کاربر را به صفحهٔ تغییر نام کاربری و رمز می‌برد.
        """
        if self.has_users():
            return None
        return self._insert_user("admin", "1111", "owner", "مدیر اصلی",
                                 must_change=True)

    def complete_account_setup(self, user_id: int, username: str, password: str,
                               name: Optional[str] = None) -> Dict[str, Any]:
        """تغییر اجباری نام کاربری/رمز در اولین ورود (پرچم را پاک می‌کند)."""
        current = self.user(int(user_id))
        if not current:
            raise StoreError("کاربر پیدا نشد.")
        problem = (security.username_problem(username)
                   or security.password_problem(password))
        if problem:
            raise StoreError(problem)
        if security.username_key(username) == "admin" and \
                security.normalize_password(password) == "1111":
            raise StoreError("ورود پیش‌فرض (admin / 1111) پذیرفته نمی‌شود؛ نام "
                             "کاربری یا رمز را عوض کنید.")
        display = self._check_username(username, ignore_id=int(user_id))
        data = security.make_password(password)
        with self._tx():
            self._x(
                "UPDATE users SET username=?, norm=?, name=?, salt=?, hash=?,"
                " iterations=?, must_change=0 WHERE id=?",
                (display, security.username_key(display),
                 str(name if name is not None else current.get("name")
                     or "").strip(),
                 data[security.KEY_SALT], data[security.KEY_HASH],
                 data[security.KEY_ITERATIONS], int(user_id)))
        return self.user(int(user_id)) or {}

    def _insert_user(self, username: str, password: str, role: str,
                     name: str = "", must_change: bool = False
                     ) -> Dict[str, Any]:
        display = self._check_username(username)
        problem = security.password_problem(password)
        if problem:
            raise StoreError(problem)
        data = security.make_password(password)
        with self._tx():
            cur = self._x(
                "INSERT INTO users(username, norm, name, role, salt, hash,"
                " iterations, active, must_change) VALUES(?, ?, ?, ?, ?, ?, ?, 1, ?)",
                (display, security.username_key(display), str(name or "").strip(),
                 role, data[security.KEY_SALT], data[security.KEY_HASH],
                 data[security.KEY_ITERATIONS], 1 if must_change else 0))
            user_id = int(cur.lastrowid)
        return self.user(user_id) or {}

    def create_owner(self, username: str, password: str,
                     name: str = "مدیر اصلی") -> Dict[str, Any]:
        """ساختن حساب مدیر اصلی در اولین اجرا (فقط یک بار)."""
        if self.has_users():
            raise StoreError("حساب مدیر اصلی قبلاً ساخته شده است.")
        return self._insert_user(username, password, "owner", name or "مدیر اصلی")

    def add_user(self, username: str, password: str, role: str = "admin",
                 name: str = "") -> Dict[str, Any]:
        """افزودن ادمین یا کاربر (مدیر اصلی فقط از طریق create_owner ساخته می‌شود)."""
        if role not in ("admin", "user"):
            raise StoreError("نقش کاربر باید «ادمین» یا «کاربر» باشد.")
        return self._insert_user(username, password, role, name)

    def set_user_password(self, user_id: int, password: str) -> None:
        problem = security.password_problem(password)
        if problem:
            raise StoreError(problem)
        data = security.make_password(password)
        with self._tx():
            cur = self._x(
                "UPDATE users SET salt=?, hash=?, iterations=? WHERE id=?",
                (data[security.KEY_SALT], data[security.KEY_HASH],
                 data[security.KEY_ITERATIONS], int(user_id)))
        if cur.rowcount == 0:
            raise StoreError("کاربر پیدا نشد.")

    def update_user(self, user_id: int, username: Optional[str] = None,
                    name: Optional[str] = None, role: Optional[str] = None,
                    active: Optional[bool] = None,
                    must_change: Optional[bool] = None) -> Dict[str, Any]:
        current = self.user(int(user_id))
        if not current:
            raise StoreError("کاربر پیدا نشد.")
        fields: List[Any] = []
        values: List[Any] = []
        if username is not None:
            display = self._check_username(username, ignore_id=int(user_id))
            fields += ["username=?", "norm=?"]
            values += [display, security.username_key(display)]
        if name is not None:
            fields.append("name=?")
            values.append(str(name).strip())
        if role is not None:
            if role not in security.ROLE_ORDER:
                raise StoreError("نقش نامعتبر است.")
            if current["role"] == "owner" and role != "owner":
                raise StoreError("حساب مدیر اصلی را نمی‌توان تغییر نقش داد.")
            if role == "owner" and current["role"] != "owner":
                raise StoreError("مدیر اصلی فقط یک نفر است و از این فرم ساخته نمی‌شود.")
            fields.append("role=?")
            values.append(role)
        if active is not None:
            if current["role"] == "owner" and not active:
                raise StoreError("حساب مدیر اصلی را نمی‌توان غیرفعال کرد.")
            fields.append("active=?")
            values.append(1 if active else 0)
        if must_change is not None:
            fields.append("must_change=?")
            values.append(1 if must_change else 0)
        if not fields:
            return current
        values.append(int(user_id))
        with self._tx():
            self._x("UPDATE users SET " + ", ".join(fields) + " WHERE id=?",
                    tuple(values))
        return self.user(int(user_id)) or {}

    def delete_user(self, user_id: int) -> None:
        """حذف کامل یک کاربر غیرمدیر (برای بازگرداندن دسترسی، غیرفعال کردن بهتر است)."""
        current = self.user(int(user_id))
        if not current:
            raise StoreError("کاربر پیدا نشد.")
        if current["role"] == "owner":
            raise StoreError("حساب مدیر اصلی حذف نمی‌شود.")
        with self._tx():
            self._x("DELETE FROM users WHERE id=?", (int(user_id),))

    def authenticate(self, username: str, password: str) -> Optional[Dict[str, Any]]:
        """بررسی نام کاربری و رمز؛ کاربر عمومی یا None برمی‌گرداند."""
        key = security.username_key(username)
        if not key:
            return None
        row = self.db.one("SELECT * FROM users WHERE norm=?", (key,))
        if not row or not int(row["active"] or 0):
            return None
        if not security.check_password(password, row["salt"], row["hash"],
                                       row["iterations"]):
            return None
        try:
            with self._tx():
                self._x("UPDATE users SET last_login=? WHERE id=?",
                        (jalali.gdate_today_iso(), int(row["id"])))
        except Exception:  # noqa: BLE001 - ثبت آخرین ورود نباید ورود را بشکند
            pass
        return self._public_user(row)

    # ------------------------------------------------------------ کالاها
    def products(self, refresh: bool = False) -> List[Dict[str, Any]]:
        if self._products is None or refresh:
            rows = self.db.query("SELECT * FROM products ORDER BY name")
            self._products = [dict(r) for r in rows]
        return self._products

    def product(self, pid: int) -> Optional[Dict[str, Any]]:
        for p in self.products():
            if p["id"] == pid:
                return p
        row = self.db.one("SELECT * FROM products WHERE id=?", (pid,))
        return dict(row) if row else None

    def _invalidate(self):
        self._products = None

    def search(self, query: str, limit: int = 60, include_archived: bool = False):
        items = [p for p in self.products() if include_archived or not p["archived"]]
        return search_products(items, query, limit=limit)

    def last_purchase_price(self, product_id: int) -> Optional[int]:
        """آخرین قیمت خرید ثبت‌شدهٔ یک کالا (None = هرگز خریده نشده)."""
        return self.db.value(
            "SELECT l.unit_price FROM invoice_lines l "
            "JOIN invoices i ON i.id=l.invoice_id "
            "WHERE i.kind='buy' AND l.product_id=? "
            "ORDER BY i.gdate DESC, i.id DESC, l.id DESC LIMIT 1",
            (int(product_id),), None)

    def find_product(self, name: str, include_archived: bool = True):
        return find_by_norm(
            [p for p in self.products() if include_archived or not p["archived"]], name)

    def has_exact(self, name: str) -> bool:
        return has_exact(self.products(), name)

    def save_product(self, name: str, brand: str = "", category: str = "",
                     unit: str = "عدد", note: str = "", pid: Optional[int] = None,
                     sell_price: int = 0) -> int:
        display = clean_display_name(name)
        if not display:
            raise StoreError("نام کالا نمی‌تواند خالی باشد.")
        key = normalize_name_key(display)
        clash = self.db.one("SELECT id, name FROM products WHERE norm=? AND id IS NOT ?",
                            (key, pid))
        if clash:
            raise DuplicateProduct(f"کالای دیگری با همین نام ثبت شده است: «{clash['name']}»")
        sell_price = int(sell_price or 0)
        if pid:
            self.db.execute(
                "UPDATE products SET name=?, norm=?, brand=?, category=?, unit=?, note=?, sell_price=? WHERE id=?",
                (display, key, brand.strip(), category.strip(), unit.strip() or "عدد",
                 note.strip(), sell_price, pid))
        else:
            cur = self.db.execute(
                "INSERT INTO products(name, norm, brand, category, unit, note, sell_price) "
                "VALUES(?, ?, ?, ?, ?, ?, ?)",
                (display, key, brand.strip(), category.strip(), unit.strip() or "عدد",
                 note.strip(), sell_price))
            pid = int(cur.lastrowid)
        self._invalidate()
        return int(pid)

    def set_archived(self, pid: int, archived: bool) -> None:
        self.db.execute("UPDATE products SET archived=? WHERE id=?",
                        (1 if archived else 0, pid))
        self._invalidate()

    def resolve_product_id(self, name: str, brand: str = "", category: str = "",
                           unit: str = "عدد", sell_price: int = 0) -> tuple[int, bool]:
        """کالای موجود با این نام را پیدا کن، وگرنه بساز."""
        found = self.find_product(name)
        if found:
            if sell_price:
                self.db.execute("UPDATE products SET sell_price=? WHERE id=?", (int(sell_price), int(found["id"])))
                self._invalidate()
            return int(found["id"]), False
        if not clean_display_name(name):
            raise StoreError("نام کالا نمی‌تواند خالی باشد.")
        return self.save_product(name, brand=brand, category=category, unit=unit, sell_price=sell_price), True

    # -------------------------------------------------- پرداخت همراه فاکتور
    @staticmethod
    def _invoice_extras(subtotal: int, discount, shipping) -> Dict[str, int]:
        """جمع نهایی فاکتور = جمع کالاها − تخفیف + هزینهٔ ارسال (اعتبارسنجی شده)."""
        try:
            disc = int(discount or 0)
        except (TypeError, ValueError):
            raise StoreError("مبلغ تخفیف باید عدد باشد.")
        try:
            ship = int(shipping or 0)
        except (TypeError, ValueError):
            raise StoreError("هزینهٔ ارسال باید عدد باشد.")
        if disc < 0:
            raise StoreError("مبلغ تخفیف نمی‌تواند منفی باشد.")
        if ship < 0:
            raise StoreError("هزینهٔ ارسال نمی‌تواند منفی باشد.")
        if disc > int(subtotal):
            raise StoreError(
                f"مبلغ تخفیف ({format_num(disc, fa=False)} تومان) از جمع کالاها "
                f"({format_num(int(subtotal), fa=False)} تومان) بیشتر است.")
        total = int(subtotal) - disc + ship
        if total < 0:
            raise StoreError("جمع فاکتور نمی‌تواند منفی باشد.")
        return {"subtotal": int(subtotal), "discount": disc, "shipping": ship,
                "total": total}

    def _record_invoice_payment(self, invoice_id: int, invoice_kind: str, total: int,
                                paid: Optional[int], party: str, gdate: str,
                                jdate: str, jy: int, jm: int,
                                cash_effect: int = 1) -> int:
        """ثبت مبلغ نقدی/پرداخت‌شدهٔ همان لحظهٔ صدور فاکتور (داخل تراکنش)."""
        if paid is None:
            amount = int(total)
        else:
            try:
                amount = int(paid)
            except (TypeError, ValueError):
                raise StoreError("مبلغ پرداختی باید عدد باشد.")
            if amount < 0:
                raise StoreError("مبلغ پرداختی نمی‌تواند منفی باشد.")
            if amount > int(total):
                raise StoreError(
                    f"مبلغ پرداختی ({format_num(amount, fa=False)} تومان) از جمع فاکتور "
                    f"({format_num(int(total), fa=False)} تومان) بیشتر است.")
        self._x("UPDATE invoices SET paid=? WHERE id=?", (amount, int(invoice_id)))
        if amount <= 0:
            return 0
        direction = "in" if invoice_kind == "sell" else "out"
        number = self._allocate_payment_no(direction, int(jy))
        norm = normalize_key(party)
        self._x(
            "INSERT INTO payments(direction, amount, gdate, jdate, jyear, jmonth, party, "
            "party_norm, invoice_id, source, method, cash_effect, invoice_no, note) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, 'invoice', 'cash', ?, ?, ?)",
            (direction, amount, gdate, jdate, int(jy), int(jm), party, norm,
             int(invoice_id), 1 if cash_effect else 0, number,
             "دریافت همراه فاکتور" if direction == "in" else "پرداخت همراه فاکتور"))
        return amount

    # -------------------------------------------------- فاکتور خرید (ورود کالا)
    def add_purchase(self, items: Sequence[Dict[str, Any]], jy: int, jm: int, jd: int,
                     party: str = "", invoice_no: str = "", note: str = "",
                     warehouse_id: Optional[int] = None,
                     paid: Optional[int] = None) -> Dict[str, Any]:
        """ثبت فاکتور خرید: موجودی زیاد می‌شود و میانگین قیمت خرید به‌روز می‌شود."""
        if not items:
            raise StoreError("فاکتور هیچ سطری ندارد.")
        wh_id = self.resolve_warehouse_id(warehouse_id)
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)
        total = 0
        prepared: List[Dict[str, Any]] = []
        new_products: List[str] = []
        for item in items:
            qty = int(item.get("qty") or 0)
            price = int(item.get("unit_price") or 0)
            if qty <= 0:
                raise StoreError("تعداد هر سطر باید بزرگ‌تر از صفر باشد.")
            if price < 0:
                raise StoreError("قیمت خرید نمی‌تواند منفی باشد.")
            pid = item.get("product_id")
            created = False
            sell_price = int(item.get("sell_price") or 0)
            if not pid:
                pid, created = self.resolve_product_id(
                    item.get("name") or "", item.get("brand") or "",
                    item.get("category") or "", sell_price=sell_price)
                if created:
                    new_products.append(clean_display_name(item.get("name") or ""))
            else:
                if sell_price:
                    self.db.execute("UPDATE products SET sell_price=? WHERE id=?", (sell_price, int(pid)))
                    self._invalidate()
            prepared.append({"product_id": int(pid), "qty": qty, "unit_price": price})
            total += qty * price

        # نوشتن فاکتور به‌صورت یک‌جا: اگر وسط کار خطایی رخ دهد هیچ سطری ثبت نمی‌شود
        # و موجودی انبار به هم نمی‌ریزد.
        with self._tx():
            number = (to_latin_digits(invoice_no.strip())
                      or self._allocate_invoice_no("buy", jy))
            party_clean = self._clean_party_name(party)
            party_norm = normalize_key(party_clean)
            cur = self._x(
                "INSERT INTO invoices(kind, gdate, jdate, jyear, jmonth, party, party_norm, "
                "invoice_no, note, total, warehouse_id) "
                "VALUES('buy', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (gdate, jdate, jy, jm, party_clean, party_norm, number, note.strip(),
                 total, wh_id))
            invoice_id = int(cur.lastrowid)
            if party_clean:
                self._ensure_party(party_clean, "supplier")
            paid_amount = self._record_invoice_payment(
                invoice_id, "buy", total, paid, party_clean, gdate, jdate, jy, jm)

            for row in prepared:
                line_total = row["qty"] * row["unit_price"]
                self._x(
                    "INSERT INTO invoice_lines(invoice_id, product_id, qty, unit_price, unit_cost, total, profit) "
                    "VALUES(?, ?, ?, ?, 0, ?, 0)",
                    (invoice_id, row["product_id"], row["qty"], row["unit_price"], line_total))
                self._x(
                    "INSERT INTO movements(product_id, kind, qty_delta, unit_price, unit_cost, "
                    "gdate, jdate, jyear, jmonth, invoice_id, note, warehouse_id) "
                    "VALUES(?, 'buy', ?, ?, 0, ?, ?, ?, ?, ?, ?, ?)",
                    (row["product_id"], row["qty"], row["unit_price"], gdate, jdate, jy, jm,
                     invoice_id, party.strip(), wh_id))
                # موجودی و میانگین از روی همان گردش‌های ثبت‌شده حساب می‌شود
                self._recalc_with(int(row["product_id"]))
            self._invalidate()
        return {"invoice_id": invoice_id, "invoice_no": number, "total": total,
                "paid": paid_amount, "remaining": max(total - paid_amount, 0),
                "lines": len(prepared), "new_products": new_products, "jdate": jdate,
                "warehouse_id": wh_id}

    # -------------------------------------------------- فاکتور فروش
    def _sale_unit_costs(self, rows: Sequence[Dict[str, Any]],
                         warehouse_id: int) -> List[int]:
        """بهای تمام‌شدهٔ هر سطر فروش، با احتساب ترتیب سطرهای هم‌نام.

        برای FIFO، مصرفِ هر سطر از لایه‌های باقی‌ماندهٔ سطرهای قبلی ادامه می‌یابد؛
        وگرنه دو سطر هم‌نام هر دو از اولین لایه قیمت می‌گرفتند و سود بیش از واقع
        می‌شد. برای میانگین متحرک، میانگین یک بار خوانده می‌شود.
        """
        moving: Dict[int, int] = {}
        layers: Dict[int, List[List[int]]] = {}
        costs: List[int] = []
        for row in rows:
            pid = int(row["product_id"])
            qty = int(row["qty"])
            product = self.product(pid) or {}
            method = str(product.get("valuation_method") or DEFAULT_VALUATION)
            if method == "fifo":
                if pid not in layers:
                    layers[pid] = self._fifo_remaining_layers(pid, warehouse_id)
                consumed, remaining = self._consume_fifo(layers[pid], qty)
                layers[pid] = remaining
                costs.append(int(round(consumed / qty)) if qty else 0)
            else:
                if pid not in moving:
                    moving[pid] = int(self.unit_cost_for_sale(pid, warehouse_id, qty))
                costs.append(moving[pid])
        return costs

    def add_sale(self, items: Sequence[Dict[str, Any]], jy: int, jm: int, jd: int,
                 party: str = "", invoice_no: str = "", note: str = "",
                 allow_negative: bool = False,
                 warehouse_id: Optional[int] = None,
                 paid: Optional[int] = None, discount: int = 0,
                 shipping: int = 0) -> Dict[str, Any]:
        """ثبت فروش: موجودی کم می‌شود، سود با قیمت خرید همان لحظه قفل می‌شود.

        جمع فاکتور = جمع کالاها − تخفیف + هزینهٔ ارسال. هر مبلغی که در «مبلغ
        دریافتی» ثبت شود از حساب مشتری کم می‌شود؛ صفر یعنی فاکتور تمام‌نسیه و
        برابر با جمع فاکتور یعنی تمام‌نقدی.
        """
        if not items:
            raise StoreError("فاکتور هیچ سطری ندارد.")
        wh_id = self.resolve_warehouse_id(warehouse_id)
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)

        prepared: List[Dict[str, Any]] = []
        needed: Dict[int, int] = {}
        for item in items:
            pid = item.get("product_id")
            qty = int(item.get("qty") or 0)
            price = int(item.get("unit_price") or 0)
            if not pid:
                raise StoreError("برای فروش باید کالا از فهرست انبار انتخاب شود.")
            if qty <= 0:
                raise StoreError("تعداد فروش باید بزرگ‌تر از صفر باشد.")
            if price < 0:
                raise StoreError("قیمت فروش نمی‌تواند منفی باشد.")
            prod = self.product(int(pid))
            if not prod:
                raise StoreError("کالای انتخاب‌شده در انبار پیدا نشد.")
            needed[int(pid)] = needed.get(int(pid), 0) + qty
            prepared.append({"product_id": int(pid), "qty": qty, "unit_price": price,
                             "name": prod["name"]})

        problems = []
        for pid, qty in needed.items():
            prod = self.product(pid)
            wh_qty = int(self.stock_in_warehouse(int(pid), wh_id)["qty"])
            if wh_qty < qty:
                problems.append({"name": prod["name"], "qty": qty, "stock": wh_qty})
        if problems and not allow_negative:
            raise InsufficientStock(problems)

        total = 0
        total_cost = 0
        profit_total = 0
        # عکس‌برداری از قیمت خرید قبل از هر تغییر (برای همان انبار)
        for row, unit_cost in zip(prepared, self._sale_unit_costs(prepared, wh_id)):
            prod = self.product(row["product_id"])
            row["unit_cost"] = unit_cost
            row["total"] = row["qty"] * row["unit_price"]
            row["profit"] = (row["unit_price"] - unit_cost) * row["qty"]
            total += row["total"]
            total_cost += unit_cost * row["qty"]
            profit_total += row["profit"]

        extras = self._invoice_extras(total, discount, shipping)
        subtotal = extras["subtotal"]
        discount = extras["discount"]
        shipping = extras["shipping"]
        total = extras["total"]
        profit_total = profit_total - discount + shipping

        # نوشتن فاکتور به‌صورت یک‌جا (یا همهٔ سطرها ثبت می‌شود یا هیچ‌کدام)
        with self._tx():
            number = (to_latin_digits(invoice_no.strip())
                      or self._allocate_invoice_no("sell", jy))
            party_clean = self._clean_party_name(party)
            party_norm = normalize_key(party_clean)
            cur = self._x(
                "INSERT INTO invoices(kind, gdate, jdate, jyear, jmonth, party, party_norm, "
                "invoice_no, note, total, total_cost, profit, discount, shipping, "
                "warehouse_id) "
                "VALUES('sell', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (gdate, jdate, jy, jm, party_clean, party_norm, number, note.strip(),
                 total, total_cost, profit_total, discount, shipping, wh_id))
            invoice_id = int(cur.lastrowid)
            if party_clean:
                self._ensure_party(party_clean, "customer")
            paid_amount = self._record_invoice_payment(
                invoice_id, "sell", total, paid, party_clean, gdate, jdate, jy, jm)

            for row in prepared:
                self._x(
                    "INSERT INTO invoice_lines(invoice_id, product_id, qty, unit_price, unit_cost, total, profit) "
                    "VALUES(?, ?, ?, ?, ?, ?, ?)",
                    (invoice_id, row["product_id"], row["qty"], row["unit_price"],
                     row["unit_cost"], row["total"], row["profit"]))
                self._x(
                    "INSERT INTO movements(product_id, kind, qty_delta, unit_price, unit_cost, "
                    "gdate, jdate, jyear, jmonth, invoice_id, note, warehouse_id) "
                    "VALUES(?, 'sell', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (row["product_id"], -row["qty"], row["unit_price"], row["unit_cost"],
                     gdate, jdate, jy, jm, invoice_id, party.strip(), wh_id))
                self._recalc_with(int(row["product_id"]))
            self._invalidate()
        return {"invoice_id": invoice_id, "invoice_no": number, "total": total,
                "subtotal": subtotal, "discount": discount, "shipping": shipping,
                "paid": paid_amount, "remaining": max(total - paid_amount, 0),
                "profit": profit_total, "cost": total_cost, "lines": len(prepared),
                "jdate": jdate, "negative": bool(problems), "warehouse_id": wh_id}

    # -------------------------------------------------- ویرایش فاکتور خرید/فروش
    def update_invoice(self, invoice_id: int, items: Sequence[Dict[str, Any]],
                       jy: int, jm: int, jd: int, party: str = "", note: str = "",
                       invoice_no: Optional[str] = None,
                       allow_negative: bool = False,
                       warehouse_id: Optional[int] = None,
                       paid: Optional[int] = None,
                       discount: Optional[int] = None,
                       shipping: Optional[int] = None) -> Dict[str, Any]:
        """ویرایش فاکتور خرید یا فروش.

        سطرهای قبلی پاک و سطرهای تازه نوشته می‌شوند؛ بعد موجودی و میانگین قیمت
        همهٔ کالاهای درگیر از روی گردش‌های باقی‌مانده بازسازی می‌شود. پس سود ماه،
        موجودی انبار و ارزش انبار همه با هم درست می‌مانند.
        """
        inv = self.invoice(int(invoice_id))
        if not inv:
            raise StoreError("فاکتور پیدا نشد.")
        if not items:
            raise StoreError("فاکتور هیچ سطری ندارد.")
        kind = inv["kind"]
        is_sell = kind == "sell"
        old_payments = [dict(r) for r in self.db.query(
            "SELECT * FROM payments WHERE invoice_id=? ORDER BY id",
            (int(invoice_id),))]
        # پرداختِ خودکار همراه فاکتور (یا تسویهٔ مهاجرت) با تغییر جمع فاکتور
        # بازنویسی می‌شود؛ اما دریافت/پرداخت‌های بعدی سند مستقل دارند و نباید
        # با ویرایش فاکتور تاریخ، شماره سند و توضیحشان از بین برود.
        auto_rows = [p for p in old_payments
                     if str(p.get("source")) in ("invoice", "settled")]
        other_rows = [p for p in old_payments
                      if str(p.get("source")) not in ("invoice", "settled")]
        old_cash_effect = int(old_payments[0]["cash_effect"]) if old_payments else 1
        paid_before = sum(int(p["amount"] or 0) for p in old_payments)
        other_paid = sum(int(p["amount"] or 0) for p in other_rows)
        wh_id = self.resolve_warehouse_id(
            warehouse_id if warehouse_id is not None else inv.get("warehouse_id"))
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)
        old_products = [int(r["product_id"]) for r in self.db.query(
            "SELECT DISTINCT product_id FROM movements WHERE invoice_id=?", (int(invoice_id),))]

        prepared: List[Dict[str, Any]] = []
        new_products: List[str] = []
        for item in items:
            qty = int(item.get("qty") or 0)
            price = int(item.get("unit_price") or 0)
            if qty <= 0:
                raise StoreError("تعداد هر سطر باید بزرگ‌تر از صفر باشد.")
            if price < 0:
                raise StoreError("قیمت نمی‌تواند منفی باشد.")
            pid = item.get("product_id")
            if is_sell and not pid:
                raise StoreError("برای فروش باید کالا از فهرست انبار انتخاب شود.")
            if not pid:
                pid, created = self.resolve_product_id(
                    item.get("name") or "", item.get("brand") or "",
                    item.get("category") or "")
                if created:
                    new_products.append(clean_display_name(item.get("name") or ""))
            prepared.append({"product_id": int(pid), "qty": qty, "unit_price": price})

        total = 0
        total_cost = 0
        profit_total = 0
        with self._tx():
            # گردش‌های قبلی همین فاکتور در جای خودشان به‌روز می‌شوند و از دفتر
            # پاک نمی‌شوند؛ اگر پاک و از نو در انتهای دفتر نوشته شوند، فاکتور
            # خریدی که اصلاح شده بعد از فروشی می‌نشیند که با آن انجام شده و
            # میانگین قیمت و لایه‌های FIFO به هم می‌ریزد.
            old_rows: Dict[int, List[Dict[str, Any]]] = {}
            for movement in self._x(
                    "SELECT * FROM movements WHERE invoice_id=? ORDER BY id",
                    (int(invoice_id),)).fetchall():
                old_rows.setdefault(int(movement["product_id"]), []).append(
                    dict(movement))
            self._x("DELETE FROM invoice_lines WHERE invoice_id=?", (int(invoice_id),))

            if is_sell:
                needed: Dict[int, int] = {}
                for row in prepared:
                    needed[row["product_id"]] = needed.get(row["product_id"], 0) + row["qty"]
                problems = []
                for pid, qty in needed.items():
                    prod = self.product(pid)
                    wh_qty = self._stock_excluding_invoice(int(pid), wh_id, int(invoice_id))
                    if wh_qty < qty:
                        problems.append({"name": prod["name"], "qty": qty, "stock": wh_qty})
                if problems and not allow_negative:
                    raise InsufficientStock(problems)

            # بهای تمام‌شدهٔ سطرهای فروش پایین‌تر (همگام‌سازی سود) از روی دفتر
            # گردش‌ها نوشته می‌شود؛ این‌جا فقط ساختار سطرها و گردش‌ها ساخته می‌شود.
            for row in prepared:
                pid = int(row["product_id"])
                qty = int(row["qty"])
                price = int(row["unit_price"])
                row["total"] = qty * price
                total += row["total"]
                queue = old_rows.get(pid) or []
                movement = queue.pop(0) if queue else None
                old_rows[pid] = queue
                delta = -qty if is_sell else qty
                if movement is not None:
                    self._x(
                        "UPDATE movements SET kind=?, qty_delta=?, unit_price=?, "
                        "unit_cost=?, gdate=?, jdate=?, jyear=?, jmonth=?, note=?, "
                        "warehouse_id=? WHERE id=?",
                        ("sell" if is_sell else "buy", delta, price, 0, gdate, jdate,
                         jy, jm, party.strip(), wh_id, int(movement["id"])))
                else:
                    self._x(
                        "INSERT INTO movements(product_id, kind, qty_delta, unit_price, "
                        "unit_cost, gdate, jdate, jyear, jmonth, invoice_id, note, "
                        "warehouse_id) VALUES(?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?)",
                        (pid, "sell" if is_sell else "buy", delta, price, gdate, jdate,
                         jy, jm, int(invoice_id), party.strip(), wh_id))
                row["unit_cost"] = 0
                row["profit"] = 0
                self._x(
                    "INSERT INTO invoice_lines(invoice_id, product_id, qty, unit_price, "
                    "unit_cost, total, profit) VALUES(?, ?, ?, ?, ?, ?, ?)",
                    (int(invoice_id), pid, qty, price, row["unit_cost"], row["total"],
                     row["profit"]))

            # سطرهایی که از فاکتور حذف شده‌اند، گردش انبارشان هم برداشته می‌شود
            for pid, leftovers in old_rows.items():
                for movement in leftovers:
                    self._x("DELETE FROM movements WHERE id=?", (int(movement["id"]),))

            number = (invoice_no or inv["invoice_no"] or "").strip()
            if not number:
                number = self._allocate_invoice_no(kind, jy)
            party_clean = self._clean_party_name(party)
            party_norm = normalize_key(party_clean)
            if party_clean:
                self._ensure_party(party_clean, "customer" if is_sell else "supplier")
            disc_arg = inv.get("discount") or 0 if discount is None else discount
            ship_arg = inv.get("shipping") or 0 if shipping is None else shipping
            extras = self._invoice_extras(total, disc_arg, ship_arg)
            discount = extras["discount"]
            shipping = extras["shipping"]
            total = extras["total"]
            if is_sell:
                profit_total = profit_total - discount + shipping
            if other_paid > int(total):
                raise StoreError(
                    f"این فاکتور {format_num(other_paid, fa=False)} تومان دریافت/پرداخت "
                    "جداگانه دارد؛ جمع فاکتور نمی‌تواند کمتر از آن باشد. اول آن اسناد را "
                    "از صندوق اصلاح یا حذف کن.")
            if paid is not None and int(paid) > int(total):
                raise StoreError(
                    f"مبلغ دریافتی ({format_num(int(paid), fa=False)} تومان) از جمع فاکتور "
                    f"({format_num(int(total), fa=False)} تومان) بیشتر است.")
            self._x(
                "UPDATE invoices SET gdate=?, jdate=?, jyear=?, jmonth=?, party=?, "
                "party_norm=?, invoice_no=?, note=?, total=?, total_cost=?, profit=?, "
                "discount=?, shipping=?, warehouse_id=? WHERE id=?",
                (gdate, jdate, jy, jm, party_clean, party_norm, number, note.strip(), total,
                 total_cost, profit_total, discount, shipping, wh_id, int(invoice_id)))
            if not party_clean and other_rows:
                raise StoreError(
                    "این فاکتور دریافت/پرداخت جداگانه دارد؛ برای خالی‌کردن طرف حساب "
                    "اول آن اسناد را از صندوق حذف یا جابه‌جا کن.")
            paid_target = (min(int(paid), int(total)) if paid is not None
                           else min(paid_before, int(total)))
            # سهم پرداختِ خودکار = کل دریافتی خواسته‌شده منهای اسناد جداگانه.
            # اسناد جداگانه هرگز کم نمی‌شوند تا پول/سند کسی از بین نرود.
            auto_target = max(paid_target - other_paid, 0)
            if auto_rows:
                first = auto_rows[0]
                if auto_target > 0:
                    self._x(
                        "UPDATE payments SET amount=?, gdate=?, jdate=?, jyear=?, jmonth=?, "
                        "party=?, party_norm=? WHERE id=?",
                        (auto_target, gdate, jdate, int(jy), int(jm), party_clean,
                         party_norm, int(first["id"])))
                for extra in auto_rows[1:] + ([first] if auto_target <= 0 else []):
                    self._x("DELETE FROM payments WHERE id=?", (int(extra["id"]),))
            elif auto_target > 0:
                direction = "in" if is_sell else "out"
                pay_number = self._allocate_payment_no(direction, int(jy))
                self._x(
                    "INSERT INTO payments(direction, amount, gdate, jdate, jyear, jmonth, "
                    "party, party_norm, invoice_id, source, method, cash_effect, "
                    "invoice_no, note) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, 'invoice', "
                    "'cash', ?, ?, ?)",
                    (direction, auto_target, gdate, jdate, int(jy), int(jm), party_clean,
                     party_norm, int(invoice_id), 1 if old_cash_effect else 0, pay_number,
                     "دریافت همراه فاکتور" if direction == "in"
                     else "پرداخت همراه فاکتور"))
            # طرف حسابِ اسناد بعدی هم با فاکتور یکی می‌ماند تا گردش حسابِ
            # مشتری/تأمین‌کننده از هم جدا نشود.
            self._x("UPDATE payments SET party=?, party_norm=? WHERE invoice_id=?",
                    (party_clean, party_norm, int(invoice_id)))
            self._sync_invoice_paid(int(invoice_id))
            # هر چیزی که به این فاکتور وابسته است (موجودی، سود فروش‌های بعدی،
            # برگشت از فروش‌ها و جمع بهای تمام‌شده) از روی همان دفتر تازه می‌شود.
            affected = (set(old_products)
                        | {int(r["product_id"]) for r in prepared})
            for pid in affected:
                self._recalc_with(int(pid))
            self._sync_sale_profits_in_tx(affected)
            current = self.invoice(int(invoice_id)) or {}
            profit_total = int(current.get("profit") or 0)
            total_cost = int(current.get("total_cost") or 0)
            paid_amount = self.invoice_paid(int(invoice_id))
            self._invalidate()
        return {"invoice_id": int(invoice_id), "invoice_no": number, "kind": kind,
                "total": total, "subtotal": extras["subtotal"],
                "discount": discount, "shipping": shipping,
                "paid": paid_amount,
                "remaining": max(int(total) - int(paid_amount), 0),
                "profit": profit_total, "cost": total_cost,
                "lines": len(prepared), "jdate": jdate, "new_products": new_products}

    # -------------------------------------------------- همگام‌سازی سود فروش
    # سود هر سطر فروش موقع ثبت «قفل» می‌شود تا با تغییر قیمت‌های بعدی عوض نشود؛
    # اما اگر خودِ فاکتور خرید (قیمت یا تعداد) اصلاح یا حذف شود، عدد قفل‌شده با
    # دفتر گردش‌ها نمی‌خواند و سود فروش قدیمی می‌ماند. این بخش بهای درست را از
    # روی همان دفتر بازمی‌سازد و «کنترل» آن را در consistency_check گزارش می‌دهد.
    def _product_valuation(self, pid: int) -> str:
        row = self.db.one("SELECT valuation_method FROM products WHERE id=?", (int(pid),))
        return str((row["valuation_method"] if row else DEFAULT_VALUATION)
                   or DEFAULT_VALUATION)

    def _sale_products(self) -> List[int]:
        return [int(r["product_id"]) for r in self.db.query(
            "SELECT DISTINCT product_id FROM movements WHERE kind='sell'")]

    @staticmethod
    def _moving_sale_costs(rows: Iterable[Any], fallback: int) -> Dict[int, int]:
        """بهای هر گردش فروش با میانگین متحرک، به ترتیب همین گردش‌ها."""
        stock = 0
        avg = 0
        last_buy = 0
        costs: Dict[int, int] = {}
        for m in rows:
            kind = m["kind"]
            qty = int(m["qty_delta"])
            price = int(m["unit_price"] or 0)
            if kind == "buy":
                new_stock = stock + qty
                avg = (int(round((stock * avg + qty * price) / new_stock))
                       if new_stock > 0 else price)
                stock = new_stock
                last_buy = price
            elif kind == "adjust":
                if qty > 0:
                    cost = price if price else int(m["unit_cost"] or 0) or avg
                    new_stock = stock + qty
                    avg = (int(round((stock * avg + qty * cost) / new_stock))
                           if new_stock > 0 else cost)
                    stock = new_stock
                else:
                    stock += qty
            else:   # sell
                costs[int(m["id"])] = (avg if stock > 0
                                        else (last_buy or avg or fallback))
                stock += qty
        return costs

    @staticmethod
    def _fifo_sale_costs(rows: Iterable[Any], fallback: int) -> Dict[int, int]:
        """بهای هر گردش فروش با FIFO، به ترتیب همین گردش‌ها."""
        layers: List[List[int]] = []
        stock = 0
        value = 0
        costs: Dict[int, int] = {}

        def _consume(take: int) -> int:
            nonlocal value
            consumed = 0
            while take > 0 and layers:
                lq, lc = layers[0]
                use = min(lq, take)
                consumed += use * lc
                layers[0][0] = lq - use
                take -= use
                if layers[0][0] == 0:
                    layers.pop(0)
            value -= consumed
            return consumed

        for m in rows:
            kind = m["kind"]
            qty = int(m["qty_delta"])
            price = int(m["unit_price"] or 0)
            unit_cost = int(m["unit_cost"] or 0)
            if kind == "buy":
                layers.append([qty, price])
                stock += qty
                value += qty * price
            elif kind == "adjust":
                if qty > 0:
                    cost = unit_cost or (value // stock if stock > 0 else price)
                    layers.append([qty, cost])
                    stock += qty
                    value += qty * cost
                else:
                    _consume(-qty)
                    stock += qty
            else:   # sell
                consumed = _consume(-qty)
                stock += qty
                costs[int(m["id"])] = (int(round(consumed / -qty)) if consumed
                                        else fallback)
        return costs

    def _ledger_sale_costs(self, products: Optional[Sequence[int]] = None) \
            -> Dict[int, int]:
        """بهای تمام‌شدهٔ هر گردش فروش از روی دفتر گردش‌های همان انبار.

        خروجی نگاشت ``movement_id`` → بهای هر واحد است. ترتیب بازپخش همان ترتیب
        ثبت گردش‌هاست (شناسه)، یعنی همان ترتیبی که موقع ثبت فروش مبنای محاسبه بود.
        اگر در آن لحظه موجودی منفی بوده (فروش بیشتر از انبار)، مثل خود برنامه
        قیمت خرید شناخته‌شدهٔ کالا به‌عنوان جایگزین گرفته می‌شود.
        """
        pids = (self._sale_products() if products is None
                else sorted({int(p) for p in products}))
        costs: Dict[int, int] = {}
        for pid in pids:
            method = self._product_valuation(pid)
            prod = self.product(pid) or {}
            fallback = int(prod.get("avg_cost") or prod.get("last_buy_price") or 0)
            by_wh: Dict[int, List[Any]] = {}
            for m in self.db.query(
                    "SELECT * FROM movements WHERE product_id=? "
                    "ORDER BY warehouse_id, id", (int(pid),)):
                by_wh.setdefault(int(m["warehouse_id"] or 1), []).append(m)
            for wrows in by_wh.values():
                if method == "fifo":
                    costs.update(self._fifo_sale_costs(wrows, fallback))
                else:
                    costs.update(self._moving_sale_costs(wrows, fallback))
        return costs

    def _sale_cost_updates(self, products: Optional[Sequence[int]] = None) \
            -> List[Dict[str, Any]]:
        """سطرهای فروشی که بهای قفل‌شده‌شان با دفتر گردش‌ها نمی‌خواند.

        هر سطر فروش با گردش فروش هم‌نامش (همان فاکتور، همان کالا و به همان
        ترتیب) جفت می‌شود؛ اگر تعدادشان جفت نشود، برای اینکه سود اشتباهی نوشته
        نشود آن گروه دست‌نخورده می‌ماند.
        """
        costs = self._ledger_sale_costs(products)
        lines: Dict[tuple, List[Dict[str, Any]]] = {}
        for line in self.db.query(
                "SELECT l.id, l.invoice_id, l.product_id, l.qty, l.unit_price, l.unit_cost "
                "FROM invoice_lines l JOIN invoices i ON i.id=l.invoice_id "
                "WHERE i.kind='sell' ORDER BY l.invoice_id, l.id"):
            lines.setdefault((int(line["invoice_id"]), int(line["product_id"])),
                             []).append(dict(line))
        movements: Dict[tuple, List[int]] = {}
        for m in self.db.query(
                "SELECT id, invoice_id, product_id FROM movements WHERE kind='sell' "
                "ORDER BY invoice_id, id"):
            if m["invoice_id"] is None:
                continue
            movements.setdefault((int(m["invoice_id"]), int(m["product_id"])),
                                 []).append(int(m["id"]))
        updates: List[Dict[str, Any]] = []
        for key, rows in lines.items():
            movement_ids = movements.get(key) or []
            if len(movement_ids) != len(rows):
                continue
            for line, movement_id in zip(rows, movement_ids):
                if movement_id not in costs:
                    continue
                cost = int(costs[movement_id])
                if int(line["unit_cost"] or 0) == cost:
                    continue
                qty = int(line["qty"] or 0)
                price = int(line["unit_price"] or 0)
                updates.append({"line_id": int(line["id"]),
                                "invoice_id": int(line["invoice_id"]),
                                "product_id": int(line["product_id"]),
                                "movement_id": int(movement_id),
                                "qty": qty, "unit_price": price,
                                "old_cost": int(line["unit_cost"] or 0),
                                "unit_cost": cost,
                                "profit": (price - cost) * qty})
        return updates

    def sale_cost_drift(self, products: Optional[Sequence[int]] = None) \
            -> List[Dict[str, Any]]:
        """کنترل سود: فهرست سطرهای فروشی که با دفتر خرید هماهنگ نیستند."""
        return self._sale_cost_updates(products)

    def _apply_sale_costs_in_tx(self, updates: Sequence[Dict[str, Any]]) -> None:
        """نوشتن بهای تازهٔ سطرها و بازمحاسبهٔ جمع بهای تمام‌شده/سود فاکتورها."""
        invoices: Dict[int, None] = {}
        for update in updates:
            self._x("UPDATE invoice_lines SET unit_cost=?, profit=? WHERE id=?",
                    (int(update["unit_cost"]), int(update["profit"]),
                     int(update["line_id"])))
            if update.get("movement_id"):
                self._x("UPDATE movements SET unit_cost=? WHERE id=?",
                        (int(update["unit_cost"]), int(update["movement_id"])))
            invoices[int(update["invoice_id"])] = None
        for invoice_id in invoices:
            row = self._x(
                "SELECT COALESCE(SUM(l.unit_cost * l.qty), 0) AS cost, "
                "       COALESCE(SUM(l.profit), 0) AS profit, "
                "       COALESCE(i.discount, 0) AS discount, "
                "       COALESCE(i.shipping, 0) AS shipping "
                "FROM invoice_lines l JOIN invoices i ON i.id=l.invoice_id "
                "WHERE l.invoice_id=?", (int(invoice_id),)).fetchone()
            if row is None:
                continue
            self._x("UPDATE invoices SET total_cost=?, profit=? WHERE id=?",
                    (int(row["cost"]),
                     int(row["profit"]) - int(row["discount"]) + int(row["shipping"]),
                     int(invoice_id)))

    def _sync_sell_returns_in_tx(self, products: Sequence[int]) -> int:
        """هماهنگ‌کردن برگشت از فروش‌ها با بهای تازهٔ سطر فروش مبدأ."""
        pids = {int(p) for p in products}
        if not pids:
            return 0
        changed = 0
        for doc in self._x(
                "SELECT id, original_invoice_id FROM returns "
                "WHERE kind='sell_return' ORDER BY id").fetchall():
            return_id = int(doc["id"])
            lines = [dict(r) for r in self._x(
                "SELECT id, product_id, qty, unit_price, unit_cost FROM return_lines "
                "WHERE return_id=? ORDER BY id", (return_id,)).fetchall()]
            if not any(int(line["product_id"]) in pids for line in lines):
                continue
            original = int(doc["original_invoice_id"] or 0)
            costs: Dict[int, int] = {}
            if original:
                for line in self._x(
                        "SELECT product_id, unit_cost FROM invoice_lines "
                        "WHERE invoice_id=? ORDER BY id", (original,)).fetchall():
                    costs.setdefault(int(line["product_id"]), int(line["unit_cost"] or 0))
            total_cost = 0
            profit_total = 0
            touched = False
            for line in lines:
                pid = int(line["product_id"])
                cost = costs.get(pid, int(line["unit_cost"] or 0))
                qty = int(line["qty"] or 0)
                price = int(line["unit_price"] or 0)
                total_cost += cost * qty
                profit_total += -((price - cost) * qty)
                if cost != int(line["unit_cost"] or 0):
                    self._x("UPDATE return_lines SET unit_cost=?, profit=? WHERE id=?",
                            (cost, -((price - cost) * qty), int(line["id"])))
                    self._x("UPDATE movements SET unit_cost=? "
                            "WHERE return_id=? AND product_id=?",
                            (cost, return_id, pid))
                    touched = True
            if touched:
                self._x("UPDATE returns SET total_cost=?, profit=? WHERE id=?",
                        (total_cost, profit_total, return_id))
                changed += 1
        return changed

    def _sync_sale_profits_in_tx(self, products: Sequence[int]) -> Dict[str, Any]:
        """(داخل تراکنش) هماهنگ‌سازی سود فروش‌ها با دفتر گردش‌ها.

        چون بهای برگشت از فروش از سطر فروش گرفته می‌شود و خودش هم یک گردش انبار
        است، چند گذر کوتاه تکرار می‌شود تا هر دو طرف با هم جفت شوند.
        """
        pids = sorted({int(p) for p in products})
        empty = {"lines": 0, "invoices": 0, "profit_delta": 0, "returns": 0}
        if not pids:
            return empty
        before = {int(r["id"]): int(r["profit"] or 0) for r in self.db.query(
            "SELECT id, profit FROM invoices WHERE kind='sell'")}
        lines = 0
        invoices: Dict[int, None] = {}
        returns = 0
        for _round in range(3):
            updates = self._sale_cost_updates(pids)
            for update in updates:
                invoices[int(update["invoice_id"])] = None
            lines += len(updates)
            self._apply_sale_costs_in_tx(updates)
            changed_returns = self._sync_sell_returns_in_tx(pids)
            returns += changed_returns
            if not updates and not changed_returns:
                break
        after = {int(r["id"]): int(r["profit"] or 0) for r in self.db.query(
            "SELECT id, profit FROM invoices WHERE kind='sell'")}
        delta = sum(after.get(invoice_id, 0) - before.get(invoice_id, 0)
                    for invoice_id in invoices)
        self._invalidate()
        return {"lines": lines, "invoices": len(invoices),
                "profit_delta": int(delta), "returns": returns}

    def sync_sale_costs(self, products: Optional[Sequence[int]] = None,
                        apply: bool = True) -> Dict[str, Any]:
        """هماهنگ‌سازی سود فاکتورهای فروش با دفتر خرید (کنترل دستی و خودکار).

        خروجی: تعداد سطرهای اصلاح‌شده، تعداد فاکتورها و تغییر جمع سود.
        با ``apply=False`` فقط گزارش می‌دهد و چیزی نمی‌نویسد.
        """
        if not apply:
            updates = self._sale_cost_updates(products)
            delta = 0
            for update in updates:
                delta += (update["profit"]
                          - (update["unit_price"] - update["old_cost"]) * update["qty"])
            return {"applied": False, "lines": len(updates),
                    "invoices": len({u["invoice_id"] for u in updates}),
                    "profit_delta": int(delta), "returns": 0,
                    "changes": updates}
        with self._tx():
            result = self._sync_sale_profits_in_tx(
                self._sale_products() if products is None else products)
        return {"applied": True, **result}

    # -------------------------------------------------- اطلاعات قیمت خرید
    def buy_price_info(self, product_id: int, limit: int = 4) -> Dict[str, Any]:
        """قیمت خرید جدید/قدیم یک کالا — برای نمایش هنگام فروش.

        اگر آخرین فاکتور خرید با قیمت جدیدتری ثبت شده باشد، این تابع تفاوت را
        برمی‌گرداند تا فروشنده بداند قیمت خرید عوض شده است.
        """
        rows = self.db.query(
            "SELECT unit_price, qty_delta, jdate FROM movements "
            "WHERE product_id=? AND kind='buy' ORDER BY id DESC LIMIT ?",
            (int(product_id), int(limit)))
        latest_price = int(rows[0]["unit_price"]) if rows else 0
        previous_price = int(rows[1]["unit_price"]) if len(rows) > 1 else 0
        product = self.product(int(product_id)) or {}
        avg = int(product.get("avg_cost") or 0)
        return {
            "latest_price": latest_price,
            "latest_jdate": rows[0]["jdate"] if rows else "",
            "latest_qty": int(rows[0]["qty_delta"]) if rows else 0,
            "previous_price": previous_price,
            "avg_cost": avg,
            "history": [{"unit_price": int(r["unit_price"]), "jdate": r["jdate"],
                         "qty": int(r["qty_delta"])} for r in rows],
            "changed": bool(latest_price and previous_price
                            and latest_price != previous_price),
            "differs_from_avg": bool(latest_price and avg and latest_price != avg),
        }

    # -------------------------------------------------- حذف کالا
    def product_history_count(self, product_id: int) -> int:
        return int(self.db.value("SELECT COUNT(*) FROM movements WHERE product_id=?",
                                 (int(product_id),), 0))

    def delete_product(self, product_id: int) -> Dict[str, Any]:
        """حذف کالا از انبار — فقط اگر هیچ سابقه‌ای (فاکتور/اصلاح) نداشته باشد."""
        prod = self.product(int(product_id))
        if not prod:
            raise StoreError("کالا پیدا نشد.")
        history = self.product_history_count(int(product_id))
        if history:
            raise StoreError(
                f"کالای «{prod['name']}» در {history} گردش انبار (فاکتور خرید/فروش یا "
                "اصلاح موجودی) استفاده شده است و حذفش سابقهٔ فروش و سود را خراب می‌کند.\n\n"
                "• اگر اشتباهی ثبت شده، اول همان فاکتور را از «تاریخچهٔ فاکتورها» حذف "
                "یا ویرایش کن.\n"
                "• اگر دیگر این جنس را کار نمی‌کنی، دکمهٔ «آرشیو» را بزن؛ از فهرست کنار "
                "می‌رود ولی سابقه‌اش محفوظ می‌ماند.")
        with self._tx():
            self._x("DELETE FROM adjust WHERE product_id=?", (int(product_id),))
            self._x("DELETE FROM movements WHERE product_id=?", (int(product_id),))
            self._x("DELETE FROM products WHERE id=?", (int(product_id),))
            self._invalidate()
        return {"id": int(product_id), "name": prod["name"],
                "stock": int(prod["stock"])}

    # -------------------------------------------------- اصلاح موجودی
    def add_adjustment(self, product_id: int, new_qty: Optional[int] = None,
                       delta: Optional[int] = None, unit_cost: Optional[int] = None,
                       note: str = "", jy: Optional[int] = None, jm: Optional[int] = None,
                       jd: Optional[int] = None,
                       warehouse_id: Optional[int] = None) -> Dict[str, Any]:
        """اصلاح موجودی (شمارش انبار) یا ورود موجودی اولیه در یک انبار."""
        prod = self.product(int(product_id))
        if not prod:
            raise StoreError("کالا پیدا نشد.")
        wh_id = self.resolve_warehouse_id(warehouse_id)
        if new_qty is None and delta is None:
            raise StoreError("مقدار جدید یا اختلاف موجودی لازم است.")
        if delta is None:
            delta = int(new_qty) - int(self.stock_in_warehouse(int(product_id), wh_id)["qty"])
        delta = int(delta)
        if delta == 0:
            return {"changed": False, "product": prod["name"], "delta": 0,
                    "warehouse_id": wh_id}
        if jy is None or jm is None or jd is None:
            jy, jm, jd = jalali.today()
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)
        with self._tx():
            cur = self._x(
                "INSERT INTO adjust(product_id, qty_delta, unit_cost, gdate, jdate, jyear, "
                "jmonth, note, warehouse_id) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (int(product_id), delta, int(unit_cost or 0), gdate, jdate, jy, jm,
                 note.strip(), wh_id))
            adjust_id = int(cur.lastrowid)
            self._x(
                "INSERT INTO movements(product_id, kind, qty_delta, unit_price, unit_cost, "
                "gdate, jdate, jyear, jmonth, adjust_id, note, warehouse_id) "
                "VALUES(?, 'adjust', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (int(product_id), delta, int(unit_cost or 0), int(unit_cost or 0),
                 gdate, jdate, jy, jm, adjust_id, note.strip(), wh_id))
            self._recalc_with(int(product_id))
        return {"changed": True, "product": prod["name"], "delta": delta,
                "warehouse_id": wh_id,
                "stock": self.product(int(product_id))["stock"]}

    # -------------------------------------------------- خدمات و هزینه‌ها
    def add_cash_entry(self, kind: str, title: str, amount: int, jy: int, jm: int, jd: int,
                       category: str = "", party: str = "", invoice_no: str = "",
                       note: str = "", received: Optional[int] = None) -> Dict[str, Any]:
        """ثبت یک «هزینه» (پول خارج‌شده) یا «خدمت» (درآمد بدون فروش کالا).

        برای خدمت می‌توان «مبلغ دریافتی» را جدا داد: اگر کمتر از مبلغ خدمت باشد،
        فقط همان مبلغ وارد صندوق می‌شود و اختلاف به حساب طرف حساب اضافه می‌گردد
        (در گردش حساب و صورت‌حسابش دیده می‌شود).
        """
        data = self._validate_cash(kind, title, amount, received)
        party_clean = self._clean_party_name(party)
        party_norm = normalize_key(party_clean)
        if data["kind"] == "expense" and data["received"] < data["amount"] and not party_clean:
            raise StoreError(
                "این هزینه کامل پرداخت نشده است؛ برای اینکه باقی‌مانده به حساب کسی "
                "بماند، طرف حساب (طلبکار) را وارد کن.")
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)
        with self._tx():
            number = (to_latin_digits(invoice_no.strip())
                      or self._allocate_invoice_no(data["kind"], jy))
            cur = self._x(
                "INSERT INTO cash_entries(kind, title, category, amount, cash_amount, party, "
                "party_norm, invoice_no, note, gdate, jdate, jyear, jmonth) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (data["kind"], data["title"], category.strip(), data["amount"],
                 data["received"], party_clean, party_norm, number, note.strip(),
                 gdate, jdate, jy, jm))
            entry_id = int(cur.lastrowid)
            if party_clean:
                # حساب طرف حساب ساخته می‌شود تا مانده و گردشش قابل دیدن باشد
                self._ensure_party(party_clean, "customer")
        return {"id": entry_id, "kind": data["kind"], "invoice_no": number,
                "kind_label": CASH_KINDS[data["kind"]], "title": data["title"],
                "amount": data["amount"], "received": data["received"],
                "party": party_clean, "due": data["amount"] - data["received"],
                "jdate": jdate, "month": self.month_totals(jy, jm)}

    def update_cash_entry(self, entry_id: int, kind: str, title: str, amount: int,
                          jy: int, jm: int, jd: int, category: str = "", party: str = "",
                          invoice_no: str = "", note: str = "",
                          received: Optional[int] = None) -> Dict[str, Any]:
        """ویرایش یک ثبت خدمات/هزینه (تاریخ و ماه هم قابل تغییر است)."""
        existing = self.cash_entry(entry_id)
        if not existing:
            raise StoreError("ثبت مورد نظر پیدا نشد.")
        if received is None:
            # مبلغ دریافتی/پرداختی قبلی حفظ می‌شود مگر آنکه صریحاً عوض شود
            received = int(existing.get("cash_amount") or 0)
        data = self._validate_cash(kind, title, amount, received)
        party_clean = self._clean_party_name(party)
        party_norm = normalize_key(party_clean)
        if data["kind"] == "expense" and data["received"] < data["amount"] and not party_clean:
            raise StoreError(
                "این هزینه کامل پرداخت نشده است؛ برای اینکه باقی‌مانده به حساب کسی "
                "بماند، طرف حساب (طلبکار) را وارد کن.")
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)
        # شمارهٔ سند خودکار است؛ اگر ثبت قبلی شماره داشته باشد همان می‌ماند
        number = (invoice_no or existing["invoice_no"] or "").strip()
        if not number:
            number = self.peek_invoice_no(data["kind"], jy)
        self.db.execute(
            "UPDATE cash_entries SET kind=?, title=?, category=?, amount=?, cash_amount=?, "
            "party=?, party_norm=?, invoice_no=?, note=?, gdate=?, jdate=?, jyear=?, "
            "jmonth=? WHERE id=?",
            (data["kind"], data["title"], category.strip(), data["amount"],
             data["received"], party_clean, party_norm, number, note.strip(),
             gdate, jdate, jy, jm, int(entry_id)))
        if party_clean:
            self._ensure_party(party_clean, "customer")
        return {"id": int(entry_id), "kind": data["kind"], "invoice_no": number,
                "kind_label": CASH_KINDS[data["kind"]], "title": data["title"],
                "amount": data["amount"], "received": data["received"],
                "party": party_clean, "due": data["amount"] - data["received"],
                "jdate": jdate,
                "month": self.month_totals(jy, jm)}

    @staticmethod
    def _validate_cash(kind: str, title: str, amount,
                       received: Optional[int] = None) -> Dict[str, Any]:
        kind = (kind or "").strip()
        if kind not in CASH_KINDS:
            raise StoreError("نوع ثبت باید «هزینه» یا «خدمت» باشد.")
        clean_title = clean_display_name(title)
        if not clean_title:
            raise StoreError("عنوان (شرح) نمی‌تواند خالی باشد.")
        try:
            value = int(amount or 0)
        except (TypeError, ValueError):
            raise StoreError("مبلغ باید عدد باشد.")
        if value <= 0:
            raise StoreError("مبلغ باید بزرگ‌تر از صفر باشد.")
        if received is None:
            received_value = value
        else:
            try:
                received_value = int(received or 0)
            except (TypeError, ValueError):
                raise StoreError("مبلغ دریافتی باید عدد باشد.")
            if received_value < 0:
                raise StoreError("مبلغ دریافتی نمی‌تواند منفی باشد.")
            if received_value > value:
                label = "هزینه" if kind == "expense" else "خدمت"
                paid_word = "پرداختی" if kind == "expense" else "دریافتی"
                raise StoreError(
                    f"مبلغ {paid_word} ({format_num(received_value, fa=False)} تومان) از مبلغ "
                    f"{label} ({format_num(value, fa=False)} تومان) بیشتر است؛ برای "
                    "پیش‌پرداخت، مبلغ را در دفتر صندوق به‌عنوان دریافت از مشتری ثبت کن.")
        return {"kind": kind, "title": clean_title, "amount": value,
                "received": received_value}

    def cash_categories(self, kind: Optional[str] = None) -> List[str]:
        """دسته‌های خدمات/هزینه: پیش‌فرض‌ها + هر دسته‌ای که کاربر خودش نوشته."""
        sql = "SELECT DISTINCT category FROM cash_entries WHERE TRIM(category)<>''"
        params: List[Any] = []
        if kind in ("service", "expense"):
            sql += " AND kind=?"
            params.append(kind)
        rows = self.db.query(sql + " ORDER BY category", tuple(params))
        names: List[str] = []
        seen: set[str] = set()
        for name in list(categories_for(kind) if kind in ("service", "expense") else ()) + \
                [str(r["category"]) for r in rows]:
            clean = clean_display_name(name)
            key = normalize(clean)
            if clean and key and key not in seen:
                seen.add(key)
                names.append(clean)
        return names

    def cash_entry(self, entry_id: int) -> Optional[Dict[str, Any]]:
        row = self.db.one("SELECT * FROM cash_entries WHERE id=?", (int(entry_id),))
        if not row:
            return None
        d = dict(row)
        d["kind_label"] = CASH_KINDS.get(d["kind"], d["kind"])
        d["signed_amount"] = -int(d["amount"]) if d["kind"] == "expense" else int(d["amount"])
        return d

    def delete_cash_entry(self, entry_id: int) -> Dict[str, Any]:
        entry = self.cash_entry(entry_id)
        if not entry:
            raise StoreError("ثبت مورد نظر پیدا نشد.")
        self.db.execute("DELETE FROM cash_entries WHERE id=?", (int(entry_id),))
        return {"kind": entry["kind"], "kind_label": entry["kind_label"],
                "title": entry["title"], "amount": int(entry["amount"]),
                "month": self.month_totals(int(entry["jyear"]), int(entry["jmonth"]))}

    def list_cash_entries(self, kind: Optional[str] = None, jy: Optional[int] = None,
                          jm: Optional[int] = None, from_iso: Optional[str] = None,
                          to_iso: Optional[str] = None, text: str = "",
                          limit: int = 2000) -> List[Dict[str, Any]]:
        """فهرست خدمات و هزینه‌ها با فیلتر نوع، ماه، بازهٔ تاریخ و جست‌وجوی متنی."""
        sql = "SELECT * FROM cash_entries WHERE 1=1"
        params: List[Any] = []
        if kind in CASH_KINDS:
            sql += " AND kind=?"
            params.append(kind)
        if jy is not None:
            sql += " AND jyear=?"
            params.append(int(jy))
        if jm is not None:
            sql += " AND jmonth=?"
            params.append(int(jm))
        if from_iso:
            sql += " AND gdate>=?"
            params.append(from_iso)
        if to_iso:
            sql += " AND gdate<=?"
            params.append(to_iso)
        sql += " ORDER BY gdate DESC, id DESC LIMIT ?"
        params.append(int(limit))
        rows = [dict(r) for r in self.db.query(sql, tuple(params))]
        needle = normalize(text)
        if needle:
            def matches(row: Dict[str, Any]) -> bool:
                fields = (row.get("title", ""), row.get("category", ""),
                          row.get("party", ""), row.get("note", ""),
                          row.get("invoice_no", ""), row.get("jdate", ""),
                          CASH_KINDS.get(row.get("kind", ""), ""))
                return any(needle in normalize(field) for field in fields)
            rows = [r for r in rows if matches(r)]
        for row in rows:
            row["kind_label"] = CASH_KINDS.get(row["kind"], row["kind"])
            row["signed_amount"] = (-int(row["amount"]) if row["kind"] == "expense"
                                    else int(row["amount"]))
            row["received"] = (int(row.get("cash_amount") or 0)
                               if row["kind"] == "service" else int(row["amount"]))
            row["due"] = int(row["amount"]) - int(row["received"])
        return rows

    def month_cash_entries(self, jy: int, jm: int) -> List[Dict[str, Any]]:
        return self.list_cash_entries(jy=jy, jm=jm)

    def month_cash_totals(self, jy: int, jm: int) -> Dict[str, Any]:
        row = self.db.one(
            "SELECT COALESCE(SUM(CASE WHEN kind='service' THEN amount END),0) AS service_total,"
            " COALESCE(SUM(CASE WHEN kind='service' THEN 1 END),0) AS service_count,"
            " COALESCE(SUM(CASE WHEN kind='expense' THEN amount END),0) AS expense_total,"
            " COALESCE(SUM(CASE WHEN kind='expense' THEN 1 END),0) AS expense_count"
            " FROM cash_entries WHERE jyear=? AND jmonth=?", (int(jy), int(jm)))
        return dict(row) if row else {"service_total": 0, "service_count": 0,
                                      "expense_total": 0, "expense_count": 0}

    # -------------------------------------------------- بازخوانی/بازپخش
    def recalc_product(self, product_id: int) -> Dict[str, Any]:
        with self._tx():
            result = self._recalc_with(int(product_id))
        return result

    def _recalc_with(self, pid: int) -> Dict[str, Any]:
        """بازسازی موجودی/قیمت یک کالا با اتصال جاری (برای استفاده داخل تراکنش).

        گردش‌های انبار به تفکیک انبار بازپخش می‌شوند و خلاصهٔ هر انبار در
        warehouse_stock نوشته می‌شود؛ جمع همهٔ انبارها روی products ثبت می‌شود.
        """
        prod = self.db.one("SELECT valuation_method FROM products WHERE id=?", (int(pid),))
        method = (prod["valuation_method"] if prod else DEFAULT_VALUATION) or DEFAULT_VALUATION
        rows = self._x("SELECT * FROM movements WHERE product_id=? ORDER BY id",
                       (int(pid),)).fetchall()
        by_wh: Dict[int, List[Any]] = {}
        for m in rows:
            by_wh.setdefault(int(m["warehouse_id"] or 1), []).append(m)
        total_stock = 0
        total_value = 0
        last_buy = 0
        last_sale = 0
        for m in rows:                      # قیمت‌های آخرین خرید/فروش، جهانی‌اند
            if m["kind"] == "buy":
                last_buy = int(m["unit_price"] or 0)
            elif m["kind"] == "sell":
                last_sale = int(m["unit_price"] or 0)
        # اول همهٔ سطرهای قبلیٔ این کالا صفر می‌شوند تا انباری که دیگر گردشی
        # ندارد (مثلاً بعد از حذف فاکتور) ماندهٔ کهنه نگه ندارد
        for row in self._x("SELECT warehouse_id FROM warehouse_stock WHERE product_id=?",
                           (int(pid),)).fetchall():
            self._upsert_warehouse_stock(int(row["warehouse_id"]), pid, 0, 0, 0)
        for wid, wrows in by_wh.items():
            stock, avg, value, _, _ = self._replay_rows(wrows, method)
            self._upsert_warehouse_stock(wid, pid, stock, avg, value)
            total_stock += stock
            total_value += value
        # کالای بدون گردش هم باید سطری در انبار پیش‌فرض داشته باشد
        if not by_wh:
            self._upsert_warehouse_stock(self.default_warehouse_id(), pid, 0, 0, 0)
        avg = int(round(total_value / total_stock)) if total_stock > 0 else last_buy
        self._x("UPDATE products SET stock=?, avg_cost=?, last_buy_price=?, "
                "last_sale_price=? WHERE id=?",
                (total_stock, avg, last_buy, last_sale, int(pid)))
        self._invalidate()
        return {"stock": total_stock, "avg_cost": avg, "last_buy_price": last_buy,
                "last_sale_price": last_sale}

    def _upsert_warehouse_stock(self, wid: int, pid: int, qty: int, avg_cost: int,
                                value: int) -> None:
        self._x(
            "INSERT INTO warehouse_stock(warehouse_id, product_id, qty, avg_cost, value, "
            "updated_at) VALUES(?, ?, ?, ?, ?, datetime('now','localtime')) "
            "ON CONFLICT(warehouse_id, product_id) DO UPDATE SET "
            "qty=excluded.qty, avg_cost=excluded.avg_cost, value=excluded.value, "
            "updated_at=excluded.updated_at",
            (int(wid), int(pid), int(qty), int(avg_cost), int(value)))

    @staticmethod
    def _replay_rows(rows: Iterable[Any], method: str = DEFAULT_VALUATION):
        """بازپخش گردش‌های یک انبار؛ خروجی (stock, avg, value, last_buy, last_sale)."""
        if method == "fifo":
            return Store._replay_fifo(rows)
        return Store._replay_moving(rows)

    @staticmethod
    def _replay_moving(rows: Iterable[Any]):
        stock = 0
        avg = 0
        value = 0
        last_buy = 0
        last_sale = 0
        for m in rows:
            kind = m["kind"]
            qty = int(m["qty_delta"])
            price = int(m["unit_price"] or 0)
            if kind == "buy":
                new_stock = stock + qty
                if new_stock > 0:
                    avg = int(round((stock * avg + qty * price) / new_stock))
                else:
                    avg = price
                stock = new_stock
                last_buy = price
            elif kind == "adjust":
                if qty > 0:
                    new_stock = stock + qty
                    cost = price if price else avg
                    avg = int(round((stock * avg + qty * cost) / new_stock)) if new_stock > 0 else cost
                    stock = new_stock
                else:
                    stock += qty
            else:   # sell
                stock += qty
                last_sale = price
            value = stock * avg
        return stock, avg, value, last_buy, last_sale

    @staticmethod
    def _replay_fifo(rows: Iterable[Any]):
        """بازپخش FIFO: ورودها لایهٔ بهای تمام‌شده می‌سازند و خروج‌ها از قدیمی‌ترین
        لایه مصرف می‌کنند؛ بهای باقی‌مانده جمع لایه‌های باقی‌مانده است."""
        layers: List[List[int]] = []      # [qty, unit_cost] به ترتیب ورود
        stock = 0
        value = 0
        last_buy = 0
        last_sale = 0

        def _consume(take: int) -> int:
            nonlocal value
            consumed = 0
            while take > 0 and layers:
                lq, lc = layers[0]
                use = min(lq, take)
                consumed += use * lc
                layers[0][0] = lq - use
                take -= use
                if layers[0][0] == 0:
                    layers.pop(0)
            value -= consumed
            return consumed

        for m in rows:
            kind = m["kind"]
            qty = int(m["qty_delta"])
            price = int(m["unit_price"] or 0)
            unit_cost = int(m["unit_cost"] or 0)
            if kind == "buy":
                layers.append([qty, price])
                stock += qty
                value += qty * price
                last_buy = price
            elif kind == "adjust":
                if qty > 0:
                    cost = unit_cost or (value // stock if stock > 0 else price)
                    layers.append([qty, cost])
                    stock += qty
                    value += qty * cost
                else:
                    _consume(-qty)
                    stock += qty
            else:   # sell
                _consume(-qty)
                stock += qty
                last_sale = price
        avg = int(round(value / stock)) if stock > 0 else (layers[0][1] if layers else last_buy)
        return stock, avg, value, last_buy, last_sale

    def _fifo_remaining_layers(self, pid: int, wid: int, conn=None) -> List[List[int]]:
        """لایه‌های باقی‌ماندهٔ خرید یک (کالا، انبار) به ترتیب ورود."""
        execute = conn.execute if conn is not None else self.db.conn.execute
        rows = execute("SELECT kind, qty_delta, unit_price, unit_cost FROM movements "
                       "WHERE product_id=? AND warehouse_id=? ORDER BY id",
                       (int(pid), int(wid))).fetchall()
        layers: List[List[int]] = []
        for m in rows:
            kind = m["kind"]
            q = int(m["qty_delta"])
            price = int(m["unit_price"] or 0)
            cost = int(m["unit_cost"] or 0)
            if kind == "buy":
                layers.append([q, price])
            elif kind == "adjust" and q > 0:
                layers.append([q, cost or price])
            elif q < 0:
                t = -q
                while t > 0 and layers:
                    lq, lc = layers[0]
                    use = min(lq, t)
                    layers[0][0] = lq - use
                    t -= use
                    if layers[0][0] == 0:
                        layers.pop(0)
        return layers

    @staticmethod
    def _consume_fifo(layers: List[List[int]], qty: int):
        """مصرف FIFO: (بهای تمام‌شده، لایه‌های باقی‌مانده) — بدون تغییر لایه‌های ورودی."""
        take = int(qty)
        consumed = 0
        remaining = [list(layer) for layer in layers]
        while take > 0 and remaining:
            lq, lc = remaining[0]
            use = min(lq, take)
            consumed += use * lc
            remaining[0][0] = lq - use
            take -= use
            if remaining[0][0] == 0:
                remaining.pop(0)
        return consumed, remaining

    def _stock_excluding_invoice(self, pid: int, wid: int, invoice_id: int) -> int:
        """موجودی یک (کالا، انبار) بدون اثر گردش‌های یک فاکتور (برای ویرایش)."""
        method = self._product_valuation(pid)
        rows = self._x(
            "SELECT * FROM movements WHERE product_id=? AND warehouse_id=? "
            "AND (invoice_id IS NULL OR invoice_id<>?) ORDER BY id",
            (int(pid), int(wid), int(invoice_id))).fetchall()
        stock, _avg, _value, _last_buy, _last_sale = self._replay_rows(rows, method)
        return int(stock)

    def unit_cost_for_sale(self, pid: int, wid: int, qty: int) -> int:
        """بهای تمام‌شدهٔ یک واحد فروش از یک انبار (برای روش ارزش‌گذاری انتخابی)."""
        prod = self.product(int(pid)) or {}
        method = (prod.get("valuation_method") or DEFAULT_VALUATION)
        if method == "fifo":
            layers = self._fifo_remaining_layers(int(pid), int(wid))
            consumed, _ = self._consume_fifo(layers, int(qty))
            return int(round(consumed / int(qty))) if qty else 0
        stock, avg, _, _, _ = self._replay_rows(
            self.db.query("SELECT * FROM movements WHERE product_id=? AND warehouse_id=? "
                          "ORDER BY id", (int(pid), int(wid))), method)
        if stock > 0:
            return avg
        return int(prod.get("avg_cost") or prod.get("last_buy_price") or 0)

    def recalc_all(self) -> int:
        """بازسازی موجودی و میانگین قیمت همهٔ کالاها از روی حرکات."""
        pids = [int(r["id"]) for r in self.db.query("SELECT id FROM products")]
        for pid in pids:
            self._recalc_with(pid)
        self._invalidate()
        return len(pids)

    def consistency_check(self) -> List[str]:
        """مقایسهٔ موجودی ذخیره‌شده با بازپخش حرکات؛ فهرست اختلاف‌ها."""
        problems = []
        cached = {int(p["id"]): int(p["stock"]) for p in self.products(refresh=True)}
        by_product: Dict[int, List[Any]] = {}
        for m in self.db.query("SELECT * FROM movements ORDER BY id"):
            by_product.setdefault(int(m["product_id"]), []).append(m)
        for pid, rows in by_product.items():
            stock = sum(int(m["qty_delta"]) for m in rows)
            if cached.get(pid) != stock:
                problems.append(f"{pid}: ثبت‌شده {cached.get(pid)} / بازپخش {stock}")
        # خلاصهٔ انبارها هم باید با گردش‌ها هماهنگ باشد
        for row in self.db.query(
                "SELECT w.warehouse_id, w.product_id, w.qty, "
                "       COALESCE((SELECT SUM(m.qty_delta) FROM movements m "
                "                 WHERE m.product_id=w.product_id "
                "                   AND m.warehouse_id=w.warehouse_id), 0) AS real_qty "
                "FROM warehouse_stock w"):
            if int(row["qty"]) != int(row["real_qty"]):
                problems.append(f"انبار {row['warehouse_id']}/کالا {row['product_id']}: "
                                f"خلاصه {row['qty']} / گردش {row['real_qty']}")
        # بهای قفل‌شدهٔ سطرهای فروش هم باید با دفتر خرید بخواند؛ وگرنه سود ماه
        # به تغییر فاکتور خرید جواب نمی‌دهد.
        for drift in self._sale_cost_updates():
            problems.append(
                f"سود فاکتور {drift['invoice_id']} (کالا {drift['product_id']}): "
                f"بهای ثبت‌شده {drift['old_cost']} / دفتر {drift['unit_cost']}")
        return problems

    # -------------------------------------------------- فهرست و جزئیات فاکتور
    def invoice(self, invoice_id: int) -> Optional[Dict[str, Any]]:
        row = self.db.one("SELECT * FROM invoices WHERE id=?", (int(invoice_id),))
        return dict(row) if row else None

    def invoice_lines(self, invoice_id: int) -> List[Dict[str, Any]]:
        rows = self.db.query(
            "SELECT l.*, p.name AS product_name, p.brand AS brand, p.category AS category "
            "FROM invoice_lines l JOIN products p ON p.id = l.product_id "
            "WHERE l.invoice_id=? ORDER BY l.id", (int(invoice_id),))
        return [dict(r) for r in rows]

    def list_invoices(self, kind: Optional[str] = None, from_iso: Optional[str] = None,
                      to_iso: Optional[str] = None, text: str = "",
                      limit: int = 400) -> List[Dict[str, Any]]:
        sql = ("SELECT i.*, (SELECT COUNT(*) FROM invoice_lines l WHERE l.invoice_id=i.id) AS lines "
               "FROM invoices i WHERE 1=1")
        params: List[Any] = []
        if kind in ("buy", "sell"):
            sql += " AND i.kind=?"
            params.append(kind)
        if from_iso:
            sql += " AND i.gdate>=?"
            params.append(from_iso)
        if to_iso:
            sql += " AND i.gdate<=?"
            params.append(to_iso)
        text = (text or "").strip()
        if text:
            like = f"%{normalize(text)}%"
            sql += (" AND (i.party LIKE ? OR i.invoice_no LIKE ? OR i.jdate LIKE ? OR i.note LIKE ?"
                    " OR EXISTS (SELECT 1 FROM invoice_lines l JOIN products p ON p.id=l.product_id"
                    "            WHERE l.invoice_id=i.id AND p.norm LIKE ?))")
            params.extend([f"%{text}%"] * 4 + [like])
        sql += " ORDER BY i.gdate DESC, i.id DESC LIMIT ?"
        params.append(int(limit))
        rows = [dict(r) for r in self.db.query(sql, tuple(params))]
        for row in rows:
            row["remaining"] = max(int(row.get("total") or 0)
                                   - int(row.get("paid") or 0), 0)
        return rows

    def search_invoices_for_return(self, kind: str, party: str = "", product: str = "",
                                   invoice_no: str = "",
                                   from_iso: Optional[str] = None,
                                   to_iso: Optional[str] = None,
                                   limit: int = 400) -> List[Dict[str, Any]]:
        """فاکتورهای قابل برگشت با شرط‌های هم‌زمان.

        هر چهار شرط اختیاری‌اند و با هم (AND) اعمال می‌شوند: نام طرف حساب،
        بخشی از نام کالا، بازهٔ تاریخ و شمارهٔ فاکتور (کامل یا بخشی از آن).
        """
        sql = ("SELECT i.*, (SELECT COUNT(*) FROM invoice_lines l "
               "WHERE l.invoice_id=i.id) AS lines FROM invoices i WHERE i.kind=?")
        params: List[Any] = [kind if kind in ("buy", "sell") else "sell"]
        needle_party = "".join(normalize(party).split())
        if needle_party:
            sql += " AND i.party_norm LIKE ?"
            params.append(f"%{needle_party}%")
        needle_product = normalize(product)
        if needle_product:
            sql += (" AND EXISTS (SELECT 1 FROM invoice_lines l JOIN products p "
                    "ON p.id=l.product_id WHERE l.invoice_id=i.id AND p.norm LIKE ?)")
            params.append(f"%{needle_product}%")
        needle_no = to_latin_digits(str(invoice_no or "")).strip()
        if needle_no:
            sql += " AND i.invoice_no LIKE ?"
            params.append(f"%{needle_no}%")
        if from_iso:
            sql += " AND i.gdate>=?"
            params.append(from_iso)
        if to_iso:
            sql += " AND i.gdate<=?"
            params.append(to_iso)
        sql += " ORDER BY i.gdate DESC, i.id DESC LIMIT ?"
        params.append(int(limit))
        return [dict(r) for r in self.db.query(sql, tuple(params))]

    def delete_invoice(self, invoice_id: int) -> Dict[str, Any]:
        """حذف فاکتور و برگرداندن همهٔ اثرهایش روی انبار (و سود)."""
        inv = self.invoice(invoice_id)
        if not inv:
            raise StoreError("فاکتور پیدا نشد.")
        separate = int(self.db.value(
            "SELECT COUNT(*) FROM payments WHERE invoice_id=? "
            "AND source NOT IN ('invoice', 'settled')", (int(invoice_id),), 0))
        if separate:
            raise StoreError(
                f"این فاکتور {separate} دریافت/پرداخت جداگانه در صندوق دارد.\n\n"
                "اگر همان اسناد را هم می‌خواهی حذف کنی، اول از صفحهٔ «صندوق» "
                "تک‌تک حذفشان کن تا شماره سند و توضیحاتشان ناخواسته از بین نرود.")
        with self._tx():
            affected = [int(r["product_id"]) for r in self._x(
                "SELECT DISTINCT product_id FROM movements WHERE invoice_id=?",
                (int(invoice_id),)).fetchall()]
            self._x("DELETE FROM movements WHERE invoice_id=?", (int(invoice_id),))
            self._x("DELETE FROM invoice_lines WHERE invoice_id=?", (int(invoice_id),))
            self._x("DELETE FROM payments WHERE invoice_id=?", (int(invoice_id),))
            self._x("DELETE FROM invoices WHERE id=?", (int(invoice_id),))
            for pid in affected:
                self._recalc_with(pid)
            # سود فروش‌های همین کالا و برگشت‌هایشان با دفتر تازه هماهنگ می‌شود
            self._sync_sale_profits_in_tx(affected)
        return {"kind": inv["kind"], "jdate": inv["jdate"], "total": inv["total"],
                "invoice_no": inv["invoice_no"], "products": len(affected)}

    # -------------------------------------------------- برگشت از فروش / خرید
    def add_return(self, kind: str, items: Sequence[Dict[str, Any]], jy: int, jm: int,
                   jd: int, party: str = "", note: str = "", refund: int = 0,
                   warehouse_id: Optional[int] = None,
                   original_invoice_id: Optional[int] = None,
                   return_no: str = "", allow_negative: bool = False) -> Dict[str, Any]:
        """ثبت سند برگشت از فروش یا خرید.

        برگشت از فروش: کالا به انبار برمی‌گردد، موجودی زیاد می‌شود، سود همان ماه
        به اندازهٔ سود برگشتی کم می‌شود و حساب مشتری بستانکار می‌گردد. اگر بخشی
        از پول نقداً پس داده شود، همان مبلغ از صندوق خارج می‌شود.

        برگشت از خرید: کالا از انبار خارج و به تأمین‌کننده برمی‌گردد و حساب او
        بدهکار (طلب ما) می‌شود؛ پول دریافتی از او به صندوق برمی‌گردد.
        """
        if kind not in RETURN_KINDS:
            raise StoreError("نوع برگشت باید «برگشت از فروش» یا «برگشت از خرید» باشد.")
        if not items:
            raise StoreError("سند برگشت هیچ سطری ندارد.")
        is_sell_return = kind == "sell_return"
        wh_id = self.resolve_warehouse_id(warehouse_id)
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)

        original_lines: Dict[int, Dict[str, Any]] = {}
        expected_kind = "sell" if is_sell_return else "buy"
        invoice_cache: Dict[int, Dict[str, Any]] = {}
        lines_cache: Dict[int, Dict[int, Dict[str, Any]]] = {}

        def source_invoice(invoice_id: int) -> Dict[str, Any]:
            """فاکتور مبدأ یک سطر را می‌خواند (با حافظهٔ موقت برای تکرارها)."""
            key = int(invoice_id)
            if key not in invoice_cache:
                invoice = self.invoice(key)
                if not invoice or str(invoice.get("kind")) != expected_kind:
                    raise StoreError("فاکتور مبدأ با نوع برگشت هم‌خوان نیست.")
                invoice_cache[key] = invoice
                lines_cache[key] = {int(line["product_id"]): dict(line)
                                    for line in self.invoice_lines(key)}
            return invoice_cache[key]

        if original_invoice_id:
            source_invoice(int(original_invoice_id))
            original_lines = lines_cache[int(original_invoice_id)]

        prepared: List[Dict[str, Any]] = []
        total = 0
        total_cost = 0
        profit_total = 0
        needed: Dict[int, int] = {}
        for item in items:
            pid = item.get("product_id")
            qty = int(item.get("qty") or 0)
            price = int(item.get("unit_price") or 0)
            if not pid:
                raise StoreError("برای برگشت باید کالا از فهرست انبار انتخاب شود.")
            if qty <= 0:
                raise StoreError("تعداد برگشت باید بزرگ‌تر از صفر باشد.")
            if price < 0:
                raise StoreError("قیمت برگشت نمی‌تواند منفی باشد.")
            prod = self.product(int(pid))
            if not prod:
                raise StoreError("کالای انتخاب‌شده در انبار پیدا نشد.")
            if not is_sell_return:
                needed[int(pid)] = needed.get(int(pid), 0) + qty
            # هر سطر می‌تواند از فاکتور دیگری بیاید؛ بهای تمام‌شده و شماره/تاریخ
            # فاکتور مبدأ همان سطر ذخیره می‌شود تا در چاپ سند برگشت دیده شود.
            item_invoice_id = item.get("invoice_id") or original_invoice_id
            if item_invoice_id:
                source_invoice(int(item_invoice_id))
                source = lines_cache[int(item_invoice_id)].get(int(pid))
                inv_row = invoice_cache[int(item_invoice_id)]
                source_no = str(item.get("invoice_no") or inv_row.get("invoice_no") or "")
                source_jdate = str(item.get("invoice_jdate") or inv_row.get("jdate") or "")
            else:
                source = original_lines.get(int(pid))
                source_no = str(item.get("invoice_no") or "")
                source_jdate = str(item.get("invoice_jdate") or "")
            if is_sell_return:
                cost = int(source.get("unit_cost") or 0) if source else int(prod["avg_cost"] or 0)
                line_profit = -((price - cost) * qty)
            else:
                cost = (int(source.get("unit_price") or 0) if source
                        else int(prod["avg_cost"] or 0))
                line_profit = 0
            prepared.append({"product_id": int(pid), "qty": qty, "unit_price": price,
                             "unit_cost": cost, "total": qty * price,
                             "profit": line_profit, "name": prod["name"],
                             "invoice_id": int(item_invoice_id) if item_invoice_id else None,
                             "invoice_no": source_no, "invoice_jdate": source_jdate})
            total += qty * price
            total_cost += cost * qty
            profit_total += line_profit

        # یک سند برگشت فقط برای یک طرف حساب است؛ اگر سطرهایی از فاکتورهای
        # طرف حساب‌های مختلف اضافه شده باشند، ثبت متوقف می‌شود.
        invoice_parties = {str(inv.get("party") or "").strip()
                           for inv in invoice_cache.values()
                           if str(inv.get("party") or "").strip()}
        party = self._clean_party_name(party)
        if not party and invoice_parties:
            party = sorted(invoice_parties)[0]
        if party and invoice_parties:
            party_check = normalize_key(party)
            if any(normalize_key(name) != party_check for name in invoice_parties):
                raise StoreError(
                    "همهٔ کالاهای یک سند برگشت باید از فاکتورهای یک طرف حساب باشند.")
        single_invoice_id = original_invoice_id or (
            prepared[0]["invoice_id"] if prepared else None)

        if not is_sell_return and not allow_negative:
            problems = []
            for pid, qty in needed.items():
                wh_qty = int(self.stock_in_warehouse(pid, wh_id)["qty"])
                if wh_qty < qty:
                    prod = self.product(pid) or {}
                    problems.append({"name": prod.get("name", ""), "qty": qty,
                                     "stock": wh_qty})
            if problems:
                raise InsufficientStock(problems)

        try:
            refund_value = int(refund or 0)
        except (TypeError, ValueError):
            raise StoreError("مبلغ برگشتی باید عدد باشد.")
        if refund_value < 0:
            raise StoreError("مبلغ برگشتی نمی‌تواند منفی باشد.")
        if refund_value > total:
            raise StoreError(
                f"مبلغ برگشتی ({format_num(refund_value, fa=False)} تومان) از جمع سند "
                f"({format_num(total, fa=False)} تومان) بیشتر است.")

        with self._tx():
            number = (to_latin_digits(return_no.strip())
                      or self._allocate_invoice_no(kind, jy))
            party_clean = self._clean_party_name(party)
            party_norm = normalize_key(party_clean)
            cur = self._x(
                "INSERT INTO returns(kind, original_invoice_id, gdate, jdate, jyear, "
                "jmonth, party, party_norm, return_no, note, total, total_cost, profit, "
                "refund, warehouse_id) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (kind, int(single_invoice_id) if single_invoice_id else None,
                 gdate, jdate, jy, jm, party_clean, party_norm, number, note.strip(),
                 total, total_cost, profit_total, refund_value, wh_id))
            return_id = int(cur.lastrowid)
            if party_clean:
                self._ensure_party(party_clean, "customer" if is_sell_return else "supplier")
            payment_id = None
            if refund_value > 0:
                direction = "out" if is_sell_return else "in"
                payment_no = self._allocate_payment_no(direction, jy)
                pay_cur = self._x(
                    "INSERT INTO payments(direction, amount, gdate, jdate, jyear, jmonth, "
                    "party, party_norm, invoice_id, source, method, cash_effect, invoice_no, "
                    "note) VALUES(?, ?, ?, ?, ?, ?, ?, ?, NULL, 'return', 'cash', 1, ?, ?)",
                    (direction, refund_value, gdate, jdate, jy, jm, party_clean, party_norm,
                     payment_no,
                     ("برگشت پول به مشتری — " if is_sell_return
                      else "دریافت از تأمین‌کننده — ") + (note.strip() or number)))
                payment_id = int(pay_cur.lastrowid)
                self._x("UPDATE returns SET payment_id=? WHERE id=?",
                        (payment_id, return_id))

            for row in prepared:
                self._x(
                    "INSERT INTO return_lines(return_id, product_id, qty, unit_price, "
                    "unit_cost, total, profit, invoice_id, invoice_no, invoice_jdate) "
                    "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (return_id, row["product_id"], row["qty"], row["unit_price"],
                     row["unit_cost"], row["total"], row["profit"],
                     row["invoice_id"], row["invoice_no"], row["invoice_jdate"]))
                self._x(
                    "INSERT INTO movements(product_id, kind, qty_delta, unit_price, "
                    "unit_cost, gdate, jdate, jyear, jmonth, invoice_id, adjust_id, "
                    "return_id, note, warehouse_id) "
                    "VALUES(?, 'adjust', ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?, ?)",
                    (row["product_id"],
                     row["qty"] if is_sell_return else -row["qty"],
                     row["unit_price"], row["unit_cost"], gdate, jdate, jy, jm,
                     return_id,
                     ("برگشت از فروش — " if is_sell_return else "برگشت از خرید — ")
                     + (party_clean or number), wh_id))
                self._recalc_with(int(row["product_id"]))
            self._sync_sale_profits_in_tx({int(r["product_id"]) for r in prepared})
            self._invalidate()
        return {"return_id": return_id, "return_no": number, "kind": kind,
                "kind_label": RETURN_KINDS[kind], "total": total,
                "total_cost": total_cost, "profit": profit_total,
                "refund": refund_value, "due": total - refund_value,
                "party": party_clean, "jdate": jdate, "lines": len(prepared),
                "payment_id": payment_id, "warehouse_id": wh_id,
                "account_after": self.party_balance_after(party_clean, gdate),
                "month": self.month_totals(jy, jm)}

    def return_doc(self, return_id: int) -> Optional[Dict[str, Any]]:
        row = self.db.one("SELECT * FROM returns WHERE id=?", (int(return_id),))
        if not row:
            return None
        d = dict(row)
        d["kind_label"] = RETURN_KINDS.get(d["kind"], d["kind"])
        return d

    def return_lines(self, return_id: int) -> List[Dict[str, Any]]:
        rows = self.db.query(
            "SELECT l.*, p.name AS product_name, p.brand AS brand, p.category AS category "
            "FROM return_lines l JOIN products p ON p.id=l.product_id "
            "WHERE l.return_id=? ORDER BY l.id", (int(return_id),))
        return [dict(r) for r in rows]

    def list_returns(self, kind: Optional[str] = None, from_iso: Optional[str] = None,
                     to_iso: Optional[str] = None, text: str = "",
                     limit: int = 400) -> List[Dict[str, Any]]:
        sql = ("SELECT r.*, (SELECT COUNT(*) FROM return_lines l WHERE l.return_id=r.id) "
               "AS lines FROM returns r WHERE 1=1")
        params: List[Any] = []
        if kind in RETURN_KINDS:
            sql += " AND r.kind=?"
            params.append(kind)
        if from_iso:
            sql += " AND r.gdate>=?"
            params.append(from_iso)
        if to_iso:
            sql += " AND r.gdate<=?"
            params.append(to_iso)
        needle = normalize(text)
        if needle:
            sql += (" AND (r.party LIKE ? OR r.return_no LIKE ? OR r.jdate LIKE ? "
                    "OR r.note LIKE ? OR EXISTS (SELECT 1 FROM return_lines l "
                    "JOIN products p ON p.id=l.product_id WHERE l.return_id=r.id "
                    "AND p.norm LIKE ?))")
            params.extend([f"%{text}%"] * 4 + [f"%{needle}%"])
        sql += " ORDER BY r.gdate DESC, r.id DESC LIMIT ?"
        params.append(int(limit))
        rows = [dict(r) for r in self.db.query(sql, tuple(params))]
        for row in rows:
            row["kind_label"] = RETURN_KINDS.get(row["kind"], row["kind"])
            row["remaining"] = int(row.get("total") or 0) - int(row.get("refund") or 0)
        return rows

    def delete_return(self, return_id: int) -> Dict[str, Any]:
        """حذف سند برگشت و برگرداندن دقیق موجودی، سود و حساب طرف حساب."""
        ret = self.return_doc(return_id)
        if not ret:
            raise StoreError("سند برگشت پیدا نشد.")
        with self._tx():
            affected = [int(r["product_id"]) for r in self._x(
                "SELECT DISTINCT product_id FROM movements WHERE return_id=?",
                (int(return_id),)).fetchall()]
            self._x("DELETE FROM movements WHERE return_id=?", (int(return_id),))
            self._x("DELETE FROM return_lines WHERE return_id=?", (int(return_id),))
            payment_id = ret.get("payment_id")
            if payment_id:
                self._x("DELETE FROM payments WHERE id=?", (int(payment_id),))
            self._x("DELETE FROM returns WHERE id=?", (int(return_id),))
            for pid in affected:
                self._recalc_with(pid)
            self._sync_sale_profits_in_tx(affected)
        return {"kind": ret["kind"], "kind_label": ret["kind_label"],
                "return_no": ret["return_no"], "total": ret["total"],
                "products": len(affected),
                "month": self.month_totals(int(ret["jyear"]), int(ret["jmonth"]))}

    # -------------------------------------------------- دفتر چک
    def add_cheque(self, direction: str, amount, jy: int, jm: int, jd: int,
                   party: str = "", bank: str = "", serial: str = "",
                   note: str = "") -> Dict[str, Any]:
        """ثبت چک دریافتی (in) یا پرداختی (out) با تاریخ سررسید شمسی."""
        if direction not in ("in", "out"):
            raise StoreError("نوع چک باید دریافتی یا پرداختی باشد.")
        try:
            value = int(amount or 0)
        except (TypeError, ValueError):
            raise StoreError("مبلغ چک باید عدد باشد.")
        if value <= 0:
            raise StoreError("مبلغ چک باید بزرگ‌تر از صفر باشد.")
        party_clean = self._clean_party_name(party)
        if not party_clean:
            raise StoreError("برای چک، نام طرف حساب را بنویسید.")
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)
        with self._tx():
            cur = self._x(
                "INSERT INTO cheques(direction, party, party_norm, amount, gdate, jdate, "
                "jyear, jmonth, bank, serial, status, note) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?)",
                (direction, party_clean, normalize_key(party_clean), value, gdate, jdate,
                 jy, jm, bank.strip(), serial.strip(), note.strip()))
            cheque_id = int(cur.lastrowid)
            self._ensure_party(party_clean, "customer" if direction == "in" else "supplier")
        return self.cheque(cheque_id) or {}

    def cheque(self, cheque_id: int) -> Optional[Dict[str, Any]]:
        row = self.db.one("SELECT * FROM cheques WHERE id=?", (int(cheque_id),))
        if not row:
            return None
        d = dict(row)
        d["status_label"] = CHEQUE_STATUSES.get(d["status"], d["status"])
        d["direction_label"] = "دریافتی از مشتری" if d["direction"] == "in" else "پرداختی به تأمین‌کننده"
        return d

    def update_cheque(self, cheque_id: int, direction: str, amount, jy: int, jm: int,
                      jd: int, party: str = "", bank: str = "", serial: str = "",
                      note: str = "") -> Dict[str, Any]:
        existing = self.cheque(cheque_id)
        if not existing:
            raise StoreError("چک پیدا نشد.")
        if str(existing.get("status")) == "cleared":
            raise StoreError("چک وصول‌شده قابل ویرایش نیست؛ اول وضعیت را به «در جریان» "
                             "برگردان تا سند صندوقش هم برداشته شود.")
        if direction not in ("in", "out"):
            raise StoreError("نوع چک باید دریافتی یا پرداختی باشد.")
        try:
            value = int(amount or 0)
        except (TypeError, ValueError):
            raise StoreError("مبلغ چک باید عدد باشد.")
        if value <= 0:
            raise StoreError("مبلغ چک باید بزرگ‌تر از صفر باشد.")
        party_clean = self._clean_party_name(party)
        if not party_clean:
            raise StoreError("برای چک، نام طرف حساب را بنویسید.")
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)
        self.db.execute(
            "UPDATE cheques SET direction=?, party=?, party_norm=?, amount=?, gdate=?, "
            "jdate=?, jyear=?, jmonth=?, bank=?, serial=?, note=? WHERE id=?",
            (direction, party_clean, normalize_key(party_clean), value, gdate, jdate,
             jy, jm, bank.strip(), serial.strip(), note.strip(), int(cheque_id)))
        self._ensure_party(party_clean, "customer" if direction == "in" else "supplier")
        return self.cheque(cheque_id) or {}

    def set_cheque_status(self, cheque_id: int, status: str) -> Dict[str, Any]:
        """تغییر وضعیت چک؛ با «وصول شد» دریافت/پرداخت واقعی در صندوق ساخته می‌شود."""
        if status not in CHEQUE_STATUSES:
            raise StoreError("وضعیت چک نامعتبر است.")
        cheque = self.cheque(cheque_id)
        if not cheque:
            raise StoreError("چک پیدا نشد.")
        old_status = str(cheque.get("status"))
        if old_status == status:
            return {"cheque": cheque, "payment": None, "changed": False}
        today = jalali.today()
        with self._tx():
            payment_id = cheque.get("payment_id")
            if payment_id and status != "cleared":
                self._x("DELETE FROM payments WHERE id=?", (int(payment_id),))
                payment_id = None
            if status == "cleared" and not payment_id:
                direction = "in" if cheque["direction"] == "in" else "out"
                payment_no = self._allocate_payment_no(direction, today[0])
                gdate = jalali.gregorian_str_of(*today)
                jdate = jalali.format_j(*today)
                cur = self._x(
                    "INSERT INTO payments(direction, amount, gdate, jdate, jyear, jmonth, "
                    "party, party_norm, invoice_id, source, method, cash_effect, invoice_no, "
                    "note) VALUES(?, ?, ?, ?, ?, ?, ?, ?, NULL, 'cheque', 'cheque', 1, ?, ?)",
                    (direction, int(cheque["amount"]), gdate, jdate, today[0], today[1],
                     cheque["party"], normalize_key(cheque["party"]), payment_no,
                     ("وصول چک " + str(cheque.get("serial") or ""))
                     + (" — " + cheque.get("bank", "") if cheque.get("bank") else "")))
                payment_id = int(cur.lastrowid)
            cleared_gdate = jalali.gregorian_str_of(*jalali.today()) if status == "cleared" else ""
            self._x("UPDATE cheques SET status=?, payment_id=?, cleared_gdate=? WHERE id=?",
                    (status, payment_id, cleared_gdate, int(cheque_id)))
        return {"cheque": self.cheque(cheque_id) or cheque, "payment_id": payment_id,
                "changed": True}

    def list_cheques(self, status: Optional[str] = None, text: str = "",
                     limit: int = 500) -> List[Dict[str, Any]]:
        sql = "SELECT * FROM cheques WHERE 1=1"
        params: List[Any] = []
        if status in CHEQUE_STATUSES:
            sql += " AND status=?"
            params.append(status)
        sql += " ORDER BY CASE WHEN status='open' THEN 0 ELSE 1 END, gdate, id DESC LIMIT ?"
        params.append(int(limit))
        rows = [dict(r) for r in self.db.query(sql, tuple(params))]
        needle = normalize(text)
        if needle:
            rows = [r for r in rows
                    if any(needle in normalize(r.get(k, ""))
                           for k in ("party", "bank", "serial", "note"))]
        today = jalali.gdate_today_iso()
        today_date = jalali.parse_g(today)
        for row in rows:
            row["status_label"] = CHEQUE_STATUSES.get(row["status"], row["status"])
            row["direction_label"] = ("دریافتی" if row["direction"] == "in"
                                      else "پرداختی")
            row["overdue"] = bool(row["status"] == "open" and row["gdate"] < today)
            try:
                delta = (jalali.parse_g(str(row["gdate"])) - today_date).days
            except Exception:
                delta = 0
            row["days_left"] = delta
            row["due_label"] = ("سررسید گذشته" if delta < 0 else
                                ("امروز" if delta == 0 else f"{delta} روز مانده"))
        return rows

    def delete_cheque(self, cheque_id: int) -> Dict[str, Any]:
        cheque = self.cheque(cheque_id)
        if not cheque:
            raise StoreError("چک پیدا نشد.")
        if cheque.get("payment_id"):
            raise StoreError("این چک وصول شده و سند صندوق دارد؛ اول وضعیتش را "
                             "«در جریان» کن، بعد حذفش کن.")
        self.db.execute("DELETE FROM cheques WHERE id=?", (int(cheque_id),))
        return cheque

    def cheque_reminders(self, days: int = 7) -> List[Dict[str, Any]]:
        """چک‌های در جریانِ سررسیدشده یا نزدیک سررسید (برای یادآوری)."""
        from datetime import date, timedelta
        target = (date.today() + timedelta(days=max(int(days), 0))).isoformat()
        rows = [r for r in self.list_cheques(status="open")
                if str(r.get("gdate") or "") <= target]
        today = date.today()
        for row in rows:
            try:
                delta = (date.fromisoformat(str(row["gdate"])) - today).days
            except (ValueError, TypeError):
                delta = 0
            row["days_left"] = delta
            row["due_label"] = ("سررسید گذشته" if delta < 0 else
                                ("امروز" if delta == 0 else f"{delta} روز مانده"))
        return rows

    def debt_reminders(self, min_days: int = 0) -> List[Dict[str, Any]]:
        """مشتریان بدهکار با متن آمادهٔ یادآوری (پیامک/واتساپ)."""
        rows = []
        shop = self.shop_name() or "فروشگاه"
        today = jalali.gdate_today_iso()
        for party in self.party_balances(only="receivable"):
            phone = str(party.get("phone") or "")
            last = str(party.get("last_gdate") or "")
            days = 0
            if last:
                try:
                    days = (jalali.parse_g(today) - jalali.parse_g(last)).days
                except Exception:
                    days = 0
            if min_days and days < int(min_days):
                continue
            amount = int(party["balance"])
            rows.append({
                **party, "balance": amount, "days_since": days, "phone": phone,
                "message": (f"سلام {party['name']} عزیز،\n"
                            f"ماندهٔ حساب شما در {shop} مبلغ "
                            f"{format_num(amount, fa=False)} تومان است.\n"
                            "لطفاً در اولین فرصت تسویه فرمایید. با تشکر"),
            })
        rows.sort(key=lambda r: (-int(r["days_since"]), -int(r["balance"])))
        return rows

    # -------------------------------------------------- گزارش سود روزانه/هفتگی
    def daily_profit_series(self, days: int = 30, end_iso: Optional[str] = None) -> List[Dict[str, Any]]:
        """سود خالص هر روز: سود فروش کالا − سود برگشتی + خدمات − هزینه."""
        from datetime import date, timedelta
        days = max(1, min(int(days), 366))
        end = jalali.parse_g(end_iso) if end_iso else date.today()
        start = end - timedelta(days=days - 1)
        start_iso, end_text = start.isoformat(), end.isoformat()
        bucket: Dict[str, Dict[str, Any]] = {}
        cursor = start
        while cursor <= end:
            iso = cursor.isoformat()
            bucket[iso] = {"gdate": iso, "sell_total": 0, "profit": 0,
                           "return_total": 0, "return_profit": 0,
                           "service": 0, "expense": 0, "invoices": 0}
            cursor += timedelta(days=1)
        for row in self.db.query(
                "SELECT gdate, COALESCE(SUM(total),0) AS total, "
                "COALESCE(SUM(profit),0) AS profit, COUNT(*) AS n FROM invoices "
                "WHERE kind='sell' AND gdate>=? AND gdate<=? GROUP BY gdate",
                (start_iso, end_text)):
            slot = bucket.get(str(row["gdate"]))
            if slot:
                slot["sell_total"] += int(row["total"] or 0)
                slot["profit"] += int(row["profit"] or 0)
                slot["invoices"] += int(row["n"] or 0)
        for row in self.db.query(
                "SELECT gdate, COALESCE(SUM(total),0) AS total, "
                "COALESCE(SUM(profit),0) AS profit FROM returns "
                "WHERE kind='sell_return' AND gdate>=? AND gdate<=? GROUP BY gdate",
                (start_iso, end_text)):
            slot = bucket.get(str(row["gdate"]))
            if slot:
                slot["return_total"] += int(row["total"] or 0)
                slot["return_profit"] += int(row["profit"] or 0)
        for row in self.db.query(
                "SELECT gdate, "
                "COALESCE(SUM(CASE WHEN kind='service' THEN amount END),0) AS service, "
                "COALESCE(SUM(CASE WHEN kind='expense' THEN amount END),0) AS expense "
                "FROM cash_entries WHERE gdate>=? AND gdate<=? GROUP BY gdate",
                (start_iso, end_text)):
            slot = bucket.get(str(row["gdate"]))
            if slot:
                slot["service"] += int(row["service"] or 0)
                slot["expense"] += int(row["expense"] or 0)
        out: List[Dict[str, Any]] = []
        for iso in sorted(bucket):
            slot = bucket[iso]
            slot["profit"] += slot["return_profit"]
            slot["net_profit"] = (int(slot["profit"]) + int(slot["service"])
                                  - int(slot["expense"]))
            jy, jm, jd = jalali.to_jalali(jalali.parse_g(iso))
            slot["jdate"] = jalali.format_j(jy, jm, jd)
            slot["label"] = jalali.format_j(jy, jm, jd, fa=False)
            slot["weekday"] = jalali.weekday_name(jy, jm, jd)
            out.append(slot)
        return out

    def weekly_profit_series(self, weeks: int = 12,
                             end_iso: Optional[str] = None) -> List[Dict[str, Any]]:
        """سود خالص هفتگی (هفته‌های کامل هفت‌روزه، از قدیم به جدید)."""
        weeks = max(1, min(int(weeks), 104))
        days = self.daily_profit_series(weeks * 7, end_iso=end_iso)
        out = []
        for index in range(weeks):
            chunk_start = len(days) - (weeks - index) * 7
            chunk = days[chunk_start:chunk_start + 7]
            if not chunk:
                continue
            item = {"start": chunk[0]["gdate"], "end": chunk[-1]["gdate"],
                    "jdate_start": chunk[0]["jdate"], "jdate_end": chunk[-1]["jdate"],
                    "label": f"{chunk[0]['jdate']} تا {chunk[-1]['jdate']}",
                    "sell_total": 0, "profit": 0, "return_total": 0,
                    "service": 0, "expense": 0, "invoices": 0}
            for day in chunk:
                for key in ("sell_total", "profit", "return_total", "service",
                            "expense", "invoices"):
                    item[key] += int(day.get(key) or 0)
            item["net_profit"] = (int(item["profit"]) + int(item["service"])
                                  - int(item["expense"]))
            out.append(item)
        return out

    # -------------------------------------------------- کاردکس کالا
    def product_history(self, product_id: int, limit: int = 500) -> List[Dict[str, Any]]:
        rows = self.db.query(
            "SELECT m.*, i.kind AS inv_kind, i.party AS party "
            "FROM movements m LEFT JOIN invoices i ON i.id = m.invoice_id "
            "WHERE m.product_id=? ORDER BY m.id", (int(product_id),))
        out: List[Dict[str, Any]] = []
        balance = 0
        for m in rows:
            qty = int(m["qty_delta"])
            balance += qty
            out.append({
                "jdate": m["jdate"], "kind": m["kind"], "qty": qty,
                "unit_price": int(m["unit_price"] or 0),
                "party": m["party"] or "",
                "note": m["note"] or "",
                "balance": balance,
            })
        return out[-limit:]

    # -------------------------------------------------- گزارش‌ها
    def day_summary(self, iso_date: Optional[str] = None) -> Dict[str, Any]:
        iso = iso_date or jalali.gdate_today_iso()
        row = self.db.one(
            "SELECT COALESCE(SUM(CASE WHEN kind='sell' THEN total END),0) AS sell_total,"
            " COALESCE(SUM(CASE WHEN kind='sell' THEN total_cost END),0) AS sell_cost,"
            " COALESCE(SUM(CASE WHEN kind='sell' THEN profit END),0) AS profit,"
            " COALESCE(SUM(CASE WHEN kind='buy' THEN total END),0) AS buy_total,"
            " COUNT(*) AS invoices"
            " FROM invoices WHERE gdate=?", (iso,))
        d = dict(row) if row else {}
        d["gdate"] = iso
        cash = self.db.one(
            "SELECT COALESCE(SUM(CASE WHEN kind='service' THEN amount END),0) AS service_total,"
            " COALESCE(SUM(CASE WHEN kind='expense' THEN amount END),0) AS expense_total,"
            " COUNT(*) AS cash_count FROM cash_entries WHERE gdate=?", (iso,))
        d.update(dict(cash) if cash else {"service_total": 0, "expense_total": 0,
                                         "cash_count": 0})
        returns = self.db.one(
            "SELECT COALESCE(SUM(CASE WHEN kind='sell_return' THEN total END),0)"
            "   AS return_total,"
            " COALESCE(SUM(CASE WHEN kind='sell_return' THEN profit END),0)"
            "   AS return_profit,"
            " COALESCE(SUM(CASE WHEN kind='buy_return' THEN total END),0)"
            "   AS buy_return_total"
            " FROM returns WHERE gdate=?", (iso,))
        d.update(dict(returns) if returns else {"return_total": 0, "return_profit": 0,
                                                "buy_return_total": 0})
        d["profit"] = int(d.get("profit") or 0) + int(d.get("return_profit") or 0)
        d["net_profit"] = (int(d["profit"]) + int(d["service_total"])
                          - int(d["expense_total"]))
        return d

    def month_totals(self, jy: int, jm: int) -> Dict[str, Any]:
        row = self.db.one(
            "SELECT COALESCE(SUM(CASE WHEN kind='buy' THEN total END),0) AS buy_total,"
            " COALESCE(SUM(CASE WHEN kind='buy' THEN 1 END),0) AS buy_count,"
            " COALESCE(SUM(CASE WHEN kind='sell' THEN total END),0) AS sell_total,"
            " COALESCE(SUM(CASE WHEN kind='sell' THEN total_cost END),0) AS sell_cost,"
            " COALESCE(SUM(CASE WHEN kind='sell' THEN profit END),0) AS profit,"
            " COALESCE(SUM(CASE WHEN kind='sell' THEN 1 END),0) AS sell_count"
            " FROM invoices WHERE jyear=? AND jmonth=?", (jy, jm))
        d = dict(row) if row else {}
        d.update(self.month_cash_totals(jy, jm))
        returns = self.db.one(
            "SELECT COALESCE(SUM(CASE WHEN kind='sell_return' THEN total END),0)"
            "   AS return_total,"
            " COALESCE(SUM(CASE WHEN kind='sell_return' THEN profit END),0)"
            "   AS return_profit,"
            " COALESCE(SUM(CASE WHEN kind='buy_return' THEN total END),0)"
            "   AS buy_return_total,"
            " COALESCE(SUM(CASE WHEN kind='sell_return' THEN 1 END),0)"
            "   AS return_count FROM returns WHERE jyear=? AND jmonth=?",
            (int(jy), int(jm)))
        d.update(dict(returns) if returns else {"return_total": 0, "return_profit": 0,
                                                "buy_return_total": 0, "return_count": 0})
        # سود خالص ماه = سود فروش کالا (پس از کسر سود برگشتی) + خدمات − هزینه
        d["profit"] = int(d.get("profit") or 0) + int(d.get("return_profit") or 0)
        d["net_profit"] = (int(d["profit"]) + int(d["service_total"])
                          - int(d["expense_total"]))
        d["jy"], d["jm"] = jy, jm
        d["label"] = jalali.ym_label(jy, jm)
        return d

    def month_products(self, jy: int, jm: int) -> List[Dict[str, Any]]:
        rows = {int(r["product_id"]): dict(r) for r in self.db.query(
            "SELECT p.id AS product_id, p.name AS name,"
            " SUM(l.qty) AS qty, SUM(l.total) AS sell_total,"
            " SUM(l.unit_cost * l.qty) AS cost, SUM(l.profit) AS profit"
            " FROM invoice_lines l JOIN invoices i ON i.id=l.invoice_id"
            " JOIN products p ON p.id=l.product_id"
            " WHERE i.kind='sell' AND i.jyear=? AND i.jmonth=?"
            " GROUP BY p.id, p.name", (jy, jm))}
        # برگشت از فروش، تعداد/فروش/سود همان کالا را در همان ماه کم می‌کند
        for r in self.db.query(
                "SELECT p.id AS product_id, p.name AS name,"
                " -SUM(l.qty) AS qty, -SUM(l.total) AS sell_total,"
                " -SUM(l.unit_cost * l.qty) AS cost, SUM(l.profit) AS profit"
                " FROM return_lines l JOIN returns r ON r.id=l.return_id"
                " JOIN products p ON p.id=l.product_id"
                " WHERE r.kind='sell_return' AND r.jyear=? AND r.jmonth=?"
                " GROUP BY p.id, p.name", (jy, jm)):
            key = int(r["product_id"])
            if key not in rows:
                rows[key] = dict(r)
                rows[key]["product_id"] = key
            else:
                for field in ("qty", "sell_total", "cost", "profit"):
                    rows[key][field] = int(rows[key].get(field) or 0) + int(r[field] or 0)
        return sorted(rows.values(), key=lambda r: -int(r.get("profit") or 0))

    def month_entries(self, jy: int, jm: int, limit: int = 500) -> List[Dict[str, Any]]:
        rows = self.db.query(
            "SELECT i.jdate AS jdate, i.party AS party, i.id AS invoice_id,"
            " p.name AS name, l.qty AS qty, l.unit_price AS unit_price,"
            " l.unit_cost AS unit_cost, l.profit AS profit"
            " FROM invoice_lines l JOIN invoices i ON i.id=l.invoice_id"
            " JOIN products p ON p.id=l.product_id"
            " WHERE i.kind='sell' AND i.jyear=? AND i.jmonth=?"
            " ORDER BY i.gdate DESC, l.id DESC LIMIT ?", (jy, jm, int(limit)))
        return [dict(r) for r in rows]

    # -------------------------------------------------- گزارش بازهٔ دلخواه
    def year_bounds_iso(self, jy: int) -> tuple:
        """(اولین روز، آخرین روز) یک سال شمسی به تاریخ میلادی ISO."""
        jy = int(jy)
        last = jalali.month_length(jy, 12)
        return (jalali.gregorian_str_of(jy, 1, 1),
                jalali.gregorian_str_of(jy, 12, last))

    def period_report(self, from_iso: str, to_iso: str) -> Dict[str, Any]:
        """گزارش کامل یک بازهٔ دلخواه (هر دو سر شامل).

        خروجی یک بستهٔ آمادهٔ نمایش/چاپ است: جمع‌های مالی، هزینه‌ها و خدمات به
        تفکیک سرفصل با ریز اقلام، فروش به تفکیک کالا، ماه‌های دوره، نمودار روزانه
        و فهرست اسناد. مبنای تاریخ، ``gdate`` (میلادی ISO) است تا بازه‌هایی که
        از چند سال شمسی می‌گذرند هم دقیق باشند.
        """
        from datetime import timedelta

        start = jalali.parse_g(from_iso)
        end = jalali.parse_g(to_iso)
        if end < start:
            start, end = end, start
        start_iso, end_iso = start.isoformat(), end.isoformat()
        span = (end - start).days + 1

        def _nums(row) -> Dict[str, int]:
            return {key: int(value or 0) for key, value in dict(row).items()} if row else {}

        invoices: Dict[str, Dict[str, int]] = {"sell": {}, "buy": {}}
        for row in self.db.query(
                "SELECT kind, COUNT(*) AS n, COALESCE(SUM(total),0) AS total,"
                " COALESCE(SUM(total_cost),0) AS cost,"
                " COALESCE(SUM(profit),0) AS profit,"
                " COALESCE(SUM(discount),0) AS discount,"
                " COALESCE(SUM(paid),0) AS paid"
                " FROM invoices WHERE gdate>=? AND gdate<=? GROUP BY kind",
                (start_iso, end_iso)):
            values = dict(row)
            kind = str(values.pop("kind"))
            invoices[kind] = _nums(values)
        sale = invoices.get("sell", {})
        buy = invoices.get("buy", {})
        returns = _nums(self.db.one(
            "SELECT COUNT(*) AS n, COALESCE(SUM(total),0) AS total,"
            " COALESCE(SUM(profit),0) AS profit FROM returns"
            " WHERE kind='sell_return' AND gdate>=? AND gdate<=?",
            (start_iso, end_iso)))
        buy_returns = _nums(self.db.one(
            "SELECT COUNT(*) AS n, COALESCE(SUM(total),0) AS total FROM returns"
            " WHERE kind='buy_return' AND gdate>=? AND gdate<=?",
            (start_iso, end_iso)))
        cash = _nums(self.db.one(
            "SELECT COALESCE(SUM(CASE WHEN kind='service' THEN 1 END),0) AS service_count,"
            " COALESCE(SUM(CASE WHEN kind='service' THEN amount END),0) AS service_total,"
            " COALESCE(SUM(CASE WHEN kind='expense' THEN 1 END),0) AS expense_count,"
            " COALESCE(SUM(CASE WHEN kind='expense' THEN amount END),0) AS expense_total"
            " FROM cash_entries WHERE gdate>=? AND gdate<=?", (start_iso, end_iso)))

        def _breakdown(kind: str) -> List[Dict[str, Any]]:
            """جمع هر سرفصل (قبض، اجاره، اقلام مصرفی، …) از بزرگ به کوچک."""
            rows = []
            for row in self.db.query(
                    "SELECT TRIM(category) AS category, COUNT(*) AS n,"
                    " COALESCE(SUM(amount),0) AS amount FROM cash_entries"
                    " WHERE kind=? AND gdate>=? AND gdate<=?"
                    " GROUP BY TRIM(category) ORDER BY amount DESC, category",
                    (kind, start_iso, end_iso)):
                rows.append({"category": str(row["category"] or ""),
                             "count": int(row["n"] or 0),
                             "amount": int(row["amount"] or 0)})
            return rows

        def _items(kind: str) -> List[Dict[str, Any]]:
            return [dict(row) for row in self.db.query(
                "SELECT id, gdate, jdate, title, TRIM(category) AS category,"
                " amount, party, note FROM cash_entries"
                " WHERE kind=? AND gdate>=? AND gdate<=? ORDER BY gdate, id",
                (kind, start_iso, end_iso))]

        # نمودار روزانه؛ برای بازه‌های خیلی بلند به ماه جمع می‌شود تا خوانا بماند.
        series = []
        if span <= 400:
            series = self.daily_profit_series(span, end_iso=end_iso)

        buckets: Dict[tuple, Dict[str, Any]] = {}
        empty_bucket = {"sell_total": 0, "sell_count": 0, "buy_total": 0,
                        "profit": 0, "service": 0, "expense": 0,
                        "return_total": 0, "return_profit": 0}
        for row in self.db.query(
                "SELECT jyear, jmonth,"
                " COALESCE(SUM(CASE WHEN kind='sell' THEN total END),0) AS sell_total,"
                " COALESCE(SUM(CASE WHEN kind='sell' THEN profit END),0) AS profit,"
                " COALESCE(SUM(CASE WHEN kind='sell' THEN 1 END),0) AS sell_count,"
                " COALESCE(SUM(CASE WHEN kind='buy' THEN total END),0) AS buy_total"
                " FROM invoices WHERE gdate>=? AND gdate<=? GROUP BY jyear, jmonth",
                (start_iso, end_iso)):
            key = (int(row["jyear"]), int(row["jmonth"]))
            slot = dict(empty_bucket)
            slot.update({name: int(row[name] or 0) for name in
                         ("sell_total", "profit", "sell_count", "buy_total")})
            buckets[key] = slot
        for row in self.db.query(
                "SELECT jyear, jmonth,"
                " COALESCE(SUM(total),0) AS return_total,"
                " COALESCE(SUM(profit),0) AS return_profit FROM returns"
                " WHERE kind='sell_return' AND gdate>=? AND gdate<=?"
                " GROUP BY jyear, jmonth", (start_iso, end_iso)):
            key = (int(row["jyear"]), int(row["jmonth"]))
            slot = buckets.setdefault(key, dict(empty_bucket))
            slot["return_total"] += int(row["return_total"] or 0)
            slot["return_profit"] += int(row["return_profit"] or 0)
        for row in self.db.query(
                "SELECT jyear, jmonth,"
                " COALESCE(SUM(CASE WHEN kind='service' THEN amount END),0) AS service,"
                " COALESCE(SUM(CASE WHEN kind='expense' THEN amount END),0) AS expense"
                " FROM cash_entries WHERE gdate>=? AND gdate<=? GROUP BY jyear, jmonth",
                (start_iso, end_iso)):
            key = (int(row["jyear"]), int(row["jmonth"]))
            slot = buckets.setdefault(key, dict(empty_bucket))
            slot["service"] += int(row["service"] or 0)
            slot["expense"] += int(row["expense"] or 0)
        months = []
        for key in sorted(buckets):
            slot = buckets[key]
            slot["jyear"], slot["jmonth"] = key
            slot["profit"] += int(slot.get("return_profit") or 0)
            slot["net_profit"] = (int(slot["profit"]) + int(slot["service"])
                                  - int(slot["expense"]))
            slot["label"] = jalali.ym_label(key[0], key[1])
            months.append(slot)

        # فروش به تفکیک کالا (با کسر برگشت از فروش همان کالا)
        products: Dict[int, Dict[str, Any]] = {}
        for row in self.db.query(
                "SELECT p.id AS product_id, p.name AS name, SUM(l.qty) AS qty,"
                " SUM(l.total) AS sell_total, SUM(l.unit_cost * l.qty) AS cost,"
                " SUM(l.profit) AS profit"
                " FROM invoice_lines l JOIN invoices i ON i.id=l.invoice_id"
                " JOIN products p ON p.id=l.product_id"
                " WHERE i.kind='sell' AND i.gdate>=? AND i.gdate<=?"
                " GROUP BY p.id, p.name", (start_iso, end_iso)):
            products[int(row["product_id"])] = {
                "product_id": int(row["product_id"]), "name": str(row["name"] or ""),
                "qty": int(row["qty"] or 0), "sell_total": int(row["sell_total"] or 0),
                "cost": int(row["cost"] or 0), "profit": int(row["profit"] or 0)}
        for row in self.db.query(
                "SELECT p.id AS product_id, p.name AS name, -SUM(l.qty) AS qty,"
                " -SUM(l.total) AS sell_total, -SUM(l.unit_cost * l.qty) AS cost,"
                " SUM(l.profit) AS profit"
                " FROM return_lines l JOIN returns r ON r.id=l.return_id"
                " JOIN products p ON p.id=l.product_id"
                " WHERE r.kind='sell_return' AND r.gdate>=? AND r.gdate<=?"
                " GROUP BY p.id, p.name", (start_iso, end_iso)):
            key = int(row["product_id"])
            slot = products.setdefault(key, {
                "product_id": key, "name": str(row["name"] or ""), "qty": 0,
                "sell_total": 0, "cost": 0, "profit": 0})
            for name in ("qty", "sell_total", "cost", "profit"):
                slot[name] += int(row[name] or 0)
        product_rows = sorted(products.values(), key=lambda item: -int(item["profit"]))

        # فهرست اسناد دوره: فاکتورها و خدمات/هزینه‌ها
        documents: List[Dict[str, Any]] = []
        for row in self.db.query(
                "SELECT id, kind, gdate, jdate, party, invoice_no, total, profit"
                " FROM invoices WHERE gdate>=? AND gdate<=?", (start_iso, end_iso)):
            is_sell = str(row["kind"]) == "sell"
            documents.append({
                "id": int(row["id"]), "gdate": str(row["gdate"]),
                "jdate": str(row["jdate"]), "kind": str(row["kind"]),
                "kind_label": "فروش" if is_sell else "خرید",
                "title": (("فاکتور " + str(row["invoice_no"] or "")).strip()
                          if str(row["invoice_no"] or "").strip() else
                          ("فاکتور فروش" if is_sell else "فاکتور خرید")),
                "party": str(row["party"] or ""),
                "amount": int(row["total"] or 0),
                "profit": int(row["profit"] or 0) if is_sell else 0,
            })
        for row in self.db.query(
                "SELECT id, kind, gdate, jdate, title, TRIM(category) AS category,"
                " amount, party FROM cash_entries WHERE gdate>=? AND gdate<=?",
                (start_iso, end_iso)):
            documents.append({
                "id": int(row["id"]), "gdate": str(row["gdate"]),
                "jdate": str(row["jdate"]), "kind": str(row["kind"]),
                "kind_label": "خدمت" if str(row["kind"]) == "service" else "هزینه",
                "title": str(row["title"] or ""),
                "category": str(row["category"] or ""),
                "party": str(row["party"] or ""),
                "amount": int(row["amount"] or 0), "profit": 0,
            })
        documents.sort(key=lambda item: (item["gdate"], item["id"]), reverse=True)

        sell_total = int(sale.get("total", 0))
        sell_cost = int(sale.get("cost", 0))
        return_total = int(returns.get("total", 0))
        gross_profit = int(sale.get("profit", 0)) + int(returns.get("profit", 0))
        service_total = int(cash.get("service_total", 0))
        expense_total = int(cash.get("expense_total", 0))
        first_j = jalali.to_jalali(start)
        last_j = jalali.to_jalali(end)
        from_text = jalali.format_j(*first_j)
        to_text = jalali.format_j(*last_j)
        return {
            "from_iso": start_iso, "to_iso": end_iso,
            "from_jdate": from_text, "to_jdate": to_text,
            "days": span,
            "label": f"از {from_text} تا {to_text}",
            "sell_total": sell_total, "sell_cost": sell_cost, "sell_count": int(sale.get("n", 0)),
            "sell_profit": int(sale.get("profit", 0)),
            "buy_total": int(buy.get("total", 0)), "buy_count": int(buy.get("n", 0)),
            "buy_return_total": int(buy_returns.get("total", 0)),
            "return_total": return_total, "return_count": int(returns.get("n", 0)),
            "return_profit": int(returns.get("profit", 0)),
            "service_total": service_total, "service_count": int(cash.get("service_count", 0)),
            "expense_total": expense_total, "expense_count": int(cash.get("expense_count", 0)),
            "gross_profit": gross_profit,
            "net_sales": sell_total - return_total,
            "net_profit": gross_profit + service_total - expense_total,
            "expenses": _breakdown("expense"), "expense_items": _items("expense"),
            "services": _breakdown("service"), "service_items": _items("service"),
            "series": series, "months": months, "products": product_rows,
            "documents": documents,
        }

    def months_summary(self, jy: Optional[int] = None) -> List[Dict[str, Any]]:
        sql = ("SELECT jyear, jmonth,"
               " COALESCE(SUM(CASE WHEN kind='buy' THEN total END),0) AS buy_total,"
               " COALESCE(SUM(CASE WHEN kind='buy' THEN 1 END),0) AS buy_count,"
               " COALESCE(SUM(CASE WHEN kind='sell' THEN total END),0) AS sell_total,"
               " COALESCE(SUM(CASE WHEN kind='sell' THEN total_cost END),0) AS sell_cost,"
               " COALESCE(SUM(CASE WHEN kind='sell' THEN profit END),0) AS profit,"
               " COALESCE(SUM(CASE WHEN kind='sell' THEN 1 END),0) AS sell_count"
               " FROM invoices")
        params: List[Any] = []
        if jy is not None:
            sql += " WHERE jyear=?"
            params.append(int(jy))
        sql += " GROUP BY jyear, jmonth"
        months: Dict[tuple, Dict[str, Any]] = {}
        empty = {"buy_total": 0, "buy_count": 0, "sell_total": 0, "sell_cost": 0,
                 "profit": 0, "sell_count": 0, "service_total": 0, "service_count": 0,
                 "expense_total": 0, "expense_count": 0, "return_total": 0,
                 "return_profit": 0, "buy_return_total": 0, "return_count": 0}
        for r in self.db.query(sql, tuple(params)):
            key = (int(r["jyear"]), int(r["jmonth"]))
            row = dict(r)
            row.pop("jyear", None)
            row.pop("jmonth", None)
            months[key] = row
        # برگشت از فروش سود ماه را کم می‌کند و برگشت از خرید جمع خرید را
        return_sql = ("SELECT jyear, jmonth,"
                      " COALESCE(SUM(CASE WHEN kind='sell_return' THEN total END),0)"
                      "   AS return_total,"
                      " COALESCE(SUM(CASE WHEN kind='sell_return' THEN profit END),0)"
                      "   AS return_profit,"
                      " COALESCE(SUM(CASE WHEN kind='buy_return' THEN total END),0)"
                      "   AS buy_return_total,"
                      " COALESCE(SUM(CASE WHEN kind='sell_return' THEN 1 END),0)"
                      "   AS return_count FROM returns")
        return_params: List[Any] = []
        if jy is not None:
            return_sql += " WHERE jyear=?"
            return_params.append(int(jy))
        return_sql += " GROUP BY jyear, jmonth"
        for r in self.db.query(return_sql, tuple(return_params)):
            key = (int(r["jyear"]), int(r["jmonth"]))
            row = months.setdefault(key, {})
            for field in ("return_total", "return_profit", "buy_return_total",
                          "return_count"):
                row[field] = int(r[field] or 0)
        # ماه‌هایی که فقط خدمات یا هزینه دارند هم باید در گزارش بیایند
        cash_sql = ("SELECT jyear, jmonth,"
                    " COALESCE(SUM(CASE WHEN kind='service' THEN amount END),0)"
                    "   AS service_total,"
                    " COALESCE(SUM(CASE WHEN kind='service' THEN 1 END),0)"
                    "   AS service_count,"
                    " COALESCE(SUM(CASE WHEN kind='expense' THEN amount END),0)"
                    "   AS expense_total,"
                    " COALESCE(SUM(CASE WHEN kind='expense' THEN 1 END),0)"
                    "   AS expense_count"
                    " FROM cash_entries")
        cash_params: List[Any] = []
        if jy is not None:
            cash_sql += " WHERE jyear=?"
            cash_params.append(int(jy))
        cash_sql += " GROUP BY jyear, jmonth"
        for r in self.db.query(cash_sql, tuple(cash_params)):
            key = (int(r["jyear"]), int(r["jmonth"]))
            row = months.setdefault(key, {})
            row.update({k: r[k] for k in ("service_total", "service_count",
                                          "expense_total", "expense_count")})
        out = []
        for key in sorted(months, reverse=True):
            d = dict(empty)
            d.update({k: v for k, v in months[key].items() if v is not None})
            d["jyear"], d["jmonth"] = key
            d["profit"] = int(d["profit"]) + int(d.get("return_profit") or 0)
            d["net_profit"] = (int(d["profit"]) + int(d["service_total"])
                              - int(d["expense_total"]))
            d["label"] = jalali.ym_label(key[0], key[1])
            out.append(d)
        return out

    def years(self) -> List[int]:
        rows = self.db.query("SELECT DISTINCT jyear FROM invoices"
                             " UNION SELECT DISTINCT jyear FROM cash_entries"
                             " UNION SELECT DISTINCT jyear FROM returns"
                             " ORDER BY jyear DESC")
        years = [int(r["jyear"]) for r in rows]
        jy_today = jalali.today()[0]
        if jy_today not in years:
            years.insert(0, jy_today)
        return years

    def inventory_value(self) -> int:
        return int(self.db.value(
            "SELECT COALESCE(SUM(stock * avg_cost), 0) FROM products WHERE stock > 0", (), 0))

    def overview(self) -> Dict[str, Any]:
        """خلاصهٔ داشبورد: امروز، این ماه، ماه قبل، انبار."""
        jy, jm, _ = jalali.today()
        py, pm = jalali.add_months(jy, jm, -1)
        today = self.day_summary()
        this_month = self.month_totals(jy, jm)
        last_month = self.month_totals(py, pm)
        low = self.low_stock()
        low_items = [p["name"] for p in self.products()
                     if not p["archived"] and int(p["stock"]) <= low]
        return {
            "today": today,
            "month": this_month,
            "last_month": last_month,
            "inventory_value": self.inventory_value(),
            "product_count": len([p for p in self.products() if not p["archived"]]),
            "low_stock_count": len(low_items),
            "low_stock_items": low_items[:8],
            "cash_balance": self.cash_balance(),
            "receivables": self.receivables_total(),
            "payables": self.payables_total(),
        }

    # -------------------------------------------------- فهرست انبار
    SORTS = {
        "name": lambda p: normalize(p["name"]),
        "stock": lambda p: (int(p["stock"]), normalize(p["name"])),
        "avg_cost": lambda p: (int(p["avg_cost"]), normalize(p["name"])),
        "last_buy": lambda p: (int(p["last_buy_price"]), normalize(p["name"])),
        "value": lambda p: (int(p["stock"]) * int(p["avg_cost"]), normalize(p["name"])),
        "profit_potential": lambda p: (int(p["last_sale_price"]) - int(p["avg_cost"]), normalize(p["name"])),
    }

    def inventory_rows(self, query: str = "", sort: str = "name", desc: bool = False,
                       include_archived: bool = False, only_in_stock: bool = False) -> List[Dict[str, Any]]:
        items = [p for p in self.products()
                 if include_archived or not p["archived"]]
        if query.strip():
            items = [r["product"] for r in search_products(items, query, limit=100000)]
        if only_in_stock:
            items = [p for p in items if int(p["stock"]) != 0]
        key = self.SORTS.get(sort, self.SORTS["name"])
        items.sort(key=key, reverse=bool(desc))
        out = []
        for p in items:
            d = dict(p)
            d["value"] = int(p["stock"]) * int(p["avg_cost"])
            out.append(d)
        return out

    # -------------------------------------------------- خروجی و پشتیبان
    def export_cash_csv(self, path: str | Path, jy: Optional[int] = None,
                        jm: Optional[int] = None, kind: Optional[str] = None,
                        text: str = "") -> Path:
        """خروجی اکسل (CSV) از خدمات و هزینه‌ها (با همان فیلترهای فهرست)."""
        path = Path(path)
        rows = self.list_cash_entries(kind=kind, jy=jy, jm=jm, text=text)
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["تاریخ", "نوع", "عنوان", "دسته", "طرف حساب", "شماره سند",
                        "مبلغ", "اثر بر سود ماه (منفی = هزینه)", "توضیح"])
            for r in reversed(rows):
                w.writerow([r["jdate"], r["kind_label"], r["title"], r["category"],
                            r["party"], r["invoice_no"], r["amount"],
                            r["signed_amount"], r["note"]])
        return path

    def export_inventory_csv(self, path: str | Path) -> Path:
        path = Path(path)
        rows = self.inventory_rows(sort="name", include_archived=True)
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["نام کالا", "برند/شرکت", "دسته", "واحد", "موجودی",
                        "میانگین قیمت خرید", "قیمت فروش پیشفروش",
                        "آخرین قیمت خرید", "آخرین قیمت فروش",
                        "ارزش موجودی", "آرشیو"])
            for p in rows:
                w.writerow([p["name"], p["brand"], p["category"], p["unit"], p["stock"],
                            p["avg_cost"], p.get("sell_price") or 0,
                            p["last_buy_price"], p["last_sale_price"],
                            p["value"], "بله" if p["archived"] else "خیر"])
        return path

    def export_sales_csv(self, path: str | Path, jy: Optional[int] = None,
                         jm: Optional[int] = None) -> Path:
        path = Path(path)
        sql = ("SELECT i.jdate, i.party, i.invoice_no, i.id AS invoice_id, p.name, l.qty,"
               " l.unit_price, l.unit_cost, l.total, l.profit FROM invoice_lines l"
               " JOIN invoices i ON i.id=l.invoice_id JOIN products p ON p.id=l.product_id"
               " WHERE i.kind='sell'")
        params: List[Any] = []
        if jy is not None:
            sql += " AND i.jyear=?"
            params.append(int(jy))
        if jm is not None:
            sql += " AND i.jmonth=?"
            params.append(int(jm))
        sql += " ORDER BY i.gdate, l.id"
        rows = self.db.query(sql, tuple(params))
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["تاریخ", "خریدار", "شماره فاکتور", "کالا", "تعداد",
                        "قیمت فروش", "قیمت خرید", "جمع فروش", "سود"])
            for r in rows:
                w.writerow([r["jdate"], r["party"], r["invoice_no"] or r["invoice_id"],
                            r["name"], r["qty"], r["unit_price"], r["unit_cost"],
                            r["total"], r["profit"]])
        return path

    def backup_to(self, path: str | Path) -> Path:
        return self.db.backup_to(path)

    # -------------------------------------------------- پشتیبان خودکار بستن
    def backup_folder(self) -> Path:
        """پوشهٔ دلخواه پشتیبان (اگر تنظیم نشده باشد، پوشهٔ پیش‌فرض backups)."""
        raw = str(self.setting("backup_dir", "") or "").strip().strip('"')
        if raw:
            return Path(raw)
        return backups_dir()

    def backup_on_close(self, force: bool = False) -> Optional[Path]:
        """پشتیبان تاریخ‌دار با نام شمسی و ساعت ۲۴ساعته، هنگام بستن برنامه.

        نام فایل مثل ``AmirHesab-backup-1405-08-09-23-59.db`` است تا آخرین
        نسخه در پوشه به‌راحتی پیدا شود. اگر مسیر دلخواه در دسترس نباشد، به
        پوشهٔ پیش‌فرض پشتیبان برمی‌گردد تا داده از دست نرود.
        """
        if not force and str(self.setting("backup_on_close", "1")) != "1":
            return None
        try:
            if not self.db.path.exists() or self.db.path.stat().st_size == 0:
                return None
        except OSError:
            return None
        jy, jm, jd = jalali.today()
        now = _dt.datetime.now()
        base = f"AmirHesab-backup-{jy:04d}-{jm:02d}-{jd:02d}-{now:%H-%M}"
        folder = self.backup_folder()
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            folder = backups_dir()
        target = folder / f"{base}.db"
        counter = 2
        while target.exists():
            target = folder / f"{base}-{counter}.db"
            counter += 1
        self.db.backup_to(target)
        try:
            self.set_setting("last_backup_path", str(target))
            self.set_setting("last_backup_at",
                             now.strftime("%Y-%m-%d %H:%M:%S"))
        except Exception:
            pass
        return target

    def restore_from(self, path: str | Path) -> None:
        self.db.restore_from(path)

    def db_path(self) -> Path:
        return self.db.path
