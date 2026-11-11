# -*- coding: utf-8 -*-
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QVBoxLayout, QWidget,
)

from ..core.services import StoreError
from .widgets import (
    QtyEntry, card, confirm, error, fill_table, info, primary_btn, selected_id,
    table, warn,
)


class WarehouseTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        c, cl = card("انبارها")
        bar = QHBoxLayout()
        add = primary_btn("➕ انبار جدید")
        add.clicked.connect(self.edit)
        bar.addWidget(add)
        default = QPushButton("انبار پیش‌فرض")
        default.clicked.connect(self.set_default)
        bar.addWidget(default)
        cl.addLayout(bar)
        self.tree = table(["نام انبار", "توضیح", "موجودی کل", "ارزش", "پیش‌فرض"])
        cl.addWidget(self.tree)
        actions = QHBoxLayout()
        for text, fn in (("ویرایش", self.edit), ("انتقال", self.transfer),
                         ("حذف", self.delete)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            actions.addWidget(b)
        cl.addLayout(actions)
        layout.addWidget(c, 1)
        self.refresh()

    def _current(self):
        wid = selected_id(self.tree)
        return self.store.warehouse(int(wid)) if wid else None

    def refresh(self):
        try:
            rows_src = self.store.warehouse_summary()
        except Exception:
            rows_src = self.store.warehouses()
        default_id = self.store.default_warehouse_id()
        rows, ids = [], []
        for w in rows_src:
            ids.append(w.get("id"))
            rows.append([
                w.get("name", ""),
                w.get("note") or "—",
                self.fmt.qty(w.get("qty") or w.get("stock") or 0),
                self.fmt.money(w.get("value") or w.get("stock_value") or 0),
                "بله" if w.get("id") == default_id else "",
            ])
        fill_table(self.tree, rows, ids)

    def edit(self):
        wh = self._current() if self.sender() and self.sender().text() == "ویرایش" else None
        dlg = QDialog(self)
        dlg.setWindowTitle("انبار")
        dlg.setLayoutDirection(Qt.RightToLeft)
        form = QFormLayout(dlg)
        name = QLineEdit(wh.get("name", "") if wh else "")
        note = QLineEdit(wh.get("note", "") if wh else "")
        form.addRow("نام", name)
        form.addRow("توضیح", note)
        save = primary_btn("ذخیره")
        form.addRow(save)

        def _ok():
            try:
                self.store.save_warehouse(name.text().strip(), note.text().strip(),
                                          wid=int(wh["id"]) if wh else None)
            except StoreError as exc:
                error(self, "ذخیره نشد", str(exc))
                return
            dlg.accept()
            self.app.refresh_all()

        save.clicked.connect(_ok)
        dlg.exec()

    def set_default(self):
        wh = self._current()
        if not wh:
            warn(self, "انتخاب نشده", "یک انبار را انتخاب کنید.")
            return
        try:
            self.store.set_default_warehouse(int(wh["id"]))
        except StoreError as exc:
            error(self, "انجام نشد", str(exc))
            return
        self.app.refresh_all()

    def transfer(self):
        whs = self.store.warehouses()
        if len(whs) < 2:
            warn(self, "انتقال", "حداقل دو انبار لازم است.")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("انتقال بین انبارها")
        dlg.setLayoutDirection(Qt.RightToLeft)
        form = QFormLayout(dlg)
        product = QLineEdit()
        frm = QLineEdit(whs[0]["name"])
        to = QLineEdit(whs[1]["name"])
        qty = QtyEntry(value=1)
        form.addRow("کالا", product)
        form.addRow("از انبار", frm)
        form.addRow("به انبار", to)
        form.addRow("تعداد", qty)
        go = primary_btn("انتقال")
        form.addRow(go)

        def _ok():
            prod = self.store.find_product(product.text().strip())
            if not prod:
                warn(self, "کالا", "کالا پیدا نشد.")
                return
            src = next((w for w in whs if w["name"] == frm.text().strip()), None)
            dst = next((w for w in whs if w["name"] == to.text().strip()), None)
            if not src or not dst:
                warn(self, "انبار", "نام انبار را درست بنویسید.")
                return
            try:
                self.store.transfer_stock(int(prod["id"]), int(src["id"]),
                                          int(dst["id"]), qty.get_value(1))
            except TypeError:
                try:
                    self.store.transfer_stock(int(prod["id"]), int(src["id"]),
                                              to_warehouse_id=int(dst["id"]),
                                              qty=qty.get_value(1))
                except StoreError as exc:
                    error(self, "انتقال نشد", str(exc))
                    return
            except StoreError as extra:
                error(self, "انتقال نشد", str(extra))
                return
            dlg.accept()
            self.app.refresh_all()
            info(self, "انجام شد", "موجودی منتقل شد.")

        go.clicked.connect(_ok)
        dlg.exec()

    def delete(self):
        wh = self._current()
        if not wh:
            return
        if not confirm(self, "حذف", f"انبار «{wh.get('name')}» حذف شود؟"):
            return
        try:
            self.store.delete_warehouse(int(wh["id"]))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.app.refresh_all()
