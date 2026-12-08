# -*- coding: utf-8 -*-
"""برگشت از فروش و خرید: ثبت سند بر اساس فاکتور، فهرست اسناد، چاپ و حذف."""
from __future__ import annotations

from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLineEdit, QPushButton,
                               QVBoxLayout, QWidget)

from ..core import printing
from ..core.services import RETURN_KINDS, StoreError
from .dialogs import ReturnDialog
from .widgets import (card, confirm, danger_btn, error, fill_table, info, muted,
                      primary_btn, selected_id, table, warn)

KIND_FILTERS = [("همهٔ اسناد", None), ("برگشت از فروش", "sell_return"),
                ("برگشت از خرید", "buy_return")]


class ReturnsTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)

        head, hl = card("برگشت کالا")
        hl.addWidget(muted(
            "برگشت از فروش: کالا به انبار برمی‌گردد و حساب مشتری بستانکار می‌شود. "
            "برگشت از خرید: کالا به تأمین‌کننده برمی‌گردد و از حساب او کم می‌شود."))
        bar = QHBoxLayout()
        add = primary_btn("➕ ثبت سند برگشت")
        add.clicked.connect(self.add_return)
        bar.addWidget(add)
        bar.addWidget(muted("نمایش:"))
        self.kind_filter = QComboBox()
        for label, _key in KIND_FILTERS:
            self.kind_filter.addItem(label)
        self.kind_filter.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.kind_filter)
        bar.addWidget(muted("جست‌وجو:"))
        self.search = QLineEdit()
        self.search.returnPressed.connect(self.refresh)
        bar.addWidget(self.search, 1)
        show = QPushButton("🔍 نمایش")
        show.clicked.connect(self.refresh)
        bar.addWidget(show)
        clear = QPushButton("پاک کردن فیلترها")
        clear.clicked.connect(self.clear_filters)
        bar.addWidget(clear)
        hl.addLayout(bar)

        bar2 = QHBoxLayout()
        print_btn = QPushButton("🖶 چاپ سند")
        print_btn.clicked.connect(self.print_doc)
        bar2.addWidget(print_btn)
        delete = danger_btn("🗑 حذف سند")
        delete.clicked.connect(self.delete)
        bar2.addWidget(delete)
        bar2.addStretch(1)
        hl.addLayout(bar2)
        layout.addWidget(head)

        body_card, body = card("اسناد برگشت")
        self.tree = table(["شمارهٔ سند", "تاریخ", "نوع", "طرف حساب", "جمع",
                           "تسویهٔ نقدی", "مانده", "سطرها"])
        body.addWidget(self.tree)
        self.summary = muted("")
        body.addWidget(self.summary)
        layout.addWidget(body_card, 1)
        self.refresh()

    # ------------------------------------------------------------------ کارها
    def add_return(self) -> None:
        dialog = ReturnDialog(self, self.store, self.fmt)
        if dialog.exec() and dialog.result:
            self.refresh()
            self.app.refresh_all()
            result = dialog.result
            lines = ["سند برگشت ثبت شد.",
                     f"شمارهٔ سند: {result.get('return_no') or '—'}",
                     f"جمع سند: {self.fmt.money_t(result.get('total') or 0)}"]
            if int(result.get("refund") or 0):
                lines.append(f"پرداختی نقدی: {self.fmt.money_t(result.get('refund'))}")
            if result.get("account_after") is not None:
                lines.append("مانده حساب بعد از ثبت: "
                             f"{self.fmt.money_t(result.get('account_after'))}")
            info(self, "ثبت شد", "\n".join(lines))
            # بعد از ثبت، همان سند برگشت را می‌توان همین‌جا چاپ کرد.
            if result.get("return_id") and confirm(
                    self, "چاپ سند برگشت",
                    "سند برگشت ثبت شد. همین حالا چاپ شود؟"):
                self._print_return(int(result["return_id"]))

    def _current_id(self):
        rid = selected_id(self.tree)
        if rid is None:
            warn(self, "انتخاب نشده", "اول یک سند برگشت را انتخاب کنید.")
            return None
        return int(rid)

    def print_doc(self) -> None:
        rid = self._current_id()
        if rid is None:
            return
        self._print_return(int(rid))

    def _print_return(self, rid: int) -> None:
        ret = self.store.return_doc(rid)
        if not ret:
            warn(self, "سند پیدا نشد", "این سند برگشت دیگر موجود نیست.")
            return
        try:
            printing.print_return(ret, self.store.return_lines(rid), self.store, self.fmt)
        except Exception as exc:  # noqa: BLE001
            error(self, "چاپ ممکن نشد", str(exc))

    def delete(self) -> None:
        rid = self._current_id()
        if rid is None:
            return
        if not confirm(self, "حذف سند برگشت",
                       "این سند حذف شود؟ موجودی انبار و حساب‌ها اصلاح می‌شوند.", danger=True):
            return
        try:
            self.store.delete_return(rid)
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.refresh()
        self.app.refresh_all()

    def clear_filters(self) -> None:
        self.kind_filter.setCurrentIndex(0)
        self.search.clear()
        self.refresh()

    # ------------------------------------------------------------------ نمایش
    def refresh(self) -> None:
        index = max(0, self.kind_filter.currentIndex())
        kind = KIND_FILTERS[index][1]
        try:
            docs = self.store.list_returns(kind=kind, text=self.search.text().strip())
        except Exception:
            docs = []
        rows, ids = [], []
        total = refund = 0
        for doc in docs:
            ids.append(doc.get("id"))
            total += int(doc.get("total") or 0)
            refund += int(doc.get("refund") or 0)
            rows.append([
                str(doc.get("return_no") or "—"),
                self.fmt.date(doc.get("jdate") or ""),
                RETURN_KINDS.get(doc.get("kind"), str(doc.get("kind") or "")),
                str(doc.get("party") or "—"),
                self.fmt.money(doc.get("total") or 0),
                self.fmt.money(doc.get("refund") or 0),
                self.fmt.money(doc.get("remaining") or 0),
                self.fmt.qty(doc.get("lines") or 0),
            ])
        fill_table(self.tree, rows, ids)
        self.summary.setText(
            f"تعداد سند: {self.fmt.qty(len(docs))}   •   "
            f"جمع برگشت: {self.fmt.money_t(total)}   •   "
            f"تسویهٔ نقدی: {self.fmt.money_t(refund)}")
