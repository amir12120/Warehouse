# -*- coding: utf-8 -*-
from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from ..core import jalali
from ..core.services import RETURN_KINDS, StoreError
from .widgets import (
    DateEntry, MoneyEntry, QtyEntry, card, confirm, error, fill_table, info,
    primary_btn, selected_id, table, warn,
)


class ReturnsTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        self.lines = []
        layout = QVBoxLayout(self)
        form, fl = card("ثبت سند برگشت")
        row = QHBoxLayout()
        row.addWidget(QLabel("نوع:"))
        self.kind = QComboBox()
        self.kind.addItems(["برگشت از فروش (مشتری کالا را پس می‌آورد)",
                            "برگشت از خرید (کالا به تأمین‌کننده برمی‌گردد)"])
        row.addWidget(self.kind)
        row.addWidget(QLabel("تاریخ:"))
        self.date = DateEntry()
        row.addWidget(self.date)
        row.addWidget(QLabel("طرف حساب:"))
        self.party = QLineEdit()
        row.addWidget(self.party)
        fl.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("تسویهٔ نقدی:"))
        self.refund = MoneyEntry(value=0)
        row2.addWidget(self.refund)
        self.note = QLineEdit()
        self.note.setPlaceholderText("توضیح")
        row2.addWidget(self.note)
        fl.addLayout(row2)
        layout.addWidget(form)

        items, il = card("کالای برگشتی")
        top = QHBoxLayout()
        top.addWidget(QLabel("کالا:"))
        self.product = QLineEdit()
        top.addWidget(self.product)
        top.addWidget(QLabel("تعداد:"))
        self.qty = QtyEntry(value=1)
        top.addWidget(self.qty)
        top.addWidget(QLabel("قیمت واحد:"))
        self.price = MoneyEntry(value=0)
        top.addWidget(self.price)
        add = QPushButton("افزودن به برگشت")
        add.clicked.connect(self.add_line)
        top.addWidget(add)
        il.addLayout(top)
        self.lines_table = table(["کالا", "تعداد", "قیمت واحد", "جمع"])
        il.addWidget(self.lines_table)
        foot = QHBoxLayout()
        self.totals = QLabel("جمع برگشت: 0")
        foot.addWidget(self.totals)
        save = primary_btn("💾 ثبت برگشت")
        save.clicked.connect(self.save)
        foot.addWidget(save)
        il.addLayout(foot)
        layout.addWidget(items)

        docs, dl = card("اسناد برگشت")
        self.tree = table(["شماره", "تاریخ", "نوع", "طرف حساب", "جمع"])
        dl.addWidget(self.tree)
        delete = QPushButton("حذف سند انتخاب‌شده")
        delete.clicked.connect(self.delete)
        dl.addWidget(delete)
        layout.addWidget(docs, 1)
        self.refresh()

    def add_line(self):
        name = self.product.text().strip()
        if not name:
            warn(self, "کالا", "نام کالا را بنویسید.")
            return
        prod = self.store.find_product(name)
        if not prod:
            warn(self, "کالا", "این کالا در انبار پیدا نشد.")
            return
        qty = self.qty.get_value(1)
        price = self.price.get_value(0)
        self.lines.append({
            "product_id": int(prod["id"]), "product_name": prod["name"],
            "qty": qty, "unit_price": price,
        })
        self._render()
        self.product.clear()

    def _render(self):
        rows = [[l["product_name"], self.fmt.qty(l["qty"]),
                 self.fmt.money(l["unit_price"]),
                 self.fmt.money(l["qty"] * l["unit_price"])] for l in self.lines]
        fill_table(self.lines_table, rows)
        total = sum(l["qty"] * l["unit_price"] for l in self.lines)
        self.totals.setText(f"جمع برگشت: {self.fmt.money_t(total)}")

    def save(self):
        if not self.lines:
            warn(self, "خالی", "حداقل یک کالا اضافه کنید.")
            return
        d = self.date.get() or jalali.today()
        kind = "sell_return" if self.kind.currentIndex() == 0 else "buy_return"
        try:
            self.store.add_return(
                kind, self.lines, d[0], d[1], d[2],
                party=self.party.text().strip(),
                note=self.note.text().strip(),
                refund=self.refund.get_value(0))
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        self.lines = []
        self._render()
        self.app.refresh_all()
        info(self, "ثبت شد", "سند برگشت ثبت شد.")

    def delete(self):
        rid = selected_id(self.tree)
        if not rid:
            return
        if not confirm(self, "حذف", "این سند برگشت حذف شود؟"):
            return
        try:
            self.store.delete_return(int(rid))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.app.refresh_all()

    def refresh(self):
        try:
            docs = self.store.list_returns()
        except Exception:
            docs = []
        rows, ids = [], []
        for inv in docs:
            ids.append(inv.get("id"))
            rows.append([
                inv.get("return_no") or "—",
                self.fmt.date(inv.get("jdate")),
                inv.get("kind_label") or RETURN_KINDS.get(inv.get("kind"), inv.get("kind")),
                inv.get("party") or "—",
                self.fmt.money(inv.get("total") or 0),
            ])
        fill_table(self.tree, rows, ids)
        self._render()
