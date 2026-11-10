"""ثبت و ویرایش فاکتور خرید.

جریان کار دقیقاً همان چیزی است که کاربر خواسته:
۱) نام جنس را می‌نویسد («کلگی» یا «25 وات» یا «کلگی 25 وات شرکت ایکس»)
۲) فهرست کالاهای مشابه همان لحظه باز می‌شود تا یکی را انتخاب کند
۳) اگر جنس تازه باشد، به‌صورت خودکار در انبار تعریف می‌شود
۴) موجودی فعلی و موجودی پس از ثبتِ فاکتور، همان‌جا دیده می‌شود
۵) هر سطر را می‌توان پیش از ثبت ویرایش یا حذف کرد (اشتباه وارد کردن اشکالی ندارد)
۶) با «✅ ثبت فاکتور خرید»، تعداد و قیمت به موجودی انبار اضافه می‌شود
۷) فاکتور ثبت‌شده هم از همین صفحه یا از «تاریخچهٔ فاکتورها» قابل ویرایش و حذف است
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional

from ..core import jalali
from ..core.services import StoreError
from .theme import COLORS, fonts
from .widgets import (Card, DateEntry, LineEditDialog, MoneyEntry, ProductPicker, QtyEntry,
                      SortableTree, SplitFooter, confirm, error, info, warn, wrap_with)


class PurchaseTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self.lines: List[Dict[str, Any]] = []
        self.editing_id: Optional[int] = None
        # مقدارهای فاکتور در حال ویرایش تا موجودی پس از ثبت درست نمایش داده شود
        self._edit_base: Dict[int, int] = {}
        self._edit_original_wh: Optional[int] = None

        self._build_header()
        self._build_editor()
        self._build_lines()
        self.refresh()

    # ------------------------------------------------------------------ ساخت
    def _build_header(self):
        card = Card(self, "مشخصات فاکتور خرید")
        card.pack(fill="x")
        # هر سطر در قاب جدا: pack از راست روی card.body عرض سطرهای بعدی را
        # می‌خورد و شماره فاکتور / انبار روی هم می‌افتند.
        row = ttk.Frame(card.body, style="Card.TFrame")
        row.pack(fill="x")

        ttk.Label(row, text="تاریخ:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.date = DateEntry(row, width=13)
        self.date.pack(side="right", padx=(0, 14))

        specs = [("تأمین‌کننده (فروشنده):", "party_entry", 18),
                 ("توضیح:", "note_entry", 22)]
        for label, attr, width in specs:
            ttk.Label(row, text=label, style="Field.TLabel").pack(side="right", padx=(0, 4))
            entry = tk.Entry(row, width=width, justify="right", font=fonts()["base"],
                             bd=1, relief="solid", highlightthickness=0, bg="white")
            entry.pack(side="right", padx=(0, 14), ipady=3)
            setattr(self, attr, entry)

        number_row = ttk.Frame(card.body, style="Card.TFrame")
        number_row.pack(fill="x", pady=(10, 0))
        self.number_label = ttk.Label(number_row, text="", style="Money.TLabel")
        self.number_label.pack(side="right")
        ttk.Label(number_row, text="شمارهٔ فاکتور (خودکار و یکتا):",
                  style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.mode_label = ttk.Label(card.body, text="", style="Warn.TLabel",
                                    justify="right")
        self.mode_label.pack(anchor="e", fill="x", pady=(4, 0))
        wrap_with(self.mode_label, card.body, margin=48)

        # انتخاب انبار مقصد: کالای این فاکتور به کدام انبار می‌رود
        wh_row = ttk.Frame(card.body, style="Card.TFrame")
        wh_row.pack(fill="x", pady=(10, 0))
        ttk.Label(wh_row, text="انبار مقصد:", style="Field.TLabel").pack(
            side="right", padx=(0, 6))
        self.warehouse_var = tk.StringVar()
        self.warehouse_combo = ttk.Combobox(
            wh_row, textvariable=self.warehouse_var, state="readonly",
            justify="right", width=22)
        self.warehouse_combo.pack(side="right", ipady=3)
        # ویرایش فاکتور: انبارِ همان فاکتور انتخاب می‌شود
        self._prefill_warehouse = None
        self._load_warehouses()

        # مبلغ پرداختی همین لحظه؛ باقی‌مانده به بدهی تأمین‌کننده می‌رود.
        pay_row = ttk.Frame(card.body, style="Card.TFrame")
        pay_row.pack(fill="x", pady=(10, 0))
        ttk.Label(pay_row, text="مبلغ پرداختی (تومان):", style="Field.TLabel").pack(
            side="right", padx=(0, 6))
        self.paid_entry = MoneyEntry(pay_row, value=0, width=16)
        self.paid_entry.pack(side="right", padx=(0, 10), ipady=3)
        ttk.Button(pay_row, text="تمام نقدی", command=self._pay_full).pack(
            side="right", padx=(0, 4))
        ttk.Button(pay_row, text="نسیه", command=self._pay_none).pack(
            side="right", padx=(0, 12))
        self.remaining_label = ttk.Label(card.body, text="", style="Money.TLabel",
                                         justify="right")
        self.remaining_label.pack(anchor="e", fill="x", pady=(6, 0))
        wrap_with(self.remaining_label, card.body, margin=48)
        self._paid_touched = False
        self.paid_entry.bind("<KeyRelease>", lambda e: self._paid_changed(), add="+")
        self.paid_entry.bind("<FocusOut>", lambda e: self._paid_changed(), add="+")

    def _build_editor(self):
        card = Card(self, "افزودن کالا به فاکتور")
        card.pack(fill="x", pady=(10, 0))
        body = card.body

        top = ttk.Frame(body, style="Card.TFrame")
        top.pack(fill="x")

        ttk.Label(top, text="کالا:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.picker = ProductPicker(
            top, self.store, self.fmt, allow_new=True, width=40,
            on_pick=self._picked, on_new=self._typed_new, on_change=self._changed,
            on_enter=lambda: self.qty.focus_set())
        self.picker.pack(side="right", fill="x", expand=True, padx=(0, 12))

        ttk.Label(top, text="تعداد:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.qty = QtyEntry(top, value=1, width=6,
                            on_enter=lambda: self.price.focus_set())
        self.qty.pack(side="right", padx=(0, 12), ipady=3)

        prices = ttk.Frame(body, style="Card.TFrame")
        prices.pack(fill="x", pady=(8, 0))
        ttk.Label(prices, text="قیمت خرید واحد:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.price = MoneyEntry(prices, value=0, width=12, on_enter=lambda: self.sell_price.focus_set() if hasattr(self, 'sell_price') else self.add_line)
        self.price.pack(side="right", padx=(0, 8), ipady=3)
        ttk.Label(prices, text="قیمت فروش پیشفروش:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.sell_price = MoneyEntry(prices, value=0, width=12, on_enter=self.add_line)
        self.sell_price.pack(side="right", padx=(0, 8), ipady=3)

        self.add_button = ttk.Button(prices, text="افزودن به فاکتور  (Enter)",
                                     style="Primary.TButton", command=self.add_line)
        self.add_button.pack(side="right")
        ttk.Label(prices, text="(ویرایش هر سطر: روی آن دوبار کلیک کن)",
                  style="CardMuted.TLabel").pack(side="left", padx=(8, 0))

        details = ttk.Frame(body, style="Card.TFrame")
        details.pack(fill="x", pady=(10, 0))
        self.info_label = ttk.Label(details, text="نام کالا را بنویسید؛ فهرست کالاهای مشابه خودکار باز می‌شود.",
                                    style="CardMuted.TLabel")
        self.info_label.pack(side="right", fill="x", expand=True)

        newbox = ttk.Frame(body, style="Card.TFrame")
        newbox.pack(fill="x", pady=(8, 0))
        ttk.Label(newbox, text="(برای کالای جدید) شرکت/برند:",
                  style="CardMuted.TLabel").pack(side="right", padx=(0, 4))
        self.brand_entry = tk.Entry(newbox, width=18, justify="right", font=fonts()["base"],
                                    bd=1, relief="solid", highlightthickness=0, bg="white")
        self.brand_entry.pack(side="right", padx=(0, 14), ipady=3)
        ttk.Label(newbox, text="دسته/نوع:", style="CardMuted.TLabel").pack(side="right", padx=(0, 4))
        self.category_entry = tk.Entry(newbox, width=16, justify="right", font=fonts()["base"],
                                       bd=1, relief="solid", highlightthickness=0, bg="white")
        self.category_entry.pack(side="right", padx=(0, 14), ipady=3)

    def _build_lines(self):
        card = Card(self, "سطرهای فاکتور خرید")
        card.pack(fill="both", expand=True, pady=(10, 0))

        # جمع فاکتور و دکمه‌ها در دو ردیف جدا تا متن روی دکمهٔ ثبت نیفتد.
        footer = SplitFooter(card.body)
        footer.pack(side="bottom", fill="x", pady=(8, 0))
        self.total_label = ttk.Label(footer.meta, text="جمع فاکتور: 0",
                                     style="Money.TLabel", wraplength=980, justify="right")
        self.total_label.pack(side="right", fill="x", expand=True)
        self.save_button = ttk.Button(footer.actions, text="✅ ثبت فاکتور خرید",
                                      style="Primary.TButton", command=self.save)
        self.save_button.pack(side="right")
        ttk.Button(footer.actions, text="🗑 حذف سطر انتخاب‌شده",
                   command=self.remove_line).pack(side="left")
        ttk.Button(footer.actions, text="✏️ ویرایش سطر انتخاب‌شده",
                   command=self.edit_line).pack(side="left", padx=6)
        ttk.Button(footer.actions, text="پاک کردن همه سطرها",
                   command=self.clear_lines).pack(side="left", padx=6)

        columns = [
            {"key": "row", "title": "#", "width": 38, "anchor": "center", "numeric": True},
            {"key": "name", "title": "کالا", "width": 250, "anchor": "e"},
            {"key": "brand", "title": "برند / دسته", "width": 130, "anchor": "e"},
            {"key": "qty", "title": "تعداد", "width": 65, "anchor": "center",
             "sort": "qty_raw", "numeric": True},
            {"key": "price", "title": "قیمت خرید واحد", "width": 120, "anchor": "center",
             "sort": "price_raw", "numeric": True},
            {"key": "total", "title": "جمع", "width": 125, "anchor": "center",
             "sort": "total_raw", "numeric": True},
            {"key": "stock", "title": "موجودی انبار", "width": 95, "anchor": "center",
             "sort": "stock_raw", "numeric": True},
            {"key": "after", "title": "موجودی پس از ثبت", "width": 115, "anchor": "center",
             "sort": "after_raw", "numeric": True},
            {"key": "state", "title": "وضعیت", "width": 85, "anchor": "center"},
        ]
        self.tree = SortableTree(card.body, columns, height=7, on_double=self._double_line)
        self.tree.pack(fill="both", expand=True, pady=(0, 6))
        self.tree.tree.tag_configure("new", foreground=COLORS["ok"])
        self.tree.tree.tag_configure("editing", background=COLORS["warn_soft"])

    # ------------------------------------------------------------------ پرداخت
    def _paid_changed(self):
        self._paid_touched = True
        self._update_payment_hint()

    def _pay_full(self):
        total = sum(int(line["qty"]) * int(line["unit_price"]) for line in self.lines)
        self.paid_entry.set_value(total)
        self._paid_touched = False
        self._update_payment_hint()

    def _pay_none(self):
        self.paid_entry.set_value(0)
        self._paid_touched = True
        self._update_payment_hint()

    def _update_payment_hint(self):
        if not hasattr(self, "remaining_label"):
            return
        total = sum(int(line["qty"]) * int(line["unit_price"]) for line in self.lines)
        paid = self.paid_entry.get_value(0) or 0
        remaining = max(total - paid, 0)
        if paid > total:
            self.remaining_label.configure(
                text=f"⚠️ مبلغ پرداختی از جمع فاکتور بیشتر است ({self.fmt.money_t(paid - total)})",
                foreground=COLORS["bad"])
        elif remaining:
            self.remaining_label.configure(
                text=f"مانده / بدهی به تأمین‌کننده: {self.fmt.money_t(remaining)}",
                foreground=COLORS["warn"])
        else:
            self.remaining_label.configure(
                text="تسویهٔ کامل (نقدی)",
                foreground=COLORS["ok"])

    # ------------------------------------------------------------------ رخدادها
    def _changed(self, product: Optional[Dict[str, Any]]):
        """هنگام تایپ: نمایش وضعیت کالا (موجود یا جدید)."""
        if product:
            stock = self._stock_before_purchase(int(product["id"]))
            added = self._pending_qty(int(product["id"]))
            wh = self._warehouse_stock(int(product["id"]))
            self.info_label.configure(
                text=(f"این کالا در انبار هست ← موجودی: {self.fmt.qty(stock)} "
                      f"{product['unit']} • میانگین قیمت خرید: {self.fmt.money(wh['avg_cost'])} • "
                      f"آخرین خرید: {self.fmt.money(product['last_buy_price'])}"
                      + (f" • با این فاکتور می‌شود: {self.fmt.qty(stock + added)}"
                         if added else "")),
                foreground=COLORS["text"])
        elif self.picker.text():
            self.info_label.configure(
                text=f"کالای جدید در انبار ساخته می‌شود: «{self.picker.text()}»",
                foreground=COLORS["ok"])
        else:
            self.info_label.configure(
                text="نام کالا را بنویسید؛ فهرست کالاهای مشابه خودکار باز می‌شود.",
                foreground=COLORS["muted"])

    def _pending_qty(self, product_id: int, skip_index: Optional[int] = None) -> int:
        """چند عدد از این کالا در سطرهای همین فاکتور (در حال ورود) هست."""
        total = 0
        for index, line in enumerate(self.lines):
            if skip_index is not None and index == skip_index:
                continue
            if line.get("product_id") == product_id:
                total += int(line["qty"])
        return total

    def _picked(self, product: Dict[str, Any]):
        self._changed(product)
        price = int(product["last_buy_price"] or product["avg_cost"] or 0)
        self.price.set_value(price)
        # قیمت فروش پیشنهادیِ خود کالا؛ وگرنه مقدار کالای قبلی روی کالای تازه می‌ماند.
        self.sell_price.set_value(int(product.get("sell_price") or 0))
        self.qty.focus_set()

    def _typed_new(self, text: str):
        self._changed(None)
        self.qty.focus_set()

    def _double_line(self, row):
        self._edit_index(int(row["__iid"]))

    # ------------------------------------------------------------------ سطرها
    def add_line(self):
        name = self.picker.text()
        if not name:
            warn(self, "نام کالا خالی است", "نام جنس را بنویسید یا از فهرست انتخاب کنید.")
            self.picker.focus_input()
            return
        qty = self.qty.get_value(0) or 0
        if qty <= 0:
            warn(self, "تعداد نامعتبر", "تعداد باید بزرگ‌تر از صفر باشد.")
            self.qty.focus_set()
            return
        price = self.price.get_value(0) or 0
        if price < 0:
            warn(self, "قیمت نامعتبر", "قیمت خرید نمی‌تواند منفی باشد.")
            return

        product = self.picker.selected or self.store.find_product(name)
        is_new = product is None
        if is_new and self.picker.matches:
            similar = "، ".join(m["product"]["name"] for m in self.picker.matches[:5])
            ok = confirm(
                self, "کالای مشابه پیدا شد",
                f"کالایی با نام دقیق «{name}» وجود ندارد، ولی {len(self.picker.matches)} کالای "
                f"مشابه هست:\n{similar}\n\nبا این حال کالای جدید ساخته شود؟",
                ok_text="بله، کالای جدید بساز")
            if not ok:
                self.picker.focus_input()
                return

        sell_price = 0
        if hasattr(self, 'sell_price'):
            sell_price = self.sell_price.get_value(0) or 0
        line = {
            "product_id": int(product["id"]) if product else None,
            "name": product["name"] if product else name,
            "brand": (product["brand"] if product else self.brand_entry.get().strip()),
            "category": (product["category"] if product else self.category_entry.get().strip()),
            "qty": qty,
            "unit_price": price,
            "sell_price": sell_price,
            "is_new": is_new,
        }
        self.lines.append(line)
        self.clear_editor()
        self._render_lines()
        self.picker.focus_input()

    def edit_line(self):
        row = self.tree.selected()
        if not row:
            warn(self, "سطر انتخاب نشده", "اول یک سطر از فهرست را انتخاب کنید.")
            return
        self._edit_index(int(row["__iid"]))

    def _edit_index(self, index: int):
        if not (0 <= index < len(self.lines)):
            return
        line = self.lines[index]
        product = self.store.product(int(line["product_id"])) if line.get("product_id") else None
        dialog = LineEditDialog(self, self.store, self.fmt, line, allow_new=True,
                                price_label="قیمت خرید واحد",
                                title=f"ویرایش سطر {index + 1}: {line['name']}")
        result = dialog.show()
        if not result:
            return
        self.lines[index] = result
        self._render_lines()
        self.app.set_status("سطر فاکتور اصلاح شد؛ با «✅ ثبت فاکتور خرید» نهایی می‌شود.")

    def clear_editor(self):
        self.picker.clear(keep_focus=False)
        self.qty.set_value(1)
        self.price.set_value(0)
        self.sell_price.set_value(0)
        self.brand_entry.delete(0, "end")
        self.category_entry.delete(0, "end")
        self._changed(None)

    def remove_line(self):
        row = self.tree.selected()
        if not row:
            warn(self, "سطر انتخاب نشده", "اول یک سطر از فهرست را انتخاب کنید.")
            return
        index = int(row["__iid"])
        if 0 <= index < len(self.lines):
            self.lines.pop(index)
        self._render_lines()

    def clear_lines(self):
        if not self.lines:
            return
        if confirm(self, "پاک کردن سطرها", "همهٔ سطرهای این فاکتور پاک شود؟", danger=True):
            self.lines = []
            self._render_lines()

    def _render_lines(self):
        rows = []
        total = 0
        base_cache: Dict[Any, int] = {}
        running: Dict[Any, int] = {}
        for index, line in enumerate(self.lines):
            line_total = line["qty"] * line["unit_price"]
            total += line_total
            brand = line["brand"] or line["category"] or "—"
            if line["is_new"] and line["category"]:
                brand = f"{line['brand']} / {line['category']}".strip(" /")
            product = self.store.product(int(line["product_id"])) if line.get("product_id") else None
            pid = int(line["product_id"]) if line.get("product_id") else 0
            key: Any = pid if pid else ("new", str(line.get("name") or index))
            if key not in base_cache:
                base_cache[key] = self._stock_before_purchase(pid) if pid else 0
            running[key] = running.get(key, 0) + int(line["qty"])
            stock = base_cache[key]
            after = stock + running[key]
            stock_text = self.fmt.qty(stock) if product else "کالای جدید"
            after_text = self.fmt.qty(after)
            tags = []
            if line["is_new"]:
                tags.append("new")
            rows.append({
                "__iid": str(index),
                "row": self.fmt.qty(index + 1),
                "name": line["name"],
                "brand": brand,
                "qty": self.fmt.qty(line["qty"]),
                "price": self.fmt.money(line["unit_price"]),
                "total": self.fmt.money(line_total),
                "stock": stock_text,
                "after": after_text,
                "state": "کالای جدید" if line["is_new"] else "موجود",
                "qty_raw": line["qty"], "price_raw": line["unit_price"],
                "total_raw": line_total, "stock_raw": stock, "after_raw": after,
                "__tags": tuple(tags),
            })
        self.tree.set_rows(rows)
        self.total_label.configure(
            text=f"جمع فاکتور: {self.fmt.money_t(total)}  •  {self.fmt.qty(len(self.lines))} سطر")
        if not getattr(self, "_paid_touched", False) and not self.editing_id:
            self.paid_entry.set_value(total)
        self._update_payment_hint()

    def clear_all(self):
        """پس از ثبت موفق فاکتور."""
        self.lines = []
        self.editing_id = None
        self._edit_base = {}
        self._edit_original_wh = None
        self._paid_touched = False
        self.paid_entry.set_value(0)
        self._render_lines()
        for entry in (self.party_entry, self.note_entry):
            entry.delete(0, "end")
        self.date.set_today()
        self.clear_editor()
        self._update_number_label()

    # ------------------------------------------------------------------ ویرایش فاکتور ثبت‌شده
    def load_invoice(self, invoice_id: int):
        """بارگذاری یک فاکتور خرید ثبت‌شده برای ویرایش."""
        invoice = self.store.invoice(invoice_id)
        if not invoice or invoice["kind"] != "buy":
            return
        day = jalali.to_jalali(_from_iso(invoice["gdate"]))
        self.date.set(*day)
        self.party_entry.delete(0, "end")
        self.party_entry.insert(0, invoice["party"] or "")
        self.note_entry.delete(0, "end")
        self.note_entry.insert(0, invoice["note"] or "")
        self.lines = []
        self._edit_base = {}
        self._edit_original_wh = int(invoice.get("warehouse_id") or 0) or None
        for line in self.store.invoice_lines(invoice_id):
            pid = int(line["product_id"])
            self._edit_base[pid] = self._edit_base.get(pid, 0) + int(line["qty"])
            self.lines.append({
                "product_id": pid,
                "name": line["product_name"],
                "brand": line["brand"] or "",
                "category": line["category"] or "",
                "qty": int(line["qty"]),
                "unit_price": int(line["unit_price"]),
                "is_new": False,
            })
        self.editing_id = int(invoice_id)
        self.paid_entry.set_value(self.store.invoice_paid(int(invoice_id)))
        self._paid_touched = True
        self.preset_warehouse(int(invoice.get("warehouse_id") or 0) or self.store.default_warehouse_id())
        self._render_lines()
        self._update_number_label()
        self.save_button.configure(text="💾 ذخیرهٔ تغییرات فاکتور")

    def cancel_invoice_edit(self):
        self.editing_id = None
        self.clear_all()
        self.app.set_status("ویرایش فاکتور خرید لغو شد.")

    def _update_number_label(self):
        if self.editing_id:
            invoice = self.store.invoice(self.editing_id)
            number = (invoice or {}).get("invoice_no") or "—"
            self.number_label.configure(text=number)
            self.mode_label.configure(
                text=f"در حال ویرایش فاکتور شمارهٔ {number} — با «💾 ذخیرهٔ تغییرات فاکتور» ثبت می‌شود.")
            return
        year = self.date.get()
        jy = year[0] if year else jalali.today()[0]
        self.number_label.configure(text=self.store.peek_invoice_no("buy", jy))
        self.mode_label.configure(text="فاکتور جدید (شماره به‌صورت خودکار و یکتا صادر می‌شود)")

    # ------------------------------------------------------------------ ثبت
    def _collect_items(self) -> List[Dict[str, Any]]:
        items = []
        for line in self.lines:
            item = {"qty": line["qty"], "unit_price": line["unit_price"]}
            if line.get("sell_price") is not None:
                item["sell_price"] = line["sell_price"]
            if line["product_id"]:
                item["product_id"] = line["product_id"]
            else:
                item["name"] = line["name"]
                item["brand"] = line["brand"]
                item["category"] = line["category"]
            items.append(item)
        return items

    def save(self):
        date = self.date.get()
        if not date:
            warn(self, "تاریخ نامعتبر", "تاریخ را به شکل 1405/07/22 وارد کنید یا از تقویم انتخاب کنید.")
            return
        if not self.lines:
            warn(self, "فاکتور خالی است", "حداقل یک کالا به فاکتور اضافه کنید.")
            return
        items = self._collect_items()
        paid = self.paid_entry.get_value(0) or 0
        try:
            wh_id = self._selected_warehouse_id()
            if self.editing_id:
                result = self.store.update_invoice(
                    self.editing_id, items, date[0], date[1], date[2],
                    party=self.party_entry.get().strip(),
                    note=self.note_entry.get().strip(), warehouse_id=wh_id,
                    paid=paid)
                action = "ویرایش شد"
            else:
                result = self.store.add_purchase(
                    items, date[0], date[1], date[2],
                    party=self.party_entry.get().strip(),
                    note=self.note_entry.get().strip(), warehouse_id=wh_id,
                    paid=paid)
                action = "ثبت شد"
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return

        message = (f"فاکتور خرید {action}.\n\n"
                   f"شمارهٔ فاکتور: {result.get('invoice_no') or '—'}\n"
                   f"انبار: {self.warehouse_var.get()}\n"
                   f"جمع فاکتور: {self.fmt.money_t(result['total'])}\n"
                   f"پرداخت‌شده: {self.fmt.money_t(result.get('paid', result['total']))}\n"
                   f"مانده (بدهی به تأمین‌کننده): {self.fmt.money_t(result.get('remaining', 0))}\n"
                   f"تعداد سطر: {self.fmt.qty(result['lines'])}\n"
                   f"تاریخ: {self.fmt.date(result['jdate'])}\n\n"
                   "این مقدار به موجودی انبار اضافه شد و میانگین قیمت خرید به‌روز شد.")
        if result.get("remaining"):
            message += ("\nماندهٔ فاکتور در حساب تأمین‌کننده ثبت شد و از منوی "
                        "«طرف حساب‌ها» یا «صندوق» می‌توانی پرداخت بعدی را ثبت کنی.")
        if result.get("new_products"):
            message += "\n\nکالاهای جدیدی که به انبار اضافه شد:\n• " + "\n• ".join(
                result["new_products"])
        self.clear_all()
        self.app.refresh_all()
        info(self, f"فاکتور خرید {action}", message)

    # ------------------------------------------------------------------ بروزرسانی
    def refresh(self):
        self.store.products(refresh=True)
        self._update_number_label()
        self._render_lines()

    def _load_warehouses(self):
        """پر کردن فهرست انبارها و انتخاب انبار پیش‌فرض."""
        warehouses = self.store.warehouses()
        names = [w["name"] for w in warehouses]
        self.warehouse_combo.configure(values=names)
        self._warehouse_by_name = {w["name"]: int(w["id"]) for w in warehouses}
        default = self.store.default_warehouse()
        if self._prefill_warehouse:
            wanted = next((w["name"] for w in warehouses
                           if int(w["id"]) == int(self._prefill_warehouse)), None)
            if wanted:
                self.warehouse_var.set(wanted)
                return
        if default and default["name"] in self._warehouse_by_name:
            self.warehouse_var.set(default["name"])

    def _selected_warehouse_id(self) -> Optional[int]:
        return self._warehouse_by_name.get(self.warehouse_var.get())

    def _warehouse_stock(self, product_id: int) -> Dict[str, Any]:
        wid = self._selected_warehouse_id()
        if wid:
            return self.store.stock_in_warehouse(int(product_id), int(wid))
        product = self.store.product(int(product_id)) or {}
        return {"qty": int(product.get("stock") or 0),
                "avg_cost": int(product.get("avg_cost") or 0),
                "value": 0}

    def _stock_before_purchase(self, product_id: int) -> int:
        """موجودی پیش از این فاکتور؛ هنگام ویرایش، خرید قبلی از موجودی کم می‌شود."""
        base = int(self._warehouse_stock(int(product_id))["qty"])
        if (self.editing_id and self._edit_original_wh
                and self._edit_original_wh == self._selected_warehouse_id()):
            base -= int(self._edit_base.get(int(product_id), 0))
        return base

    def preset_warehouse(self, warehouse_id: int):
        """انتخاب انبار هنگام ویرایش فاکتور."""
        self._prefill_warehouse = warehouse_id
        self._load_warehouses()

    def preset_product(self, product: Dict[str, Any]):
        self.picker.set_product(product)


def _from_iso(gdate: str):
    import datetime as _dt
    return _dt.date.fromisoformat(str(gdate))
