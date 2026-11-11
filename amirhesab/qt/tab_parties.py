# -*- coding: utf-8 -*-
from __future__ import annotations
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem, QMessageBox)
from PySide6.QtCore import Qt
from ..core.services import StoreError
from .widgets import card, table, fill_table, info, warn, error, confirm

class PartiesTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app; self.store = app.store; self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        c, cl = card("مشتریان و تأمین‌کنندگان")
        row = QHBoxLayout()
        self.search_entry = QLineEdit(); row.addWidget(self.search_entry)
        ref = QPushButton("بروزرسانی"); ref.clicked.connect(self.refresh); row.addWidget(ref)
        cl.addLayout(row)
        self.tree = table(["نام","نوع","تلفن","مانده","آخرین گردش"])
        cl.addWidget(self.tree)
        layout.addWidget(c, 1)
        self.refresh()

    def refresh(self):
        try:
            parties = self.store.parties() if hasattr(self.store,"parties") else []
        except Exception:
            parties = []
        rows = []
        for p in parties:
            rows.append([p.get("name",""), p.get("kind",""), p.get("phone",""),
                         self.fmt.money(p.get("balance",0)), p.get("last_date","")])
        fill_table(self.tree, rows)
