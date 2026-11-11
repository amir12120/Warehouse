"""صفحهٔ صندوق فروشگاه: موجودی، گردش، دریافت از مشتری و اصلاح گردش‌ها.

کارهایی که از همین صفحه انجام می‌شود:

* دیدن موجودی صندوق، دریافت‌ها و پرداخت‌های بازه، و طلب/بدهی طرف حساب‌ها
* انتخاب مشتری (با نوشتن بخشی از نامش) و دریافت پول از او: بخشی از حساب،
  تمام حساب، یا بیشتر از مانده (که به حسابش بستانکار/اعتبار می‌شود)
* پرداخت به تأمین‌کننده و «پرداخت به مشتری» (اضافه کردن مبلغ به حسابش با
  توضیح مشخص، که در گردش حساب و چاپ صورت‌حسابش دیده می‌شود)
* واریز و برداشت دستی از صندوق
* شمارهٔ سند یکتای هر دریافت/پرداخت که در همان کادر جست‌وجو پیدا می‌شود
* ویرایش و حذف هر گردش صندوق، با اصلاح خودکار مانده و حساب طرف حساب
"""

from __future__ import annotations

import datetime as _dt
import tkinter as tk
from tkinter import filedialog, ttk
from typing import Any, Dict, Optional

from ..core import jalali, printing
from ..core.services import PAYMENT_METHODS, StoreError
from .tab_parties import PaymentDialog
from .theme import COLORS, fonts
from .widgets import (Card, DateEntry, Dialog, MoneyEntry, PartyPicker, SortableTree,
                      StatCard, confirm, error, info, warn)


class OpeningDialog(Dialog):
    """تنظیم موجودی اولیهٔ صندوق."""

    def __init__(self, parent, store, fmt):
        super().__init__(parent, "تنظیم موجودی اولیهٔ صندوق", width=520)
        self.store = store
        self.fmt = fmt
        ttk.Label(self.body,
                  text=("مبلغی که الان در صندوق فروشگاه هست را وارد کنید. این مبلغ "
                        "نقطهٔ شروع محاسبهٔ صندوق است و گردش‌های قبلی برنامه در آن "
                        "لحاظ نشده‌اند."),
                  style="CardMuted.TLabel", justify="right", wraplength=470).pack(
            anchor="e", fill="x", pady=(0, 10))
        row = ttk.Frame(self.body, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="موجودی (تومان):", style="Field.TLabel").pack(
            side="right", padx=(0, 6))
        self.amount = MoneyEntry(row, value=store.cash_opening(), width=18)
        self.amount.pack(side="right", ipady=3)
        ttk.Label(self.body, text="توضیح (اختیاری):", style="Field.TLabel").pack(
            anchor="e", pady=(10, 0))
        self.note = tk.Entry(self.body, justify="right", font=fonts()["base"],
                             bd=1, relief="solid", highlightthickness=0, bg="white")
        self.note.pack(fill="x", ipady=3)
        self.note.insert(0, store.cash_opening_note())
        self.add_buttons(ok_text="💾 ذخیره", on_ok=self._save)
        self.after(80, self.amount.focus_set)

    def _save(self):
        try:
            self.store.set_cash_opening(self.amount.get_value(0) or 0,
                                        self.note.get())
        except StoreError as exc:
            error(self, "ذخیره نشد", str(exc))
            return
        self.result = True
        self.destroy()


class PaymentEditDialog(Dialog):
    """ویرایش یک دریافت/پرداخت ثبت‌شده در دفتر صندوق."""

    def __init__(self, parent, store, fmt, payment_id: int):
        row = store.payment(payment_id) or {}
        super().__init__(parent, "ویرایش گردش صندوق", width=560)
        self.store = store
        self.fmt = fmt
        self.payment_id = int(payment_id)
        self.direction = str(row.get("direction") or "in")

        top = ttk.Frame(self.body, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="تاریخ:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.date = DateEntry(top, width=13)
        if row.get("gdate"):
            self.date.set(*jalali.to_jalali(_dt.date.fromisoformat(str(row["gdate"]))))
        self.date.pack(side="right", padx=(0, 16))
        ttk.Label(top, text="مبلغ (تومان):", style="Field.TLabel").pack(side="right",
                                                                      padx=(0, 6))
        self.amount = MoneyEntry(top, value=int(row.get("amount") or 0), width=18)
        self.amount.pack(side="right", ipady=3)

        ttk.Label(self.body, text="طرف حساب:", style="Field.TLabel").pack(
            anchor="e", pady=(10, 0))
        stored = store.party_by_name(str(row.get("party") or "")) or {}
        self.party_kind = str(stored.get("kind") or "")
        if self.party_kind not in ("customer", "supplier"):
            self.party_kind = "customer" if self.direction == "in" else "supplier"
        self.party_picker = PartyPicker(
            self.body, store, fmt, kind=self.party_kind,
            width=44, allow_free=True)
        self.party_picker.pack(anchor="e", fill="x", ipady=2)
        self.party_picker.set_name(row.get("party") or "")

        ttk.Label(self.body, text="روش پرداخت:", style="Field.TLabel").pack(
            anchor="e", pady=(10, 0))
        self.method_combo = ttk.Combobox(
            self.body, values=[v for v in PAYMENT_METHODS.values()], state="readonly",
            justify="right", width=26)
        labels = list(PAYMENT_METHODS.values())
        current = PAYMENT_METHODS.get(str(row.get("method") or "cash"))
        self.method_combo.current(labels.index(current) if current in labels else 0)
        self.method_combo.pack(anchor="e", ipady=3)

        ttk.Label(self.body, text="توضیح:", style="Field.TLabel").pack(
            anchor="e", pady=(10, 0))
        self.note_entry = tk.Entry(self.body, justify="right", font=fonts()["base"],
                                   bd=1, relief="solid", highlightthickness=0, bg="white")
        self.note_entry.pack(fill="x", ipady=3)
        self.note_entry.insert(0, row.get("note") or "")

        self.add_buttons(ok_text="💾 ذخیرهٔ تغییرات", on_ok=self._save)
        self.after(80, self.amount.focus_set)

    def _save(self):
        date = self.date.get()
        if not date:
            warn(self, "تاریخ نامعتبر", "تاریخ را به شکل 1405/07/22 وارد کنید.")
            return
        amount = self.amount.get_value(0) or 0
        if amount <= 0:
            warn(self, "مبلغ نامعتبر", "مبلغ باید بزرگ‌تر از صفر باشد.")
            self.amount.focus_set()
            return
        method = next((key for key, label in PAYMENT_METHODS.items()
                       if label == self.method_combo.get()), "cash")
        try:
            self.result = self.store.update_payment(
                self.payment_id, amount, date[0], date[1], date[2],
                party=self.party_picker.text(), method=method,
                note=self.note_entry.get().strip(), party_kind=self.party_kind)
        except StoreError as exc:
            error(self, "ذخیره نشد", str(exc))
            return
        self.destroy()


class CashRowDialog(Dialog):
    """ویرایش یک ثبت «خدمات/هزینه» که در دفتر صندوق دیده می‌شود."""

    def __init__(self, parent, store, fmt, entry_id: int):
        entry = store.cash_entry(entry_id) or {}
        title = "ویرایش خدمت" if entry.get("kind") == "service" else "ویرایش هزینه"
        super().__init__(parent, title, width=560)
        self.store = store
        self.fmt = fmt
        self.entry_id = int(entry_id)
        self.kind = str(entry.get("kind") or "expense")

        row = ttk.Frame(self.body, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="تاریخ:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.date = DateEntry(row, width=13)
        if entry.get("gdate"):
            self.date.set(*jalali.to_jalali(_dt.date.fromisoformat(str(entry["gdate"]))))
        self.date.pack(side="right", padx=(0, 16))
        ttk.Label(row, text="مبلغ (تومان):", style="Field.TLabel").pack(side="right",
                                                                     padx=(0, 6))
        self.amount = MoneyEntry(row, value=int(entry.get("amount") or 0), width=18)
        self.amount.pack(side="right", ipady=3)

        ttk.Label(self.body, text="عنوان / شرح:", style="Field.TLabel").pack(
            anchor="e", pady=(10, 0))
        self.title_entry = tk.Entry(self.body, justify="right", font=fonts()["base"],
                                    bd=1, relief="solid", highlightthickness=0, bg="white")
        self.title_entry.pack(fill="x", ipady=3)
        self.title_entry.insert(0, entry.get("title") or "")

        row2 = ttk.Frame(self.body, style="Card.TFrame")
        row2.pack(fill="x", pady=(10, 0))
        ttk.Label(row2, text="دسته:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.category = tk.Entry(row2, width=20, justify="right", font=fonts()["base"],
                                 bd=1, relief="solid", highlightthickness=0, bg="white")
        self.category.pack(side="right", padx=(0, 16), ipady=3)
        self.category.insert(0, entry.get("category") or "")
        ttk.Label(row2, text="طرف حساب:", style="Field.TLabel").pack(side="right",
                                                                    padx=(0, 6))
        self.party_entry = tk.Entry(row2, width=22, justify="right", font=fonts()["base"],
                                    bd=1, relief="solid", highlightthickness=0, bg="white")
        self.party_entry.pack(side="right", ipady=3)
        self.party_entry.insert(0, entry.get("party") or "")

        self.received = None
        if self.kind == "service":
            row3 = ttk.Frame(self.body, style="Card.TFrame")
            row3.pack(fill="x", pady=(10, 0))
            ttk.Label(row3, text="مبلغ دریافتی نقدی:", style="Field.TLabel").pack(
                side="right", padx=(0, 6))
            self.received = MoneyEntry(row3, value=int(entry.get("cash_amount") or 0),
                                       width=16)
            self.received.pack(side="right", padx=(0, 10), ipady=3)
            ttk.Label(row3, text="باقی‌ماندهٔ مبلغ خدمت به حساب طرف حساب اضافه می‌شود.",
                      style="CardMuted.TLabel").pack(side="right")

        ttk.Label(self.body, text="توضیح:", style="Field.TLabel").pack(
            anchor="e", pady=(10, 0))
        self.note_entry = tk.Entry(self.body, justify="right", font=fonts()["base"],
                                   bd=1, relief="solid", highlightthickness=0, bg="white")
        self.note_entry.pack(fill="x", ipady=3)
        self.note_entry.insert(0, entry.get("note") or "")

        self.add_buttons(ok_text="💾 ذخیرهٔ تغییرات", on_ok=self._save)
        self.after(80, self.amount.focus_set)

    def _save(self):
        date = self.date.get()
        if not date:
            warn(self, "تاریخ نامعتبر", "تاریخ را به شکل 1405/07/22 وارد کنید.")
            return
        title = self.title_entry.get().strip()
        if not title:
            warn(self, "عنوان خالی است", "عنوان یا شرح ثبت را بنویسید.")
            self.title_entry.focus_set()
            return
        amount = self.amount.get_value(0) or 0
        if amount <= 0:
            warn(self, "مبلغ نامعتبر", "مبلغ باید بزرگ‌تر از صفر باشد.")
            self.amount.focus_set()
            return
        received = None
        if self.received is not None:
            received = self.received.get_value(0) or 0
            if received > amount:
                warn(self, "مبلغ دریافتی نامعتبر",
                     "مبلغ دریافتی نمی‌تواند از مبلغ خدمت بیشتر باشد.")
                self.received.focus_set()
                return
        try:
            self.result = self.store.update_cash_entry(
                self.entry_id, self.kind, title, amount, date[0], date[1], date[2],
                category=self.category.get().strip(),
                party=self.party_entry.get().strip(),
                note=self.note_entry.get().strip(), received=received)
        except StoreError as exc:
            error(self, "ذخیره نشد", str(exc))
            return
        self.destroy()


class TillTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self.rows = []
        self.summary = {}
        self._date_job: Optional[str] = None

        self._build_customer_card()
        self._build_toolbar()
        self._build_stats()
        self._build_filters()
        self._build_book()
        self.refresh()

    # ------------------------------------------------------------------ ساخت
    def _build_customer_card(self):
        """کارت «حساب مشتری»: انتخاب مشتری و کار روی حسابش."""
        card = Card(self, "حساب مشتری: دریافت، پرداخت و تسویه")
        card.pack(fill="x")
        body = card.body

        row = ttk.Frame(body, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="مشتری:", style="Field.TLabel").pack(side="right",
                                                              padx=(0, 6))
        self.party_picker = PartyPicker(
            row, self.store, self.fmt, kind="customer", width=32,
            on_change=self._customer_changed)
        self.party_picker.pack(side="right", padx=(0, 14), ipady=2)

        ttk.Button(row, text="💵 دریافت از این مشتری", style="Primary.TButton",
                   command=self.receive_selected).pack(side="right", padx=(0, 6))
        ttk.Button(row, text="💸 پرداخت به این مشتری",
                   command=self.pay_selected).pack(side="right", padx=(0, 6))
        ttk.Button(row, text="✅ تسویهٔ کامل حساب",
                   command=self.settle_selected).pack(side="right", padx=(0, 6))
        ttk.Button(row, text="➕ افزودن مبلغ به حساب",
                   command=self.add_credit).pack(side="right")

        self.customer_hint = ttk.Label(body, text="", style="CardMuted.TLabel",
                                       justify="right")
        self.customer_hint.pack(anchor="e", fill="x", pady=(8, 0))
        self._customer_changed(None)

    def _build_toolbar(self):
        bar = Card(self, "صندوق فروشگاه")
        bar.pack(fill="x", pady=(10, 0))
        actions = ttk.Frame(bar.body, style="Card.TFrame")
        actions.pack(fill="x")
        ttk.Button(actions, text="💵 دریافت از مشتری", style="Primary.TButton",
                   command=lambda: self.payment("in")).pack(side="right")
        ttk.Button(actions, text="💸 پرداخت به مشتری",
                   command=lambda: self.payment("out", party_kind="customer")
                   ).pack(side="right", padx=6)
        ttk.Button(actions, text="💸 پرداخت به تأمین‌کننده",
                   command=lambda: self.payment("out")).pack(side="right", padx=6)
        ttk.Button(actions, text="➕ واریز به صندوق",
                   command=lambda: self.manual("in")).pack(side="right", padx=6)
        ttk.Button(actions, text="➖ برداشت از صندوق",
                   command=lambda: self.manual("out")).pack(side="right", padx=6)
        ttk.Button(actions, text="⚙️ موجودی اولیه", command=self.set_opening
                   ).pack(side="left")
        ttk.Button(actions, text="🖶 چاپ دفتر", command=self.print_book
                   ).pack(side="left", padx=6)
        ttk.Button(actions, text="⬇️ خروجی CSV", command=self.export_csv
                   ).pack(side="left", padx=6)

    def _build_stats(self):
        stats = ttk.Frame(self, style="TFrame")
        stats.pack(fill="x", pady=(10, 0))
        self.stat_balance = StatCard(stats, "موجودی صندوق")
        self.stat_in = StatCard(stats, "دریافت‌های بازه")
        self.stat_out = StatCard(stats, "پرداخت‌های بازه")
        self.stat_credit = StatCard(stats, "طلب / بدهی طرف حساب‌ها")
        for card in (self.stat_balance, self.stat_in, self.stat_out, self.stat_credit):
            card.pack(side="right", fill="x", expand=True, padx=5)

    def _build_filters(self):
        filters = ttk.Frame(self, style="TFrame")
        filters.pack(fill="x", pady=(10, 0))
        ttk.Label(filters, text="از تاریخ:", style="TLabel").pack(side="right", padx=(0, 4))
        self.from_date = DateEntry(filters, allow_empty=True, width=12,
                                   on_change=self._schedule_date_refresh,
                                   on_enter=self.refresh)
        self.from_date.clear()
        self.from_date.pack(side="right", padx=(0, 12))
        ttk.Label(filters, text="تا تاریخ:", style="TLabel").pack(side="right", padx=(0, 4))
        self.to_date = DateEntry(filters, allow_empty=True, width=12,
                                 on_change=self._schedule_date_refresh,
                                 on_enter=self.refresh)
        self.to_date.clear()
        self.to_date.pack(side="right", padx=(0, 12))
        ttk.Label(filters, text="جست‌وجو:", style="TLabel").pack(side="right", padx=(0, 4))
        self.search_entry = tk.Entry(filters, width=24, justify="right",
                                     font=fonts()["base"], bd=1, relief="solid",
                                     highlightthickness=0, bg="white")
        self.search_entry.pack(side="right", padx=(0, 10), ipady=3)
        self.search_entry.bind("<Return>", lambda e: self.refresh())
        ttk.Button(filters, text="🔍 نمایش", style="Primary.TButton",
                   command=self.refresh).pack(side="right", padx=(0, 6))
        ttk.Button(filters, text="پاک کردن فیلترها", command=self.clear_filters
                   ).pack(side="right")

    def _build_book(self):
        card = Card(self, "دفتر صندوق (دریافت، پرداخت، خدمات، هزینه و واریز/برداشت)")
        card.pack(fill="both", expand=True, pady=(10, 0))

        footer = ttk.Frame(card.body, style="Card.TFrame")
        footer.pack(side="bottom", fill="x", pady=(8, 0))
        ttk.Button(footer, text="🗑 حذف گردش انتخاب‌شده", command=self.delete_selected
                   ).pack(side="left")
        ttk.Button(footer, text="✏️ ویرایش گردش انتخاب‌شده",
                   command=self.edit_selected).pack(side="left", padx=6)
        ttk.Label(footer, text="(برای ویرایش، روی سطر دوبار کلیک کن)",
                  style="CardMuted.TLabel").pack(side="left", padx=(10, 0))

        columns = [
            {"key": "date", "title": "تاریخ", "width": 105, "anchor": "e"},
            {"key": "no", "title": "شمارهٔ سند", "width": 150, "anchor": "center"},
            {"key": "label", "title": "نوع", "width": 150, "anchor": "center"},
            {"key": "description", "title": "شرح / طرف حساب", "width": 380,
             "anchor": "e"},
            {"key": "method", "title": "روش", "width": 110, "anchor": "center"},
            {"key": "in", "title": "دریافت", "width": 130, "anchor": "center",
             "sort": "in_raw", "numeric": True},
            {"key": "out", "title": "پرداخت", "width": 130, "anchor": "center",
             "sort": "out_raw", "numeric": True},
            {"key": "balance", "title": "ماندهٔ صندوق", "width": 140,
             "anchor": "center", "sort": "balance_raw", "numeric": True},
        ]
        self.tree = SortableTree(card.body, columns, height=12,
                                 on_double=lambda row: self.edit_row(row))
        self.tree.pack(fill="both", expand=True)
        self.tree.tree.tag_configure("in", foreground=COLORS["ok"])
        self.tree.tree.tag_configure("out", foreground=COLORS["bad"])
        self.footer_label = ttk.Label(card.body, text="", style="CardMuted.TLabel")
        self.footer_label.pack(anchor="e", pady=(8, 0))

    # ------------------------------------------------------------------ حساب مشتری
    def _customer_changed(self, party):
        """نمایش ماندهٔ حساب مشتریِ انتخاب‌شده."""
        name = self.party_picker.text() if hasattr(self, "party_picker") else ""
        if not name:
            self.customer_hint.configure(
                text="نام مشتری را بنویس تا فهرست مشتریان هم‌نام باز شود، یا از "
                     "دکمه‌های بالا استفاده کن.",
                foreground=COLORS["muted"])
            return
        if party:
            balance = int(party.get("balance") or 0)
            self.customer_hint.configure(
                text=self._balance_text(str(party.get("name") or name), balance),
                foreground=COLORS["muted"] if balance == 0 else
                (COLORS["ok"] if balance > 0 else COLORS["bad"]))
            return
        self.customer_hint.configure(
            text=f"«{name}» در فهرست مشتریان نیست؛ با ثبت دریافت، حساب تازه‌ای برایش "
                 "ساخته می‌شود.",
            foreground=COLORS["warn"])

    def _balance_text(self, name: str, balance: int) -> str:
        if balance > 0:
            return (f"حساب «{name}»: {self.fmt.money_t(balance)} طلب ما — "
                    "با «تسویهٔ کامل حساب» همه‌اش دریافت می‌شود.")
        if balance < 0:
            return (f"حساب «{name}»: {self.fmt.money_t(-balance)} بستانکار "
                    "(به او بدهکاریم) — می‌شود مبلغی به حسابش اضافه کرد.")
        return f"حساب «{name}»: تسویه است."

    def _selected_customer(self) -> str:
        name = self.party_picker.text()
        if not name:
            warn(self, "مشتری انتخاب نشده",
                 "اول نام مشتری را در کادر «مشتری» بنویس و از فهرست انتخابش کن.")
            self.party_picker.focus_input()
        return name

    def receive_selected(self):
        name = self._selected_customer()
        if not name:
            return
        self.payment("in", party=name)

    def pay_selected(self):
        """پرداخت به مشتری: مبلغ از صندوق خارج و به حسابش اضافه (یا بستانکار) می‌شود."""
        name = self._selected_customer()
        if not name:
            return
        self.payment("out", party=name, party_kind="customer")

    def settle_selected(self):
        name = self._selected_customer()
        if not name:
            return
        balance = self.store.party_balance(name)
        if balance <= 0:
            info(self, "حسابی برای تسویه نیست",
                 f"حساب «{name}» " + ("تسویه است." if balance == 0 else
                                      "بستانکار است (ما به او بدهکاریم).") +
                 "\n\nبرای ثبت پرداخت به او از «افزودن مبلغ به حساب» استفاده کن.")
            return
        self.payment("in", party=name, amount=balance)

    def add_credit(self):
        """پرداخت به مشتری: پول از صندوق خارج و در حساب او ثبت می‌شود."""
        name = self._selected_customer()
        if not name:
            return
        dialog = PaymentDialog(self, self.store, self.fmt, direction="out", party=name,
                               party_kind="customer",
                               note="پرداخت به مشتری")
        if dialog.show():
            self.refresh()
            self.app.refresh_all()
            info(self, "ثبت شد",
                 f"مبلغ {self.fmt.money_t(dialog.result['amount'])} از صندوق پرداخت و "
                 f"به حساب «{dialog.result['party']}» اضافه شد.\n"
                 f"شمارهٔ سند: {dialog.result['invoice_no']}")

    # ------------------------------------------------------------------ کمکی
    def _schedule_date_refresh(self):
        if not getattr(self, "from_date", None) or not getattr(self, "to_date", None):
            return
        if not self.from_date.is_valid() or not self.to_date.is_valid():
            return
        start, end = self.from_date.get(), self.to_date.get()
        if start and end:
            from_iso = jalali.gregorian_str_of(*start)
            to_iso = jalali.gregorian_str_of(*end)
            if from_iso > to_iso:
                return
        if self._date_job:
            try:
                self.after_cancel(self._date_job)
            except tk.TclError:
                pass
        self._date_job = self.after(400, self._refresh_from_dates)

    def _refresh_from_dates(self):
        self._date_job = None
        if self.winfo_exists():
            self.refresh()

    def _range(self):
        self._invalid_range = False
        from_date = self.from_date.get()
        to_date = self.to_date.get()
        from_iso = jalali.gregorian_str_of(*from_date) if from_date else None
        to_iso = jalali.gregorian_str_of(*to_date) if to_date else None
        if from_iso and to_iso and from_iso > to_iso:
            self._invalid_range = True
            warn(self, "بازهٔ نامعتبر", "تاریخ شروع نباید بعد از تاریخ پایان باشد.")
            return None, None
        return from_iso, to_iso

    def clear_filters(self):
        self.from_date.clear()
        self.to_date.clear()
        self.search_entry.delete(0, "end")
        self.refresh()

    # ------------------------------------------------------------------ کارها
    def payment(self, direction: str, party: str = "", amount: int = 0,
                party_kind: Optional[str] = None):
        if not party:
            uses_customer = direction == "in" or party_kind == "customer"
            party = self.party_picker.text() if uses_customer else ""
        dialog = PaymentDialog(self, self.store, self.fmt, direction=direction,
                               party=party, amount=amount, party_kind=party_kind)
        if dialog.show():
            self.refresh()
            self.app.refresh_all()
            info(self, "ثبت شد",
                 f"{dialog.result['direction_label']} "
                 f"{self.fmt.money_t(dialog.result['amount'])} برای "
                 f"«{dialog.result['party']}» ثبت شد.\n"
                 f"شمارهٔ سند: {dialog.result['invoice_no']}")

    def manual(self, direction: str):
        dialog = PaymentDialog(self, self.store, self.fmt, direction=direction,
                               manual=True)
        if dialog.show():
            self.refresh()
            self.app.refresh_all()
            info(self, "ثبت شد",
                 f"{dialog.result['direction_label']} "
                 f"{self.fmt.money_t(dialog.result['amount'])} در صندوق ثبت شد.\n"
                 f"شمارهٔ سند: {dialog.result['invoice_no']}")

    def set_opening(self):
        if OpeningDialog(self, self.store, self.fmt).show():
            self.refresh()
            self.app.refresh_all()
            info(self, "ذخیره شد",
                 f"موجودی اولیهٔ صندوق روی {self.fmt.money_t(self.store.cash_opening())} "
                 "تنظیم شد.")

    # ------------------------------------------------------------------ ویرایش/حذف
    def edit_selected(self):
        row = self.tree.selected()
        if not row:
            warn(self, "گردشی انتخاب نشده", "اول یک سطر از دفتر صندوق را انتخاب کنید.")
            return
        self.edit_row(row)

    def edit_row(self, row: Dict[str, Any]):
        if not row:
            return
        kind = str(row.get("kind") or "")
        if kind == "payment":
            dialog = PaymentEditDialog(self, self.store, self.fmt,
                                       int(row["payment_id"]))
        else:
            dialog = CashRowDialog(self, self.store, self.fmt, int(row["cash_id"]))
        if dialog.show():
            self.refresh()
            self.app.refresh_all()
            info(self, "تغییر ذخیره شد",
                 "گردش صندوق اصلاح شد و ماندهٔ صندوق و حساب طرف حساب دوباره "
                 "محاسبه شد.")

    def delete_selected(self):
        row = self.tree.selected()
        if not row:
            warn(self, "گردشی انتخاب نشده", "اول یک سطر از دفتر صندوق را انتخاب کنید.")
            return
        kind = str(row.get("kind") or "")
        label = row.get("label") or ""
        description = row.get("description") or ""
        amount = int(row.get("amount") or 0)
        if not confirm(self, "حذف گردش صندوق",
                       f"{label} «{description}» به مبلغ {self.fmt.money_t(amount)} "
                       "حذف شود؟\n\nماندهٔ صندوق و حساب طرف حساب دوباره محاسبه "
                       "می‌شود.", ok_text="بله، حذف کن", danger=True):
            return
        try:
            if kind == "payment":
                self.store.delete_payment(int(row["payment_id"]))
            else:
                self.store.delete_cash_entry(int(row["cash_id"]))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.refresh()
        self.app.refresh_all()
        info(self, "حذف شد", "گردش انتخاب‌شده از دفتر صندوق حذف شد.")

    def export_csv(self):
        from_iso, to_iso = self._range()
        if self._invalid_range:
            return
        path = filedialog.asksaveasfilename(
            parent=self, title="خروجی دفتر صندوق", defaultextension=".csv",
            initialfile="دفتر-صندوق.csv",
            filetypes=[("CSV (اکسل)", "*.csv"), ("همهٔ فایل‌ها", "*.*")])
        if not path:
            return
        try:
            self.store.export_till_csv(path, from_iso, to_iso,
                                       self.search_entry.get().strip())
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    def print_book(self):
        try:
            printing.print_till(self.rows, self.summary, self.fmt, paper="A4",
                                store=getattr(self, "store", None))
        except Exception as exc:  # noqa: BLE001
            error(self, "چاپ ممکن نشد", str(exc))

    # ------------------------------------------------------------------ نمایش
    def refresh(self):
        if self._date_job:
            try:
                self.after_cancel(self._date_job)
            except tk.TclError:
                pass
            self._date_job = None
        from_iso, to_iso = self._range()
        if getattr(self, "_invalid_range", False):
            return
        summary = self.store.cash_summary(from_iso, to_iso)
        rows = self.store.cash_movements(from_iso=from_iso, to_iso=to_iso,
                                         text=self.search_entry.get().strip())
        self.summary = summary
        self.rows = rows
        tree_rows = []
        for index, row in enumerate(rows):
            amount = int(row["amount"])
            incoming = row["direction"] == "in"
            tree_rows.append({
                "__iid": f"{index}-{row.get('gdate')}-{row.get('payment_id') or row.get('cash_id')}",
                "kind": row.get("kind"),
                "payment_id": row.get("payment_id"),
                "cash_id": row.get("cash_id"),
                "gdate": row.get("gdate"),
                "date": self.fmt.date(row.get("jdate") or ""),
                "no": row.get("ref") or "—",
                "label": row.get("label") or "",
                "description": ((row.get("description") or "")
                                + (f" — {row['party']}" if row.get("party") else "")),
                "method": row.get("method") or "—",
                "in": self.fmt.money(amount) if incoming else "",
                "out": "" if incoming else self.fmt.money(amount),
                "balance": self.fmt.money(row.get("balance") or 0),
                "in_raw": amount if incoming else 0,
                "out_raw": 0 if incoming else amount,
                "balance_raw": int(row.get("balance") or 0),
                "__tags": ("in" if incoming else "out",),
            })
        self.tree.set_rows(tree_rows)
        balance = int(summary["balance"])
        self.stat_balance.set(
            self.fmt.money_t(balance),
            (f"موجودی اولیه {self.fmt.money_t(summary['opening'])} + "
             f"دریافت {self.fmt.money(summary['in_total'])} − "
             f"پرداخت {self.fmt.money(summary['out_total'])}"),
            COLORS["ok"] if balance >= 0 else COLORS["bad"])
        self.stat_in.set(self.fmt.money_t(summary["in_total"]),
                          f"امروز: {self.fmt.money_t(summary['today_in'])}",
                          COLORS["ok"] if summary["in_total"] else None)
        self.stat_out.set(self.fmt.money_t(summary["out_total"]),
                           f"امروز: {self.fmt.money_t(summary['today_out'])}",
                           COLORS["bad"] if summary["out_total"] else None)
        self.stat_credit.set(
            self.fmt.money_t(summary["receivables"] - summary["payables"]),
            (f"طلب از مشتریان {self.fmt.money(summary['receivables'])} — "
             f"بدهی به تأمین‌کنندگان {self.fmt.money(summary['payables'])}"),
            COLORS["ok"] if summary["receivables"] >= summary["payables"] else COLORS["bad"])
        self.footer_label.configure(
            text=(f"{self.fmt.qty(len(rows))} گردش   •   موجودی صندوق: "
                  f"{self.fmt.money_t(balance)}   •   دریافت: "
                  f"{self.fmt.money_t(summary['in_total'])}   •   پرداخت: "
                  f"{self.fmt.money_t(summary['out_total'])}"))
        if hasattr(self, "party_picker"):
            self.party_picker.reload()
            self._customer_changed(self.party_picker.selected)
