# -*- coding: utf-8 -*-
from __future__ import annotations
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem)
from PySide6.QtCore import Qt
from ..core.services import StoreError
from .widgets import card, table, fill_table, info, warn, error, confirm

class WarehouseTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app; self.store = app.store; self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        c, cl = card("انبارها")
        self.tree = table(["نام انبار","توضیح","موجودی کل"])
        cl.addWidget(self.tree)
        layout.addWidget(c, 1)
        self.refresh()

    def refresh(self):
        try:
            whs = self.store.warehouses() if hasattr(self.store,"warehouses") else []
        except Exception:
            whs = []
        rows = []
        for w in whs:
            rows.append([w.get("name",""), w.get("note",""), ""])
        fill_table(self.tree, rows)
