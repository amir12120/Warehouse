"""تب «خدمات و هزینه‌ها».

اینجا چیزهایی ثبت می‌شود که کالایی رد و بدل نمی‌شود:
- هزینه‌ها (اجاره، آب و برق، تلفن، حقوق، حمل و نقل، …) → از سود همان ماه کم می‌شوند.
- خدمات (تعمیر گوشی، نصب نرم‌افزار، مشاوره، …) → به درآمد همان ماه اضافه می‌شوند.

سود خالص هر ماه = سود فروش کالا + درآمد خدمات − هزینه‌ها
"""

from __future__ import annotations

import datetime as _dt
import tkinter as tk
from tkinter import filedialog, ttk
from typing import Any, Dict, List, Optional, Tuple

from ..core import jalali
from ..core.services import StoreError, categories_for
from .theme import COLORS, fonts
from .widgets import (Card, DateEntry, MoneyEntry, PartyPicker, SortableTree, StatCard,
                      confirm, error, info, warn)

KIND_OPTIONS = ("هزینه (پول خارج‌شده، از سود ماه کم می‌شود)",
                "خدمت (درآمد بدون کالا، به سود ماه اضافه می‌شود)")

ALL_YEARS = "همه سال‌ها"
ALL_MONTHS = "همه ماه‌ها"


class CashTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self.editing_id: Optional[int] = None
        self._entries: List[Dict[str, Any]] = []

        self._build_form()
        self._build_totals()
        self._build_list()
        self.refresh()

    # ------------------------------------------------------------------ ساخت
    def _build_form(self):
        card = Card(self, "ثبت هزینه یا خدمت")
        card.pack(fill="x")
        body = card.body

        top = ttk.Frame(body, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="نوع ثبت:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.kind_combo = ttk.Combobox(top, values=list(KIND_OPTIONS), state="readonly",
                                      width=44, justify="right")
        self.kind_combo.current(0)
        self.kind_combo.pack(side="right", padx=(0, 14))
        self.kind_combo.bind("<<ComboboxSelected>>", lambda e: self._kind_changed())

        ttk.Label(top, text="تاریخ:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.date = DateEntry(top, width=13)
        self.date.pack(side="right", padx=(0, 14))

        self.amount_label = ttk.Label(top, text="مبلغ هزینه (تومان):",
                                      style="Field.TLabel")
        self.amount_label.pack(side="right", padx=(0, 4))
        self.amount = MoneyEntry(top, value=0, width=15, on_enter=self.save)
        self.amount.pack(side="right", padx=(0, 14), ipady=3)

        mid = ttk.Frame(body, style="Card.TFrame")
        mid.pack(fill="x", pady=(10, 0))
        ttk.Label(mid, text="عنوان / شرح:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.title_entry = tk.Entry(mid, width=34, justify="right", font=fonts()["base"],
                                    bd=1, relief="solid", highlightthickness=0, bg="white")
        self.title_entry.pack(side="right", padx=(0, 14), ipady=3)
        self.title_entry.bind("<Return>", lambda e: self.amount.focus_set())

        ttk.Label(mid, text="دسته:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.category = ttk.Combobox(mid, values=list(categories_for("expense")),
                                     width=22, justify="right")
        self.category.pack(side="right", padx=(0, 14))
        self.category.bind("<Return>", lambda e: self.amount.focus_set())

        # طرف حساب با فهرست زنده: با نوشتن بخشی از نام، همهٔ مشتریان و
        # تأمین‌کنندگان هم‌نام با ماندهٔ حسابشان باز می‌شوند تا خدمت به حساب
        # همان شخص بخورد (نه یک نام تازه و جدا).
        party_box = ttk.Frame(mid, style="Card.TFrame")
        party_box.pack(side="right", padx=(0, 14))
        ttk.Label(party_box, text="طرف حساب (مشتری / تأمین‌کننده):",
                  style="Field.TLabel").pack(anchor="e")
        self.party_picker = PartyPicker(party_box, self.store, self.fmt, kind=None,
                                        width=24, on_change=self._party_changed,
                                        show_all=True)
        self.party_picker.pack(fill="x", pady=(2, 0))
        self.party_entry = self.party_picker.entry

        # برای خدمت: هر چه نقداً دریافت شده اینجا می‌آید و باقی‌مانه به حساب
        # طرف حساب اضافه می‌شود (در گردش حساب و چاپ صورت‌حساب دیده می‌شود).
        pay_row = ttk.Frame(body, style="Card.TFrame")
        pay_row.pack(fill="x", pady=(10, 0))
        ttk.Label(pay_row, text="مبلغ دریافتی نقدی (تومان):", style="Field.TLabel").pack(
            side="right", padx=(0, 4))
        self.received = MoneyEntry(pay_row, value=0, width=15)
        self.received.pack(side="right", padx=(0, 14), ipady=3)
        self.received_hint = ttk.Label(pay_row, text="", style="CardMuted.TLabel",
                                       justify="right", wraplength=760)
        self.received_hint.pack(side="right", fill="x", expand=True)
        self._received_touched = False
        self.amount.bind("<KeyRelease>", self._amount_changed, add="+")
        self.amount.bind("<FocusOut>", self._amount_changed, add="+")
        self.received.bind("<KeyRelease>", self._received_changed, add="+")
        self.received.bind("<FocusOut>", self._received_changed, add="+")

        low = ttk.Frame(body, style="Card.TFrame")
        low.pack(fill="x", pady=(10, 0))
        ttk.Label(low, text="شمارهٔ سند (خودکار):", style="Field.TLabel").pack(side="right",
                                                                              padx=(0, 4))
        self.no_entry = tk.Entry(low, width=16, justify="right", font=fonts()["base"],
                                 bd=1, relief="solid", highlightthickness=0, bg="#f2f6fa",
                                 state="readonly")
        self.no_entry.pack(side="right", padx=(0, 14), ipady=3)
        ttk.Label(low, text="توضیح:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.note_entry = tk.Entry(low, width=40, justify="right", font=fonts()["base"],
                                   bd=1, relief="solid", highlightthickness=0, bg="white")
        self.note_entry.pack(side="right", fill="x", expand=True, ipady=3)

        actions = ttk.Frame(body, style="Card.TFrame")
        actions.pack(fill="x", pady=(12, 0))
        self.save_btn = ttk.Button(actions, text="➕ ثبت", style="Primary.TButton",
                                   command=self.save)
        self.save_btn.pack(side="right")
        ttk.Button(actions, text="🧹 پاک کردن فرم", command=self.clear_form
                   ).pack(side="right", padx=6)
        ttk.Button(actions, text="✏️ ویرایش انتخاب‌شده", command=self.edit_selected
                   ).pack(side="left")
        ttk.Button(actions, text="🗑 حذف انتخاب‌شده", style="Danger.TButton",
                   command=self.delete_selected).pack(side="left", padx=6)
        self.form_hint = ttk.Label(actions, text="", style="CardMuted.TLabel")
        self.form_hint.pack(side="left", padx=(0, 14))

    def _build_totals(self):
        card = Card(self, "جمع بازهٔ انتخابی (این ماه یا هر بازه‌ای که فیلتر کنی)")
        card.pack(fill="x", pady=(10, 0))
        row = ttk.Frame(card.body, style="Card.TFrame")
        row.pack(fill="x")
        self.stat_service = StatCard(row, "درآمد خدمات")
        self.stat_expense = StatCard(row, "هزینه‌ها")
        self.stat_net = StatCard(row, "سود خالص (کالا + خدمات − هزینه)")
        for stat in (self.stat_service, self.stat_expense, self.stat_net):
            stat.pack(side="right", fill="x", expand=True, padx=5)

    def _build_list(self):
        card = Card(self, "فهرست خدمات و هزینه‌ها")
        card.pack(fill="both", expand=True, pady=(10, 0))
        body = card.body

        filters = ttk.Frame(body, style="Card.TFrame")
        filters.pack(fill="x", pady=(0, 8))
        ttk.Label(filters, text="نمایش:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.filter_kind = ttk.Combobox(filters, values=("همه", "فقط هزینه‌ها", "فقط خدمات"),
                                        state="readonly", width=14, justify="right")
        self.filter_kind.current(0)
        self.filter_kind.pack(side="right", padx=(0, 12))
        self.filter_kind.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        ttk.Label(filters, text="سال:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.year_combo = ttk.Combobox(filters, values=[ALL_YEARS], state="readonly", width=12,
                                       justify="right")
        self.year_combo.pack(side="right", padx=(0, 12))
        self.year_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        ttk.Label(filters, text="ماه:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.month_combo = ttk.Combobox(
            filters, values=[ALL_MONTHS] + [jalali.month_name(m) for m in range(1, 13)],
            state="readonly", width=14, justify="right")
        self.month_combo.pack(side="right", padx=(0, 12))
        self.month_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        ttk.Label(filters, text="جست‌وجو:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.search_entry = tk.Entry(filters, width=20, justify="right", font=fonts()["base"],
                                     bd=1, relief="solid", highlightthickness=0, bg="white")
        self.search_entry.pack(side="right", padx=(0, 12), ipady=3)
        self.search_entry.bind("<Return>", lambda e: self.refresh())
        ttk.Button(filters, text="🔍 نمایش", style="Primary.TButton",
                   command=self.refresh).pack(side="right", padx=(0, 6))
        ttk.Button(filters, text="پاک کردن فیلترها", command=self.clear_filters
                   ).pack(side="right")

        columns = [
            {"key": "date", "title": "تاریخ", "width": 100, "anchor": "e"},
            {"key": "kind", "title": "نوع", "width": 70, "anchor": "center"},
            {"key": "title", "title": "عنوان / شرح", "width": 230, "anchor": "e"},
            {"key": "category", "title": "دسته", "width": 140, "anchor": "e"},
            {"key": "party", "title": "طرف حساب", "width": 140, "anchor": "e"},
            {"key": "amount", "title": "مبلغ", "width": 130, "anchor": "center",
             "sort": "amount_raw", "numeric": True},
            {"key": "received", "title": "دریافتی نقدی", "width": 120,
             "anchor": "center", "sort": "received_raw", "numeric": True},
            {"key": "no", "title": "شماره سند", "width": 90, "anchor": "center"},
            {"key": "note", "title": "توضیح", "width": 180, "anchor": "e"},
        ]
        # دکمه‌های پایین جدول اول چیده می‌شوند (در پنجرهٔ کوچک گم نشوند)
        footer = ttk.Frame(body, style="Card.TFrame")
        footer.pack(side="bottom", fill="x", pady=(8, 0))
        self.summary = ttk.Label(footer, text="", style="CardMuted.TLabel")
        self.summary.pack(side="right")
        ttk.Button(footer, text="⬇️ خروجی CSV همین بازه", command=self.export_csv
                   ).pack(side="left")
        ttk.Button(footer, text="🔄 بروزرسانی", command=self.refresh).pack(side="left", padx=6)

        self.tree = SortableTree(body, columns, height=8, on_double=self._load_entry)
        self.tree.pack(fill="both", expand=True)
        self.tree.tree.tag_configure("expense", foreground=COLORS["bad"])
        self.tree.tree.tag_configure("service", foreground=COLORS["ok"])

    # ------------------------------------------------------------------ کمکی‌ها
    def _kind(self) -> str:
        return "expense" if self.kind_combo.current() == 0 else "service"

    def _kind_changed(self):
        self.category.configure(values=list(categories_for(self._kind())))
        self.category.set("")
        self.amount_label.configure(
            text=("مبلغ خدمت (تومان):" if self._kind() == "service"
                  else "مبلغ هزینه (تومان):"))
        self._set_received_enabled(self._kind() == "service")
        if self._kind() != "service":
            self._received_touched = False
            self._set_received_value(self.amount.get_value(0) or 0)
        self._update_number_label()
        self._update_hint()

    def _set_received_enabled(self, enabled: bool):
        try:
            self.received.configure(state="normal" if enabled else "disabled",
                                    bg="white" if enabled else "#f2f6fa")
        except tk.TclError:
            pass

    def _set_received_value(self, value: int):
        """حتی وقتی کادر غیرفعال است، مقدار را می‌نویسد."""
        state = str(self.received.cget("state"))
        try:
            if state == "disabled":
                self.received.configure(state="normal")
            self.received.set_value(value)
        finally:
            if state == "disabled":
                self.received.configure(state="disabled")

    def _amount_changed(self, _event=None):
        if self._kind() == "service" and not self._received_touched:
            self._set_received_value(self.amount.get_value(0) or 0)
        self._update_hint()

    def _received_changed(self, _event=None):
        self._received_touched = True
        self._update_hint()

    def _party_changed(self, party=None):
        """با انتخاب طرف حساب، مانده‌اش را نشان بده تا معلوم باشد پول به کجا می‌رود."""
        self._update_hint()

    def _filters(self) -> Tuple[Optional[str], Optional[int], Optional[int]]:
        """(نوع، سال، ماه) انتخاب‌شده در فیلترها."""
        kind = {1: "expense", 2: "service"}.get(self.filter_kind.current())
        year = None
        current_year = self.year_combo.get()
        if current_year and current_year != ALL_YEARS:
            try:
                year = int(current_year)
            except ValueError:
                year = None
        month = None
        name = self.month_combo.get()
        if name and name != ALL_MONTHS:
            for m in range(1, 13):
                if jalali.month_name(m) == name:
                    month = m
                    break
        return kind, year, month

    def _set_number(self, value: str):
        """شمارهٔ سند خودکار است؛ فقط نمایش داده می‌شود (قابل تایپ نیست)."""
        self.no_entry.configure(state="normal")
        self.no_entry.delete(0, "end")
        self.no_entry.insert(0, value)
        self.no_entry.configure(state="readonly")

    def _update_number_label(self):
        if self.editing_id:
            entry = self.store.cash_entry(self.editing_id) or {}
            self._set_number(str(entry.get("invoice_no") or "—"))
            return
        date = self.date.get()
        from ..core import jalali as _jalali
        jy = date[0] if date else _jalali.today()[0]
        self._set_number(self.store.peek_invoice_no(self._kind(), jy))

    def _update_hint(self):
        if not self.winfo_exists():
            return
        amount = self.amount.get_value(0) or 0
        if self.editing_id:
            self.form_hint.configure(text="در حال ویرایش یک ثبت؛ با «💾 ذخیرهٔ تغییرات» ثبت می‌شود.")
            return
        if self._kind() == "expense":
            self.received_hint.configure(text="")
            if amount <= 0:
                self.form_hint.configure(text="")
            else:
                self.form_hint.configure(
                    text=f"این هزینه {self.fmt.money_t(amount)} از سود همان ماه کم می‌شود.")
            return

        received = self.received.get_value(0) or 0
        party = self.party_picker.text()
        if amount <= 0:
            self.form_hint.configure(text="")
            self.received_hint.configure(text="")
            return
        self.form_hint.configure(
            text=f"این خدمت {self.fmt.money_t(amount)} به درآمد همان ماه اضافه می‌شود.")
        if received > amount:
            self.received_hint.configure(
                text="⚠️ مبلغ دریافتی از مبلغ خدمت بیشتر است.",
                foreground=COLORS["bad"])
            return
        due = amount - received
        if due == 0:
            self.received_hint.configure(
                text="تمام مبلغ خدمت نقداً دریافت می‌شود.",
                foreground=COLORS["ok"])
        elif party:
            self.received_hint.configure(
                text=(f"{self.fmt.money_t(received)} نقداً دریافت می‌شود و "
                      f"{self.fmt.money_t(due)} به حساب «{party}» اضافه می‌شود "
                      "(در گردش حساب و چاپ صورت‌حسابش دیده می‌شود)."),
                foreground=COLORS["warn"])
        else:
            self.received_hint.configure(
                text=(f"{self.fmt.money_t(due)} از مبلغ خدمت نقداً دریافت نمی‌شود؛ "
                      "برای اینکه به حساب مشتری اضافه شود، «طرف حساب» را هم بنویس."),
                foreground=COLORS["warn"])

    # ------------------------------------------------------------------ ثبت/ویرایش
    def save(self):
        result = None
        date = self.date.get()
        if not date:
            warn(self, "تاریخ نامعتبر",
                 "تاریخ را به شکل 1405/07/22 وارد کنید یا از تقویم انتخاب کنید.")
            return
        title = self.title_entry.get().strip()
        amount = self.amount.get_value(0) or 0
        if not title:
            warn(self, "عنوان خالی است",
                 "عنوان یا شرح ثبت را بنویسید (مثلاً «اجاره مغازه» یا «تعمیر نمایشگر»).")
            self.title_entry.focus_set()
            return
        if amount <= 0:
            warn(self, "مبلغ نامعتبر", "مبلغ باید بزرگ‌تر از صفر باشد.")
            self.amount.focus_set()
            return
        received = None
        if self._kind() == "service":
            received = self.received.get_value(0) or 0
            if received > amount:
                warn(self, "مبلغ دریافتی نامعتبر",
                     "مبلغ دریافتی نمی‌تواند از مبلغ خدمت بیشتر باشد.")
                self.received.focus_set()
                return
        try:
            if self.editing_id:
                result = self.store.update_cash_entry(
                    self.editing_id, self._kind(), title, amount, date[0], date[1], date[2],
                    category=self.category.get().strip(),
                    party=self.party_picker.text(),
                    note=self.note_entry.get().strip(), received=received)
                action = "ویرایش شد"
            else:
                # شمارهٔ سند را خود برنامه و به‌صورت یکتا صادر می‌کند
                result = self.store.add_cash_entry(
                    self._kind(), title, amount, date[0], date[1], date[2],
                    category=self.category.get().strip(),
                    party=self.party_picker.text(),
                    note=self.note_entry.get().strip(), received=received)
                action = "ثبت شد"
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return

        month = result["month"]
        due = int(result.get("due") or 0)
        due_line = ""
        if result.get("kind") == "service" and due > 0:
            due_line = (f"دریافتی نقدی: {self.fmt.money_t(result.get('received', 0))}\n"
                        f"به حساب «{result.get('party') or 'طرف حساب'}» اضافه شد: "
                        f"{self.fmt.money_t(due)}\n")
        elif result.get("kind") == "service":
            due_line = "تمام مبلغ خدمت نقداً دریافت شد.\n"
        self.clear_form()
        self.app.refresh_all()
        info(self, f"{result['kind_label']} {action}",
             f"{result['kind_label']} «{result['title']}» به مبلغ "
             f"{self.fmt.money_t(result['amount'])} {action}.\n"
             f"شمارهٔ سند: {result.get('invoice_no') or '—'}\n"
             f"تاریخ: {self.fmt.date(result['jdate'])}\n"
             + due_line + "\n"
             f"در {month['label']}:\n"
             f"• سود فروش کالا: {self.fmt.money_t(month['profit'])}\n"
             f"• درآمد خدمات: {self.fmt.money_t(month['service_total'])}\n"
             f"• هزینه‌ها: {self.fmt.money_t(month['expense_total'])}\n"
             f"• سود خالص ماه: {self.fmt.money_t(month['net_profit'])}")

    def edit_selected(self):
        row = self.tree.selected()
        if not row:
            warn(self, "موردی انتخاب نشده", "اول یک سطر از فهرست را انتخاب کنید.")
            return
        self._load_entry(row)

    def _load_entry(self, row: Dict[str, Any]):
        entry_id = row.get("__entry_id")
        if not entry_id:
            return
        entry = self.store.cash_entry(int(entry_id))
        if not entry:
            warn(self, "پیدا نشد", "این ثبت دیگر در فایل اطلاعات نیست.")
            self.refresh()
            return
        self.editing_id = int(entry["id"])
        self.kind_combo.current(0 if entry["kind"] == "expense" else 1)
        self.category.configure(values=list(categories_for(entry["kind"])))
        entry_day = jalali.to_jalali(_dt.date.fromisoformat(entry["gdate"]))
        self.date.set(*entry_day)
        self.amount.set_value(int(entry["amount"]))
        self._set_received_enabled(entry["kind"] == "service")
        self._received_touched = entry["kind"] == "service"
        if entry["kind"] == "service":
            # صفر هم یک مقدار معتبر است (خدمت تمام‌نسیه)؛ نباید با «or»
            # به مبلغ کامل تبدیل شود.
            raw_received = entry.get("cash_amount")
            received = int(raw_received) if raw_received is not None else int(entry["amount"])
            self._set_received_value(received)
        else:
            self._set_received_value(int(entry["amount"]))
        self.party_picker.reload()
        self.party_picker.set_name(entry["party"] or "")
        for widget, value in ((self.title_entry, entry["title"]),
                              (self.category, entry["category"]),
                              (self.note_entry, entry["note"])):
            if isinstance(widget, ttk.Combobox):
                widget.set(value or "")
            else:
                widget.delete(0, "end")
                widget.insert(0, value or "")
        self.save_btn.configure(text="💾 ذخیرهٔ تغییرات")
        self._update_number_label()
        self.form_hint.configure(
            text=f"در حال ویرایش «{entry['title']}» — برای انصراف «پاک کردن فرم» را بزن.")
        self.title_entry.focus_set()

    def delete_selected(self):
        row = self.tree.selected()
        if not row:
            warn(self, "موردی انتخاب نشده", "اول یک سطر از فهرست را انتخاب کنید.")
            return
        entry = self.store.cash_entry(int(row["__entry_id"]))
        if not entry:
            self.refresh()
            return
        if not confirm(self, "حذف ثبت",
                       f"{entry['kind_label']} «{entry['title']}» به مبلغ "
                       f"{self.fmt.money_t(entry['amount'])} حذف شود؟\n\n"
                       "سود همان ماه دوباره محاسبه می‌شود.",
                       ok_text="بله، حذف کن", danger=True):
            return
        try:
            result = self.store.delete_cash_entry(int(entry["id"]))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        if self.editing_id == int(entry["id"]):
            self.clear_form()
        self.app.refresh_all()
        info(self, "حذف شد",
             f"{result['kind_label']} «{result['title']}» حذف شد.\n"
             f"سود خالص {result['month']['label']}: "
             f"{self.fmt.money_t(result['month']['net_profit'])}")

    def clear_form(self):
        self.editing_id = None
        self.save_btn.configure(text="➕ ثبت")
        self._set_received_enabled(self._kind() == "service")
        self._received_touched = False
        self._set_received_value(0)
        self.date.set_today()
        self.amount.set_value(0)
        self.title_entry.delete(0, "end")
        self.category.configure(values=list(categories_for(self._kind())))
        self.category.set("")
        self.party_picker.clear()
        self.party_picker.reload()
        self.note_entry.delete(0, "end")
        self.form_hint.configure(text="")
        self._update_number_label()
        self.title_entry.focus_set()

    def clear_filters(self):
        self.filter_kind.current(0)
        self.year_combo.set(ALL_YEARS)
        self.month_combo.set(ALL_MONTHS)
        self.search_entry.delete(0, "end")
        self.refresh()

    def export_csv(self):
        kind, year, month = self._filters()
        default = "خدمات-و-هزینه‌ها"
        if year:
            default += f"-{year}"
        if month:
            default += f"-{month:02d}"
        path = filedialog.asksaveasfilename(
            parent=self, title="ذخیرهٔ خروجی خدمات و هزینه‌ها", defaultextension=".csv",
            initialfile=default + ".csv",
            filetypes=[("CSV (اکسل)", "*.csv"), ("همهٔ فایل‌ها", "*.*")])
        if not path:
            return
        try:
            rows = self.store.list_cash_entries(kind=kind, jy=year, jm=month,
                                               text=self.search_entry.get().strip())
            if not rows:
                warn(self, "چیزی برای خروجی نیست", "در این بازه ثبتی وجود ندارد.")
                return
            # هرچه در فهرست می‌بینی، همان در فایل هم نوشته می‌شود
            self.store.export_cash_csv(path, jy=year, jm=month, kind=kind,
                                       text=self.search_entry.get().strip())
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    # ------------------------------------------------------------------ بروزرسانی
    def refresh(self):
        self.store.products(refresh=True)
        years = self.store.years()
        year_values = [ALL_YEARS] + [str(y) for y in years]
        self.year_combo.configure(values=year_values)
        current_year = self.year_combo.get()
        if current_year not in year_values:
            self.year_combo.set(str(years[0]) if years else ALL_YEARS)
        if not self.month_combo.get():
            self.month_combo.set(ALL_MONTHS)

        kind, year, month = self._filters()
        entries = self.store.list_cash_entries(kind=kind, jy=year, jm=month,
                                              text=self.search_entry.get().strip())
        self._entries = entries
        self._update_number_label()
        rows = []
        for entry in entries:
            is_expense = entry["kind"] == "expense"
            received = int(entry.get("received") or 0)
            rows.append({
                "__iid": str(entry["id"]),
                "__entry_id": entry["id"],
                "date": self.fmt.date(entry["jdate"]),
                "kind": entry["kind_label"],
                "title": entry["title"],
                "category": entry["category"] or "—",
                "party": entry["party"] or "—",
                "amount": self.fmt.signed_money(entry["signed_amount"]),
                "received": (self.fmt.money(received) if not is_expense else "—"),
                "no": entry["invoice_no"] or "—",
                "note": entry["note"] or "",
                "amount_raw": int(entry["signed_amount"]),
                "received_raw": received,
                "__tags": ("expense" if is_expense else "service",),
            })
        self.tree.set_rows(rows)

        service = sum(int(e["amount"]) for e in entries if e["kind"] == "service")
        expense = sum(int(e["amount"]) for e in entries if e["kind"] == "expense")
        goods_profit = self._goods_profit(year, month)
        net = goods_profit + service - expense
        period = self._period_label(year, month)
        self.stat_service.set(self.fmt.money_t(service),
                              f"{self.fmt.qty(sum(1 for e in entries if e['kind'] == 'service'))}"
                              f" خدمت — {period}")
        self.stat_expense.set(self.fmt.money_t(expense),
                              f"{self.fmt.qty(sum(1 for e in entries if e['kind'] == 'expense'))}"
                              f" هزینه — {period}", COLORS["bad"] if expense else None)
        self.stat_net.set(self.fmt.money_t(net),
                          f"سود کالا {self.fmt.money(goods_profit)} + خدمات "
                          f"{self.fmt.money(service)} − هزینه {self.fmt.money(expense)}",
                          COLORS["ok"] if net >= 0 else COLORS["bad"])
        received_cash = sum(int(e.get("received") or 0) for e in entries
                            if e["kind"] == "service")
        # فقط خدمت‌هایی که طرف حساب دارند به حساب کسی اضافه می‌شوند؛ خدمتِ
        # بدون طرف حساب نباید در «مانده به حساب مشتریان» شمرده شود.
        on_account = sum(int(e["amount"]) - int(e.get("received") or 0)
                         for e in entries
                         if e["kind"] == "service" and str(e.get("party") or "").strip())
        self.summary.configure(
            text=f"{self.fmt.qty(len(entries))} ثبت در {period}   •   "
                 f"درآمد خدمات: {self.fmt.money_t(service)}   •   "
                 f"دریافت نقدی خدمات: {self.fmt.money_t(received_cash)}   •   "
                 f"مانده به حساب مشتریان: {self.fmt.money_t(on_account)}   •   "
                 f"هزینه‌ها: {self.fmt.money_t(expense)}")
        self._update_hint()

    def _goods_profit(self, year: Optional[int], month: Optional[int]) -> int:
        """سود فروش کالا در همان بازه (بدون خدمات و هزینه)."""
        if month is not None and year is not None:
            return int(self.store.month_totals(year, month)["profit"])
        return sum(int(m["profit"]) for m in self.store.months_summary(year)
                   if month is None or int(m["jmonth"]) == month)

    def _period_label(self, year: Optional[int], month: Optional[int]) -> str:
        if year is None:
            return "همهٔ دوره‌ها"
        if month is None:
            return f"سال {year}"
        return jalali.ym_label(year, month)
