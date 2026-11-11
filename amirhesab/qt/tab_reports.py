# -*- coding: utf-8 -*-
"""گزارش‌ها: سود ماهانه، نمودار سود روزانه/هفتگی، گردش موجودی و خروجی CSV."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)

from ..ui.theme import COLORS
from .widgets import card, error, fill_table, info, muted, primary_btn, table

RANGES = [("۱۴ روز اخیر", 14), ("۳۰ روز اخیر", 30), ("۱۲ هفته اخیر", 0)]


class ProfitChart(QWidget):
    """نمودار ستونی سود خالص؛ مثبت سبز و منفی قرمز، محور پول در سمت راست."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.series = []
        self.fmt = None
        self.setMinimumHeight(200)

    def set_series(self, series, fmt) -> None:
        self.series = list(series or [])
        self.fmt = fmt
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - امضای Qt
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        width = max(self.width(), 120)
        height = max(self.height(), 80)
        if not self.series or self.fmt is None:
            painter.setPen(QPen(QColor(COLORS["muted"])))
            painter.drawText(self.rect(), Qt.AlignCenter, "برای این بازه داده‌ای نیست")
            return
        values = [int(item.get("net_profit") or 0) for item in self.series]
        if not any(values):
            painter.setPen(QPen(QColor(COLORS["muted"])))
            painter.drawText(self.rect(), Qt.AlignCenter,
                             "در این بازه سود یا هزینه‌ای ثبت نشده است")
            return
        pad_left, pad_right, pad_top, pad_bottom = 12, 92, 20, 26
        plot_w = max(width - pad_left - pad_right, 10)
        plot_h = max(height - pad_top - pad_bottom, 10)
        high = max(0, max(values))
        low = min(0, min(values))
        span = max(high - low, 1)

        def y_of(value: int) -> float:
            return pad_top + (high - value) * plot_h / span

        small = QFont(self.font())
        small.setPointSize(max(7, small.pointSize() - 2))
        painter.setFont(small)
        for fraction in (0.0, 0.5, 1.0):
            value = int(low + span * fraction)
            y = y_of(value)
            painter.setPen(QPen(QColor(COLORS["line"]), 1, Qt.DashLine))
            painter.drawLine(pad_left, int(y), width - pad_right, int(y))
            painter.setPen(QPen(QColor(COLORS["muted"])))
            painter.drawText(width - pad_right + 6, int(y) + 4, self.fmt.money(value))
        painter.setPen(QPen(QColor(COLORS["muted"])))
        painter.drawLine(pad_left, int(y_of(0)), width - pad_right, int(y_of(0)))
        count = len(self.series)
        slot = plot_w / count
        bar_w = max(min(slot * 0.62, 26), 2)
        label_step = max(count // 8, 1)
        for index, item in enumerate(self.series):
            value = int(item.get("net_profit") or 0)
            center = pad_left + slot * (index + 0.5)
            top = y_of(max(value, 0))
            bottom = y_of(min(value, 0))
            if abs(bottom - top) < 1:
                bottom = top + (1 if value >= 0 else -1)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(COLORS["ok"] if value >= 0 else COLORS["bad"]))
            painter.drawRect(int(center - bar_w / 2), int(top), int(bar_w),
                             int(abs(bottom - top)))
            if index % label_step == 0 or index == count - 1:
                label = str(item.get("jdate") or item.get("jdate_end") or "")[-5:]
                painter.setPen(QPen(QColor(COLORS["muted"])))
                metrics = painter.fontMetrics()
                text_w = metrics.horizontalAdvance(label)
                x = center - text_w / 2
                if index == 0:
                    x = pad_left
                elif index == count - 1:
                    x = width - pad_right - text_w
                painter.drawText(int(x), height - 8, label)
        painter.setPen(QPen(QColor(COLORS["muted"])))
        painter.drawText(width - pad_right - 60, pad_top - 6, "سود خالص (تومان)")


class ReportsTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        self.months = []
        self.range_series = []
        self.selected_year = None
        self.selected_month = None
        layout = QVBoxLayout(self)

        months_card, ml = card("سود و فروش ماهانه")
        bar = QHBoxLayout()
        bar.addWidget(muted("یک ماه را انتخاب کن تا جزئیاتش پایین نشان داده شود."))
        refresh = primary_btn("🔄 بروزرسانی")
        refresh.clicked.connect(self.refresh)
        bar.addWidget(refresh)
        sales_csv = QPushButton("📄 CSV فروش سال")
        sales_csv.clicked.connect(self.export_sales)
        bar.addWidget(sales_csv)
        cash_csv = QPushButton("📄 CSV خدمات و هزینهٔ سال")
        cash_csv.clicked.connect(self.export_cash)
        bar.addWidget(cash_csv)
        parties = QPushButton("👥 خلاصهٔ حساب طرف حساب‌ها")
        parties.clicked.connect(self.show_parties)
        bar.addWidget(parties)
        bar.addStretch(1)
        ml.addLayout(bar)
        self.months_tree = table(["ماه", "فروش کالا", "سود کالا", "خدمات", "هزینه",
                                  "سود خالص", "فاکتور"])
        self.months_tree.itemSelectionChanged.connect(self._month_selected)
        self.months_tree.setMinimumHeight(210)
        ml.addWidget(self.months_tree)
        self.months_hint = muted("")
        ml.addWidget(self.months_hint)
        layout.addWidget(months_card, 1)

        detail_card, dl = card("جزئیات ماه انتخاب‌شده")
        self.detail_title = QLabel("یک ماه را از فهرست بالا انتخاب کن")
        self.detail_title.setObjectName("cardTitle")
        dl.addWidget(self.detail_title)
        self.detail_summary = muted("")
        dl.addWidget(self.detail_summary)
        self.detail_tree = table(["کالا", "تعداد", "فروش", "سود"])
        self.detail_tree.setMinimumHeight(150)
        dl.addWidget(self.detail_tree, 1)
        layout.addWidget(detail_card, 1)

        range_card, rl = card("سود روزانه و هفتگی")
        range_bar = QHBoxLayout()
        range_bar.addWidget(muted("بازه:"))
        self.range_combo = QComboBox()
        for label, _days in RANGES:
            self.range_combo.addItem(label)
        self.range_combo.currentIndexChanged.connect(self.refresh_range)
        range_bar.addWidget(self.range_combo)
        self.range_hint = muted("")
        range_bar.addWidget(self.range_hint, 1)
        rl.addLayout(range_bar)
        self.chart = ProfitChart()
        self.chart.setMinimumHeight(220)
        rl.addWidget(self.chart, 1)
        self.range_tree = table(["روز / هفته", "فروش", "برگشت", "خدمات", "هزینه",
                                 "سود خالص"])
        self.range_tree.setMinimumHeight(160)
        rl.addWidget(self.range_tree, 1)
        layout.addWidget(range_card, 2)

        turn_card, tl = card("گردش موجودی کالا")
        turn_bar = QHBoxLayout()
        turn_bar.addWidget(muted("بر اساس خرید و فروش ثبت‌شده"))
        turn_csv = QPushButton("⬇️ خروجی CSV گردش موجودی")
        turn_csv.clicked.connect(self.export_turnover)
        turn_bar.addWidget(turn_csv)
        turn_bar.addStretch(1)
        tl.addLayout(turn_bar)
        self.turn_tree = table(["کالا", "خرید", "فروش", "موجودی", "ارزش", "گردش (بار)"])
        self.turn_tree.setMinimumHeight(160)
        tl.addWidget(self.turn_tree)
        layout.addWidget(turn_card, 2)

    # ------------------------------------------------------------------ کارها
    def _year(self):
        return self.selected_year or (self.months[0]["jyear"] if self.months else None)

    def export_sales(self) -> None:
        year = self._year()
        if not year:
            return
        path, _ = QFileDialog.getSaveFileName(self, "خروجی CSV فروش سال",
                                              f"sales-{year}.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            self.store.export_sales_csv(path, int(year))
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    def export_cash(self) -> None:
        year = self._year()
        if not year:
            return
        path, _ = QFileDialog.getSaveFileName(self, "خروجی CSV خدمات و هزینه",
                                              f"cash-{year}.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            self.store.export_cash_csv(path, int(year))
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    def export_turnover(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "خروجی گردش موجودی",
                                              "گردش-موجودی.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            self.store.export_turnover_csv(path)
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    def show_parties(self) -> None:
        from .dialogs import StatementDialog  # noqa: F401 - چاپ/CSV از همان ماژول
        from PySide6.QtWidgets import QDialog
        dialog = QDialog(self)
        dialog.setWindowTitle("خلاصهٔ حساب طرف حساب‌ها")
        dialog.setLayoutDirection(Qt.RightToLeft)
        dialog.resize(860, 520)
        box = QVBoxLayout(dialog)
        box.addWidget(QLabel("ماندهٔ همهٔ مشتریان و تأمین‌کنندگان:"))
        widget = table(["نام", "نوع", "طلب ما", "بدهی ما", "گروه"])
        rows = []
        try:
            balances = self.store.party_balances()
        except Exception:
            balances = []
        for row in balances:
            balance = int(row.get("balance") or 0)
            rows.append([str(row.get("name") or ""),
                         str(row.get("kind_label") or ""),
                         self.fmt.money(balance) if balance > 0 else "—",
                         self.fmt.money(-balance) if balance < 0 else "—",
                         str(row.get("party_group") or "—")])
        fill_table(widget, rows)
        box.addWidget(widget, 1)
        close = primary_btn("بستن")
        close.clicked.connect(dialog.accept)
        box.addWidget(close)
        dialog.exec()

    def _month_selected(self) -> None:
        index = self.months_tree.currentRow()
        if index < 0 or index >= len(self.months):
            return
        month = self.months[index]
        self.selected_year = int(month["jyear"])
        self.selected_month = int(month["jmonth"])
        self._render_detail()

    def _render_detail(self) -> None:
        if not self.selected_year:
            return
        totals = self.store.month_totals(self.selected_year, self.selected_month)
        self.detail_title.setText(
            f"{self.fmt.money_t(totals.get('net_profit') or 0)} — "
            f"{self.selected_month}/{self.selected_year}")
        self.detail_summary.setText(
            f"فروش کالا: {self.fmt.money_t(totals.get('sell_total') or 0)}   •   "
            f"سود کالا: {self.fmt.money_t(totals.get('profit') or 0)}   •   "
            f"خدمات: {self.fmt.money_t(totals.get('service_total') or 0)}   •   "
            f"هزینه: {self.fmt.money_t(totals.get('expense_total') or 0)}   •   "
            f"سود خالص: {self.fmt.money_t(totals.get('net_profit') or 0)}   •   "
            f"خرید: {self.fmt.money_t(totals.get('buy_total') or 0)}")
        rows = []
        for item in self.store.month_products(self.selected_year, self.selected_month):
            rows.append([str(item.get("name") or ""),
                         self.fmt.qty(item.get("qty") or 0),
                         self.fmt.money(item.get("total") or 0),
                         self.fmt.money(item.get("profit") or 0)])
        fill_table(self.detail_tree, rows)

    def refresh_range(self) -> None:
        index = max(0, self.range_combo.currentIndex())
        label, days = RANGES[index]
        try:
            if days == 0:
                series = self.store.weekly_profit_series(12)
                rows = [[f"{item.get('jdate_start') or ''} تا {item.get('jdate_end') or ''}",
                         self.fmt.money(item.get("sell_total") or 0),
                         self.fmt.money(item.get("return_total") or 0),
                         self.fmt.money(item.get("service") or 0),
                         self.fmt.money(item.get("expense") or 0),
                         self.fmt.money(item.get("net_profit") or 0)] for item in series]
            else:
                series = self.store.daily_profit_series(int(days))
                rows = [[f"{item.get('jdate') or ''} ({item.get('weekday') or ''})",
                         self.fmt.money(item.get("sell_total") or 0),
                         self.fmt.money(item.get("return_total") or 0),
                         self.fmt.money(item.get("service") or 0),
                         self.fmt.money(item.get("expense") or 0),
                         self.fmt.money(item.get("net_profit") or 0)] for item in series]
        except Exception:
            series, rows = [], []
        self.range_series = series
        fill_table(self.range_tree, rows)
        self.chart.set_series(series, self.fmt)
        total_net = sum(int(item.get("net_profit") or 0) for item in series)
        total_sell = sum(int(item.get("sell_total") or 0) for item in series)
        total_service = sum(int(item.get("service") or 0) for item in series)
        total_expense = sum(int(item.get("expense") or 0) for item in series)
        self.range_hint.setText(
            f"{label}   •   فروش {self.fmt.money_t(total_sell)}"
            f"   •   خدمات {self.fmt.money_t(total_service)}"
            f"   •   هزینه {self.fmt.money_t(total_expense)}"
            f"   •   سود خالص {self.fmt.money_t(total_net)}")

    # ------------------------------------------------------------------ نمایش
    def refresh(self) -> None:
        self.months = self.store.months_summary()[:12]
        rows = []
        for month in self.months:
            rows.append([month["label"], self.fmt.money(month["sell_total"]),
                         self.fmt.money(month["profit"]),
                         self.fmt.money(month["service_total"]),
                         self.fmt.money(month["expense_total"]),
                         self.fmt.money(month["net_profit"]),
                         self.fmt.qty(month["sell_count"])])
        fill_table(self.months_tree, rows)
        self.months_hint.setText(f"تعداد ماه: {self.fmt.qty(len(self.months))}")
        if self.months:
            months = [m["jyear"] for m in self.months]
            if not self.selected_year or self.selected_year not in months:
                self.selected_year = int(self.months[0]["jyear"])
                self.selected_month = int(self.months[0]["jmonth"])
            self.months_tree.selectRow(0)
            self._render_detail()
        try:
            turns = self.store.inventory_turnover()
        except Exception:
            turns = []
        fill_table(self.turn_tree, [[
            str(t.get("name") or t.get("product_name") or ""),
            self.fmt.qty(t.get("buy_qty") or t.get("purchased_qty") or 0),
            self.fmt.qty(t.get("sell_qty") or t.get("sold_qty") or 0),
            self.fmt.qty(t.get("stock") or t.get("qty") or 0),
            self.fmt.money(t.get("value") or 0),
            str(t.get("turn_rate") or t.get("batches") or "—"),
        ] for t in turns[:100]])
        self.refresh_range()
