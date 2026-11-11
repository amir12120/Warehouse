# -*- coding: utf-8 -*-
from __future__ import annotations
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QComboBox)
from PySide6.QtCore import Qt
from .widgets import card, table, fill_table, info

class ReportsTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app; self.store = app.store; self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        c, cl = card("سود و فروش ماهانه")
        self.months_tree = table(["ماه","فروش کالا","سود کالا","خدمات","هزینه","سود خالص","فاکتور"])
        cl.addWidget(self.months_tree)
        self.cash_tree = table(["تاریخ","نوع","عنوان","مبلغ"])
        cl.addWidget(self.cash_tree)
        layout.addWidget(c, 1)
        self.refresh()

    def refresh(self):
        months = self.store.months_summary()[:12]
        rows = []
        for m in months:
            rows.append([m["label"], self.fmt.money(m["sell_total"]), self.fmt.money(m["profit"]),
                         self.fmt.money(m["service_total"]), self.fmt.money(m["expense_total"]),
                         self.fmt.money(m["net_profit"]), self.fmt.qty(m["sell_count"])])
        fill_table(self.months_tree, rows)
        # cash entries of first month
        try:
            y,m = months[0]["jyear"], months[0]["jmonth"]
            ce = self.store.month_cash_entries(y,m)
            rows2 = [[r.get("jdate",""), r.get("kind",""), r.get("title",""),
                      self.fmt.money(r.get("amount",0))] for r in ce]
            fill_table(self.cash_tree, rows2)
        except Exception:
            pass
