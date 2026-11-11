# -*- coding: utf-8 -*-
from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from ..core import jalali
from ..core.services import StoreError
from .widgets import (
    DateEntry, MoneyEntry, card, confirm, error, fill_table, info, primary_btn,
    selected_id, table, warn,
)

_KINDS = [
    ("دریافت از مشتری", "in", "receive", "customer"),
    ("پرداخت به تأمین‌کننده", "out", "pay", "supplier"),
    ("پرداخت به مشتری", "out", "pay_customer", "customer"),
    ("واریز به صندوق", "in", "deposit", None),
    ("برداشت از صندوق", "out", "withdraw", None),
]


class TillTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        c, cl = card("صندوق و دریافت از مشتری")
        row = QHBoxLayout()
        row.addWidget(QLabel("موجودی صندوق:"))
        self.balance_label = QLabel("")
        row.addWidget(self.balance_label)
        openbtn = QPushButton("موجودی اولیه")
        openbtn.clicked.connect(self.set_opening)
        row.addWidget(openbtn)
        cl.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("تاریخ:"))
        self.date = DateEntry()
        row2.addWidget(self.date)
        row2.addWidget(QLabel("طرف حساب:"))
        self.party_entry = QLineEdit()
        row2.addWidget(self.party_entry)
        row2.addWidget(QLabel("مبلغ:"))
        self.amount = MoneyEntry(value=0)
        row2.addWidget(self.amount)
        cl.addLayout(row2)
        row3 = QHBoxLayout()
        row3.addWidget(QLabel("نوع:"))
        self.kind_combo = QComboBox()
        self.kind_combo.addItems([k[0] for k in _KINDS])
        row3.addWidget(self.kind_combo)
        self.note = QLineEdit()
        self.note.setPlaceholderText("توضیح")
        row3.addWidget(self.note)
        savebtn = primary_btn("💾 ثبت")
        savebtn.clicked.connect(self.save)
        row3.addWidget(savebtn)
        cl.addLayout(row3)
        self.tree = table(["تاریخ", "شماره", "نوع", "طرف حساب", "مبلغ", "توضیح"])
        cl.addWidget(self.tree)
        delbtn = QPushButton("حذف گردش انتخاب‌شده")
        delbtn.clicked.connect(self.delete)
        cl.addWidget(delbtn)
        layout.addWidget(c, 1)
        self.refresh()

    def set_opening(self):
        from PySide6.QtWidgets import QDialog, QFormLayout
        from PySide6.QtCore import Qt
        dlg = QDialog(self)
        dlg.setWindowTitle("موجودی اولیهٔ صندوق")
        dlg.setLayoutDirection(Qt.RightToLeft)
        form = QFormLayout(dlg)
        amount = MoneyEntry(value=self.store.cash_opening())
        note = QLineEdit(self.store.cash_opening_note() or "")
        form.addRow("مبلغ", amount)
        form.addRow("توضیح", note)
        go = primary_btn("ذخیره")
        form.addRow(go)

        def _ok():
            try:
                self.store.set_cash_opening(amount.get_value(0) or 0, note.text())
            except StoreError as exc:
                error(self, "ذخیره نشد", str(exc))
                return
            dlg.accept()
            self.app.refresh_all()

        go.clicked.connect(_ok)
        dlg.exec()

    def save(self):
        label, direction, source, party_kind = _KINDS[self.kind_combo.currentIndex()]
        d = self.date.get() or jalali.today()
        party = self.party_entry.text().strip()
        if source in ("receive", "pay", "pay_customer") and not party:
            warn(self, "طرف حساب", "نام طرف حساب را بنویسید.")
            return
        try:
            self.store.add_payment(
                direction, self.amount.get_value(0), d[0], d[1], d[2],
                party=party, method="cash", note=self.note.text(),
                source=source, party_kind=party_kind)
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        self.amount.set_value(0)
        self.note.clear()
        self.app.refresh_all()
        info(self, "ثبت شد", f"{label} ثبت شد.")

    def delete(self):
        pid = selected_id(self.tree)
        if not pid:
            return
        if not confirm(self, "حذف", "این گردش صندوق حذف شود؟"):
            return
        try:
            self.store.delete_payment(int(pid))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.app.refresh_all()

    def refresh(self):
        try:
            self.balance_label.setText(self.fmt.money_t(self.store.cash_balance()))
        except Exception:
            pass
        try:
            mv = self.store.list_payments()
        except Exception:
            mv = []
        rows, ids = [], []
        for m in mv:
            ids.append(m.get("id"))
            rows.append([
                m.get("jdate", ""),
                m.get("invoice_no") or "—",
                m.get("source_label") or m.get("kind") or "",
                m.get("party") or "—",
                self.fmt.money(m.get("amount", 0)),
                m.get("note") or "",
            ])
        fill_table(self.tree, rows, ids)
