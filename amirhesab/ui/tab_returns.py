"""تب «برگشت از فروش / برگشت از خرید».

برگشت از فروش: مشتری کالا را برمی‌گرداند؛ موجودی انبار زیاد می‌شود، سود همان
ماه به اندازهٔ سود برگشتی کم می‌شود و باقی‌ماندهٔ مبلغ به حساب مشتری می‌نشیند.
برگشت از خرید: کالا به تأمین‌کننده برمی‌گردد؛ موجودی کم می‌شود و مبلغ به حساب
تأمین‌کننده بدهکار (طلب ما) می‌شود. اگر همان لحظه پولی رد و بدل شود، در کادر
«تسویهٔ نقدی» نوشته می‌شود و صندوق هم اصلاح می‌گردد.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional

from ..core import printing
from ..core.services import RETURN_KINDS, InsufficientStock, StoreError
from .theme import COLORS, fonts
from .widgets import (Card, DateEntry, MoneyEntry, PartyPicker, ProductPicker, QtyEntry,
                      SortableTree, confirm, error, info, warn)


class ReturnsTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self.lines: List[Dict[str, Any]] = []
        self._docs: List[Dict[str, Any]] = []

        self._build_form()
        self._build_lines()
        self._build_docs()
        self.refresh()

    # ------------------------------------------------------------------ ساخت
    def _build_form(self):
        card = Card(self, "ثبت سند برگشت")
        card.pack(fill="x")
        body = card.body

        grid = ttk.Frame(body, style="Card.TFrame")
        grid.pack(fill="x")
        for col in range(4):
            grid.columnconfigure(col, weight=1, uniform="return")

        def field(label: str, factory, row: int, col: int, columnspan: int = 1):
            box = ttk.Frame(grid, style="Card.TFrame")
            box.grid(row=row, column=col, columnspan=columnspan, sticky="ew",
                     padx=6, pady=(0, 9))
            caption = ttk.Label(box, text=label, style="Field.TLabel")
            caption.pack(anchor="e", fill="x")
            widget = factory(box)
            widget.pack(anchor="e", fill="x", pady=(3, 0))
            return widget, caption

        self.kind_combo, _ = field(
            "نوع برگشت:", lambda parent: ttk.Combobox(
                parent, values=["برگشت از فروش (مشتری کالا را پس می‌آورد)",
                                "برگشت از خرید (کالا به تأمین‌کننده برمی‌گردد)"],
                state="readonly", width=32, justify="right"), 0, 3)
        self.kind_combo.current(0)
        self.kind_combo.bind("<<ComboboxSelected>>", lambda e: self._kind_changed())

        self.date, _ = field("تاریخ:", lambda parent: DateEntry(parent, width=13), 0, 2)

        self.party_picker, _ = field(
            "طرف حساب:", lambda parent: PartyPicker(
                parent, self.store, self.fmt, kind=None, width=24, show_all=True,
                on_change=lambda p: self._update_hint()), 0, 1)

        self.refund_entry, _ = field(
            "تسویهٔ نقدی (تومان):", lambda parent: MoneyEntry(
                parent, value=0, width=14), 0, 0)
        self.refund_entry.bind("<KeyRelease>", lambda e: self._update_hint(), add="+")

        self.note_entry, _ = field(
            "توضیح:", lambda parent: tk.Entry(
                parent, justify="right", font=fonts()["base"], bd=1, relief="solid",
                highlightthickness=0, bg="white"), 1, 0, columnspan=4)

        ttk.Label(grid, text="اگر پولی همان لحظه پس داده / دریافت شود در «تسویهٔ نقدی» "
                             "بنویس؛ باقی‌مانده به حساب طرف حساب می‌رود.",
                  style="CardMuted.TLabel", justify="right").grid(
            row=2, column=0, columnspan=4, sticky="ew", padx=6, pady=(0, 4))
        self.hint_label = ttk.Label(grid, text="", style="Money.TLabel", justify="right")
        self.hint_label.grid(row=3, column=0, columnspan=4, sticky="ew", padx=6,
                             pady=(0, 2))

    def _build_lines(self):
        card = Card(self, "کالای برگشتی")
        card.pack(fill="both", expand=True, pady=(10, 0))
        body = card.body

        top = ttk.Frame(body, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="کالا:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.picker = ProductPicker(top, self.store, self.fmt, allow_new=False, width=34,
                                    on_change=lambda p: self._product_changed(),
                                    on_enter=lambda: self.qty.focus_set())
        self.picker.pack(side="right", fill="x", expand=True, padx=(0, 12))
        ttk.Label(top, text="تعداد:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.qty = QtyEntry(top, value=1, width=6,
                            on_enter=lambda: self.price.focus_set())
        self.qty.pack(side="right", padx=(0, 12), ipady=3)
        self.price_label = ttk.Label(top, text="قیمت برگشت واحد:",
                                     style="Field.TLabel")
        self.price_label.pack(side="right", padx=(0, 4))
        self.price = MoneyEntry(top, value=0, width=13, on_enter=self.add_line)
        self.price.pack(side="right", padx=(0, 12), ipady=3)
        ttk.Button(top, text="افزودن به برگشت  (Enter)", style="Primary.TButton",
                   command=self.add_line).pack(side="right")
        self.product_hint = ttk.Label(body, text="", style="CardMuted.TLabel",
                                      justify="right")
        self.product_hint.pack(anchor="e", fill="x", pady=(8, 0))

        footer = ttk.Frame(body, style="Card.TFrame")
        footer.pack(side="bottom", fill="x", pady=(8, 0))
        self.totals_label = ttk.Label(footer, text="جمع برگشت: 0", style="Money.TLabel")
        self.totals_label.pack(side="right", padx=(0, 12))
        ttk.Button(footer, text="🗑 حذف سطر", command=self.remove_line
                   ).pack(side="left")
        ttk.Button(footer, text="پاک کردن سطرها", command=self.clear_lines
                   ).pack(side="left", padx=6)
        self.save_button = ttk.Button(footer, text="✅ ثبت سند برگشت",
                                      style="Primary.TButton", command=self.save)
        self.save_button.pack(side="left", padx=6)

        columns = [
            {"key": "row", "title": "#", "width": 38, "anchor": "center"},
            {"key": "name", "title": "کالا", "width": 260, "anchor": "e"},
            {"key": "qty", "title": "تعداد", "width": 70, "anchor": "center",
             "sort": "qty_raw", "numeric": True},
            {"key": "price", "title": "قیمت برگشت", "width": 120, "anchor": "center",
             "sort": "price_raw", "numeric": True},
            {"key": "cost", "title": "بهای تمام‌شده", "width": 120, "anchor": "center",
             "sort": "cost_raw", "numeric": True},
            {"key": "profit", "title": "اثر بر سود", "width": 110, "anchor": "center",
             "sort": "profit_raw", "numeric": True},
            {"key": "total", "title": "جمع", "width": 120, "anchor": "center",
             "sort": "total_raw", "numeric": True},
            {"key": "stock", "title": "موجودی انبار", "width": 100, "anchor": "center",
             "sort": "stock_raw", "numeric": True},
        ]
        self.tree = SortableTree(body, columns, height=5, on_double=self.edit_line)
        self.tree.pack(fill="both", expand=True, pady=(6, 0))
        self.tree.tree.tag_configure("neg", foreground=COLORS["bad"])
        self.tree.tree.tag_configure("pos", foreground=COLORS["ok"])

    def _build_docs(self):
        card = Card(self, "اسناد برگشت ثبت‌شده")
        card.pack(fill="both", expand=True, pady=(10, 0))
        body = card.body
        bar = ttk.Frame(body, style="Card.TFrame")
        bar.pack(fill="x", pady=(0, 6))
        ttk.Label(bar, text="نمایش:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.filter_kind = ttk.Combobox(
            bar, values=["همه", "فقط برگشت از فروش", "فقط برگشت از خرید"],
            state="readonly", width=20, justify="right")
        self.filter_kind.current(0)
        self.filter_kind.pack(side="right", padx=(0, 10))
        self.filter_kind.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Label(bar, text="جست‌وجو:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.search_entry = tk.Entry(bar, width=20, justify="right", font=fonts()["base"],
                                     bd=1, relief="solid", highlightthickness=0, bg="white")
        self.search_entry.pack(side="right", ipady=3)
        self.search_entry.bind("<Return>", lambda e: self.refresh())
        ttk.Button(bar, text="🔍 نمایش", style="Primary.TButton",
                   command=self.refresh).pack(side="right", padx=6)
        ttk.Button(bar, text="🖶 چاپ سند", command=self.print_doc).pack(side="left")
        ttk.Button(bar, text="🗑 حذف سند", style="Danger.TButton",
                   command=self.delete_doc).pack(side="left", padx=6)
        self.summary = ttk.Label(bar, text="", style="CardMuted.TLabel")
        self.summary.pack(side="left", padx=8)

        self.docs_tree = SortableTree(body, [
            {"key": "date", "title": "تاریخ", "width": 100, "anchor": "e"},
            {"key": "kind", "title": "نوع", "width": 100, "anchor": "center"},
            {"key": "party", "title": "طرف حساب", "width": 180, "anchor": "e"},
            {"key": "no", "title": "شمارهٔ سند", "width": 130, "anchor": "center"},
            {"key": "lines", "title": "اقلام", "width": 65, "anchor": "center",
             "sort": "lines_raw", "numeric": True},
            {"key": "total", "title": "جمع", "width": 120, "anchor": "center",
             "sort": "total_raw", "numeric": True},
            {"key": "refund", "title": "تسویه نقدی", "width": 110, "anchor": "center",
             "sort": "refund_raw", "numeric": True},
            {"key": "profit", "title": "اثر سود", "width": 100, "anchor": "center",
             "sort": "profit_raw", "numeric": True},
            {"key": "note", "title": "توضیح", "width": 160, "anchor": "e"},
        ], height=6, on_double=lambda row: self.print_doc())
        self.docs_tree.pack(fill="both", expand=True)
        self.docs_tree.tree.tag_configure("sell_return", foreground=COLORS["warn"])
        self.docs_tree.tree.tag_configure("buy_return", foreground=COLORS["primary"])

    # ------------------------------------------------------------------ کمکی
    def _kind(self) -> str:
        return "sell_return" if self.kind_combo.current() == 0 else "buy_return"

    def _kind_changed(self):
        is_sell = self._kind() == "sell_return"
        self.price_label.configure(
            text="قیمت برگشت واحد (فروش):" if is_sell else "قیمت برگشت واحد (خرید):")
        self._update_hint()

    def _product_changed(self):
        product = self.picker.selected
        if not product:
            self.product_hint.configure(text="")
            return
        self.price.set_value(int(product.get("sell_price") or product.get("last_sale_price")
                                 or 0) if self._kind() == "sell_return"
                             else int(product.get("avg_cost") or product.get("last_buy_price") or 0))
        self.product_hint.configure(
            text=(f"{product['name']} — موجودی: {self.fmt.qty(product['stock'])} "
                  f"{product.get('unit') or 'عدد'} • میانگین خرید: "
                  f"{self.fmt.money_t(product.get('avg_cost'))}"))

    def _amounts(self) -> Dict[str, int]:
        total = sum(int(line["qty"]) * int(line["unit_price"]) for line in self.lines)
        profit = sum(int(line.get("profit") or 0) for line in self.lines)
        refund = self.refund_entry.get_value(0) or 0
        return {"total": total, "profit": profit, "refund": refund,
                "due": max(total - refund, 0)}

    def _update_hint(self):
        if not hasattr(self, "hint_label") or not self.winfo_exists():
            return
        amounts = self._amounts()
        party = self.party_picker.text() or "طرف حساب"
        is_sell = self._kind() == "sell_return"
        if amounts["total"] <= 0:
            self.hint_label.configure(text="")
            return
        text = (f"جمع برگشت: {self.fmt.money_t(amounts['total'])}   •   "
                f"تسویه نقدی: {self.fmt.money_t(amounts['refund'])}   •   ")
        if is_sell:
            text += (f"{self.fmt.money_t(amounts['due'])} به حساب «{party}» بستانکار "
                     "(طلب او از ما) می‌شود.")
        else:
            text += (f"{self.fmt.money_t(amounts['due'])} به حساب «{party}» بدهکار "
                     "(طلب ما از او) می‌شود.")
        self.hint_label.configure(text=text)

    def add_line(self):
        product = self.picker.selected or self.store.find_product(self.picker.text())
        if not product:
            warn(self, "کالا انتخاب نشده",
                 "نام کالا را بنویسید و از فهرست انبار انتخاب کنید.")
            self.picker.focus_input()
            return
        qty = self.qty.get_value(0) or 0
        if qty <= 0:
            warn(self, "تعداد نامعتبر", "تعداد باید بزرگ‌تر از صفر باشد.")
            return
        price = self.price.get_value(0) or 0
        if price < 0:
            warn(self, "قیمت نامعتبر", "قیمت نمی‌تواند منفی باشد.")
            return
        if self._kind() == "sell_return":
            cost = int(product.get("avg_cost") or 0)
            profit = -((price - cost) * qty)
        else:
            cost = int(product.get("avg_cost") or 0)
            profit = 0
        existing = next((line for line in self.lines
                         if int(line["product_id"]) == int(product["id"])
                         and int(line["unit_price"]) == price), None)
        if existing:
            existing["qty"] += qty
            existing["total"] = existing["qty"] * existing["unit_price"]
            existing["profit"] = -((price - existing["cost"]) * existing["qty"]) \
                if self._kind() == "sell_return" else 0
        else:
            self.lines.append({
                "product_id": int(product["id"]), "name": product["name"],
                "qty": qty, "unit_price": price, "cost": cost,
                "profit": profit, "total": qty * price,
                "stock": int(product.get("stock") or 0),
            })
        self.picker.clear()
        self.qty.set_value(1)
        self.price.set_value(0)
        self.picker.focus_input()
        self._render_lines()

    def edit_line(self, row):
        line = next((l for l in self.lines
                     if int(l["product_id"]) == int(row.get("__product_id") or 0)), None)
        if not line:
            return
        from .widgets import LineEditDialog
        dialog = LineEditDialog(self, self.store, self.fmt, line, allow_new=False,
                                price_label="قیمت برگشت واحد",
                                title="ویرایش سطر برگشت")
        result = dialog.show()
        if not result:
            return
        line.update({"qty": int(result["qty"]),
                     "unit_price": int(result["unit_price"])})
        line["total"] = line["qty"] * line["unit_price"]
        if self._kind() == "sell_return":
            line["profit"] = -((line["unit_price"] - line["cost"]) * line["qty"])
        self._render_lines()

    def remove_line(self):
        row = self.tree.selected()
        if not row:
            warn(self, "سطر انتخاب نشده", "اول یک سطر را انتخاب کنید.")
            return
        pid = int(row.get("__product_id") or 0)
        self.lines = [line for line in self.lines if int(line["product_id"]) != pid]
        self._render_lines()

    def clear_lines(self):
        self.lines = []
        self._render_lines()

    def _render_lines(self):
        rows = []
        amounts = self._amounts()
        for index, line in enumerate(self.lines, 1):
            rows.append({
                "__iid": str(index),
                "__product_id": line["product_id"],
                "row": self.fmt.qty(index), "name": line["name"],
                "qty": self.fmt.qty(line["qty"]),
                "price": self.fmt.money(line["unit_price"]),
                "cost": self.fmt.money(line["cost"]),
                "profit": self.fmt.signed_money(int(line["profit"])),
                "total": self.fmt.money(line["total"]),
                "stock": self.fmt.qty(line["stock"]),
                "qty_raw": line["qty"], "price_raw": line["unit_price"],
                "cost_raw": line["cost"], "profit_raw": line["profit"],
                "total_raw": line["total"], "stock_raw": line["stock"],
                "__tags": ("neg",) if int(line["profit"]) < 0 else ("pos",),
            })
        self.tree.set_rows(rows)
        self.totals_label.configure(
            text=(f"جمع برگشت: {self.fmt.money_t(amounts['total'])}   •   "
                  f"اثر بر سود: {self.fmt.signed_money(amounts['profit'])}"))
        self._update_hint()

    # ------------------------------------------------------------------ ثبت/حذف
    def save(self):
        if not self.lines:
            warn(self, "برگشتی ثبت نشده", "اول کالای برگشتی را اضافه کنید.")
            return
        date = self.date.get()
        if not date:
            warn(self, "تاریخ نامعتبر", "تاریخ را به شکل 1405/08/09 وارد کنید.")
            return
        amounts = self._amounts()
        if amounts["refund"] > amounts["total"]:
            warn(self, "تسویهٔ نقدی نامعتبر",
                 "مبلغ تسویهٔ نقدی نمی‌تواند از جمع برگشت بیشتر باشد.")
            return
        party = self.party_picker.text()
        if not party:
            warn(self, "طرف حساب خالی است",
                 "نام مشتری یا تأمین‌کننده را بنویسید تا مبلغ به حسابش برود.")
            self.party_picker.focus_input()
            return
        items = [{"product_id": line["product_id"], "qty": line["qty"],
                  "unit_price": line["unit_price"]} for line in self.lines]
        try:
            result = self.store.add_return(
                self._kind(), items, date[0], date[1], date[2], party=party,
                note=self.note_entry.get().strip(),
                refund=amounts["refund"])
        except InsufficientStock as exc:
            details = "\n".join(f"• {d['name']}: موجودی {self.fmt.qty(d['stock'])}، "
                               f"درخواست {self.fmt.qty(d['qty'])}"
                               for d in exc.details)
            error(self, "موجودی انبار کافی نیست",
                  f"{details}\n\nبرای برگشت از خرید، کالا باید در انبار موجود باشد.")
            return
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        self.lines = []
        self.note_entry.delete(0, "end")
        self.refund_entry.set_value(0)
        self._render_lines()
        self.refresh()
        self.app.refresh_all()
        due_line = ""
        if result["due"]:
            due_line = (f"باقی‌مانده به حساب «{party}» "
                        f"{'بستانکار' if result['kind'] == 'sell_return' else 'بدهکار'} شد: "
                        f"{self.fmt.money_t(result['due'])}\n")
        info(self, "سند برگشت ثبت شد",
             f"{result['kind_label']} شمارهٔ {result['return_no']} ثبت شد.\n"
             f"جمع: {self.fmt.money_t(result['total'])}\n"
             f"تسویهٔ نقدی: {self.fmt.money_t(result['refund'])}\n" + due_line
             + f"موجودی انبار و سود {result['month']['label']} به‌طور خودکار اصلاح شد.")

    def delete_doc(self):
        row = self.docs_tree.selected()
        if not row:
            warn(self, "سند انتخاب نشده", "اول یک سند برگشت را از فهرست انتخاب کنید.")
            return
        doc = self.store.return_doc(int(row["__return_id"]))
        if not doc:
            self.refresh()
            return
        if not confirm(self, "حذف سند برگشت",
                       f"{doc['kind_label']} شمارهٔ {doc['return_no']} با جمع "
                       f"{self.fmt.money_t(doc['total'])} حذف شود؟\n\n"
                       "موجودی انبار، سود ماه و حساب طرف حساب دوباره اصلاح می‌شود.",
                       ok_text="بله، حذف کن", danger=True):
            return
        try:
            self.store.delete_return(int(doc["id"]))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.refresh()
        self.app.refresh_all()

    def print_doc(self):
        row = self.docs_tree.selected()
        if not row:
            warn(self, "سند انتخاب نشده", "اول یک سند برگشت را انتخاب کنید.")
            return
        doc = self.store.return_doc(int(row["__return_id"]))
        if not doc:
            return
        try:
            printing.print_return(doc, self.store.return_lines(int(doc["id"])),
                                  self.store, self.fmt)
        except Exception as exc:  # noqa: BLE001
            error(self, "چاپ ممکن نشد", str(exc))

    # ------------------------------------------------------------------ نمایش
    def refresh(self):
        self.store.products(refresh=True)
        self._kind_changed()
        kind = {1: "sell_return", 2: "buy_return"}.get(self.filter_kind.current())
        docs = self.store.list_returns(kind=kind,
                                       text=self.search_entry.get().strip())
        self._docs = docs
        rows = []
        for doc in docs:
            rows.append({
                "__iid": str(doc["id"]),
                "__return_id": doc["id"],
                "date": self.fmt.date(doc["jdate"]),
                "kind": doc["kind_label"],
                "party": doc["party"] or "—",
                "no": doc["return_no"] or "—",
                "lines": self.fmt.qty(doc["lines"]),
                "total": self.fmt.money(doc["total"]),
                "refund": self.fmt.money(doc["refund"]),
                "profit": self.fmt.signed_money(doc["profit"]),
                "note": doc["note"] or "",
                "lines_raw": doc["lines"], "total_raw": doc["total"],
                "refund_raw": doc["refund"], "profit_raw": doc["profit"],
                "__tags": (doc["kind"],),
            })
        self.docs_tree.set_rows(rows)
        self.summary.configure(
            text=(f"{self.fmt.qty(len(rows))} سند   •   جمع برگشت: "
                  f"{self.fmt.money_t(sum(int(d['total']) for d in docs))}   •   "
                  f"اثر سود: {self.fmt.signed_money(sum(int(d['profit']) for d in docs))}"))
