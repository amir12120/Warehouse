"""منطق اصلی برنامه (بدون هیچ وابستگی به رابط کاربری).

همهٔ محاسبه‌های انبار و سود اینجا انجام می‌شود تا هم رابط کاربری ساده بماند و هم
بتوان با تست‌های خودکار درستی‌شان را ثابت کرد.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

from . import jalali
from .db import Database
from .ptext import clean_display_name, normalize, normalize_name_key
from .search import find_by_norm, has_exact, search_products

SETTING_DEFAULTS = {
    "shop_name": "فروشگاه موبایل امیر",
    "fa_digits": "1",          # نمایش اعداد فارسی
    "low_stock": "2",          # آستانهٔ هشدار کم‌موجودی
}


CASH_KINDS = {"expense": "هزینه", "service": "خدمت"}

# دسته‌های پیشنهادی؛ کاربر هر عنوان دیگری هم می‌تواند بنویسد
EXPENSE_CATEGORIES = ("اجاره", "آب و برق و گاز", "تلفن و اینترنت", "حقوق و دستمزد",
                      "حمل و نقل", "لوازم مصرفی", "تعمیرات مغازه", "تبلیغات و بنر",
                      "مالیات و عوارض", "کارمزد بانکی", "سایر")
SERVICE_CATEGORIES = ("تعمیرات و تعویض قطعه", "نصب و راه‌اندازی", "فلش و نرم‌افزار",
                      "مشاوره و راهنمایی", "کمیسیون و کارمزد", "آموزش", "سایر")


def categories_for(kind: str) -> tuple:
    return EXPENSE_CATEGORIES if kind == "expense" else SERVICE_CATEGORIES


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

    def shop_name(self) -> str:
        return self.setting("shop_name") or ""

    def use_fa_digits(self) -> bool:
        return self.setting("fa_digits", "1") == "1"

    def low_stock(self) -> int:
        try:
            return int(self.setting("low_stock", "2") or 2)
        except ValueError:
            return 2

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
                     unit: str = "عدد", note: str = "", pid: Optional[int] = None) -> int:
        display = clean_display_name(name)
        if not display:
            raise StoreError("نام کالا نمی‌تواند خالی باشد.")
        key = normalize_name_key(display)
        clash = self.db.one("SELECT id, name FROM products WHERE norm=? AND id IS NOT ?",
                            (key, pid))
        if clash:
            raise DuplicateProduct(f"کالای دیگری با همین نام ثبت شده است: «{clash['name']}»")
        if pid:
            self.db.execute(
                "UPDATE products SET name=?, norm=?, brand=?, category=?, unit=?, note=? WHERE id=?",
                (display, key, brand.strip(), category.strip(), unit.strip() or "عدد",
                 note.strip(), pid))
        else:
            cur = self.db.execute(
                "INSERT INTO products(name, norm, brand, category, unit, note) "
                "VALUES(?, ?, ?, ?, ?, ?)",
                (display, key, brand.strip(), category.strip(), unit.strip() or "عدد",
                 note.strip()))
            pid = int(cur.lastrowid)
        self._invalidate()
        return int(pid)

    def set_archived(self, pid: int, archived: bool) -> None:
        self.db.execute("UPDATE products SET archived=? WHERE id=?",
                        (1 if archived else 0, pid))
        self._invalidate()

    def resolve_product_id(self, name: str, brand: str = "", category: str = "",
                           unit: str = "عدد") -> tuple[int, bool]:
        """کالای موجود با این نام را پیدا کن، وگرنه بساز. → (شناسه، تازه‌ساخته‌شده؟)"""
        found = self.find_product(name)
        if found:
            return int(found["id"]), False
        if not clean_display_name(name):
            raise StoreError("نام کالا نمی‌تواند خالی باشد.")
        return self.save_product(name, brand=brand, category=category, unit=unit), True

    # -------------------------------------------------- فاکتور خرید (ورود کالا)
    def add_purchase(self, items: Sequence[Dict[str, Any]], jy: int, jm: int, jd: int,
                     party: str = "", invoice_no: str = "", note: str = "") -> Dict[str, Any]:
        """ثبت فاکتور خرید: موجودی زیاد می‌شود و میانگین قیمت خرید به‌روز می‌شود."""
        if not items:
            raise StoreError("فاکتور هیچ سطری ندارد.")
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
            if not pid:
                pid, created = self.resolve_product_id(
                    item.get("name") or "", item.get("brand") or "",
                    item.get("category") or "")
                if created:
                    new_products.append(clean_display_name(item.get("name") or ""))
            prepared.append({"product_id": int(pid), "qty": qty, "unit_price": price})
            total += qty * price

        cur = self.db.execute(
            "INSERT INTO invoices(kind, gdate, jdate, jyear, jmonth, party, invoice_no, note, total) "
            "VALUES('buy', ?, ?, ?, ?, ?, ?, ?, ?)",
            (gdate, jdate, jy, jm, party.strip(), invoice_no.strip(), note.strip(), total))
        invoice_id = int(cur.lastrowid)

        for row in prepared:
            line_total = row["qty"] * row["unit_price"]
            self.db.execute(
                "INSERT INTO invoice_lines(invoice_id, product_id, qty, unit_price, unit_cost, total, profit) "
                "VALUES(?, ?, ?, ?, 0, ?, 0)",
                (invoice_id, row["product_id"], row["qty"], row["unit_price"], line_total))
            self.db.execute(
                "INSERT INTO movements(product_id, kind, qty_delta, unit_price, unit_cost, "
                "gdate, jdate, jyear, jmonth, invoice_id, note) "
                "VALUES(?, 'buy', ?, ?, 0, ?, ?, ?, ?, ?, ?)",
                (row["product_id"], row["qty"], row["unit_price"], gdate, jdate, jy, jm,
                 invoice_id, party.strip()))
            prod = self.product(row["product_id"])
            stock = int(prod["stock"]); avg = int(prod["avg_cost"])
            new_stock = stock + row["qty"]
            if new_stock > 0:
                new_avg = int(round((stock * avg + row["qty"] * row["unit_price"]) / new_stock))
            else:
                new_avg = row["unit_price"]
            self.db.execute(
                "UPDATE products SET stock=?, avg_cost=?, last_buy_price=? WHERE id=?",
                (new_stock, new_avg, row["unit_price"], row["product_id"]))
            self._invalidate()
        return {"invoice_id": invoice_id, "total": total, "lines": len(prepared),
                "new_products": new_products, "jdate": jdate}

    # -------------------------------------------------- فاکتور فروش
    def add_sale(self, items: Sequence[Dict[str, Any]], jy: int, jm: int, jd: int,
                 party: str = "", invoice_no: str = "", note: str = "",
                 allow_negative: bool = False) -> Dict[str, Any]:
        """ثبت فروش: موجودی کم می‌شود، سود با قیمت خرید همان لحظه قفل می‌شود."""
        if not items:
            raise StoreError("فاکتور هیچ سطری ندارد.")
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
            if int(prod["stock"]) < qty:
                problems.append({"name": prod["name"], "qty": qty, "stock": int(prod["stock"])})
        if problems and not allow_negative:
            raise InsufficientStock(problems)

        total = 0
        total_cost = 0
        profit_total = 0
        # عکس‌برداری از قیمت خرید قبل از هر تغییر
        for row in prepared:
            prod = self.product(row["product_id"])
            unit_cost = int(prod["avg_cost"] or prod["last_buy_price"] or 0)
            row["unit_cost"] = unit_cost
            row["total"] = row["qty"] * row["unit_price"]
            row["profit"] = (row["unit_price"] - unit_cost) * row["qty"]
            total += row["total"]
            total_cost += unit_cost * row["qty"]
            profit_total += row["profit"]

        cur = self.db.execute(
            "INSERT INTO invoices(kind, gdate, jdate, jyear, jmonth, party, invoice_no, note, "
            "total, total_cost, profit) VALUES('sell', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (gdate, jdate, jy, jm, party.strip(), invoice_no.strip(), note.strip(),
             total, total_cost, profit_total))
        invoice_id = int(cur.lastrowid)

        for row in prepared:
            self.db.execute(
                "INSERT INTO invoice_lines(invoice_id, product_id, qty, unit_price, unit_cost, total, profit) "
                "VALUES(?, ?, ?, ?, ?, ?, ?)",
                (invoice_id, row["product_id"], row["qty"], row["unit_price"],
                 row["unit_cost"], row["total"], row["profit"]))
            self.db.execute(
                "INSERT INTO movements(product_id, kind, qty_delta, unit_price, unit_cost, "
                "gdate, jdate, jyear, jmonth, invoice_id, note) "
                "VALUES(?, 'sell', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (row["product_id"], -row["qty"], row["unit_price"], row["unit_cost"],
                 gdate, jdate, jy, jm, invoice_id, party.strip()))
            self.db.execute(
                "UPDATE products SET stock = stock + ?, last_sale_price=? WHERE id=?",
                (-row["qty"], row["unit_price"], row["product_id"]))
            self._invalidate()
        return {"invoice_id": invoice_id, "total": total, "profit": profit_total,
                "cost": total_cost, "lines": len(prepared), "jdate": jdate,
                "negative": bool(problems)}

    # -------------------------------------------------- اصلاح موجودی
    def add_adjustment(self, product_id: int, new_qty: Optional[int] = None,
                       delta: Optional[int] = None, unit_cost: Optional[int] = None,
                       note: str = "", jy: Optional[int] = None, jm: Optional[int] = None,
                       jd: Optional[int] = None) -> Dict[str, Any]:
        """اصلاح موجودی (شمارش انبار) یا ورود موجودی اولیه."""
        prod = self.product(int(product_id))
        if not prod:
            raise StoreError("کالا پیدا نشد.")
        if new_qty is None and delta is None:
            raise StoreError("مقدار جدید یا اختلاف موجودی لازم است.")
        if delta is None:
            delta = int(new_qty) - int(prod["stock"])
        delta = int(delta)
        if delta == 0:
            return {"changed": False, "product": prod["name"], "delta": 0}
        if jy is None or jm is None or jd is None:
            jy, jm, jd = jalali.today()
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)
        cur = self.db.execute(
            "INSERT INTO adjust(product_id, qty_delta, unit_cost, gdate, jdate, jyear, jmonth, note) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
            (int(product_id), delta, int(unit_cost or 0), gdate, jdate, jy, jm, note.strip()))
        adjust_id = int(cur.lastrowid)
        self.db.execute(
            "INSERT INTO movements(product_id, kind, qty_delta, unit_price, unit_cost, "
            "gdate, jdate, jyear, jmonth, adjust_id, note) "
            "VALUES(?, 'adjust', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (int(product_id), delta, int(unit_cost or 0), int(unit_cost or 0),
             gdate, jdate, jy, jm, adjust_id, note.strip()))
        self.recalc_product(int(product_id))
        return {"changed": True, "product": prod["name"], "delta": delta,
                "stock": self.product(int(product_id))["stock"]}

    # -------------------------------------------------- خدمات و هزینه‌ها
    def add_cash_entry(self, kind: str, title: str, amount: int, jy: int, jm: int, jd: int,
                       category: str = "", party: str = "", invoice_no: str = "",
                       note: str = "") -> Dict[str, Any]:
        """ثبت یک «هزینه» (پول خارج‌شده) یا «خدمت» (درآمد بدون فروش کالا)."""
        data = self._validate_cash(kind, title, amount)
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)
        cur = self.db.execute(
            "INSERT INTO cash_entries(kind, title, category, amount, party, invoice_no, note, "
            "gdate, jdate, jyear, jmonth) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (data["kind"], data["title"], category.strip(), data["amount"], party.strip(),
             invoice_no.strip(), note.strip(), gdate, jdate, jy, jm))
        return {"id": int(cur.lastrowid), "kind": data["kind"],
                "kind_label": CASH_KINDS[data["kind"]], "title": data["title"],
                "amount": data["amount"], "jdate": jdate,
                "month": self.month_totals(jy, jm)}

    def update_cash_entry(self, entry_id: int, kind: str, title: str, amount: int,
                          jy: int, jm: int, jd: int, category: str = "", party: str = "",
                          invoice_no: str = "", note: str = "") -> Dict[str, Any]:
        """ویرایش یک ثبت خدمات/هزینه (تاریخ و ماه هم قابل تغییر است)."""
        if not self.cash_entry(entry_id):
            raise StoreError("ثبت مورد نظر پیدا نشد.")
        data = self._validate_cash(kind, title, amount)
        gdate = jalali.gregorian_str_of(jy, jm, jd)
        jdate = jalali.format_j(jy, jm, jd)
        self.db.execute(
            "UPDATE cash_entries SET kind=?, title=?, category=?, amount=?, party=?, "
            "invoice_no=?, note=?, gdate=?, jdate=?, jyear=?, jmonth=? WHERE id=?",
            (data["kind"], data["title"], category.strip(), data["amount"], party.strip(),
             invoice_no.strip(), note.strip(), gdate, jdate, jy, jm, int(entry_id)))
        return {"id": int(entry_id), "kind": data["kind"],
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
        rows = self.db.query(
            "SELECT * FROM movements WHERE product_id=? ORDER BY id", (int(product_id),))
        stock, avg, last_buy, last_sale = self._replay(rows)
        self.db.execute(
            "UPDATE products SET stock=?, avg_cost=?, last_buy_price=?, last_sale_price=? WHERE id=?",
            (stock, avg, last_buy, last_sale, int(product_id)))
        self._invalidate()
        return {"stock": stock, "avg_cost": avg, "last_buy_price": last_buy,
                "last_sale_price": last_sale}

    @staticmethod
    def _replay(rows: Iterable[Any]) -> tuple[int, int, int, int]:
        stock = 0
        avg = 0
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
        return stock, avg, last_buy, last_sale

    def recalc_all(self) -> int:
        """بازسازی موجودی و میانگین قیمت همهٔ کالاها از روی حرکات."""
        by_product: Dict[int, List[Any]] = {}
        for m in self.db.query("SELECT * FROM movements ORDER BY id"):
            by_product.setdefault(int(m["product_id"]), []).append(m)
        for pid, rows in by_product.items():
            stock, avg, last_buy, last_sale = self._replay(rows)
            self.db.execute(
                "UPDATE products SET stock=?, avg_cost=?, last_buy_price=?, last_sale_price=? WHERE id=?",
                (stock, avg, last_buy, last_sale, pid))
        self._invalidate()
        return len(by_product)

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
        affected = [int(r["product_id"]) for r in self.db.query(
            "SELECT DISTINCT product_id FROM movements WHERE invoice_id=?", (int(invoice_id),))]
        self.db.execute("DELETE FROM movements WHERE invoice_id=?", (int(invoice_id),))
        self.db.execute("DELETE FROM invoices WHERE id=?", (int(invoice_id),))
        for pid in affected:
            self.recalc_product(pid)
        return {"kind": inv["kind"], "jdate": inv["jdate"], "total": inv["total"],
                "products": len(affected)}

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
                        "میانگین قیمت خرید", "آخرین قیمت خرید", "آخرین قیمت فروش",
                        "ارزش موجودی", "آرشیو"])
            for p in rows:
                w.writerow([p["name"], p["brand"], p["category"], p["unit"], p["stock"],
                            p["avg_cost"], p["last_buy_price"], p["last_sale_price"],
                            p["value"], "بله" if p["archived"] else "خیر"])
        return path

    def export_sales_csv(self, path: str | Path, jy: Optional[int] = None,
                         jm: Optional[int] = None) -> Path:
        path = Path(path)
        sql = ("SELECT i.jdate, i.party, i.id AS invoice_id, p.name, l.qty, l.unit_price,"
               " l.unit_cost, l.total, l.profit FROM invoice_lines l"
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
                w.writerow([r["jdate"], r["party"], r["invoice_id"], r["name"], r["qty"],
                            r["unit_price"], r["unit_cost"], r["total"], r["profit"]])
        return path

    def backup_to(self, path: str | Path) -> Path:
        return self.db.backup_to(path)

    def restore_from(self, path: str | Path) -> None:
        self.db.restore_from(path)

    def db_path(self) -> Path:
        return self.db.path
