# -*- coding: utf-8 -*-
from __future__ import annotations
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QComboBox, QTableWidget, QTableWidgetItem, QMessageBox)
from PySide6.QtCore import Qt
from ..core.services import StoreError
from .widgets import card, table, fill_table, info, warn, error, confirm, primary_btn

class CashTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app; self.store = app.store; self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        c, cl = card("خدمات و هزینه‌ها")
        row = QHBoxLayout()
        row.addWidget(QLabel("نوع:"))
        self.kind_combo = QComboBox(); self.kind_combo.addItems(["هزینه","خدمت"]); self.kind_combo.currentIndexChanged.connect(self._kind_changed)
        row.addWidget(self.kind_combo)
        row.addWidget(QLabel("تاریخ:"))
        self.date_y = QLineEdit(); row.addWidget(self.date_y)
        self.date_m = QLineEdit(); row.addWidget(self.date_m)
        self.date_d = QLineEdit(); row.addWidget(self.date_d)
        cl.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("عنوان:")); self.title_entry = QLineEdit(); row2.addWidget(self.title_entry)
        row2.addWidget(QLabel("دسته:")); self.category = QComboBox(); row2.addWidget(self.category)
        row2.addWidget(QLabel("مبلغ:")); self.amount = QLineEdit("0"); row2.addWidget(self.amount)
        cl.addLayout(row2)
        savebtn = primary_btn("💾 ذخیره"); savebtn.clicked.connect(self.save); cl.addWidget(savebtn)
        self.tree = table(["نوع","عنوان","دسته","مبلغ","تاریخ"])
        cl.addWidget(self.tree)
        layout.addWidget(c, 1)
        from ..core import jalali
        y,m,d = jalali.today()
        self.date_y.setText(str(y)); self.date_m.setText(str(m)); self.date_d.setText(str(d))
        self._kind_changed()
        self.refresh()

    def _kind_changed(self):
        kind = "expense" if self.kind_combo.currentIndex()==0 else "service"
        try:
            cats = self.store.cash_categories(kind)
        except Exception:
            cats = []
        self.category.clear()
        self.category.addItems(cats if cats else ["عمومی"])

    def save(self):
        kind = "expense" if self.kind_combo.currentIndex()==0 else "service"
        title = self.title_entry.text().strip()
        if not title:
            warn(self,"عنوان خالی","عنوان را بنویس."); return
        amount = int(self.amount.text() or 0)
        jy=int(self.date_y.text()); jm=int(self.date_m.text()); jd=int(self.date_d.text())
        try:
            self.store.add_cash_entry(kind, title, amount, jy, jm, jd, category=self.category.currentText())
        except Exception as exc:
            error(self,"ثبت نشد",str(exc)); return
        self.title_entry.clear(); self.amount.setText("0")
        self.app.refresh_all()
        info(self,"ثبت شد","ثبت شد.")

    def refresh(self):
        try:
            rows = self.store.list_cash_entries() if hasattr(self.store,"list_cash_entries") else []
        except Exception:
            rows = []
        # fallback: month cash entries
        try:
            from ..core import jalali
            y,m,d = jalali.today()
            rows = self.store.month_cash_entries(y, m)
        except Exception:
            rows = []
        out = []
        for r in rows:
            out.append([r.get("kind",""), r.get("title",""), r.get("category",""),
                        self.fmt.money(r.get("amount",0)), r.get("jdate","")])
        fill_table(self.tree, out)
        self.tree.row_count = lambda: self.tree.rowCount()
