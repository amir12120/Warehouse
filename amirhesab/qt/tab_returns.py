# -*- coding: utf-8 -*-
from __future__ import annotations
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem)
from PySide6.QtCore import Qt
from .widgets import card, table, fill_table, info

class ReturnsTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app; self.store = app.store; self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        c, cl = card("برگشت از فروش / خرید")
        self.tree = table(["شماره","تاریخ","نوع","طرف حساب","جمع"])
        cl.addWidget(self.tree)
        layout.addWidget(c, 1)
        self.refresh()

    def refresh(self):
        try:
            invs = self.store.list_invoices(kind="return") if hasattr(self.store,"list_invoices") else []
        except Exception:
            invs = []
        rows = [[inv.get("invoice_no","—"), self.fmt.date(inv["jdate"]), inv["kind"],
                 inv.get("party","—"), self.fmt.money(inv["total"])] for inv in invs]
        fill_table(self.tree, rows)
