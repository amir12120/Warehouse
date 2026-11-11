# -*- coding: utf-8 -*-
from __future__ import annotations
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem, QComboBox)
from PySide6.QtCore import Qt
from ..core.services import StoreError
from .widgets import card, table, fill_table, info, warn, error, confirm

class HistoryTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app; self.store = app.store; self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        c, cl = card("تاریخچهٔ فاکتورها")
        self.kind_combo = QComboBox(); self.kind_combo.addItems(["همه","فروش","خرید"])
        cl.addWidget(self.kind_combo)
        self.tree = table(["شماره","تاریخ","نوع","طرف حساب","جمع","سود"])
        cl.addWidget(self.tree)
        layout.addWidget(c, 1)
        self.refresh()

    def refresh(self):
        kind = None
        if self.kind_combo.currentIndex()==1: kind="sell"
        elif self.kind_combo.currentIndex()==2: kind="buy"
        try:
            invs = self.store.list_invoices(kind=kind)
        except Exception:
            invs = []
        rows = []
        for inv in invs:
            is_sell = inv["kind"]=="sell"
            rows.append([inv.get("invoice_no","—"), self.fmt.date(inv["jdate"]),
                         "فروش" if is_sell else "خرید", inv.get("party","—"),
                         self.fmt.money(inv["total"]), self.fmt.money(inv["profit"]) if is_sell else "—"])
        fill_table(self.tree, rows)
