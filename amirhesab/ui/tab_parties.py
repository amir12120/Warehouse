"""صفحهٔ مشتریان و تأمین‌کنندگان + صورت‌حساب و ثبت دریافت/پرداخت.

ماندهٔ هر طرف حساب از فاکتورها و پرداخت‌ها ساخته می‌شود؛ پس با ویرایش یا حذف
فاکتور، مانده و صورت‌حساب خودبه‌خود درست می‌ماند.
"""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Any, Dict, List, Optional

from ..core import jalali, printing
from ..core.db import normalize_key
from ..core.services import (PAYMENT_METHODS, PARTY_KINDS, StoreError)
from .theme import COLORS, fonts
from .widgets import (Card, DateEntry, Dialog, MoneyEntry, PartyPicker, SortableTree,
                      StatCard, confirm, error, info, warn)

KIND_CHOICES = ((PARTY_KINDS["customer"], "customer"),
                (PARTY_KINDS["supplier"], "supplier"),
                (PARTY_KINDS["both"], "both"))
ONLY_CHOICES = (("همهٔ طرف حساب‌ها", None),
                ("فقط مشتریان", "customer"),
                ("فقط تأمین‌کنندگان", "supplier"),
                ("فقط بدهکاران به ما (طلب ما)", "receivable"),
                ("فقط بستانکاران ما (بدهی ما)", "payable"),
                ("تسویه‌شده‌ها", "settled"))


def _kind_key(label: str) -> str:
    for text, key in KIND_CHOICES:
        if text == label:
            return key
    return "both"


def _kind_label(key: str) -> str:
    for text, value in KIND_CHOICES:
        if value == key:
            return text
    return PARTY_KINDS.get(key, key)


class PartyFormDialog(Dialog):
    """ساخت یا ویرایش یک مشتری/تأمین‌کننده."""

    def __init__(self, parent, store, fmt, party: Optional[Dict[str, Any]] = None):
        super().__init__(parent, "ویرایش طرف حساب" if party else "افزودن طرف حساب",
                         width=560)
        self.store = store
        self.fmt = fmt
        self.party = party or {}

        row = ttk.Frame(self.body, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="نام:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.name_entry = tk.Entry(row, width=34, justify="right", font=fonts()["base"],
                                   bd=1, relief="solid", highlightthickness=0, bg="white")
        self.name_entry.pack(side="right", padx=(0, 14), ipady=3)
        ttk.Label(row, text="نوع:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.kind_combo = ttk.Combobox(row, values=[c[0] for c in KIND_CHOICES],
                                       state="readonly", width=22, justify="right")
        self.kind_combo.pack(side="right", ipady=3)

        row2 = ttk.Frame(self.body, style="Card.TFrame")
        row2.pack(fill="x", pady=(10, 0))
        ttk.Label(row2, text="تلفن:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.phone_entry = tk.Entry(row2, width=18, justify="right", font=fonts()["base"],
                                    bd=1, relief="solid", highlightthickness=0, bg="white")
        self.phone_entry.pack(side="right", padx=(0, 14), ipady=3)
        ttk.Label(row2, text="نشانی:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.address_entry = tk.Entry(row2, width=32, justify="right",
                                      font=fonts()["base"], bd=1, relief="solid",
                                      highlightthickness=0, bg="white")
        self.address_entry.pack(side="right", ipady=3)

        # گروه طرف حساب: برای دسته‌بندی مشتریان (همکار، عمده، فروشگاه زنجیره‌ای…)
        # و فیلتر/گزارش‌گیری همان گروه.
        row_group = ttk.Frame(self.body, style="Card.TFrame")
        row_group.pack(fill="x", pady=(10, 0))
        ttk.Label(row_group, text="گروه:", style="Field.TLabel").pack(
            side="right", padx=(0, 6))
        self.group_entry = tk.Entry(row_group, width=24, justify="right",
                                    font=fonts()["base"], bd=1, relief="solid",
                                    highlightthickness=0, bg="white")
        self.group_entry.pack(side="right", padx=(0, 10), ipady=3)
        ttk.Label(row_group, text="مثلاً «همکار» یا «عمده» — در فهرست و خروجی قابل فیلتر است",
                  style="CardMuted.TLabel").pack(side="right")

        row3 = ttk.Frame(self.body, style="Card.TFrame")
        row3.pack(fill="x", pady=(10, 0))
        ttk.Label(row3, text="ماندهٔ اولیه (تومان):", style="Field.TLabel").pack(
            side="right", padx=(0, 6))
        self.opening = MoneyEntry(row3, value=int(self.party.get("opening_balance") or 0),
                                  width=16)
        self.opening.pack(side="right", padx=(0, 10), ipady=3)
        ttk.Label(row3, text="مثبت = از او طلب داریم، منفی = به او بدهکاریم",
                  style="CardMuted.TLabel").pack(side="right")

        ttk.Label(self.body, text="یادداشت:", style="Field.TLabel").pack(
            anchor="e", pady=(10, 0))
        self.note_entry = tk.Entry(self.body, justify="right", font=fonts()["base"],
                                   bd=1, relief="solid", highlightthickness=0, bg="white")
        self.note_entry.pack(fill="x", ipady=3)

        self.name_entry.insert(0, self.party.get("name") or "")
        self.phone_entry.insert(0, self.party.get("phone") or "")
        self.address_entry.insert(0, self.party.get("address") or "")
        self.note_entry.insert(0, self.party.get("note") or "")
        self.group_entry.insert(0, self.party.get("party_group") or "")
        self.kind_combo.set(_kind_label(self.party.get("kind") or "both"))
        self.add_buttons(ok_text="💾 ذخیره", on_ok=self._save)
        self.focus_after(self.name_entry)

    def _save(self):
        name = self.name_entry.get().strip()
        if not name:
            warn(self, "نام خالی است", "نام طرف حساب را وارد کنید.")
            self.name_entry.focus_set()
            return
        try:
            result = self.store.save_party(
                name, kind=_kind_key(self.kind_combo.get()),
                phone=self.phone_entry.get(),
                address=self.address_entry.get(),
                note=self.note_entry.get(),
                opening_balance=self.opening.get_value(0) or 0,
                party_id=self.party.get("id"),
                party_group=self.group_entry.get())
        except StoreError as exc:
            error(self, "ذخیره نشد", str(exc))
            return
        self.result = result
        self.destroy()


class PaymentDialog(Dialog):
    """ثبت دریافت از مشتری، پرداخت به تأمین‌کننده یا واریز/برداشت صندوق.

    طرف حساب با تایپ بخشی از نامش انتخاب می‌شود (فهرست مشتریان هم‌نام باز
    می‌شود) و مبلغ می‌تواند بخشی از حساب، تمام حساب یا بیشتر از آن باشد.
    دریافت از طرف حساب، حسابش را بستانکار (کاهش بدهی) و پرداخت به او حسابش را
    بدهکار (افزایش بدهی) می‌کند؛ یعنی هر سند در جهت واقعی پول ثبت می‌شود.
    """

    def __init__(self, parent, store, fmt, direction: str = "in",
                 party: str = "", manual: bool = False, amount: int = 0,
                 note: str = "", party_kind: Optional[str] = None):
        self.direction = "in" if direction == "in" else "out"
        self.manual = manual
        # نوع طرف حساب: برای دریافت، مشتری و برای پرداخت، تأمین‌کننده (مگر آنکه
        # جایی مثل «پرداخت به مشتری» صریحاً مشتری خواسته باشد).
        self.party_kind = party_kind or ("customer" if self.direction == "in"
                                         else "supplier")
        if manual:
            title = "واریز به صندوق" if self.direction == "in" else "برداشت از صندوق"
        elif self.direction == "in":
            title = "دریافت از مشتری"
        elif self.party_kind == "customer":
            title = "پرداخت به مشتری"
        else:
            title = "پرداخت به تأمین‌کننده"
        super().__init__(parent, title, width=640)
        self.store = store
        self.fmt = fmt
        self.result = None
        self._invoice_map: Dict[str, Dict[str, Any]] = {}
        self._party_balance = 0

        top = ttk.Frame(self.body, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="تاریخ:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.date = DateEntry(top, width=13)
        self.date.pack(side="right", padx=(0, 16))
        ttk.Label(top, text="مبلغ (تومان):", style="Field.TLabel").pack(side="right",
                                                                      padx=(0, 6))
        self.amount = MoneyEntry(top, value=amount, width=18)
        self.amount.pack(side="right", ipady=3)
        if not manual:
            ttk.Button(top, text="تسویهٔ کامل حساب", command=self._fill_full
                       ).pack(side="right", padx=(8, 0))

        self.party_picker = None
        self.invoice_combo = None
        if not manual:
            ttk.Label(self.body, text="طرف حساب (بخشی از نام را بنویس):",
                      style="Field.TLabel").pack(anchor="e", pady=(10, 0))
            self.party_picker = PartyPicker(
                self.body, store, fmt, kind=self.party_kind,
                width=46, on_change=self._party_changed)
            self.party_picker.pack(anchor="e", fill="x", ipady=2)
            if party:
                self.party_picker.set_name(party)
            else:
                self.party_picker.focus_input()

            ttk.Label(self.body, text="تسویهٔ فاکتور (اختیاری):",
                      style="Field.TLabel").pack(anchor="e", pady=(10, 0))
            self.invoice_var = tk.StringVar(value="بدون فاکتور")
            self.invoice_combo = ttk.Combobox(
                self.body, textvariable=self.invoice_var, state="readonly",
                justify="right", width=46)
            self.invoice_combo.pack(anchor="e", ipady=3)
            self.invoice_combo.bind("<<ComboboxSelected>>",
                                    lambda e: self._invoice_changed())

            ttk.Label(self.body, text="روش پرداخت:", style="Field.TLabel").pack(
                anchor="e", pady=(10, 0))
            self.method_combo = ttk.Combobox(
                self.body, values=[v for v in PAYMENT_METHODS.values()],
                state="readonly", justify="right", width=26)
            self.method_combo.current(0)
            self.method_combo.pack(anchor="e", ipady=3)

        ttk.Label(self.body, text="توضیح:", style="Field.TLabel").pack(
            anchor="e", pady=(10, 0))
        self.note_entry = tk.Entry(self.body, justify="right", font=fonts()["base"],
                                   bd=1, relief="solid", highlightthickness=0, bg="white")
        self.note_entry.pack(fill="x", ipady=3)
        if note:
            self.note_entry.insert(0, note)

        self.hint = ttk.Label(self.body, text="", style="CardMuted.TLabel",
                              justify="right", wraplength=560)
        self.hint.pack(anchor="e", fill="x", pady=(8, 0))
        self.add_buttons(ok_text="💾 ثبت", on_ok=self._save)
        self.focus_after(self.amount)
        self._party_changed()

    # ------------------------------------------------------------------ کمکی
    def _party_name(self) -> str:
        if self.manual or self.party_picker is None:
            return ""
        return self.party_picker.text()

    def _settle_amount(self) -> int:
        """مبلغی که حساب را کامل تسویه می‌کند (یا ماندهٔ همین فاکتور)."""
        picked = self._invoice_map.get(self.invoice_var.get()) \
            if self.invoice_combo is not None else None
        if picked:
            return int(picked["remaining"])
        balance = self.store.party_balance(self._party_name())
        return max(balance, 0) if self.direction == "in" else max(-balance, 0)

    def _fill_full(self):
        value = self._settle_amount()
        if value > 0:
            self.amount.set_value(value)
        self._refresh_hint()

    def _party_changed(self, _party=None):
        if self.party_picker is None or self.invoice_combo is None:
            self._refresh_hint()
            return
        norm = normalize_key(self.party_picker.text())
        # مشتری فقط فاکتور فروشِ مانده‌دار دارد و پرداخت به او سند جدا می‌شود؛
        # نباید فاکتورهای خریدِ همنام (تأمین‌کننده) را نشان دهد.
        if self.direction == "in":
            invoice_kind = "sell" if self.party_kind != "supplier" else None
        elif self.party_kind == "customer":
            invoice_kind = None
        else:
            invoice_kind = "buy"
        invoices = ([] if invoice_kind is None else
                    [inv for inv in self.store.list_invoices(kind=invoice_kind, limit=500)
                     if normalize_key(inv.get("party") or "") == norm
                     and int(inv.get("remaining") or 0) > 0])
        self._invoice_map = {}
        values = ["بدون فاکتور"]
        for inv in invoices:
            remaining = int(inv.get("remaining") or 0)
            text = (f"{inv.get('invoice_no') or inv.get('id')} — مانده "
                    f"{self.fmt.money(remaining)}")
            self._invoice_map[text] = {"id": int(inv["id"]), "remaining": remaining}
            values.append(text)
        self.invoice_combo.configure(values=values)
        if self.invoice_var.get() not in values:
            self.invoice_var.set("بدون فاکتور")
        self._refresh_hint()

    def _invoice_changed(self):
        picked = self._invoice_map.get(self.invoice_var.get())
        # ماندهٔ فاکتور فقط وقتی پیشنهاد می‌شود که مبلغ هنوز خالی باشد؛ وگرنه
        # مبلغی که کاربر برای پرداخت جزئی تایپ کرده با ماندهٔ کامل فاکتور عوض
        # می‌شد و با یک کلیک کل حساب تسویه می‌شد.
        if picked and (self.amount.get_value(0) or 0) <= 0:
            self.amount.set_value(int(picked["remaining"]))
        self._refresh_hint()

    def _refresh_hint(self):
        if not self.winfo_exists():
            return
        if self.manual:
            self.hint.configure(
                text=(f"ماندهٔ فعلی صندوق: {self.fmt.money_t(self.store.cash_balance())}\n"
                      "این مبلغ در دفتر صندوق ثبت می‌شود."))
            return
        party = self._party_name()
        if not party:
            self.hint.configure(text="نام طرف حساب را انتخاب یا تایپ کنید.")
            return
        balance = self.store.party_balance(party)
        if balance > 0:
            status = f"از «{party}» {self.fmt.money_t(balance)} طلب داریم."
        elif balance < 0:
            status = f"به «{party}» {self.fmt.money_t(-balance)} بدهکاریم."
        else:
            status = f"حساب «{party}» تسویه است."
        picked = self._invoice_map.get(self.invoice_var.get())
        amount = self.amount.get_value(0) or 0
        extra = ""
        if picked:
            extra = (f"\nماندهٔ همین فاکتور: {self.fmt.money_t(picked['remaining'])} — "
                     "مبلغ بیشتر از مانده پذیرفته نمی‌شود.")
        elif amount > 0:
            settle = self._settle_amount()
            if amount > settle:
                if self.direction == "in":
                    extra = (f"\nمبلغ {self.fmt.money_t(amount - settle)} بیشتر از ماندهٔ "
                             "حساب است و به حسابش بستانکار (اعتبار) می‌شود.")
                else:
                    extra = (f"\nمبلغ {self.fmt.money_t(amount - settle)} بیشتر از ماندهٔ "
                             "حساب است و به بدهی حسابش اضافه می‌شود.")
            elif amount < settle:
                extra = (f"\nبخشی از حساب تسویه می‌شود؛ ماندهٔ بعد از این سند "
                         f"{self.fmt.money_t(settle - amount)}.")
            else:
                extra = "\nبا این مبلغ حساب کامل تسویه می‌شود."
        self.hint.configure(text=status + extra)

    # ------------------------------------------------------------------ ثبت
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
        party = self._party_name()
        if not self.manual and not party:
            warn(self, "طرف حساب انتخاب نشده", "نام مشتری یا تأمین‌کننده را وارد کنید.")
            return
        invoice = self._invoice_map.get(self.invoice_var.get()) if not self.manual else None
        method = "cash"
        if not self.manual:
            method = next((key for key, label in PAYMENT_METHODS.items()
                           if label == self.method_combo.get()), "cash")
        if self.manual:
            source = "deposit" if self.direction == "in" else "withdraw"
        elif self.direction == "in":
            source = "receive"
        elif self.party_kind == "customer":
            source = "pay_customer"
        else:
            source = "pay"
        try:
            self.result = self.store.add_payment(
                self.direction, amount, date[0], date[1], date[2],
                party=party, invoice_id=int(invoice["id"]) if invoice else None,
                method=method, note=self.note_entry.get().strip(), source=source,
                party_kind=self.party_kind if not self.manual else None)
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        self.destroy()


class StatementDialog(Dialog):
    """صورت‌حساب و گردش حساب یک طرف حساب با چاپ و خروجی فایل."""

    def __init__(self, parent, store, fmt, party_name: str):
        super().__init__(parent, f"صورت‌حساب — {party_name}", width=1100, height=690)
        self.store = store
        self.fmt = fmt
        self.party_name = party_name
        self.statement: Dict[str, Any] = {}
        self._date_job: Optional[str] = None
        # پنجرهٔ گردش حساب محتوای بلندی دارد (فهرست + اقلام + دکمه‌ها).
        # قابل تغییر اندازه باشد تا کاربر بتواند بزرگ‌ترش کند.
        self.resizable(True, True)
        self.minsize(min(940, max(self.winfo_screenwidth() - 40, 640)), 540)
        # نوار پایین (چاپ/ذخیره/CSV/بستن) اول جا می‌گیرد؛ وگرنه در ارتفاع
        # کم به یک خط نازک تبدیل می‌شود و دکمه‌ها کاملاً ناپدید می‌شوند.
        self.footer.pack_forget()
        self.footer.pack(side="bottom", fill="x", before=self.body)

        toolbar = ttk.Frame(self.body, style="Card.TFrame")
        toolbar.pack(fill="x", pady=(0, 8))
        ttk.Label(toolbar, text="از تاریخ:", style="Field.TLabel").pack(side="right",
                                                                     padx=(0, 4))
        self.from_date = DateEntry(toolbar, allow_empty=True, width=12,
                                   on_change=self._schedule_date_refresh,
                                   on_enter=self.refresh)
        self.from_date.clear()
        self.from_date.pack(side="right", padx=(0, 12))
        ttk.Label(toolbar, text="تا تاریخ:", style="Field.TLabel").pack(side="right",
                                                                     padx=(0, 4))
        self.to_date = DateEntry(toolbar, allow_empty=True, width=12,
                                 on_change=self._schedule_date_refresh,
                                 on_enter=self.refresh)
        self.to_date.clear()
        self.to_date.pack(side="right", padx=(0, 12))
        ttk.Button(toolbar, text="🔍 نمایش", style="Primary.TButton",
                   command=self.refresh).pack(side="right", padx=(0, 6))
        ttk.Button(toolbar, text="همهٔ گردش", command=self._clear_range).pack(side="right")

        self.party_label = ttk.Label(self.body, text="", style="Card.TLabel",
                                     justify="right", wraplength=960)
        self.party_label.pack(anchor="e", fill="x", pady=(0, 6))
        self.summary_label = ttk.Label(self.body, text="", style="CardMuted.TLabel",
                                       justify="right", wraplength=960)
        self.summary_label.pack(anchor="e", fill="x", pady=(0, 8))

        self.tree = SortableTree(self.body, columns=[
            {"key": "date", "title": "تاریخ", "width": 105, "anchor": "e"},
            {"key": "title", "title": "شرح", "width": 380, "anchor": "e"},
            {"key": "debit", "title": "بدهکار (طلب ما)", "width": 130, "anchor": "center",
             "sort": "debit_raw", "numeric": True},
            {"key": "credit", "title": "بستانکار (بدهی ما)", "width": 130,
             "anchor": "center", "sort": "credit_raw", "numeric": True},
            {"key": "balance", "title": "مانده", "width": 140, "anchor": "center",
             "sort": "balance_raw", "numeric": True},
            {"key": "note", "title": "توضیح", "width": 180, "anchor": "e"},
        ], height=9, on_select=self._show_row)
        self.tree.tree.tag_configure("debit", foreground=COLORS["ok"])
        self.tree.tree.tag_configure("credit", foreground=COLORS["bad"])

        # اقلام فاکتورِ انتخاب‌شده — بدون عوض کردن صفحه، جزئیات هر سند دیده می‌شود.
        # این قاب قبل از جدول pack می‌شود تا همیشه جای خودش را نگه دارد و
        # جدول (که کشسان است) فضای باقی‌مانده را پر کند.
        detail = ttk.Frame(self.body, style="Card.TFrame")
        detail.pack(side="bottom", fill="x", pady=(8, 0))
        self.detail_title = ttk.Label(detail, text="جزئیات سند انتخاب‌شده",
                                      style="Card.TLabel")
        self.detail_title.pack(anchor="e")
        self.detail_tree = ttk.Treeview(
            detail, columns=("name", "qty", "price", "total"), show="headings",
            height=3, selectmode="none")
        for key, text, width, anchor in (
                ("name", "کالا / شرح", 380, "e"),
                ("qty", "تعداد", 80, "center"),
                ("price", "قیمت واحد (تومان)", 150, "center"),
                ("total", "جمع (تومان)", 160, "center")):
            self.detail_tree.heading(key, text=text, anchor=anchor)
            self.detail_tree.column(key, width=width, anchor=anchor, stretch=False)
        self.detail_tree.pack(fill="x", pady=(4, 0))
        self.detail_label = ttk.Label(detail, text="", style="CardMuted.TLabel",
                                       justify="right", wraplength=1000)
        self.detail_label.pack(anchor="e", fill="x", pady=(4, 0))
        self.tree.pack(fill="both", expand=True)

        ttk.Button(self.footer, text="🖶 چاپ", style="Primary.TButton",
                   command=self.print_statement).pack(side="left", padx=(6, 0))
        ttk.Button(self.footer, text="💾 ذخیرهٔ فایل HTML",
                   command=self.save_html).pack(side="left", padx=(6, 0))
        ttk.Button(self.footer, text="⬇️ خروجی CSV",
                   command=self.save_csv).pack(side="left", padx=(6, 0))
        ttk.Button(self.footer, text="💵 ثبت دریافت/پرداخت",
                   command=self.add_payment).pack(side="left", padx=(6, 0))
        self.add_buttons(ok_text="بستن", cancel_text=None)
        self.after(100, self.refresh)

    def _iso(self, date_tuple) -> Optional[str]:
        if not date_tuple:
            return None
        return jalali.gregorian_str_of(*date_tuple)

    def _schedule_date_refresh(self):
        """بعد از تایپ/انتخاب تاریخ، کمی صبر کن و خودکار همان بازه را نشان بده.

        بدون این، کاربر تاریخ را داخل کادر می‌نوشت و چون دکمهٔ «نمایش» را نمی‌زد،
        فکر می‌کرد جست‌وجو کار نمی‌کند. بازهٔ ناقص یا برعکس را خودکار اجرا
        نمی‌کنیم تا وسط تایپ پیام «بازهٔ نامعتبر» ظاهر نشود.
        """
        # هنگام ساخت پنجره، پاک‌کردن کادر اول قبل از ساخته‌شدن کادر دوم
        # on_change را صدا می‌زند؛ آن لحظه هنوز کادر «تا تاریخ» وجود ندارد.
        if not getattr(self, "from_date", None) or not getattr(self, "to_date", None):
            return
        if not self.from_date.is_valid() or not self.to_date.is_valid():
            return
        start, end = self.from_date.get(), self.to_date.get()
        if start and end and self._iso(start) > self._iso(end):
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

    def _clear_range(self):
        self.from_date.clear()
        self.to_date.clear()
        self.refresh()

    def refresh(self):
        if self._date_job:
            try:
                self.after_cancel(self._date_job)
            except tk.TclError:
                pass
            self._date_job = None
        from_iso = self._iso(self.from_date.get())
        to_iso = self._iso(self.to_date.get())
        if from_iso and to_iso and from_iso > to_iso:
            warn(self, "بازهٔ نامعتبر", "تاریخ شروع نباید بعد از تاریخ پایان باشد.")
            return
        self.statement = self.store.party_ledger(self.party_name, from_iso, to_iso)
        party = self.statement.get("party") or {}
        info_text = (f"{party.get('name') or self.party_name}   •   "
                     f"{party.get('kind_label') or 'طرف حساب'}")
        for key, label in (("phone", "تلفن"), ("address", "نشانی")):
            if party.get(key):
                info_text += f"   •   {label}: {party[key]}"
        self.party_label.configure(text=info_text)
        closing = int(self.statement.get("closing") or 0)
        color = COLORS["ok"] if closing > 0 else (COLORS["bad"] if closing < 0 else COLORS["muted"])
        status = printing.statement_status_text(
            str(party.get("name") or self.party_name), closing)
        credit_label, debit_label = printing.statement_flow_labels(
            str(party.get("kind") or ""))
        self.summary_label.configure(
            text=(f"ماندهٔ قبل از بازه: {self.fmt.money_t(self.statement.get('opening', 0))}   •   "
                  f"جمع فاکتورها: {self.fmt.money_t(self.statement.get('invoice_total', 0))}   •   "
                  f"جمع خدمات: {self.fmt.money_t(self.statement.get('service_total', 0))}   •   "
                  f"{credit_label}: {self.fmt.money_t(self.statement.get('receipt_total', 0))}   •   "
                  f"{debit_label}: {self.fmt.money_t(self.statement.get('payment_total', 0))}\n"
                  f"جمع کل: {self.fmt.money_t(closing)} — {status}"),
            foreground=color)
        rows = []
        for index, row in enumerate(self.statement.get("rows") or []):
            debit = int(row.get("debit") or 0)
            credit = int(row.get("credit") or 0)
            rows.append({
                "__iid": f"{row.get('gdate')}-{row.get('kind')}-{index}",
                "kind": row.get("kind") or "",
                "date": self.fmt.date(row.get("jdate") or ""),
                "title": row.get("title") or "",
                "debit": self.fmt.money(debit) if debit else "",
                "credit": self.fmt.money(credit) if credit else "",
                "balance": self.fmt.money(row.get("balance") or 0),
                "note": row.get("note") or "",
                "ref": row.get("ref") or "",
                "items": row.get("items") or [],
                "discount": int(row.get("discount") or 0),
                "shipping": int(row.get("shipping") or 0),
                "paid": int(row.get("paid") or 0),
                "debit_raw": debit, "credit_raw": credit,
                "balance_raw": int(row.get("balance") or 0),
                "__tags": ("debit" if debit else "credit",) if (debit or credit) else (),
            })
        self.tree.set_rows(rows)
        self.detail_tree.delete(*self.detail_tree.get_children())
        self.detail_title.configure(text="جزئیات سند انتخاب‌شده")
        self.detail_label.configure(text="")
        # اولین سندِ دارای اقلام را خودکار انتخاب کن تا جزئیات فاکتور از همان
        # لحظهٔ باز شدن پنجره دیده شود، نه بعد از یک کلیک اضافی.
        for iid in self.tree.tree.get_children():
            raw = self.tree._raw.get(iid) or {}
            if raw.get("items"):
                self.tree.tree.selection_set(iid)
                self.tree.tree.see(iid)
                self._show_row(raw)
                break

    def _show_row(self, row: Dict[str, Any]):
        """اقلام فاکتور یا جزئیات سند انتخاب‌شده را پایین گردش حساب نشان می‌دهد."""
        if not row or not self.winfo_exists():
            return
        kind = str(row.get("kind") or "")
        self.detail_tree.delete(*self.detail_tree.get_children())
        items = row.get("items") or []
        if items:
            self.detail_title.configure(text=f"اقلام {row.get('title') or 'فاکتور'}")
            for item in items:
                self.detail_tree.insert("", "end", values=(
                    item.get("product_name") or "",
                    self.fmt.qty(item.get("qty") or 0),
                    self.fmt.money(item.get("unit_price") or 0),
                    self.fmt.money(item.get("total") or 0)))
            bits = [f"جمع اقلام: "
                    f"{self.fmt.money_t(sum(int(i.get('total') or 0) for i in items))}"]
            if int(row.get("discount") or 0):
                bits.append(f"تخفیف: {self.fmt.money_t(row['discount'])}")
            if int(row.get("shipping") or 0):
                bits.append(f"هزینهٔ ارسال: {self.fmt.money_t(row['shipping'])}")
            # مبلغ خام را بخوان؛ فیلد debit/credit برای نمایش قالب‌بندی شده
            # است و تبدیل دوبارهٔ آن به int («۱۰,۰۰۰») خطا می‌داد.
            invoice_total = (int(row.get("debit_raw") or 0)
                             or int(row.get("credit_raw") or 0))
            bits.append(f"جمع فاکتور: {self.fmt.money_t(invoice_total)}")
            if row.get("note"):
                bits.append(f"توضیح: {row['note']}")
            self.detail_label.configure(text="   •   ".join(bits))
            return
        if kind == "service":
            amount = int(row.get("debit_raw") or 0)
            received = int(row.get("credit_raw") or 0)
            self.detail_title.configure(text="جزئیات خدمت")
            self.detail_tree.insert("", "end", values=(
                row.get("title") or "خدمت", "", self.fmt.money(received),
                self.fmt.money(amount)))
            self.detail_label.configure(
                text=(f"شمارهٔ سند: {row.get('ref') or '—'}   •   "
                      f"دریافتی نقدی: {self.fmt.money_t(received)}   •   "
                      f"مانده روی حساب: "
                      f"{self.fmt.money_t(max(amount - received, 0))}"
                      + (f"   •   {row['note']}" if row.get("note") else "")))
            return
        self.detail_title.configure(text="جزئیات گردش")
        incoming = int(row.get("credit_raw") or 0) > 0
        amount = (int(row.get("credit_raw") or 0) if incoming
                  else int(row.get("debit_raw") or 0))
        text = (f"{'دریافت' if incoming else 'پرداخت'}: {self.fmt.money_t(amount)}"
                + (f"   •   شمارهٔ سند: {row.get('ref')}" if row.get("ref") else "")
                + (f"   •   {row['note']}" if row.get("note") else ""))
        self.detail_label.configure(text=text)

    def _paper(self) -> str:
        return "A4"

    def print_statement(self):
        try:
            printing.print_statement(self.statement, self.store, self.fmt,
                                     paper=self._paper())
        except Exception as exc:  # noqa: BLE001
            error(self, "چاپ ممکن نشد", str(exc))

    def save_html(self):
        path = filedialog.asksaveasfilename(
            parent=self, title="ذخیرهٔ صورت‌حساب", defaultextension=".html",
            initialfile=f"صورت‌حساب-{self.party_name}.html",
            filetypes=[("صفحهٔ HTML", "*.html"), ("همهٔ فایل‌ها", "*.*")])
        if not path:
            return
        try:
            printing.save_statement_html(path, self.statement, self.store, self.fmt)
        except OSError as exc:
            error(self, "ذخیره نشد", str(exc))
            return
        info(self, "ذخیره شد", f"فایل صورت‌حساب ذخیره شد:\n{path}")

    def save_csv(self):
        path = filedialog.asksaveasfilename(
            parent=self, title="خروجی CSV صورت‌حساب", defaultextension=".csv",
            initialfile=f"صورت‌حساب-{self.party_name}.csv",
            filetypes=[("CSV (اکسل)", "*.csv"), ("همهٔ فایل‌ها", "*.*")])
        if not path:
            return
        try:
            self.store.export_statement_csv(path, self.statement)
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    def add_payment(self):
        party = self.statement.get("party") or {}
        balance = int(self.statement.get("closing") or 0)
        kind = str(party.get("kind") or "both")
        if kind == "supplier":
            direction = "out"
            party_kind = "supplier"
        elif kind == "customer":
            # مشتری بدهکار → دریافت؛ مشتری بستانکار → پرداخت به همان مشتری
            # (نه «پرداخت به تأمین‌کننده»).
            direction = "in" if balance >= 0 else "out"
            party_kind = "customer"
        else:
            direction = "in" if balance >= 0 else "out"
            party_kind = "customer"
        dialog = PaymentDialog(self, self.store, self.fmt, direction=direction,
                               party=self.party_name, party_kind=party_kind)
        if dialog.show():
            self.refresh()


class DebtReminderDialog(Dialog):
    """یادآوری بدهی مشتریان با پیام آماده (پیامک / واتساپ / کپی)."""

    def __init__(self, parent, store, fmt):
        super().__init__(parent, "یادآوری بدهی مشتریان", width=900)
        self.store = store
        self.fmt = fmt
        self.rows = store.debt_reminders()
        ttk.Label(self.body,
                  text=("مشتریان بدهکار بر اساس قدیمی‌ترین گردش. یک سطر را انتخاب کن و "
                        "پیام آماده را بفرست. متن پیام شامل نام فروشگاه، مبلغ و درخواست "
                        "تسویه است."),
                  style="CardMuted.TLabel", justify="right", wraplength=820).pack(
            anchor="e", fill="x")
        ttk.Label(self.body,
                  text=(f"{fmt.qty(len(self.rows))} مشتری بدهکار   •   جمع طلب: "
                        f"{fmt.money_t(sum(int(r['balance']) for r in self.rows))}"),
                  style="CardTitle.TLabel").pack(anchor="e", pady=(8, 4))

        self.tree = SortableTree(self.body, [
            {"key": "name", "title": "مشتری", "width": 190, "anchor": "e"},
            {"key": "phone", "title": "تلفن", "width": 120, "anchor": "center"},
            {"key": "balance", "title": "مانده", "width": 130, "anchor": "center",
             "sort": "balance_raw", "numeric": True},
            {"key": "last", "title": "آخرین گردش", "width": 105, "anchor": "center"},
            {"key": "days", "title": "روز از آخرین گردش", "width": 120, "anchor": "center",
             "sort": "days_raw", "numeric": True},
        ], height=10)
        self.tree.pack(fill="both", expand=True, pady=(4, 0))
        self.tree.set_rows([{
            "__iid": r["norm"],
            "name": r["name"],
            "phone": r.get("phone") or "—",
            "balance": fmt.money(r["balance"]),
            "last": fmt.date(r.get("last_jdate") or "") or "—",
            "days": fmt.qty(r.get("days_since") or 0),
            "balance_raw": r["balance"], "days_raw": r.get("days_since") or 0,
        } for r in self.rows])
        self.tree.tree.tag_configure("old", foreground=COLORS["bad"])

        actions = ttk.Frame(self.body, style="Card.TFrame")
        actions.pack(fill="x", pady=(8, 0))
        ttk.Button(actions, text="💬 واتساپ", style="Primary.TButton",
                   command=self._whatsapp).pack(side="right")
        ttk.Button(actions, text="✉️ پیامک", command=self._sms).pack(side="right", padx=6)
        ttk.Button(actions, text="📋 کپی متن پیام", command=self._copy).pack(side="right")
        ttk.Button(actions, text="📄 صورت‌حساب", command=self._statement).pack(
            side="left")
        self.add_buttons(ok_text="بستن", cancel_text=None)

    def _selected_row(self):
        row = self.tree.selected()
        if not row:
            warn(self, "مشتری انتخاب نشده", "اول یک مشتری را از فهرست انتخاب کن.")
            return None
        return next((r for r in self.rows if r["norm"] == row["__iid"]), None)

    @staticmethod
    def _wa(phone: str) -> str:
        digits = "".join(ch for ch in str(phone) if ch.isdigit())
        if digits.startswith("0098"):
            digits = digits[4:]
            return "98" + digits
        if digits.startswith("0"):
            return "98" + digits[1:]
        if digits.startswith("9") and len(digits) == 10:
            return "98" + digits
        return digits

    def _whatsapp(self):
        import webbrowser
        from urllib.parse import quote
        row = self._selected_row()
        if not row:
            return
        if not row.get("phone"):
            warn(self, "شماره ثبت نشده",
                 "برای این مشتری شماره‌ای ثبت نشده است؛ اول در فرم ویرایش طرف "
                 "حساب شماره‌اش را وارد کن.")
            return
        webbrowser.open(f"https://wa.me/{self._wa(row['phone'])}?text={quote(row['message'])}")

    def _sms(self):
        import webbrowser
        from urllib.parse import quote
        row = self._selected_row()
        if not row:
            return
        if not row.get("phone"):
            warn(self, "شماره ثبت نشده", "اول شمارهٔ این مشتری را ثبت کن.")
            return
        phone = "".join(ch for ch in str(row["phone"]) if ch.isdigit())
        opened = webbrowser.open(f"sms:{phone}?body={quote(row['message'])}")
        if not opened:
            self._copy()
            info(self, "متن پیام آماده است",
                 "برنامهٔ پیامک پیش‌فرض باز نشد؛ متن در حافظه کپی شد.\n\n" + row["message"])

    def _copy(self):
        row = self._selected_row()
        if not row:
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(row["message"])
        except Exception:
            pass
        info(self, "کپی شد", "متن یادآوری در حافظه کپی شد؛ می‌توانی در پیامک یا "
                            "واتساپ بچسبانی.\n\n" + row["message"])

    def _statement(self):
        row = self._selected_row()
        if not row:
            return
        parent = self.parent
        self.destroy()
        StatementDialog(parent, self.store, self.fmt, row["name"]).show()


class PartiesTab(ttk.Frame):
    """فهرست مشتریان/تأمین‌کنندگان با مانده و دسترسی به صورت‌حساب."""

    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self.rows: List[Dict[str, Any]] = []

        bar = Card(self, "حساب مشتریان و تأمین‌کنندگان")
        bar.pack(fill="x")
        actions = ttk.Frame(bar.body, style="Card.TFrame")
        actions.pack(fill="x")
        ttk.Button(actions, text="➕ طرف حساب جدید", style="Primary.TButton",
                   command=self.add_party).pack(side="right")
        ttk.Button(actions, text="✏️ ویرایش", command=self.edit_party
                   ).pack(side="right", padx=6)
        ttk.Button(actions, text="📄 صورت‌حساب و گردش", command=self.statement
                   ).pack(side="right", padx=6)
        ttk.Button(actions, text="🔔 یادآوری بدهی‌ها", command=self.remind_debts
                   ).pack(side="right", padx=6)
        ttk.Button(actions, text="💵 دریافت از مشتری",
                   command=lambda: self.payment("in")).pack(side="right", padx=6)
        ttk.Button(actions, text="💸 پرداخت به تأمین‌کننده",
                   command=lambda: self.payment("out")).pack(side="right", padx=6)
        ttk.Button(actions, text="💼 صندوق", command=lambda: self.app.select_tab("till")
                   ).pack(side="left")
        ttk.Button(actions, text="🖶 چاپ فهرست", command=self.print_list
                   ).pack(side="left", padx=6)
        ttk.Button(actions, text="⬇️ خروجی CSV", command=self.export_csv
                   ).pack(side="left", padx=6)

        stats = ttk.Frame(self, style="TFrame")
        stats.pack(fill="x", pady=(10, 0))
        self.stat_receivable = StatCard(stats, "طلب از مشتریان")
        self.stat_payable = StatCard(stats, "بدهی به تأمین‌کنندگان")
        self.stat_net = StatCard(stats, "خالص حساب طرف حساب‌ها")
        self.stat_count = StatCard(stats, "تعداد طرف حساب")
        for card in (self.stat_receivable, self.stat_payable, self.stat_net,
                     self.stat_count):
            card.pack(side="right", fill="x", expand=True, padx=5)

        filters = ttk.Frame(self, style="TFrame")
        filters.pack(fill="x", pady=(10, 0))
        ttk.Label(filters, text="نمایش:", style="TLabel").pack(side="right", padx=(0, 4))
        self.only_var = tk.StringVar(value=ONLY_CHOICES[0][0])
        self.only_combo = ttk.Combobox(filters, textvariable=self.only_var,
                                       values=[c[0] for c in ONLY_CHOICES],
                                       state="readonly", width=27, justify="right")
        self.only_combo.pack(side="right", padx=(0, 12))
        self.only_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Label(filters, text="گروه:", style="TLabel").pack(side="right", padx=(0, 4))
        self.group_var = tk.StringVar(value="همهٔ گروه‌ها")
        self.group_combo = ttk.Combobox(filters, textvariable=self.group_var,
                                        values=["همهٔ گروه‌ها"], state="readonly",
                                        width=16, justify="right")
        self.group_combo.pack(side="right", padx=(0, 12))
        self.group_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh())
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

        card = Card(self, "ماندهٔ حساب‌ها (روی هر سطر دوبار کلیک کن تا صورت‌حساب باز شود)")
        card.pack(fill="both", expand=True, pady=(10, 0))
        columns = [
            {"key": "name", "title": "نام طرف حساب", "width": 230, "anchor": "e"},
            {"key": "kind", "title": "نوع", "width": 140, "anchor": "center"},
            {"key": "phone", "title": "تلفن", "width": 115, "anchor": "center"},
            {"key": "group", "title": "گروه", "width": 115, "anchor": "e"},
            {"key": "count", "title": "تعداد سند", "width": 85, "anchor": "center",
             "sort": "count_raw", "numeric": True},
            {"key": "last", "title": "آخرین گردش", "width": 105, "anchor": "center"},
            {"key": "balance", "title": "مانده (مثبت = طلب ما)", "width": 160,
             "anchor": "center", "sort": "balance_raw", "numeric": True},
            {"key": "status", "title": "وضعیت", "width": 130, "anchor": "center"},
        ]
        self.tree = SortableTree(card.body, columns, height=12,
                                 on_double=lambda row: self.statement(row))
        self.tree.pack(fill="both", expand=True)
        self.tree.tree.tag_configure("receivable", foreground=COLORS["ok"])
        self.tree.tree.tag_configure("payable", foreground=COLORS["bad"])
        self.tree.tree.tag_configure("settled", foreground=COLORS["muted"])

        self.footer_label = ttk.Label(card.body, text="", style="CardMuted.TLabel")
        self.footer_label.pack(anchor="e", pady=(8, 0))
        self.refresh()

    # ------------------------------------------------------------------ کمک
    def _selected(self):
        return self.tree.selected()

    def _selected_name(self) -> str:
        row = self._selected()
        return str(row.get("name") or "") if row else ""

    def clear_filters(self):
        self.only_var.set(ONLY_CHOICES[0][0])
        self.group_var.set("همهٔ گروه‌ها")
        self.search_entry.delete(0, "end")
        self.refresh()

    # ------------------------------------------------------------------ کارها
    def add_party(self):
        dialog = PartyFormDialog(self, self.store, self.fmt)
        if dialog.show():
            self.refresh()
            self.app.refresh_all()
            info(self, "ثبت شد", f"طرف حساب «{dialog.result.get('name')}» ثبت شد.")

    def edit_party(self):
        row = self._selected()
        if not row:
            warn(self, "انتخاب نشده", "اول یک طرف حساب را از فهرست انتخاب کنید.")
            return
        party = self.store.party(int(row["party_id"])) if row.get("party_id") else None
        if not party:
            party = {"id": None, "name": row["name"], "kind": row.get("kind", "both"),
                     "phone": row.get("phone", ""), "address": row.get("address", ""),
                     "note": row.get("note", ""), "opening_balance": row.get("opening_balance", 0)}
        dialog = PartyFormDialog(self, self.store, self.fmt, party if party.get("id") else None)
        if not party.get("id"):
            # طرف حساب ساخته‌شده از سند قدیمی؛ با ذخیره، رکورد کامل می‌شود.
            dialog.name_entry.delete(0, "end")
            dialog.name_entry.insert(0, party["name"])
            dialog.kind_combo.set(_kind_label(party["kind"]))
            dialog.phone_entry.insert(0, party.get("phone") or "")
            dialog.address_entry.insert(0, party.get("address") or "")
            dialog.opening.set_value(int(party.get("opening_balance") or 0))
        if dialog.show():
            self.refresh()
            self.app.refresh_all()

    def statement(self, row=None):
        row = row or self._selected()
        if not row:
            warn(self, "انتخاب نشده", "اول یک طرف حساب را از فهرست انتخاب کنید.")
            return
        dialog = StatementDialog(self, self.store, self.fmt, str(row["name"]))
        dialog.show()
        self.refresh()

    def payment(self, direction: str):
        row = self._selected()
        party = str(row.get("name") or "") if row else ""
        if not party:
            warn(self, "انتخاب نشده",
                 "اول طرف حساب را انتخاب کنید تا دریافت/پرداخت به حساب او ثبت شود.")
            return
        dialog = PaymentDialog(self, self.store, self.fmt, direction=direction,
                               party=party)
        if dialog.show():
            self.refresh()
            self.app.refresh_all()
            info(self, "ثبت شد",
                 f"{dialog.result['direction_label']} {self.fmt.money_t(dialog.result['amount'])} "
                 f"برای «{dialog.result['party']}» ثبت شد.\n"
                 f"شمارهٔ سند: {dialog.result['invoice_no']}")

    def remind_debts(self):
        """فهرست بدهکاران با متن آمادهٔ پیامک/واتساپ برای یادآوری."""
        dialog = DebtReminderDialog(self, self.store, self.fmt)
        dialog.show()

    def export_csv(self):
        path = filedialog.asksaveasfilename(
            parent=self, title="خروجی حساب طرف حساب‌ها", defaultextension=".csv",
            initialfile="حساب-مشتریان-و-تأمین‌کنندگان.csv",
            filetypes=[("CSV (اکسل)", "*.csv"), ("همهٔ فایل‌ها", "*.*")])
        if not path:
            return
        try:
            self.store.export_parties_csv(path, self.rows)
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    def print_list(self):
        try:
            printing.print_party_list(self.rows, self.fmt, paper="A4",
                                      store=getattr(self, "store", None))
        except Exception as exc:  # noqa: BLE001
            error(self, "چاپ ممکن نشد", str(exc))

    # ------------------------------------------------------------------ نمایش
    def refresh(self):
        label = self.only_var.get()
        only = next((value for text, value in ONLY_CHOICES if text == label), None)
        kind = only if only in ("customer", "supplier") else None
        only_filter = only if only in ("receivable", "payable", "settled") else None
        groups = self.store.party_groups()
        group_values = ["همهٔ گروه‌ها"] + groups
        self.group_combo.configure(values=group_values)
        if self.group_var.get() not in group_values:
            self.group_var.set("همهٔ گروه‌ها")
        chosen_group = self.group_var.get()
        rows = self.store.party_balances(kind=kind, text=self.search_entry.get().strip(),
                                         only=only_filter)
        # گروه در party_balances نیست؛ از رکورد خود طرف حساب خوانده می‌شود.
        group_of = {str(p.get("norm")): str(p.get("party_group") or "")
                    for p in self.store.parties(include_archived=True)}
        for row in rows:
            row["party_group"] = group_of.get(str(row.get("norm")), "")
        if chosen_group and chosen_group != "همهٔ گروه‌ها":
            rows = [r for r in rows if r["party_group"] == chosen_group]
        self.rows = rows
        tree_rows = []
        receivable = 0
        payable = 0
        for row in rows:
            balance = int(row["balance"])
            if balance > 0:
                receivable += balance
                status = "از او طلب داریم"
                tag = "receivable"
            elif balance < 0:
                payable += -balance
                status = "به او بدهکاریم"
                tag = "payable"
            else:
                status = "تسویه"
                tag = "settled"
            tree_rows.append({
                "__iid": row["norm"],
                "name": row["name"],
                "kind": row["kind_label"],
                "phone": row.get("phone") or "—",
                "group": row.get("party_group") or "—",
                "count": self.fmt.qty(int(row["invoice_count"]) + int(row["payment_count"])),
                "last": self.fmt.date(row.get("last_jdate") or "") or "—",
                "balance": self.fmt.signed_money(balance),
                "status": status,
                "count_raw": int(row["invoice_count"]) + int(row["payment_count"]),
                "balance_raw": balance,
                "__tags": (tag,),
            })
        self.tree.set_rows(tree_rows)
        total_net = receivable - payable
        self.stat_receivable.set(self.fmt.money_t(receivable),
                                  f"{self.fmt.qty(sum(1 for r in rows if int(r['balance']) > 0))} حساب بدهکار",
                                  COLORS["ok"] if receivable else None)
        self.stat_payable.set(self.fmt.money_t(payable),
                               f"{self.fmt.qty(sum(1 for r in rows if int(r['balance']) < 0))} حساب بستانکار",
                               COLORS["bad"] if payable else None)
        self.stat_net.set(self.fmt.money_t(total_net),
                           "طلب − بدهی",
                           COLORS["ok"] if total_net >= 0 else COLORS["bad"])
        self.stat_count.set(self.fmt.qty(len(rows)), "طرف حساب در این نمایش")
        self.footer_label.configure(
            text=(f"{self.fmt.qty(len(rows))} طرف حساب   •   "
                  f"طلب از مشتریان: {self.fmt.money_t(receivable)}   •   "
                  f"بدهی به تأمین‌کنندگان: {self.fmt.money_t(payable)}"))
