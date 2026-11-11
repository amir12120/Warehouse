# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from typing import Any, Iterable, List, Optional, Sequence, Callable

from PySide6.QtCore import Qt, QTimer, QDate
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QLineEdit,
    QToolButton, QDialog, QGridLayout, QCalendarWidget,
)

from ..core import jalali
from ..core.ptext import format_thousands, parse_int


def card(title: str = "") -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(10)
    if title:
        lab = QLabel(title)
        lab.setObjectName("cardTitle")
        lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(lab)
    return frame, layout


def hbox(*widgets, stretch_at: Optional[int] = None) -> QWidget:
    w = QWidget()
    row = QHBoxLayout(w)
    row.setContentsMargins(0, 0, 0, 0)
    row.setDirection(QHBoxLayout.RightToLeft)
    for i, child in enumerate(widgets):
        row.addWidget(child)
        if stretch_at is not None and i == stretch_at:
            row.setStretch(i, 1)
    row.addStretch(1)
    return w


def table(headers: Sequence[str]) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(list(headers))
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    t.setSelectionBehavior(QTableWidget.SelectRows)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setLayoutDirection(Qt.RightToLeft)
    return t


def fill_table(widget: QTableWidget, rows: Iterable[Sequence[str]],
               ids: Optional[Sequence[Any]] = None) -> None:
    widget.setRowCount(0)
    for i, row in enumerate(rows):
        r = widget.rowCount()
        widget.insertRow(r)
        for c, value in enumerate(row):
            item = QTableWidgetItem(str(value))
            item.setTextAlignment(Qt.AlignCenter)
            if c == 0 and ids is not None and i < len(ids):
                item.setData(Qt.UserRole, ids[i])
            widget.setItem(r, c, item)


def selected_id(widget: QTableWidget):
    row = widget.currentRow()
    if row < 0:
        return None
    item = widget.item(row, 0)
    if item is None:
        return None
    return item.data(Qt.UserRole)


def info(parent, title: str, text: str) -> None:
    QMessageBox.information(parent, title, text)


def warn(parent, title: str, text: str) -> None:
    QMessageBox.warning(parent, title, text)


def error(parent, title: str, text: str) -> None:
    QMessageBox.critical(parent, title, text)


def confirm(parent, title: str, text: str, danger: bool = False) -> bool:
    icon = QMessageBox.Warning if danger else QMessageBox.Question
    box = QMessageBox(icon, title, text, QMessageBox.Yes | QMessageBox.No, parent)
    box.setLayoutDirection(Qt.RightToLeft)
    box.setDefaultButton(QMessageBox.No)
    return box.exec() == QMessageBox.Yes


def primary_btn(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setObjectName("primary")
    return b


def danger_btn(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setObjectName("danger")
    return b


def muted(text: str = "") -> QLabel:
    """برچسب کم‌رنگ برای توضیح‌های کنار فرم."""
    lab = QLabel(text)
    lab.setObjectName("muted")
    lab.setWordWrap(True)
    return lab


def row(*widgets, stretch: int = -1) -> QWidget:
    """یک ردیف افقی راست‌به‌چپ از ویجت‌ها."""
    host = QWidget()
    layout = QHBoxLayout(host)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setDirection(QHBoxLayout.RightToLeft)
    for index, widget in enumerate(widgets):
        layout.addWidget(widget)
        if index == stretch:
            layout.setStretch(index, 1)
    layout.addStretch(1)
    return host


class PartyPicker(QComboBox):
    """انتخاب طرف حساب: تایپ بخشی از نام، با فهرست مشتریان/تأمین‌کنندگان."""

    def __init__(self, parent=None, store=None, kind: Optional[str] = None,
                 on_change=None):
        super().__init__(parent)
        self.store = store
        self.kind = kind
        self.on_change = on_change
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(240)
        self.reload(keep=False)
        self.currentTextChanged.connect(self._changed)
        self.editTextChanged.connect(self._changed)

    def reload(self, keep: bool = True) -> None:
        text = self.currentText() if keep else ""
        names: List[str] = []
        if self.store is not None:
            try:
                names = [str(r["name"]) for r in self.store.party_balances(kind=self.kind)]
            except Exception:
                names = []
        self.blockSignals(True)
        self.clear()
        self.addItems(names)
        self.setCurrentText(text)
        self.blockSignals(False)

    def text(self) -> str:
        return self.currentText().strip()

    def set_name(self, name: str) -> None:
        self.setCurrentText(str(name or ""))

    def _changed(self, *_args) -> None:
        if self.on_change:
            self.on_change(self.text())


class ProductPicker(QComboBox):
    """انتخاب کالا: تایپ بخشی از نام، فهرست کالاهای مشابه باز می‌شود."""

    def __init__(self, parent=None, store=None, on_pick=None):
        super().__init__(parent)
        self.store = store
        self.on_pick = on_pick
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(280)
        self._fill("")
        self.editTextChanged.connect(self._fill)

    def _fill(self, text: str) -> None:
        from ..core.ptext import normalize, search_hay
        self.blockSignals(True)
        current = self.currentText()
        self.clear()
        needle = normalize(str(text or "").strip())
        if self.store is not None:
            try:
                products = [p for p in self.store.products() if not p.get("archived")]
            except Exception:
                products = []
            shown = 0
            for product in products:
                if needle:
                    hay = search_hay(" ".join(str(product.get(key) or "")
                                              for key in ("name", "brand", "category")))
                    if needle not in hay:
                        continue
                self.addItem(str(product["name"]), int(product["id"]))
                shown += 1
                if shown >= 25:
                    break
        self.setEditText(current if (self.hasFocus() or text) else "")
        self.blockSignals(False)

    def reload(self, keep: bool = True) -> None:
        self._fill("")
        if not keep:
            self.setEditText("")

    def text(self) -> str:
        return self.currentText().strip()

    def set_name(self, name: str) -> None:
        self.setEditText(str(name or ""))

    def picked(self):
        """کالای مطابق متن فعلی (یا None اگر کالای تازه است)."""
        name = self.text()
        if not name or self.store is None:
            return None
        try:
            return self.store.find_product(name)
        except Exception:
            return None


class MoneyEntry(QLineEdit):
    """ورودی عدد با جداکنندهٔ هزارگان هنگام تایپ."""

    def __init__(self, parent=None, value: int = 0, width: int = 14):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumWidth(width * 8)
        self._value = int(value or 0)
        self.setText(format_thousands(self._value) if self._value else "")
        self.textEdited.connect(self._on_edit)

    def _on_edit(self, text: str):
        digits = re.sub(r"[^\d]", "", text or "")
        try:
            val = int(digits) if digits else 0
        except ValueError:
            val = 0
        self._value = val
        formatted = format_thousands(val) if val else ""
        if formatted != self.text():
            self.blockSignals(True)
            self.setText(formatted)
            self.blockSignals(False)
            self.setCursorPosition(len(formatted))

    def get_value(self, default: int = 0) -> int:
        digits = re.sub(r"[^\d]", "", self.text() or "")
        try:
            return int(digits) if digits else default
        except ValueError:
            return default

    def set_value(self, value: int):
        self._value = int(value or 0)
        self.setText(format_thousands(self._value) if self._value else "")


class QtyEntry(MoneyEntry):
    """ورودی تعداد (عدد صحیح)."""

    pass


class DateEntry(QWidget):
    """ورودی تاریخ شمسی با تقویم بازشو."""

    def __init__(self, parent=None, allow_empty: bool = False, width: int = 12,
                 on_change: Optional[Callable[[], None]] = None,
                 on_enter: Optional[Callable[[], None]] = None):
        super().__init__(parent)
        self.allow_empty = allow_empty
        self.on_change = on_change
        self.on_enter = on_enter
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setDirection(QHBoxLayout.RightToLeft)
        self.entry = QLineEdit()
        self.entry.setAlignment(Qt.AlignCenter)
        self.entry.setMinimumWidth(width * 9)
        layout.addWidget(self.entry, 1)
        btn = QToolButton()
        btn.setText("📅")
        btn.clicked.connect(self.open_calendar)
        layout.addWidget(btn)
        self.entry.textChanged.connect(lambda _: self._check())
        self.entry.returnPressed.connect(self._enter)
        self.set_today()

    def set_today(self):
        jy, jm, jd = jalali.today()
        self.set(jy, jm, jd)

    def set(self, jy: int, jm: int, jd: int):
        self.entry.setText(jalali.format_j(jy, jm, jd))

    def clear(self):
        self.entry.setText("")

    def get(self):
        text = self.entry.text().strip()
        if not text:
            return None
        return jalali.parse_j(text)

    def is_valid(self) -> bool:
        if not self.entry.text().strip():
            return self.allow_empty
        return self.get() is not None

    def _check(self):
        ok = self.is_valid()
        if ok:
            self.entry.setStyleSheet("")
        else:
            self.entry.setStyleSheet("border:1px solid #c2261a;")
        if self.on_change:
            self.on_change()

    def _enter(self):
        if self.on_enter:
            self.on_enter()

    def open_calendar(self):
        dlg = QDialog(self)
        dlg.setWindowTitle("انتخاب تاریخ")
        dlg.setLayoutDirection(Qt.RightToLeft)
        layout = QVBoxLayout(dlg)
        # simple: three spin-like line edits for y/m/d
        from PySide6.QtWidgets import QFormLayout, QSpinBox
        form = QFormLayout()
        jy, jm, jd = jalali.today()
        cur = self.get() or (jy, jm, jd)
        y_spin = QSpinBox(); y_spin.setRange(1300, 1500); y_spin.setValue(cur[0])
        m_spin = QSpinBox(); m_spin.setRange(1, 12); m_spin.setValue(cur[1])
        d_spin = QSpinBox(); d_spin.setRange(1, 31); d_spin.setValue(cur[2])
        form.addRow("سال", y_spin)
        form.addRow("ماه", m_spin)
        form.addRow("روز", d_spin)
        layout.addLayout(form)
        ok_btn = QPushButton("انتخاب")
        ok_btn.clicked.connect(lambda: (self.set(y_spin.value(), m_spin.value(), d_spin.value()),
                                        self._check(), dlg.accept()))
        layout.addWidget(ok_btn)
        dlg.exec()
