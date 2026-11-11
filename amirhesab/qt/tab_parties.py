# -*- coding: utf-8 -*-
"""صفحهٔ طرف حساب‌ها: مانده‌ها، دریافت/پرداخت، صورت‌حساب و یادآوری بدهی‌ها."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QVBoxLayout, QWidget)

from ..core import printing
from ..core.services import StoreError
from .dialogs import PartyFormDialog, PaymentDialog, StatementDialog
from .widgets import (card, confirm, danger_btn, error, fill_table, info, muted,
                      primary_btn, selected_id, table, warn)

FILTERS = [("همه", None, None),
           ("مشتریان", "customer", None),
           ("تأمین‌کنندگان", "supplier", None),
           ("طلب ما از مشتریان", None, "receivable"),
           ("بدهی ما به تأمین‌کنندگان", None, "payable"),
           ("تسویه‌شده‌ها", None, "settled")]


class PartiesTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        self.rows = []
        layout = QVBoxLayout(self)

        card_top, top = card("مشتریان و تأمین‌کنندگان")
        filters = QHBoxLayout()
        filters.addWidget(muted("نمایش:"))
        self.filter_combo = QComboBox()
        for label, _kind, _only in FILTERS:
            self.filter_combo.addItem(label)
        self.filter_combo.currentIndexChanged.connect(self.refresh)
        filters.addWidget(self.filter_combo)
        filters.addWidget(muted("جست‌وجو:"))
        self.search_entry = QLineEdit()
        self.search_entry.textChanged.connect(self.refresh)
        filters.addWidget(self.search_entry, 1)
        top.addLayout(filters)

        actions = QHBoxLayout()
        for text, handler in (
            ("➕ طرف حساب جدید", self.add_party),
            ("✏️ ویرایش", self.edit_party),
            ("💵 دریافت از مشتری", lambda: self.payment("in")),
            ("💸 پرداخت به تأمین‌کننده", lambda: self.payment("out", "supplier")),
            ("👤 پرداخت به مشتری", lambda: self.payment("out", "customer")),
            ("🧾 صورت‌حساب", self.statement),
            ("🔔 یادآوری بدهی‌ها", self.remind_debts),
            ("🗄 آرشیو / بازگرداندن", self.toggle_archive),
            ("🗑 حذف", self.delete_party),
            ("📄 خروجی CSV", self.export_csv),
            ("🖶 چاپ فهرست", self.print_list),
        ):
            button = QPushButton(text)
            button.clicked.connect(handler)
            actions.addWidget(button)
        actions.addStretch(1)
        top.addLayout(actions)
        layout.addWidget(card_top)

        card_list, body = card("ماندهٔ حساب‌ها")
        self.tree = table(["نام", "نوع", "تلفن", "مانده (مثبت = طلب ما)", "وضعیت",
                           "گروه", "آخرین گردش"])
        self.tree.doubleClicked.connect(self.statement)
        body.addWidget(self.tree)
        self.footer = muted("")
        body.addWidget(self.footer)
        layout.addWidget(card_list, 1)
        self.refresh()

    # ------------------------------------------------------------------ کمکی
    def _current_filter(self):
        index = max(0, self.filter_combo.currentIndex())
        return FILTERS[index]

    def _selected_row(self):
        pid = selected_id(self.tree)
        if pid is None:
            warn(self, "انتخاب نشده", "اول یک طرف حساب را از فهرست انتخاب کنید.")
            return None
        for item in self.rows:
            if int(item.get("party_id") or 0) == int(pid):
                return item
        return None

    def _selected_name(self) -> str:
        item = self._selected_row()
        return str(item.get("name") or "") if item else ""

    # ------------------------------------------------------------------ کارها
    def add_party(self) -> None:
        dialog = PartyFormDialog(self, self.store, self.fmt)
        if dialog.exec():
            self.refresh()
            self.app.refresh_all()
            info(self, "ثبت شد", f"طرف حساب «{(dialog.result or {}).get('name')}» ثبت شد.")

    def edit_party(self) -> None:
        item = self._selected_row()
        if not item:
            return
        party_id = int(item.get("party_id") or 0)
        party = self.store.party(party_id) if party_id else None
        if not party:
            party = {"id": None, "name": item.get("name"), "kind": item.get("kind") or "both",
                     "phone": item.get("phone") or "",
                     "opening_balance": item.get("opening_balance") or 0}
        if PartyFormDialog(self, self.store, self.fmt, party).exec():
            self.refresh()
            self.app.refresh_all()

    def payment(self, direction: str, party_kind=None) -> None:
        name = self._selected_name()
        if not name:
            return
        if party_kind is None and direction == "out":
            party_kind = "supplier"
        dialog = PaymentDialog(self, self.store, self.fmt, direction=direction,
                               party=name, party_kind=party_kind)
        if dialog.exec() and dialog.result:
            self.refresh()
            self.app.refresh_all()
            info(self, "ثبت شد",
                 f"{dialog.result.get('source_label') or ''} "
                 f"{self.fmt.money_t(dialog.result.get('amount'))} برای «{name}» ثبت شد.\n"
                 f"شمارهٔ سند: {dialog.result.get('invoice_no') or '—'}")

    def statement(self) -> None:
        name = self._selected_name()
        if not name:
            return
        StatementDialog(self, self.store, self.fmt, name).exec()
        self.refresh()

    def remind_debts(self) -> None:
        rows = [item for item in self.store.party_balances()
                if int(item.get("balance") or 0) > 0]
        rows.sort(key=lambda item: -int(item.get("balance") or 0))
        dialog = QDialog(self)
        dialog.setWindowTitle("یادآوری بدهی مشتریان")
        dialog.setLayoutDirection(Qt.RightToLeft)
        dialog.resize(760, 520)
        box = QVBoxLayout(dialog)
        box.addWidget(QLabel("مشتریانی که از آن‌ها طلب داریم:"))
        table_widget = table(["نام", "تلفن", "ماندهٔ طلب"])
        fill_table(table_widget, [[str(item.get("name") or ""),
                                   str(item.get("phone") or "—"),
                                   self.fmt.money(int(item.get("balance") or 0))]
                                  for item in rows])
        box.addWidget(table_widget, 1)
        close = primary_btn("بستن")
        close.clicked.connect(dialog.accept)
        box.addWidget(close)
        dialog.exec()

    def toggle_archive(self) -> None:
        item = self._selected_row()
        if not item:
            return
        party_id = int(item.get("party_id") or 0)
        if not party_id:
            warn(self, "قابل تغییر نیست",
                 "این طرف حساب فقط از روی سندهای قدیمی ساخته شده؛ اول آن را ویرایش و ذخیره کنید.")
            return
        party = self.store.party(party_id) or {}
        archived = not bool(party.get("archived"))
        action = "آرشیو" if archived else "بازگرداندن به فهرست"
        if confirm(self, "تأیید", f"«{item.get('name')}» {action} شود؟"):
            self.store.set_party_archived(party_id, archived)
            self.refresh()
            self.app.refresh_all()

    def delete_party(self) -> None:
        item = self._selected_row()
        if not item:
            return
        party_id = int(item.get("party_id") or 0)
        if not party_id:
            warn(self, "قابل حذف نیست", "این طرف حساب سابقه دارد و فقط قابل آرشیو است.")
            return
        if not confirm(self, "حذف طرف حساب",
                       f"«{item.get('name')}» برای همیشه حذف شود؟", danger=True):
            return
        try:
            self.store.delete_party(party_id)
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.refresh()
        self.app.refresh_all()
        info(self, "حذف شد", "طرف حساب حذف شد.")

    def export_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "خروجی حساب طرف حساب‌ها",
                                              "حساب-طرف‌حساب‌ها.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            self.store.export_parties_csv(path, self.rows)
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    def print_list(self) -> None:
        try:
            printing.print_party_list(self.rows, self.fmt)
        except Exception as exc:  # noqa: BLE001
            error(self, "چاپ ممکن نشد", str(exc))

    # ------------------------------------------------------------------ نمایش
    def refresh(self) -> None:
        _label, kind, only = self._current_filter()
        try:
            rows = self.store.party_balances(kind=kind, text=self.search_entry.text().strip(),
                                             only=only)
        except Exception:
            rows = []
        groups = {}
        try:
            groups = {str(p.get("norm")): str(p.get("party_group") or "")
                      for p in self.store.parties(include_archived=True)}
        except Exception:
            groups = {}
        self.rows = rows
        table_rows = []
        for item in rows:
            balance = int(item.get("balance") or 0)
            if balance > 0:
                status = "طلب ما"
            elif balance < 0:
                status = "بدهی ما"
            else:
                status = "تسویه است"
            table_rows.append([str(item.get("name") or ""),
                               str(item.get("kind_label") or ""),
                               str(item.get("phone") or "—"),
                               self.fmt.money(balance), status,
                               groups.get(str(item.get("norm"))) or "—",
                               self.fmt.date(item.get("last_jdate") or "") or "—"])
        fill_table(self.tree, table_rows)
        for index, item in enumerate(rows):
            cell = self.tree.item(index, 0)
            if cell is not None and item.get("party_id"):
                cell.setData(Qt.UserRole, int(item["party_id"]))
        receivable = sum(int(r.get("balance") or 0) for r in rows
                         if int(r.get("balance") or 0) > 0)
        payable = sum(-int(r.get("balance") or 0) for r in rows
                      if int(r.get("balance") or 0) < 0)
        self.footer.setText(
            f"تعداد: {self.fmt.qty(len(rows))}   •   "
            f"جمع طلب ما: {self.fmt.money_t(receivable)}   •   "
            f"جمع بدهی ما: {self.fmt.money_t(payable)}")
