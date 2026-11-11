# -*- coding: utf-8 -*-
from __future__ import annotations
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem)
from PySide6.QtCore import Qt
from .widgets import card, table, fill_table, info

class ChequesTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app; self.store = app.store; self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        c, cl = card("چک‌ها و سررسید")
        self.tree = table(["شماره","طرف حساب","مبلغ","سررسید","وضعیت"])
        cl.addWidget(self.tree)
        layout.addWidget(c, 1)
        self.refresh()

    def refresh(self):
        try:
            ch = self.store.cheques() if hasattr(self.store,"cheques") else []
        except Exception:
            ch = []
        rows = [[c.get("serial",""), c.get("party",""), self.fmt.money(c.get("amount",0)),
                 c.get("due_date",""), c.get("status","")] for c in ch]
        fill_table(self.tree, rows)
