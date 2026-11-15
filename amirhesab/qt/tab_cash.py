# -*- coding: utf-8 -*-
"""خدمات و هزینه‌ها: ثبت، ویرایش، حذف، فیلتر ماه و جست‌وجو با خروجی CSV."""
from __future__ import annotations

from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)

from ..core import jalali
from ..core.services import CASH_KINDS, StoreError, categories_for
from .dialogs import CashRowDialog
from .widgets import (DateEntry, MoneyEntry, PartyPicker, card, confirm, danger_btn,
                      error, fill_table, info, muted, primary_btn, selected_id,
                      table, warn)

KIND_FILTERS = [("همه", None), ("خدمت (درآمد)", "service"), ("هزینه", "expense")]


class CashTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        self.editing_id = None
        layout = QVBoxLayout(self)

        form_card, form = card("ثبت خدمات و هزینه‌ها")
        row1 = QHBoxLayout()
        row1.addWidget(muted("نوع:"))
        self.kind_combo = QComboBox()
        self.kind_combo.addItems(["هزینه", "خدمت"])
        self.kind_combo.currentIndexChanged.connect(self._kind_changed)
        row1.addWidget(self.kind_combo)
        row1.addWidget(muted("تاریخ:"))
        self.date_entry = DateEntry()
        row1.addWidget(self.date_entry)
        row1.addWidget(muted("عنوان:"))
        self.title_entry = QLineEdit()
        self.title_entry.setPlaceholderText("مثلاً اجاره مغازه یا تعمیر نمایشگر")
        row1.addWidget(self.title_entry, 1)
        form.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(muted("دسته:"))
        self.category = QComboBox()
        self.category.setEditable(True)
        self.category.setMaximumWidth(190)
        self.category.setMinimumWidth(120)
        row2.addWidget(self.category)
        row2.addWidget(muted("مبلغ:"))
        self.amount = MoneyEntry(value=0, width=12)
        self.amount.textChanged.connect(self._amount_changed)
        row2.addWidget(self.amount)
        row2.addWidget(muted("دریافتی:"))
        self.received = MoneyEntry(value=0, width=10)
        self.received.textChanged.connect(self._amount_changed)
        row2.addWidget(self.received)
        row2.addWidget(muted("طرف حساب:"))
        self.party = PartyPicker(self, store=self.store, kind=None)
        row2.addWidget(self.party)
        row2.addStretch(1)
        form.addLayout(row2)

        row3 = QHBoxLayout()
        self.note_entry = QLineEdit()
        self.note_entry.setPlaceholderText("توضیح (اختیاری)")
        row3.addWidget(self.note_entry, 1)
        self.hint = muted("")
        row3.addWidget(self.hint, 1)
        save = primary_btn("💾 ذخیره")
        save.clicked.connect(self.save)
        row3.addWidget(save)
        clear = QPushButton("🧹 پاک کردن فرم")
        clear.clicked.connect(self.clear_form)
        row3.addWidget(clear)
        form.addLayout(row3)
        layout.addWidget(form_card)

        head, hl = card("فهرست خدمات و هزینه‌ها")
        bar = QHBoxLayout()
        bar.addWidget(muted("نمایش:"))
        self.kind_filter = QComboBox()
        for label, _key in KIND_FILTERS:
            self.kind_filter.addItem(label)
        self.kind_filter.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.kind_filter)
        bar.addWidget(muted("سال:"))
        self.year_combo = QComboBox()
        self.year_combo.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.year_combo)
        bar.addWidget(muted("ماه:"))
        self.month_combo = QComboBox()
        self.month_combo.addItem("همه", None)
        for month in range(1, 13):
            self.month_combo.addItem(jalali.month_name(month), month)
        self.month_combo.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.month_combo)
        bar.addWidget(muted("جست‌وجو:"))
        self.search = QLineEdit()
        self.search.returnPressed.connect(self.refresh)
        bar.addWidget(self.search, 1)
        show = QPushButton("🔍 نمایش")
        show.clicked.connect(self.refresh)
        bar.addWidget(show)
        clear_filters = QPushButton("پاک کردن فیلترها")
        clear_filters.clicked.connect(self.clear_filters)
        bar.addWidget(clear_filters)
        hl.addLayout(bar)

        bar2 = QHBoxLayout()
        edit = QPushButton("✏️ ویرایش انتخاب‌شده")
        edit.clicked.connect(self.edit_selected)
        bar2.addWidget(edit)
        delete = danger_btn("🗑 حذف انتخاب‌شده")
        delete.clicked.connect(self.delete)
        bar2.addWidget(delete)
        csv_btn = QPushButton("⬇️ خروجی CSV همین سال")
        csv_btn.clicked.connect(self.export_csv)
        bar2.addWidget(csv_btn)
        refresh = QPushButton("🔄 بروزرسانی")
        refresh.clicked.connect(self.refresh)
        bar2.addWidget(refresh)
        bar2.addStretch(1)
        hl.addLayout(bar2)
        layout.addWidget(head)

        body_card, body = card("")
        self.tree = table(["تاریخ", "شمارهٔ سند", "نوع", "عنوان", "دسته", "مبلغ",
                           "دریافتی", "مانده", "طرف حساب"])
        self.tree.doubleClicked.connect(self.edit_selected)
        body.addWidget(self.tree)
        self.summary = muted("")
        body.addWidget(self.summary)
        layout.addWidget(body_card, 1)
        self._load_years()
        self._kind_changed()
        self.refresh()

    # ------------------------------------------------------------------ کمکی
    def _kind(self) -> str:
        return "expense" if self.kind_combo.currentIndex() == 0 else "service"

    def _load_years(self) -> None:
        self.year_combo.blockSignals(True)
        self.year_combo.clear()
        try:
            years = self.store.years() or [jalali.today()[0]]
        except Exception:
            years = [jalali.today()[0]]
        for year in years:
            self.year_combo.addItem(self.fmt.qty(year), int(year))
        self.year_combo.setCurrentIndex(0)
        self.year_combo.blockSignals(False)

    def _kind_changed(self) -> None:
        kind = self._kind()
        typed = self.category.currentText().strip()
        self.category.blockSignals(True)
        self.category.clear()
        try:
            names = self.store.cash_categories(kind)
        except Exception:
            names = list(categories_for(kind))
        self.category.addItems(names or list(categories_for(kind)) or ["سایر"])
        if typed:
            self.category.setCurrentText(typed)
        self.category.blockSignals(False)
        # دریافتی برای خدمت و پرداختی برای هزینه، هر دو قابل ثبت است.
        self.received.setEnabled(True)
        self.received.setToolTip(
            "مبلغی که همین حالا نقداً دریافت شده" if kind == "service"
            else "مبلغی که همین حالا نقداً پرداخت شده؛ باقی‌مانده به حساب طرف حساب می‌رود")
        self._amount_changed()

    def _amount_changed(self, *_args) -> None:
        amount = self.amount.get_value(0)
        if self._kind() != "service":
            paid = self.received.get_value(0)
            if amount and paid > amount:
                self.hint.setText("⚠️ پرداختی از مبلغ هزینه بیشتر است.")
            elif amount and not paid:
                self.hint.setText(
                    f"تمام هزینه نسیه است و {self.fmt.money_t(amount)} به حساب طرف حساب می‌رود.")
            elif amount and paid < amount:
                self.hint.setText(
                    f"نقد: {self.fmt.money_t(paid)}   •   "
                    f"باقی‌مانده به حساب طرف حساب: {self.fmt.money_t(amount - paid)}")
            elif amount:
                self.hint.setText(f"تمام هزینه نقداً پرداخت می‌شود: {self.fmt.money_t(amount)}")
            else:
                self.hint.setText("مبلغ هزینه از صندوق خارج می‌شود.")
            return
        received = self.received.get_value(0)
        if received > amount:
            self.hint.setText("⚠️ دریافتی از مبلغ خدمت بیشتر است.")
            return
        if amount and not received:
            self.hint.setText(
                f"تمام مبلغ نسیه است و {self.fmt.money_t(amount)} به حساب طرف حساب می‌رود.")
        elif amount and received < amount:
            self.hint.setText(
                f"نقد: {self.fmt.money_t(received)}   •   "
                f"به حساب طرف حساب: {self.fmt.money_t(amount - received)}")
        else:
            self.hint.setText("تمام مبلغ نقداً دریافت می‌شود.")

    # ------------------------------------------------------------------ کارها
    def save(self) -> None:
        date = self.date_entry.get()
        if not date:
            warn(self, "تاریخ نامعتبر",
                 "تاریخ را به شکل 1405/07/22 وارد کن یا از تقویم انتخاب کن.")
            return
        title = self.title_entry.text().strip()
        if not title:
            warn(self, "عنوان خالی", "عنوان یا شرح ثبت را بنویس.")
            self.title_entry.setFocus()
            return
        amount = self.amount.get_value(0)
        if amount <= 0:
            warn(self, "مبلغ نامعتبر", "مبلغ باید بزرگ‌تر از صفر باشد.")
            self.amount.setFocus()
            return
        received = self.received.get_value(0)
        if received > amount:
            warn(self, "مبلغ نامعتبر",
                 "دریافتی/پرداختی نمی‌تواند از مبلغ سند بیشتر باشد.")
            return
        if self._kind() == "expense" and received < amount and not self.party.text().strip():
            warn(self, "طرف حساب لازم است",
                 "این هزینه کامل پرداخت نشده است؛ طرف حساب (طلبکار) را وارد کن تا "
                 "باقی‌مانده به حساب او بماند.")
            self.party.setFocus()
            return
        try:
            if self.editing_id:
                result = self.store.update_cash_entry(
                    self.editing_id, self._kind(), title, amount, date[0], date[1],
                    date[2], category=self.category.currentText().strip(),
                    party=self.party.text(), note=self.note_entry.text().strip(),
                    received=received)
                action = "ویرایش شد"
            else:
                result = self.store.add_cash_entry(
                    self._kind(), title, amount, date[0], date[1], date[2],
                    category=self.category.currentText().strip(), party=self.party.text(),
                    note=self.note_entry.text().strip(), received=received)
                action = "ثبت شد"
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        month = result.get("month") or {}
        due = int(result.get("due") or 0)
        extra = ""
        if due > 0:
            if result.get("kind") == "service":
                extra = (f"\nدریافتی نقدی: {self.fmt.money_t(result.get('received') or 0)}\n"
                         f"به حساب «{result.get('party') or 'طرف حساب'}» اضافه شد: "
                         f"{self.fmt.money_t(due)}\n")
            else:
                extra = (f"\nپرداختی نقدی: {self.fmt.money_t(result.get('received') or 0)}\n"
                         f"باقی‌مانده به حساب «{result.get('party') or 'طرف حساب'}» ماند: "
                         f"{self.fmt.money_t(due)}\n")
        self.clear_form()
        self._kind_changed()
        self.refresh()
        self.app.refresh_all()
        info(self, f"{result.get('kind_label') or ''} {action}",
             f"«{result.get('title')}» به مبلغ {self.fmt.money_t(result.get('amount'))} "
             f"{action}.\nشمارهٔ سند: {result.get('invoice_no') or '—'}\n"
             f"تاریخ: {self.fmt.date(result.get('jdate') or '')}\n" + extra +
             (f"\nسود خالص {month.get('label') or 'این ماه'}: "
              f"{self.fmt.money_t(month.get('net_profit') or 0)}" if month else ""))

    def clear_form(self) -> None:
        self.editing_id = None
        self.title_entry.clear()
        self.amount.set_value(0)
        self.received.set_value(0)
        self.note_entry.clear()
        self.party.set_name("")
        self.date_entry.set_today()
        self._amount_changed()

    def _current_id(self):
        entry_id = selected_id(self.tree)
        if entry_id is None:
            warn(self, "انتخاب نشده", "اول یک ردیف را از فهرست انتخاب کن.")
            return None
        return int(entry_id)

    def edit_selected(self) -> None:
        entry_id = self._current_id()
        if entry_id is None:
            return
        dialog = CashRowDialog(self, self.store, self.fmt, entry_id)
        if dialog.exec():
            self.refresh()
            self.app.refresh_all()

    def delete(self) -> None:
        entry_id = self._current_id()
        if entry_id is None:
            return
        if not confirm(self, "حذف", "این ردیف حذف شود؟ حساب و صندوق اصلاح می‌شوند.",
                       danger=True):
            return
        try:
            self.store.delete_cash_entry(entry_id)
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.refresh()
        self.app.refresh_all()

    def clear_filters(self) -> None:
        self.kind_filter.setCurrentIndex(0)
        self.month_combo.setCurrentIndex(0)
        self.search.clear()
        self.refresh()

    def export_csv(self) -> None:
        year = self.year_combo.currentData()
        path, _ = QFileDialog.getSaveFileName(
            self, "خروجی خدمات و هزینه‌ها",
            f"خدمات-و-هزینه-{year or ''}.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            self.store.export_cash_csv(path, int(year) if year else None)
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    # ------------------------------------------------------------------ نمایش
    def refresh(self) -> None:
        self._load_years()
        index = max(0, self.kind_filter.currentIndex())
        kind = KIND_FILTERS[index][1]
        year = self.year_combo.currentData()
        month = self.month_combo.currentData()
        try:
            rows = self.store.list_cash_entries(
                kind=kind, jy=int(year) if year else None,
                jm=int(month) if month else None, text=self.search.text().strip())
        except Exception:
            rows = []
        table_rows, ids = [], []
        service_total = expense_total = received_total = due_total = 0
        for row in rows:
            ids.append(row.get("id"))
            is_service = row.get("kind") == "service"
            amount = int(row.get("amount") or 0)
            received = int(row.get("received") or 0)
            due = int(row.get("due") or 0)
            if is_service:
                service_total += amount
                received_total += received
                due_total += due
            else:
                expense_total += amount
                received_total += -received
                due_total += -due
            table_rows.append([
                self.fmt.date(row.get("jdate") or ""),
                str(row.get("invoice_no") or "—"),
                CASH_KINDS.get(row.get("kind"), str(row.get("kind") or "")),
                str(row.get("title") or ""),
                str(row.get("category") or ""),
                self.fmt.money(amount),
                self.fmt.money(received) if (is_service or received) else "—",
                self.fmt.money(due) if due else "—",
                str(row.get("party") or "—"),
            ])
        fill_table(self.tree, table_rows, ids)
        self.summary.setText(
            f"تعداد: {self.fmt.qty(len(rows))}   •   "
            f"درآمد خدمات: {self.fmt.money_t(service_total)}   •   "
            f"هزینه‌ها: {self.fmt.money_t(expense_total)}   •   "
            f"نقد دریافتی: {self.fmt.money_t(received_total)}   •   "
            f"ماندهٔ خدمات: {self.fmt.money_t(due_total)}   •   "
            f"سود خالص: {self.fmt.money_t(service_total - expense_total)}")
