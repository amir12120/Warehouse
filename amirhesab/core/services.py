"""منطق اصلی برنامه (بدون هیچ وابستگی به رابط کاربری).

همهٔ محاسبه‌های انبار و سود اینجا انجام می‌شود تا هم رابط کاربری ساده بماند و هم
بتوان با تست‌های خودکار درستی‌شان را ثابت کرد.
"""

from __future__ import annotations

import csv
import datetime as _dt
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

from . import jalali, security
from .db import Database, normalize_key
from .ptext import (clean_display_name, format_num, normalize, normalize_name_key,
                    to_latin_digits)
from .search import find_by_norm, has_exact, search_products

SETTING_DEFAULTS = {
    "shop_name": "فروشگاه موبایل امیر",
    "fa_digits": "1",          # نمایش اعداد فارسی
    "low_stock": "2",          # آستانهٔ هشدار کم‌موجودی
}

# روش ارزش‌گذاری انبار (مثل ERPNext): میانگین متحرک یا اولین ورود، اولین خروج
VALUATION_METHODS = {"moving": "میانگین متحرک", "fifo": "اولین ورود، اولین خروج"}
DEFAULT_VALUATION = "moving"


CASH_KINDS = {"expense": "هزینه", "service": "خدمت"}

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
INVOICE_PREFIXES = {"buy": "خرید", "sell": "فروش", "expense": "هزینه", "service": "خدمت"}

# جدولی که هر نوع سند در آن ذخیره می‌شود
_INVOICE_TABLES = {"buy": "invoices", "sell": "invoices",
                   "expense": "cash_entries", "service": "cash_entries"}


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
            except Exception:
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
        while True:
            seq += 1
            candidate = self._format_invoice_no(kind, jy, seq)
            row = self._x(f"SELECT 1 FROM {table} WHERE invoice_no=?", (candidate,)).fetchone()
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
        rows = self.db.query(
            f"SELECT invoice_no FROM {table} WHERE invoice_no<>'' "
            "ORDER BY id DESC LIMIT ?", (int(limit),))
        return [str(r["invoice_no"]) for r in rows]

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

    def reset_to_defaults(self) -> None:
        """همهٔ داده‌های برنامه را به حالت کارخانه بازمی‌گرداند.

        تمام تنظیمات، کالاها، فاکتورها و حرکات انبار پاک می‌شوند
        و تنظیمات پیش‌فرض برنامه بازیابی می‌شود.
        """
        self._settings = {}
        self.db.execute(
            "DELETE FROM meta",
        )
        self._invalidate()

    def shop_name(self) -> str:
        return self.setting("shop_name") or ""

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

    # ------------------------------------------------------------ مغایرت‌گیری
    def reconcile_preview(self, warehouse_id: int) -> List[Dict[str, Any]]:
        """موجودی دفتری هر کالا در یک انبار — برای شمارش فیزیکی."""
        rows = self.db.query(
            "SELECT p.id AS product_id, p.name AS name, p.unit AS unit, "
            "       COALESCE(w.qty, 0) AS ledger_qty, COALESCE(w.avg_cost, 0) AS unit_cost "
            "FROM products p LEFT JOIN warehouse_stock w "
            "  ON w.product_id=p.id AND w.warehouse_id=? "
            "WHERE p.archived=0 AND COALESCE(w.qty, 0) > 0 ORDER BY p.name",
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
            prepared.append({"product_id": pid, "name": prod["name"],
                             "ledger_qty": ledger, "counted_qty": counted,
                             "diff": diff,
                             "unit_cost": int(prod["avg_cost"] or 0)})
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

    # -------------------------------------------------- فاکتور خرید (ورود کالا)
    def add_purchase(self, items: Sequence[Dict[str, Any]], jy: int, jm: int, jd: int,
                     party: str = "", invoice_no: str = "", note: str = "",
                     warehouse_id: Optional[int] = None) -> Dict[str, Any]:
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
            cur = self._x(
                "INSERT INTO invoices(kind, gdate, jdate, jyear, jmonth, party, invoice_no, note, "
                "total, warehouse_id) "
                "VALUES('buy', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (gdate, jdate, jy, jm, party.strip(), number, note.strip(), total, wh_id))
            invoice_id = int(cur.lastrowid)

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
                "lines": len(prepared), "new_products": new_products, "jdate": jdate,
                "warehouse_id": wh_id}

    # -------------------------------------------------- فاکتور فروش
    def add_sale(self, items: Sequence[Dict[str, Any]], jy: int, jm: int, jd: int,
                 party: str = "", invoice_no: str = "", note: str = "",
                 allow_negative: bool = False,
                 warehouse_id: Optional[int] = None) -> Dict[str, Any]:
        """ثبت فروش: موجودی کم می‌شود، سود با قیمت خرید همان لحظه قفل می‌شود."""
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
        for row in prepared:
            prod = self.product(row["product_id"])
            unit_cost = self.unit_cost_for_sale(int(row["product_id"]), wh_id, row["qty"])
            row["unit_cost"] = unit_cost
            row["total"] = row["qty"] * row["unit_price"]
            row["profit"] = (row["unit_price"] - unit_cost) * row["qty"]
            total += row["total"]
            total_cost += unit_cost * row["qty"]
            profit_total += row["profit"]

        # نوشتن فاکتور به‌صورت یک‌جا (یا همهٔ سطرها ثبت می‌شود یا هیچ‌کدام)
        with self._tx():
            number = (to_latin_digits(invoice_no.strip())
                      or self._allocate_invoice_no("sell", jy))
            cur = self._x(
                "INSERT INTO invoices(kind, gdate, jdate, jyear, jmonth, party, invoice_no, note, "
                "total, total_cost, profit, warehouse_id) "
                "VALUES('sell', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (gdate, jdate, jy, jm, party.strip(), number, note.strip(),
                 total, total_cost, profit_total, wh_id))
            invoice_id = int(cur.lastrowid)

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
                "profit": profit_total, "cost": total_cost, "lines": len(prepared),
                "jdate": jdate, "negative": bool(problems), "warehouse_id": wh_id}

    # -------------------------------------------------- ویرایش فاکتور خرید/فروش
    def update_invoice(self, invoice_id: int, items: Sequence[Dict[str, Any]],
                       jy: int, jm: int, jd: int, party: str = "", note: str = "",
                       invoice_no: Optional[str] = None,
                       allow_negative: bool = False,
                       warehouse_id: Optional[int] = None) -> Dict[str, Any]:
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
            # اثر فاکتور قبلی برداشته می‌شود تا موجودی واقعی (بدون این فاکتور) دیده شود
            self._x("DELETE FROM movements WHERE invoice_id=?", (int(invoice_id),))
            self._x("DELETE FROM invoice_lines WHERE invoice_id=?", (int(invoice_id),))
            for pid in set(old_products) | {int(r["product_id"]) for r in prepared}:
                self._recalc_with(pid)

            if is_sell:
                needed: Dict[int, int] = {}
                for row in prepared:
                    needed[row["product_id"]] = needed.get(row["product_id"], 0) + row["qty"]
                problems = []
                for pid, qty in needed.items():
                    prod = self.product(pid)
                    wh_qty = int(self.stock_in_warehouse(int(pid), wh_id)["qty"])
                    if wh_qty < qty:
                        problems.append({"name": prod["name"], "qty": qty, "stock": wh_qty})
                if problems and not allow_negative:
                    raise InsufficientStock(problems)

            for row in prepared:
                if is_sell:
                    unit_cost = self.unit_cost_for_sale(int(row["product_id"]), wh_id, row["qty"])
                    row["unit_cost"] = unit_cost
                    row["total"] = row["qty"] * row["unit_price"]
                    row["profit"] = (row["unit_price"] - unit_cost) * row["qty"]
                    total += row["total"]
                    total_cost += unit_cost * row["qty"]
                    profit_total += row["profit"]
                    self._x(
                        "INSERT INTO invoice_lines(invoice_id, product_id, qty, unit_price, "
                        "unit_cost, total, profit) VALUES(?, ?, ?, ?, ?, ?, ?)",
                        (int(invoice_id), row["product_id"], row["qty"], row["unit_price"],
                         row["unit_cost"], row["total"], row["profit"]))
                    self._x(
                        "INSERT INTO movements(product_id, kind, qty_delta, unit_price, unit_cost, "
                        "gdate, jdate, jyear, jmonth, invoice_id, note, warehouse_id) "
                        "VALUES(?, 'sell', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (row["product_id"], -row["qty"], row["unit_price"], row["unit_cost"],
                         gdate, jdate, jy, jm, int(invoice_id), party.strip(), wh_id))
                else:
                    row["total"] = row["qty"] * row["unit_price"]
                    total += row["total"]
                    self._x(
                        "INSERT INTO invoice_lines(invoice_id, product_id, qty, unit_price, "
                        "unit_cost, total, profit) VALUES(?, ?, ?, ?, 0, ?, 0)",
                        (int(invoice_id), row["product_id"], row["qty"], row["unit_price"],
                         row["total"]))
                    self._x(
                        "INSERT INTO movements(product_id, kind, qty_delta, unit_price, unit_cost, "
                        "gdate, jdate, jyear, jmonth, invoice_id, note, warehouse_id) "
                        "VALUES(?, 'buy', ?, ?, 0, ?, ?, ?, ?, ?, ?, ?)",
                        (row["product_id"], row["qty"], row["unit_price"], gdate, jdate, jy, jm,
                         int(invoice_id), party.strip(), wh_id))
                self._recalc_with(int(row["product_id"]))

            number = (invoice_no or inv["invoice_no"] or "").strip()
            if not number:
                number = self._allocate_invoice_no(kind, jy)
            self._x(
                "UPDATE invoices SET gdate=?, jdate=?, jyear=?, jmonth=?, party=?, invoice_no=?, "
                "note=?, total=?, total_cost=?, profit=?, warehouse_id=? WHERE id=?",
                (gdate, jdate, jy, jm, party.strip(), number, note.strip(), total,
                 total_cost, profit_total, wh_id, int(invoice_id)))
            self._invalidate()
        return {"invoice_id": int(invoice_id), "invoice_no": number, "kind": kind,
                "total": total, "profit": profit_total, "cost": total_cost,
                "lines": len(prepared), "jdate": jdate, "new_products": new_products}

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
                       note: str = "") -> Dict[str, Any]:
        """ثبت یک «هزینه» (پول خارج‌شده) یا «خدمت» (درآمد بدون فروش کالا)."""
        data = self._validate_cash(kind, title, amount)
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)
        with self._tx():
            number = (to_latin_digits(invoice_no.strip())
                      or self._allocate_invoice_no(data["kind"], jy))
            cur = self._x(
                "INSERT INTO cash_entries(kind, title, category, amount, party, invoice_no, note, "
                "gdate, jdate, jyear, jmonth) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (data["kind"], data["title"], category.strip(), data["amount"], party.strip(),
                 number, note.strip(), gdate, jdate, jy, jm))
            entry_id = int(cur.lastrowid)
        return {"id": entry_id, "kind": data["kind"], "invoice_no": number,
                "kind_label": CASH_KINDS[data["kind"]], "title": data["title"],
                "amount": data["amount"], "jdate": jdate,
                "month": self.month_totals(jy, jm)}

    def update_cash_entry(self, entry_id: int, kind: str, title: str, amount: int,
                          jy: int, jm: int, jd: int, category: str = "", party: str = "",
                          invoice_no: str = "", note: str = "") -> Dict[str, Any]:
        """ویرایش یک ثبت خدمات/هزینه (تاریخ و ماه هم قابل تغییر است)."""
        existing = self.cash_entry(entry_id)
        if not existing:
            raise StoreError("ثبت مورد نظر پیدا نشد.")
        data = self._validate_cash(kind, title, amount)
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)
        # شمارهٔ سند خودکار است؛ اگر ثبت قبلی شماره داشته باشد همان می‌ماند
        number = (invoice_no or existing["invoice_no"] or "").strip()
        if not number:
            number = self.peek_invoice_no(data["kind"], jy)
        self.db.execute(
            "UPDATE cash_entries SET kind=?, title=?, category=?, amount=?, party=?, "
            "invoice_no=?, note=?, gdate=?, jdate=?, jyear=?, jmonth=? WHERE id=?",
            (data["kind"], data["title"], category.strip(), data["amount"], party.strip(),
             number, note.strip(), gdate, jdate, jy, jm, int(entry_id)))
        return {"id": int(entry_id), "kind": data["kind"], "invoice_no": number,
                "kind_label": CASH_KINDS[data["kind"]], "title": data["title"],
                "amount": data["amount"], "jdate": jdate,
                "month": self.month_totals(jy, jm)}

    @staticmethod
    def _validate_cash(kind: str, title: str, amount) -> Dict[str, Any]:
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
        return {"kind": kind, "title": clean_title, "amount": value}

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
        return [dict(r) for r in self.db.query(sql, tuple(params))]

    def delete_invoice(self, invoice_id: int) -> Dict[str, Any]:
        """حذف فاکتور و برگرداندن همهٔ اثرهایش روی انبار (و سود)."""
        inv = self.invoice(invoice_id)
        if not inv:
            raise StoreError("فاکتور پیدا نشد.")
        with self._tx():
            affected = [int(r["product_id"]) for r in self._x(
                "SELECT DISTINCT product_id FROM movements WHERE invoice_id=?",
                (int(invoice_id),)).fetchall()]
            self._x("DELETE FROM movements WHERE invoice_id=?", (int(invoice_id),))
            self._x("DELETE FROM invoice_lines WHERE invoice_id=?", (int(invoice_id),))
            self._x("DELETE FROM invoices WHERE id=?", (int(invoice_id),))
            for pid in affected:
                self._recalc_with(pid)
        return {"kind": inv["kind"], "jdate": inv["jdate"], "total": inv["total"],
                "invoice_no": inv["invoice_no"], "products": len(affected)}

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
        d["net_profit"] = (int(d.get("profit") or 0) + int(d["service_total"])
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
        # سود خالص ماه = سود فروش کالا + درآمد خدمات − هزینه‌ها
        d["net_profit"] = (int(d.get("profit") or 0) + int(d["service_total"])
                          - int(d["expense_total"]))
        d["jy"], d["jm"] = jy, jm
        d["label"] = jalali.ym_label(jy, jm)
        return d

    def month_products(self, jy: int, jm: int) -> List[Dict[str, Any]]:
        rows = self.db.query(
            "SELECT p.id AS product_id, p.name AS name,"
            " SUM(l.qty) AS qty, SUM(l.total) AS sell_total,"
            " SUM(l.unit_cost * l.qty) AS cost, SUM(l.profit) AS profit"
            " FROM invoice_lines l JOIN invoices i ON i.id=l.invoice_id"
            " JOIN products p ON p.id=l.product_id"
            " WHERE i.kind='sell' AND i.jyear=? AND i.jmonth=?"
            " GROUP BY p.id, p.name ORDER BY profit DESC", (jy, jm))
        return [dict(r) for r in rows]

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
                 "expense_total": 0, "expense_count": 0}
        for r in self.db.query(sql, tuple(params)):
            key = (int(r["jyear"]), int(r["jmonth"]))
            row = dict(r)
            row.pop("jyear", None)
            row.pop("jmonth", None)
            months[key] = row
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
            d["net_profit"] = (int(d["profit"]) + int(d["service_total"])
                              - int(d["expense_total"]))
            d["label"] = jalali.ym_label(key[0], key[1])
            out.append(d)
        return out

    def years(self) -> List[int]:
        rows = self.db.query("SELECT DISTINCT jyear FROM invoices"
                             " UNION SELECT DISTINCT jyear FROM cash_entries"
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

    def restore_from(self, path: str | Path) -> None:
        self.db.restore_from(path)

    def db_path(self) -> Path:
        return self.db.path
