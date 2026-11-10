"""ثبت و ویرایش فاکتور فروش.

هنگام فروش، کاربر «موجودی انبار، قیمت خرید میانگین و آخرین قیمت خرید» را می‌بیند.
اگر جنس با فاکتور خرید جدید و قیمت متفاوت وارد انبار شده باشد، همین‌جا هشدار داده
می‌شود تا با قیمت اشتباه نفروشد. سود هر سطر همان لحظه حساب می‌شود و به سود همان
ماه اضافه می‌گردد. فاکتور ثبت‌شده از همین صفحه یا «تاریخچهٔ فاکتورها» قابل ویرایش و
حذف است و در هر دو حالت موجودی و سود ماه خودکار اصلاح می‌شود.
"""

from __future__ import annotations

import datetime as _dt
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional

from ..core import jalali
from ..core.services import InsufficientStock, StoreError
from .theme import COLORS, fonts
from .widgets import (Card, DateEntry, Dialog, LineEditDialog, MoneyEntry, PartyPicker,
                      ProductPicker, QtyEntry, SortableTree, SplitFooter, confirm, error,
                      info, warn, wrap_with)


class SaleTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self.lines: List[Dict[str, Any]] = []
        self.editing_id: Optional[int] = None
        # موجودی پیش از فاکتورِ در حال ویرایش (برای نمایش درست «موجودی پس از فروش»)
        self._edit_base: Dict[int, int] = {}
        self._edit_original_wh: Optional[int] = None

        self._build_header()
        self._build_editor()
        self._build_lines()
        self.refresh()

    # ------------------------------------------------------------------ ساخت
    def _build_header(self):
        card = Card(self, "مشخصات فاکتور فروش")
        card.pack(fill="x")
        # سطر بالائ فاکتور داخل یک قاب جدا چیده می‌شود؛ وگرنه پک‌کردن از راست،
        # عرض سطرهای بعدی را فقط به اندازهٔ فضای باقی‌مانده محدود می‌کند.
        row = ttk.Frame(card.body, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="تاریخ:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.date = DateEntry(row, width=13)
        self.date.pack(side="right", padx=(0, 14))
        ttk.Label(row, text="خریدار:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        # با نوشتن بخشی از نام مشتری، فهرست مشتریان هم‌نام باز می‌شود تا فاکتور
        # به حساب همان مشتری ثبت شود.
        self.party_picker = PartyPicker(row, self.store, self.fmt, kind="customer",
                                        width=22, allow_free=True,
                                        on_change=self._party_changed)
        self.party_picker.pack(side="right", padx=(0, 14))
        ttk.Label(row, text="توضیح:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.note_entry = tk.Entry(row, width=24, justify="right", font=fonts()["base"],
                                   bd=1, relief="solid", highlightthickness=0, bg="white")
        self.note_entry.pack(side="right", padx=(0, 14), ipady=3)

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

        # انبار مبدأ: کالا از کدام انبار فروخته می‌شود
        self.party_hint = ttk.Label(card.body, text="", style="CardMuted.TLabel",
                                    justify="right")
        self.party_hint.pack(anchor="e", fill="x", pady=(8, 0))

        wh_row = ttk.Frame(card.body, style="Card.TFrame")
        wh_row.pack(fill="x", pady=(10, 0))
        ttk.Label(wh_row, text="انبار مبدأ:", style="Field.TLabel").pack(
            side="right", padx=(0, 6))
        self.warehouse_var = tk.StringVar()
        self.warehouse_combo = ttk.Combobox(
            wh_row, textvariable=self.warehouse_var, state="readonly",
            justify="right", width=22)
        self.warehouse_combo.pack(side="right", ipady=3)
        self._prefill_warehouse = None
        self._load_warehouses()

        # مبلغ دریافتی همین لحظه؛ ۰ = تمام نسیه، برابر جمع فاکتور = تمام نقدی
        # و هر مبلغی که وارد شود از حساب مشتری کم می‌شود.
        pay_row = ttk.Frame(card.body, style="Card.TFrame")
        pay_row.pack(fill="x", pady=(10, 0))
        ttk.Label(pay_row, text="دریافتی (تومان):", style="Field.TLabel").pack(
            side="right", padx=(0, 4))
        self.paid_entry = MoneyEntry(pay_row, value=0, width=13)
        self.paid_entry.pack(side="right", padx=(0, 12), ipady=3)
        ttk.Label(pay_row, text="تخفیف (تومان):", style="Field.TLabel").pack(
            side="right", padx=(0, 4))
        self.discount_entry = MoneyEntry(pay_row, value=0, width=10)
        self.discount_entry.pack(side="right", padx=(0, 12), ipady=3)
        ttk.Label(pay_row, text="ارسال (تومان):", style="Field.TLabel").pack(
            side="right", padx=(0, 4))
        self.shipping_entry = MoneyEntry(pay_row, value=0, width=10)
        self.shipping_entry.pack(side="right", ipady=3)
        ttk.Label(card.body, text="دریافتی صفر = فاکتور تمام نسیه، دریافتی برابر جمع فاکتور "
                                  "= تمام نقدی؛ هر مبلغی که دریافت شود از حساب مشتری کم می‌شود.",
                  style="CardMuted.TLabel", justify="right").pack(
            anchor="e", fill="x", pady=(8, 0))
        self.remaining_label = ttk.Label(card.body, text="", style="Money.TLabel",
                                         justify="right")
        self.remaining_label.pack(anchor="e", fill="x", pady=(6, 0))
        self._paid_touched = False
        self.paid_entry.bind("<KeyRelease>", lambda e: self._paid_changed(), add="+")
        self.paid_entry.bind("<FocusOut>", lambda e: self._paid_changed(), add="+")
        # تغییر تخفیف/ارسال نباید «دریافتیِ دستی» تلقی شود؛ وگرنه مبلغ خودکار
        # تمام‌نقدی روی جمع قبلی می‌ماند و فاکتور اشتباهی بیش از جمع دریافت می‌کند.
        for widget in (self.discount_entry, self.shipping_entry):
            widget.bind("<KeyRelease>", lambda e: self._extras_changed(), add="+")
            widget.bind("<FocusOut>", lambda e: self._extras_changed(), add="+")

    def _party_changed(self, party):
        """راهنمای حساب مشتریِ انتخاب‌شده (مانده و وضعیت حساب)."""
        if not hasattr(self, "party_hint"):
            return
        if party:
            balance = int(party.get("balance") or 0)
            if balance > 0:
                state = f"از او {self.fmt.money_t(balance)} طلب داریم"
            elif balance < 0:
                state = f"به او {self.fmt.money_t(-balance)} بدهکاریم"
            else:
                state = "حسابش تسویه است"
            self.party_hint.configure(
                text=f"حساب «{party.get('name')}»: {state} — فاکتور به همین حساب اضافه می‌شود.",
                foreground=COLORS["muted"])
            return
        text = self.party_picker.text() if hasattr(self, "party_picker") else ""
        if text and getattr(self.party_picker, "matches", None):
            self.party_hint.configure(
                text="چند مشتری با این نام پیدا شد؛ یکی را از فهرست انتخاب کن تا فاکتور "
                     "به حساب همان مشتری ثبت شود.",
                foreground=COLORS["warn"])
        elif text:
            self.party_hint.configure(
                text="این نام در فهرست مشتریان نیست؛ با ثبت فاکتور، حساب تازه‌ای برایش ساخته می‌شود.",
                foreground=COLORS["warn"])
        else:
            self.party_hint.configure(text="", foreground=COLORS["muted"])

    def _build_editor(self):
        card = Card(self, "کالای فروشی")
        card.pack(fill="x", pady=(10, 0))
        body = card.body

        top = ttk.Frame(body, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="کالا:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.picker = ProductPicker(top, self.store, self.fmt, allow_new=False, width=38,
                                    on_pick=self._picked, on_change=self._changed,
                                    on_enter=lambda: self.qty.focus_set())
        self.picker.pack(side="right", fill="x", expand=True, padx=(0, 12))

        ttk.Label(top, text="تعداد:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.qty = QtyEntry(top, value=1, width=6, on_enter=lambda: self.price.focus_set())
        self.qty.pack(side="right", padx=(0, 12), ipady=3)

        ttk.Label(top, text="قیمت فروش واحد:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.price = MoneyEntry(top, value=0, width=14, on_enter=self.add_line)
        self.price.pack(side="right", padx=(0, 12), ipady=3)

        self.add_button = ttk.Button(top, text="افزودن به فاکتور  (Enter)",
                                     style="Primary.TButton", command=self.add_line)
        self.add_button.pack(side="right")
        ttk.Label(top, text="(ویرایش هر سطر: روی آن دوبار کلیک کن)",
                  style="CardMuted.TLabel").pack(side="left", padx=(8, 0))

        info_box = ttk.Frame(body, style="CardAlt.TFrame", padding=10)
        info_box.pack(fill="x", pady=(10, 0))
        self.info_product = ttk.Label(info_box, text="کالایی انتخاب نشده",
                                      style="Card.TLabel", font=fonts()["bold"])
        self.info_product.pack(anchor="e")
        self.info_details = ttk.Label(info_box, text="", style="CardMuted.TLabel")
        self.info_details.pack(anchor="e", pady=(4, 0))
        self.info_buyprice = ttk.Label(info_box, text="", style="Warn.TLabel")
        self.info_buyprice.pack(anchor="e", pady=(4, 0))
        self.info_profit = ttk.Label(info_box, text="", style="Money.TLabel")
        self.info_profit.pack(anchor="e", pady=(4, 0))

        for widget in (self.qty, self.price):
            widget.bind("<KeyRelease>", lambda e: self._live_profit(), add="+")

    def _build_lines(self):
        card = Card(self, "سطرهای فاکتور فروش")
        card.pack(fill="both", expand=True, pady=(10, 0))

        footer = SplitFooter(card.body)
        footer.pack(side="bottom", fill="x", pady=(8, 0))
        self.totals_label = ttk.Label(footer.meta, text="جمع فاکتور: 0",
                                      style="Money.TLabel", wraplength=980, justify="right")
        self.totals_label.pack(side="right", fill="x", expand=True)
        self.save_button = ttk.Button(footer.actions, text="✅ ثبت فاکتور فروش",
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
            {"key": "name", "title": "کالا", "width": 220, "anchor": "e"},
            {"key": "qty", "title": "تعداد", "width": 60, "anchor": "center",
             "sort": "qty_raw", "numeric": True},
            {"key": "price", "title": "قیمت فروش", "width": 110, "anchor": "center",
             "sort": "price_raw", "numeric": True},
            {"key": "cost", "title": "قیمت خرید (میانگین)", "width": 130, "anchor": "center",
             "sort": "cost_raw", "numeric": True},
            {"key": "lastbuy", "title": "قیمت خرید جدید", "width": 125, "anchor": "center",
             "sort": "lastbuy_raw", "numeric": True},
            {"key": "stock", "title": "موجودی پس از فروش", "width": 120, "anchor": "center",
             "sort": "stock_raw", "numeric": True},
            {"key": "profit", "title": "سود", "width": 110, "anchor": "center",
             "sort": "profit_raw", "numeric": True},
            {"key": "total", "title": "جمع فروش", "width": 120, "anchor": "center",
             "sort": "total_raw", "numeric": True},
        ]
        self.tree = SortableTree(card.body, columns, height=7, on_double=self._double_line)
        self.tree.pack(fill="both", expand=True, pady=(0, 6))
        self.tree.tree.tag_configure("loss", foreground=COLORS["bad"])
        self.tree.tree.tag_configure("profit", foreground=COLORS["ok"])

    # ------------------------------------------------------------------ پرداخت
    def amounts(self) -> Dict[str, int]:
        """جمع کالاها، تخفیف، هزینهٔ ارسال و جمع نهایی فاکتور."""
        goods = sum(int(line["qty"]) * int(line["unit_price"]) for line in self.lines)
        discount = self.discount_entry.get_value(0) or 0
        shipping = self.shipping_entry.get_value(0) or 0
        return {"goods": goods, "discount": discount, "shipping": shipping,
                "total": goods - discount + shipping}

    def _paid_changed(self):
        self._paid_touched = True
        self._update_payment_hint()

    def _extras_changed(self):
        """تخفیف/هزینهٔ ارسال عوض شد؛ اگر دریافتی دستی نشده، همان جمع تازه شود."""
        if not self._paid_touched and not self.editing_id:
            self.paid_entry.set_value(self.amounts()["total"])
        self._update_payment_hint()

    def _update_payment_hint(self):
        if not hasattr(self, "remaining_label"):
            return
        amounts = self.amounts()
        total = amounts["total"]
        paid = self.paid_entry.get_value(0) or 0
        remaining = max(total - paid, 0)
        parts = []
        if amounts["discount"]:
            parts.append(f"تخفیف {self.fmt.money_t(amounts['discount'])} اعمال شد")
        if amounts["shipping"]:
            parts.append(f"هزینهٔ ارسال {self.fmt.money_t(amounts['shipping'])} اضافه شد")
        if amounts["discount"] > amounts["goods"]:
            label = "⚠️ مبلغ تخفیف از جمع کالاها بیشتر است"
            color = COLORS["bad"]
        elif paid > total:
            label = (f"⚠️ مبلغ دریافتی از جمع فاکتور بیشتر است "
                     f"({self.fmt.money_t(paid - total)})")
            color = COLORS["bad"]
        elif remaining:
            extra = " (فاکتور تمام نسیه)" if paid <= 0 else ""
            label = f"مانده / بدهی مشتری: {self.fmt.money_t(remaining)}{extra}"
            color = COLORS["warn"]
        elif total:
            label = "تسویهٔ کامل (تمام نقدی)"
            color = COLORS["ok"]
        else:
            label = ""
            color = COLORS["muted"]
        if parts:
            label = (label + "   •   " if label else "") + "   •   ".join(parts)
        self.remaining_label.configure(text=label, foreground=color)

    # ------------------------------------------------------------------ رخدادها
    def _changed(self, product):
        if product:
            self._show_product(product)
        elif not self.picker.text():
            self.info_product.configure(text="کالایی انتخاب نشده", foreground=COLORS["text"])
            self.info_details.configure(text="")
            self.info_buyprice.configure(text="")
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
        wh = self._warehouse_stock(int(product["id"]))
        stock = int(wh["qty"])
        low = self.store.low_stock()
        stock_color = (COLORS["bad"] if stock <= 0 else
                       (COLORS["warn"] if stock <= low else COLORS["ok"]))
        self.info_details.configure(
            text=(f"موجودی این انبار: {self.fmt.qty(stock)} {product['unit']}   •   "
                  f"قیمت خرید (میانگین): {self.fmt.money_t(wh['avg_cost'])}   •   "
                  f"آخرین خرید: {self.fmt.money_t(product['last_buy_price'])}   •   "
                  f"آخرین فروش: {self.fmt.money_t(product['last_sale_price'])}"),
            foreground=stock_color if stock <= low else COLORS["muted"])
        self._show_buy_price_notice(int(product["id"]))
        self._live_profit()

    def _show_buy_price_notice(self, product_id: int):
        """هشدار تغییر قیمت خرید: جنس با قیمت جدیدتری وارد انبار شده است."""
        info_buy = self.store.buy_price_info(product_id)
        if not info_buy["latest_price"]:
            self.info_buyprice.configure(text="")
            return
        if info_buy["changed"]:
            self.info_buyprice.configure(
                text=(f"⚠️ قیمت خرید این جنس عوض شده: آخرین خرید "
                      f"{self.fmt.money_t(info_buy['latest_price'])} "
                      f"({self.fmt.date(info_buy['latest_jdate'])}، "
                      f"{self.fmt.qty(info_buy['latest_qty'])} عدد) — خرید قبلی "
                      f"{self.fmt.money_t(info_buy['previous_price'])} — میانگین انبار "
                      f"{self.fmt.money_t(info_buy['avg_cost'])}. سود این سطر با میانگین "
                      "حساب می‌شود."),
                foreground=COLORS["warn"])
        elif info_buy["differs_from_avg"]:
            self.info_buyprice.configure(
                text=(f"ℹ️ آخرین خرید {self.fmt.money_t(info_buy['latest_price'])} — "
                      f"میانگین انبار {self.fmt.money_t(info_buy['avg_cost'])}"),
                foreground=COLORS["muted"])
        else:
            self.info_buyprice.configure(text="")

    def _live_profit(self):
        product = self.picker.selected
        if not product:
            self.info_profit.configure(text="")
            return
        qty = self.qty.get_value(0) or 0
        price = self.price.get_value(0) or 0
        wh = self._warehouse_stock(int(product["id"]))
        cost = int(wh["avg_cost"] or product["last_buy_price"] or 0)
        profit = (price - cost) * qty
        self.info_profit.configure(
            text=f"سود این سطر: {self.fmt.money_t(profit)}",
            foreground=COLORS["ok"] if profit >= 0 else COLORS["bad"])

    def _double_line(self, row):
        self._edit_index(int(row["__iid"]))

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
        base = self._stock_before_sale(int(product["id"]))
        pending = sum(int(line["qty"]) for line in self.lines
                      if int(line["product_id"]) == int(product["id"]))
        stock = base - pending
        if qty > stock:
            ok = confirm(self, "موجودی کافی نیست",
                         f"موجودی انبار «{product['name']}» فقط {self.fmt.qty(stock)} عدد است "
                         f"ولی {self.fmt.qty(qty)} عدد می‌فروشید.\n\n"
                         "با این حال ثبت شود؟ (موجودی منفی می‌شود)",
                         ok_text="بله، ثبت کن")
            if not ok:
                return
        wh = self._warehouse_stock(int(product["id"]))
        buy = self.store.buy_price_info(int(product["id"]))
        self.lines.append({
            "product_id": int(product["id"]),
            "name": product["name"],
            "qty": qty,
            "unit_price": price,
            "cost": int(wh.get("avg_cost") or product["avg_cost"]
                        or product["last_buy_price"] or 0),
            "latest_buy": int(buy["latest_price"]),
            "allow_negative": qty > stock,
        })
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
        dialog = LineEditDialog(self, self.store, self.fmt, line, allow_new=False,
                                price_label="قیمت فروش واحد",
                                title=f"ویرایش سطر {index + 1}: {line['name']}")
        result = dialog.show()
        if not result:
            return
        if not result.get("product_id"):
            warn(self, "کالا انتخاب نشده",
                 "برای فروش باید کالا از فهرست انبار انتخاب شود.")
            return
        product = self.store.product(int(result["product_id"]))
        wh = self._warehouse_stock(int(result["product_id"]))
        result["cost"] = int(wh.get("avg_cost") or (product or {}).get("avg_cost") or 0)
        buy = self.store.buy_price_info(int(result["product_id"]))
        result["latest_buy"] = int(buy["latest_price"])
        result["allow_negative"] = bool(product and int(result["qty"]) > int(product["stock"]))
        self.lines[index] = result
        self._render_lines()
        self.app.set_status("سطر فاکتور اصلاح شد؛ با «✅ ثبت فاکتور فروش» نهایی می‌شود.")

    def clear_editor(self):
        self.picker.clear(keep_focus=False)
        self.qty.set_value(1)
        self.price.set_value(0)
        self.info_product.configure(text="کالایی انتخاب نشده", foreground=COLORS["text"])
        self.info_details.configure(text="")
        self.info_buyprice.configure(text="")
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
        # موجودی هر کالا پیش از این فاکتور؛ بعد به‌ترتیب سطرها از آن کم می‌شود
        # تا دو سطر هم‌نام، موجودیِ یکسانی نشان ندهند.
        base_cache: Dict[int, int] = {}
        running: Dict[int, int] = {}
        for index, line in enumerate(self.lines):
            pid = int(line["product_id"])
            if pid not in base_cache:
                base_cache[pid] = self._stock_before_sale(pid)
            running[pid] = running.get(pid, 0) + int(line["qty"])
            line_total = line["qty"] * line["unit_price"]
            profit = (line["unit_price"] - line["cost"]) * line["qty"]
            total += line_total
            total_profit += profit
            product = self.store.product(pid)
            stock_after = base_cache[pid] - running[pid] if product else 0
            changed = line.get("latest_buy") and line.get("latest_buy") != line["cost"]
            rows.append({
                "__iid": str(index),
                "row": self.fmt.qty(index + 1),
                "name": line["name"],
                "qty": self.fmt.qty(line["qty"]),
                "price": self.fmt.money(line["unit_price"]),
                "cost": self.fmt.money(line["cost"]),
                "lastbuy": (("⚠️ " if changed else "") + self.fmt.money(line["latest_buy"]))
                if line.get("latest_buy") else "—",
                "stock": self.fmt.qty(stock_after),
                "profit": self.fmt.money(profit),
                "total": self.fmt.money(line_total),
                "qty_raw": line["qty"], "price_raw": line["unit_price"],
                "cost_raw": line["cost"], "lastbuy_raw": int(line.get("latest_buy") or 0),
                "stock_raw": stock_after, "profit_raw": profit, "total_raw": line_total,
                "__tags": ("loss" if profit < 0 else "profit",),
            })
        self.tree.set_rows(rows)
        amounts = self.amounts()
        profit_net = total_profit - amounts["discount"] + amounts["shipping"]
        bits = [f"جمع کالاها: {self.fmt.money_t(amounts['goods'])}"]
        if amounts["discount"]:
            bits.append(f"تخفیف: −{self.fmt.money_t(amounts['discount'])}")
        if amounts["shipping"]:
            bits.append(f"هزینهٔ ارسال: +{self.fmt.money_t(amounts['shipping'])}")
        bits.append(f"جمع فاکتور: {self.fmt.money_t(amounts['total'])}")
        bits.append(f"سود این فاکتور: {self.fmt.money_t(profit_net)}")
        bits.append(f"{self.fmt.qty(len(self.lines))} سطر")
        self.totals_label.configure(text="   •   ".join(bits))
        if not getattr(self, "_paid_touched", False) and not self.editing_id:
            # تا وقتی کاربر خودش مبلغ دریافتی را عوض نکرده، «تمام نقدی» فرض می‌شود
            self.paid_entry.set_value(amounts["total"])
        self._update_payment_hint()

    def clear_all(self):
        self.lines = []
        self.editing_id = None
        self._edit_base = {}
        self._edit_original_wh = None
        self._paid_touched = False
        self.paid_entry.set_value(0)
        self.discount_entry.set_value(0)
        self.shipping_entry.set_value(0)
        self.save_button.configure(text="✅ ثبت فاکتور فروش")
        self._render_lines()
        self.party_picker.clear()
        self._party_changed(None)
        self.note_entry.delete(0, "end")
        self.date.set_today()
        self.clear_editor()
        self._update_number_label()

    # ------------------------------------------------------------------ ویرایش فاکتور ثبت‌شده
    def load_invoice(self, invoice_id: int):
        invoice = self.store.invoice(invoice_id)
        if not invoice or invoice["kind"] != "sell":
            return
        self.date.set(*jalali.to_jalali(_dt.date.fromisoformat(invoice["gdate"])))
        self.party_picker.set_name(invoice["party"] or "")
        self._party_changed(self.party_picker.selected)
        self.note_entry.delete(0, "end")
        self.note_entry.insert(0, invoice["note"] or "")
        self.lines = []
        self._edit_base = {}
        self._edit_original_wh = int(invoice.get("warehouse_id") or 0) or None
        for line in self.store.invoice_lines(invoice_id):
            pid = int(line["product_id"])
            self._edit_base[pid] = self._edit_base.get(pid, 0) + int(line["qty"])
            buy = self.store.buy_price_info(pid)
            self.lines.append({
                "product_id": int(line["product_id"]),
                "name": line["product_name"],
                "qty": int(line["qty"]),
                "unit_price": int(line["unit_price"]),
                "cost": int(line["unit_cost"]),
                "latest_buy": int(buy["latest_price"]),
                "allow_negative": False,
            })
        self.editing_id = int(invoice_id)
        self.paid_entry.set_value(self.store.invoice_paid(int(invoice_id)))
        self.discount_entry.set_value(int(invoice.get("discount") or 0))
        self.shipping_entry.set_value(int(invoice.get("shipping") or 0))
        self._paid_touched = True
        self._render_lines()
        self._update_number_label()
        self.save_button.configure(text="💾 ذخیرهٔ تغییرات فاکتور")

    def cancel_invoice_edit(self):
        self.editing_id = None
        self.clear_all()
        self.app.set_status("ویرایش فاکتور فروش لغو شد.")

    def _update_number_label(self):
        if self.editing_id:
            invoice = self.store.invoice(self.editing_id)
            number = (invoice or {}).get("invoice_no") or "—"
            self.number_label.configure(text=number)
            self.mode_label.configure(
                text=f"در حال ویرایش فاکتور شمارهٔ {number} — با «💾 ذخیرهٔ تغییرات فاکتور» ثبت می‌شود.")
            return
        date = self.date.get()
        jy = date[0] if date else jalali.today()[0]
        self.number_label.configure(text=self.store.peek_invoice_no("sell", jy))
        self.mode_label.configure(text="فاکتور جدید (شماره به‌صورت خودکار و یکتا صادر می‌شود)")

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
        wh_id = self._selected_warehouse_id()
        paid = self.paid_entry.get_value(0) or 0
        amounts = self.amounts()
        discount = amounts["discount"]
        shipping = amounts["shipping"]
        party = self.party_picker.text()
        try:
            if self.editing_id:
                result = self.store.update_invoice(
                    self.editing_id, items, date[0], date[1], date[2],
                    party=party,
                    note=self.note_entry.get().strip(), allow_negative=allow_negative,
                    warehouse_id=wh_id, paid=paid, discount=discount, shipping=shipping)
                action = "ویرایش شد"
            else:
                result = self.store.add_sale(
                    items, date[0], date[1], date[2],
                    party=party,
                    note=self.note_entry.get().strip(),
                    allow_negative=allow_negative, warehouse_id=wh_id, paid=paid,
                    discount=discount, shipping=shipping)
                action = "ثبت شد"
        except InsufficientStock as exc:
            if self._ask_negative(exc.details):
                try:
                    if self.editing_id:
                        result = self.store.update_invoice(
                            self.editing_id, items, date[0], date[1], date[2],
                            party=party,
                            note=self.note_entry.get().strip(), allow_negative=True,
                            warehouse_id=wh_id, paid=paid, discount=discount,
                            shipping=shipping)
                    else:
                        result = self.store.add_sale(
                            items, date[0], date[1], date[2],
                            party=party,
                            note=self.note_entry.get().strip(), allow_negative=True,
                            warehouse_id=wh_id, paid=paid, discount=discount,
                            shipping=shipping)
                    action = "ثبت شد" if not self.editing_id else "ویرایش شد"
                except StoreError as inner:
                    error(self, "ثبت نشد", str(inner))
                    return
            else:
                return
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return

        detail = ""
        if int(result.get("discount") or 0) or int(result.get("shipping") or 0):
            detail = (f"جمع کالاها: {self.fmt.money_t(result.get('subtotal', 0))}\n"
                      f"تخفیف: {self.fmt.money_t(result.get('discount', 0))}\n"
                      f"هزینهٔ ارسال: {self.fmt.money_t(result.get('shipping', 0))}\n")
        message = (f"فاکتور فروش {action}.\n\n"
                   f"شمارهٔ فاکتور: {result.get('invoice_no') or '—'}\n"
                   f"انبار: {self.warehouse_var.get()}\n"
                   + detail +
                   f"جمع فروش: {self.fmt.money_t(result['total'])}\n"
                   f"دریافت‌شده: {self.fmt.money_t(result.get('paid', result['total']))}\n"
                   f"مانده (بدهی مشتری): {self.fmt.money_t(result.get('remaining', 0))}\n"
                   f"سود این فاکتور: {self.fmt.money_t(result['profit'])}\n"
                   f"تاریخ: {self.fmt.date(result['jdate'])}\n\n"
                   "این سود به سود همین ماه اضافه شد و از موجودی انبار کم شد.")
        if result.get("remaining"):
            message += ("\nماندهٔ فاکتور در حساب مشتری ثبت شد و از منوی «طرف حساب‌ها» "
                        "یا «صندوق» می‌توانی دریافت بعدی را ثبت کنی.")
        self.clear_all()
        self.app.refresh_all()
        info(self, f"فاکتور فروش {action}", message)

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
        self._update_number_label()
        self._render_lines()
        self.picker.refresh_selection()
        self.party_picker.reload()
        # ماندهٔ مشتری نمایش‌داده‌شده هم پس از ثبت دریافت/پرداخت تازه شود.
        self._party_changed(self.party_picker.selected)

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
        """موجودی/بهای تمام‌شدهٔ کالا در انبار انتخاب‌شده (یا کل انبارها)."""
        wid = self._selected_warehouse_id()
        if wid:
            return self.store.stock_in_warehouse(int(product_id), int(wid))
        product = self.store.product(int(product_id)) or {}
        return {"qty": int(product.get("stock") or 0),
                "avg_cost": int(product.get("avg_cost") or 0),
                "value": int(product.get("stock") or 0) * int(product.get("avg_cost") or 0)}

    def _stock_before_sale(self, product_id: int) -> int:
        """موجودی پیش از این فاکتور؛ هنگام ویرایش، برگشتِ فاکتور قبلی هم حساب می‌شود."""
        base = int(self._warehouse_stock(product_id)["qty"])
        if (self.editing_id and self._edit_original_wh
                and self._edit_original_wh == self._selected_warehouse_id()):
            base += int(self._edit_base.get(int(product_id), 0))
        return base

    def preset_warehouse(self, warehouse_id: int):
        """انتخاب انبار هنگام ویرایش فاکتور."""
        self._prefill_warehouse = warehouse_id
        self._load_warehouses()

    def preset_product(self, product: Dict[str, Any]):
        if product:
            self.picker.set_product(product)
