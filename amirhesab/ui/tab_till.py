"""صفحهٔ صندوق فروشگاه: موجودی، گردش و دریافت/پرداخت."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, ttk
from typing import Any, Dict, Optional

from ..core import jalali, printing
from ..core.services import StoreError
from .tab_parties import PaymentDialog
from .theme import COLORS, fonts
from .widgets import (Card, DateEntry, Dialog, MoneyEntry, SortableTree, StatCard,
                      error, info, warn)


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


class TillTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self.rows = []
        self.summary = {}

        bar = Card(self, "صندوق فروشگاه")
        bar.pack(fill="x")
        actions = ttk.Frame(bar.body, style="Card.TFrame")
        actions.pack(fill="x")
        ttk.Button(actions, text="💵 دریافت از مشتری", style="Primary.TButton",
                   command=lambda: self.payment("in")).pack(side="right")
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

        stats = ttk.Frame(self, style="TFrame")
        stats.pack(fill="x", pady=(10, 0))
        self.stat_balance = StatCard(stats, "موجودی صندوق")
        self.stat_in = StatCard(stats, "دریافت‌های بازه")
        self.stat_out = StatCard(stats, "پرداخت‌های بازه")
        self.stat_credit = StatCard(stats, "طلب / بدهی طرف حساب‌ها")
        for card in (self.stat_balance, self.stat_in, self.stat_out, self.stat_credit):
            card.pack(side="right", fill="x", expand=True, padx=5)

        filters = ttk.Frame(self, style="TFrame")
        filters.pack(fill="x", pady=(10, 0))
        ttk.Label(filters, text="از تاریخ:", style="TLabel").pack(side="right", padx=(0, 4))
        self.from_date = DateEntry(filters, allow_empty=True, width=12)
        self.from_date.clear()
        self.from_date.pack(side="right", padx=(0, 12))
        ttk.Label(filters, text="تا تاریخ:", style="TLabel").pack(side="right", padx=(0, 4))
        self.to_date = DateEntry(filters, allow_empty=True, width=12)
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

        card = Card(self, "دفتر صندوق (دریافت، پرداخت، خدمات، هزینه و واریز/برداشت)")
        card.pack(fill="both", expand=True, pady=(10, 0))
        columns = [
            {"key": "date", "title": "تاریخ", "width": 105, "anchor": "e"},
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
        self.tree = SortableTree(card.body, columns, height=12)
        self.tree.pack(fill="both", expand=True)
        self.tree.tree.tag_configure("in", foreground=COLORS["ok"])
        self.tree.tree.tag_configure("out", foreground=COLORS["bad"])
        self.footer_label = ttk.Label(card.body, text="", style="CardMuted.TLabel")
        self.footer_label.pack(anchor="e", pady=(8, 0))
        self.refresh()

    # ------------------------------------------------------------------ کمکی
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
    def payment(self, direction: str):
        dialog = PaymentDialog(self, self.store, self.fmt, direction=direction)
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
            printing.print_till(self.rows, self.summary, self.fmt, paper="A4")
        except Exception as exc:  # noqa: BLE001
            error(self, "چاپ ممکن نشد", str(exc))

    # ------------------------------------------------------------------ نمایش
    def refresh(self):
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
                "date": self.fmt.date(row.get("jdate") or ""),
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
