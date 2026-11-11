# -*- coding: utf-8 -*-
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QVBoxLayout, QWidget,
)

from ..core.services import PARTY_KINDS, StoreError
from .widgets import card, confirm, error, fill_table, info, primary_btn, selected_id, table, warn


class PartiesTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        c, cl = card("مشتریان و تأمین‌کنندگان")
        row = QHBoxLayout()
        self.search_entry = QLineEdit()
        self.search_entry.setPlaceholderText("جست‌وجوی نام یا تلفن")
        self.search_entry.returnPressed.connect(self.refresh)
        row.addWidget(self.search_entry)
        self.kind_combo = QComboBox()
        self.kind_combo.addItems(["همه", "مشتری", "تأمین‌کننده"])
        self.kind_combo.currentIndexChanged.connect(self.refresh)
        row.addWidget(self.kind_combo)
        ref = QPushButton("بروزرسانی")
        ref.clicked.connect(self.refresh)
        row.addWidget(ref)
        add = primary_btn("➕ طرف حساب جدید")
        add.clicked.connect(self.edit_party)
        row.addWidget(add)
        cl.addLayout(row)
        self.tree = table(["نام", "نوع", "گروه", "تلفن", "مانده", "آخرین گردش"])
        self.tree.doubleClicked.connect(self.show_statement)
        cl.addWidget(self.tree)
        actions = QHBoxLayout()
        for text, fn in (
            ("ویرایش", lambda: self.edit_party(True)),
            ("گردش حساب", self.show_statement),
            ("بایگانی", self.archive),
            ("حذف", self.delete),
        ):
            b = QPushButton(text)
            b.clicked.connect(fn)
            actions.addWidget(b)
        cl.addLayout(actions)
        layout.addWidget(c, 1)
        self.refresh()

    def _kind_filter(self):
        i = self.kind_combo.currentIndex()
        return {1: "customer", 2: "supplier"}.get(i)

    def _current(self):
        pid = selected_id(self.tree)
        return self.store.party(int(pid)) if pid else None

    def refresh(self):
        kind = self._kind_filter()
        text = self.search_entry.text().strip()
        try:
            parties = self.store.party_balances(kind=kind, text=text)
        except Exception:
            parties = self.store.parties(kind=kind, text=text)
        rows, ids = [], []
        for p in parties:
            ids.append(p.get("id") or p.get("party_id"))
            rows.append([
                p.get("name", ""),
                PARTY_KINDS.get(p.get("kind"), p.get("kind", "")),
                p.get("group_name") or p.get("group") or "—",
                p.get("phone") or "—",
                self.fmt.money(p.get("balance", 0)),
                p.get("last_date") or p.get("last_jdate") or "—",
            ])
        fill_table(self.tree, rows, ids)

    def edit_party(self, existing=False):
        party = self._current() if existing else None
        if existing and not party:
            warn(self, "انتخاب نشده", "یک طرف حساب را انتخاب کنید.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("طرف حساب")
        dlg.setLayoutDirection(Qt.RightToLeft)
        form = QFormLayout(dlg)
        name = QLineEdit(party.get("name", "") if party else "")
        phone = QLineEdit(party.get("phone", "") if party else "")
        kind = QComboBox()
        kind.addItems(["مشتری", "تأمین‌کننده", "مشتری و تأمین‌کننده"])
        kinds = ["customer", "supplier", "both"]
        if party:
            kind.setCurrentIndex(max(0, kinds.index(party.get("kind", "customer"))
                                     if party.get("kind") in kinds else 0))
        group = QLineEdit((party.get("group_name") or party.get("group") or "") if party else "")
        note = QLineEdit(party.get("note", "") if party else "")
        form.addRow("نام", name)
        form.addRow("نوع", kind)
        form.addRow("تلفن", phone)
        form.addRow("گروه", group)
        form.addRow("توضیح", note)
        save = primary_btn("ذخیره")
        form.addRow(save)

        def _ok():
            try:
                self.store.save_party(
                    name.text().strip(), kinds[kind.currentIndex()],
                    phone.text().strip(), note=note.text().strip(),
                    party_id=int(party["id"]) if party else None,
                    party_group=group.text().strip())
            except StoreError as exc:
                error(self, "ذخیره نشد", str(exc))
                return
            dlg.accept()
            self.app.refresh_all()
            info(self, "ذخیره شد", "طرف حساب ذخیره شد.")

        save.clicked.connect(_ok)
        dlg.exec()

    def show_statement(self):
        party = self._current()
        if not party:
            warn(self, "انتخاب نشده", "یک طرف حساب را انتخاب کنید.")
            return
        name = party.get("name") or ""
        ledger = self.store.party_ledger(name)
        dlg = QDialog(self)
        dlg.setWindowTitle(f"گردش حساب — {name}")
        dlg.setLayoutDirection(Qt.RightToLeft)
        dlg.resize(900, 520)
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel(f"مانده: {self.fmt.money_t(self.store.party_balance(name))}"))
        t = table(["تاریخ", "شرح", "بدهکار", "بستانکار", "مانده"])
        rows = []
        for row in ledger:
            rows.append([
                row.get("jdate", ""),
                row.get("title") or row.get("note") or row.get("kind_label") or "",
                self.fmt.money(row.get("debit") or 0),
                self.fmt.money(row.get("credit") or 0),
                self.fmt.money(row.get("balance") or 0),
            ])
        fill_table(t, rows)
        v.addWidget(t)
        close = QPushButton("بستن")
        close.clicked.connect(dlg.accept)
        v.addWidget(close)
        dlg.exec()

    def archive(self):
        party = self._current()
        if not party:
            return
        try:
            self.store.set_party_archived(int(party["id"]), True)
        except StoreError as exc:
            error(self, "بایگانی نشد", str(exc))
            return
        self.app.refresh_all()

    def delete(self):
        party = self._current()
        if not party:
            return
        if not confirm(self, "حذف", f"«{party.get('name')}» حذف شود؟"):
            return
        try:
            self.store.delete_party(int(party["id"]))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.app.refresh_all()
