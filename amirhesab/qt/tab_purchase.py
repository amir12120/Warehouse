# -*- coding: utf-8 -*-
"""فاکتور خرید: ثبت کالا (حتی کالای تازه)، انبار مقصد، پرداختی و مانده."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QVBoxLayout, QWidget)

from ..core import jalali
from ..core.services import StoreError
from .widgets import (DateEntry, MoneyEntry, PartyPicker, ProductPicker, QtyEntry,
                      card, error, field_label, fill_table, fit_field, info, muted,
                      primary_btn, table, warn)


class PurchaseTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        self.lines = []
        self.editing_id = None
        layout = QVBoxLayout(self)

        head, hl = card("فاکتور خرید")
        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(field_label("تاریخ:"))
        self.date_entry = DateEntry()
        top.addWidget(self.date_entry)
        top.addWidget(field_label("تأمین‌کننده:"))
        self.party_entry = PartyPicker(self, store=self.store, kind="supplier")
        top.addWidget(self.party_entry)
        top.addWidget(field_label("انبار مقصد:"))
        self.warehouse_combo = QComboBox()
        top.addWidget(fit_field(self.warehouse_combo, "combo"))
        self.number_label = muted("")
        top.addWidget(self.number_label, 1)
        clear = QPushButton("🧹 فاکتور تازه")
        clear.clicked.connect(self.clear_all)
        top.addWidget(clear)
        hl.addLayout(top)

        editor = QHBoxLayout()
        editor.setSpacing(10)
        editor.addWidget(field_label("کالا:"))
        self.product_entry = ProductPicker(self, store=self.store)
        self.product_entry.currentIndexChanged.connect(self._product_picked)
        self.product_entry.editTextChanged.connect(self._show_product_info)
        editor.addWidget(self.product_entry, 2)
        editor.addWidget(field_label("تعداد:"))
        self.qty = QtyEntry(value=1, width=8)
        editor.addWidget(self.qty)
        editor.addWidget(field_label("قیمت خرید:"))
        self.price = MoneyEntry(value=0, width=14)
        editor.addWidget(self.price)
        add = primary_btn("افزودن به فاکتور")
        add.clicked.connect(self.add_line)
        editor.addWidget(add)
        hl.addLayout(editor)

        new_row = QHBoxLayout()
        new_row.setSpacing(10)
        new_row.addWidget(field_label("برای کالای تازه — شرکت/برند:"))
        self.brand_entry = QLineEdit()
        new_row.addWidget(fit_field(self.brand_entry, "text"))
        new_row.addWidget(field_label("دسته/نوع:"))
        self.category_entry = QLineEdit()
        new_row.addWidget(fit_field(self.category_entry, "text"))
        new_row.addWidget(field_label("قیمت فروش پیشنهادی:"))
        self.sell_price = MoneyEntry(value=0, width=12)
        new_row.addWidget(self.sell_price)
        hl.addLayout(new_row)
        self.hint_label = muted("برای کالایی که قبلاً خریده باشی، آخرین قیمت خرید و "
                                "موجودی قبل از این خرید اینجا نشان داده می‌شود.")
        hl.addWidget(self.hint_label)
        layout.addWidget(head)

        lines_card, lines_body = card("سطرهای فاکتور")
        self.lines_table = table(["کالا", "تعداد", "قیمت خرید", "جمع"])
        lines_body.addWidget(self.lines_table)
        line_actions = QHBoxLayout()
        edit_line = QPushButton("✏️ ویرایش سطر")
        edit_line.clicked.connect(self.edit_line)
        line_actions.addWidget(edit_line)
        remove = QPushButton("🗑 حذف سطر")
        remove.clicked.connect(self.remove_line)
        line_actions.addWidget(remove)
        self.total_label = QLabel("جمع فاکتور: 0")
        self.total_label.setObjectName("cardTitle")
        line_actions.addWidget(self.total_label, 1)
        lines_body.addLayout(line_actions)
        layout.addWidget(lines_card, 2)

        foot_card, fl = card("تسویه")
        foot = QHBoxLayout()
        foot.setSpacing(10)
        foot.addWidget(field_label("پرداختی:"))
        self.paid = MoneyEntry(value=0, width=14)
        self.paid.textChanged.connect(self._render_lines)
        foot.addWidget(self.paid)
        all_cash = QPushButton("تمام نقدی")
        all_cash.clicked.connect(self._pay_full)
        foot.addWidget(all_cash)
        credit = QPushButton("نسیه")
        credit.clicked.connect(lambda: (self.paid.set_value(0), self._render_lines()))
        foot.addWidget(credit)
        self.remaining_label = muted("")
        foot.addWidget(self.remaining_label, 1)
        save = primary_btn("💾 ثبت فاکتور خرید")
        save.clicked.connect(self.save)
        foot.addWidget(save)
        fl.addLayout(foot)
        layout.addWidget(foot_card)
        self.date_entry.set_today()
        self._load_warehouses()
        self._update_number()

    # ------------------------------------------------------------------ کمکی
    def _total(self) -> int:
        return sum(int(line["qty"]) * int(line["unit_price"]) for line in self.lines)

    def _load_warehouses(self) -> None:
        self.warehouse_combo.clear()
        try:
            default_id = self.store.default_warehouse_id()
        except Exception:
            default_id = None
        try:
            warehouses = self.store.warehouses()
        except Exception:
            warehouses = []
        for index, warehouse in enumerate(warehouses):
            self.warehouse_combo.addItem(str(warehouse["name"]), int(warehouse["id"]))
            if warehouse["id"] == default_id:
                self.warehouse_combo.setCurrentIndex(index)

    def _update_number(self) -> None:
        if self.editing_id:
            invoice = self.store.invoice(int(self.editing_id)) or {}
            self.number_label.setText(
                f"در حال ویرایش فاکتور شمارهٔ {invoice.get('invoice_no') or self.editing_id}")
            return
        try:
            date = self.date_entry.get() or jalali.today()
            number = self.store.peek_invoice_no("buy", int(date[0]))
        except Exception:
            number = "—"
        self.number_label.setText(f"شمارهٔ فاکتور بعدی: {number}")

    def _show_product_info(self, *_args) -> None:
        """آخرین قیمت خرید و موجودی قبل از خرید؛ برای کالای تازه چیزی نشان نمی‌دهد."""
        # با نوشتن هر بخشی از نام هم کار می‌کند (نه فقط نام کامل)
        product, _matches = self.product_entry.resolve()
        if not product:
            self.hint_label.setText("")
            return
        stock = int(product.get("stock") or 0)
        try:
            last_price = self.store.last_purchase_price(int(product["id"]))
        except Exception:  # noqa: BLE001
            last_price = None
        if last_price is None and not stock:
            self.hint_label.setText("")
            return
        bits = []
        if last_price is not None:
            bits.append(f"آخرین قیمت خرید: {self.fmt.money_t(int(last_price))}")
        unit = str(product.get("unit") or "").strip()
        bits.append((f"موجودی قبل از خرید: {self.fmt.qty(stock)} {unit}").strip())
        self.hint_label.setText("   •   ".join(bits))
        if last_price is not None and not self.price.get_value(0):
            self.price.set_value(int(last_price))

    def _product_picked(self, *_args) -> None:
        product = self.product_entry.picked()
        if not product:
            self._show_product_info()
            return
        if not self.price.get_value(0):
            self.price.set_value(int(product.get("last_buy_price") or
                                     product.get("avg_cost") or 0))
        self._show_product_info()

    def _pay_full(self) -> None:
        self.paid.set_value(self._total())
        self._render_lines()

    # ------------------------------------------------------------------ سطرها
    def add_line(self) -> None:
        name = self.product_entry.text()
        if not name:
            warn(self, "کالا انتخاب نشده", "نام کالا را بنویس.")
            return
        qty = self.qty.get_value(0)
        if qty <= 0:
            warn(self, "تعداد نامعتبر", "تعداد باید بزرگ‌تر از صفر باشد.")
            return
        price = self.price.get_value(0)
        # جست‌وجو از هر جای نام: متن بخشی از نام یک کالا باشد، همان کالا به
        # سطر وصل می‌شود (نه اینکه کالای تازه با نام ناقص ساخته شود).
        product, matches = self.product_entry.resolve()
        if not product and matches > 1:
            names = "، ".join(self.product_entry.match_names())
            warn(self, "چند کالا با این نام پیدا شد",
                 f"این نام به {self.fmt.qty(matches)} کالا می‌خورد:\n{names}\n\n"
                 "کالای درست را از فهرست پیشنهادها انتخاب کن، یا نام تازه‌ای بنویس.")
            return
        line = {"product_name": name, "name": name, "qty": qty, "unit_price": price,
                "brand": self.brand_entry.text().strip(),
                "category": self.category_entry.text().strip(),
                "sell_price": self.sell_price.get_value(0)}
        if product:
            line["product_id"] = int(product["id"])
            line["product_name"] = product["name"]
        else:
            line["product_id"] = None
        self.lines.append(line)
        self._render_lines()
        self.product_entry.set_name("")
        self.qty.set_value(1)
        self.price.set_value(0)

    def edit_line(self) -> None:
        index = self.lines_table.currentRow()
        if index < 0 or index >= len(self.lines):
            warn(self, "انتخاب نشده", "اول یک سطر از فاکتور را انتخاب کن.")
            return
        line = self.lines[index]
        dialog = QDialog(self)
        dialog.setWindowTitle(f"ویرایش سطر — {line['product_name']}")
        dialog.setLayoutDirection(Qt.RightToLeft)
        form = QFormLayout(dialog)
        qty = QtyEntry(value=int(line["qty"]), width=8)
        price = MoneyEntry(value=int(line["unit_price"]), width=14)
        form.addRow("تعداد", qty)
        form.addRow("قیمت خرید", price)
        buttons = QHBoxLayout()
        ok = primary_btn("ذخیره")
        cancel = QPushButton("انصراف")
        buttons.addWidget(ok)
        buttons.addWidget(cancel)
        form.addRow(buttons)
        ok.clicked.connect(dialog.accept)
        cancel.clicked.connect(dialog.reject)
        if dialog.exec():
            line["qty"] = qty.get_value(1) or 1
            line["unit_price"] = price.get_value(0)
            self._render_lines()

    def remove_line(self) -> None:
        index = self.lines_table.currentRow()
        if index < 0 or index >= len(self.lines):
            return
        self.lines.pop(index)
        self._render_lines()

    def _render_lines(self) -> None:
        fill_table(self.lines_table, [
            [line["product_name"], self.fmt.qty(line["qty"]),
             self.fmt.money(line["unit_price"]),
             self.fmt.money(int(line["qty"]) * int(line["unit_price"]))]
            for line in self.lines])
        total = self._total()
        paid = self.paid.get_value(0)
        self.total_label.setText(f"جمع فاکتور: {self.fmt.money_t(total)}")
        self.remaining_label.setText(
            f"مانده (بدهی به تأمین‌کننده): {self.fmt.money_t(max(total - paid, 0))}")

    # ------------------------------------------------------------------ ثبت
    def preset_product(self, product) -> None:
        if not product:
            return
        self.product_entry.set_name(product.get("name") or "")
        self.price.set_value(int(product.get("avg_cost") or 0))
        self._product_picked()

    def load_invoice(self, invoice_id: int) -> None:
        invoice = self.store.invoice(int(invoice_id))
        if not invoice or invoice.get("kind") != "buy":
            return
        self.editing_id = int(invoice_id)
        self.lines = []
        for line in self.store.invoice_lines(int(invoice_id)):
            self.lines.append({
                "product_id": int(line["product_id"]),
                "product_name": line["product_name"], "name": line["product_name"],
                "qty": int(line["qty"]), "unit_price": int(line["unit_price"]),
            })
        self.party_entry.set_name(invoice.get("party") or "")
        parts = str(invoice.get("jdate") or "").split("/")
        if len(parts) == 3:
            try:
                self.date_entry.set(int(parts[0]), int(parts[1]), int(parts[2]))
            except ValueError:
                self.date_entry.set_today()
        self.paid.set_value(int(invoice.get("paid") or 0))
        self._render_lines()
        self._update_number()

    def cancel_invoice_edit(self) -> None:
        self.clear_all()

    def clear_all(self) -> None:
        self.editing_id = None
        self.lines = []
        self._render_lines()
        self.party_entry.set_name("")
        self.paid.set_value(0)
        self.brand_entry.clear()
        self.category_entry.clear()
        self.sell_price.set_value(0)
        self.date_entry.set_today()
        self._update_number()
        self._show_product_info()

    def save(self) -> None:
        if not self.lines:
            warn(self, "فاکتور خالی", "حداقل یک سطر به فاکتور اضافه کن.")
            return
        date = self.date_entry.get()
        if not date:
            warn(self, "تاریخ نامعتبر", "تاریخ را به شکل 1405/07/22 وارد کن.")
            return
        party = self.party_entry.text()
        warehouse_id = self.warehouse_combo.currentData()
        options = {"party": party, "paid": self.paid.get_value(0),
                   "warehouse_id": int(warehouse_id) if warehouse_id else None}
        try:
            if self.editing_id:
                self.store.update_invoice(self.editing_id, self.lines, date[0], date[1],
                                          date[2], **options)
            else:
                self.store.add_purchase(self.lines, date[0], date[1], date[2], **options)
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            error(self, "ثبت نشد", str(exc))
            return
        self.editing_id = None
        self.lines = []
        self.paid.set_value(0)
        self._render_lines()
        self._update_number()
        self.product_entry.reload(keep=False)
        self._show_product_info()
        self.app.refresh_all()
        info(self, "ثبت شد", "فاکتور خرید ثبت شد و موجودی انبار به‌روز شد.")

    def refresh(self) -> None:
        self._load_warehouses()
        self.product_entry.reload(keep=True)
        self.party_entry.reload(keep=True)
        self._update_number()
