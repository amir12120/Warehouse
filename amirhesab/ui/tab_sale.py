"""ثبت فروش.

هنگام فروش، کاربر «نوع کالا، قیمت خرید و موجودی انبار» را می‌بیند، قیمت فروش و تعداد
را وارد می‌کند، سود همان لحظه حساب می‌شود و به سود همان ماه اضافه می‌گردد.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List

from ..core.services import InsufficientStock, StoreError
from .theme import COLORS, fonts
from .widgets import (Card, DateEntry, Dialog, MoneyEntry, ProductPicker, QtyEntry,
                      SortableTree, confirm, error, info, warn)


class SaleTab(ttk.Frame):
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
        card = Card(self, "مشخصات فاکتور فروش")
        card.pack(fill="x")
        row = card.body
        ttk.Label(row, text="تاریخ:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.date = DateEntry(row, width=13)
        self.date.pack(side="right", padx=(0, 14))
        ttk.Label(row, text="خریدار:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.party_entry = tk.Entry(row, width=22, justify="right", font=fonts()["base"],
                                    bd=1, relief="solid", highlightthickness=0, bg="white")
        self.party_entry.pack(side="right", padx=(0, 14), ipady=3)
        ttk.Label(row, text="توضیح:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.note_entry = tk.Entry(row, width=24, justify="right", font=fonts()["base"],
                                   bd=1, relief="solid", highlightthickness=0, bg="white")
        self.note_entry.pack(side="right", padx=(0, 14), ipady=3)

    def _build_editor(self):
        card = Card(self, "کالای فروشی")
        card.pack(fill="x", pady=(10, 0))
        body = card.body

        top = ttk.Frame(body, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="کالا:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.picker = ProductPicker(top, self.store, self.fmt, allow_new=False, width=44,
                                    on_pick=self._picked, on_change=self._changed,
                                    on_enter=lambda: self.qty.focus_set())
        self.picker.pack(side="right", fill="x", expand=True, padx=(0, 12))

        ttk.Label(top, text="تعداد:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.qty = QtyEntry(top, value=1, width=6, on_enter=lambda: self.price.focus_set())
        self.qty.pack(side="right", padx=(0, 12), ipady=3)

        ttk.Label(top, text="قیمت فروش واحد:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.price = MoneyEntry(top, value=0, width=14, on_enter=self.add_line)
        self.price.pack(side="right", padx=(0, 12), ipady=3)

        ttk.Button(top, text="افزودن به فاکتور  (Enter)", style="Primary.TButton",
                   command=self.add_line).pack(side="right")

        info_box = ttk.Frame(body, style="CardAlt.TFrame", padding=10)
        info_box.pack(fill="x", pady=(10, 0))
        self.info_product = ttk.Label(info_box, text="کالایی انتخاب نشده",
                                      style="Card.TLabel", font=fonts()["bold"])
        self.info_product.pack(anchor="e")
        self.info_details = ttk.Label(info_box, text="", style="CardMuted.TLabel")
        self.info_details.pack(anchor="e", pady=(4, 0))
        self.info_profit = ttk.Label(info_box, text="", style="Money.TLabel")
        self.info_profit.pack(anchor="e", pady=(4, 0))

        for widget in (self.qty, self.price):
            widget.bind("<KeyRelease>", lambda e: self._live_profit(), add="+")

    def _build_lines(self):
        card = Card(self, "سطرهای فاکتور فروش")
        card.pack(fill="both", expand=True, pady=(10, 0))
        columns = [
            {"key": "row", "title": "#", "width": 40, "anchor": "center", "numeric": True},
            {"key": "name", "title": "کالا", "width": 250, "anchor": "e"},
            {"key": "qty", "title": "تعداد", "width": 60, "anchor": "center",
             "sort": "qty_raw", "numeric": True},
            {"key": "price", "title": "قیمت فروش", "width": 120, "anchor": "center",
             "sort": "price_raw", "numeric": True},
            {"key": "cost", "title": "قیمت خرید (لحظهٔ فروش)", "width": 150, "anchor": "center",
             "sort": "cost_raw", "numeric": True},
            {"key": "profit", "title": "سود", "width": 120, "anchor": "center",
             "sort": "profit_raw", "numeric": True},
            {"key": "total", "title": "جمع فروش", "width": 130, "anchor": "center",
             "sort": "total_raw", "numeric": True},
        ]
        self.tree = SortableTree(card.body, columns, height=9)
        self.tree.pack(fill="both", expand=True)
        self.tree.tree.tag_configure("loss", foreground=COLORS["bad"])
        self.tree.tree.tag_configure("profit", foreground=COLORS["ok"])

        footer = ttk.Frame(card.body, style="Card.TFrame")
        footer.pack(fill="x", pady=(8, 0))
        self.totals_label = ttk.Label(footer, text="جمع فاکتور: 0", style="Money.TLabel")
        self.totals_label.pack(side="right", padx=(0, 12))
        ttk.Button(footer, text="🗑 حذف سطر انتخاب‌شده",
                   command=self.remove_line).pack(side="left")
        ttk.Button(footer, text="پاک کردن همه سطرها",
                   command=self.clear_lines).pack(side="left", padx=6)
        ttk.Button(footer, text="✅ ثبت فاکتور فروش", style="Primary.TButton",
                   command=self.save).pack(side="left", padx=6)

    # ------------------------------------------------------------------ رخدادها
    def _changed(self, product):
        if product:
            self._show_product(product)
        elif not self.picker.text():
            self.info_product.configure(text="کالایی انتخاب نشده", foreground=COLORS["text"])
            self.info_details.configure(text="")
            self.info_profit.configure(text="")

    def _picked(self, product: Dict[str, Any]):
        self._show_product(product)
        default_price = int(product["last_sale_price"] or product["avg_cost"] or 0)
        self.price.set_value(default_price)
        self.qty.set_value(1)
        self._live_profit()
        self.qty.focus_set()

    def _show_product(self, product: Dict[str, Any]):
        kind = " / ".join(x for x in (product["brand"], product["category"]) if x)
        self.info_product.configure(
            text=f"{product['name']}" + (f"   ({kind})" if kind else ""))
        stock = int(product["stock"])
        low = self.store.low_stock()
        stock_color = (COLORS["bad"] if stock <= 0 else
                       (COLORS["warn"] if stock <= low else COLORS["ok"]))
        self.info_details.configure(
            text=(f"موجودی انبار: {self.fmt.qty(stock)} {product['unit']}   •   "
                  f"قیمت خرید (میانگین): {self.fmt.money_t(product['avg_cost'])}   •   "
                  f"آخرین خرید: {self.fmt.money_t(product['last_buy_price'])}   •   "
                  f"آخرین فروش: {self.fmt.money_t(product['last_sale_price'])}"),
            foreground=COLORS["muted"])
        self.info_details.configure(foreground=stock_color if stock <= low else COLORS["muted"])
        self._live_profit()

    def _live_profit(self):
        product = self.picker.selected
        if not product:
            self.info_profit.configure(text="")
            return
        qty = self.qty.get_value(0) or 0
        price = self.price.get_value(0) or 0
        cost = int(product["avg_cost"] or product["last_buy_price"] or 0)
        profit = (price - cost) * qty
        self.info_profit.configure(
            text=f"سود این سطر: {self.fmt.money_t(profit)}",
            foreground=COLORS["ok"] if profit >= 0 else COLORS["bad"])

    # ------------------------------------------------------------------ سطرها
    def add_line(self):
        product = self.picker.selected
        name = self.picker.text()
        if not product:
            if name and not self.picker.matches:
                warn(self, "این کالا در انبار نیست",
                     "برای فروش باید کالا در انبار تعریف شده باشد.\n"
                     "اگر جنس تازه خریده‌اید، اول در صفحهٔ «خرید» فاکتورش را ثبت کنید "
                     "(یا در صفحهٔ «انبار» کالای جدید بسازید).")
            else:
                warn(self, "کالا انتخاب نشده", "کالا را از فهرست پیشنهادها انتخاب کنید.")
            self.picker.focus_input()
            return
        qty = self.qty.get_value(0) or 0
        if qty <= 0:
            warn(self, "تعداد نامعتبر", "تعداد فروش باید بزرگ‌تر از صفر باشد.")
            self.qty.focus_set()
            return
        price = self.price.get_value(0) or 0
        if price < 0:
            warn(self, "قیمت نامعتبر", "قیمت فروش نمی‌تواند منفی باشد.")
            return
        stock = int(product["stock"])
        if qty > stock:
            ok = confirm(self, "موجودی کافی نیست",
                         f"موجودی انبار «{product['name']}» فقط {self.fmt.qty(stock)} عدد است "
                         f"ولی {self.fmt.qty(qty)} عدد می‌فروشید.\n\n"
                         "با این حال ثبت شود؟ (موجودی منفی می‌شود)",
                         ok_text="بله، ثبت کن")
            if not ok:
                return
        self.lines.append({
            "product_id": int(product["id"]),
            "name": product["name"],
            "qty": qty,
            "unit_price": price,
            "cost": int(product["avg_cost"] or product["last_buy_price"] or 0),
            "allow_negative": qty > stock,
        })
        self.clear_editor()
        self._render_lines()
        self.picker.focus_input()

    def clear_editor(self):
        self.picker.clear(keep_focus=False)
        self.qty.set_value(1)
        self.price.set_value(0)
        self.info_product.configure(text="کالایی انتخاب نشده", foreground=COLORS["text"])
        self.info_details.configure(text="")
        self.info_profit.configure(text="")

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
        total_profit = 0
        for index, line in enumerate(self.lines):
            line_total = line["qty"] * line["unit_price"]
            profit = (line["unit_price"] - line["cost"]) * line["qty"]
            total += line_total
            total_profit += profit
            rows.append({
                "__iid": str(index),
                "row": self.fmt.qty(index + 1),
                "name": line["name"],
                "qty": self.fmt.qty(line["qty"]),
                "price": self.fmt.money(line["unit_price"]),
                "cost": self.fmt.money(line["cost"]),
                "profit": self.fmt.money(profit),
                "total": self.fmt.money(line_total),
                "qty_raw": line["qty"], "price_raw": line["unit_price"],
                "cost_raw": line["cost"], "profit_raw": profit, "total_raw": line_total,
                "__tags": ("loss" if profit < 0 else "profit",),
            })
        self.tree.set_rows(rows)
        self.totals_label.configure(
            text=(f"جمع فاکتور: {self.fmt.money_t(total)}   •   "
                  f"سود این فاکتور: {self.fmt.money_t(total_profit)}   •   "
                  f"{self.fmt.qty(len(self.lines))} سطر"))

    def clear_all(self):
        self.lines = []
        self._render_lines()
        self.party_entry.delete(0, "end")
        self.note_entry.delete(0, "end")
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
        items = [{"product_id": line["product_id"], "qty": line["qty"],
                  "unit_price": line["unit_price"]} for line in self.lines]
        allow_negative = any(line["allow_negative"] for line in self.lines)
        try:
            result = self.store.add_sale(
                items, date[0], date[1], date[2],
                party=self.party_entry.get().strip(),
                note=self.note_entry.get().strip(),
                allow_negative=allow_negative)
        except InsufficientStock as exc:
            if self._ask_negative(exc.details):
                try:
                    result = self.store.add_sale(
                        items, date[0], date[1], date[2],
                        party=self.party_entry.get().strip(),
                        note=self.note_entry.get().strip(), allow_negative=True)
                except StoreError as inner:
                    error(self, "ثبت نشد", str(inner))
                    return
            else:
                return
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return

        message = (f"فاکتور فروش ثبت شد.\n\n"
                   f"جمع فروش: {self.fmt.money_t(result['total'])}\n"
                   f"سود این فاکتور: {self.fmt.money_t(result['profit'])}\n"
                   f"تاریخ: {self.fmt.date(result['jdate'])}\n\n"
                   "این سود به سود همین ماه اضافه شد.")
        self.clear_all()
        self.app.refresh_all()
        info(self, "ثبت موفق", message)

    def _ask_negative(self, details) -> bool:
        lines = "\n".join(f"• {d['name']} — موجودی {self.fmt.qty(d['stock'])}، "
                          f"درخواست {self.fmt.qty(d['qty'])}" for d in details)
        dlg = Dialog(self, "موجودی انبار کافی نیست")
        ttk.Label(dlg.body, text="برای این کالاها موجودی کافی نیست:\n\n" + lines,
                  style="Card.TLabel", justify="right").pack(anchor="e", fill="x")
        ttk.Label(dlg.body, text="\nاگر می‌خواهی با موجودی منفی ثبت شود، دکمهٔ قرمز را بزن.",
                  style="CardMuted.TLabel", justify="right").pack(anchor="e", fill="x")
        dlg.add_buttons(ok_text="ثبت با موجودی منفی", danger=True)
        return bool(dlg.show())

    # ------------------------------------------------------------------ بروزرسانی
    def refresh(self):
        self.store.products(refresh=True)
        self._render_lines()
        self.picker.refresh_selection()

    def preset_product(self, product: Dict[str, Any]):
        if product:
            self.picker.set_product(product)
