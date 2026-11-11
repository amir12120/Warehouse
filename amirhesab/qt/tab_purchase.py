# -*- coding: utf-8 -*-
from __future__ import annotations
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTableWidget, QTableWidgetItem, QMessageBox)
from PySide6.QtCore import Qt, QTimer
from ..core import jalali
from ..core.services import StoreError
from .widgets import (card, table, fill_table, info, warn, error, confirm, primary_btn,
                      MoneyEntry, QtyEntry, DateEntry)

class PurchaseTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app; self.store = app.store; self.fmt = app.fmt
        self._data_epoch = None
        self.lines = []
        self.editing_id = None
        layout = QVBoxLayout(self)
        c, cl = card("فاکتور خرید")
        row = QHBoxLayout()
        row.addWidget(QLabel("تاریخ:"))
        self.date_entry = DateEntry(); row.addWidget(self.date_entry)
        row.addWidget(QLabel("تأمین‌کننده:"))
        self.party_entry = QLineEdit(); row.addWidget(self.party_entry)
        cl.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("کالا:"))
        self.product_entry = QLineEdit(); row2.addWidget(self.product_entry)
        row2.addWidget(QLabel("تعداد:"))
        self.qty = QtyEntry(value=1); row2.addWidget(self.qty)
        row2.addWidget(QLabel("قیمت:"))
        self.price = MoneyEntry(value=0); row2.addWidget(self.price)
        addbtn = QPushButton("افزودن"); addbtn.clicked.connect(self.add_line); row2.addWidget(addbtn)
        cl.addLayout(row2)
        self.lines_table = table(["کالا","تعداد","قیمت واحد","جمع"])
        cl.addWidget(self.lines_table)
        row3 = QHBoxLayout()
        row3.addWidget(QLabel("پرداختی:"))
        self.paid = MoneyEntry(value=0); row3.addWidget(self.paid)
        savebtn = primary_btn("💾 ذخیرهٔ فاکتور"); savebtn.clicked.connect(self.save); row3.addWidget(savebtn)
        cl.addLayout(row3)
        layout.addWidget(c, 1)
        self.date_entry.set_today()

    def preset_product(self, product):
        if product:
            self.product_entry.setText(product.get("name",""))
            self.price.setText(str(product.get("avg_cost") or 0))

    def add_line(self):
        name = self.product_entry.text().strip()
        if not name: 
            warn(self,"کالا انتخاب نشده","نام کالا را بنویس."); return
        prod = self.store.find_product(name)
        qty = self.qty.get_value(1)
        price = self.price.get_value(0)
        line = {"product_id": int(prod["id"]) if prod else None, "product": name,
                "product_name": name, "name": name, "qty": qty, "unit_price": price}
        if not prod:
            # create via store? find_product may be None; store.add_purchase creates unknown products? Actually find_product required. We'll allow None and let store handle? store.add_purchase requires product_id or name.
            line["product_id"] = None
            line["name"] = name
        self.lines.append(line)
        self._render_lines()
        self.product_entry.clear()

    def _render_lines(self):
        rows = [[l["product_name"], self.fmt.qty(l["qty"]), self.fmt.money(l["unit_price"]),
                 self.fmt.money(l["qty"]*l["unit_price"])] for l in self.lines]
        fill_table(self.lines_table, rows)

    def cancel_invoice_edit(self):
        self.editing_id = None; self.lines=[]; self._render_lines()

    def load_invoice(self, invoice_id):
        inv = self.store.invoice(invoice_id)
        if not inv: return
        self.editing_id = invoice_id
        self.lines = []
        for ln in self.store.invoice_lines(invoice_id):
            self.lines.append({"product_id": ln["product_id"], "product_name": ln["product_name"],
                               "qty": ln["qty"], "unit_price": ln["unit_price"]})
        self._render_lines()
        self.party_entry.setText(inv.get("party") or "")
        j = inv["jdate"]; parts = str(j).split("/")
        if len(parts)==3:
            self.date_entry.set(int(parts[0]), int(parts[1]), int(parts[2]))
        self.paid.set_value(inv.get("paid") or 0)

    def save(self):
        if not self.lines:
            warn(self,"فاکتور خالی","حداقل یک سطر اضافه کن."); return
        d = self.date_entry.get()
        jy, jm, jd = d if d else jalali.today()
        party=self.party_entry.text().strip()
        paid=self.paid.get_value(0)
        try:
            if self.editing_id:
                self.store.update_invoice(self.editing_id, self.lines, jy, jm, jd, party=party,
                                          paid=paid)
            else:
                self.store.add_purchase(self.lines, jy, jm, jd, party=party, paid=paid)
        except Exception as exc:
            error(self,"ثبت نشد",str(exc)); return
        self.lines=[]; self.editing_id=None; self._render_lines(); self.paid.set_value(0)
        self.app.refresh_all()
        info(self,"ثبت شد","فاکتور خرید ثبت شد.")

    def refresh(self):
        pass
