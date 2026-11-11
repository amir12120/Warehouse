# -*- coding: utf-8 -*-
from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from ..core import jalali
from ..core.services import StoreError, categories_for
from .widgets import (
    DateEntry, MoneyEntry, card, confirm, error, fill_table, info, primary_btn,
    selected_id, table, warn,
)


class CashTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        c, cl = card("خدمات و هزینه‌ها")
        row = QHBoxLayout()
        row.addWidget(QLabel("نوع:"))
        self.kind_combo = QComboBox()
        self.kind_combo.addItems(["هزینه", "خدمت"])
        self.kind_combo.currentIndexChanged.connect(self._kind_changed)
        row.addWidget(self.kind_combo)
        row.addWidget(QLabel("تاریخ:"))
        self.date_entry = DateEntry()
        row.addWidget(self.date_entry)
        cl.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("عنوان:"))
        self.title_entry = QLineEdit()
        row2.addWidget(self.title_entry)
        row2.addWidget(QLabel("دسته:"))
        self.category = QComboBox()
        self.category.setEditable(True)
        row2.addWidget(self.category)
        row2.addWidget(QLabel("مبلغ:"))
        self.amount = MoneyEntry(value=0)
        row2.addWidget(self.amount)
        cl.addLayout(row2)
        row3 = QHBoxLayout()
        row3.addWidget(QLabel("طرف حساب:"))
        self.party = QLineEdit()
        row3.addWidget(self.party)
        savebtn = primary_btn("💾 ذخیره")
        savebtn.clicked.connect(self.save)
        row3.addWidget(savebtn)
        cl.addLayout(row3)
        self.tree = table(["نوع", "عنوان", "دسته", "مبلغ", "تاریخ", "طرف حساب"])
        cl.addWidget(self.tree)
        delete = QPushButton("حذف")
        delete.clicked.connect(self.delete)
        cl.addWidget(delete)
        layout.addWidget(c, 1)
        self.date_entry.set_today()
        self._kind_changed()
        self.refresh()

    def _kind(self):
        return "expense" if self.kind_combo.currentIndex() == 0 else "service"

    def _kind_changed(self):
        cats = list(categories_for(self._kind()))
        self.category.clear()
        self.category.addItems(cats or ["سایر"])

    def save(self):
        title = self.title_entry.text().strip()
        if not title:
            warn(self, "عنوان خالی", "عنوان را بنویس.")
            return
        d = self.date_entry.get() or jalali.today()
        try:
            self.store.add_cash_entry(
                self._kind(), title, self.amount.get_value(0), d[0], d[1], d[2],
                category=self.category.currentText(),
                party=self.party.text().strip())
        except TypeError:
            try:
                self.store.add_cash_entry(
                    self._kind(), title, self.amount.get_value(0), d[0], d[1], d[2],
                    category=self.category.currentText())
            except StoreError as exc:
                error(self, "ثبت نشد", str(exc))
                return
        except StoreError as extra:
            error(self, "ثبت نشد", str(extra))
            return
        self.title_entry.clear()
        self.amount.set_value(0)
        self.app.refresh_all()
        info(self, "ثبت شد", "ثبت شد.")

    def delete(self):
        eid = selected_id(self.tree)
        if not eid:
            return
        if not confirm(self, "حذف", "این ردیف حذف شود؟"):
            return
        try:
            self.store.delete_cash_entry(int(eid))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.app.refresh_all()

    def refresh(self):
        try:
            rows = self.store.list_cash_entries()
        except Exception:
            rows = []
        out, ids = [], []
        for r in rows:
            ids.append(r.get("id"))
            kind = "هزینه" if r.get("kind") == "expense" else "خدمت"
            out.append([
                kind, r.get("title", ""), r.get("category", ""),
                self.fmt.money(r.get("amount", 0)), r.get("jdate", ""),
                r.get("party") or "—",
            ])
        fill_table(self.tree, out, ids)
