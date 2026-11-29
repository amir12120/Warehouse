# -*- coding: utf-8 -*-
"""فاکتور فروش: انتخاب کالا، سطرهای فاکتور، تخفیف/ارسال/دریافتی و چاپ."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)

from ..core import jalali
from ..core.services import StoreError
from .widgets import (DateEntry, MoneyEntry, PartyPicker, ProductPicker, QtyEntry,
                      card, confirm, error, field_label, fill_table, info, muted,
                      primary_btn, table, warn)


class SaleTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        self.lines = []
        self.editing_id = None
        layout = QVBoxLayout(self)

        head, hl = card("فاکتور فروش")
        top = QHBoxLayout()
        # فاصلهٔ یکنواخت بین برچسب و کادر همان فیلد (و کادر بعدی)
        top.setSpacing(10)
        top.addWidget(field_label("تاریخ:"))
        self.date_entry = DateEntry()
        top.addWidget(self.date_entry)
        top.addWidget(field_label("مشتری:"))
        self.party_entry = PartyPicker(self, store=self.store, kind="customer")
        # عرض انتخاب‌گر مشتری به اندازهٔ نام مشتری است، نه کل عرض ردیف فاکتور.
        top.addWidget(self.party_entry)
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
        editor.addWidget(field_label("قیمت فروش:"))
        self.price = MoneyEntry(value=0, width=14)
        editor.addWidget(self.price)
        add = primary_btn("افزودن به فاکتور")
        add.clicked.connect(self.add_line)
        editor.addWidget(add)
        hl.addLayout(editor)
        self.hint_label = muted("نام کالا را بنویس؛ فهرست کالاهای مشابه خودکار باز می‌شود.")
        hl.addWidget(self.hint_label)
        self.product_info = QLabel("قیمت خرید و فروش کالا پس از انتخاب کالا همین‌جا نشان داده می‌شود.")
        self.product_info.setObjectName("cardTitle")
        self.product_info.setWordWrap(True)
        hl.addWidget(self.product_info)
        layout.addWidget(head)

        lines_card, lines_body = card("سطرهای فاکتور")
        self.lines_table = table(["کالا", "تعداد", "قیمت خرید", "قیمت فروش", "جمع", "سود"])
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

        foot_card, fl = card()
        # عنوان «تسویه» در این کارت فقط یک برچسب بود و کلیک روی آن کاری نمی‌کرد؛
        # حالا خودش یک دکمهٔ واقعی است: مبلغ فاکتور را در «دریافتی» می‌گذارد تا
        # فاکتور با یک کلیک تسویه (تمام نقدی) شود.
        settle_row = QHBoxLayout()
        self.settle_btn = QPushButton("✅ تسویه")
        self.settle_btn.setObjectName("primary")
        self.settle_btn.setToolTip("مبلغ کل فاکتور را در «دریافتی» می‌گذارد؛ یعنی فاکتور "
                                   "تمام نقدی تسویه می‌شود.")
        self.settle_btn.clicked.connect(self.settle)
        settle_row.addWidget(self.settle_btn)
        settle_row.addWidget(muted("با این دکمه مبلغ فاکتور در «دریافتی» پر و "
                                   "ماندهٔ فاکتور صفر می‌شود."), 1)
        fl.addLayout(settle_row)
        foot = QHBoxLayout()
        foot.setSpacing(10)
        foot.addWidget(field_label("تخفیف:"))
        self.discount = MoneyEntry(value=0, width=12)
        self.discount.textChanged.connect(self._render_lines)
        foot.addWidget(self.discount)
        foot.addWidget(field_label("ارسال:"))
        self.shipping = MoneyEntry(value=0, width=12)
        self.shipping.textChanged.connect(self._render_lines)
        foot.addWidget(self.shipping)
        foot.addWidget(field_label("دریافتی:"))
        self.paid = MoneyEntry(value=0, width=14)
        self.paid.textChanged.connect(self._render_lines)
        foot.addWidget(self.paid)
        self.remaining_label = muted("")
        foot.addWidget(self.remaining_label, 1)
        save = primary_btn("💾 ذخیرهٔ فاکتور")
        save.clicked.connect(self.save)
        foot.addWidget(save)
        fl.addLayout(foot)
        layout.addWidget(foot_card)
        self.date_entry.set_today()
        self._update_number()

    # ------------------------------------------------------------------ کمکی
    def _total(self) -> int:
        subtotal = sum(int(line["qty"]) * int(line["unit_price"]) for line in self.lines)
        return max(subtotal - self.discount.get_value(0) +
                   self.shipping.get_value(0), 0)

    def _update_number(self) -> None:
        if self.editing_id:
            invoice = self.store.invoice(int(self.editing_id)) or {}
            self.number_label.setText(
                f"در حال ویرایش فاکتور شمارهٔ {invoice.get('invoice_no') or self.editing_id}")
            return
        try:
            date = self.date_entry.get() or jalali.today()
            number = self.store.peek_invoice_no("sell", int(date[0]))
        except Exception:
            number = "—"
        self.number_label.setText(f"شمارهٔ فاکتور بعدی: {number}")

    def _show_product_info(self, *_args) -> None:
        """قیمت خرید، قیمت فروش و موجودی کالای انتخاب‌شده را نشان می‌دهد."""
        # با نوشتن هر بخشی از نام هم کار می‌کند (نه فقط نام کامل)
        product, _matches = self.product_entry.resolve()
        if not product:
            self.product_info.setText(
                "قیمت خرید و فروش کالا پس از انتخاب کالا همین‌جا نشان داده می‌شود.")
            return
        buy = int(product.get("avg_cost") or 0)
        sell = int(product.get("sell_price") or 0)
        stock = int(product.get("stock") or 0)
        price = self.price.get_value(0) or sell or buy
        self.product_info.setText(
            f"قیمت خرید (میانگین): {self.fmt.money_t(buy)}   •   "
            f"قیمت فروش: {self.fmt.money_t(sell)}   •   "
            f"موجودی: {self.fmt.qty(stock)} {product.get('unit') or ''}   •   "
            f"سود هر عدد: {self.fmt.money_t(max(price - buy, 0))}")

    def preset_product(self, product) -> None:
        """کالای آماده (مثلاً از کاردکس) را در فرم فروش می‌گذارد."""
        if not product:
            return
        self.product_entry.set_name(product.get("name") or "")
        self.price.set_value(int(product.get("sell_price") or product.get("avg_cost") or 0))
        self._product_picked()

    def _product_picked(self, *_args) -> None:
        product = self.product_entry.picked()
        if not product:
            return
        if not self.price.get_value(0):
            self.price.set_value(int(product.get("sell_price") or product.get("avg_cost") or 0))
        buy = int(product.get("avg_cost") or 0)
        stock = int(product.get("stock") or 0)
        self.hint_label.setText(
            f"موجودی: {self.fmt.qty(stock)} {product.get('unit') or ''}   •   "
            f"میانگین قیمت خرید: {self.fmt.money_t(buy)}   •   "
            f"سود هر عدد: {self.fmt.money_t(max(self.price.get_value(0) - buy, 0))}")
        self._show_product_info()

    # ------------------------------------------------------------------ سطرها
    def add_line(self) -> None:
        name = self.product_entry.text()
        if not name:
            warn(self, "کالا انتخاب نشده", "نام کالا را بنویس و از فهرست انتخاب کن.")
            return
        # جست‌وجو از هر جای نام: اگر متن بخشی از نام یک کالا باشد همان انتخاب
        # می‌شود؛ اگر به چند کالا بخورد، کاربر باید از فهرست یکی را انتخاب کند.
        product, matches = self.product_entry.resolve()
        if not product:
            if matches > 1:
                names = "، ".join(self.product_entry.match_names())
                warn(self, "چند کالا با این نام پیدا شد",
                     f"این نام به {self.fmt.qty(matches)} کالا می‌خورد:\n{names}\n\n"
                     "کالای درست را از فهرست پیشنهادها انتخاب کن.")
            else:
                warn(self, "کالا پیدا نشد",
                     "این کالا در انبار نیست. اول آن را در «خرید (فاکتور)» ثبت کن.")
            return
        qty = self.qty.get_value(0)
        if qty <= 0:
            warn(self, "تعداد نامعتبر", "تعداد باید بزرگ‌تر از صفر باشد.")
            return
        price = self.price.get_value(0)
        self.lines.append({
            "product_id": int(product["id"]), "product_name": product["name"],
            "qty": qty, "unit_price": price,
            "buy_price": int(product.get("avg_cost") or 0),
            "unit": product.get("unit") or "",
        })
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
        form.addRow("قیمت واحد", price)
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
        rows = []
        for line in self.lines:
            qty = int(line["qty"])
            price = int(line["unit_price"])
            buy = int(line.get("buy_price") or 0)
            rows.append([line["product_name"], self.fmt.qty(qty),
                         self.fmt.money(buy), self.fmt.money(price),
                         self.fmt.money(qty * price),
                         self.fmt.money(qty * max(price - buy, 0))])
        fill_table(self.lines_table, rows)
        total = self._total()
        self.total_label.setText(f"جمع فاکتور: {self.fmt.money_t(total)}")
        paid = self.paid.get_value(0)
        self.remaining_label.setText(
            f"ماندهٔ فاکتور: {self.fmt.money_t(max(total - paid, 0))}"
            + ("   (تسویه شد)" if paid and paid >= total else "")
            + (f"   •   پیش‌پرداخت بیشتر از جمع: {self.fmt.money_t(paid - total)}"
               if paid > total else ""))

    # ------------------------------------------------------------------ تسویه
    def settle(self) -> None:
        """تسویهٔ فاکتور: «دریافتی» خودکار برابر جمع فاکتور (پس از تخفیف و ارسال)."""
        total = self._total()
        self.paid.set_value(total)
        self._render_lines()
        if total <= 0:
            self.app.set_status("جمع فاکتور صفر است؛ چیزی برای تسویه نیست.")
            return
        self.app.set_status(
            f"فاکتور تسویه شد؛ دریافتی {self.fmt.money_t(total)} ثبت شد.")

    # ------------------------------------------------------------------ ثبت
    def load_invoice(self, invoice_id: int) -> None:
        invoice = self.store.invoice(int(invoice_id))
        if not invoice or invoice.get("kind") != "sell":
            return
        self.editing_id = int(invoice_id)
        self.lines = []
        for line in self.store.invoice_lines(int(invoice_id)):
            product = self.store.find_product(line["product_name"]) or {}
            self.lines.append({
                "product_id": int(line["product_id"]),
                "product_name": line["product_name"],
                "qty": int(line["qty"]), "unit_price": int(line["unit_price"]),
                "buy_price": int(product.get("avg_cost") or 0),
            })
        self.party_entry.set_name(invoice.get("party") or "")
        parts = str(invoice.get("jdate") or "").split("/")
        if len(parts) == 3:
            try:
                self.date_entry.set(int(parts[0]), int(parts[1]), int(parts[2]))
            except ValueError:
                self.date_entry.set_today()
        self.discount.set_value(int(invoice.get("discount") or 0))
        self.shipping.set_value(int(invoice.get("shipping") or 0))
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
        self.discount.set_value(0)
        self.shipping.set_value(0)
        self.paid.set_value(0)
        self.date_entry.set_today()
        self._update_number()
        self.app.set_status("فاکتور تازه آماده است.")

    def save(self) -> None:
        if not self.lines:
            warn(self, "فاکتور خالی", "حداقل یک سطر به فاکتور اضافه کن.")
            return
        date = self.date_entry.get()
        if not date:
            warn(self, "تاریخ نامعتبر", "تاریخ را به شکل 1405/07/22 وارد کن.")
            return
        party = self.party_entry.text()
        if not party:
            warn(self, "مشتری انتخاب نشده", "نام مشتری را وارد کن.")
            return
        totals = {"party": party, "discount": self.discount.get_value(0),
                  "shipping": self.shipping.get_value(0),
                  "paid": self.paid.get_value(0)}
        try:
            if self.editing_id:
                self.store.update_invoice(self.editing_id, self.lines, date[0], date[1],
                                          date[2], **totals)
            else:
                self.store.add_sale(self.lines, date[0], date[1], date[2], **totals)
        except StoreError as exc:
            error(self, "ثبت نشد", str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            error(self, "ثبت نشد", str(exc))
            return
        self.editing_id = None
        self.lines = []
        self._render_lines()
        self.paid.set_value(0)
        self.discount.set_value(0)
        self.shipping.set_value(0)
        self._update_number()
        self.product_entry.reload(keep=False)
        self.app.refresh_all()
        info(self, "ثبت شد", "فاکتور فروش ثبت شد.")

    def refresh(self) -> None:
        self.product_entry.reload(keep=True)
        self.party_entry.reload(keep=True)
        self._update_number()
        self._show_product_info()
