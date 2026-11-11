# -*- coding: utf-8 -*-
from __future__ import annotations
from typing import Optional, Dict, Any
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QComboBox, QCheckBox, QFileDialog, QMessageBox, QTableWidget, QTableWidgetItem)
from PySide6.QtCore import Qt, QTimer
from ..core.services import DuplicateProduct, StoreError
from ..core import printing
from ..ui.theme import COLORS
from .widgets import card, table, fill_table, info, warn, error, confirm, primary_btn

SORT_OPTIONS = [("نام کالا","name"),("موجودی","stock"),("میانگین قیمت خرید","avg_cost"),
    ("آخرین قیمت خرید","last_buy"),("ارزش موجودی","value")]
UNITS = ["عدد","بسته","جفت","متر","قطعه","کارتن"]

class InventoryTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app; self.store = app.store; self.fmt = app.fmt
        self._data_epoch = None
        self._search_timer = None
        self._only_in_stock = False
        self._show_archived = False
        layout = QVBoxLayout(self)
        # toolbar
        c, cl = card("فهرست موجودی انبار")
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("🔍 جست‌وجو:"))
        self.search_entry = QLineEdit(); self.search_entry.textChanged.connect(self._search_changed)
        row1.addWidget(self.search_entry)
        row1.addWidget(QLabel("مرتب‌سازی:"))
        self.sort_combo = QComboBox(); self.sort_combo.addItems([n for n,_ in SORT_OPTIONS])
        self.sort_combo.currentIndexChanged.connect(lambda: self.refresh())
        row1.addWidget(self.sort_combo)
        self.chk_stock = QCheckBox("فقط موجود"); self.chk_stock.stateChanged.connect(lambda: self._toggle('stock'))
        row1.addWidget(self.chk_stock)
        self.chk_arch = QCheckBox("نمایش آرشیو"); self.chk_arch.stateChanged.connect(lambda: self._toggle('arch'))
        row1.addWidget(self.chk_arch)
        cl.addLayout(row1)
        row2 = QHBoxLayout()
        for text, cmd in [("➕ کالای جدید", self.new_product),("✏️ ویرایش", self.edit_product),
                          ("🔢 اصلاح موجودی", self.adjust_stock),("📄 کاردکس کالا", self.show_kardex),
                          ("🗄 آرشیو/بازگرداندن", self.toggle_archive),("🗑 حذف کالا", self.delete_product)]:
            b = QPushButton(text); b.clicked.connect(cmd); row2.addWidget(b)
        csvb = QPushButton("خروجی CSV")
        csvb.clicked.connect(self.export_csv)
        row2.addWidget(csvb)
        cl.addLayout(row2)
        layout.addWidget(c)
        # table
        c2, cl2 = card("")
        self.tree = table(["کالا","برند / شرکت","دسته","موجودی","میانگین قیمت خرید","قیمت فروش",
                           "آخرین قیمت خرید","آخرین قیمت فروش","ارزش موجودی","واحد"])
        cl2.addWidget(self.tree)
        layout.addWidget(c2, 1)
        self.summary = QLabel("")
        layout.addWidget(self.summary)
        self.refresh()

    def _toggle(self, which):
        if which=='stock': self._only_in_stock = self.chk_stock.isChecked()
        else: self._show_archived = self.chk_arch.isChecked()
        self.refresh()

    def _search_changed(self):
        if self._search_timer: self._search_timer.stop()
        self._search_timer = QTimer.singleShot(200, self.refresh)

    def _selected_product(self):
        rows = self.tree.selectedItems()
        if not rows:
            warn(self, "کالا انتخاب نشده", "اول یک کالا را از فهرست انتخاب کنید.")
            return None
        iid = rows[0].text()  # not reliable; store row data
        # We'll track selected product id via a parallel list; simpler: search by first col name? Use tree's user data
        return None

    # We need reliable selection. Store product ids in item data.
    def refresh(self):
        self.store.products(refresh=True)
        sort_key = SORT_OPTIONS[self.sort_combo.currentIndex()][1]
        rows_data = self.store.inventory_rows(
            query=self.search_entry.text().strip(), sort=sort_key,
            include_archived=self._show_archived, only_in_stock=self._only_in_stock)
        low = self.store.low_stock()
        rows = []
        total_value = 0; total_qty = 0
        for product in rows_data:
            stock = int(product["stock"]); value = int(product["value"])
            total_value += value if stock > 0 else 0
            total_qty += stock
            rows.append([product["name"], product["brand"] or "—", product["category"] or "—",
                         self.fmt.qty(stock), self.fmt.money(product["avg_cost"]),
                         self.fmt.money(product.get("sell_price") or 0),
                         self.fmt.money(product["last_buy_price"]),
                         self.fmt.money(product["last_sale_price"]),
                         self.fmt.money(value), product["unit"]])
        fill_table(self.tree, rows)
        # attach product ids
        for i, product in enumerate(rows_data):
            item = self.tree.item(i, 0)
            item.setData(Qt.UserRole, int(product["id"]))
        self.summary.setText(f"تعداد کالا: {self.fmt.qty(len(rows))}   •   مجموع موجودی: {self.fmt.qty(total_qty)}   •   ارزش کل انبار: {self.fmt.money_t(total_value)}")

    def _get_selected_pid(self):
        items = self.tree.selectedItems()
        if not items:
            return None
        row = self.tree.row(items[0])
        cell = self.tree.item(row, 0)
        return cell.data(Qt.UserRole)

    def new_product(self):
        self._product_form(None)

    def edit_product(self):
        pid = self._get_selected_pid()
        if pid is None:
            warn(self, "کالا انتخاب نشده", "اول یک کالا را از فهرست انتخاب کنید.")
            return
        product = self.store.product(int(pid))
        self._product_form(product)

    def _product_form(self, product):
        from PySide6.QtWidgets import QDialog, QFormLayout, QLineEdit, QComboBox
        is_new = product is None
        dlg = QDialog(self); dlg.setWindowTitle("کالای جدید" if is_new else f"ویرایش: {product['name']}")
        dlg.setLayoutDirection(Qt.RightToLeft); dlg.resize(520, 400)
        form = QFormLayout(dlg)
        name_e = QLineEdit("" if is_new else product["name"]); form.addRow("نام کالا *", name_e)
        brand_e = QLineEdit("" if is_new else product["brand"]); form.addRow("شرکت / برند", brand_e)
        cat_e = QLineEdit("" if is_new else product["category"]); form.addRow("دسته / نوع", cat_e)
        unit_c = QComboBox(); unit_c.addItems(UNITS)
        if not is_new: unit_c.setCurrentText(product["unit"])
        form.addRow("واحد شمارش", unit_c)
        sell_e = QLineEdit(str(product.get("sell_price") or 0) if not is_new else "0"); form.addRow("قیمت فروش", sell_e)
        note_e = QLineEdit("" if is_new else product["note"]); form.addRow("توضیح", note_e)
        stock_e = None; cost_e = None
        if is_new:
            stock_e = QLineEdit("0"); form.addRow("تعداد موجود", stock_e)
            cost_e = QLineEdit("0"); form.addRow("قیمت خرید واحد", cost_e)
        from PySide6.QtWidgets import QDialogButtonBox
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        form.addRow(btns)
        def save():
            name = name_e.text().strip()
            if not name:
                warn(self, "نام کالا خالی است", "نام کالا را بنویسید."); return
            try:
                pid = self.store.save_product(name, brand=brand_e.text().strip(),
                    category=cat_e.text().strip(), unit=unit_c.currentText(),
                    note=note_e.text().strip(),
                    pid=int(product["id"]) if product else None,
                    sell_price=int(sell_e.text() or 0))
            except (DuplicateProduct, StoreError) as exc:
                error(self, "ثبت نشد", str(exc)); return
            if is_new and stock_e is not None:
                qty = int(stock_e.text() or 0)
                if qty:
                    self.store.add_adjustment(pid, new_qty=qty, unit_cost=int(cost_e.text() or 0), note="موجودی اولیه")
            dlg.accept()
            self.app.refresh_all()
        btns.accepted.connect(save); btns.rejected.connect(dlg.reject)
        dlg.exec()

    def adjust_stock(self):
        pid = self._get_selected_pid()
        if pid is None:
            warn(self, "کالا انتخاب نشده", "اول یک کالا را از فهرست انتخاب کنید."); return
        product = self.store.product(int(pid))
        from PySide6.QtWidgets import QDialog, QFormLayout, QLineEdit
        dlg = QDialog(self); dlg.setWindowTitle(f"اصلاح موجودی: {product['name']}")
        dlg.setLayoutDirection(Qt.RightToLeft)
        form = QFormLayout(dlg)
        form.addRow(QLabel(f"موجودی فعلی: {self.fmt.qty(product['stock'])} {product['unit']}"))
        qty_e = QLineEdit(str(product["stock"])); form.addRow("موجودی واقعی", qty_e)
        cost_e = QLineEdit(str(product["avg_cost"])); form.addRow("قیمت خرید واحد", cost_e)
        note_e = QLineEdit("اصلاح موجودی"); form.addRow("توضیح", note_e)
        from PySide6.QtWidgets import QDialogButtonBox
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); form.addRow(btns)
        def save():
            try:
                self.store.add_adjustment(int(product["id"]), new_qty=int(qty_e.text() or 0),
                                          unit_cost=int(cost_e.text() or 0), note=note_e.text().strip() or "اصلاح موجودی")
            except StoreError as exc:
                error(self, "اصلاح نشد", str(exc)); return
            dlg.accept(); self.app.refresh_all()
        btns.accepted.connect(save); btns.rejected.connect(dlg.reject)
        dlg.exec()

    def show_kardex(self):
        pid = self._get_selected_pid()
        if pid is None:
            warn(self, "کالا انتخاب نشده", "اول یک کالا را از فهرست انتخاب کنید."); return
        product = self.store.product(int(pid))
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QTableWidget, QTableWidgetItem, QPushButton
        dlg = QDialog(self); dlg.setWindowTitle(f"کاردکس: {product['name']}")
        dlg.setLayoutDirection(Qt.RightToLeft); dlg.resize(900, 560)
        layout = QVBoxLayout(dlg)
        layout.addWidget(QLabel(f"موجودی فعلی: {self.fmt.qty(product['stock'])} {product['unit']}   •   میانگین قیمت خرید: {self.fmt.money_t(product['avg_cost'])}"))
        t = QTableWidget(); t.setColumnCount(6); t.setHorizontalHeaderLabels(["تاریخ","نوع","طرف حساب / توضیح","تعداد","قیمت واحد","مانده"])
        kinds = {"buy":"خرید","sell":"فروش","adjust":"اصلاح"}
        history = self.store.product_history(int(product["id"]))
        if not history:
            t.setRowCount(1); t.setItem(0,2,QTableWidgetItem("هنوز گردشی ثبت نشده"))
        else:
            t.setRowCount(len(history))
            for i,row in enumerate(reversed(history)):
                t.setItem(i,0,QTableWidgetItem(self.fmt.date(row["jdate"])))
                t.setItem(i,1,QTableWidgetItem(kinds.get(row["kind"],row["kind"])))
                t.setItem(i,2,QTableWidgetItem(row["party"] or row["note"] or "—"))
                t.setItem(i,3,QTableWidgetItem(self.fmt.qty(row["qty"])))
                t.setItem(i,4,QTableWidgetItem(self.fmt.money(row["unit_price"])))
                t.setItem(i,5,QTableWidgetItem(self.fmt.qty(row["balance"])))
        layout.addWidget(t)
        b = QPushButton("بستن"); b.clicked.connect(dlg.accept); layout.addWidget(b)
        dlg.exec()

    def toggle_archive(self):
        pid = self._get_selected_pid()
        if pid is None: return
        product = self.store.product(int(pid))
        archived = not bool(product["archived"])
        action = "آرشیو" if archived else "بازگرداندن به فهرست"
        if confirm(self, "تأیید", f"کالای «{product['name']}» {action} شود؟"):
            self.store.set_archived(int(product["id"]), archived)
            self.app.refresh_all()

    def delete_product(self):
        pid = self._get_selected_pid()
        if pid is None: return
        product = self.store.product(int(pid))
        history = self.store.product_history_count(int(product["id"]))
        if history:
            warn(self, "این کالا حذف نمی‌شود", f"کالای «{product['name']}» در {self.fmt.qty(history)} گردش آمده است.")
            return
        if not confirm(self, "حذف کالا", f"کالای «{product['name']}» برای همیشه حذف شود؟", danger=True):
            return
        try:
            self.store.delete_product(int(product["id"]))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc)); return
        self.app.refresh_all()
        info(self, "حذف شد", f"کالای «{product['name']}» از انبار حذف شد.")

    def export_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "ذخیرهٔ خروجی", "فهرست-انبار.csv", "CSV (*.csv)")
        if not path: return
        try:
            self.store.export_inventory_csv(path)
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc)); return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    def print_inventory(self):
        try:
            sort_key = SORT_OPTIONS[self.sort_combo.currentIndex()][1]
            rows_data = self.store.inventory_rows(query=self.search_entry.text().strip(), sort=sort_key,
                                                 include_archived=self._show_archived, only_in_stock=self._only_in_stock)
            products = [{"name":p["name"],"brand":p["brand"],"stock":p["stock"],"avg_cost":p["avg_cost"]} for p in rows_data]
            printing.print_inventory(products, self.fmt, paper="A4")
        except Exception as exc:
            error(self, "چاپ ممکن نشد", str(exc))
