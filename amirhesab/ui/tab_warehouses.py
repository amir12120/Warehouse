"""مدیریت انبارها: ساخت انبار، موجودی هر انبار، مغایرت‌گیری و کالاهای زیر حد سفارش.

ایدهٔ کلی (الگوبرداری از ERPNext): هر انبار دفتر گردش خودش را دارد و همهٔ
محاسبه‌ها از روی «گردش انبار» بازسازی می‌شوند؛ این صفحه فقط نمایش و ابزار ثبت
است و منبع حقیقت را تغییر نمی‌دهد.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, List, Optional

from ..core.services import (DuplicateWarehouse, StoreError, WarehouseInUse)
from .theme import COLORS, fonts
from .widgets import (Card, DateEntry, Dialog, QtyEntry, SortableTree, SplitFooter,
                      confirm, error, info, make_scroll_tree, warn)


class WarehouseTab(ttk.Frame):
    """مدیریت چند انباره: فهرست انبارها + موجودی هر انبار + ابزار انبارگردانی."""

    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._selected_id: Optional[int] = None
        self._warehouses: List[Dict[str, Any]] = []

        self._build_toolbar()
        self._build_stock_table()
        self._build_footer()
        self.refresh()

    # ------------------------------------------------------------------ ساخت
    def _build_toolbar(self):
        card = Card(self, "انبارها")
        card.pack(fill="x")
        body = card.body

        row = ttk.Frame(body, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="انبار فعال:", style="Field.TLabel").pack(
            side="right", padx=(0, 6))
        self.wh_var = tk.StringVar()
        self.wh_combo = ttk.Combobox(row, textvariable=self.wh_var, state="readonly",
                                     justify="right", width=24)
        self.wh_combo.pack(side="right", ipady=3)
        self.wh_combo.bind("<<ComboboxSelected>>", lambda e: self._select_warehouse())

        ttk.Button(row, text="➕ انبار جدید", style="Primary.TButton",
                   command=self.new_warehouse).pack(side="left", padx=(0, 6))
        ttk.Button(row, text="✏️ ویرایش نام", command=self.edit_warehouse).pack(
            side="left", padx=(0, 6))
        ttk.Button(row, text="⭐ پیش‌فرض", command=self.make_default).pack(
            side="left", padx=(0, 6))
        ttk.Button(row, text="🗄 آرشیو/بازگرداندن", command=self.toggle_archive).pack(
            side="left", padx=(0, 6))
        ttk.Button(row, text="🗑 حذف", style="Danger.TButton",
                   command=self.delete_warehouse).pack(side="left")

        actions = ttk.Frame(body, style="Card.TFrame")
        actions.pack(fill="x", pady=(10, 0))
        ttk.Button(actions, text="🔀 انتقال بین انبارها",
                   command=self.transfer_stock).pack(side="right", padx=(0, 6))
        ttk.Button(actions, text="🔢 انبارگردانی (مغایرت‌گیری)",
                   command=self.reconcile).pack(side="right", padx=(0, 6))
        ttk.Button(actions, text="⚠️ کالاهای زیر حد سفارش",
                   command=self.show_reorder).pack(side="right", padx=(0, 6))
        ttk.Button(actions, text="⏳ موجودی راکد",
                   command=self.show_aging).pack(side="right", padx=(0, 6))
        ttk.Button(actions, text="📄 کاردکس انبار فعال",
                   command=self.show_cardex).pack(side="right")

        summary = ttk.Frame(body, style="Card.TFrame")
        summary.pack(fill="x", pady=(10, 0))
        self.summary_label = ttk.Label(summary, text="", style="CardMuted.TLabel")
        self.summary_label.pack(anchor="e")

    def _build_stock_table(self):
        card = Card(self, "موجودی انبار انتخاب‌شده")
        card.pack(fill="both", expand=True, pady=(10, 0))
        columns = [
            {"key": "name", "title": "کالا", "width": 260, "anchor": "e"},
            {"key": "brand", "title": "برند", "width": 110, "anchor": "e"},
            {"key": "qty", "title": "موجودی", "width": 90, "anchor": "center",
             "sort": "qty_raw", "numeric": True},
            {"key": "unit_cost", "title": "میانگین خرید", "width": 120,
             "anchor": "center", "sort": "cost_raw", "numeric": True},
            {"key": "value", "title": "ارزش", "width": 130, "anchor": "center",
             "sort": "value_raw", "numeric": True},
            {"key": "reorder", "title": "حد سفارش", "width": 90, "anchor": "center",
             "sort": "reorder_raw", "numeric": True},
            {"key": "method", "title": "ارزش‌گذاری", "width": 110, "anchor": "center"},
            {"key": "unit", "title": "واحد", "width": 70, "anchor": "center"},
        ]
        self.tree = SortableTree(card.body, columns, height=12)
        self.tree.pack(fill="both", expand=True)
        self.tree.tree.tag_configure("low", foreground=COLORS["warn"])
        self.tree.tree.tag_configure("zero", foreground=COLORS["bad"])

    def _build_footer(self):
        footer = SplitFooter(self, style="TFrame")
        footer.pack(side="bottom", fill="x", pady=(8, 0))
        self.totals = ttk.Label(footer.meta, text="", style="Muted.TLabel",
                                wraplength=980, justify="right")
        self.totals.pack(side="right", fill="x", expand=True)
        ttk.Button(footer.actions, text="✏️ حد سفارش کالای انتخاب‌شده",
                   command=self.set_reorder).pack(side="left")
        ttk.Button(footer.actions, text="💱 روش ارزش‌گذاری کالا",
                   command=self.set_method).pack(side="left", padx=6)
        ttk.Button(footer.actions, text="📦 واحدهای کالا (کارتن/بسته)",
                   command=self.manage_uoms).pack(side="left", padx=6)

    # ------------------------------------------------------------------ کمکی
    def _selected_product_row(self) -> Optional[Dict[str, Any]]:
        row = self.tree.selected()
        if not row:
            warn(self, "کالا انتخاب نشده", "اول یک کالا را از فهرست انتخاب کنید.")
            return None
        return row

    def _select_warehouse(self):
        name = self.wh_var.get()
        match = next((w for w in self._warehouses if w["name"] == name), None)
        self._selected_id = int(match["id"]) if match else None
        self.refresh_stock()

    def _selected_warehouse_id(self) -> Optional[int]:
        return self._selected_id

    # ------------------------------------------------------------------ رخدادها
    def new_warehouse(self):
        dialog = WarehouseFormDialog(self, self.store, warehouse=None)
        if dialog.show():
            self.app.refresh_all()
            self.refresh()

    def edit_warehouse(self):
        warehouse = self.store.warehouse(self._selected_id or 0)
        if not warehouse:
            warn(self, "انبار انتخاب نشده", "اول یک انبار را از فهرست انتخاب کنید.")
            return
        dialog = WarehouseFormDialog(self, self.store, warehouse=warehouse)
        if dialog.show():
            self.app.refresh_all()
            self.refresh()

    def make_default(self):
        wid = self._selected_id
        if not wid:
            warn(self, "انبار انتخاب نشده", "اول یک انبار را از فهرست انتخاب کنید.")
            return
        warehouse = self.store.warehouse(wid)
        if confirm(self, "انبار پیش‌فرض",
                   f"انبار «{warehouse['name']}» به‌عنوان انبار پیش‌فرض همهٔ "
                   "فاکتورها انتخاب شود؟"):
            try:
                self.store.set_default_warehouse(wid)
            except StoreError as exc:
                error(self, "انجام نشد", str(exc))
                return
            self.app.refresh_all()
            self.refresh()

    def toggle_archive(self):
        wid = self._selected_id
        if not wid:
            warn(self, "انبار انتخاب نشده", "اول یک انبار را از فهرست انتخاب کنید.")
            return
        warehouse = self.store.warehouse(wid)
        archived = not bool(warehouse["archived"])
        action = "آرشیو" if archived else "بازگرداندن به فهرست"
        if not confirm(self, "تأیید", f"انبار «{warehouse['name']}» {action} شود؟"):
            return
        try:
            self.store.set_warehouse_archived(wid, archived)
        except StoreError as exc:
            error(self, "انجام نشد", str(exc))
            return
        self.app.refresh_all()
        self.refresh()

    def delete_warehouse(self):
        wid = self._selected_id
        if not wid:
            warn(self, "انبار انتخاب نشده", "اول یک انبار را از فهرست انتخاب کنید.")
            return
        warehouse = self.store.warehouse(wid)
        if not confirm(self, "حذف انبار",
                       f"انبار «{warehouse['name']}» برای همیشه حذف شود؟\n\n"
                       "فقط انبارهای بدون هیچ گردشی قابل حذف هستند.", ok_text="بله، حذف کن",
                       danger=True):
            return
        try:
            self.store.delete_warehouse(wid)
        except (StoreError, WarehouseInUse) as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.app.refresh_all()
        self.refresh()

    def reconcile(self):
        wid = self._selected_id
        if not wid:
            warn(self, "انبار انتخاب نشده", "اول یک انبار را از فهرست انتخاب کنید.")
            return
        dialog = ReconcileDialog(self, self.store, self.fmt, wid)
        if dialog.show():
            self.app.refresh_all()
            self.refresh()

    def transfer_stock(self):
        """انتقال کالای انتخاب‌شده به انبار دیگر (موجودی و بهای تمام‌شده حفظ می‌شود)."""
        row = self._selected_product_row()
        if not row:
            return
        dialog = TransferDialog(self, self.store, self.fmt, self._selected_id,
                                int(row["__iid"]))
        if dialog.show():
            self.app.refresh_all()
            self.refresh()

    def show_aging(self):
        AgingDialog(self, self.store, self.fmt, self._selected_id).show()

    def show_reorder(self):
        rows = self.store.reorder_report(warehouse_id=self._selected_id)
        dialog = ReportDialog(self, f"کالاهای زیر حد سفارش — {self.wh_var.get()}",
                              rows, kind="reorder")
        dialog.show()

    def show_cardex(self):
        wid = self._selected_id
        if not wid:
            warn(self, "انبار انتخاب نشده", "اول یک انبار را از فهرست انتخاب کنید.")
            return
        row = self.tree.selected()
        if not row:
            warn(self, "کالا انتخاب نشده", "اول یک کالا را از فهرست انتخاب کنید.")
            return
        dialog = CardexDialog(self, self.store, self.fmt, int(row["__iid"]), wid)
        dialog.show()

    def set_reorder(self):
        row = self._selected_product_row()
        if not row:
            return
        dialog = ReorderDialog(self, self.store, self.fmt, row)
        if dialog.show():
            self.refresh()

    def set_method(self):
        row = self._selected_product_row()
        if not row:
            return
        dialog = MethodDialog(self, self.store, row)
        if dialog.show():
            self.app.refresh_all()
            self.refresh()

    def manage_uoms(self):
        """تعریف واحدهای فرعی کالا (مثل کارتن ۱۲ عددی) برای همین انبار."""
        row = self._selected_product_row()
        if not row:
            return
        dialog = UomDialog(self, self.store, self.fmt, int(row["__iid"]),
                           self._selected_id)
        dialog.show()
        self.refresh()

    # ------------------------------------------------------------------ بروزرسانی
    def refresh(self):
        self._warehouses = self.store.warehouses(include_archived=True)
        names = [w["name"] for w in self._warehouses]
        self.wh_combo.configure(values=names)
        if self._warehouses:
            current = next((w for w in self._warehouses
                            if int(w["id"]) == self._selected_id), None)
            if current:
                self.wh_var.set(current["name"])
            else:
                default = self.store.default_warehouse()
                self.wh_var.set(default["name"] if default else names[0])
                self._select_warehouse()
        else:
            self.wh_var.set("")
            self._selected_id = None
            self.tree.set_rows([])
        self._render_summary()

    def refresh_stock(self):
        wid = self._selected_warehouse_id()
        if not wid:
            self.tree.set_rows([])
            return
        rows_data = self.store.warehouse_stock_rows(warehouse_id=wid)
        low = self.store.low_stock()
        rows = []
        total_value = 0
        total_qty = 0
        for p in rows_data:
            qty = int(p["qty"])
            value = int(p["stock_value"])
            total_value += value if qty > 0 else 0
            total_qty += qty
            tags = []
            reorder_level = int(p.get("reorder_level") or 0)
            if qty <= 0:
                tags.append("zero")
            elif reorder_level and qty <= reorder_level:
                tags.append("low")
            elif qty <= low:
                tags.append("low")
            rows.append({
                "__iid": str(p["product_id"]),
                "name": p["name"],
                "brand": p["brand"] or "—",
                "qty": self.fmt.qty(qty),
                "unit_cost": self.fmt.money(p["unit_cost"]),
                "value": self.fmt.money(value),
                "reorder": self.fmt.qty(reorder_level) if reorder_level else "—",
                "method": "FIFO" if p.get("valuation_method") == "fifo" else "میانگین",
                "unit": p["unit"],
                "qty_raw": qty, "cost_raw": int(p["unit_cost"]),
                "value_raw": value, "reorder_raw": reorder_level,
                "__tags": tuple(tags),
            })
        self.tree.set_rows(rows)
        warehouse = self.store.warehouse(wid) or {}
        self.totals.configure(
            text=(f"تعداد کالا: {self.fmt.qty(len(rows))}   •   "
                  f"مجموع موجودی: {self.fmt.qty(total_qty)}   •   "
                  f"ارزش انبار «{warehouse.get('name', '')}»: "
                  f"{self.fmt.money_t(total_value)}"))

    def _render_summary(self):
        summary = self.store.warehouse_summary()
        parts = []
        for s in summary:
            marker = "⭐" if int(s["is_default"]) else ("🗄" if s["archived"] else "  ")
            parts.append(f"{marker} {s['name']}: {self.fmt.qty(s['qty'])} عدد / "
                         f"{self.fmt.money_t(s['value'])}")
        self.summary_label.configure(text="   •   ".join(parts) if parts else "انباری ثبت نشده است.")


# ------------------------------------------------------------------ دیالوگ‌ها


class WarehouseFormDialog(Dialog):
    def __init__(self, parent, store, warehouse=None):
        is_new = warehouse is None
        super().__init__(parent, "انبار جدید" if is_new else
                         f"ویرایش: {warehouse['name']}", width=460)
        self.store = store
        self.warehouse = warehouse
        self.result = None

        ttk.Label(self.body, text="نام انبار *", style="Field.TLabel").pack(
            anchor="e", pady=(0, 4))
        self.name_entry = tk.Entry(self.body, width=28, justify="right",
                                   font=fonts()["base"], bd=1, relief="solid",
                                   highlightthickness=0, bg="white")
        self.name_entry.pack(anchor="e", fill="x", ipady=4)
        if warehouse:
            self.name_entry.insert(0, warehouse["name"])

        ttk.Label(self.body, text="توضیح (اختیاری)", style="Field.TLabel").pack(
            anchor="e", pady=(10, 4))
        self.note_entry = tk.Entry(self.body, width=28, justify="right",
                                   font=fonts()["base"], bd=1, relief="solid",
                                   highlightthickness=0, bg="white")
        self.note_entry.pack(anchor="e", fill="x", ipady=4)
        if warehouse:
            self.note_entry.insert(0, warehouse.get("note") or "")

        self.add_buttons(ok_text="ثبت انبار" if is_new else "ذخیرهٔ تغییرات",
                         on_ok=self._save)
        self.after(60, lambda: self.name_entry.focus_set())

    def _save(self):
        try:
            self.result = self.store.save_warehouse(
                self.name_entry.get(), note=self.note_entry.get().strip(),
                wid=int(self.warehouse["id"]) if self.warehouse else None)
        except DuplicateWarehouse as exc:
            error(self, "نام تکراری", str(exc))
            return
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        self.destroy()


class ReconcileDialog(Dialog):
    """انبارگردانی: موجودی شمارش‌شدهٔ واقعی هر کالا را وارد می‌کنیم.

    به‌جای جدول فقط‌خواندنی، کنار هر کالا یک کادر ورودی گذاشته می‌شود تا عددِ
    شمارش‌شده را وارد کنیم؛ سطر خالی یعنی «بدون تغییر».
    """

    def __init__(self, parent, store, fmt, warehouse_id):
        warehouse = store.warehouse(warehouse_id) or {}
        super().__init__(parent, "انبارگردانی (مغایرت‌گیری)", width=720)
        self.store = store
        self.fmt = fmt
        self.wid = warehouse_id
        self.result = None
        self.rows: List[Dict[str, Any]] = []

        ttk.Label(self.body,
                  text=(f"موجودی دفتری انبار «{warehouse.get('name', '')}» را با شمارش "
                        "واقعی مقایسه کنید.\n"
                        "فقط سطرهایی که عدد وارد کنید اصلاح می‌شوند؛ سطر خالی یعنی بدون "
                        "تغییر."),
                  style="CardMuted.TLabel", justify="right").pack(anchor="e", fill="x",
                                                                  pady=(0, 8))

        preview = store.reconcile_preview(warehouse_id)
        if not preview:
            ttk.Label(self.body, text="در این انبار کالایی با موجودی مثبت نیست.",
                      style="Card.TLabel", justify="right").pack(anchor="e", fill="x")
            self.add_buttons(ok_text="بستن", cancel_text=None)
            return

        head = ttk.Frame(self.body, style="Card.TFrame")
        head.pack(fill="x", pady=(0, 4))
        for label, width in (("کالا", 30), ("دفتری", 10), ("شمارش واقعی", 12),
                             ("اختلاف", 10)):
            ttk.Label(head, text=label, style="Field.TLabel", width=width,
                      anchor="e" if label == "کالا" else "center").pack(
                side="right", padx=2)

        canvas = tk.Canvas(self.body, highlightthickness=0, bd=0, bg="white")
        scroll = ttk.Scrollbar(self.body, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas, style="Card.TFrame")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="ne")
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="right", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        # عرض ستون‌ها باید با عرض بوم هم‌تراز بماند (باید به bind قبلی اضافه شود،
        # وگرنه همان را جایگزین می‌کند و اسکرول عمودی از کار می‌افتد)
        inner.bind("<Configure>",
                   lambda e: canvas.itemconfigure(0, width=e.width), add="+")

        for item in preview:
            line = ttk.Frame(inner, style="Card.TFrame")
            line.pack(fill="x", pady=1)
            pid = int(item["product_id"])
            ledger = int(item["ledger_qty"])
            ttk.Label(line, text=item["name"], style="Card.TLabel", width=30,
                      anchor="e").pack(side="right", padx=2)
            ttk.Label(line, text=self.fmt.qty(ledger), style="CardMuted.TLabel",
                      width=10, anchor="center").pack(side="right", padx=2)
            entry = QtyEntry(line, value=ledger, width=12)
            entry.pack(side="right", padx=2, ipady=2)
            diff_label = ttk.Label(line, text="—", style="CardMuted.TLabel",
                                   width=10, anchor="center")
            diff_label.pack(side="right", padx=2)
            entry.bind("<KeyRelease>",
                       lambda e, p=pid, d=diff_label, en=entry, lg=ledger:
                       self._update_diff(d, en, lg))
            self.rows.append({"product_id": pid, "ledger": ledger,
                              "entry": entry, "diff": diff_label})

        self.add_buttons(ok_text="ثبت نتیجهٔ شمارش", on_ok=self._save)

    @staticmethod
    def _update_diff(label, entry, ledger: int):
        raw = entry.get().strip()
        if not raw:
            label.configure(text="—", style="CardMuted.TLabel")
            return
        try:
            counted = int(raw)
        except ValueError:
            label.configure(text="؟", style="Warn.TLabel")
            return
        diff = counted - ledger
        label.configure(text=(f"+{diff}" if diff > 0 else str(diff)),
                        style="Money.TLabel" if diff == 0 else "Warn.TLabel")

    def _save(self):
        counts: Dict[int, int] = {}
        for row in self.rows:
            raw = row["entry"].get().strip()
            if not raw:
                continue
            try:
                counted = int(raw)
            except ValueError:
                warn(self, "عدد نامعتبر",
                     f"برای کالایی با شمارش «{raw}» عدد صحیح وارد کنید.")
                return
            if counted != row["ledger"]:
                counts[row["product_id"]] = counted
        if not counts:
            info(self, "چیزی تغییر نکرد",
                 "هیچ اختلافی بین شمارش واقعی و موجودی دفتری پیدا نشد.")
            self.destroy()
            return
        if not confirm(self, "ثبت انبارگردانی",
                       f"{len(counts)} کالا اصلاح شود؟\n\n"
                       "اختلاف هر کالا به‌صورت یک گردش انبار ثبت می‌شود و سابقهٔ "
                       "کاردکس حفظ می‌ماند.", ok_text="بله، ثبت کن"):
            return
        try:
            self.result = self.store.post_reconcile(self.wid, counts,
                                                    note="انبارگردانی از صفحه")
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        info(self, "انبارگردانی ثبت شد",
             f"{self.result['lines']} کالا اصلاح شد.\n"
             f"ارزش اختلاف: {self.fmt.money_t(self.result['total_diff_value'])}")
        self.destroy()


class ReportDialog(Dialog):
    def __init__(self, parent, title, rows, kind="reorder"):
        super().__init__(parent, title, width=820)
        self.fmt = parent.fmt
        columns = [
            {"key": "name", "title": "کالا", "width": 300, "anchor": "e"},
            {"key": "qty", "title": "موجودی", "width": 100, "anchor": "center"},
            {"key": "reorder", "title": "حد سفارش", "width": 100, "anchor": "center"},
            {"key": "shortage", "title": "کمبود", "width": 100, "anchor": "center"},
            {"key": "unit_cost", "title": "میانگین خرید", "width": 120, "anchor": "center"},
        ]
        frame, tree = make_scroll_tree(self.body, columns, height=14)
        frame.pack(fill="both", expand=True)
        if not rows:
            tree.insert("", "end", values=("—", "—", "—", "—", "—"))
        for r in rows:
            reorder = int(r.get("reorder_level") or 0)
            qty = int(r.get("qty") or 0)
            shortage = max(0, reorder - qty)
            tree.insert("", "end", values=(
                r["name"], self.fmt.qty(qty), self.fmt.qty(reorder),
                self.fmt.qty(shortage), self.fmt.money(r.get("unit_cost") or 0)))
        self.add_buttons(ok_text="بستن", cancel_text=None)


class CardexDialog(Dialog):
    def __init__(self, parent, store, fmt, product_id, warehouse_id):
        warehouse = store.warehouse(warehouse_id) or {}
        product = store.product(product_id) or {}
        super().__init__(parent,
                         f"کاردکس: {product.get('name', '')} — {warehouse.get('name', '')}",
                         width=880)
        self.fmt = fmt
        rows = store.cardex(product_id, warehouse_id=warehouse_id)
        frame, tree = make_scroll_tree(self.body, [
            {"key": "date", "title": "تاریخ", "width": 110, "anchor": "e"},
            {"key": "kind", "title": "نوع", "width": 90, "anchor": "center"},
            {"key": "party", "title": "طرف حساب", "width": 220, "anchor": "e"},
            {"key": "qty", "title": "تعداد", "width": 80, "anchor": "center"},
            {"key": "cost", "title": "قیمت واحد", "width": 130, "anchor": "center"},
            {"key": "balance", "title": "مانده", "width": 80, "anchor": "center"},
        ], height=14)
        frame.pack(fill="both", expand=True)
        kinds = {"buy": "خرید", "sell": "فروش", "adjust": "اصلاح",
                 "transfer_out": "انتقال (خروج)",
                 "transfer_in": "انتقال (ورود)"}
        if not rows:
            tree.insert("", "end", values=("—", "—", "هنوز گردشی ثبت نشده", "", "", ""))
        for row in reversed(rows):
            tree.insert("", "end", values=(
                fmt.date(row["jdate"]), kinds.get(row["kind"], row["kind"]),
                row["party"] or row["note"] or "—", fmt.qty(row["qty"]),
                fmt.money(row["unit_cost"]), fmt.qty(row["balance"])))
        self.add_buttons(ok_text="بستن", cancel_text=None)


class TransferDialog(Dialog):
    """انتقال یک کالا از انبار فعلی به انبار دیگر.

    موجودی مبدأ به‌صورت زنده نشان داده می‌شود تا اشتباهِ انتقال بیشتر از موجودی
    پیش نیاید. مبلغ انتقال همان بهای تمام‌شدهٔ مبدأ است و در مقصد با همان مبلغ
    وارد می‌شود؛ پس سود و ارزش کل انبارها تغییر نمی‌کند.
    """

    def __init__(self, parent, store, fmt, warehouse_id, product_id):
        product = store.product(product_id) or {}
        super().__init__(parent, f"انتقال کالا: {product.get('name', '')}", width=560)
        self.store = store
        self.fmt = fmt
        self.product_id = int(product_id)
        self.result = None
        self._warehouses = store.warehouses()
        self._by_name = {w["name"]: int(w["id"]) for w in self._warehouses}
        self._by_id = {int(w["id"]): w["name"] for w in self._warehouses}
        body = self.body

        ttk.Label(body, text=product.get("name", ""), style="Card.TLabel",
                  justify="right").pack(anchor="e")
        ttk.Label(body, text=f"واحد: {product.get('unit', 'عدد')}",
                  style="CardMuted.TLabel").pack(anchor="e", pady=(0, 8))

        row = ttk.Frame(body, style="Card.TFrame")
        row.pack(fill="x", pady=(0, 6))
        ttk.Label(row, text="از انبار:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.from_var = tk.StringVar()
        self.from_combo = ttk.Combobox(row, textvariable=self.from_var, state="readonly",
                                       justify="right", width=22,
                                       values=[w["name"] for w in self._warehouses])
        self.from_combo.pack(side="right", ipady=3)
        self.from_combo.bind("<<ComboboxSelected>>", lambda e: self._refresh_stock())

        row = ttk.Frame(body, style="Card.TFrame")
        row.pack(fill="x", pady=6)
        ttk.Label(row, text="به انبار:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.to_var = tk.StringVar()
        self.to_combo = ttk.Combobox(row, textvariable=self.to_var, state="readonly",
                                     justify="right", width=22,
                                     values=[w["name"] for w in self._warehouses])
        self.to_combo.pack(side="right", ipady=3)

        self.stock_label = ttk.Label(body, text="", style="CardMuted.TLabel",
                                     justify="right")
        self.stock_label.pack(anchor="e", pady=(4, 6))

        row = ttk.Frame(body, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="تعداد:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.qty_entry = QtyEntry(row, value=1, width=10)
        self.qty_entry.pack(side="right", ipady=3, padx=(0, 16))
        ttk.Label(row, text="تاریخ:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.date = DateEntry(row)
        self.date.pack(side="right")

        ttk.Label(body, text="توضیح (اختیاری)", style="Field.TLabel").pack(
            anchor="e", pady=(10, 4))
        self.note_entry = tk.Entry(body, width=32, justify="right", font=fonts()["base"],
                                   bd=1, relief="solid", highlightthickness=0, bg="white")
        self.note_entry.pack(anchor="e", fill="x", ipady=4)

        if warehouse_id and int(warehouse_id) in self._by_id:
            self.from_var.set(self._by_id[int(warehouse_id)])
        elif self._warehouses:
            self.from_var.set(self.store.default_warehouse()["name"])
        others = [w["name"] for w in self._warehouses
                  if w["name"] != self.from_var.get()]
        if others:
            self.to_var.set(others[0])
        elif self._warehouses:
            self.to_var.set(self._warehouses[0]["name"])
        self._refresh_stock()

        self.add_buttons(ok_text="ثبت انتقال", on_ok=self._save)
        self.after(60, lambda: self.qty_entry.focus_set())

    def _from_id(self) -> Optional[int]:
        return self._by_name.get(self.from_var.get())

    def _to_id(self) -> Optional[int]:
        return self._by_name.get(self.to_var.get())

    def _refresh_stock(self):
        wid = self._from_id()
        if not wid:
            self.stock_label.configure(text="")
            return
        stock = self.store.stock_in_warehouse(self.product_id, wid)
        self.stock_label.configure(
            text=(f"موجودی این کالا در انبار مبدأ: {self.fmt.qty(stock['qty'])} "
                  f"• میانگین خرید: {self.fmt.money_t(stock['avg_cost'])}"))

    def _save(self):
        to_id = self._to_id()
        if not to_id:
            warn(self, "انبار مقصد", "انبار مقصد را انتخاب کنید.")
            return
        date = self.date.get()
        if not date:
            warn(self, "تاریخ نامعتبر", "تاریخ را به‌صورت 1405/07/22 وارد کنید.")
            return
        qty = self.qty_entry.get_value(0) or 0
        try:
            self.result = self.store.transfer_stock(
                self.product_id, self._from_id(), to_id, qty, date[0], date[1], date[2],
                note=self.note_entry.get().strip())
        except StoreError as exc:
            error(self, "انتقال انجام نشد", str(exc))
            return
        info(self, "انتقال ثبت شد",
             f"{self.fmt.qty(self.result['qty'])} {self.result['product']} از "
             f"«{self.result['from_name']}» به «{self.result['to_name']}» منتقل شد.\n\n"
             f"موجودی باقی‌مانده در مبدأ: {self.fmt.qty(self.result['stock_in_source'])}\n"
             f"ارزش انتقال: {self.fmt.money_t(self.result['value'])}\n\n"
             "ارزش کل انبارها تغییر نمی‌کند؛ فقط جابه‌جا می‌شود.")
        self.destroy()


class AgingDialog(Dialog):
    """گزارش کالاهایی که مدت‌ها فروش/گردشی نداشته‌اند (سرمایهٔ خوابیده)."""

    def __init__(self, parent, store, fmt, warehouse_id):
        super().__init__(parent, "موجودی راکد (کالاهای بدون گردش)", width=880)
        self.store = store
        self.fmt = fmt
        self.warehouse_id = warehouse_id
        body = self.body

        row = ttk.Frame(body, style="Card.TFrame")
        row.pack(fill="x", pady=(0, 8))
        ttk.Label(row, text="چند روز بدون گردش باشد؟", style="Field.TLabel").pack(
            side="right", padx=(0, 6))
        self.days_entry = QtyEntry(row, value=90, width=8)
        self.days_entry.pack(side="right", ipady=3)
        ttk.Button(row, text="نمایش", style="Primary.TButton",
                   command=self.refresh_rows).pack(side="right", padx=8)
        self.summary = ttk.Label(row, text="", style="CardMuted.TLabel")
        self.summary.pack(side="left")

        self.tree = SortableTree(body, [
            {"key": "name", "title": "کالا", "width": 260, "anchor": "e"},
            {"key": "warehouse", "title": "انبار", "width": 130, "anchor": "e"},
            {"key": "qty", "title": "موجودی", "width": 80, "sort": "qty_raw",
             "numeric": True},
            {"key": "cost", "title": "میانگین خرید", "width": 120, "anchor": "center"},
            {"key": "value", "title": "ارزش", "width": 130, "sort": "value_raw",
             "numeric": True},
            {"key": "last", "title": "آخرین گردش", "width": 110, "anchor": "center"},
            {"key": "idle", "title": "روز راکد", "width": 90, "sort": "idle_raw",
             "numeric": True},
        ], height=12)
        self.tree.pack(fill="both", expand=True)
        self.add_buttons(ok_text="بستن", cancel_text=None)
        self.refresh_rows()

    def refresh_rows(self):
        days = self.days_entry.get_value(90) or 90
        rows = self.store.aging_report(days, warehouse_id=self.warehouse_id)
        total_value = sum(int(r["value"] or 0) for r in rows)
        self.summary.configure(
            text=(f"{self.fmt.qty(len(rows))} قلم • "
                  f"{self.fmt.money_t(total_value)}"))
        self.tree.set_rows([
            {
                "__iid": f"{r['warehouse_id']}-{r['product_id']}",
                "name": r["name"],
                "warehouse": r["warehouse_name"],
                "qty": self.fmt.qty(r["qty"]),
                "cost": self.fmt.money(r["avg_cost"]),
                "value": self.fmt.money(r["value"]),
                "last": self.fmt.date(r["last_jdate"]) if r["last_jdate"] else "—",
                "idle": self.fmt.qty(r["days_idle"]) if r["days_idle"] else "—",
                "qty_raw": int(r["qty"]), "value_raw": int(r["value"]),
                "idle_raw": int(r["days_idle"] or 0),
            }
            for r in rows
        ])


class UomDialog(Dialog):
    """واحدهای شمارش فرعی یک کالا و ضریب تبدیل آن‌ها به واحد پایه.

    مثال: واحد پایه «عدد» است و «کارتن» با ضریب ۱۲ تعریف می‌شود؛ ستون «معادل»
    نشان می‌دهد موجودی فعلی این انبار چند کارتن است. تعریف‌ها در فاکتورهای
    قبلی اثری نمی‌گذارند و فقط برای شمارش/خرید بسته‌ای استفاده می‌شوند.
    """

    def __init__(self, parent, store, fmt, product_id, warehouse_id):
        product = store.product(product_id) or {}
        super().__init__(parent, f"واحدهای شمارش: {product.get('name', '')}", width=680)
        self.store = store
        self.fmt = fmt
        self.product_id = int(product_id)
        self.warehouse_id = warehouse_id
        self.base_unit = str(product.get("unit") or "عدد")
        self.stock = (store.stock_in_warehouse(self.product_id, warehouse_id)["qty"]
                      if warehouse_id else int(product.get("stock") or 0))
        body = self.body

        ttk.Label(body,
                  text=(f"واحد پایه: {self.base_unit}   •   موجودی این انبار: "
                        f"{self.fmt.qty(self.stock)}"),
                  style="CardMuted.TLabel", justify="right").pack(anchor="e", pady=(0, 6))

        self.tree = SortableTree(body, [
            {"key": "unit", "title": "واحد فرعی", "width": 220, "anchor": "e"},
            {"key": "factor", "title": "ضریب (چند واحد پایه)", "width": 180,
             "anchor": "center", "sort": "factor_raw", "numeric": True},
            {"key": "equivalent", "title": "معادل موجودی", "width": 150,
             "anchor": "center"},
        ], height=7)
        self.tree.pack(fill="both", expand=True)

        form = ttk.Frame(body, style="Card.TFrame")
        form.pack(fill="x", pady=(10, 0))
        ttk.Label(form, text="واحد:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.unit_var = tk.StringVar()
        names = [u["name"] for u in store.uoms()]
        self.unit_combo = ttk.Combobox(form, textvariable=self.unit_var, width=16,
                                       justify="right", values=names)
        self.unit_combo.pack(side="right", ipady=3, padx=(0, 10))
        ttk.Label(form, text="ضریب:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.factor = QtyEntry(form, value=12, width=8)
        self.factor.pack(side="right", ipady=3, padx=(0, 10))
        ttk.Button(form, text="➕ افزودن / ویرایش", style="Primary.TButton",
                   command=self._add).pack(side="right")
        ttk.Button(form, text="🗑 حذف واحد انتخاب‌شده",
                   command=self._delete).pack(side="left")

        ttk.Label(body,
                  text=("ضریب یعنی هر واحد فرعی چند واحد پایه است (مثلاً کارتن = ۱۲).\n"
                        "این تعریف برای شمارش و سفارش بسته‌ای است و موجودی انبار را تغییر نمی‌دهد."),
                  style="CardMuted.TLabel", justify="right").pack(anchor="e", pady=(8, 0))

        self.add_buttons(ok_text="بستن", cancel_text=None)
        self._refresh()

    def _refresh(self):
        rows = self.store.product_uoms(self.product_id)
        self.tree.set_rows([
            {
                "__iid": str(row["id"]),
                "unit": row["name"],
                "factor": self.fmt.num(int(row["factor"])),
                "equivalent": self.fmt.qty(int(self.stock * float(row["factor"]))),
                "factor_raw": int(row["factor"]),
            }
            for row in rows
        ])

    def _add(self):
        name = self.unit_var.get().strip()
        if not name:
            warn(self, "واحد خالی است", "نام واحد فرعی را بنویسید.")
            return
        if name == self.base_unit:
            warn(self, "واحد پایه",
                 f"«{self.base_unit}» واحد پایهٔ این کالاست؛ برای آن ضریب تعریف نمی‌شود.")
            return
        factor = self.factor.get_value(0) or 0
        if factor <= 1:
            warn(self, "ضریب نامعتبر", "ضریب باید بزرگ‌تر از ۱ باشد (مثلاً ۱۲ برای کارتن).")
            return
        try:
            existing = {u["name"] for u in self.store.uoms()}
            if name not in existing:
                self.store.save_uom(name)
            self.store.set_product_uom(self.product_id, name, factor)
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        self.unit_var.set("")
        self.factor.set_value(12)
        self._refresh()

    def _delete(self):
        row = self.tree.selected()
        if not row:
            warn(self, "واحد انتخاب نشده", "اول یک واحد فرعی را از فهرست انتخاب کنید.")
            return
        if not confirm(self, "حذف واحد",
                       f"تعریف واحد «{row['unit']}» برای این کالا حذف شود؟\n"
                       "موجودی انبار تغییر نمی‌کند."):
            return
        self.store.delete_product_uom(self.product_id, int(row["__iid"]))
        self._refresh()


class ReorderDialog(Dialog):
    def __init__(self, parent, store, fmt, row):
        super().__init__(parent, f"حد سفارش: {row['name']}", width=420)
        self.store = store
        self.result = None
        self.pid = int(row["__iid"])
        ttk.Label(self.body,
                  text=(f"موجودی فعلی این انبار: {row['qty']}\n"
                        "اگر موجودی به این عدد رسید (یا کمتر شد)، کالا در گزارش "
                        "«کالاهای زیر حد سفارش» نمایش داده می‌شود.\n"
                        "برای غیرفعال کردن، عدد صفر را وارد کن."),
                  style="CardMuted.TLabel", justify="right").pack(anchor="e", fill="x",
                                                                  pady=(0, 8))
        frame = ttk.Frame(self.body, style="Card.TFrame")
        frame.pack(fill="x")
        ttk.Label(frame, text="حد سفارش:", style="Field.TLabel").pack(
            side="right", padx=(0, 6))
        self.entry = QtyEntry(frame, value=int(row.get("reorder_raw") or 0), width=10)
        self.entry.pack(side="right", ipady=3)
        self.add_buttons(ok_text="ذخیره", on_ok=self._save)

    def _save(self):
        value = self.entry.get_value(0)
        if value is None:
            warn(self, "عدد نامعتبر", "حد سفارش را به‌صورت عدد صحیح وارد کن.")
            return
        self.store.set_reorder_level(self.pid, int(value))
        self.result = True
        self.destroy()


class MethodDialog(Dialog):
    def __init__(self, parent, store, row):
        super().__init__(parent, f"روش ارزش‌گذاری: {row['name']}", width=460)
        self.store = store
        self.result = None
        self.pid = int(row["__iid"])
        ttk.Label(self.body,
                  text=("روش ارزش‌گذاری مشخص می‌کند بهای تمام‌شدهٔ فروش از کدام "
                        "خرید محاسبه شود:\n\n"
                        "• میانگین متحرک: میانگین وزنی همهٔ خریدهای آن انبار\n"
                        "• FIFO: اولین ورود، اولین خروج (قدیمی‌ترین خرید اول مصرف می‌شود)"),
                  style="CardMuted.TLabel", justify="right").pack(anchor="e", fill="x",
                                                                  pady=(0, 8))
        self.var = tk.StringVar(value="fifo" if row.get("method") == "FIFO" else "moving")
        for value, label in (("moving", "میانگین متحرک"), ("fifo", "FIFO")):
            ttk.Radiobutton(self.body, text=label, value=value, variable=self.var,
                            style="Card.TRadiobutton").pack(anchor="e", pady=2)
        self.add_buttons(ok_text="ذخیره", on_ok=self._save)

    def _save(self):
        try:
            self.store.set_valuation_method(self.pid, self.var.get())
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        self.store.recalc_product(self.pid)
        self.result = True
        self.destroy()
