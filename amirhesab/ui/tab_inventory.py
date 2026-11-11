"""انبار: فهرست کالاها با قیمت خرید، موجودی و ارزش؛ مرتب‌سازی و کاردکس."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, ttk
from typing import Any, Dict, Optional

from ..core.services import DuplicateProduct, StoreError
from ..core import printing
from .theme import COLORS, fonts
from .widgets import (Card, Dialog, MoneyEntry, QtyEntry, SortableTree, confirm, error,
                      info, make_scroll_tree, warn)

SORT_OPTIONS = [
    ("نام کالا", "name"),
    ("موجودی", "stock"),
    ("میانگین قیمت خرید", "avg_cost"),
    ("آخرین قیمت خرید", "last_buy"),
    ("ارزش موجودی", "value"),
    ("سود بالقوه (آخرین فروش − خرید)", "profit_potential"),
]

UNITS = ["عدد", "بسته", "جفت", "متر", "قطعه", "کارتن"]


class InventoryTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._search_timer = None
        self._only_in_stock = tk.BooleanVar(value=False)
        self._show_archived = tk.BooleanVar(value=False)

        self._build_toolbar()
        self._build_footer()      # اول چیده می‌شود تا جایش محفوظ بماند
        self._build_table()
        self.refresh()

    # ------------------------------------------------------------------ ساخت
    def _build_toolbar(self):
        card = Card(self, "فهرست موجودی انبار")
        card.pack(fill="x")
        body = card.body

        row1 = ttk.Frame(body, style="Card.TFrame")
        row1.pack(fill="x")
        ttk.Label(row1, text="🔍 جست‌وجو:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.search_entry = tk.Entry(row1, width=34, justify="right", font=fonts()["base"],
                                     bd=1, relief="solid", highlightthickness=0, bg="white")
        self.search_entry.pack(side="right", padx=(0, 12), ipady=3)
        self.search_entry.bind("<KeyRelease>", self._search_changed)
        self.search_entry.bind("<Escape>", lambda e: self._clear_search())
        ttk.Label(row1, text="(مثال: کلگی   یا   25 وات)", style="CardMuted.TLabel"
                  ).pack(side="right", padx=(0, 16))

        ttk.Label(row1, text="مرتب‌سازی:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.sort_var = tk.StringVar(value=SORT_OPTIONS[0][0])
        combo = ttk.Combobox(row1, values=[name for name, _ in SORT_OPTIONS],
                             textvariable=self.sort_var, state="readonly", width=28,
                             justify="right")
        combo.pack(side="right", padx=(0, 12))
        combo.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        ttk.Checkbutton(row1, text="فقط موجود", variable=self._only_in_stock,
                        command=self.refresh).pack(side="right", padx=(0, 8))
        ttk.Checkbutton(row1, text="نمایش آرشیو", variable=self._show_archived,
                        command=self.refresh).pack(side="right", padx=(0, 12))

        row2 = ttk.Frame(body, style="Card.TFrame")
        row2.pack(fill="x", pady=(10, 0))
        ttk.Button(row2, text="➕ کالای جدید", style="Primary.TButton",
                   command=self.new_product).pack(side="right")
        ttk.Button(row2, text="✏️ ویرایش", command=self.edit_product).pack(side="right", padx=6)
        ttk.Button(row2, text="🔢 اصلاح موجودی", command=self.adjust_stock).pack(side="right")
        ttk.Button(row2, text="📄 کاردکس کالا", command=self.show_kardex).pack(side="right", padx=6)
        ttk.Button(row2, text="🗄 آرشیو/بازگرداندن", command=self.toggle_archive).pack(side="right")
        ttk.Button(row2, text="🗑 حذف کالا", style="Danger.TButton",
                   command=self.delete_product).pack(side="right", padx=6)
        ttk.Button(row2, text="🖶 چاپ فهرست", command=self.print_inventory).pack(side="left", padx=6)
        ttk.Button(row2, text="⬇️ خروجی CSV", command=self.export_csv).pack(side="left")

    def _build_table(self):
        card = Card(self, "")
        card.pack(fill="both", expand=True, pady=(10, 0))
        columns = [
            {"key": "name", "title": "کالا", "width": 240, "anchor": "e"},
            {"key": "brand", "title": "برند / شرکت", "width": 120, "anchor": "e"},
            {"key": "category", "title": "دسته", "width": 90, "anchor": "e"},
            {"key": "stock", "title": "موجودی", "width": 80, "anchor": "center",
             "sort": "stock_raw", "numeric": True},
            {"key": "avg", "title": "میانگین قیمت خرید", "width": 120, "anchor": "center",
             "sort": "avg_raw", "numeric": True},
            {"key": "sell", "title": "قیمت فروش", "width": 120, "anchor": "center",
             "sort": "sell_raw", "numeric": True},
            {"key": "last_buy", "title": "آخرین قیمت خرید", "width": 120, "anchor": "center",
             "sort": "last_buy_raw", "numeric": True},
            {"key": "last_sale", "title": "آخرین قیمت فروش", "width": 120, "anchor": "center",
             "sort": "last_sale_raw", "numeric": True},
            {"key": "value", "title": "ارزش موجودی", "width": 130, "anchor": "center",
             "sort": "value_raw", "numeric": True},
            {"key": "unit", "title": "واحد", "width": 60, "anchor": "center"},
        ]
        self.tree = SortableTree(card.body, columns, height=12, on_double=self._double)
        self.tree.pack(fill="both", expand=True)
        self.tree.tree.tag_configure("zero", foreground=COLORS["bad"])
        self.tree.tree.tag_configure("low", foreground=COLORS["warn"])
        self.tree.tree.tag_configure("archived", foreground=COLORS["muted"])

    def _build_footer(self):
        footer = ttk.Frame(self, style="TFrame")
        footer.pack(side="bottom", fill="x", pady=(8, 0))
        self.summary = ttk.Label(footer, text="", style="Muted.TLabel")
        self.summary.pack(side="right")

    # ------------------------------------------------------------------ کمکی
    def _selected_product(self) -> Optional[Dict[str, Any]]:
        row = self.tree.selected()
        if not row:
            warn(self, "کالا انتخاب نشده", "اول یک کالا را از فهرست انتخاب کنید.")
            return None
        return self.store.product(int(row["__iid"]))

    def _double(self, row):
        product = self.store.product(int(row["__iid"]))
        if product:
            self._kardex_window(product)

    def _search_changed(self, _event=None):
        if self._search_timer:
            try:
                self.after_cancel(self._search_timer)
            except Exception:
                pass
        self._search_timer = self.after(200, self.refresh)

    def _clear_search(self):
        self.search_entry.delete(0, "end")
        self.refresh()

    # ------------------------------------------------------------------ رخدادها
    def new_product(self):
        dialog = ProductFormDialog(self, self.store, self.fmt, product=None)
        if dialog.show():
            self.app.refresh_all()

    def edit_product(self):
        product = self._selected_product()
        if not product:
            return
        dialog = ProductFormDialog(self, self.store, self.fmt, product=product)
        if dialog.show():
            self.app.refresh_all()

    def adjust_stock(self):
        product = self._selected_product()
        if not product:
            return
        dialog = AdjustDialog(self, self.store, self.fmt, product)
        if dialog.show():
            self.app.refresh_all()

    def show_kardex(self):
        product = self._selected_product()
        if not product:
            return
        self._kardex_window(product)

    def _kardex_window(self, product: Dict[str, Any]):
        product = self.store.product(int(product["id"])) or product
        dlg = Dialog(self, f"کاردکس: {product['name']}")
        dlg.geometry("900x560")
        dlg.resizable(True, True)
        dlg.minsize(700, 400)

        summary = ttk.Label(
            dlg.body,
            text=(f"موجودی فعلی: {self.fmt.qty(product['stock'])} {product['unit']}   •   "
                  f"میانگین قیمت خرید: {self.fmt.money_t(product['avg_cost'])}   •   "
                  f"ارزش: {self.fmt.money_t(int(product['stock']) * int(product['avg_cost']))}"
                  + (f"   •   قیمت فروش: {self.fmt.money_t(product.get('sell_price') or 0)}" if product.get('sell_price') else "")),
            style="Card.TLabel")
        summary.pack(anchor="e", pady=(0, 8))

        frame, tree = make_scroll_tree(dlg.body, [
            {"key": "date", "title": "تاریخ", "width": 110, "anchor": "e"},
            {"key": "kind", "title": "نوع", "width": 90, "anchor": "center"},
            {"key": "party", "title": "طرف حساب / توضیح", "width": 240, "anchor": "e"},
            {"key": "qty", "title": "تعداد", "width": 80, "anchor": "center"},
            {"key": "price", "title": "قیمت واحد", "width": 130, "anchor": "center"},
            {"key": "balance", "title": "مانده", "width": 80, "anchor": "center"},
        ], height=10)
        frame.pack(fill="both", expand=True)
        kinds = {"buy": "خرید", "sell": "فروش", "adjust": "اصلاح"}
        history = self.store.product_history(int(product["id"]))
        if not history:
            tree.insert("", "end", values=("—", "—", "هنوز گردشی ثبت نشده", "", "", ""))
        for row in reversed(history):
            tree.insert("", "end", values=(
                self.fmt.date(row["jdate"]),
                kinds.get(row["kind"], row["kind"]),
                row["party"] or row["note"] or "—",
                self.fmt.qty(row["qty"]),
                self.fmt.money(row["unit_price"]),
                self.fmt.qty(row["balance"]),
            ))

        dlg.add_buttons(ok_text="ثبت فروش این کالا", cancel_text="بستن",
                        on_ok=lambda: self._sell_from_kardex(dlg, product))
        dlg.show()

    def _sell_from_kardex(self, dlg, product):
        dlg.destroy()
        self.app.sell_product(product)

    def toggle_archive(self):
        product = self._selected_product()
        if not product:
            return
        archived = not bool(product["archived"])
        action = "آرشیو" if archived else "بازگرداندن به فهرست"
        if confirm(self, "تأیید", f"کالای «{product['name']}» {action} شود؟"):
            self.store.set_archived(int(product["id"]), archived)
            self.app.refresh_all()

    def delete_product(self):
        """حذف کامل کالا از انبار (اگر هیچ سابقه‌ای نداشته باشد)."""
        product = self._selected_product()
        if not product:
            return
        history = self.store.product_history_count(int(product["id"]))
        if history:
            warn(self, "این کالا حذف نمی‌شود",
                 f"کالای «{product['name']}» در {self.fmt.qty(history)} گردش انبار "
                 "(فاکتور یا اصلاح موجودی) آمده است؛ حذفش سابقهٔ فروش و سود را خراب "
                 "می‌کند.\n\n"
                 "• اگر اشتباه ثبت شده، اول فاکتورش را از «تاریخچهٔ فاکتورها» حذف یا "
                 "ویرایش کن.\n"
                 "• اگر دیگر این جنس را کار نمی‌کنی، «🗄 آرشیو» را بزن تا از فهرست کنار "
                 "برود ولی سابقه‌اش بماند.")
            return
        if not confirm(self, "حذف کالا",
                       f"کالای «{product['name']}» برای همیشه از فهرست انبار حذف شود؟\n\n"
                       "این کالا هیچ فاکتور یا گردشی ندارد، پس سود و موجودی جایی تغییر "
                       "نمی‌کند.", ok_text="بله، حذف کن", danger=True):
            return
        try:
            result = self.store.delete_product(int(product["id"]))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.app.refresh_all()
        info(self, "حذف شد", f"کالای «{result['name']}» از انبار حذف شد.")

    def export_csv(self):
        path = filedialog.asksaveasfilename(
            parent=self, title="ذخیرهٔ خروجی فهرست انبار", defaultextension=".csv",
            initialfile="فهرست-انبار.csv",
            filetypes=[("CSV (اکسل)", "*.csv"), ("همهٔ فایل‌ها", "*.*")])
        if not path:
            return
        try:
            self.store.export_inventory_csv(path)
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    def print_inventory(self):
        # انتخاب سایز کاغذ
        paper = "A4"
        try:
            from tkinter import simpledialog
            choice = simpledialog.askstring(
                "سایز کاغذ", "سایز کاغذ را انتخاب کنید: A4 یا A5", parent=self,
                initialvalue="A4")
            if choice:
                paper = choice.strip().upper()
                if paper not in ("A4", "A5"):
                    paper = "A4"
        except Exception:
            pass
        try:
            sort_key = dict(SORT_OPTIONS).get(self.sort_var.get(), "name")
            rows_data = self.store.inventory_rows(
                query=self.search_entry.get().strip(),
                sort=sort_key,
                include_archived=self._show_archived.get(),
                only_in_stock=self._only_in_stock.get())
            products = []
            for p in rows_data:
                products.append({
                    "name": p["name"],
                    "brand": p["brand"],
                    "stock": p["stock"],
                    "avg_cost": p["avg_cost"],
                })
            printing.print_inventory(products, self.fmt, paper=paper,
                                     store=getattr(self, "store", None))
        except Exception as exc:
            error(self, "چاپ ممکن نشد", str(exc))

    # ------------------------------------------------------------------ بروزرسانی
    def refresh(self):
        self.store.products(refresh=True)
        sort_key = dict(SORT_OPTIONS).get(self.sort_var.get(), "name")
        rows_data = self.store.inventory_rows(
            query=self.search_entry.get().strip(),
            sort=sort_key,
            include_archived=self._show_archived.get(),
            only_in_stock=self._only_in_stock.get())
        low = self.store.low_stock()

        rows = []
        total_value = 0
        total_qty = 0
        for product in rows_data:
            stock = int(product["stock"])
            value = int(product["value"])
            total_value += value if stock > 0 else 0
            total_qty += stock
            tags = []
            if product["archived"]:
                tags.append("archived")
            elif stock <= 0:
                tags.append("zero")
            elif stock <= low:
                tags.append("low")
            rows.append({
                "__iid": str(product["id"]),
                "name": product["name"],
                "brand": product["brand"] or "—",
                "category": product["category"] or "—",
                "stock": self.fmt.qty(stock),
                "avg": self.fmt.money(product["avg_cost"]),
                "sell": self.fmt.money(product.get("sell_price") or 0),
                "last_buy": self.fmt.money(product["last_buy_price"]),
                "last_sale": self.fmt.money(product["last_sale_price"]),
                "value": self.fmt.money(value),
                "unit": product["unit"],
                "stock_raw": stock, "avg_raw": product["avg_cost"],
                "sell_raw": int(product.get("sell_price") or 0),
                "last_buy_raw": product["last_buy_price"],
                "last_sale_raw": product["last_sale_price"], "value_raw": value,
                "__tags": tuple(tags),
            })
        self.tree.set_rows(rows)
        self.summary.configure(
            text=(f"تعداد کالا: {self.fmt.qty(len(rows))}   •   "
                  f"مجموع موجودی: {self.fmt.qty(total_qty)}   •   "
                  f"ارزش کل انبار (به قیمت خرید): {self.fmt.money_t(total_value)}"))

    def refresh_after_sale(self):
        self.refresh()


# ------------------------------------------------------------------ دیالوگ‌ها

class ProductFormDialog(Dialog):
    """ساخت یا ویرایش کالا (با امکان ثبت موجودی اولیه)."""

    def __init__(self, parent, store, fmt, product=None):
        is_new = product is None
        super().__init__(parent, "کالای جدید" if is_new else f"ویرایش: {product['name']}",
                         width=520)
        self.store = store
        self.fmt = fmt
        self.product = product
        self.is_new = is_new
        self.result = None
        self.stock_entry = None
        self.cost_entry = None

        body = self.body
        self.name_entry = self._row(body, "نام کالا *", 30,
                                    "" if is_new else product["name"])
        self.brand_entry = self._row(body, "شرکت / برند", 24,
                                    "" if is_new else product["brand"])
        self.category_entry = self._row(body, "دسته / نوع", 20,
                                       "" if is_new else product["category"])
        ttk.Label(body, text="واحد شمارش", style="Field.TLabel").pack(anchor="e", pady=(8, 0))
        self.unit_var = tk.StringVar(value=(product["unit"] if product else "عدد"))
        ttk.Combobox(body, values=UNITS, textvariable=self.unit_var, justify="right",
                     state="readonly").pack(anchor="e", fill="x")
        # قیمت فروش پیشفروش
        sell_row = ttk.Frame(body, style="Card.TFrame")
        sell_row.pack(fill="x", pady=(8, 0))
        ttk.Label(sell_row, text="قیمت فروش پیشفروش (تومان):", style="Field.TLabel").pack(side="right")
        self.sell_price_entry = MoneyEntry(sell_row, value=int(product.get("sell_price") or 0) if product else 0, width=14)
        self.sell_price_entry.pack(side="right", padx=(6, 0), ipady=3)
        self.note_entry = self._row(body, "توضیح (اختیاری)", 30,
                                    "" if is_new else product["note"])

        if is_new:
            ttk.Label(body, text="— موجودی اولیه (اختیاری) —", style="CardMuted.TLabel"
                      ).pack(anchor="e", pady=(12, 4))
            stock_row = ttk.Frame(body, style="Card.TFrame")
            stock_row.pack(fill="x")
            ttk.Label(stock_row, text="تعداد موجود:", style="Field.TLabel").pack(side="right")
            self.stock_entry = QtyEntry(stock_row, value=0, width=8)
            self.stock_entry.pack(side="right", padx=(6, 16), ipady=3)
            ttk.Label(stock_row, text="قیمت خرید واحد:", style="Field.TLabel").pack(side="right")
            self.cost_entry = MoneyEntry(stock_row, value=0, width=14)
            self.cost_entry.pack(side="right", padx=(6, 0), ipady=3)

        self.add_buttons(ok_text="ثبت کالا" if is_new else "ذخیرهٔ تغییرات",
                         on_ok=self._save)
        self.after(60, lambda: self.name_entry.focus_set())

    def _row(self, parent, label: str, width: int, value: str) -> tk.Entry:
        ttk.Label(parent, text=label, style="Field.TLabel").pack(anchor="e", pady=(6, 0))
        entry = tk.Entry(parent, width=width, justify="right", font=fonts()["base"],
                         bd=1, relief="solid", highlightthickness=0, bg="white")
        entry.pack(anchor="e", fill="x", ipady=4)
        if value:
            entry.insert(0, value)
        return entry

    def _save(self):
        name = self.name_entry.get().strip()
        if not name:
            warn(self, "نام کالا خالی است", "نام کالا را بنویسید.")
            self.name_entry.focus_set()
            return
        try:
            sell_price = self.sell_price_entry.get_value(0) or 0 if hasattr(self, 'sell_price_entry') else 0
            pid = self.store.save_product(
                name, brand=self.brand_entry.get().strip(),
                category=self.category_entry.get().strip(),
                unit=self.unit_var.get(), note=self.note_entry.get().strip(),
                pid=int(self.product["id"]) if self.product else None,
                sell_price=sell_price)
        except DuplicateProduct as exc:
            error(self, "نام تکراری", str(exc))
            return
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        if self.is_new and self.stock_entry is not None:
            qty = self.stock_entry.get_value(0) or 0
            if qty:
                self.store.add_adjustment(pid, new_qty=qty,
                                          unit_cost=self.cost_entry.get_value(0) or 0,
                                          note="موجودی اولیه")
        self.result = pid
        self.destroy()


class AdjustDialog(Dialog):
    """اصلاح موجودی: ثبت موجودی واقعی شمارش‌شده."""

    def __init__(self, parent, store, fmt, product):
        super().__init__(parent, f"اصلاح موجودی: {product['name']}", width=520)
        self.store = store
        self.fmt = fmt
        self.product = product
        self.result = None

        ttk.Label(self.body,
                  text=(f"موجودی ثبت‌شدهٔ فعلی: {self.fmt.qty(product['stock'])} "
                        f"{product['unit']}\nمیانگین قیمت خرید: "
                        f"{self.fmt.money_t(product['avg_cost'])}"),
                  style="CardMuted.TLabel", justify="right").pack(anchor="e", pady=(0, 8))

        row = ttk.Frame(self.body, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="موجودی واقعی (شمارش‌شده):", style="Field.TLabel").pack(side="right")
        self.qty_entry = QtyEntry(row, value=int(product["stock"]), width=10)
        self.qty_entry.pack(side="right", padx=(6, 16), ipady=3)
        ttk.Label(row, text="قیمت خرید واحد:", style="Field.TLabel").pack(side="right")
        self.cost_entry = MoneyEntry(row, value=int(product["avg_cost"]), width=14)
        self.cost_entry.pack(side="right", padx=(6, 0), ipady=3)

        ttk.Label(self.body, text="توضیح (مثلاً: شمارش انبار یا موجودی اولیه)",
                  style="Field.TLabel").pack(anchor="e", pady=(10, 0))
        self.note_entry = tk.Entry(self.body, justify="right", font=fonts()["base"],
                                   bd=1, relief="solid", highlightthickness=0, bg="white")
        self.note_entry.pack(anchor="e", fill="x", ipady=4)

        self.add_buttons(ok_text="ثبت اصلاح", on_ok=self._save)

    def _save(self):
        new_qty = self.qty_entry.get_value(0)
        if new_qty is None:
            warn(self, "عدد نامعتبر", "موجودی واقعی را وارد کنید.")
            return
        cost = self.cost_entry.get_value(0) or 0
        note = self.note_entry.get().strip() or "اصلاح موجودی"
        try:
            self.store.add_adjustment(int(self.product["id"]), new_qty=int(new_qty),
                                      unit_cost=cost, note=note)
        except StoreError as exc:
            error(self, "اصلاح نشد", str(exc))
            return
        self.result = True
        self.destroy()
