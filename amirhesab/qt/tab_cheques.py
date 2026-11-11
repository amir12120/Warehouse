# -*- coding: utf-8 -*-
"""چک‌های دریافتی و پرداختی: ثبت، ویرایش، تغییر وضعیت و یادآوری سررسید."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)

from ..core.services import CHEQUE_STATUSES, StoreError
from .dialogs import ChequeDialog
from .widgets import (card, confirm, danger_btn, error, fill_table, info, muted,
                      primary_btn, selected_id, table, warn)

STATUS_FILTERS = [("همه", None), ("در جریان", "open"), ("وصول شد", "cleared"),
                  ("برگشتی", "returned"), ("ابطال", "canceled")]


class ChequesTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)

        head, hl = card("دفتر چک‌ها و سررسیدها")
        bar = QHBoxLayout()
        add = primary_btn("➕ ثبت چک")
        add.clicked.connect(self.add_cheque)
        bar.addWidget(add)
        edit = QPushButton("✏️ ویرایش")
        edit.clicked.connect(self.edit_cheque)
        bar.addWidget(edit)
        bar.addWidget(muted("وضعیت:"))
        self.filter_status = QComboBox()
        for label, _key in STATUS_FILTERS:
            self.filter_status.addItem(label)
        self.filter_status.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.filter_status)
        bar.addWidget(muted("جست‌وجو:"))
        self.search = QLineEdit()
        self.search.returnPressed.connect(self.refresh)
        bar.addWidget(self.search, 1)
        show = QPushButton("🔍 نمایش")
        show.clicked.connect(self.refresh)
        bar.addWidget(show)
        remind = QPushButton("🔔 یادآوری سررسید")
        remind.clicked.connect(self.show_reminders)
        bar.addWidget(remind)
        hl.addLayout(bar)

        bar2 = QHBoxLayout()
        for text, status in (("✅ وصول شد", "cleared"), ("↩️ برگشتی", "returned"),
                             ("⏳ برگرداندن به در جریان", "open"),
                             ("⛔ ابطال", "canceled")):
            button = QPushButton(text)
            button.clicked.connect(lambda checked=False, s=status: self.set_status(s))
            bar2.addWidget(button)
        delete = danger_btn("🗑 حذف")
        delete.clicked.connect(self.delete)
        bar2.addWidget(delete)
        bar2.addStretch(1)
        hl.addLayout(bar2)
        layout.addWidget(head)

        body_card, body = card("")
        self.tree = table(["شمارهٔ چک", "نوع", "طرف حساب", "مبلغ", "سررسید",
                           "وضعیت", "بانک", "توضیح"])
        self.tree.doubleClicked.connect(self.edit_cheque)
        body.addWidget(self.tree)
        self.summary = muted("")
        body.addWidget(self.summary)
        layout.addWidget(body_card, 1)
        self.refresh()

    # ------------------------------------------------------------------ کارها
    def add_cheque(self) -> None:
        if ChequeDialog(self, self.store, self.fmt).exec():
            self.refresh()
            self.app.refresh_all()
            info(self, "ثبت شد", "چک ثبت شد.")

    def _current(self):
        cid = selected_id(self.tree)
        if cid is None:
            warn(self, "انتخاب نشده", "اول یک چک را از فهرست انتخاب کنید.")
            return None
        return self.store.cheque(int(cid))

    def edit_cheque(self) -> None:
        cheque = self._current()
        if not cheque:
            return
        if ChequeDialog(self, self.store, self.fmt, cheque).exec():
            self.refresh()
            self.app.refresh_all()

    def set_status(self, status: str) -> None:
        cheque = self._current()
        if not cheque:
            return
        label = CHEQUE_STATUSES.get(status, status)
        if not confirm(self, "تغییر وضعیت", f"وضعیت چک به «{label}» تغییر کند؟"):
            return
        try:
            self.store.set_cheque_status(int(cheque["id"]), status)
        except StoreError as exc:
            error(self, "تغییر وضعیت نشد", str(exc))
            return
        self.refresh()
        self.app.refresh_all()
        info(self, "تغییر کرد", f"وضعیت چک «{label}» شد.")

    def delete(self) -> None:
        cheque = self._current()
        if not cheque:
            return
        if not confirm(self, "حذف چک", "این چک برای همیشه حذف شود؟", danger=True):
            return
        try:
            self.store.delete_cheque(int(cheque["id"]))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.refresh()
        self.app.refresh_all()

    def show_reminders(self) -> None:
        rows = self.store.cheque_reminders(30)
        dialog = QDialog(self)
        dialog.setWindowTitle("چک‌های نزدیک سررسید (۳۰ روز)")
        dialog.setLayoutDirection(Qt.RightToLeft)
        dialog.resize(820, 480)
        box = QVBoxLayout(dialog)
        box.addWidget(QLabel("چک‌های در جریان که سررسیدشان گذشته یا نزدیک است:"))
        widget = table(["سررسید", "شماره", "طرف حساب", "مبلغ", "بانک", "وضعیت سررسید"])
        fill_table(widget, [[self.fmt.date(r.get("jdate") or ""),
                             str(r.get("serial") or "—"),
                             str(r.get("party") or "—"),
                             self.fmt.money(r.get("amount") or 0),
                             str(r.get("bank") or "—"),
                             str(r.get("due_label") or "")] for r in rows])
        box.addWidget(widget, 1)
        close = primary_btn("بستن")
        close.clicked.connect(dialog.accept)
        box.addWidget(close)
        dialog.exec()

    # ------------------------------------------------------------------ نمایش
    def refresh(self) -> None:
        index = max(0, self.filter_status.currentIndex())
        status = STATUS_FILTERS[index][1]
        try:
            cheques = self.store.list_cheques(status=status,
                                              text=self.search.text().strip())
        except Exception:
            cheques = []
        rows, ids = [], []
        total_in = total_out = 0
        open_in = open_out = 0
        for cheque in cheques:
            ids.append(cheque.get("id"))
            amount = int(cheque.get("amount") or 0)
            direction = cheque.get("direction") or "in"
            if direction == "in":
                total_in += amount
            else:
                total_out += amount
            if (cheque.get("status") or "open") == "open":
                if direction == "in":
                    open_in += amount
                else:
                    open_out += amount
            rows.append([
                str(cheque.get("serial") or "—"),
                "دریافتی" if direction == "in" else "پرداختی",
                str(cheque.get("party") or "—"),
                self.fmt.money(amount),
                self.fmt.date(cheque.get("jdate") or ""),
                CHEQUE_STATUSES.get(cheque.get("status"), str(cheque.get("status") or "")),
                str(cheque.get("bank") or "—"),
                str(cheque.get("note") or ""),
            ])
        fill_table(self.tree, rows, ids)
        self.summary.setText(
            f"تعداد: {self.fmt.qty(len(cheques))}   •   "
            f"جمع دریافتی: {self.fmt.money_t(total_in)}   •   "
            f"جمع پرداختی: {self.fmt.money_t(total_out)}   •   "
            f"در جریان (دریافتی): {self.fmt.money_t(open_in)}   •   "
            f"در جریان (پرداختی): {self.fmt.money_t(open_out)}")
