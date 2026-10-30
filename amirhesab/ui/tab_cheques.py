"""تب «چک‌ها»: ثبت چک دریافتی/پرداختی، سررسید و وصول.

تا وقتی چک «در جریان» است در صندوق اثری ندارد؛ با «وصول شد» یک دریافت یا
پرداخت واقعی در صندوق ساخته می‌شود و ماندهٔ صندوق و حساب طرف حساب به‌روز
می‌شود. چک برگشتی یا ابطال‌شده هم ثبت می‌شود تا سابقه از دست نرود.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, Optional

from ..core.services import CHEQUE_STATUSES, StoreError
from .theme import COLORS, fonts
from .widgets import (Card, DateEntry, MoneyEntry, PartyPicker, SortableTree, confirm,
                      error, info, warn)


class ChequesTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self.editing_id: Optional[int] = None

        self._build_form()
        self._build_list()
        self.refresh()

    # ------------------------------------------------------------------ ساخت
    def _build_form(self):
        card = Card(self, "ثبت چک")
        card.pack(fill="x")
        body = card.body

        row = ttk.Frame(body, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="نوع چک:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.direction_combo = ttk.Combobox(
            row, values=["دریافتی از مشتری", "پرداختی به تأمین‌کننده"],
            state="readonly", width=22, justify="right")
        self.direction_combo.current(0)
        self.direction_combo.pack(side="right", padx=(0, 14))
        self.direction_combo.bind("<<ComboboxSelected>>", lambda e: self._update_hint())

        ttk.Label(row, text="مبلغ (تومان):", style="Field.TLabel").pack(side="right",
                                                                       padx=(0, 4))
        self.amount = MoneyEntry(row, value=0, width=14)
        self.amount.pack(side="right", padx=(0, 14), ipady=3)

        ttk.Label(row, text="سررسید:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.due = DateEntry(row, width=13)
        self.due.pack(side="right", padx=(0, 14))

        row2 = ttk.Frame(body, style="Card.TFrame")
        row2.pack(fill="x", pady=(10, 0))
        party_box = ttk.Frame(row2, style="Card.TFrame")
        party_box.pack(side="right", padx=(0, 14))
        ttk.Label(party_box, text="طرف حساب:", style="Field.TLabel").pack(anchor="e")
        self.party_picker = PartyPicker(party_box, self.store, self.fmt, kind=None,
                                        width=24, show_all=True,
                                        on_change=lambda p: self._update_hint())
        self.party_picker.pack(fill="x", pady=(2, 0))

        ttk.Label(row2, text="بانک:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.bank_entry = tk.Entry(row2, width=18, justify="right", font=fonts()["base"],
                                   bd=1, relief="solid", highlightthickness=0, bg="white")
        self.bank_entry.pack(side="right", padx=(0, 12), ipady=3)
        ttk.Label(row2, text="شمارهٔ چک:", style="Field.TLabel").pack(side="right",
                                                                     padx=(0, 4))
        self.serial_entry = tk.Entry(row2, width=16, justify="center",
                                     font=fonts()["base"], bd=1, relief="solid",
                                     highlightthickness=0, bg="white")
        self.serial_entry.pack(side="right", padx=(0, 12), ipady=3)

        row3 = ttk.Frame(body, style="Card.TFrame")
        row3.pack(fill="x", pady=(10, 0))
        ttk.Label(row3, text="توضیح:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.note_entry = tk.Entry(row3, justify="right", font=fonts()["base"], bd=1,
                                   relief="solid", highlightthickness=0, bg="white")
        self.note_entry.pack(side="right", fill="x", expand=True, ipady=3, padx=(0, 12))
        self.save_button = ttk.Button(row3, text="➕ ثبت چک", style="Primary.TButton",
                                      command=self.save)
        self.save_button.pack(side="right")
        ttk.Button(row3, text="🧹 پاک کردن فرم", command=self.clear_form).pack(
            side="right", padx=6)

        self.hint_label = ttk.Label(body, text="", style="CardMuted.TLabel",
                                    justify="right")
        self.hint_label.pack(anchor="e", fill="x", pady=(8, 0))

    def _build_list(self):
        card = Card(self, "دفتر چک‌ها و سررسیدها")
        card.pack(fill="both", expand=True, pady=(10, 0))
        body = card.body

        bar = ttk.Frame(body, style="Card.TFrame")
        bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="وضعیت:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.filter_status = ttk.Combobox(
            bar, values=["همه", "در جریان", "وصول شد", "برگشتی", "ابطال"],
            state="readonly", width=14, justify="right")
        self.filter_status.current(0)
        self.filter_status.pack(side="right", padx=(0, 10))
        self.filter_status.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Label(bar, text="جست‌وجو:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.search_entry = tk.Entry(bar, width=20, justify="right", font=fonts()["base"],
                                     bd=1, relief="solid", highlightthickness=0, bg="white")
        self.search_entry.pack(side="right", ipady=3)
        self.search_entry.bind("<Return>", lambda e: self.refresh())
        ttk.Button(bar, text="🔍 نمایش", style="Primary.TButton",
                   command=self.refresh).pack(side="right", padx=6)
        ttk.Button(bar, text="✅ وصول شد", command=lambda: self.set_status("cleared")
                   ).pack(side="left")
        ttk.Button(bar, text="↩️ برگشتی", command=lambda: self.set_status("returned")
                   ).pack(side="left", padx=6)
        ttk.Button(bar, text="⏳ برگرداندن به در جریان",
                   command=lambda: self.set_status("open")).pack(side="left")
        ttk.Button(bar, text="🗑 حذف", style="Danger.TButton",
                   command=self.delete_selected).pack(side="left", padx=6)
        ttk.Button(bar, text="✏️ ویرایش", command=self.edit_selected).pack(side="left")

        self.summary = ttk.Label(body, text="", style="CardMuted.TLabel",
                                 justify="right")
        self.summary.pack(anchor="e", fill="x", pady=(0, 6))
        self.tree = SortableTree(body, [
            {"key": "due", "title": "سررسید", "width": 105, "anchor": "e"},
            {"key": "direction", "title": "نوع", "width": 85, "anchor": "center"},
            {"key": "party", "title": "طرف حساب", "width": 175, "anchor": "e"},
            {"key": "bank", "title": "بانک", "width": 100, "anchor": "e"},
            {"key": "serial", "title": "شمارهٔ چک", "width": 100, "anchor": "center"},
            {"key": "amount", "title": "مبلغ", "width": 125, "anchor": "center",
             "sort": "amount_raw", "numeric": True},
            {"key": "status", "title": "وضعیت", "width": 95, "anchor": "center"},
            {"key": "due_state", "title": "سررسید", "width": 100, "anchor": "center"},
            {"key": "note", "title": "توضیح", "width": 160, "anchor": "e"},
        ], height=10, on_double=self.edit_selected)
        self.tree.pack(fill="both", expand=True)
        self.tree.tree.tag_configure("open", foreground=COLORS["warn"])
        self.tree.tree.tag_configure("cleared", foreground=COLORS["ok"])
        self.tree.tree.tag_configure("returned", foreground=COLORS["bad"])
        self.tree.tree.tag_configure("canceled", foreground=COLORS["muted"])

    # ------------------------------------------------------------------ کارها
    def _direction(self) -> str:
        return "in" if self.direction_combo.current() == 0 else "out"

    def _update_hint(self):
        if not hasattr(self, "hint_label") or not self.winfo_exists():
            return
        amount = self.amount.get_value(0) or 0
        if amount <= 0:
            self.hint_label.configure(text="")
            return
        if self._direction() == "in":
            text = (f"چک {self.fmt.money_t(amount)} از «{self.party_picker.text() or 'مشتری'}» "
                    "ثبت می‌شود. تا روز وصول، در صندوق اثری ندارد؛ با «وصول شد» "
                    "مبلغ به صندوق اضافه و از بدهی مشتری کم می‌شود.")
        else:
            text = (f"چک {self.fmt.money_t(amount)} به «{self.party_picker.text() or 'تأمین‌کننده'}» "
                    "ثبت می‌شود. با «وصول شد» مبلغ از صندوق خارج و از بدهی ما به او کم می‌شود.")
        self.hint_label.configure(text=text)

    def save(self):
        amount = self.amount.get_value(0) or 0
        if amount <= 0:
            warn(self, "مبلغ نامعتبر", "مبلغ چک باید بزرگ‌تر از صفر باشد.")
            self.amount.focus_set()
            return
        date = self.due.get()
        if not date:
            warn(self, "سررسید نامعتبر", "تاریخ سررسید را وارد کنید.")
            return
        party = self.party_picker.text()
        if not party:
            warn(self, "طرف حساب خالی است", "نام مشتری یا تأمین‌کننده را بنویسید.")
            self.party_picker.focus_input()
            return
        try:
            if self.editing_id:
                self.store.update_cheque(
                    self.editing_id, self._direction(), amount, date[0], date[1],
                    date[2], party=party, bank=self.bank_entry.get(),
                    serial=self.serial_entry.get(), note=self.note_entry.get())
                action = "ویرایش شد"
            else:
                self.store.add_cheque(
                    self._direction(), amount, date[0], date[1], date[2], party=party,
                    bank=self.bank_entry.get(), serial=self.serial_entry.get(),
                    note=self.note_entry.get())
                action = "ثبت شد"
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        info(self, "چک " + action,
             f"چک {self.fmt.money_t(amount)} برای «{party}» {action}.\n"
             "برای وصول، در فهرست انتخابش کن و «✅ وصول شد» را بزن.")
        self.clear_form()
        self.refresh()
        self.app.refresh_all()

    def clear_form(self):
        self.editing_id = None
        self.save_button.configure(text="➕ ثبت چک")
        self.direction_combo.current(0)
        self.amount.set_value(0)
        self.due.set_today()
        self.party_picker.clear()
        self.party_picker.reload()
        for entry in (self.bank_entry, self.serial_entry, self.note_entry):
            entry.delete(0, "end")
        self._update_hint()

    def edit_selected(self):
        row = self.tree.selected()
        if not row:
            warn(self, "چک انتخاب نشده", "اول یک چک را از فهرست انتخاب کنید.")
            return
        cheque = self.store.cheque(int(row["__cheque_id"]))
        if not cheque:
            self.refresh()
            return
        if cheque["status"] == "cleared":
            warn(self, "چک وصول‌شده",
                 "این چک وصول شده و سند صندوق دارد. اول وضعیتش را به «در جریان» "
                 "برگردان، بعد ویرایشش کن.")
            return
        self.editing_id = int(cheque["id"])
        self.save_button.configure(text="💾 ذخیرهٔ تغییرات")
        self.direction_combo.current(0 if cheque["direction"] == "in" else 1)
        self.amount.set_value(int(cheque["amount"]))
        from ..core import jalali
        self.due.set(*jalali.to_jalali(jalali.parse_g(str(cheque["gdate"]))))
        self.party_picker.reload()
        self.party_picker.set_name(cheque["party"])
        for entry, value in ((self.bank_entry, cheque["bank"]),
                             (self.serial_entry, cheque["serial"]),
                             (self.note_entry, cheque["note"])):
            entry.delete(0, "end")
            entry.insert(0, value or "")
        self._update_hint()

    def set_status(self, status: str):
        row = self.tree.selected()
        if not row:
            warn(self, "چک انتخاب نشده", "اول یک چک را از فهرست انتخاب کنید.")
            return
        cheque = self.store.cheque(int(row["__cheque_id"]))
        if not cheque:
            return
        labels = {"cleared": "وصول", "returned": "برگشتی", "open": "در جریان"}
        message = (f"وضعیت چک «{cheque['party']}» به {labels.get(status, status)} "
                   "تغییر کند؟")
        if status == "cleared":
            message += ("\n\nبا این کار یک سند دریافت/پرداخت واقعی در صندوق ساخته "
                        "می‌شود و ماندهٔ طرف حساب اصلاح می‌گردد.")
        if status == "open" and cheque.get("payment_id"):
            message += "\n\nسند صندوق این چک برداشته می‌شود."
        if not confirm(self, "تغییر وضعیت چک", message,
                       ok_text="بله، تغییر بده",
                       danger=status == "returned"):
            return
        try:
            result = self.store.set_cheque_status(int(cheque["id"]), status)
        except StoreError as exc:
            error(self, "تغییر وضعیت انجام نشد", str(exc))
            return
        self.refresh()
        self.app.refresh_all()
        info(self, "وضعیت چک تغییر کرد",
             f"چک «{cheque['party']}» به «{CHEQUE_STATUSES[status]}» تغییر کرد."
             + (" سند صندوق ساخته شد." if status == "cleared" else ""))

    def delete_selected(self):
        row = self.tree.selected()
        if not row:
            warn(self, "چک انتخاب نشده", "اول یک چک را از فهرست انتخاب کنید.")
            return
        cheque = self.store.cheque(int(row["__cheque_id"]))
        if not cheque:
            return
        if not confirm(self, "حذف چک",
                       f"چک {self.fmt.money_t(cheque['amount'])} «{cheque['party']}» "
                       "حذف شود؟", ok_text="بله، حذف کن", danger=True):
            return
        try:
            self.store.delete_cheque(int(cheque["id"]))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.refresh()
        self.app.refresh_all()

    # ------------------------------------------------------------------ نمایش
    def refresh(self):
        status = {1: "open", 2: "cleared", 3: "returned", 4: "canceled"}.get(
            self.filter_status.current())
        rows_data = self.store.list_cheques(status=status,
                                            text=self.search_entry.get().strip())
        open_in = sum(int(c["amount"]) for c in rows_data
                      if c["status"] == "open" and c["direction"] == "in")
        open_out = sum(int(c["amount"]) for c in rows_data
                       if c["status"] == "open" and c["direction"] == "out")
        due_soon = self.store.cheque_reminders(days=7)
        rows = []
        for cheque in rows_data:
            due_state = "—"
            if cheque["status"] == "open":
                days = int(cheque.get("days_left") or 0)
                due_state = ("سررسید گذشته" if days < 0 else
                             ("امروز" if days == 0 else f"{self.fmt.qty(days)} روز مانده"))
            rows.append({
                "__iid": str(cheque["id"]),
                "__cheque_id": cheque["id"],
                "due": self.fmt.date(cheque["jdate"]),
                "direction": cheque["direction_label"],
                "party": cheque["party"] or "—",
                "bank": cheque["bank"] or "—",
                "serial": cheque["serial"] or "—",
                "amount": self.fmt.money(cheque["amount"]),
                "status": cheque["status_label"],
                "due_state": due_state,
                "note": cheque["note"] or "",
                "amount_raw": cheque["amount"],
                "__tags": (cheque["status"],),
            })
        self.tree.set_rows(rows)
        self.summary.configure(
            text=(f"چک‌های در جریان: {self.fmt.qty(len([c for c in rows_data if c['status'] == 'open']))}"
                  f"   •   دریافتی در جریان: {self.fmt.money_t(open_in)}"
                  f"   •   پرداختی در جریان: {self.fmt.money_t(open_out)}"
                  f"   •   سررسید تا ۷ روز آینده: {self.fmt.qty(len(due_soon))} چک"))
