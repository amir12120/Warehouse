# -*- coding: utf-8 -*-
"""پنجره‌های گفت‌وگوی مشترک رابط Qt.

همهٔ پنجره‌ها یک الگو دارند: راست‌به‌چپ، استایل یکسان (``qss()``)، اعتبارسنجی
ورودی‌ها پیش از ثبت و پیام خطای فارسی از خود ``StoreError``. منطق ثبت هیچ‌جا
اینجا تکرار نمی‌شود و همه‌چیز از ``Store`` می‌آید تا حساب‌ها یکدست بمانند.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..core import jalali, printing
from ..core.ptext import normalize
from ..core.services import (
    CASH_KINDS, CHEQUE_STATUSES, PARTY_KINDS, PAYMENT_METHODS, RETURN_KINDS,
    StoreError, categories_for,
)
from .style import qss
from .widgets import (
    DateEntry, MoneyEntry, PartyPicker, ProductPicker, QtyEntry, card, confirm,
    enable_combo_search,
    error, field_label, field_width, fill_table, fit_field, info, muted, primary_btn,
    selected_id, table, warn,
)


class BaseDialog(QDialog):
    """پایهٔ مشترک: راست‌به‌چپ، استایل برنامه، کارت محتوا و دکمه‌های استاندارد."""

    def __init__(self, parent=None, title: str = "", width: int = 640, height: int = 0):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setStyleSheet(qss())
        self.setMinimumWidth(width)
        if height:
            # ارتفاع هرگز از صفحهٔ کاربر بیشتر نشود تا دکمه‌های پایین بیرون کادر نمانند.
            self.resize(width, self._fit_height(height, parent))
        self._root = QVBoxLayout(self)
        self._frame, self.body = card(title)
        self._root.addWidget(self._frame)

    @staticmethod
    def _fit_height(height: int, parent=None) -> int:
        screen = None
        if parent is not None and hasattr(parent, "screen"):
            screen = parent.screen()
        if screen is None:
            screen = QApplication.primaryScreen()
        if screen is None:
            return height
        available = screen.availableGeometry().height() - 60  # نوار عنوان و لبه
        return max(420, min(height, available))

    def add_buttons(self, ok_text: str = "💾 ثبت", on_ok=None) -> QDialogButtonBox:
        box = QDialogButtonBox()
        ok = box.addButton(ok_text, QDialogButtonBox.AcceptRole)
        ok.setObjectName("primary")
        cancel = box.addButton("انصراف", QDialogButtonBox.RejectRole)
        (on_ok or self.accept) and ok.clicked.connect(on_ok or self.accept)
        cancel.clicked.connect(self.reject)
        self.body.addWidget(box)
        return box


# ---------------------------------------------------------------- دریافت/پرداخت
class PaymentDialog(BaseDialog):
    """ثبت دریافت از مشتری، پرداخت به تأمین‌کننده/مشتری یا واریز و برداشت صندوق.

    مبلغ می‌تواند بخشی از حساب، تمام حساب یا بیشتر از آن باشد. انتخاب فاکتور
    فقط وقتی مبلغ خالی باشد آن را با ماندهٔ فاکتور پر می‌کند؛ مبلغی که کاربر
    برای پرداخت جزئی تایپ کرده با انتخاب فاکتور عوض نمی‌شود.
    """

    def __init__(self, parent, store, fmt, direction: str = "in", party: str = "",
                 manual: bool = False, amount: int = 0, note: str = "",
                 party_kind: Optional[str] = None):
        self.store = store
        self.fmt = fmt
        self.direction = "in" if direction == "in" else "out"
        self.manual = bool(manual)
        self.party_kind = party_kind or ("customer" if self.direction == "in"
                                         else "supplier")
        if self.manual:
            title = "واریز به صندوق" if self.direction == "in" else "برداشت از صندوق"
        elif self.direction == "in":
            title = "دریافت از مشتری"
        elif self.party_kind == "customer":
            title = "پرداخت به مشتری"
        else:
            title = "پرداخت به تأمین‌کننده"
        super().__init__(parent, title, width=660)
        self.result: Optional[Dict[str, Any]] = None

        top = QHBoxLayout()
        top.addWidget(QLabel("تاریخ:"))
        self.date = DateEntry()
        top.addWidget(self.date)
        top.addWidget(QLabel("مبلغ (تومان):"))
        self.amount = MoneyEntry(value=int(amount or 0), width=18)
        top.addWidget(self.amount)
        if not self.manual:
            full = QPushButton("تسویهٔ کامل حساب")
            full.clicked.connect(self._fill_full)
            top.addWidget(full)
        top.addStretch(1)
        self.body.addLayout(top)

        self.picker: Optional[PartyPicker] = None
        self.invoice_combo: Optional[QComboBox] = None
        self.method_combo: Optional[QComboBox] = None
        self._invoice_map: Dict[str, Dict[str, Any]] = {}

        if not self.manual:
            self.body.addWidget(muted("طرف حساب (بخشی از نام را بنویس):"))
            self.picker = PartyPicker(self, store=store, kind=self.party_kind,
                                      on_change=self._party_changed)
            self.body.addWidget(self.picker)
            self.body.addWidget(muted("تسویهٔ فاکتور (اختیاری):"))
            self.invoice_combo = QComboBox()
            self.invoice_combo.addItem("بدون فاکتور")
            self.invoice_combo.currentIndexChanged.connect(self._invoice_changed)
            self.body.addWidget(self.invoice_combo)
            self.body.addWidget(muted("روش پرداخت:"))
            self.method_combo = QComboBox()
            for key, label in PAYMENT_METHODS.items():
                self.method_combo.addItem(label, key)
            self.body.addWidget(self.method_combo)

        self.body.addWidget(muted("توضیح:"))
        self.note_entry = QLineEdit(str(note or ""))
        self.body.addWidget(self.note_entry)
        self.hint = muted("")
        self.body.addWidget(self.hint)

        self.add_buttons("💾 ثبت", self._save)
        if self.picker is not None and party:
            self.picker.set_name(party)
        self.amount.setFocus()
        self._party_changed()

    # ------------------------------------------------------------------ کمکی
    def _party_name(self) -> str:
        if self.manual or self.picker is None:
            return ""
        return self.picker.text()

    def _picked_invoice(self) -> Optional[Dict[str, Any]]:
        if self.invoice_combo is None:
            return None
        data = self.invoice_combo.currentData()
        return dict(data) if isinstance(data, dict) else None

    def _settle_amount(self) -> int:
        picked = self._picked_invoice()
        if picked:
            return int(picked.get("remaining") or 0)
        balance = self.store.party_balance(self._party_name())
        return max(balance, 0) if self.direction == "in" else max(-balance, 0)

    def _fill_full(self) -> None:
        value = self._settle_amount()
        if value > 0:
            self.amount.set_value(value)
        self._refresh_hint()

    def _party_changed(self, _party: Any = None) -> None:
        if self.picker is None or self.invoice_combo is None:
            self._refresh_hint()
            return
        name = self.picker.text()
        if self.direction == "in":
            invoice_kind = "sell" if self.party_kind != "supplier" else None
        elif self.party_kind == "customer":
            invoice_kind = None
        else:
            invoice_kind = "buy"
        invoices = []
        if invoice_kind is not None and name:
            from ..core.ptext import normalize
            needle = normalize(name)
            invoices = [inv for inv in self.store.list_invoices(kind=invoice_kind, limit=500)
                        if normalize(inv.get("party") or "") == needle
                        and int(inv.get("remaining") or 0) > 0]
        self.invoice_combo.blockSignals(True)
        self.invoice_combo.clear()
        self.invoice_combo.addItem("بدون فاکتور", None)
        for inv in invoices:
            remaining = int(inv.get("remaining") or 0)
            text = (f"{inv.get('invoice_no') or inv.get('id')} — مانده "
                    f"{self.fmt.money(remaining)}")
            self.invoice_combo.addItem(text, {"id": int(inv["id"]), "remaining": remaining})
        self.invoice_combo.setCurrentIndex(0)
        self.invoice_combo.blockSignals(False)
        self._refresh_hint()

    def _invoice_changed(self, _index: int = 0) -> None:
        picked = self._picked_invoice()
        # فقط وقتی مبلغ خالی است ماندهٔ فاکتور پیشنهاد می‌شود.
        if picked and (self.amount.get_value(0) or 0) <= 0:
            self.amount.set_value(int(picked.get("remaining") or 0))
        self._refresh_hint()

    def _refresh_hint(self) -> None:
        if self.manual:
            self.hint.setText(
                f"ماندهٔ فعلی صندوق: {self.fmt.money_t(self.store.cash_balance())}\n"
                "این مبلغ در دفتر صندوق ثبت می‌شود.")
            return
        party = self._party_name()
        if not party:
            self.hint.setText("نام طرف حساب را انتخاب یا تایپ کنید.")
            return
        balance = self.store.party_balance(party)
        if balance > 0:
            status = f"از «{party}» {self.fmt.money_t(balance)} طلب داریم."
        elif balance < 0:
            status = f"به «{party}» {self.fmt.money_t(-balance)} بدهکاریم."
        else:
            status = f"حساب «{party}» تسویه است."
        picked = self._picked_invoice()
        amount = self.amount.get_value(0) or 0
        extra = ""
        if picked:
            extra = (f"\nماندهٔ همین فاکتور: {self.fmt.money_t(picked['remaining'])} — "
                     "مبلغ بیشتر از مانده پذیرفته نمی‌شود.")
        elif amount > 0:
            settle = self._settle_amount()
            if amount > settle:
                if self.direction == "in":
                    extra = (f"\nمبلغ {self.fmt.money_t(amount - settle)} بیشتر از ماندهٔ "
                             "حساب است و به حسابش بستانکار (اعتبار) می‌شود.")
                else:
                    extra = (f"\nمبلغ {self.fmt.money_t(amount - settle)} بیشتر از ماندهٔ "
                             "حساب است و به بدهی حسابش اضافه می‌شود.")
            elif amount < settle:
                extra = (f"\nبخشی از حساب تسویه می‌شود؛ ماندهٔ بعد از این سند "
                         f"{self.fmt.money_t(settle - amount)}.")
            else:
                extra = "\nبا این مبلغ حساب کامل تسویه می‌شود."
        self.hint.setText(status + extra)

    # ------------------------------------------------------------------ ثبت
    def _save(self) -> None:
        date = self.date.get()
        if not date:
            warn(self, "تاریخ نامعتبر", "تاریخ را به شکل 1405/07/22 وارد کنید.")
            return
        amount = self.amount.get_value(0) or 0
        if amount <= 0:
            warn(self, "مبلغ نامعتبر", "مبلغ باید بزرگ‌تر از صفر باشد.")
            self.amount.setFocus()
            return
        party = self._party_name()
        if not self.manual and not party:
            warn(self, "طرف حساب انتخاب نشده", "نام مشتری یا تأمین‌کننده را وارد کنید.")
            return
        invoice = self._picked_invoice()
        method = "cash"
        if self.method_combo is not None:
            method = str(self.method_combo.currentData() or "cash")
        if self.manual:
            source = "deposit" if self.direction == "in" else "withdraw"
        elif self.direction == "in":
            source = "receive"
        elif self.party_kind == "customer":
            source = "pay_customer"
        else:
            source = "pay"
        try:
            self.result = self.store.add_payment(
                self.direction, amount, date[0], date[1], date[2], party=party,
                invoice_id=int(invoice["id"]) if invoice else None, method=method,
                note=self.note_entry.text().strip(), source=source,
                party_kind=None if self.manual else self.party_kind)
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        self.accept()


class PaymentEditDialog(BaseDialog):
    """ویرایش یک گردش دستی صندوق (مبلغ، تاریخ، روش، توضیح)."""

    def __init__(self, parent, store, fmt, payment_id: int):
        row = store.payment(int(payment_id)) or {}
        title = f"ویرایش {row.get('source_label') or 'گردش صندوق'}"
        super().__init__(parent, title, width=560)
        self.store = store
        self.fmt = fmt
        self.payment_id = int(payment_id)
        self.result = None
        self.body.addWidget(muted(f"طرف حساب: {row.get('party') or '—'}"))
        form = QFormLayout()
        self.date = DateEntry()
        parts = str(row.get("jdate") or "").split("/")
        if len(parts) == 3:
            try:
                self.date.set(int(parts[0]), int(parts[1]), int(parts[2]))
            except ValueError:
                self.date.set_today()
        form.addRow("تاریخ", self.date)
        self.amount = MoneyEntry(value=int(row.get("amount") or 0), width=18)
        form.addRow("مبلغ (تومان)", self.amount)
        self.method_combo = QComboBox()
        for key, label in PAYMENT_METHODS.items():
            self.method_combo.addItem(label, key)
        self.method_combo.setCurrentIndex(max(0, self.method_combo.findData(row.get("method"))))
        form.addRow("روش پرداخت", fit_field(self.method_combo, "combo"))
        self.note_entry = QLineEdit(str(row.get("note") or ""))
        form.addRow("توضیح", fit_field(self.note_entry, "note"))
        self.body.addLayout(form)
        self.add_buttons("💾 ذخیره", self._save)

    def _save(self) -> None:
        date = self.date.get()
        if not date:
            warn(self, "تاریخ نامعتبر", "تاریخ را به شکل 1405/07/22 وارد کنید.")
            return
        try:
            self.result = self.store.update_payment(
                self.payment_id, self.amount.get_value(0) or 0, date[0], date[1], date[2],
                method=str(self.method_combo.currentData() or "cash"),
                note=self.note_entry.text().strip())
        except StoreError as exc:
            error(self, "ذخیره نشد", str(exc))
            return
        self.accept()


class CashRowDialog(BaseDialog):
    """ویرایش یک ثبت خدمات/هزینه از دفتر صندوق."""

    def __init__(self, parent, store, fmt, entry_id: int):
        row = store.cash_entry(int(entry_id)) or {}
        kind = str(row.get("kind") or "expense")
        super().__init__(parent, "ویرایش " + CASH_KINDS.get(kind, kind), width=560)
        self.store = store
        self.fmt = fmt
        self.entry_id = int(entry_id)
        self.kind = kind
        self.result = None
        form = QFormLayout()
        self.date = DateEntry()
        parts = str(row.get("jdate") or "").split("/")
        if len(parts) == 3:
            try:
                self.date.set(int(parts[0]), int(parts[1]), int(parts[2]))
            except ValueError:
                self.date.set_today()
        form.addRow("تاریخ", self.date)
        self.title_entry = QLineEdit(str(row.get("title") or ""))
        form.addRow("عنوان", fit_field(self.title_entry, "name"))
        self.category = QComboBox()
        self.category.setEditable(True)
        try:
            names = store.cash_categories(kind)
        except Exception:
            names = list(categories_for(kind))
        self.category.addItems(names)
        self.category.setCurrentText(str(row.get("category") or ""))
        form.addRow("دسته", fit_field(self.category, "combo"))
        self.amount = MoneyEntry(value=int(row.get("amount") or 0), width=18)
        form.addRow("مبلغ (تومان)", self.amount)
        self.received = MoneyEntry(value=int(row.get("cash_amount") or 0), width=18)
        form.addRow("دریافتی" if kind == "service" else "پرداختی", self.received)
        self.party_entry = QLineEdit(str(row.get("party") or ""))
        form.addRow("طرف حساب", fit_field(self.party_entry, "name"))
        self.note_entry = QLineEdit(str(row.get("note") or ""))
        form.addRow("توضیح", fit_field(self.note_entry, "note"))
        self.body.addLayout(form)
        self.add_buttons("💾 ذخیره", self._save)

    def _save(self) -> None:
        date = self.date.get()
        if not date:
            warn(self, "تاریخ نامعتبر", "تاریخ را به شکل 1405/07/22 وارد کنید.")
            return
        try:
            self.result = self.store.update_cash_entry(
                self.entry_id, self.kind, self.title_entry.text().strip(),
                self.amount.get_value(0) or 0, date[0], date[1], date[2],
                category=self.category.currentText().strip(),
                party=self.party_entry.text().strip(),
                note=self.note_entry.text().strip(),
                received=self.received.get_value(0))
        except StoreError as exc:
            error(self, "ذخیره نشد", str(exc))
            return
        self.accept()


class OpeningDialog(BaseDialog):
    """موجودی اولیهٔ صندوق."""

    def __init__(self, parent, store, fmt):
        super().__init__(parent, "موجودی اولیهٔ صندوق", width=480)
        self.store = store
        self.fmt = fmt
        self.result = None
        form = QFormLayout()
        self.amount = MoneyEntry(value=int(store.cash_opening() or 0), width=18)
        form.addRow("موجودی اولیه (تومان)", self.amount)
        self.note_entry = QLineEdit(str(store.cash_opening_note() or ""))
        form.addRow("توضیح", fit_field(self.note_entry, "note"))
        self.body.addLayout(form)
        self.add_buttons("💾 ذخیره", self._save)

    def _save(self) -> None:
        try:
            self.result = self.store.set_cash_opening(self.amount.get_value(0) or 0,
                                                      self.note_entry.text().strip())
        except StoreError as exc:
            error(self, "ذخیره نشد", str(exc))
            return
        self.accept()


# ------------------------------------------------------------------ طرف حساب‌ها
class PartyFormDialog(BaseDialog):
    """افزودن یا ویرایش طرف حساب."""

    def __init__(self, parent, store, fmt, party: Optional[Dict[str, Any]] = None):
        is_new = not party
        super().__init__(parent, "طرف حساب جدید" if is_new else
                         f"ویرایش «{party.get('name')}»", width=560)
        self.store = store
        self.fmt = fmt
        self.party = party or {}
        self.result = None
        form = QFormLayout()
        self.name_entry = QLineEdit(str(self.party.get("name") or ""))
        form.addRow("نام *", fit_field(self.name_entry, "name"))
        self.kind_combo = QComboBox()
        for key, label in PARTY_KINDS.items():
            self.kind_combo.addItem(label, key)
        self.kind_combo.setCurrentIndex(max(0, self.kind_combo.findData(
            self.party.get("kind") or "customer")))
        form.addRow("نوع", fit_field(self.kind_combo, "combo"))
        self.phone_entry = QLineEdit(str(self.party.get("phone") or ""))
        form.addRow("تلفن", fit_field(self.phone_entry, "code"))
        self.group_entry = QLineEdit(str(self.party.get("party_group") or ""))
        form.addRow("گروه", fit_field(self.group_entry, "text"))
        self.address_entry = QLineEdit(str(self.party.get("address") or ""))
        form.addRow("نشانی", fit_field(self.address_entry, "note"))
        self.opening = MoneyEntry(value=int(self.party.get("opening_balance") or 0), width=16)
        form.addRow("ماندهٔ اولیه (مثبت = طلب ما)", self.opening)
        self.note_entry = QLineEdit(str(self.party.get("note") or ""))
        form.addRow("توضیح", fit_field(self.note_entry, "note"))
        self.body.addLayout(form)
        self.add_buttons("💾 ذخیره", self._save)

    def _save(self) -> None:
        name = self.name_entry.text().strip()
        if not name:
            warn(self, "نام خالی است", "نام طرف حساب را وارد کنید.")
            self.name_entry.setFocus()
            return
        try:
            self.result = self.store.save_party(
                name, kind=str(self.kind_combo.currentData() or "customer"),
                phone=self.phone_entry.text().strip(),
                address=self.address_entry.text().strip(),
                note=self.note_entry.text().strip(),
                opening_balance=self.opening.get_value(0) or 0,
                party_id=self.party.get("id"),
                party_group=self.group_entry.text().strip())
        except StoreError as exc:
            error(self, "ذخیره نشد", str(exc))
            return
        self.accept()


class StatementDialog(BaseDialog):
    """صورت‌حساب و گردش حساب یک طرف حساب با چاپ و خروجی CSV."""

    def __init__(self, parent, store, fmt, party_name: str):
        super().__init__(parent, f"صورت‌حساب — {party_name}", width=1080, height=640)
        self.store = store
        self.fmt = fmt
        self.party_name = party_name
        self.statement: Dict[str, Any] = {}
        self.body.addWidget(muted(f"طرف حساب: {party_name}"))
        range_row = QHBoxLayout()
        range_row.addWidget(muted("از تاریخ:"))
        self.from_date = DateEntry(allow_empty=True)
        range_row.addWidget(self.from_date)
        range_row.addWidget(muted("تا تاریخ:"))
        self.to_date = DateEntry(allow_empty=True)
        range_row.addWidget(self.to_date)
        apply_range = primary_btn("🔍 نمایش بازه")
        apply_range.clicked.connect(self.refresh)
        range_row.addWidget(apply_range)
        clear_range = QPushButton("پاک کردن بازه")
        clear_range.clicked.connect(self._clear_range)
        range_row.addWidget(clear_range)
        range_row.addWidget(muted("خالی = همهٔ گردش حساب"), 1)
        self.body.addLayout(range_row)
        self.summary = muted("")
        self.body.addWidget(self.summary)
        self.tree = table(["تاریخ", "نوع", "شرح", "بدهکار (طلب ما)",
                           "بستانکار (بدهی ما)", "توضیح"])
        self.body.addWidget(self.tree, 1)
        actions = QHBoxLayout()
        print_btn = QPushButton("🖨 چاپ")
        print_btn.clicked.connect(self.print_statement)
        actions.addWidget(print_btn)
        csv_btn = QPushButton("📄 خروجی CSV")
        csv_btn.clicked.connect(self.export_csv)
        actions.addWidget(csv_btn)
        actions.addStretch(1)
        self.body.addLayout(actions)
        self.add_buttons("بستن", self.accept)
        self.refresh()

    def _clear_range(self) -> None:
        self.from_date.clear()
        self.to_date.clear()
        self.refresh()

    def _range(self):
        start = self.from_date.get()
        end = self.to_date.get()
        return (jalali.gregorian_str_of(*start) if start else None,
                jalali.gregorian_str_of(*end) if end else None)

    def refresh(self) -> None:
        start, end = self._range()
        self.statement = self.store.party_ledger(
            self.party_name, from_iso=start, to_iso=end) or {}
        rows = []
        for row in self.statement.get("rows") or []:
            rows.append([self.fmt.date(row.get("jdate") or ""),
                         str(row.get("kind_label") or ""),
                         str(row.get("title") or ""),
                         self.fmt.money(row.get("debit") or 0),
                         self.fmt.money(row.get("credit") or 0),
                         str(row.get("note") or "")])
        fill_table(self.tree, rows)
        closing = int(self.statement.get("closing") or 0)
        self.summary.setText(
            f"ماندهٔ قبل از بازه: {self.fmt.money_t(self.statement.get('opening') or 0)}"
            f"   •   جمع بدهکار: {self.fmt.money_t(self.statement.get('debit_total') or 0)}"
            f"   •   جمع بستانکار: {self.fmt.money_t(self.statement.get('credit_total') or 0)}"
            f"   •   {printing.statement_status_text(self.party_name, closing, self.fmt)}")

    def print_statement(self) -> None:
        try:
            printing.print_statement(self.statement, self.store, self.fmt)
        except Exception as exc:  # noqa: BLE001 - چاپ نباید پنجره را ببندد
            error(self, "چاپ ممکن نشد", str(exc))

    def export_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "ذخیرهٔ صورت‌حساب",
                                              f"صورت‌حساب-{self.party_name}.csv",
                                              "CSV (*.csv)")
        if not path:
            return
        try:
            self.store.export_statement_csv(path, self.statement)
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")


# ---------------------------------------------------------------------- چک‌ها
class ChequeDialog(BaseDialog):
    """ثبت یا ویرایش چک دریافتی/پرداختی."""

    def __init__(self, parent, store, fmt, cheque: Optional[Dict[str, Any]] = None):
        is_new = not cheque
        super().__init__(parent, "چک جدید" if is_new else "ویرایش چک", width=560)
        self.store = store
        self.fmt = fmt
        self.cheque = cheque or {}
        self.result = None
        form = QFormLayout()
        self.direction_combo = QComboBox()
        self.direction_combo.addItem("دریافتی (از مشتری)", "in")
        self.direction_combo.addItem("پرداختی (به تأمین‌کننده)", "out")
        self.direction_combo.setCurrentIndex(
            0 if (self.cheque.get("direction") or "in") == "in" else 1)
        form.addRow("نوع چک", fit_field(self.direction_combo, "combo"))
        self.amount = MoneyEntry(value=int(self.cheque.get("amount") or 0), width=18)
        form.addRow("مبلغ (تومان) *", self.amount)
        self.due = DateEntry()
        parts = str(self.cheque.get("jdate") or "").split("/")
        if len(parts) == 3:
            try:
                self.due.set(int(parts[0]), int(parts[1]), int(parts[2]))
            except ValueError:
                self.due.set_today()
        form.addRow("سررسید", self.due)
        self.party_picker = PartyPicker(self, store=store, kind=None)
        self.party_picker.set_name(str(self.cheque.get("party") or ""))
        form.addRow("طرف حساب", self.party_picker)
        self.bank_entry = QLineEdit(str(self.cheque.get("bank") or ""))
        form.addRow("بانک", fit_field(self.bank_entry, "text"))
        self.serial_entry = QLineEdit(str(self.cheque.get("serial") or ""))
        form.addRow("شمارهٔ چک", fit_field(self.serial_entry, "code"))
        self.note_entry = QLineEdit(str(self.cheque.get("note") or ""))
        form.addRow("توضیح", fit_field(self.note_entry, "note"))
        self.body.addLayout(form)
        self.add_buttons("💾 ذخیره", self._save)

    def _save(self) -> None:
        date = self.due.get()
        if not date:
            warn(self, "تاریخ نامعتبر", "سررسید را به شکل 1405/07/22 وارد کنید.")
            return
        try:
            if self.cheque.get("id"):
                self.result = self.store.update_cheque(
                    int(self.cheque["id"]), self.amount.get_value(0) or 0,
                    date[0], date[1], date[2],
                    party=self.party_picker.text(),
                    bank=self.bank_entry.text().strip(),
                    serial=self.serial_entry.text().strip(),
                    note=self.note_entry.text().strip())
            else:
                self.result = self.store.add_cheque(
                    str(self.direction_combo.currentData() or "in"),
                    self.amount.get_value(0) or 0, date[0], date[1], date[2],
                    party=self.party_picker.text(),
                    bank=self.bank_entry.text().strip(),
                    serial=self.serial_entry.text().strip(),
                    note=self.note_entry.text().strip())
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        self.accept()


# ------------------------------------------------------------------- برگشت کالا

class ReturnDialog(BaseDialog):
    """ثبت یک سند برگشت از یک یا چند فاکتور.

    چهار فیلتر (طرف حساب، کالا، بازهٔ تاریخ و شمارهٔ فاکتور) با هم روی فهرست
    فاکتورها اعمال می‌شوند؛ از فاکتور انتخاب‌شده کالاها را با تعداد برگشتی به
    «سند برگشت» اضافه می‌کنیم و در پایان همه با یک دکمه ثبت می‌شوند.
    """

    def __init__(self, parent, store, fmt):
        super().__init__(parent, "ثبت سند برگشت", width=1120, height=780)
        self.store = store
        self.fmt = fmt
        self.result = None
        self._lines: List[Dict[str, Any]] = []
        self._items: List[Dict[str, Any]] = []
        self._invoices: Dict[int, Dict[str, Any]] = {}

        # سرصفحهٔ سند: هر عنوان دقیقاً کنار کادر خودش
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(field_label("نوع سند:"))
        self.kind_combo = QComboBox()
        for key, label in RETURN_KINDS.items():
            self.kind_combo.addItem(label, key)
        self.kind_combo.currentIndexChanged.connect(self._kind_changed)
        top.addWidget(fit_field(self.kind_combo, "combo"))
        top.addWidget(field_label("تاریخ برگشت:"))
        self.date = DateEntry()
        top.addWidget(self.date)
        top.addStretch(1)
        self.count_label = muted("")
        top.addWidget(self.count_label)
        self.body.addLayout(top)

        # فیلترهای فهرست فاکتور — همه با هم (AND) اعمال می‌شوند. شبکهٔ دو
        # ستونه هر برچسب را در ستون خودش و چسبیده به کادرش نگه می‌دارد.
        filters = QGridLayout()
        filters.setHorizontalSpacing(10)
        filters.setVerticalSpacing(8)
        self.party_picker = PartyPicker(self, store=store, kind="customer",
                                       on_change=self._filters_changed)
        self.product_entry = ProductPicker(self, store=store)
        self.product_entry.editTextChanged.connect(self._filters_changed)
        self.product_entry.currentIndexChanged.connect(self._filters_changed)
        filters.addWidget(field_label("طرف حساب:"), 0, 0)
        filters.addWidget(self.party_picker, 0, 1)
        filters.addWidget(field_label("کالا:"), 0, 2)
        filters.addWidget(self.product_entry, 0, 3)

        self.invoice_no_entry = QLineEdit()
        self.invoice_no_entry.setPlaceholderText("تمام یا بخشی از شماره")
        self.invoice_no_entry.setMaximumWidth(field_width("code"))
        self.invoice_no_entry.textChanged.connect(self._filters_changed)
        filters.addWidget(field_label("شمارهٔ فاکتور:"), 1, 0)
        filters.addWidget(self.invoice_no_entry, 1, 1)

        # «از تاریخ» و «تا تاریخ» در یک ردیف کنار هم می‌آیند تا بازه یک نگاه دیده شود.
        self.from_date = DateEntry(allow_empty=True, on_change=self._filters_changed)
        self.to_date = DateEntry(allow_empty=True, on_change=self._filters_changed)
        date_row = QHBoxLayout()
        date_row.setSpacing(8)
        date_row.addWidget(field_label("از تاریخ:"))
        date_row.addWidget(self.from_date)
        date_row.addWidget(field_label("تا تاریخ:"))
        date_row.addWidget(self.to_date)
        date_row.addStretch(1)
        filters.addLayout(date_row, 1, 2, 1, 2)
        clear = QPushButton("🧹 پاک کردن فیلترها")
        clear.clicked.connect(self._clear_filters)
        filters.addWidget(clear, 2, 2, 1, 2, Qt.AlignRight | Qt.AlignVCenter)
        filters.setColumnStretch(4, 1)
        self.body.addLayout(filters)

        # کادر فاکتور کوتاه‌تر شد و فلش قرمز کنارش فهرست فاکتورها را باز می‌کند.
        invoice_row = QHBoxLayout()
        invoice_row.setSpacing(6)
        invoice_row.addWidget(field_label("فاکتور:"))
        self.invoice_combo = QComboBox()
        self.invoice_combo.setMinimumWidth(field_width("name"))
        self.invoice_combo.setMaximumWidth(440)
        self.invoice_combo.currentIndexChanged.connect(self._load_lines)
        self.invoice_arrow = QPushButton("▼")
        self.invoice_arrow.setObjectName("comboArrow")
        self.invoice_arrow.setToolTip("نمایش فهرست فاکتورها")
        self.invoice_arrow.setCursor(Qt.PointingHandCursor)
        self.invoice_arrow.setFixedWidth(36)
        self.invoice_arrow.setMinimumHeight(30)
        self.invoice_arrow.clicked.connect(self._show_invoice_list)
        invoice_row.addWidget(self.invoice_combo)
        invoice_row.addWidget(self.invoice_arrow)
        invoice_row.addStretch(1)
        self.body.addLayout(invoice_row)
        self.party_label = muted("طرف حساب: —")
        self.body.addWidget(self.party_label)

        self.tree = QTableWidget(0, 4)
        self.tree.setHorizontalHeaderLabels(
            ["کالا", "تعداد فاکتور", "تعداد برگشتی", "قیمت واحد"])
        self.tree.setLayoutDirection(Qt.RightToLeft)
        self.tree.verticalHeader().setVisible(False)
        self.tree.setMinimumHeight(96)
        self.body.addWidget(self.tree, 1)

        add_row = QHBoxLayout()
        add_btn = primary_btn("➕ افزودن به سند برگشت")
        add_btn.clicked.connect(self._add_lines)
        add_row.addWidget(add_btn)
        add_row.addWidget(muted(
            "تعداد برگشتی هر کالا را بنویس و به سند اضافه کن؛ می‌توانی فیلترها را "
            "عوض کنی و از فاکتور دیگری هم کالا به همین سند اضافه کنی."), 1)
        self.body.addLayout(add_row)

        self.body.addWidget(muted("سطرهای سند برگشت:"))
        self.items_tree = table(["کالا", "فاکتور مبدأ", "تاریخ فاکتور", "تعداد",
                                 "قیمت واحد", "جمع"])
        self.items_tree.setMinimumHeight(88)
        self.body.addWidget(self.items_tree, 1)

        items_actions = QHBoxLayout()
        remove = QPushButton("🗑 حذف سطر انتخاب‌شده")
        remove.clicked.connect(self._remove_item)
        items_actions.addWidget(remove)
        self.total_label = QLabel("")
        self.total_label.setObjectName("cardTitle")
        items_actions.addWidget(self.total_label, 1)
        self.body.addLayout(items_actions)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        bottom.addWidget(field_label("تسویهٔ نقدی (تومان):"))
        self.refund = MoneyEntry(value=0, width=18)
        self.refund.textChanged.connect(self._refresh_totals)
        bottom.addWidget(self.refund)
        self.balance_hint = muted("")
        bottom.addWidget(self.balance_hint, 1)
        self.body.addLayout(bottom)

        note_row = QHBoxLayout()
        note_row.setSpacing(8)
        note_row.addWidget(field_label("توضیح:"))
        self.note_entry = QLineEdit("")
        self.note_entry.setMaximumWidth(field_width("note") * 2)
        note_row.addWidget(self.note_entry)
        note_row.addStretch(1)
        self.body.addLayout(note_row)
        self.add_buttons("💾 ثبت برگشت", self._save)

        self._reload_invoices()
        self._render_items()

    # ------------------------------------------------------------------ کمکی
    def _kind(self) -> str:
        return str(self.kind_combo.currentData() or "sell_return")

    def _invoice_kind(self) -> str:
        return "sell" if self._kind() == "sell_return" else "buy"

    def _range(self):
        """بازهٔ تاریخ فیلتر به تاریخ میلادی (خالی = بدون محدودیت)."""
        start = self.from_date.get()
        end = self.to_date.get()
        return (jalali.gregorian_str_of(*start) if start else None,
                jalali.gregorian_str_of(*end) if end else None)

    def _kind_changed(self, *_args) -> None:
        self.party_picker.kind = "customer" if self._kind() == "sell_return" else "supplier"
        self.party_picker.reload(keep=True)
        self._items = []
        self.refund.set_value(0)
        self._render_items()
        self._reload_invoices()

    def _clear_filters(self) -> None:
        self.party_picker.set_name("")
        self.product_entry.set_name("")
        self.invoice_no_entry.clear()
        self.from_date.clear()
        self.to_date.clear()
        self._reload_invoices()

    def _filters_changed(self, *_args) -> None:
        self._reload_invoices()
        self._refresh_totals()

    def _reload_invoices(self, *_args) -> None:
        keep = self.invoice_combo.currentData()
        start, end = self._range()
        try:
            invoices = self.store.search_invoices_for_return(
                self._invoice_kind(), party=self.party_picker.text(),
                product=self.product_entry.text(),
                invoice_no=self.invoice_no_entry.text(),
                from_iso=start, to_iso=end, limit=400)
        except Exception:
            invoices = []
        self._invoices = {int(inv["id"]): inv for inv in invoices}
        self.invoice_combo.blockSignals(True)
        self.invoice_combo.clear()
        for inv in invoices:
            text = (f"{inv.get('invoice_no') or inv.get('id')} — "
                    f"{self.fmt.date(inv.get('jdate') or '')} — "
                    f"{inv.get('party') or '—'} — {self.fmt.money(inv.get('total') or 0)}")
            self.invoice_combo.addItem(text, int(inv["id"]))
        index = self.invoice_combo.findData(keep) if keep is not None else -1
        if index >= 0:
            self.invoice_combo.setCurrentIndex(index)
        self.invoice_combo.blockSignals(False)
        self.count_label.setText(
            f"{self.fmt.qty(len(invoices))} فاکتور با این فیلترها")
        self._load_lines()

    def _show_invoice_list(self) -> None:
        """باز کردن فهرست فاکتورها با فلش کنار کادر فاکتور."""
        if self.invoice_combo.count():
            self.invoice_combo.showPopup()

    def _load_lines(self, *_args) -> None:
        self._lines = []
        invoice_id = self.invoice_combo.currentData()
        self.tree.setRowCount(0)
        if not invoice_id:
            self.party_label.setText("طرف حساب: —")
            return
        invoice = (self._invoices.get(int(invoice_id))
                   or self.store.invoice(int(invoice_id)) or {})
        self.party_label.setText(
            f"طرف حساب: {invoice.get('party') or '—'}   •   "
            f"فاکتور {invoice.get('invoice_no') or invoice_id}   •   "
            f"{self.fmt.date(invoice.get('jdate') or '')}")
        needle = normalize(str(self.product_entry.text() or ""))
        for line in self.store.invoice_lines(int(invoice_id)):
            # اگر کالایی فیلتر شده باشد، فقط سطر همان کالا نشان داده می‌شود.
            if needle and needle not in normalize(str(line.get("product_name") or "")):
                continue
            self._lines.append(dict(line))
        self.tree.setRowCount(len(self._lines))
        for i, line in enumerate(self._lines):
            name_item = QTableWidgetItem(str(line.get("product_name") or ""))
            qty_item = QTableWidgetItem(self.fmt.qty(line.get("qty") or 0))
            back = QLineEdit("0")
            back.setAlignment(Qt.AlignCenter)
            price_item = QTableWidgetItem(self.fmt.money(line.get("unit_price") or 0))
            for item in (name_item, qty_item, price_item):
                item.setTextAlignment(Qt.AlignCenter)
            self.tree.setItem(i, 0, name_item)
            self.tree.setItem(i, 1, qty_item)
            self.tree.setCellWidget(i, 2, back)
            self.tree.setItem(i, 3, price_item)

    def _add_lines(self) -> None:
        invoice_id = self.invoice_combo.currentData()
        if not invoice_id:
            warn(self, "فاکتور انتخاب نشده", "اول فاکتور مبدأ را انتخاب کنید.")
            return
        invoice = (self._invoices.get(int(invoice_id))
                   or self.store.invoice(int(invoice_id)) or {})
        invoice_party = str(invoice.get("party") or "")
        current_party = self.party_picker.text()
        if (current_party and invoice_party
                and normalize(current_party) != normalize(invoice_party)):
            warn(self, "طرف حساب متفاوت",
                 "سطرهای یک سند برگشت باید از فاکتورهای یک طرف حساب باشند.\n\n"
                 f"طرف حساب این سند: «{current_party}»\n"
                 f"طرف حساب این فاکتور: «{invoice_party}»")
            return
        added = 0
        for i, line in enumerate(self._lines):
            widget = self.tree.cellWidget(i, 2)
            try:
                qty = int((widget.text() if widget else "0") or 0)
            except ValueError:
                qty = 0
            if qty <= 0:
                continue
            product_id = int(line["product_id"])
            unit_price = int(line.get("unit_price") or 0)
            existing = next((item for item in self._items
                             if item["invoice_id"] == int(invoice_id)
                             and item["product_id"] == product_id), None)
            if existing:
                existing["qty"] += qty
            else:
                self._items.append({
                    "invoice_id": int(invoice_id),
                    "invoice_no": str(invoice.get("invoice_no") or ""),
                    "invoice_jdate": str(invoice.get("jdate") or ""),
                    "product_id": product_id,
                    "product_name": str(line.get("product_name") or ""),
                    "qty": qty, "unit_price": unit_price})
            if widget is not None:
                widget.setText("0")
            added += 1
        if not added:
            warn(self, "تعداد برگشتی خالی است",
                 "برای حداقل یک کالا تعداد برگشتی را بزرگ‌تر از صفر بنویسید.")
            return
        if not current_party and invoice_party:
            self.party_picker.set_name(invoice_party)
        self._render_items()

    def _remove_item(self) -> None:
        row = self.items_tree.currentRow()
        if row < 0 or row >= len(self._items):
            warn(self, "انتخاب نشده", "اول یک سطر از سند برگشت را انتخاب کنید.")
            return
        self._items.pop(row)
        self._render_items()

    def _total(self) -> int:
        return sum(int(item["qty"]) * int(item["unit_price"]) for item in self._items)

    def _render_items(self) -> None:
        rows = []
        for item in self._items:
            rows.append([item["product_name"],
                         item["invoice_no"] or "—",
                         self.fmt.date(item["invoice_jdate"] or "") or "—",
                         self.fmt.qty(item["qty"]),
                         self.fmt.money(item["unit_price"]),
                         self.fmt.money(int(item["qty"]) * int(item["unit_price"]))])
        fill_table(self.items_tree, rows)
        self._refresh_totals()

    def _refresh_totals(self, *_args) -> None:
        total = self._total()
        refund = self.refund.get_value(0) or 0
        self.total_label.setText(
            f"جمع سند برگشت: {self.fmt.money_t(total)}   •   "
            f"باقی‌مانده: {self.fmt.money_t(max(total - refund, 0))}")
        party = self.party_picker.text()
        if not party:
            self.balance_hint.setText("")
            return
        try:
            balance = self.store.party_balance(party)
        except Exception:
            balance = 0
        # اثر سند برگشت روی مانده: برگشت از فروش حساب مشتری را کم می‌کند و
        # برگشت از خرید حساب تأمین‌کننده را زیاد.
        effect = total - refund
        after = balance - effect if self._kind() == "sell_return" else balance + effect
        if after > 0:
            status = f"طلب ما بعد از ثبت: {self.fmt.money_t(after)}"
        elif after < 0:
            status = f"بدهی ما بعد از ثبت: {self.fmt.money_t(-after)}"
        else:
            status = "حساب بعد از ثبت تسویه است"
        self.balance_hint.setText(
            f"مانده فعلی: {self.fmt.money_t(balance)}   •   {status}")

    def _save(self) -> None:
        if not self._items:
            warn(self, "سند برگشت خالی است",
                 "اول از فاکتورها کالا اضافه کنید؛ حداقل یک سطر لازم است.")
            return
        date = self.date.get()
        if not date:
            warn(self, "تاریخ نامعتبر", "تاریخ را به شکل 1405/07/22 وارد کنید.")
            return
        party = self.party_picker.text()
        if not party:
            first = self._invoices.get(int(self._items[0]["invoice_id"])) or {}
            party = str(first.get("party") or "")
        items = [{"product_id": int(item["product_id"]), "qty": int(item["qty"]),
                  "unit_price": int(item["unit_price"]),
                  "invoice_id": int(item["invoice_id"]),
                  "invoice_no": item.get("invoice_no") or "",
                  "invoice_jdate": item.get("invoice_jdate") or ""}
                 for item in self._items]
        try:
            self.result = self.store.add_return(
                self._kind(), items, date[0], date[1], date[2],
                party=party, note=self.note_entry.text().strip(),
                refund=self.refund.get_value(0) or 0)
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        self.accept()


# -------------------------------------------------------------------- انبارها
class WarehouseFormDialog(BaseDialog):
    """افزودن یا ویرایش انبار."""

    def __init__(self, parent, store, fmt, warehouse: Optional[Dict[str, Any]] = None):
        is_new = not warehouse
        super().__init__(parent, "انبار جدید" if is_new else
                         f"ویرایش «{warehouse.get('name')}»", width=520)
        self.store = store
        self.fmt = fmt
        self.warehouse = warehouse or {}
        self.result = None
        form = QFormLayout()
        self.name_entry = QLineEdit(str(self.warehouse.get("name") or ""))
        form.addRow("نام انبار *", fit_field(self.name_entry, "name"))
        self.note_entry = QLineEdit(str(self.warehouse.get("note") or ""))
        form.addRow("توضیح", fit_field(self.note_entry, "note"))
        self.default_check = QComboBox()
        self.default_check.addItem("خیر", False)
        self.default_check.addItem("بله", True)
        self.default_check.setCurrentIndex(1 if self.warehouse.get("is_default") else 0)
        form.addRow("انبار پیش‌فرض", fit_field(self.default_check, "combo"))
        self.body.addLayout(form)
        self.add_buttons("💾 ذخیره", self._save)

    def _save(self) -> None:
        name = self.name_entry.text().strip()
        if not name:
            warn(self, "نام خالی است", "نام انبار را وارد کنید.")
            return
        try:
            self.result = self.store.save_warehouse(
                name, note=self.note_entry.text().strip(),
                wid=self.warehouse.get("id"),
                set_default=bool(self.default_check.currentData()))
        except StoreError as exc:
            error(self, "ذخیره نشد", str(exc))
            return
        self.accept()


class TransferDialog(BaseDialog):
    """انتقال کالا از یک انبار به انبار دیگر."""

    def __init__(self, parent, store, fmt, warehouse_id: Optional[int] = None,
                 product_id: Optional[int] = None):
        super().__init__(parent, "انتقال کالا بین انبارها", width=620)
        self.store = store
        self.fmt = fmt
        self.result = None
        warehouses = store.warehouses()
        form = QFormLayout()
        self.product_combo = QComboBox()
        self.product_combo.setEditable(True)
        self.product_combo.setInsertPolicy(QComboBox.NoInsert)
        for product in store.products():
            if not product.get("archived"):
                self.product_combo.addItem(str(product["name"]), int(product["id"]))
        if product_id:
            index = self.product_combo.findData(int(product_id))
            if index >= 0:
                self.product_combo.setCurrentIndex(index)
        # جست‌وجوی هر بخشی از نام کالا (از اول، وسط یا آخر نام)
        enable_combo_search(self.product_combo)
        form.addRow("کالا *", fit_field(self.product_combo, "name"))
        self.from_combo = QComboBox()
        for wh in warehouses:
            self.from_combo.addItem(str(wh["name"]), int(wh["id"]))
        if warehouse_id:
            index = self.from_combo.findData(int(warehouse_id))
            if index >= 0:
                self.from_combo.setCurrentIndex(index)
        form.addRow("از انبار", fit_field(self.from_combo, "combo"))
        self.to_combo = QComboBox()
        for wh in warehouses:
            self.to_combo.addItem(str(wh["name"]), int(wh["id"]))
        if self.to_combo.count() > 1:
            self.to_combo.setCurrentIndex(1)
        form.addRow("به انبار", fit_field(self.to_combo, "combo"))
        self.qty = QtyEntry(value=1)
        form.addRow("تعداد", self.qty)
        self.date = DateEntry()
        form.addRow("تاریخ", self.date)
        self.note_entry = QLineEdit("")
        form.addRow("توضیح", fit_field(self.note_entry, "note"))
        self.body.addLayout(form)
        self.add_buttons("💾 انتقال", self._save)

    def _save(self) -> None:
        product_id = self.product_combo.currentData()
        if not product_id:
            # اگر فقط بخشی از نام تایپ شده باشد، همان کالا پیدا می‌شود.
            typed = self.product_combo.currentText().strip()
            product = self.store.find_product(typed) if typed else None
            product_id = int(product["id"]) if product else None
        if not product_id:
            warn(self, "کالا انتخاب نشده", "کالای مورد نظر را از فهرست انتخاب کنید.")
            return
        if self.from_combo.currentData() == self.to_combo.currentData():
            warn(self, "انبارها یکسان‌اند", "انبار مبدأ و مقصد باید متفاوت باشند.")
            return
        qty = self.qty.get_value(0) or 0
        if qty <= 0:
            warn(self, "تعداد نامعتبر", "تعداد باید بزرگ‌تر از صفر باشد.")
            return
        date = self.date.get() or jalali.today()
        try:
            self.result = self.store.transfer_stock(
                int(product_id), int(self.from_combo.currentData()),
                int(self.to_combo.currentData()), qty, date[0], date[1], date[2],
                note=self.note_entry.text().strip())
        except StoreError as exc:
            error(self, "انتقال انجام نشد", str(exc))
            return
        self.accept()


class AgingDialog(BaseDialog):
    """گزارش موجودی راکد (کالاهایی که مدت‌ها گردشی نداشته‌اند)."""

    def __init__(self, parent, store, fmt, warehouse_id: Optional[int] = None):
        super().__init__(parent, "موجودی راکد", width=900, height=560)
        self.store = store
        self.fmt = fmt
        top = QHBoxLayout()
        top.addWidget(QLabel("بدون گردش بیش از (روز):"))
        self.days = QSpinBox()
        self.days.setRange(1, 3650)
        self.days.setValue(90)
        self.days.valueChanged.connect(self.refresh)
        top.addWidget(self.days)
        top.addWidget(QLabel("انبار:"))
        self.warehouse_combo = QComboBox()
        self.warehouse_combo.addItem("همهٔ انبارها", None)
        for wh in store.warehouses():
            self.warehouse_combo.addItem(str(wh["name"]), int(wh["id"]))
        if warehouse_id:
            index = self.warehouse_combo.findData(int(warehouse_id))
            if index >= 0:
                self.warehouse_combo.setCurrentIndex(index)
        self.warehouse_combo.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.warehouse_combo)
        top.addStretch(1)
        self.body.addLayout(top)
        self.tree = table(["کالا", "انبار", "موجودی", "ارزش", "آخرین گردش", "روز"])
        self.body.addWidget(self.tree, 1)
        self.add_buttons("بستن", self.accept)
        self.refresh()

    def refresh(self) -> None:
        rows = self.store.aging_report(self.days.value(),
                                      self.warehouse_combo.currentData())
        fill_table(self.tree, [
            [str(r.get("product_name") or r.get("name") or ""),
             str(r.get("warehouse_name") or r.get("warehouse") or ""),
             self.fmt.qty(r.get("qty") or r.get("stock") or 0),
             self.fmt.money(r.get("value") or 0),
             self.fmt.date(r.get("last_jdate") or r.get("jdate") or ""),
             self.fmt.qty(r.get("days") or 0)] for r in rows])


class UomDialog(BaseDialog):
    """واحدهای شمارش فرعی یک کالا (مثلاً کارتن = ۱۲ عدد)."""

    def __init__(self, parent, store, fmt, product_id: Optional[int] = None):
        super().__init__(parent, "واحدهای فرعی کالا", width=620)
        self.store = store
        self.fmt = fmt
        form = QFormLayout()
        self.product_combo = QComboBox()
        self.product_combo.setEditable(True)
        self.product_combo.setInsertPolicy(QComboBox.NoInsert)
        for product in store.products():
            if not product.get("archived"):
                self.product_combo.addItem(str(product["name"]), int(product["id"]))
        if product_id:
            index = self.product_combo.findData(int(product_id))
            if index >= 0:
                self.product_combo.setCurrentIndex(index)
        enable_combo_search(self.product_combo)
        self.product_combo.currentIndexChanged.connect(self.refresh)
        form.addRow("کالا", fit_field(self.product_combo, "name"))
        self.unit_combo = QComboBox()
        self.unit_combo.setEditable(True)
        for unit in store.uoms():
            self.unit_combo.addItem(str(unit["name"]))
        form.addRow("واحد", fit_field(self.unit_combo, "combo"))
        self.factor = MoneyEntry(value=1, width=8)
        form.addRow("ضریب به واحد پایه", self.factor)
        self.body.addLayout(form)
        add = primary_btn("➕ افزودن واحد")
        add.clicked.connect(self._add)
        self.body.addWidget(add)
        self.tree = table(["واحد", "ضریب"])
        self.body.addWidget(self.tree, 1)
        buttons = QHBoxLayout()
        delete = QPushButton("🗑 حذف واحد انتخاب‌شده")
        delete.clicked.connect(self._delete)
        buttons.addWidget(delete)
        buttons.addStretch(1)
        self.body.addLayout(buttons)
        self.add_buttons("بستن", self.accept)
        self.refresh()

    def _product_id(self) -> Optional[int]:
        data = self.product_combo.currentData()
        if data:
            return int(data)
        typed = self.product_combo.currentText().strip()
        if not typed:
            return None
        product = self.store.find_product(typed)
        return int(product["id"]) if product else None

    def refresh(self) -> None:
        pid = self._product_id()
        rows = []
        self._ids: List[int] = []
        if pid:
            for row in self.store.product_uoms(int(pid)):
                rows.append([str(row.get("name") or ""), self.fmt.qty(row.get("factor") or 0)])
                self._ids.append(int(row["id"]))
        fill_table(self.tree, rows)
        for i, uid in enumerate(self._ids):
            cell = self.tree.item(i, 0)
            if cell is not None:
                cell.setData(Qt.UserRole, uid)

    def _add(self) -> None:
        pid = self._product_id()
        if not pid:
            warn(self, "کالا انتخاب نشده", "اول کالا را انتخاب کنید.")
            return
        name = self.unit_combo.currentText().strip()
        if not name:
            warn(self, "واحد خالی است", "نام واحد را بنویسید.")
            return
        try:
            self.store.set_product_uom(int(pid), name, self.factor.get_value(1) or 1)
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        self.refresh()

    def _delete(self) -> None:
        pid = self._product_id()
        uid = selected_id(self.tree)
        if not pid or uid is None:
            warn(self, "انتخاب نشده", "اول یک واحد را از فهرست انتخاب کنید.")
            return
        self.store.delete_product_uom(int(pid), int(uid))
        self.refresh()


# --------------------------------------------------------------------- کاربران
class UserFormDialog(BaseDialog):
    """افزودن یا ویرایش کاربر (ادمین/کاربر)."""

    def __init__(self, parent, store, fmt, user: Optional[Dict[str, Any]] = None):
        is_new = not user
        super().__init__(parent, "کاربر جدید" if is_new else
                         f"ویرایش «{user.get('username')}»", width=520)
        self.store = store
        self.fmt = fmt
        self.user = user or {}
        self.result = None
        form = QFormLayout()
        self.username_entry = QLineEdit(str(self.user.get("username") or ""))
        form.addRow("نام کاربری *", fit_field(self.username_entry, "code"))
        self.name_entry = QLineEdit(str(self.user.get("name") or ""))
        form.addRow("نام نمایشی", fit_field(self.name_entry, "name"))
        self.role_combo = QComboBox()
        self.role_combo.addItem("ادمین", "admin")
        self.role_combo.addItem("کاربر", "user")
        self.role_combo.setCurrentIndex(0 if (self.user.get("role") or "admin") == "admin" else 1)
        self.role_combo.setEnabled((self.user.get("role") or "") != "owner")
        form.addRow("نقش", fit_field(self.role_combo, "combo"))
        self.password_entry = QLineEdit("")
        self.password_entry.setEchoMode(QLineEdit.Password)
        form.addRow("رمز عبور" + ("" if is_new else " (خالی = بدون تغییر)"),
                    fit_field(self.password_entry, "code"))
        self.body.addLayout(form)
        self.add_buttons("💾 ذخیره", self._save)

    def _save(self) -> None:
        username = self.username_entry.text().strip()
        if not username:
            warn(self, "نام کاربری خالی", "نام کاربری را وارد کنید.")
            return
        password = self.password_entry.text()
        try:
            if self.user.get("id"):
                self.result = self.store.update_user(
                    int(self.user["id"]), username=username,
                    name=self.name_entry.text().strip(),
                    role=None if self.user.get("role") == "owner"
                    else str(self.role_combo.currentData()))
                if password:
                    self.store.set_user_password(int(self.user["id"]), password)
            else:
                if not password:
                    warn(self, "رمز خالی", "برای کاربر جدید رمز عبور لازم است.")
                    return
                self.result = self.store.add_user(
                    username, password, str(self.role_combo.currentData() or "admin"),
                    self.name_entry.text().strip())
        except StoreError as exc:
            error(self, "ذخیره نشد", str(exc))
            return
        self.accept()


# ---------------------------------------------------------------- ماشین‌حساب
class CalculatorDialog(BaseDialog):
    """ماشین‌حساب سادهٔ برنامه (عدد صحیح، مناسب تومان)."""

    KEYS = [["C", "⌫", "÷", "×"],
            ["7", "8", "9", "-"],
            ["4", "5", "6", "+"],
            ["1", "2", "3", "="],
            ["0", "00", "000", ""]]

    def __init__(self, parent=None):
        super().__init__(parent, "ماشین‌حساب", width=320)
        self.result = 0
        self._entry = ""
        self._acc: Optional[int] = None
        self._op: Optional[str] = None
        self.display = QLabel("0")
        self.display.setObjectName("cardTitle")
        self.display.setAlignment(Qt.AlignCenter)
        self.display.setMinimumHeight(48)
        self.body.addWidget(self.display)
        grid = QGridLayout()
        for r, row in enumerate(self.KEYS):
            for c, key in enumerate(row):
                if not key:
                    continue
                button = QPushButton(key)
                button.setMinimumHeight(42)
                if key in ("=",):
                    button.setObjectName("primary")
                button.clicked.connect(lambda _checked=False, k=key: self.press(k))
                grid.addWidget(button, r, c)
        self.body.addLayout(grid)
        self.add_buttons("بستن", self.accept)

    def press(self, key: str) -> None:
        if key == "C":
            self._entry, self._acc, self._op, self.result = "", None, None, 0
        elif key == "⌫":
            self._entry = self._entry[:-1]
        elif key in ("+", "-", "×", "÷"):
            self._apply()
            self._op = key
            self._acc = self._value()
            self._entry = ""
        elif key == "=":
            self._apply()
            self._op = None
            self._acc = None
            self._entry = str(self.result)
        else:
            self._entry += key
        self.display.setText(self._format())

    def _value(self) -> int:
        try:
            return int(self._entry or 0)
        except ValueError:
            return 0

    def _apply(self) -> None:
        if self._op is None or self._acc is None:
            self.result = self._value()
            return
        current = self._value()
        if self._op == "+":
            self.result = self._acc + current
        elif self._op == "-":
            self.result = self._acc - current
        elif self._op == "×":
            self.result = self._acc * current
        elif self._op == "÷":
            self.result = int(self._acc / current) if current else self._acc
        self._acc = self.result

    def _format(self) -> str:
        if self._op is not None and not self._entry:
            return f"{self._acc:,}" if self._acc is not None else "0"
        return self._entry or "0"


# ------------------------------------------------------------ شمارش و سفارش
class ReconcileDialog(BaseDialog):
    """شمارش فیزیکی انبار و ثبت مغایرت (اختلاف دفتری با شمارش‌شده)."""

    def __init__(self, parent, store, fmt, warehouse_id: Optional[int] = None):
        super().__init__(parent, "شمارش انبار و ثبت مغایرت", width=920, height=640)
        self.store = store
        self.fmt = fmt
        self.result = None
        self.rows: List[Dict[str, Any]] = []
        top = QHBoxLayout()
        top.addWidget(QLabel("انبار:"))
        self.warehouse_combo = QComboBox()
        for warehouse in store.warehouses():
            self.warehouse_combo.addItem(str(warehouse["name"]), int(warehouse["id"]))
        if warehouse_id:
            index = self.warehouse_combo.findData(int(warehouse_id))
            if index >= 0:
                self.warehouse_combo.setCurrentIndex(index)
        self.warehouse_combo.currentIndexChanged.connect(self.refresh)
        top.addWidget(fit_field(self.warehouse_combo, "combo"))
        top.addWidget(muted("تعداد واقعی هر کالا را بنویس؛ خالی یعنی شمارش نشده."))
        top.addStretch(1)
        self.body.addLayout(top)
        self.tree = table(["کالا", "موجودی دفتری", "تعداد شمارش‌شده", "اختلاف"])
        self.body.addWidget(self.tree, 1)
        self.summary = muted("")
        self.body.addWidget(self.summary)
        self.add_buttons("💾 ثبت مغایرت", self._save)
        self.refresh()

    def refresh(self) -> None:
        warehouse_id = self.warehouse_combo.currentData()
        try:
            self.rows = (self.store.reconcile_preview(int(warehouse_id))
                         if warehouse_id else [])
        except Exception:
            self.rows = []
        self.tree.setRowCount(len(self.rows))
        for index, row in enumerate(self.rows):
            name = QTableWidgetItem(str(row.get("name") or ""))
            ledger = QTableWidgetItem(self.fmt.qty(row.get("ledger_qty") or 0))
            diff = QTableWidgetItem("—")
            for item in (name, ledger, diff):
                item.setTextAlignment(Qt.AlignCenter)
            name.setData(Qt.UserRole, int(row["product_id"]))
            ledger.setData(Qt.UserRole, int(row.get("ledger_qty") or 0))
            entry = QLineEdit("")
            entry.setAlignment(Qt.AlignCenter)
            entry.setPlaceholderText("—")
            entry.textChanged.connect(lambda _text, i=index: self._update_diff(i))
            self.tree.setItem(index, 0, name)
            self.tree.setItem(index, 1, ledger)
            self.tree.setCellWidget(index, 2, entry)
            self.tree.setItem(index, 3, diff)
        self._update_summary()

    def _counted(self, index: int) -> Optional[int]:
        widget = self.tree.cellWidget(index, 2)
        text = re.sub(r"[^\d-]", "", widget.text()) if widget else ""
        if not text or text == "-":
            return None
        try:
            return int(text)
        except ValueError:
            return None

    def _update_diff(self, index: int) -> None:
        counted = self._counted(index)
        cell = self.tree.item(index, 3)
        ledger_cell = self.tree.item(index, 1)
        if cell is None or ledger_cell is None:
            return
        ledger = int(ledger_cell.data(Qt.UserRole) or 0)
        if counted is None:
            cell.setText("—")
        else:
            diff = counted - ledger
            cell.setText(("+" if diff > 0 else "") + self.fmt.qty(diff))
        self._update_summary()

    def _update_summary(self) -> None:
        changed = sum(1 for i in range(len(self.rows)) if self._counted(i) is not None)
        self.summary.setText(f"کالای شمارش‌شده: {self.fmt.qty(changed)} از "
                             f"{self.fmt.qty(len(self.rows))}")

    def _save(self) -> None:
        warehouse_id = self.warehouse_combo.currentData()
        counts = {}
        for index, row in enumerate(self.rows):
            counted = self._counted(index)
            if counted is not None:
                counts[int(row["product_id"])] = counted
        if not counts:
            warn(self, "شمارش خالی است", "برای حداقل یک کالا تعداد شمارش‌شده را بنویس.")
            return
        if not confirm(self, "ثبت مغایرت",
                       f"نتیجهٔ شمارش {self.fmt.qty(len(counts))} کالا ثبت شود؟ "
                       "اختلاف‌ها به‌صورت گردش اصلاح در انبار ثبت می‌شوند."):
            return
        try:
            self.result = self.store.post_reconcile(int(warehouse_id), counts,
                                                    note="شمارش انبار")
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        self.accept()


class ReorderDialog(BaseDialog):
    """حد سفارش کالا و فهرست کالاهایی که باید سفارش داده شوند."""

    def __init__(self, parent, store, fmt, warehouse_id: Optional[int] = None):
        super().__init__(parent, "حد سفارش و کالاهای کم‌موجود", width=880, height=560)
        self.store = store
        self.fmt = fmt
        top = QHBoxLayout()
        top.addWidget(QLabel("انبار:"))
        self.warehouse_combo = QComboBox()
        self.warehouse_combo.addItem("همهٔ انبارها", None)
        for warehouse in store.warehouses():
            self.warehouse_combo.addItem(str(warehouse["name"]), int(warehouse["id"]))
        if warehouse_id:
            index = self.warehouse_combo.findData(int(warehouse_id))
            if index >= 0:
                self.warehouse_combo.setCurrentIndex(index)
        self.warehouse_combo.currentIndexChanged.connect(self.refresh)
        top.addWidget(fit_field(self.warehouse_combo, "combo"))
        set_level = QPushButton("✏️ تعیین حد سفارش")
        set_level.clicked.connect(self._set_level)
        top.addWidget(set_level)
        top.addStretch(1)
        self.body.addLayout(top)
        self.tree = table(["کالا", "موجودی", "حد سفارش", "وضعیت"])
        self.body.addWidget(self.tree, 1)
        self.summary = muted("")
        self.body.addWidget(self.summary)
        self.add_buttons("بستن", self.accept)
        self.refresh()

    def refresh(self) -> None:
        warehouse_id = self.warehouse_combo.currentData()
        try:
            rows = self.store.warehouse_stock_rows(
                warehouse_id=int(warehouse_id) if warehouse_id else None)
        except Exception:
            rows = []
        table_rows, ids = [], []
        need = 0
        for row in rows:
            qty = int(row.get("qty") or 0)
            level = int(row.get("reorder_level") or 0)
            if level and qty <= level:
                need += 1
                status = "⚠️ سفارش بده"
            elif level:
                status = "سالم"
            else:
                status = "حد سفارش ندارد"
            ids.append(int(row["product_id"]))
            table_rows.append([str(row.get("name") or ""), self.fmt.qty(qty),
                               self.fmt.qty(level) if level else "—", status])
        fill_table(self.tree, table_rows, ids)
        self.summary.setText(f"کالاهای نیازمند سفارش: {self.fmt.qty(need)}")

    def _set_level(self) -> None:
        pid = selected_id(self.tree)
        if pid is None:
            warn(self, "انتخاب نشده", "اول یک کالا را از فهرست انتخاب کن.")
            return
        current = self.tree.item(self.tree.currentRow(), 2)
        current_text = current.text() if current is not None else "0"
        try:
            current_value = int(re.sub(r"[^\d]", "", current_text) or 0)
        except ValueError:
            current_value = 0
        from PySide6.QtWidgets import QInputDialog
        level, ok = QInputDialog.getInt(self, "حد سفارش", "از این تعداد به پایین هشدار بده:",
                                        current_value, 0, 1000000, 1)
        if not ok:
            return
        try:
            self.store.set_reorder_level(int(pid), int(level))
        except StoreError as exc:
            error(self, "ذخیره نشد", str(exc))
            return
        self.refresh()


class ProductMovementsDialog(BaseDialog):
    """گردش کامل یک کالا: هر ورود و خروج با تاریخ، قیمت خرید و قیمت فروش.

    کاردکس برای هر سطر فقط یک «قیمت واحد» داشت (در فروش قیمت فروش، در خرید
    قیمت خرید)، پس سود واقعی هر گردش از آن پیدا نبود. این پنجره برای هر سطر
    هم قیمت خرید (بهای تمام‌شده در فروش) و هم قیمت فروش را کنار تاریخ
    می‌آورد و جمع خرید/فروش و سود کل را بالای جدول نشان می‌دهد.
    """

    KINDS = {"buy": "خرید", "sell": "فروش", "adjust": "اصلاح موجودی",
             "transfer_in": "انتقال (ورود)", "transfer_out": "انتقال (خروج)"}

    def __init__(self, parent, store, fmt, product_id: int,
                 warehouse_id: Optional[int] = None):
        self.store = store
        self.fmt = fmt
        self.product_id = int(product_id)
        self.product = store.product(self.product_id) or {}
        super().__init__(parent, f"گردش کالا: {self.product.get('name') or ''}",
                         width=1120, height=640)

        top = QHBoxLayout()
        top.addWidget(QLabel("انبار:"))
        self.warehouse_combo = QComboBox()
        self.warehouse_combo.addItem("همهٔ انبارها", None)
        self.warehouse_names: Dict[int, str] = {}
        for warehouse in store.warehouses():
            wid = int(warehouse["id"])
            self.warehouse_names[wid] = str(warehouse["name"])
            self.warehouse_combo.addItem(self.warehouse_names[wid], wid)
        if warehouse_id:
            index = self.warehouse_combo.findData(int(warehouse_id))
            if index >= 0:
                self.warehouse_combo.setCurrentIndex(index)
        self.warehouse_combo.currentIndexChanged.connect(lambda _i: self.refresh())
        top.addWidget(fit_field(self.warehouse_combo, "combo"))
        top.addStretch(1)
        self.body.addLayout(top)

        self.summary = muted("")
        self.body.addWidget(self.summary)
        self.totals = muted("")
        self.body.addWidget(self.totals)

        self.tree = table(["تاریخ", "نوع گردش", "انبار", "طرف حساب / توضیح",
                           "ورود", "خروج", "قیمت خرید", "قیمت فروش", "سود", "مانده"])
        self.body.addWidget(self.tree, 1)
        self.add_buttons("بستن", self.accept)
        self.refresh()

    def refresh(self) -> None:
        product = self.store.product(self.product_id) or self.product
        warehouse_value = self.warehouse_combo.currentData()
        wid = int(warehouse_value) if warehouse_value else None
        stock = int(product.get("stock") or 0)
        avg_cost = int(product.get("avg_cost") or 0)
        self.summary.setText(
            f"موجودی فعلی: {self.fmt.qty(stock)} {product.get('unit') or ''}"
            f"   •   میانگین قیمت خرید: {self.fmt.money_t(avg_cost)}"
            f"   •   ارزش موجودی: {self.fmt.money_t(stock * avg_cost)}"
            + (f"   •   قیمت فروش: {self.fmt.money_t(product.get('sell_price'))}"
               if product.get("sell_price") else ""))

        totals = self.store.movement_totals(self.product_id, warehouse_id=wid)
        parts: List[str] = []
        if totals["buy_qty"]:
            parts.append(f"خرید: {self.fmt.qty(totals['buy_qty'])} عدد به مبلغ "
                         f"{self.fmt.money_t(totals['buy_value'])}"
                         f" (میانگین {self.fmt.money_t(totals['buy_avg'])})")
            if totals["last_buy"]:
                parts.append(f"آخرین خرید: {self.fmt.money_t(totals['last_buy'])}")
        if totals["sell_qty"]:
            parts.append(f"فروش: {self.fmt.qty(totals['sell_qty'])} عدد به مبلغ "
                         f"{self.fmt.money_t(totals['sell_value'])}")
            parts.append(f"سود فروش: {self.fmt.money_t(totals['profit'])}")
        self.totals.setText("   •   ".join(parts) or "برای این کالا گردشی ثبت نشده است.")

        table_rows = []
        for row in self.store.cardex(self.product_id, warehouse_id=wid):
            qty = int(row.get("qty") or 0)
            kind = str(row.get("kind") or "")
            price = int(row.get("unit_price") or 0)
            cost = int(row.get("unit_cost") or 0)
            if kind == "sell":
                buy_cell = self.fmt.money(cost)
                sell_cell = self.fmt.money(price)
                profit_cell = self.fmt.signed_money((price - cost) * abs(qty))
            else:
                buy_cell = self.fmt.money(cost or price) if (cost or price) else "—"
                sell_cell = "—"
                profit_cell = "—"
            table_rows.append([
                self.fmt.date(row.get("jdate") or ""),
                self.KINDS.get(kind, kind),
                self.warehouse_names.get(int(row.get("warehouse_id") or 0), "—"),
                str(row.get("party") or row.get("note") or "—"),
                self.fmt.qty(qty) if qty > 0 else "—",
                self.fmt.qty(abs(qty)) if qty < 0 else "—",
                buy_cell,
                sell_cell,
                profit_cell,
                self.fmt.qty(row.get("balance") or 0),
            ])
        fill_table(self.tree, table_rows
                   or [["—"] * 3 + ["هنوز گردشی ثبت نشده"] + [""] * 6])


class InvoiceDetailDialog(BaseDialog):
    """جزئیات یک فاکتور: جمع تعداد و ارزش اقلام، با جست‌وجوی کالا در همان فاکتور.

    بالای پنجره جمع کل فاکتور نوشته می‌شود (تعداد اقلام، جمع تعداد، ارزش و
    سود) و پنل سمت چپ با جست‌وجوی بخشی از نام کالا همان جمع‌ها را فقط برای
    اقلام هم‌خوان نشان می‌دهد: «کابل» ← تعداد و ارزش کابل‌های همان فاکتور.
    """

    def __init__(self, parent, store, fmt, invoice_id: int):
        super().__init__(parent, "", width=1120, height=640)
        self.store = store
        self.fmt = fmt
        self.invoice_id = int(invoice_id)
        self.invoice = store.invoice(self.invoice_id) or {}
        self.is_sell = str(self.invoice.get("kind") or "") == "sell"
        self.lines = list(store.invoice_lines(self.invoice_id))
        label = "فروش" if self.is_sell else "خرید"
        number = self.invoice.get("invoice_no") or self.invoice.get("id") or "—"
        self.setWindowTitle(f"جزئیات فاکتور {label} — شمارهٔ {number}")

        head = QLabel(f"فاکتور {label} — شمارهٔ {number}")
        head.setObjectName("cardTitle")
        self.body.addWidget(head)
        self.body.addWidget(muted(
            f"تاریخ: {self.fmt.date(self.invoice.get('jdate') or '')}   •   "
            f"{'خریدار' if self.is_sell else 'تأمین‌کننده'}: "
            f"{self.invoice.get('party') or '—'}   •   "
            f"جمع فاکتور: {self.fmt.money_t(self.invoice.get('total'))}"
            f"   •   پرداختی: {self.fmt.money_t(self.invoice.get('paid'))}"))

        self.total_label = QLabel("")
        self.total_label.setObjectName("cardTitle")
        self.total_label.setWordWrap(True)
        self.body.addWidget(self.total_label)

        row = QHBoxLayout()
        self.tree = table(["#", "کالا", "تعداد", "قیمت واحد", "جمع", "سود"])
        row.addWidget(self.tree, 1)

        # پنل جست‌وجو؛ در چیدمان راست‌به‌چپ، آخرین ویجت هر ردیف سمت چپ می‌نشیند.
        panel, side = card("جست‌وجو در اقلام")
        panel.setMaximumWidth(340)
        panel.setMinimumWidth(280)
        side.addWidget(muted("بخشی از نام کالا را بنویس؛ مثلاً «کابل»"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("نام کالا…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t: self._render())
        side.addWidget(self.search)
        self.filter_label = QLabel("")
        self.filter_label.setObjectName("cardTitle")
        self.filter_label.setWordWrap(True)
        side.addWidget(self.filter_label)
        side.addStretch(1)
        clear = QPushButton("پاک کردن جست‌وجو")
        clear.clicked.connect(lambda: (self.search.clear(), self._render()))
        side.addWidget(clear)
        row.addWidget(panel)
        self.body.addLayout(row, 1)

        close = QPushButton("بستن")
        close.clicked.connect(self.accept)
        self.body.addWidget(close)
        self._render()

    def _render(self) -> None:
        from ..core.ptext import normalize, search_hay

        query = normalize(self.search.text().strip())
        rows = []
        qty_total = 0
        value_total = 0
        profit_total = 0
        matched = 0
        for line in self.lines:
            hay = search_hay(" ".join(str(line.get(key) or "")
                                      for key in ("product_name", "brand", "category")))
            if query and query not in hay:
                continue
            qty = int(line.get("qty") or 0)
            unit = int(line.get("unit_price") or 0)
            total = int(line.get("total") or qty * unit)
            profit = int(line.get("profit") or 0)
            qty_total += qty
            value_total += total
            profit_total += profit
            matched += 1
            rows.append([
                self.fmt.qty(matched),
                str(line.get("product_name") or "—"),
                self.fmt.qty(qty),
                self.fmt.money(unit),
                self.fmt.money(total),
                self.fmt.money(profit) if self.is_sell else "—",
            ])
        fill_table(self.tree, rows)

        all_qty = sum(int(line.get("qty") or 0) for line in self.lines)
        all_value = sum(int(line.get("total") or 0) for line in self.lines)
        all_profit = sum(int(line.get("profit") or 0) for line in self.lines)
        summary = (f"جمع اقلام فاکتور: {self.fmt.qty(len(self.lines))} قلم   •   "
                   f"جمع تعداد: {self.fmt.qty(all_qty)}   •   "
                   f"جمع ارزش: {self.fmt.money_t(all_value)}")
        if self.is_sell:
            summary += f"   •   سود: {self.fmt.money_t(all_profit)}"
        self.total_label.setText(summary)

        if query:
            found = (f"یافت‌شده: {self.fmt.qty(matched)} قلم   •   "
                     f"جمع تعداد: {self.fmt.qty(qty_total)}   •   "
                     f"جمع ارزش: {self.fmt.money_t(value_total)}")
            if self.is_sell:
                found += f"\nسود: {self.fmt.money_t(profit_total)}"
            self.filter_label.setText(found if matched else "کالایی با این نام در فاکتور نیست.")
        else:
            self.filter_label.setText(
                f"تعداد کل اقلام: {self.fmt.qty(len(self.lines))}   •   "
                f"جمع تعداد: {self.fmt.qty(all_qty)}   •   "
                f"جمع ارزش: {self.fmt.money_t(all_value)}")


__all__ = [
    "BaseDialog", "PaymentDialog", "PaymentEditDialog", "CashRowDialog", "OpeningDialog",
    "PartyFormDialog", "StatementDialog", "ChequeDialog", "ReturnDialog",
    "WarehouseFormDialog", "TransferDialog", "AgingDialog", "UomDialog",
    "ReconcileDialog", "ReorderDialog", "ProductMovementsDialog",
    "InvoiceDetailDialog", "UserFormDialog", "CalculatorDialog",
]
