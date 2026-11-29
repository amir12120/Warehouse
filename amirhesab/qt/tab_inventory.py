# -*- coding: utf-8 -*-
"""انبار: فهرست کالاها، کاردکس، اصلاح موجودی، حد سفارش و واحدهای فرعی."""
from __future__ import annotations

from typing import Any, Dict, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from ..core import printing
from ..core.services import DuplicateProduct, StoreError
from .dialogs import (AgingDialog, ProductMovementsDialog, ReorderDialog, TransferDialog,
                      UomDialog)
from .widgets import (MoneyEntry, card, confirm, danger_btn, error, field_width, fill_table,
                      fit_field, info, muted, primary_btn, table, warn)

SORT_OPTIONS = [("نام کالا", "name"), ("موجودی", "stock"), ("میانگین قیمت خرید", "avg_cost"),
                ("آخرین قیمت خرید", "last_buy"), ("ارزش موجودی", "value")]
UNITS = ["عدد", "بسته", "جفت", "متر", "قطعه", "کارتن"]


class InventoryTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        self._search_timer = None
        self._only_in_stock = False
        self._show_archived = False
        self.rows = []
        layout = QVBoxLayout(self)

        toolbar_card, toolbar = card("فهرست موجودی انبار")
        row1 = QHBoxLayout()
        row1.addWidget(muted("🔍 جست‌وجو:"))
        self.search_entry = QLineEdit()
        self.search_entry.setPlaceholderText("مثال: کلگی  یا  25 وات")
        self.search_entry.textChanged.connect(self._search_changed)
        row1.addWidget(self.search_entry, 1)
        row1.addWidget(muted("مرتب‌سازی:"))
        self.sort_combo = QComboBox()
        self.sort_combo.addItems([name for name, _key in SORT_OPTIONS])
        self.sort_combo.currentIndexChanged.connect(lambda _i: self.refresh())
        row1.addWidget(self.sort_combo)
        self.chk_stock = QCheckBox("فقط موجود")
        self.chk_stock.stateChanged.connect(lambda _s: self._toggle("stock"))
        row1.addWidget(self.chk_stock)
        self.chk_arch = QCheckBox("نمایش آرشیو")
        self.chk_arch.stateChanged.connect(lambda _s: self._toggle("arch"))
        row1.addWidget(self.chk_arch)
        toolbar.addLayout(row1)

        row2 = QHBoxLayout()
        for text, handler in (("➕ کالای جدید", self.new_product),
                              ("✏️ ویرایش", self.edit_product),
                              ("🔢 اصلاح موجودی", self.adjust_stock),
                              ("📄 کاردکس کالا", self.show_kardex),
                              ("📈 گردش کالا", self.show_movements),
                              ("📉 حد سفارش", self.reorder),
                              ("📏 واحدهای فرعی", self.uom),
                              ("🗄 آرشیو/بازگرداندن", self.toggle_archive),
                              ("📉 موجودی راکد", self.aging),
                              ("🔄 انتقال بین انبارها", self.transfer)):
            button = QPushButton(text)
            button.clicked.connect(handler)
            row2.addWidget(button)
        delete = danger_btn("🗑 حذف کالا")
        delete.clicked.connect(self.delete_product)
        row2.addWidget(delete)
        print_btn = QPushButton("🖶 چاپ فهرست")
        print_btn.clicked.connect(self.print_inventory)
        row2.addWidget(print_btn)
        csv_btn = QPushButton("⬇️ خروجی CSV")
        csv_btn.clicked.connect(self.export_csv)
        row2.addWidget(csv_btn)
        row2.addStretch(1)
        toolbar.addLayout(row2)
        layout.addWidget(toolbar_card)

        table_card, body = card("")
        # جمع‌های فهرست بالای جدول می‌نشیند تا با هر جست‌وجو (مثلاً «کابل»)
        # تعداد و ارزش همان کالاهای یافت‌شده در دید کاربر باشد.
        self.summary = QLabel("")
        self.summary.setObjectName("cardTitle")
        self.summary.setWordWrap(True)
        body.addWidget(self.summary)
        self.tree = table(["کالا", "برند / شرکت", "دسته", "موجودی", "واحد",
                           "میانگین قیمت خرید", "قیمت فروش", "آخرین قیمت خرید",
                           "آخرین قیمت فروش", "ارزش موجودی", "حد سفارش"])
        self.tree.doubleClicked.connect(self.edit_product)
        body.addWidget(self.tree)
        layout.addWidget(table_card, 1)
        self.refresh()

    # ------------------------------------------------------------------ کمکی
    def focus_main(self) -> None:
        """فوکوس کلید‌ها روی فهرست کالاها تا جهت‌نماها بالا/پایین ببرند."""
        self.tree.setFocus(Qt.OtherFocusReason)

    def _toggle(self, which: str) -> None:
        if which == "stock":
            self._only_in_stock = self.chk_stock.isChecked()
        else:
            self._show_archived = self.chk_arch.isChecked()
        self.refresh()

    def _search_changed(self) -> None:
        if self._search_timer:
            self._search_timer.stop()
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(200)
        self._search_timer.timeout.connect(self.refresh)
        self._search_timer.start()

    def _get_selected_pid(self):
        items = self.tree.selectedItems()
        if not items:
            return None
        row = self.tree.row(items[0])
        cell = self.tree.item(row, 0)
        return cell.data(Qt.UserRole) if cell is not None else None

    def _require_product(self) -> Optional[Dict[str, Any]]:
        pid = self._get_selected_pid()
        if pid is None:
            warn(self, "کالا انتخاب نشده", "اول یک کالا را از فهرست انتخاب کن.")
            return None
        product = self.store.product(int(pid))
        if not product:
            warn(self, "کالا پیدا نشد", "این کالا دیگر در انبار نیست.")
        return product

    # ------------------------------------------------------------------ کارها
    def new_product(self) -> None:
        self._product_form(None)

    def edit_product(self) -> None:
        product = self._require_product()
        if product:
            self._product_form(product)

    def _product_form(self, product) -> None:
        is_new = product is None
        dialog = QDialog(self)
        dialog.setWindowTitle("کالای جدید" if is_new else f"ویرایش: {product['name']}")
        dialog.setLayoutDirection(Qt.RightToLeft)
        dialog.setMinimumWidth(field_width("name") + 300)
        form = QFormLayout(dialog)
        name_e = fit_field(QLineEdit("" if is_new else product["name"]), "name")
        form.addRow("نام کالا *", name_e)
        brand_e = fit_field(QLineEdit("" if is_new else (product.get("brand") or "")), "text")
        form.addRow("شرکت / برند", brand_e)
        cat_e = fit_field(QLineEdit("" if is_new else (product.get("category") or "")), "text")
        form.addRow("دسته / نوع", cat_e)
        unit_c = QComboBox()
        unit_c.addItems(UNITS)
        if not is_new:
            unit_c.setCurrentText(product.get("unit") or "عدد")
        form.addRow("واحد شمارش", fit_field(unit_c, "combo"))
        # قیمت‌ها و اعداد دقیقاً به اندازهٔ همان عددها هستند، نه به عرض نام کالا.
        sell_e = MoneyEntry(value=int(product.get("sell_price") or 0) if not is_new else 0,
                            width=14)
        form.addRow("قیمت فروش", sell_e)
        level_e = MoneyEntry(value=int(product.get("reorder_level") or 0) if not is_new else 0,
                             width=10)
        form.addRow("حد سفارش", level_e)
        note_e = fit_field(QLineEdit("" if is_new else (product.get("note") or "")), "note")
        form.addRow("توضیح", note_e)
        stock_e = None
        cost_e = None
        if is_new:
            stock_e = MoneyEntry(value=0, width=10)
            cost_e = MoneyEntry(value=0, width=14)
            form.addRow("تعداد موجود", stock_e)
            form.addRow("قیمت خرید واحد", cost_e)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("ذخیره")
        buttons.button(QDialogButtonBox.Cancel).setText("انصراف")
        form.addRow(buttons)

        def save() -> None:
            name = name_e.text().strip()
            if not name:
                warn(self, "نام کالا خالی است", "نام کالا را بنویس.")
                return
            try:
                pid = self.store.save_product(
                    name, brand=brand_e.text().strip(), category=cat_e.text().strip(),
                    unit=unit_c.currentText(), note=note_e.text().strip(),
                    pid=int(product["id"]) if product else None,
                    sell_price=sell_e.get_value(0))
            except (DuplicateProduct, StoreError) as exc:
                error(self, "ثبت نشد", str(exc))
                return
            try:
                self.store.set_reorder_level(int(pid), level_e.get_value(0))
            except StoreError as exc:
                error(self, "حد سفارش ذخیره نشد", str(exc))
            if is_new and stock_e is not None and stock_e.get_value(0):
                self.store.add_adjustment(int(pid), new_qty=stock_e.get_value(0),
                                          unit_cost=cost_e.get_value(0),
                                          note="موجودی اولیه")
            dialog.accept()
            self.refresh()
            self.app.refresh_all()

        buttons.accepted.connect(save)
        buttons.rejected.connect(dialog.reject)
        dialog.exec()

    def adjust_stock(self) -> None:
        product = self._require_product()
        if not product:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(f"اصلاح موجودی: {product['name']}")
        dialog.setLayoutDirection(Qt.RightToLeft)
        form = QFormLayout(dialog)
        form.addRow(QLabel(f"موجودی فعلی: {self.fmt.qty(product['stock'])} "
                           f"{product.get('unit') or ''}"))
        dialog.setMinimumWidth(field_width("note") + 260)
        qty_e = MoneyEntry(value=int(product["stock"] or 0), width=10)
        form.addRow("موجودی واقعی", qty_e)
        cost_e = MoneyEntry(value=int(product["avg_cost"] or 0), width=14)
        form.addRow("قیمت خرید واحد", cost_e)
        note_e = fit_field(QLineEdit("اصلاح موجودی"), "note")
        form.addRow("توضیح", note_e)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("ثبت اصلاح")
        buttons.button(QDialogButtonBox.Cancel).setText("انصراف")
        form.addRow(buttons)

        def save() -> None:
            try:
                self.store.add_adjustment(int(product["id"]), new_qty=qty_e.get_value(0),
                                          unit_cost=cost_e.get_value(0),
                                          note=note_e.text().strip() or "اصلاح موجودی")
            except StoreError as exc:
                error(self, "اصلاح نشد", str(exc))
                return
            dialog.accept()
            self.refresh()
            self.app.refresh_all()

        buttons.accepted.connect(save)
        buttons.rejected.connect(dialog.reject)
        dialog.exec()

    def show_kardex(self) -> None:
        product = self._require_product()
        if not product:
            return
        product = self.store.product(int(product["id"])) or product
        dialog = QDialog(self)
        dialog.setWindowTitle(f"کاردکس: {product['name']}")
        dialog.setLayoutDirection(Qt.RightToLeft)
        dialog.resize(940, 600)
        box = QVBoxLayout(dialog)
        summary = muted(
            f"موجودی فعلی: {self.fmt.qty(product['stock'])} {product.get('unit') or ''}   •   "
            f"میانگین قیمت خرید: {self.fmt.money_t(product['avg_cost'])}   •   "
            f"ارزش: {self.fmt.money_t(int(product['stock']) * int(product['avg_cost']))}"
            + (f"   •   قیمت فروش: {self.fmt.money_t(product.get('sell_price'))}"
               if product.get("sell_price") else ""))
        box.addWidget(summary)
        picker_row = QHBoxLayout()
        picker_row.addWidget(muted("انبار:"))
        warehouse_combo = QComboBox()
        warehouse_combo.addItem("همهٔ انبارها", None)
        for warehouse in self.store.warehouses():
            warehouse_combo.addItem(str(warehouse["name"]), int(warehouse["id"]))
        picker_row.addWidget(warehouse_combo)
        picker_row.addStretch(1)
        box.addLayout(picker_row)
        tree = table(["تاریخ", "نوع", "طرف حساب / توضیح", "تعداد", "قیمت واحد", "مانده"])
        box.addWidget(tree, 1)
        kinds = {"buy": "خرید", "sell": "فروش", "adjust": "اصلاح",
                 "transfer_in": "انتقال به این انبار", "transfer_out": "انتقال از این انبار"}

        def render() -> None:
            warehouse_id = warehouse_combo.currentData()
            rows = self.store.cardex(int(product["id"]),
                                     warehouse_id=int(warehouse_id) if warehouse_id else None)
            fill_table(tree, [[
                self.fmt.date(row.get("jdate") or ""),
                kinds.get(str(row.get("kind")), str(row.get("kind") or "")),
                str(row.get("party") or row.get("note") or "—"),
                self.fmt.qty(row.get("qty") or 0),
                self.fmt.money(row.get("unit_price") or 0),
                self.fmt.qty(row.get("balance") or 0),
            ] for row in rows] or [["—", "—", "هنوز گردشی ثبت نشده", "", "", ""]])

        warehouse_combo.currentIndexChanged.connect(lambda _i: render())
        render()
        actions = QHBoxLayout()
        sell = primary_btn("🧾 ثبت فروش این کالا")
        sell.clicked.connect(lambda: (dialog.accept(), self.app.sell_product(product)))
        actions.addWidget(sell)
        actions.addStretch(1)
        close = QPushButton("بستن")
        close.clicked.connect(dialog.accept)
        actions.addWidget(close)
        box.addLayout(actions)
        dialog.exec()

    def show_movements(self) -> None:
        """گردش کالای انتخاب‌شده: هر ورود/خروج با تاریخ، قیمت خرید و قیمت فروش."""
        product = self._require_product()
        if not product:
            return
        ProductMovementsDialog(self, self.store, self.fmt, int(product["id"])).exec()

    def reorder(self) -> None:
        product = self._get_selected_pid()
        ReorderDialog(self, self.store, self.fmt,
                      warehouse_id=None).exec()
        if product:
            self.refresh()

    def uom(self) -> None:
        product = self._require_product()
        if not product:
            return
        if UomDialog(self, self.store, self.fmt, product_id=int(product["id"])).exec():
            self.refresh()
            self.app.refresh_all()

    def aging(self) -> None:
        AgingDialog(self, self.store, self.fmt).exec()

    def transfer(self) -> None:
        product = self._get_selected_pid()
        TransferDialog(self, self.store, self.fmt, product_id=product).exec()
        self.refresh()
        self.app.refresh_all()

    def toggle_archive(self) -> None:
        product = self._require_product()
        if not product:
            return
        archived = not bool(product["archived"])
        action = "آرشیو" if archived else "بازگرداندن به فهرست"
        if confirm(self, "تأیید", f"کالای «{product['name']}» {action} شود؟"):
            self.store.set_archived(int(product["id"]), archived)
            self.refresh()
            self.app.refresh_all()

    def delete_product(self) -> None:
        product = self._require_product()
        if not product:
            return
        history = self.store.product_history_count(int(product["id"]))
        if history:
            warn(self, "این کالا حذف نمی‌شود",
                 f"کالای «{product['name']}» در {self.fmt.qty(history)} گردش آمده است.")
            return
        if not confirm(self, "حذف کالا",
                       f"کالای «{product['name']}» برای همیشه حذف شود؟", danger=True):
            return
        try:
            self.store.delete_product(int(product["id"]))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.refresh()
        self.app.refresh_all()
        info(self, "حذف شد", f"کالای «{product['name']}» از انبار حذف شد.")

    def export_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "ذخیرهٔ خروجی", "فهرست-انبار.csv",
                                              "CSV (*.csv)")
        if not path:
            return
        try:
            self.store.export_inventory_csv(path)
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    def print_inventory(self) -> None:
        try:
            printing.print_inventory(self.rows, self.fmt, store=self.store)
        except Exception as exc:  # noqa: BLE001
            error(self, "چاپ ممکن نشد", str(exc))

    # ------------------------------------------------------------------ نمایش
    def refresh(self) -> None:
        self.store.products(refresh=True)
        sort_key = SORT_OPTIONS[max(0, self.sort_combo.currentIndex())][1]
        rows_data = self.store.inventory_rows(
            query=self.search_entry.text().strip(), sort=sort_key,
            include_archived=self._show_archived, only_in_stock=self._only_in_stock)
        self.rows = [dict(item, name=item.get("name") or "") for item in rows_data]
        rows = []
        total_value = 0
        total_qty = 0
        for product in rows_data:
            stock = int(product["stock"])
            value = int(product["value"])
            total_value += value
            total_qty += stock
            rows.append([product["name"], product.get("brand") or "—",
                         product.get("category") or "—", self.fmt.qty(stock),
                         product.get("unit") or "عدد",
                         self.fmt.money(product["avg_cost"]),
                         self.fmt.money(product.get("sell_price") or 0),
                         self.fmt.money(product["last_buy_price"]),
                         self.fmt.money(product["last_sale_price"]),
                         self.fmt.money(value),
                         self.fmt.qty(product.get("reorder_level") or 0)
                         if product.get("reorder_level") else "—"])
        fill_table(self.tree, rows)
        for index, product in enumerate(rows_data):
            item = self.tree.item(index, 0)
            if item is not None:
                item.setData(Qt.UserRole, int(product["id"]))
        searched = self.search_entry.text().strip()
        self.summary.setText(
            (f"نتیجهٔ جست‌وجوی «{searched}»" if searched else "کل انبار")
            + f"   •   تعداد کالا: {self.fmt.qty(len(rows))}"
            + f"   •   جمع تعداد اقلام: {self.fmt.qty(total_qty)}"
            + f"   •   ارزش کل: {self.fmt.money_t(total_value)}")
