# -*- coding: utf-8 -*-
"""صندوق: دریافت/پرداخت، واریز و برداشت، موجودی اولیه و دفتر صندوق."""
from __future__ import annotations

from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)

from ..core import printing
from ..core.services import StoreError
from .dialogs import OpeningDialog, PaymentDialog, PaymentEditDialog
from .widgets import (DateEntry, card, confirm, danger_btn, error, fill_table,
                      info, muted, primary_btn, selected_id, table, warn)


class TillTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        self.rows = []
        layout = QVBoxLayout(self)

        head, hl = card("صندوق و دریافت از مشتری")
        top = QHBoxLayout()
        top.addWidget(muted("موجودی صندوق:"))
        self.balance_label = QLabel("—")
        self.balance_label.setObjectName("cardTitle")
        top.addWidget(self.balance_label)
        self.summary_label = muted("")
        top.addWidget(self.summary_label, 1)
        open_btn = QPushButton("موجودی اولیه")
        open_btn.clicked.connect(self.set_opening)
        top.addWidget(open_btn)
        hl.addLayout(top)

        actions = QHBoxLayout()
        for text, handler in (
            ("💵 دریافت از مشتری", lambda: self.payment("in", "customer")),
            ("💸 پرداخت به تأمین‌کننده", lambda: self.payment("out", "supplier")),
            ("👤 پرداخت به مشتری", lambda: self.payment("out", "customer")),
            ("⬇️ واریز به صندوق", lambda: self.payment("in", None, manual=True)),
            ("⬆️ برداشت از صندوق", lambda: self.payment("out", None, manual=True)),
        ):
            button = primary_btn(text)
            button.clicked.connect(handler)
            actions.addWidget(button)
        hl.addLayout(actions)

        filters = QHBoxLayout()
        filters.addWidget(muted("از تاریخ:"))
        self.from_date = DateEntry(allow_empty=True)
        filters.addWidget(self.from_date)
        filters.addWidget(muted("تا تاریخ:"))
        self.to_date = DateEntry(allow_empty=True)
        filters.addWidget(self.to_date)
        filters.addWidget(muted("جست‌وجو:"))
        self.search_entry = QLineEdit()
        self.search_entry.returnPressed.connect(self.refresh)
        filters.addWidget(self.search_entry, 1)
        show = QPushButton("🔍 نمایش")
        show.clicked.connect(self.refresh)
        filters.addWidget(show)
        clear = QPushButton("همهٔ گردش")
        clear.clicked.connect(self.clear_range)
        filters.addWidget(clear)
        hl.addLayout(filters)
        layout.addWidget(head)

        body_card, body = card("دفتر صندوق")
        self.tree = table(["تاریخ", "شمارهٔ سند", "نوع", "شرح", "طرف حساب",
                           "دریافت", "پرداخت", "ماندهٔ صندوق"])
        body.addWidget(self.tree)
        self.footer = muted("")
        body.addWidget(self.footer)
        actions2 = QHBoxLayout()
        edit = QPushButton("✏️ ویرایش گردش")
        edit.clicked.connect(self.edit_row)
        actions2.addWidget(edit)
        delete = danger_btn("🗑 حذف گردش")
        delete.clicked.connect(self.delete_row)
        actions2.addWidget(delete)
        csv_btn = QPushButton("📄 خروجی CSV همین بازه")
        csv_btn.clicked.connect(self.export_csv)
        actions2.addWidget(csv_btn)
        print_btn = QPushButton("🖶 چاپ دفتر صندوق")
        print_btn.clicked.connect(self.print_book)
        actions2.addWidget(print_btn)
        refresh = QPushButton("🔄 بروزرسانی")
        refresh.clicked.connect(self.refresh)
        actions2.addWidget(refresh)
        actions2.addStretch(1)
        body.addLayout(actions2)
        layout.addWidget(body_card, 1)
        self.refresh()

    # ------------------------------------------------------------------ کمکی
    def _range(self):
        start = self.from_date.get()
        end = self.to_date.get()
        start_iso = self.store_iso(start) if start else None
        end_iso = self.store_iso(end) if end else None
        return start_iso, end_iso

    @staticmethod
    def store_iso(date_tuple):
        from ..core import jalali
        return jalali.gregorian_str_of(*date_tuple)

    def _movements(self):
        start, end = self._range()
        return self.store.cash_movements(from_iso=start, to_iso=end,
                                         text=self.search_entry.text().strip())

    # ------------------------------------------------------------------ کارها
    def payment(self, direction: str, party_kind, manual: bool = False) -> None:
        dialog = PaymentDialog(self, self.store, self.fmt, direction=direction,
                               party_kind=party_kind, manual=manual)
        if dialog.exec() and dialog.result:
            self.refresh()
            self.app.refresh_all()
            info(self, "ثبت شد",
                 f"{dialog.result.get('source_label') or 'گردش صندوق'} به مبلغ "
                 f"{self.fmt.money_t(dialog.result.get('amount'))} ثبت شد.\n"
                 f"شمارهٔ سند: {dialog.result.get('invoice_no') or '—'}")

    def set_opening(self) -> None:
        if OpeningDialog(self, self.store, self.fmt).exec():
            self.refresh()
            self.app.refresh_all()

    def _current(self):
        index = self.tree.currentRow()
        if index < 0 or index >= len(self.rows):
            warn(self, "انتخاب نشده", "اول یک ردیف از دفتر صندوق را انتخاب کنید.")
            return None
        return self.rows[index]

    def edit_row(self) -> None:
        row = self._current()
        if not row:
            return
        if row.get("kind") == "payment" and row.get("payment_id"):
            if PaymentEditDialog(self, self.store, self.fmt, int(row["payment_id"])).exec():
                self.refresh()
                self.app.refresh_all()
            return
        if row.get("cash_id"):
            from .dialogs import CashRowDialog
            if CashRowDialog(self, self.store, self.fmt, int(row["cash_id"])).exec():
                self.refresh()
                self.app.refresh_all()
            return
        warn(self, "قابل ویرایش نیست", "این ردیف از سند دیگری آمده و از همان صفحه ویرایش می‌شود.")

    def delete_row(self) -> None:
        row = self._current()
        if not row:
            return
        label = str(row.get("label") or "گردش")
        if not confirm(self, "حذف گردش", f"«{label}» حذف شود؟ حساب‌ها اصلاح می‌شوند.",
                       danger=True):
            return
        try:
            if row.get("kind") == "payment" and row.get("payment_id"):
                self.store.delete_payment(int(row["payment_id"]))
            elif row.get("cash_id"):
                self.store.delete_cash_entry(int(row["cash_id"]))
            else:
                warn(self, "قابل حذف نیست", "این ردیف از سند فاکتور/برگشت آمده است.")
                return
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.refresh()
        self.app.refresh_all()

    def clear_range(self) -> None:
        self.from_date.clear()
        self.to_date.clear()
        self.search_entry.clear()
        self.refresh()

    def export_csv(self) -> None:
        start, end = self._range()
        path, _ = QFileDialog.getSaveFileName(self, "خروجی دفتر صندوق",
                                              "دفتر-صندوق.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            self.store.export_till_csv(path, start, end, self.search_entry.text().strip())
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    def print_book(self) -> None:
        try:
            start, end = self._range()
            summary = self.store.cash_summary(start, end)
            printing.print_till(self.rows, summary, self.fmt, store=self.store)
        except Exception as exc:  # noqa: BLE001
            error(self, "چاپ ممکن نشد", str(exc))

    # ------------------------------------------------------------------ نمایش
    def refresh(self) -> None:
        try:
            self.rows = self._movements()
        except Exception:
            self.rows = []
        table_rows = []
        for row in self.rows:
            table_rows.append([
                self.fmt.date(row.get("jdate") or ""),
                str(row.get("ref") or "—"),
                str(row.get("label") or ""),
                str(row.get("description") or ""),
                str(row.get("party") or "—"),
                self.fmt.money(row.get("amount") or 0) if row.get("direction") == "in" else "—",
                self.fmt.money(row.get("amount") or 0) if row.get("direction") == "out" else "—",
                self.fmt.money(row.get("balance") or 0),
            ])
        fill_table(self.tree, table_rows)
        try:
            start, end = self._range()
            summary = self.store.cash_summary(start, end)
        except Exception:
            summary = {}
        self.balance_label.setText(self.fmt.money_t(summary.get("whole_balance")
                                                    or self.store.cash_balance()))
        self.summary_label.setText(
            f"دریافت بازه: {self.fmt.money_t(summary.get('in_total') or 0)}   •   "
            f"پرداخت بازه: {self.fmt.money_t(summary.get('out_total') or 0)}   •   "
            f"ماندهٔ بازه: {self.fmt.money_t(summary.get('balance') or 0)}")
        receivable = int(summary.get("receivables") or 0)
        payable = int(summary.get("payables") or 0)
        self.footer.setText(
            f"تعداد ردیف: {self.fmt.qty(len(self.rows))}   •   "
            f"طلب از مشتریان: {self.fmt.money_t(receivable)}   •   "
            f"بدهی به تأمین‌کنندگان: {self.fmt.money_t(payable)}")
