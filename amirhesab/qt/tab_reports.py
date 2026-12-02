# -*- coding: utf-8 -*-
"""گزارش‌ها: گزارش مالی دوره با نمودار حرفه‌ای، سرفصل هزینه‌ها و چاپ.

بخش گزارش‌ها برای دو کار ساخته شده است:

* **استفادهٔ روزمره** — یک نگاه به فروش، سود و هزینه‌ها در هر بازه‌ای که کاربر
  انتخاب کند (سال، ماه، یا از تاریخ تا تاریخ).
* **گزارش مالیاتی** — جمع فروش، برگشت، بهای تمام‌شده، سود ناخالص و هزینه‌ها
  به تفکیک سرفصل (قبض، اجاره مغازه، اقلام مصرفی، …) با جمع کل هر سرفصل، که
  با یک کلیک چاپ می‌شود؛ یا خلاصه یا با ریز همهٔ اقلام.
"""

from __future__ import annotations

import csv
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout,
                               QLabel, QPushButton, QVBoxLayout, QWidget)

from ..core import jalali, printing
from ..ui.theme import COLORS
from .chart import LEFT, RIGHT, ChartSeries, SeriesChart
from .widgets import (DateEntry, card, error, fill_table, info, muted, primary_btn,
                      table)

# حالت‌های نمودار: (برچسب، کلید)
CHART_MODES: List[Tuple[str, str]] = [
    ("فروش و سود روزانه", "both"),
    ("سود روزانه", "profit"),
    ("فروش روزانه", "sell"),
    ("خدمات و هزینه", "cash"),
    ("سود انباشتهٔ دوره", "cumulative"),
]

# دانه‌بندی نمودار
GRANULARITIES: List[Tuple[str, str]] = [
    ("خودکار", "auto"),
    ("روزانه", "day"),
    ("هفتگی", "week"),
    ("ماهانه", "month"),
]

DOCS_IN_UI = 200


class PrintReportDialog(QDialog):
    """انتخاب نوع چاپ: خلاصهٔ یک‌صفحه‌ای یا گزارش با ریز جزئیات."""

    def __init__(self, parent, period_label: str):
        super().__init__(parent)
        self.setWindowTitle("چاپ گزارش")
        self.setLayoutDirection(Qt.RightToLeft)
        self.choice = ""
        self.setMinimumWidth(460)
        box = QVBoxLayout(self)
        title = QLabel("گزارش دوره")
        title.setObjectName("cardTitle")
        box.addWidget(title)
        box.addWidget(muted(f"دورهٔ انتخاب‌شده: {period_label}"))
        box.addWidget(muted(
            "«چاپ خلاصه» یک برگهٔ جمع‌بندی است؛ «چاپ با جزئیات» ریز اقلام هر "
            "سرفصل هزینه، خدمات، فروش کالاها، فروش روزانه و فهرست اسناد را هم "
            "اضافه می‌کند."))
        buttons = QHBoxLayout()
        detail = primary_btn("🖨  چاپ با جزئیات")
        detail.clicked.connect(lambda: self._pick("details"))
        buttons.addWidget(detail)
        summary = QPushButton("🖨  چاپ خلاصه")
        summary.clicked.connect(lambda: self._pick("summary"))
        buttons.addWidget(summary)
        cancel = QPushButton("انصراف")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        box.addLayout(buttons)

    def _pick(self, choice: str) -> None:
        self.choice = choice
        self.accept()


class ReportsTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        self.report: Dict[str, Any] = {}
        self.months: List[Dict[str, Any]] = []
        self.custom_range: Optional[Tuple[str, str]] = None

        today = jalali.today()
        self.year_value = int(today[0])
        self.month_value = int(today[1])
        # اولین بار اگر ماه جاری داده‌ای نداشته باشد، به آخرین ماهِ دارای داده می‌رویم
        # تا صفحه با صفرهای بی‌معنی باز نشود.
        self._initialised = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # ---------------------------------------------------------- بازهٔ گزارش
        filters, fl = card("بازهٔ گزارش")
        line = QHBoxLayout()
        line.addWidget(QLabel("سال:"))
        self.year_combo = QComboBox()
        self.year_combo.setMinimumWidth(110)
        self.year_combo.currentIndexChanged.connect(self._year_changed)
        line.addWidget(self.year_combo)
        line.addWidget(QLabel("ماه:"))
        self.month_combo = QComboBox()
        self.month_combo.setMinimumWidth(140)
        self.month_combo.addItem("کل سال", 0)
        for month in range(1, 13):
            self.month_combo.addItem(jalali.month_name(month), month)
        self.month_combo.currentIndexChanged.connect(self._month_changed)
        line.addWidget(self.month_combo)
        line.addSpacing(12)
        line.addWidget(QLabel("از تاریخ:"))
        self.from_entry = DateEntry(self, allow_empty=True)
        line.addWidget(self.from_entry)
        line.addWidget(QLabel("تا تاریخ:"))
        self.to_entry = DateEntry(self, allow_empty=True)
        line.addWidget(self.to_entry)
        apply_btn = QPushButton("اعمال بازه")
        apply_btn.clicked.connect(self.apply_custom_range)
        line.addWidget(apply_btn)
        clear_btn = QPushButton("کل سال")
        clear_btn.setToolTip("بازگشت به گزارش کل سال انتخاب‌شده")
        clear_btn.clicked.connect(self.clear_custom_range)
        line.addWidget(clear_btn)
        line.addStretch(1)
        fl.addLayout(line)

        actions = QHBoxLayout()
        self.period_label = QLabel("")
        self.period_label.setObjectName("cardTitle")
        actions.addWidget(self.period_label)
        actions.addStretch(1)
        self.print_btn = primary_btn("🖨  چاپ گزارش")
        self.print_btn.clicked.connect(self.print_report)
        actions.addWidget(self.print_btn)
        csv_btn = QPushButton("📄 خروجی CSV")
        csv_btn.setToolTip("جمع‌های دوره و فهرست اسناد برای اکسل")
        csv_btn.clicked.connect(self.export_csv)
        actions.addWidget(csv_btn)
        refresh_btn = QPushButton("🔄 بروزرسانی")
        refresh_btn.clicked.connect(self.refresh)
        actions.addWidget(refresh_btn)
        fl.addLayout(actions)
        self.hint = muted("")
        fl.addWidget(self.hint)
        layout.addWidget(filters)

        # ---------------------------------------------------------- کارت‌های کلیدی
        kpis = QHBoxLayout()
        self.kpi: Dict[str, QLabel] = {}
        specs = [("net_sales", "فروش خالص"), ("sell_cost", "بهای تمام‌شده"),
                 ("gross_profit", "سود ناخالص کالا"), ("service_total", "درآمد خدمات"),
                 ("expense_total", "جمع هزینه‌ها"), ("net_profit", "سود خالص دوره")]
        for key, title in specs:
            frame = QFrame()
            frame.setObjectName("card")
            box = QVBoxLayout(frame)
            box.setContentsMargins(12, 10, 12, 10)
            caption = QLabel(title)
            caption.setObjectName("muted")
            box.addWidget(caption)
            value = QLabel("—")
            value.setObjectName("cardTitle")
            box.addWidget(value)
            self.kpi[key] = value
            kpis.addWidget(frame)
        layout.addLayout(kpis)

        # ---------------------------------------------------------- نمودار
        chart_card, cl = card("نمودار دوره")
        chart_bar = QHBoxLayout()
        chart_bar.addWidget(QLabel("نوع نمودار:"))
        self.mode_combo = QComboBox()
        for label, key in CHART_MODES:
            self.mode_combo.addItem(label, key)
        self.mode_combo.setMinimumWidth(170)
        self.mode_combo.currentIndexChanged.connect(self.draw_chart)
        chart_bar.addWidget(self.mode_combo)
        chart_bar.addWidget(QLabel("دانه‌بندی:"))
        self.gran_combo = QComboBox()
        for label, key in GRANULARITIES:
            self.gran_combo.addItem(label, key)
        self.gran_combo.setMinimumWidth(110)
        self.gran_combo.currentIndexChanged.connect(self.draw_chart)
        chart_bar.addWidget(self.gran_combo)
        self.chart_hint = muted("")
        chart_bar.addWidget(self.chart_hint, 1)
        cl.addLayout(chart_bar)
        self.chart = SeriesChart()
        self.chart.setMinimumHeight(250)
        cl.addWidget(self.chart, 1)
        layout.addWidget(chart_card)

        # ---------------------------------------------------------- ماه‌های سال
        months_card, ml = card("ماه‌های سال")
        ml.addWidget(muted("روی هر ماه کلیک کن تا گزارش همان ماه بیاید."))
        self.months_tree = table(["ماه", "فروش کالا", "برگشت", "سود کالا", "خدمات",
                                  "هزینه", "سود خالص", "فاکتور"])
        self.months_tree.setMinimumHeight(170)
        self.months_tree.itemSelectionChanged.connect(self._month_row_selected)
        ml.addWidget(self.months_tree)
        layout.addWidget(months_card)

        # ---------------------------------------------------------- مالیات
        tax_row = QHBoxLayout()
        summary_card, sl = card("خلاصهٔ مالی دوره")
        self.summary_tree = table(["شرح", "مبلغ"])
        self.summary_tree.setMinimumHeight(240)
        sl.addWidget(self.summary_tree)
        tax_row.addWidget(summary_card, 1)

        expense_card, el = card("هزینه‌ها به تفکیک سرفصل")
        self.expense_tree = table(["سرفصل", "تعداد", "مبلغ", "سهم"])
        self.expense_tree.setMinimumHeight(240)
        el.addWidget(self.expense_tree)
        self.expense_hint = muted("")
        el.addWidget(self.expense_hint)
        tax_row.addWidget(expense_card, 1)
        layout.addLayout(tax_row)

        # ---------------------------------------------------------- فروش کالاها
        products_card, pl = card("فروش به تفکیک کالا")
        self.products_tree = table(["کالا", "تعداد", "جمع فروش", "بهای تمام‌شده",
                                    "سود", "حاشیهٔ سود"])
        self.products_tree.setMinimumHeight(200)
        pl.addWidget(self.products_tree)
        layout.addWidget(products_card)

        # ---------------------------------------------------------- اسناد
        docs_card, dl = card("اسناد دوره")
        self.docs_hint = muted("")
        dl.addWidget(self.docs_hint)
        self.docs_tree = table(["تاریخ", "نوع", "عنوان", "طرف حساب", "مبلغ"])
        self.docs_tree.setMinimumHeight(220)
        dl.addWidget(self.docs_tree)
        layout.addWidget(docs_card)

        self.refresh()

    # ------------------------------------------------------------------ بازه
    def focus_main(self) -> None:
        self.chart.setFocus(Qt.OtherFocusReason)

    def _year_changed(self, *_args) -> None:
        year = self.year_combo.currentData()
        if year:
            self.year_value = int(year)
        self.custom_range = None
        self.refresh()

    def _month_changed(self, *_args) -> None:
        self.month_value = int(self.month_combo.currentData() or 0)
        self.custom_range = None
        self.refresh()

    def apply_custom_range(self) -> None:
        first = self.from_entry.get()
        last = self.to_entry.get()
        if not first or not last:
            error(self, "بازهٔ ناقص", "برای بازهٔ دلخواه، تاریخ شروع و پایان را وارد کن.")
            return
        try:
            start = jalali.gregorian_str_of(*first)
            end = jalali.gregorian_str_of(*last)
        except Exception:
            error(self, "تاریخ نامعتبر", "تاریخ شروع یا پایان خوانده نشد.")
            return
        if start > end:
            start, end = end, start
        self.custom_range = (start, end)
        self.refresh()

    def clear_custom_range(self) -> None:
        self.custom_range = None
        self.from_entry.clear()
        self.to_entry.clear()
        self.month_value = 0
        self.month_combo.blockSignals(True)
        self.month_combo.setCurrentIndex(0)
        self.month_combo.blockSignals(False)
        self.refresh()

    def _period_bounds(self) -> Optional[Tuple[str, str]]:
        if self.custom_range:
            return self.custom_range
        try:
            if self.month_value:
                return jalali.month_bounds_iso(self.year_value, self.month_value)
            return self.store.year_bounds_iso(self.year_value)
        except Exception:
            return None

    # ------------------------------------------------------------------ داده
    def refresh(self) -> None:
        self.store.products(refresh=True)
        if not self._initialised and not self.custom_range:
            self._pick_initial_period()
        self._initialised = True
        self._fill_years()
        bounds = self._period_bounds()
        if not bounds:
            return
        start, end = bounds
        try:
            self.report = self.store.period_report(start, end)
        except Exception as exc:  # noqa: BLE001 - پیام برای کاربر
            self.report = {}
            error(self, "گزارش ساخته نشد", str(exc))
            return
        self._render_kpis()
        self._render_period_label()
        self.draw_chart()
        self._render_months()
        self._render_summary()
        self._render_expenses()
        self._render_products()
        self._render_documents()

    def _pick_initial_period(self) -> None:
        """اگر دورهٔ پیش‌فرض (ماه جاری) خالی است، آخرین ماهِ دارای داده را نشان بده."""
        try:
            months = self.store.months_summary()
        except Exception:
            months = []
        if not months:
            return
        latest = months[0]
        latest_year, latest_month = int(latest["jyear"]), int(latest["jmonth"])
        has_data = any(int(item["jyear"]) == self.year_value
                       and int(item["jmonth"]) == self.month_value for item in months)
        if not has_data:
            self.year_value = latest_year
            self.month_value = latest_month
            self.month_combo.blockSignals(True)
            self.month_combo.setCurrentIndex(self.month_value)
            self.month_combo.blockSignals(False)

    def _fill_years(self) -> None:
        years = []
        try:
            years = [int(year) for year in self.store.years()]
        except Exception:
            years = []
        current = int(jalali.today()[0])
        for year in (current, current - 1):
            if year not in years:
                years.append(year)
        years = sorted(set(years), reverse=True)
        self.year_combo.blockSignals(True)
        self.year_combo.clear()
        for year in years:
            self.year_combo.addItem(str(year), year)
        index = self.year_combo.findData(self.year_value)
        if index < 0:
            self.year_value = years[0]
            index = 0
        self.year_combo.setCurrentIndex(index)
        self.year_combo.blockSignals(False)
        self.month_combo.blockSignals(True)
        self.month_combo.setCurrentIndex(0 if not self.month_value else self.month_value)
        self.month_combo.blockSignals(False)

    def _render_period_label(self) -> None:
        report = self.report
        self.period_label.setText(f"دورهٔ گزارش: {report.get('label', '')}")
        if self.custom_range:
            self.hint.setText("بازهٔ دلخواه اعمال شده است؛ با «کل سال» به گزارش سال برگرد.")
        elif self.month_value:
            self.hint.setText(f"گزارش ماه {jalali.month_name(self.month_value)} "
                              f"{self.year_value}")
        else:
            self.hint.setText(f"گزارش کل سال {self.year_value}")

    def _render_kpis(self) -> None:
        report = self.report
        colors = {"net_profit": COLORS["ok"], "expense_total": COLORS["bad"]}
        labels = {
            "net_sales": ("sell_count", "فاکتور فروش"),
            "sell_cost": (None, ""),
            "gross_profit": (None, ""),
            "service_total": ("service_count", "خدمت"),
            "expense_total": ("expense_count", "هزینه"),
            "net_profit": (None, ""),
        }
        for key, widget in self.kpi.items():
            value = int(report.get(key) or 0)
            widget.setText(self.fmt.money_t(value))
            count_key, word = labels.get(key, (None, ""))
            tip = ""
            if count_key:
                tip = f"{self.fmt.qty(report.get(count_key) or 0)} {word}"
            widget.setToolTip(tip)
            color = colors.get(key)
            if color and report:
                widget.setStyleSheet(f"color:{color};")
            else:
                widget.setStyleSheet("")
        if int(report.get("net_profit") or 0) < 0:
            self.kpi["net_profit"].setStyleSheet(f"color:{COLORS['bad']};")

    def _render_months(self) -> None:
        months = []
        try:
            months = self.store.months_summary(int(self.year_value))
        except Exception:
            months = []
        self.months = months
        rows = []
        for month in months:
            rows.append([month.get("label") or "", self.fmt.money(month.get("sell_total") or 0),
                         self.fmt.money(month.get("return_total") or 0),
                         self.fmt.money(month.get("profit") or 0),
                         self.fmt.money(month.get("service_total") or 0),
                         self.fmt.money(month.get("expense_total") or 0),
                         self.fmt.money(month.get("net_profit") or 0),
                         self.fmt.qty(month.get("sell_count") or 0)])
        fill_table(self.months_tree, rows)
        self.months_tree.clearSelection()
        if self.month_value and not self.custom_range:
            for index, month in enumerate(months):
                if int(month.get("jmonth") or 0) == int(self.month_value):
                    self.months_tree.blockSignals(True)
                    self.months_tree.selectRow(index)
                    self.months_tree.blockSignals(False)
                    break

    def _month_row_selected(self) -> None:
        index = self.months_tree.currentRow()
        if index < 0 or index >= len(self.months):
            return
        month = int(self.months[index].get("jmonth") or 0)
        if not month:
            return
        self.custom_range = None
        self.month_value = month
        self.month_combo.blockSignals(True)
        self.month_combo.setCurrentIndex(month)
        self.month_combo.blockSignals(False)
        self.refresh()

    def _render_summary(self) -> None:
        report = self.report
        rows = [
            ["فروش کالا", self.fmt.money(report.get("sell_total") or 0)],
            ["برگشت از فروش", self.fmt.money(report.get("return_total") or 0)],
            ["فروش خالص", self.fmt.money(report.get("net_sales") or 0)],
            ["بهای تمام‌شدهٔ کالای فروش‌رفته", self.fmt.money(report.get("sell_cost") or 0)],
            ["سود ناخالص کالا", self.fmt.money(report.get("gross_profit") or 0)],
            ["درآمد خدمات", self.fmt.money(report.get("service_total") or 0)],
            ["جمع هزینه‌ها", self.fmt.money(report.get("expense_total") or 0)],
            ["سود خالص دوره", self.fmt.money(report.get("net_profit") or 0)],
            ["خرید کالا (فاکتور خرید)", self.fmt.money(report.get("buy_total") or 0)],
        ]
        fill_table(self.summary_tree, rows)

    def _render_expenses(self) -> None:
        report = self.report
        expenses = report.get("expenses") or []
        total = int(report.get("expense_total") or 0)
        rows = []
        for item in expenses:
            amount = int(item.get("amount") or 0)
            share = f"{(amount * 100 / total):.0f}٪" if total else "—"
            rows.append([item.get("category") or "دسته‌بندی‌نشده",
                         self.fmt.qty(item.get("count") or 0),
                         self.fmt.money(amount), share])
        fill_table(self.expense_tree, rows)
        if expenses:
            self.expense_hint.setText(
                f"جمع کل هزینه‌ها: {self.fmt.money_t(total)} — "
                f"{self.fmt.qty(len(expenses))} سرفصل")
        else:
            self.expense_hint.setText("در این دوره هزینه‌ای با سرفصل ثبت نشده است.")

    def _render_products(self) -> None:
        rows = []
        for item in (self.report.get("products") or []):
            sell = int(item.get("sell_total") or 0)
            profit = int(item.get("profit") or 0)
            margin = f"{(profit * 100 / sell):.0f}٪" if sell else "—"
            rows.append([item.get("name") or "",
                         self.fmt.qty(item.get("qty") or 0),
                         self.fmt.money(sell),
                         self.fmt.money(item.get("cost") or 0),
                         self.fmt.money(profit), margin])
        fill_table(self.products_tree, rows)

    def _render_documents(self) -> None:
        documents = self.report.get("documents") or []
        shown = documents[:DOCS_IN_UI]
        rows = [[doc.get("jdate") or "", doc.get("kind_label") or "",
                 doc.get("title") or "", doc.get("party") or "—",
                 self.fmt.money(doc.get("amount") or 0)] for doc in shown]
        fill_table(self.docs_tree, rows)
        hidden = len(documents) - len(shown)
        note = f"{self.fmt.qty(len(documents))} سند در این دوره"
        if hidden > 0:
            note += (f" — {self.fmt.qty(hidden)} سند قدیمی‌تر فقط در چاپ با جزئیات "
                     "و خروجی CSV می‌آید")
        self.docs_hint.setText(note)

    # ------------------------------------------------------------------ نمودار
    def _granularity(self) -> str:
        choice = str(self.gran_combo.currentData() or "auto")
        if choice != "auto":
            return choice
        days = int(self.report.get("days") or 0)
        if days <= 45:
            return "day"
        if days <= 220:
            return "week"
        return "month"

    def _chart_buckets(self) -> Tuple[List[str], List[Dict[str, int]]]:
        """(برچسب‌ها، ردیف‌های عددی) برای نمودار بر اساس دانه‌بندی."""
        report = self.report
        mode = self._granularity()
        if mode == "month" or not report.get("series"):
            rows = [{
                "sell": int(item.get("sell_total") or 0),
                "profit": int(item.get("profit") or 0),
                "service": int(item.get("service") or 0),
                "expense": int(item.get("expense") or 0),
                "net": int(item.get("net_profit") or 0),
            } for item in report.get("months") or []]
            labels = [str(item.get("label") or "") for item in report.get("months") or []]
            return labels, rows
        series = report.get("series") or []
        if mode == "week" and len(series) > 7:
            labels, rows = [], []
            for index in range(0, len(series), 7):
                chunk = series[index:index + 7]
                if not chunk:
                    continue
                first = str(chunk[0].get("jdate") or "")[-5:]
                last = str(chunk[-1].get("jdate") or "")[-5:]
                labels.append(f"{first} تا {last}")
                rows.append({
                    "sell": sum(int(day.get("sell_total") or 0) for day in chunk),
                    "profit": sum(int(day.get("profit") or 0) for day in chunk),
                    "service": sum(int(day.get("service") or 0) for day in chunk),
                    "expense": sum(int(day.get("expense") or 0) for day in chunk),
                    "net": sum(int(day.get("net_profit") or 0) for day in chunk),
                })
            return labels, rows
        labels = [str(day.get("jdate") or "") for day in series]
        rows = [{
            "sell": int(day.get("sell_total") or 0),
            "profit": int(day.get("profit") or 0),
            "service": int(day.get("service") or 0),
            "expense": int(day.get("expense") or 0),
            "net": int(day.get("net_profit") or 0),
        } for day in series]
        return labels, rows

    def draw_chart(self) -> None:
        if not self.report:
            self.chart.set_data([], [], [])
            return
        labels, rows = self._chart_buckets()
        mode = str(self.mode_combo.currentData() or "both")
        if mode == "sell":
            series = [ChartSeries("sell", "فروش کالا", "bar", RIGHT)]
            values = [[row["sell"]] for row in rows]
        elif mode == "profit":
            series = [ChartSeries("profit", "سود خالص", "area", RIGHT)]
            values = [[row["net"]] for row in rows]
        elif mode == "cash":
            series = [ChartSeries("service", "خدمات", "area", RIGHT),
                      ChartSeries("expense", "هزینه", "line", RIGHT)]
            values = [[row["service"], row["expense"]] for row in rows]
        elif mode == "cumulative":
            total = 0
            cumulative = []
            for row in rows:
                total += row["net"]
                cumulative.append([total])
            series = [ChartSeries("cumulative", "سود انباشته", "area", RIGHT)]
            values = cumulative
        else:  # both: میلهٔ فروش روی محور راست، خط سود روی محور چپ
            series = [ChartSeries("sell", "فروش کالا", "bar", RIGHT),
                      ChartSeries("net", "سود خالص", "line", LEFT)]
            values = [[row["sell"], row["net"]] for row in rows]
        self.chart.set_data(labels, series, values, self.fmt,
                            empty_text="در این دوره فروش یا هزینه‌ای ثبت نشده است")
        total_sell = sum(row["sell"] for row in rows)
        total_net = sum(row["net"] for row in rows)
        self.chart_hint.setText(
            f"فروش {self.fmt.money_t(total_sell)}   •   "
            f"سود خالص {self.fmt.money_t(total_net)}   •   "
            f"{self.fmt.qty(len(rows))} نقطهٔ داده")

    # ------------------------------------------------------------------ خروجی
    def print_report(self) -> None:
        if not self.report:
            info(self, "گزارشی نیست", "برای این دوره داده‌ای برای چاپ وجود ندارد.")
            return
        dialog = PrintReportDialog(self, str(self.report.get("label") or ""))
        if dialog.exec() != QDialog.Accepted or not dialog.choice:
            return
        detailed = dialog.choice == "details"
        try:
            path = printing.print_report(self.report, self.fmt, self.store,
                                         detailed=detailed)
        except Exception as exc:  # noqa: BLE001 - پیام برای کاربر
            error(self, "چاپ انجام نشد", str(exc))
            return
        self.app.set_status(f"برگهٔ چاپی گزارش در مرورگر باز شد: {path.name}")

    def export_csv(self) -> None:
        if not self.report:
            return
        report = self.report
        name = (f"گزارش-{report.get('from_jdate', '').replace('/', '-')}"
                f"-{report.get('to_jdate', '').replace('/', '-')}.csv")
        path, _ = QFileDialog.getSaveFileName(self, "خروجی CSV گزارش", name,
                                              "CSV (*.csv)")
        if not path:
            return
        try:
            self._write_csv(path)
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    def _write_csv(self, path: str) -> None:
        """CSV با BOM تا اکسل فارسی را درست نشان دهد؛ مبلغ‌ها عدد خام هستند."""
        report = self.report
        with open(path, "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["گزارش مالی امیرحساب"])
            writer.writerow(["از تاریخ", report.get("from_jdate"), "تا تاریخ",
                             report.get("to_jdate")])
            writer.writerow([])
            writer.writerow(["شرح", "مبلغ (تومان)"])
            for label, key in (("فروش کالا", "sell_total"),
                               ("برگشت از فروش", "return_total"),
                               ("فروش خالص", "net_sales"),
                               ("بهای تمام‌شده", "sell_cost"),
                               ("سود ناخالص کالا", "gross_profit"),
                               ("درآمد خدمات", "service_total"),
                               ("جمع هزینه‌ها", "expense_total"),
                               ("سود خالص دوره", "net_profit")):
                writer.writerow([label, int(report.get(key) or 0)])
            writer.writerow([])
            writer.writerow(["هزینه‌ها به تفکیک سرفصل", "تعداد", "مبلغ (تومان)"])
            for item in report.get("expenses") or []:
                writer.writerow([item.get("category") or "دسته‌بندی‌نشده",
                                 int(item.get("count") or 0),
                                 int(item.get("amount") or 0)])
            writer.writerow(["جمع کل هزینه‌ها", int(report.get("expense_count") or 0),
                             int(report.get("expense_total") or 0)])
            writer.writerow([])
            writer.writerow(["تاریخ", "نوع", "عنوان", "طرف حساب", "مبلغ (تومان)"])
            for doc in report.get("documents") or []:
                writer.writerow([doc.get("jdate"), doc.get("kind_label"),
                                 doc.get("title"), doc.get("party"),
                                 int(doc.get("amount") or 0)])
