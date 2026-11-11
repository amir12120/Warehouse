# -*- coding: utf-8 -*-
from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from ..core import jalali
from ..core.services import CHEQUE_STATUSES, StoreError
from .widgets import (
    DateEntry, MoneyEntry, card, confirm, error, fill_table, info, primary_btn,
    selected_id, table, warn,
)


class ChequesTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        self.editing_id = None
        layout = QVBoxLayout(self)
        form, fl = card("ثبت چک")
        row = QHBoxLayout()
        row.addWidget(QLabel("نوع:"))
        self.direction = QComboBox()
        self.direction.addItems(["دریافتی از مشتری", "پرداختی به تأمین‌کننده"])
        row.addWidget(self.direction)
        row.addWidget(QLabel("مبلغ:"))
        self.amount = MoneyEntry(value=0)
        row.addWidget(self.amount)
        row.addWidget(QLabel("سررسید:"))
        self.due = DateEntry()
        row.addWidget(self.due)
        fl.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("طرف حساب:"))
        self.party = QLineEdit()
        row2.addWidget(self.party)
        row2.addWidget(QLabel("بانک:"))
        self.bank = QLineEdit()
        row2.addWidget(self.bank)
        row2.addWidget(QLabel("شمارهٔ چک:"))
        self.serial = QLineEdit()
        row2.addWidget(self.serial)
        fl.addLayout(row2)
        self.note = QLineEdit()
        self.note.setPlaceholderText("توضیح")
        fl.addWidget(self.note)
        actions = QHBoxLayout()
        save = primary_btn("➕ ثبت چک")
        save.clicked.connect(self.save)
        actions.addWidget(save)
        clear = QPushButton("پاک کردن فرم")
        clear.clicked.connect(self.clear_form)
        actions.addWidget(clear)
        fl.addLayout(actions)
        layout.addWidget(form)

        lst, ll = card("دفتر چک‌ها و سررسیدها")
        bar = QHBoxLayout()
        bar.addWidget(QLabel("وضعیت:"))
        self.filter_status = QComboBox()
        self.filter_status.addItems(["همه", "در جریان", "وصول شد", "برگشتی", "ابطال"])
        self.filter_status.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.filter_status)
        self.search = QLineEdit()
        self.search.setPlaceholderText("جست‌وجو")
        self.search.returnPressed.connect(self.refresh)
        bar.addWidget(self.search)
        ll.addLayout(bar)
        self.tree = table(["شماره", "نوع", "طرف حساب", "مبلغ", "سررسید", "وضعیت", "بانک"])
        ll.addWidget(self.tree)
        bar2 = QHBoxLayout()
        for text, st in (("✅ وصول شد", "cleared"), ("↩️ برگشتی", "returned"),
                         ("ابطال", "canceled"), ("در جریان", "open")):
            b = QPushButton(text)
            b.clicked.connect(lambda checked=False, s=st: self.set_status(s))
            bar2.addWidget(b)
        delete = QPushButton("حذف")
        delete.clicked.connect(self.delete)
        bar2.addWidget(delete)
        ll.addLayout(bar2)
        layout.addWidget(lst, 1)
        self.refresh()

    def clear_form(self):
        self.editing_id = None
        self.amount.set_value(0)
        self.party.clear()
        self.bank.clear()
        self.serial.clear()
        self.note.clear()
        self.due.set_today()

    def save(self):
        d = self.due.get()
        if not d:
            warn(self, "تاریخ", "سررسید را وارد کنید.")
            return
        direction = "in" if self.direction.currentIndex() == 0 else "out"
        try:
            if self.editing_id:
                self.store.update_cheque(
                    self.editing_id, direction, self.amount.get_value(0),
                    d[0], d[1], d[2], self.party.text(), self.bank.text(),
                    self.serial.text(), self.note.text())
            else:
                self.store.add_cheque(
                    direction, self.amount.get_value(0), d[0], d[1], d[2],
                    self.party.text(), self.bank.text(), self.serial.text(),
                    self.note.text())
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        self.clear_form()
        self.app.refresh_all()
        info(self, "ثبت شد", "چک ذخیره شد.")

    def _current(self):
        cid = selected_id(self.tree)
        return self.store.cheque(int(cid)) if cid else None

    def set_status(self, status):
        ch = self._current()
        if not ch:
            warn(self, "انتخاب نشده", "یک چک را انتخاب کنید.")
            return
        try:
            self.store.set_cheque_status(int(ch["id"]), status)
        except StoreError as exc:
            error(self, "تغییر وضعیت نشد", str(exc))
            return
        self.app.refresh_all()
        info(self, "وضعیت", f"وضعیت به «{CHEQUE_STATUSES.get(status, status)}» تغییر کرد.")

    def delete(self):
        ch = self._current()
        if not ch:
            return
        if not confirm(self, "حذف", "این چک حذف شود؟"):
            return
        try:
            self.store.delete_cheque(int(ch["id"]))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.app.refresh_all()

    def refresh(self):
        status_map = {1: "open", 2: "cleared", 3: "returned", 4: "canceled"}
        status = status_map.get(self.filter_status.currentIndex())
        try:
            chs = self.store.list_cheques(status=status, text=self.search.text().strip())
        except Exception:
            chs = []
        rows, ids = [], []
        for c in chs:
            ids.append(c.get("id"))
            rows.append([
                c.get("serial") or "—",
                c.get("direction_label") or ("دریافتی" if c.get("direction") == "in" else "پرداختی"),
                c.get("party", ""),
                self.fmt.money(c.get("amount", 0)),
                c.get("jdate") or "",
                c.get("status_label") or CHEQUE_STATUSES.get(c.get("status"), ""),
                c.get("bank") or "—",
            ])
        fill_table(self.tree, rows, ids)
