"""ثبت فاکتور خرید.

جریان کار دقیقاً همان چیزی است که کاربر خواسته:
۱) نام جنس را می‌نویسد («کلگی» یا «25 وات» یا «کلگی 25 وات شرکت ایکس»)
۲) فهرست کالاهای مشابه همان لحظه باز می‌شود تا یکی را انتخاب کند
۳) اگر جنس تازه باشد، به‌صورت خودکار در انبار تعریف می‌شود
۴) با ثبت فاکتور، تعداد و قیمت به موجودی انبار اضافه می‌شود
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional

from ..core.services import StoreError
from .theme import COLORS, fonts
from .widgets import (Card, DateEntry, MoneyEntry, ProductPicker, QtyEntry,
                      SortableTree, confirm, error, info, warn)


class PurchaseTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self.lines: List[Dict[str, Any]] = []

        self._build_header()
        self._build_editor()
        self._build_lines()
        self.refresh()

    # ------------------------------------------------------------------ ساخت
    def _build_header(self):
        card = Card(self, "مشخصات فاکتور خرید")
        card.pack(fill="x")
        row = card.body

        ttk.Label(row, text="تاریخ:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.date = DateEntry(row, width=13)
        self.date.pack(side="right", padx=(0, 14))

        specs = [("تأمین‌کننده (فروشنده):", "party_entry", 20),
                 ("شماره فاکتور:", "no_entry", 12),
                 ("توضیح:", "note_entry", 22)]
        for label, attr, width in specs:
            ttk.Label(row, text=label, style="Field.TLabel").pack(side="right", padx=(0, 4))
            entry = tk.Entry(row, width=width, justify="right", font=fonts()["base"],
                             bd=1, relief="solid", highlightthickness=0, bg="white")
            entry.pack(side="right", padx=(0, 14), ipady=3)
            setattr(self, attr, entry)

    def _build_editor(self):
        card = Card(self, "افزودن کالا به فاکتور")
        card.pack(fill="x", pady=(10, 0))
        body = card.body

        top = ttk.Frame(body, style="Card.TFrame")
        top.pack(fill="x")

        ttk.Label(top, text="کالا:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.picker = ProductPicker(
            top, self.store, self.fmt, allow_new=True, width=46,
            on_pick=self._picked, on_new=self._typed_new, on_change=self._changed,
            on_enter=lambda: self.qty.focus_set())
        self.picker.pack(side="right", fill="x", expand=True, padx=(0, 12))

        ttk.Label(top, text="تعداد:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.qty = QtyEntry(top, value=1, width=6,
                            on_enter=lambda: self.price.focus_set())
        self.qty.pack(side="right", padx=(0, 12), ipady=3)

        ttk.Label(top, text="قیمت خرید واحد:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.price = MoneyEntry(top, value=0, width=14, on_enter=self.add_line)
        self.price.pack(side="right", padx=(0, 12), ipady=3)

        self.add_button = ttk.Button(top, text="افزودن به فاکتور  (Enter)",
                                     style="Primary.TButton", command=self.add_line)
        self.add_button.pack(side="right")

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
        card = Card(self, "سطرهای فاکتور")
        card.pack(fill="both", expand=True, pady=(10, 0))
        columns = [
            {"key": "row", "title": "#", "width": 40, "anchor": "center", "numeric": True},
            {"key": "name", "title": "کالا", "width": 280, "anchor": "e"},
            {"key": "brand", "title": "برند / دسته", "width": 150, "anchor": "e"},
            {"key": "qty", "title": "تعداد", "width": 70, "anchor": "center",
             "sort": "qty_raw", "numeric": True},
            {"key": "price", "title": "قیمت خرید واحد", "width": 130, "anchor": "center",
             "sort": "price_raw", "numeric": True},
            {"key": "total", "title": "جمع", "width": 140, "anchor": "center",
             "sort": "total_raw", "numeric": True},
            {"key": "state", "title": "وضعیت", "width": 90, "anchor": "center"},
        ]
        self.tree = SortableTree(card.body, columns, height=9)
        self.tree.pack(fill="both", expand=True)
        self.tree.tree.tag_configure("new", foreground=COLORS["ok"])

        footer = ttk.Frame(card.body, style="Card.TFrame")
        footer.pack(fill="x", pady=(8, 0))
        self.total_label = ttk.Label(footer, text="جمع فاکتور: 0", style="Money.TLabel")
        self.total_label.pack(side="right", padx=(0, 12))
        ttk.Button(footer, text="🗑 حذف سطر انتخاب‌شده",
                   command=self.remove_line).pack(side="left")
        ttk.Button(footer, text="پاک کردن همه سطرها",
                   command=self.clear_lines).pack(side="left", padx=6)
        ttk.Button(footer, text="✅ ثبت فاکتور خرید", style="Primary.TButton",
                   command=self.save).pack(side="left", padx=6)

    # ------------------------------------------------------------------ رخدادها
    def _changed(self, product: Optional[Dict[str, Any]]):
        """هنگام تایپ: نمایش وضعیت کالا (موجود یا جدید)."""
        if product:
            self.info_label.configure(
                text=(f"این کالا در انبار هست ← موجودی: {self.fmt.qty(product['stock'])} • "
                      f"میانگین قیمت خرید: {self.fmt.money(product['avg_cost'])} • "
                      f"آخرین خرید: {self.fmt.money(product['last_buy_price'])}"),
                foreground=COLORS["text"])
        elif self.picker.text():
            self.info_label.configure(
                text=f"کالای جدید در انبار ساخته می‌شود: «{self.picker.text()}»",
                foreground=COLORS["ok"])
        else:
            self.info_label.configure(
                text="نام کالا را بنویسید؛ فهرست کالاهای مشابه خودکار باز می‌شود.",
                foreground=COLORS["muted"])

    def _picked(self, product: Dict[str, Any]):
        self._changed(product)
        price = int(product["last_buy_price"] or product["avg_cost"] or 0)
        self.price.set_value(price)
        self.qty.focus_set()

    def _typed_new(self, text: str):
        self._changed(None)
        self.qty.focus_set()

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

        line = {
            "product_id": int(product["id"]) if product else None,
            "name": product["name"] if product else name,
            "brand": (product["brand"] if product else self.brand_entry.get().strip()),
            "category": (product["category"] if product else self.category_entry.get().strip()),
            "qty": qty,
            "unit_price": price,
            "is_new": is_new,
        }
        self.lines.append(line)
        self.clear_editor()
        self._render_lines()
        self.picker.focus_input()

    def clear_editor(self):
        self.picker.clear(keep_focus=False)
        self.qty.set_value(1)
        self.price.set_value(0)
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
        for index, line in enumerate(self.lines):
            line_total = line["qty"] * line["unit_price"]
            total += line_total
            brand = line["brand"] or line["category"] or "—"
            if line["is_new"] and line["category"]:
                brand = f"{line['brand']} / {line['category']}".strip(" /")
            rows.append({
                "__iid": str(index),
                "row": self.fmt.qty(index + 1),
                "name": line["name"],
                "brand": brand,
                "qty": self.fmt.qty(line["qty"]),
                "price": self.fmt.money(line["unit_price"]),
                "total": self.fmt.money(line_total),
                "state": "کالای جدید" if line["is_new"] else "موجود",
                "qty_raw": line["qty"], "price_raw": line["unit_price"],
                "total_raw": line_total,
                "__tags": ("new",) if line["is_new"] else (),
            })
        self.tree.set_rows(rows)
        self.total_label.configure(
            text=f"جمع فاکتور: {self.fmt.money_t(total)}  •  {self.fmt.qty(len(self.lines))} سطر")

    def clear_all(self):
        """پس از ثبت موفق فاکتور."""
        self.lines = []
        self._render_lines()
        for entry in (self.party_entry, self.no_entry, self.note_entry):
            entry.delete(0, "end")
        self.date.set_today()
        self.clear_editor()

    # ------------------------------------------------------------------ ثبت
    def save(self):
        date = self.date.get()
        if not date:
            warn(self, "تاریخ نامعتبر", "تاریخ را به شکل 1405/07/22 وارد کنید یا از تقویم انتخاب کنید.")
            return
        if not self.lines:
            warn(self, "فاکتور خالی است", "حداقل یک کالا به فاکتور اضافه کنید.")
            return
        items = []
        for line in self.lines:
            item = {"qty": line["qty"], "unit_price": line["unit_price"]}
            if line["product_id"]:
                item["product_id"] = line["product_id"]
            else:
                item["name"] = line["name"]
                item["brand"] = line["brand"]
                item["category"] = line["category"]
            items.append(item)
        try:
            result = self.store.add_purchase(
                items, date[0], date[1], date[2],
                party=self.party_entry.get().strip(),
                invoice_no=self.no_entry.get().strip(),
                note=self.note_entry.get().strip())
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return

        message = (f"فاکتور خرید ثبت شد.\n\n"
                   f"جمع فاکتور: {self.fmt.money_t(result['total'])}\n"
                   f"تعداد سطر: {self.fmt.qty(result['lines'])}\n"
                   f"تاریخ: {self.fmt.date(result['jdate'])}")
        if result["new_products"]:
            message += "\n\nکالاهای جدیدی که به انبار اضافه شد:\n• " + "\n• ".join(
                result["new_products"])
        self.clear_all()
        self.app.refresh_all()
        info(self, "ثبت موفق", message)

    # ------------------------------------------------------------------ بروزرسانی
    def refresh(self):
        self.store.products(refresh=True)
        self._render_lines()

    def preset_product(self, product: Dict[str, Any]):
        self.picker.set_product(product)
