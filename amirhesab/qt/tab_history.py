# -*- coding: utf-8 -*-
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from ..core.services import StoreError
from .widgets import card, confirm, error, fill_table, selected_id, table, warn


class HistoryTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        c, cl = card("تاریخچهٔ فاکتورها")
        bar = QHBoxLayout()
        self.kind_combo = QComboBox()
        self.kind_combo.addItems(["همه", "فروش", "خرید"])
        self.kind_combo.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.kind_combo)
        openb = QPushButton("نمایش")
        openb.clicked.connect(self.open_invoice)
        editb = QPushButton("ویرایش")
        editb.clicked.connect(self.edit_invoice)
        delb = QPushButton("حذف")
        delb.clicked.connect(self.delete_invoice)
        bar.addWidget(openb)
        bar.addWidget(editb)
        bar.addWidget(delb)
        cl.addLayout(bar)
        self.tree = table(["شماره", "تاریخ", "نوع", "طرف حساب", "جمع", "سود"])
        self.tree.doubleClicked.connect(self.open_invoice)
        cl.addWidget(self.tree)
        layout.addWidget(c, 1)
        self.refresh()

    def _kind(self):
        return {1: "sell", 2: "buy"}.get(self.kind_combo.currentIndex())

    def _id(self):
        return selected_id(self.tree)

    def refresh(self):
        try:
            invs = self.store.list_invoices(kind=self._kind())
        except Exception:
            invs = []
        rows, ids = [], []
        for inv in invs:
            ids.append(inv.get("id"))
            is_sell = inv["kind"] == "sell"
            rows.append([
                inv.get("invoice_no") or "—",
                self.fmt.date(inv["jdate"]),
                "فروش" if is_sell else "خرید",
                inv.get("party") or "—",
                self.fmt.money(inv["total"]),
                self.fmt.money(inv["profit"]) if is_sell else "—",
            ])
        fill_table(self.tree, rows, ids)

    def open_invoice(self):
        iid = self._id()
        if not iid:
            warn(self, "انتخاب نشده", "یک فاکتور را انتخاب کنید.")
            return
        self.app.show_invoice(int(iid))

    def edit_invoice(self):
        iid = self._id()
        if not iid:
            return
        self.app.edit_invoice(int(iid))

    def delete_invoice(self):
        iid = self._id()
        if not iid:
            return
        if not confirm(self, "حذف", "این فاکتور حذف شود؟ موجودی و سود اصلاح می‌شود."):
            return
        try:
            self.store.delete_invoice(int(iid))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.app.refresh_all()
