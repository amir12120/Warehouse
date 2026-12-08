# -*- coding: utf-8 -*-
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Callable

from PySide6.QtCore import Qt, QTimer, QDate
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox, QCompleter, QFrame, QHBoxLayout, QHeaderView, QLabel, QLayout,
    QMessageBox, QPushButton, QScrollArea, QSizePolicy, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget, QLineEdit, QToolButton, QDialog,
    QGridLayout, QCalendarWidget,
)
from PySide6.QtCore import QRect, QSize, QPoint

from ..core import jalali
from ..core.ptext import format_thousands, parse_int


class ScrollPage(QScrollArea):
    """پوشش اسکرول صفحه‌ها؛ با کلیدهای جهت، PageUp/PageDown و Home/End هم اسکرول می‌شود.

    هر صفحهٔ برنامه داخل یکی از این‌ها می‌نشیند. اگر فوکوس روی خود صفحه باشد
    (مثلاً بعد از کلیک روی فضای خالی) یا روی دکمه/برچسبی که کلید جهت را مصرف
    نمی‌کند، جهت‌نماها صفحه را بالا و پایین می‌برند؛ اگر فوکوس داخل جدول یا
    کادر متنی باشد، همان ویجت کلید را می‌گیرد و رفتار خودش را دارد.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setFocusPolicy(Qt.StrongFocus)

    def scroll_by_keys(self, key: int) -> bool:
        bar = self.verticalScrollBar()
        if bar.maximum() <= 0:
            return False
        step = bar.singleStep() or 40
        if key == Qt.Key_Down:
            bar.setValue(bar.value() + step)
        elif key == Qt.Key_Up:
            bar.setValue(bar.value() - step)
        elif key == Qt.Key_PageDown:
            bar.setValue(bar.value() + bar.pageStep())
        elif key == Qt.Key_PageUp:
            bar.setValue(bar.value() - bar.pageStep())
        elif key == Qt.Key_Home:
            bar.setValue(bar.minimum())
        elif key == Qt.Key_End:
            bar.setValue(bar.maximum())
        else:
            return False
        return True

    def keyPressEvent(self, event) -> None:  # noqa: N802 - امضای Qt
        if self.scroll_by_keys(event.key()):
            event.accept()
            return
        super().keyPressEvent(event)


def scroll_page_for(widget: Optional[QWidget]) -> Optional["ScrollPage"]:
    """نزدیک‌ترین پوشش اسکرولِ صفحه‌ای که ویجت داخل آن است."""
    node = widget
    while node is not None:
        if isinstance(node, ScrollPage):
            return node
        node = node.parentWidget()
    return None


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


class FlowLayout(QLayout):
    """چیدمان جاری: دکمه‌ها در چند ردیف می‌پیچند تا از پنجره بیرون نزنند."""

    def __init__(self, parent=None, margin: int = 0, spacing: int = 6):
        super().__init__(parent)
        self._items = []
        self._spacing = spacing
        self.setContentsMargins(margin, margin, margin, margin)

    def addItem(self, item):  # noqa: N802 - امضای Qt
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index):  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self):  # noqa: N802
        return True

    def heightForWidth(self, width):  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect):  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self):  # noqa: N802
        return self.minimumSize()

    def minimumSize(self):  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(),
                            margins.top() + margins.bottom())

    def _do_layout(self, rect, test_only: bool) -> int:
        margins = self.contentsMargins()
        effective = rect.adjusted(margins.left(), margins.top(),
                                  -margins.right(), -margins.bottom())
        x, y = effective.x(), effective.y()
        line_height = 0
        for item in self._items:
            widget_size = item.sizeHint()
            next_x = x + widget_size.width() + self._spacing
            if next_x - self._spacing > effective.right() and line_height > 0:
                x = effective.x()
                y = y + line_height + self._spacing
                next_x = x + widget_size.width() + self._spacing
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), widget_size))
            x = next_x
            line_height = max(line_height, widget_size.height())
        return y + line_height - rect.y() + margins.bottom()


def flow(*widgets, spacing: int = 6) -> QWidget:
    """ردیفی از دکمه‌ها که در چند خط می‌پیچد."""
    host = QWidget()
    layout = FlowLayout(host, spacing=spacing)
    for widget in widgets:
        widget.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        layout.addWidget(widget)
    return host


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


def field_label(text: str) -> QLabel:
    """برچسبِ یک فیلد فرم، با فاصله از کادر خودش و از کادر کنارش.

    قبلاً برچسب‌ها بدون حاشیه کنار کادرها می‌نشستند و در ردیف شلوغ فاکتور
    («کالا / تعداد / قیمت») معلوم نبود هر عدد مال کدام کادر است؛ فاصلهٔ افقی
    اینجا و در QLabel#fieldLabel (style.py) تضمین می‌شود.
    """
    lab = QLabel(text)
    lab.setObjectName("fieldLabel")
    lab.setWordWrap(False)
    lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    lab.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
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


# --------------------------------------------------------------------------
# عرض استاندارد کادرها (پیکسل) بر اساس نوع محتوا
#
# قبلا هر کادر داخل QFormLayout تا انتهای پنجره کشیده می‌شد (کادر «تلفن» یا
# «شمارهٔ چک» هم اندازهٔ «نام» می‌شد) و در چند فرم برعکس، پنجره آن‌قدر جمع
# می‌شد که کادر «نام کالا» تُنُک بود. این جدول یک منبع واحد است: هر فیلد به
# اندازهٔ محتوایش.
# --------------------------------------------------------------------------
FIELD_WIDTHS = {
    "name": 320,     # نام کالا / طرف حساب / عنوان / نام انبار
    "text": 250,     # برند، دسته، گروه، بانک، نشانی کوتاه
    "note": 340,     # توضیح
    "number": 165,   # مبلغ، تعداد، ضریب
    "code": 175,     # تلفن، شمارهٔ چک، نام کاربری
    "picker": 250,   # انتخاب‌گر طرف حساب / کالا
    "combo": 185,    # فهرست کشویی کوتاه (واحد، نوع، نقش، روش پرداخت)
    "date": 135,     # تاریخ شمسی
}


def field_width(kind: str) -> int:
    """عرض پیشنهادی یک نوع فیلد."""
    return FIELD_WIDTHS.get(kind, FIELD_WIDTHS["text"])


# سقف عرض هم جداست تا فیلدهای کوتاه (تلفن، بانک، شمارهٔ چک) با بزرگ‌شدن
# پنجره تمام عرض را نخورند.
FIELD_MAX = {
    "name": 420,
    "text": 330,
    "note": 460,
    "number": 210,
    "code": 230,
    "picker": 320,
    "combo": 240,
    "date": 200,
}


def fit_field(widget, kind: str):
    """کادر را به اندازهٔ محتوایش می‌کند: نه چسبیده به کل عرض فرم، نه تُنُک.

    برای فیلدهای متنی چند پیکسل فضای رشد می‌گذارد تا با پنجرهٔ بزرگ‌تر کمی
    باز شوند، ولی هیچ فیلدی تمام عرض پنجره را نمی‌خورد.
    """
    width = field_width(kind)
    widget.setMinimumWidth(width)
    widget.setMaximumWidth(FIELD_MAX.get(kind, width + 60))
    return widget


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
        self.setMinimumWidth(field_width("picker"))
        self.setMaximumWidth(FIELD_MAX["picker"])
        self.reload(keep=False)
        self._install_completer()
        self.currentTextChanged.connect(self._changed)
        self.editTextChanged.connect(self._changed)
        self.editTextChanged.connect(self._complete)

    def _install_completer(self) -> None:
        """با تایپ بخشی از نام، فهرست مشتریان/تأمین‌کنندگان باز می‌شود."""
        completer = QCompleter(self.model(), self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCompletionMode(QCompleter.PopupCompletion)
        completer.setMaxVisibleItems(12)
        self.setCompleter(completer)

    def _complete(self, text: str) -> None:
        """فهرست نام‌ها را با هر کلید فیلتر می‌کند تا کلمه‌ای از وسط نام هم پیدا شود.

        کامپلیرِ خودکارِ QComboBox فقط پیشوند را در نظر می‌گرفت و بازشو را هم
        باز نمی‌کرد؛ اینجا مثل ``ProductPicker`` بازشو با ``MatchContains``
        صریحاً تازه می‌شود تا «رضایی» در «آقای رضایی محمدی» هم پیدا شود.
        """
        completer = self.completer()
        if completer is None:
            return
        completer.setCompletionPrefix(str(text or ""))
        typing = self.lineEdit() is not None and self.lineEdit().hasFocus()
        if typing and str(text or "").strip() and completer.completionCount():
            completer.complete()
        else:
            popup = completer.popup()
            if popup is not None:
                popup.hide()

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
    """انتخاب کالا با تایپ هر بخشی از نام — از اول، وسط یا آخر.

    فهرست کالاها یک‌بار پر می‌شود و فیلترِ تایپ را ``QCompleter`` با
    ``MatchContains`` انجام می‌دهد. قبلاً فهرست با هر کلید از نو ساخته می‌شد؛
    پاک‌شدن مدل در میانهٔ تایپ بازشوی پیشنهادها را می‌بست و کالایی که نامش را
    از وسط می‌نوشتیم پیدا نمی‌شد.
    """

    def __init__(self, parent=None, store=None, on_pick=None):
        super().__init__(parent)
        self.store = store
        self.on_pick = on_pick
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(field_width("name"))
        self.setMaximumWidth(FIELD_MAX["name"])
        self.reload(keep=False)
        completer = QCompleter(self.model(), self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        # MatchContains: «کابل» باید «شارژر کابل تایپ سی» را هم پیدا کند.
        completer.setFilterMode(Qt.MatchContains)
        completer.setCompletionMode(QCompleter.PopupCompletion)
        completer.setMaxVisibleItems(14)
        self.setCompleter(completer)
        self.editTextChanged.connect(self._complete)

    def _fill(self, text: str = "") -> None:
        """همهٔ کالاهای فعال را در فهرست می‌گذارد و متن کاربر را برمی‌گرداند."""
        self.blockSignals(True)
        self.clear()
        if self.store is not None:
            try:
                products = [p for p in self.store.products() if not p.get("archived")]
            except Exception:
                products = []
            for product in products:
                self.addItem(str(product["name"]), int(product["id"]))
        self.setCurrentIndex(-1)
        self.setEditText(str(text or ""))
        self.blockSignals(False)

    def _complete(self, text: str) -> None:
        """با هر کلید، فهرست کالاهای هم‌خوان را باز نگه می‌دارد."""
        completer = self.completer()
        if completer is None:
            return
        completer.setCompletionPrefix(str(text or ""))
        if str(text or "").strip() and completer.completionCount():
            completer.complete()
        else:
            popup = completer.popup()
            if popup is not None:
                popup.hide()

    def reload(self, keep: bool = True) -> None:
        self._fill(self.currentText() if keep else "")

    def text(self) -> str:
        return self.currentText().strip()

    def set_name(self, name: str) -> None:
        self.setEditText(str(name or ""))

    def _search(self, limit: int = 40) -> List[Dict[str, Any]]:
        name = self.text()
        if not name or self.store is None:
            return []
        try:
            return list(self.store.search(name, limit=limit))
        except Exception:
            return []

    def match_names(self, limit: int = 6) -> List[str]:
        """نام کالاهای هم‌خوان با متن فعلی (برای پیام «چند کالا پیدا شد»)."""
        names = []
        for item in self._search(limit):
            name = str((item.get("product") or {}).get("name") or "")
            if name:
                names.append(name)
        return names

    def resolve(self):
        """(کالا، تعداد گزینه‌های هم‌خوان) برای متن فعلی.

        اگر متن دقیقاً نام یک کالا باشد همان را برمی‌گرداند؛ وگرنه اگر فقط یک
        کالا با آن بخش از نام هم‌خوان باشد همان را، و اگر چند کالا هم‌خوان باشند
        ``(None, n)`` تا صفحه از کاربر بخواهد از فهرست انتخاب کند.
        """
        name = self.text()
        if not name or self.store is None:
            return None, 0
        try:
            exact = self.store.find_product(name)
        except Exception:
            exact = None
        if exact:
            return exact, 1
        found = self._search(40)
        if len(found) == 1:
            return found[0]["product"], 1
        return None, len(found)

    def picked(self):
        """کالای مطابق متن فعلی (یا None اگر کالای تازه است)."""
        name = self.text()
        if not name or self.store is None:
            return None
        try:
            return self.store.find_product(name)
        except Exception:
            return None


def enable_combo_search(combo: QComboBox) -> QComboBox:
    """فهرست کشوییِ کالا را قابل‌تایپ می‌کند تا هر بخشی از نام پیدا شود.

    برای فهرست‌های ساده‌ای است که خودِ صفحه فهرست را از قبل پر کرده
    (انتقال بین انبارها و واحدهای فرعی) و فقط جست‌وجوی وسطِ نام را کم دارد.
    """
    combo.setEditable(True)
    combo.setInsertPolicy(QComboBox.NoInsert)
    combo.setLayoutDirection(Qt.RightToLeft)
    completer = QCompleter(combo.model(), combo)
    completer.setCaseSensitivity(Qt.CaseInsensitive)
    completer.setFilterMode(Qt.MatchContains)
    completer.setCompletionMode(QCompleter.PopupCompletion)
    completer.setMaxVisibleItems(14)
    combo.setCompleter(completer)
    return combo


class MoneyEntry(QLineEdit):
    """ورودی عدد با جداکنندهٔ هزارگان هنگام تایپ."""

    def __init__(self, parent=None, value: int = 0, width: int = 14):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        # اندازهٔ جمع‌وجور: عرض حداکثر تا ۱۴ نویسه، وگرنه ردیف فرم بی‌دلیل پهن می‌شد.
        self.setMinimumWidth(min(max(width * 7, 96), 190))
        self.setMaximumWidth(min(max(width * 11, 130), 240))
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

    def __init__(self, parent=None, allow_empty: bool = False, width: int = 9,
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
        self.entry.setMinimumWidth(max(width * 6, 78))
        self.entry.setMaximumWidth(max(width * 10, 130))
        layout.addWidget(self.entry, 1)
        btn = QToolButton()
        btn.setText("📅")
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(self.open_calendar)
        layout.addWidget(btn)
        self.entry.textChanged.connect(lambda _: self._check())
        self.entry.returnPressed.connect(self._enter)
        self.setMinimumWidth(field_width("date"))
        # سقف عرض روی خودِ ویجت هم گذاشته می‌شود، وگرنه داخل فرم تا انتهای پنجره کشیده می‌شد.
        self.setMaximumWidth(int(field_width("date") * 1.5))
        # در فیلترها (allow_empty) تاریخ خالی شروع می‌شود تا فیلتر بازه اعمال نشود.
        if not allow_empty:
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
