# -*- coding: utf-8 -*-
from __future__ import annotations
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem, QMessageBox, QComboBox)
from PySide6.QtCore import Qt
from ..core.services import StoreError
from .widgets import (card, table, fill_table, info, warn, error, confirm, primary_btn,
                      MoneyEntry)

class TillTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app; self.store = app.store; self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        c, cl = card("صندوق و دریافت از مشتری")
        row = QHBoxLayout()
        row.addWidget(QLabel("موجودی صندوق:"))
        self.balance_label = QLabel(""); row.addWidget(self.balance_label)
        cl.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("طرف حساب:")); self.party_entry = QLineEdit(); row2.addWidget(self.party_entry)
        row2.addWidget(QLabel("مبلغ:")); self.amount = MoneyEntry(value=0); row2.addWidget(self.amount)
        row2.addWidget(QLabel("نوع:")); self.kind_combo = QComboBox(); self.kind_combo.addItems(["دریافت از مشتری","پرداخت به تأمین‌کننده","سپرده","برداشت"]); row2.addWidget(self.kind_combo)
        cl.addLayout(row2)
        savebtn = primary_btn("💾 ثبت"); savebtn.clicked.connect(self.save); cl.addWidget(savebtn)
        self.tree = table(["تاریخ","نوع","طرف حساب","مبلغ","مانده"])
        cl.addWidget(self.tree)
        layout.addWidget(c, 1)
        self.refresh()

    def save(self):
        info(self, "ثبت", "ثبت صندوق در نسخهٔ Qt در دست توسعه است.")

    def refresh(self):
        try:
            self.balance_label.setText(self.fmt.money_t(self.store.cash_balance()))
        except Exception:
            pass
        try:
            mv = self.store.cash_movements()
        except Exception:
            mv = []
        rows = []
        for m in mv:
            rows.append([m.get("jdate",""), m.get("kind",""), m.get("party",""),
                         self.fmt.money(m.get("amount",0)), self.fmt.money(m.get("balance",0))])
        fill_table(self.tree, rows)
