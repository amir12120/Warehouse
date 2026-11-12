# -*- coding: utf-8 -*-
"""تاریخچهٔ فاکتورها: جست‌وجو در بازه، مشاهده، ویرایش، حذف، چاپ و خروجی."""
from __future__ import annotations

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QHBoxLayout,
                               QInputDialog, QLineEdit, QPushButton, QVBoxLayout,
                               QWidget)

from ..core import printing
from ..core.services import StoreError
from .widgets import (DateEntry, card, confirm, danger_btn, error, fill_table,
                      flow, info, muted, primary_btn, selected_id, table, warn)

KIND_FILTERS = [("همه", None), ("فروش", "sell"), ("خرید", "buy")]


class HistoryTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)

        head, hl = card("تاریخچهٔ فاکتورها")
        bar = QHBoxLayout()
        bar.addWidget(muted("نوع:"))
        self.kind_combo = QComboBox()
        for label, _key in KIND_FILTERS:
            self.kind_combo.addItem(label)
        self.kind_combo.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.kind_combo)
        bar.addWidget(muted("از تاریخ:"))
        self.from_date = DateEntry(allow_empty=True)
        bar.addWidget(self.from_date)
        bar.addWidget(muted("تا تاریخ:"))
        self.to_date = DateEntry(allow_empty=True)
        bar.addWidget(self.to_date)
        bar.addWidget(muted("جست‌وجو:"))
        self.search = QLineEdit()
        self.search.returnPressed.connect(self.refresh)
        bar.addWidget(self.search, 1)
        show = primary_btn("🔍 جست‌وجو")
        show.clicked.connect(self.refresh)
        bar.addWidget(show)
        clear = QPushButton("پاک کردن فیلترها")
        clear.clicked.connect(self.clear_filters)
        bar.addWidget(clear)
        hl.addLayout(bar)

        buttons = []
        for text, handler in (("👁 مشاهدهٔ جزئیات", self.open_invoice),
                              ("✏️ ویرایش فاکتور", self.edit_invoice),
                              ("🖶 چاپ فاکتور", self.print_invoice),
                              ("📄 خروجی PDF", self.export_pdf),
                              ("💬 واتساپ", self.send_whatsapp),
                              ("✉️ پیامک", self.send_sms)):
            button = QPushButton(text)
            button.clicked.connect(handler)
            buttons.append(button)
        delete = danger_btn("🗑 حذف فاکتور")
        delete.clicked.connect(self.delete_invoice)
        buttons.append(delete)
        hl.addWidget(flow(*buttons))
        layout.addWidget(head)

        body_card, body = card("")
        self.tree = table(["شماره", "تاریخ", "نوع", "طرف حساب", "جمع",
                           "پرداختی", "مانده", "سود"])
        self.tree.doubleClicked.connect(self.open_invoice)
        body.addWidget(self.tree)
        self.summary = muted("")
        body.addWidget(self.summary)
        layout.addWidget(body_card, 1)
        self.refresh()

    # ------------------------------------------------------------------ کمکی
    def _kind(self):
        return KIND_FILTERS[max(0, self.kind_combo.currentIndex())][1]

    def _range(self):
        from ..core import jalali
        start = self.from_date.get()
        end = self.to_date.get()
        return (jalali.gregorian_str_of(*start) if start else None,
                jalali.gregorian_str_of(*end) if end else None)

    def _current(self):
        iid = selected_id(self.tree)
        if iid is None:
            warn(self, "انتخاب نشده", "اول یک فاکتور را انتخاب کنید.")
            return None
        return self.store.invoice(int(iid))

    # ------------------------------------------------------------------ کارها
    def open_invoice(self) -> None:
        invoice = self._current()
        if invoice:
            self.app.show_invoice(int(invoice["id"]))

    def edit_invoice(self) -> None:
        invoice = self._current()
        if invoice:
            self.app.edit_invoice(int(invoice["id"]))

    def delete_invoice(self) -> None:
        invoice = self._current()
        if not invoice:
            return
        if not confirm(self, "حذف فاکتور",
                       "این فاکتور حذف شود؟ موجودی انبار و سود همین ماه اصلاح می‌شوند.",
                       danger=True):
            return
        try:
            self.store.delete_invoice(int(invoice["id"]))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.refresh()
        self.app.refresh_all()
        info(self, "حذف شد", "فاکتور حذف و حساب‌ها اصلاح شد.")

    def print_invoice(self) -> None:
        invoice = self._current()
        if not invoice:
            return
        # اندازهٔ کاغذ هنگام چاپ قابل انتخاب است (پیش‌فرض از تنظیمات).
        saved = str(self.store.setting("paper_size", "A4") or "A4").upper()
        options = ["A4", "A5"]
        paper, ok = QInputDialog.getItem(
            self, "اندازهٔ کاغذ", "کاغذ چاپ فاکتور:", options,
            options.index("A5") if saved == "A5" else options.index("A4"), False)
        if not ok:
            return
        try:
            printing.print_invoice(invoice, self.store.invoice_lines(int(invoice["id"])),
                                   self.store, self.fmt, paper=paper)
        except Exception as exc:  # noqa: BLE001
            error(self, "چاپ ممکن نشد", str(exc))

    def export_pdf(self) -> None:
        invoice = self._current()
        if not invoice:
            return
        path, _ = QFileDialog.getSaveFileName(self, "ذخیرهٔ PDF",
                                              f"فاکتور-{invoice.get('invoice_no') or invoice['id']}.pdf",
                                              "PDF (*.pdf)")
        if not path:
            return
        try:
            printing.invoice_pdf(invoice, self.store.invoice_lines(int(invoice["id"])),
                                 self.store, self.fmt, path)
        except Exception as exc:  # noqa: BLE001
            error(self, "PDF ساخته نشد", str(exc))
            return
        info(self, "آماده شد", f"فایل ذخیره شد:\n{path}")

    def _message_text(self, invoice) -> str:
        """متن آمادهٔ فاکتور برای پیامک/واتساپ."""
        try:
            return printing.invoice_message(
                invoice, self.store.invoice_lines(int(invoice["id"])), self.store, self.fmt)
        except Exception:  # noqa: BLE001
            return ""

    def _copy_message(self, text: str) -> None:
        if text:
            QApplication.clipboard().setText(text)

    def _phone_of(self, invoice) -> str:
        try:
            return printing._party_phone(self.store, str(invoice.get("party") or ""))
        except Exception:  # noqa: BLE001
            return ""

    def send_whatsapp(self, invoice=None) -> None:
        if not isinstance(invoice, dict):
            invoice = self._current()
        if not invoice:
            return
        text = self._message_text(invoice)
        try:
            link = printing.whatsapp_link(invoice,
                                          self.store.invoice_lines(int(invoice["id"])),
                                          self.store, self.fmt)
        except Exception as exc:  # noqa: BLE001
            error(self, "لینک ساخته نشد", str(exc))
            return
        if not text:
            error(self, "متن ساخته نشد", "متن فاکتور ساخته نشد؛ دوباره تلاش کن.")
            return
        self._copy_message(text)
        if not link:
            warn(self, "شمارهٔ واتساپ ثبت نشده",
                 f"برای «{invoice.get('party') or 'طرف حساب'}» شمارهٔ موبایل ثبت نشده است.\n\n"
                 "متن فاکتور در حافظه کپی شد؛ می‌توانی در واتساپ روی همان گفتگو "
                 "بچسبانی. برای دفعهٔ بعد، از «طرف حساب‌ها ← ویرایش» شماره را وارد کن.")
            return
        if not QDesktopServices.openUrl(QUrl(link)):
            warn(self, "واتساپ باز نشد",
                 "باز کردن واتساپ ممکن نشد؛ متن فاکتور در حافظه کپی شده است و "
                 "می‌توانی در واتساپ بچسبانی.")

    def send_sms(self, invoice=None) -> None:
        if not isinstance(invoice, dict):
            invoice = self._current()
        if not invoice:
            return
        text = self._message_text(invoice)
        if not text:
            error(self, "متن ساخته نشد", "متن فاکتور ساخته نشد؛ دوباره تلاش کن.")
            return
        # ویندوز معمولاً برنامهٔ پیامک پیش‌فرض ندارد؛ متن را کپی می‌کنیم تا
        # کاربر در گوشی یا پیام‌رسان بچسباند.
        self._copy_message(text)
        try:
            link = printing.sms_link(invoice,
                                     self.store.invoice_lines(int(invoice["id"])),
                                     self.store, self.fmt)
        except Exception:  # noqa: BLE001
            link = ""
        if link:
            QDesktopServices.openUrl(QUrl(link))
        phone = self._phone_of(invoice)
        who = f"شمارهٔ «{invoice.get('party')}»: {phone}" if phone else \
            "برای این طرف حساب شماره‌ای ثبت نشده است."
        info(self, "متن پیامک کپی شد",
             f"{who}\n\nمتن فاکتور در حافظه کپی شد؛ در برنامهٔ پیام‌رسان یا پیامک "
             "گوشی بچسبان و بفرست.")

    def clear_filters(self) -> None:
        self.kind_combo.setCurrentIndex(0)
        self.from_date.clear()
        self.to_date.clear()
        self.search.clear()
        self.refresh()

    # ------------------------------------------------------------------ نمایش
    def refresh(self) -> None:
        start, end = self._range()
        try:
            invoices = self.store.list_invoices(kind=self._kind(), from_iso=start,
                                                to_iso=end, text=self.search.text().strip())
        except Exception:
            invoices = []
        rows, ids = [], []
        total = paid_total = 0
        for invoice in invoices:
            ids.append(invoice.get("id"))
            is_sell = invoice.get("kind") == "sell"
            total_amount = int(invoice.get("total") or 0)
            paid = int(invoice.get("paid") or 0)
            total += total_amount
            paid_total += paid
            rows.append([
                str(invoice.get("invoice_no") or "—"),
                self.fmt.date(invoice.get("jdate") or ""),
                "فروش" if is_sell else "خرید",
                str(invoice.get("party") or "—"),
                self.fmt.money(total_amount),
                self.fmt.money(paid),
                self.fmt.money(max(total_amount - paid, 0)),
                self.fmt.money(invoice.get("profit") or 0) if is_sell else "—",
            ])
        fill_table(self.tree, rows, ids)
        self.summary.setText(
            f"تعداد فاکتور: {self.fmt.qty(len(invoices))}   •   "
            f"جمع: {self.fmt.money_t(total)}   •   "
            f"پرداختی: {self.fmt.money_t(paid_total)}   •   "
            f"مانده: {self.fmt.money_t(max(total - paid_total, 0))}")
