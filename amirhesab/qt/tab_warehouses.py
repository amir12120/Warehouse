# -*- coding: utf-8 -*-
"""انبارها: مدیریت انبار، انبار پیش‌فرض، انتقال کالا و گزارش موجودی راکد."""
from __future__ import annotations

from PySide6.QtWidgets import (QHBoxLayout, QPushButton, QVBoxLayout, QWidget)

from ..core.services import StoreError
from .dialogs import (AgingDialog, ReconcileDialog, ReorderDialog, TransferDialog,
                      WarehouseFormDialog)
from .widgets import (card, confirm, danger_btn, error, fill_table, info, muted,
                      primary_btn, selected_id, table, warn)


class WarehouseTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)

        head, hl = card("انبارها")
        bar = QHBoxLayout()
        add = primary_btn("➕ انبار جدید")
        add.clicked.connect(self.add_warehouse)
        bar.addWidget(add)
        for text, handler in (("✏️ ویرایش", self.edit_warehouse),
                              ("⭐ انبار پیش‌فرض", self.set_default),
                              ("🔀 انتقال کالا", self.transfer),
                              ("🗄 آرشیو / بازگرداندن", self.toggle_archive),
                              ("📋 شمارش انبار", self.reconcile),
                              ("📉 حد سفارش", self.reorder),
                              ("📉 موجودی راکد", self.aging),
                              ("🔄 بروزرسانی", self.refresh)):
            button = QPushButton(text)
            button.clicked.connect(handler)
            bar.addWidget(button)
        delete = danger_btn("🗑 حذف")
        delete.clicked.connect(self.delete)
        bar.addWidget(delete)
        bar.addStretch(1)
        hl.addLayout(bar)
        layout.addWidget(head)

        list_card, body = card("وضعیت انبارها")
        self.tree = table(["نام انبار", "توضیح", "موجودی کل", "ارزش موجودی", "پیش‌فرض"])
        self.tree.doubleClicked.connect(self.edit_warehouse)
        body.addWidget(self.tree)
        self.summary = muted("")
        body.addWidget(self.summary)
        layout.addWidget(list_card, 1)

        history_card, hbody = card("آخرین انتقال‌های بین انبارها")
        self.history_tree = table(["تاریخ", "کالا", "از انبار", "به انبار", "تعداد", "توضیح"])
        hbody.addWidget(self.history_tree)
        layout.addWidget(history_card, 1)
        self.refresh()

    # ------------------------------------------------------------------ کمکی
    def _current(self):
        wid = selected_id(self.tree)
        if wid is None:
            warn(self, "انتخاب نشده", "اول یک انبار را از فهرست انتخاب کنید.")
            return None
        return self.store.warehouse(int(wid))

    # ------------------------------------------------------------------ کارها
    def add_warehouse(self) -> None:
        dialog = WarehouseFormDialog(self, self.store, self.fmt)
        if dialog.exec():
            self.refresh()
            self.app.refresh_all()
            info(self, "ثبت شد", "انبار جدید ثبت شد.")

    def edit_warehouse(self) -> None:
        warehouse = self._current()
        if not warehouse:
            return
        if WarehouseFormDialog(self, self.store, self.fmt, warehouse).exec():
            self.refresh()
            self.app.refresh_all()

    def set_default(self) -> None:
        warehouse = self._current()
        if not warehouse:
            return
        try:
            self.store.set_default_warehouse(int(warehouse["id"]))
        except StoreError as exc:
            error(self, "انجام نشد", str(exc))
            return
        self.refresh()
        self.app.refresh_all()
        info(self, "انجام شد", f"«{warehouse.get('name')}» انبار پیش‌فرض شد.")

    def transfer(self) -> None:
        if len(self.store.warehouses()) < 2:
            warn(self, "انتقال ممکن نیست", "برای انتقال، حداقل دو انبار لازم است.")
            return
        current = self._current_or_none()
        dialog = TransferDialog(self, self.store, self.fmt,
                               warehouse_id=int(current["id"]) if current else None)
        if dialog.exec() and dialog.result:
            self.refresh()
            self.app.refresh_all()
            info(self, "انتقال انجام شد", "موجودی بین انبارها منتقل شد.")

    def _current_or_none(self):
        wid = selected_id(self.tree)
        return self.store.warehouse(int(wid)) if wid else None

    def toggle_archive(self) -> None:
        warehouse = self._current()
        if not warehouse:
            return
        archived = not bool(warehouse.get("archived"))
        action = "آرشیو" if archived else "بازگرداندن به فهرست"
        if confirm(self, "تأیید", f"انبار «{warehouse.get('name')}» {action} شود؟"):
            try:
                self.store.set_warehouse_archived(int(warehouse["id"]), archived)
            except StoreError as exc:
                error(self, "انجام نشد", str(exc))
                return
            self.refresh()
            self.app.refresh_all()

    def reconcile(self) -> None:
        current = self._current_or_none()
        dialog = ReconcileDialog(self, self.store, self.fmt,
                                 warehouse_id=int(current["id"]) if current else None)
        if dialog.exec() and dialog.result:
            result = dialog.result
            self.refresh()
            self.app.refresh_all()
            if result.get("changed"):
                info(self, "شمارش ثبت شد",
                     f"{self.fmt.qty(result.get('lines') or 0)} کالا اصلاح شد.\n"
                     f"اختلاف ارزش: {self.fmt.money_t(result.get('total_diff_value') or 0)}")
            else:
                info(self, "بدون اختلاف", "موجودی دفتری با شمارش یکی بود؛ چیزی ثبت نشد.")

    def reorder(self) -> None:
        current = self._current_or_none()
        ReorderDialog(self, self.store, self.fmt,
                      warehouse_id=int(current["id"]) if current else None).exec()
        self.refresh()

    def aging(self) -> None:
        current = self._current_or_none()
        AgingDialog(self, self.store, self.fmt,
                    warehouse_id=int(current["id"]) if current else None).exec()

    def delete(self) -> None:
        warehouse = self._current()
        if not warehouse:
            return
        if not confirm(self, "حذف انبار",
                       f"انبار «{warehouse.get('name')}» حذف شود؟", danger=True):
            return
        try:
            self.store.delete_warehouse(int(warehouse["id"]))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.refresh()
        self.app.refresh_all()
        info(self, "حذف شد", "انبار حذف شد.")

    # ------------------------------------------------------------------ نمایش
    def refresh(self) -> None:
        try:
            summary_rows = self.store.warehouse_summary()
        except Exception:
            summary_rows = []
        try:
            default_id = self.store.default_warehouse_id()
        except Exception:
            default_id = None
        rows, ids = [], []
        total_qty = total_value = 0
        for item in summary_rows:
            ids.append(item.get("id"))
            qty = int(item.get("qty") or item.get("stock") or 0)
            value = int(item.get("value") or item.get("stock_value") or 0)
            total_qty += qty
            total_value += value
            rows.append([str(item.get("name") or ""),
                         str(item.get("note") or "—"),
                         self.fmt.qty(qty),
                         self.fmt.money(value),
                         "بله" if item.get("id") == default_id else ""])
        fill_table(self.tree, rows, ids)
        self.summary.setText(
            f"تعداد انبار: {self.fmt.qty(len(rows))}   •   "
            f"مجموع موجودی: {self.fmt.qty(total_qty)}   •   "
            f"ارزش کل: {self.fmt.money_t(total_value)}")
        try:
            history = self.store.transfer_history()
        except Exception:
            history = []
        fill_table(self.history_tree, [[
            self.fmt.date(row.get("jdate") or ""),
            str(row.get("product_name") or row.get("product") or ""),
            str(row.get("from_name") or row.get("from_warehouse") or ""),
            str(row.get("to_name") or row.get("to_warehouse") or ""),
            self.fmt.qty(row.get("qty") or 0),
            str(row.get("note") or ""),
        ] for row in history[:80]])
