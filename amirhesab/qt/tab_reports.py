# -*- coding: utf-8 -*-
"""گزارش‌ها: سود و فروش ماهانه، سطرهای فروش ماه، گردش موجودی و خروجی CSV."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)

from .widgets import card, error, fill_table, info, muted, primary_btn, table


class ReportsTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        self.months = []
        self.selected_year = None
        self.selected_month = None
        layout = QVBoxLayout(self)

        months_card, ml = card("سود و فروش ماهانه")
        bar = QHBoxLayout()
        bar.addWidget(muted("یک ماه را انتخاب کنید تا جزئیاتش پایین نشان داده شود."))
        refresh = primary_btn("🔄 بروزرسانی")
        refresh.clicked.connect(self.refresh)
        bar.addWidget(refresh)
        sales_csv = QPushButton("📄 CSV فروش ماه")
        sales_csv.clicked.connect(self.export_month_sales)
        bar.addWidget(sales_csv)
        cash_csv = QPushButton("📄 CSV خدمات و هزینهٔ ماه")
        cash_csv.clicked.connect(self.export_month_cash)
        bar.addWidget(cash_csv)
        bar.addStretch(1)
        ml.addLayout(bar)
        self.months_tree = table(["ماه", "فروش کالا", "سود کالا", "خدمات", "هزینه",
                                  "سود خالص", "فاکتور"])
        self.months_tree.itemSelectionChanged.connect(self._month_selected)
        ml.addWidget(self.months_tree)
        self.months_hint = muted("")
        ml.addWidget(self.months_hint)
        layout.addWidget(months_card, 1)

        detail_card, dl = card("جزئیات ماه انتخاب‌شده")
        self.detail_title = QLabel("یک ماه را از فهرست بالا انتخاب کنید")
        self.detail_title.setObjectName("cardTitle")
        dl.addWidget(self.detail_title)
        self.detail_summary = muted("")
        dl.addWidget(self.detail_summary)
        self.detail_tree = table(["کالا", "تعداد", "فروش", "سود"])
        dl.addWidget(self.detail_tree, 1)
        layout.addWidget(detail_card, 2)

        turn_card, tl = card("گردش موجودی کالا")
        turn_bar = QHBoxLayout()
        turn_bar.addWidget(muted("بر اساس خرید و فروش ثبت‌شده"))
        turn_csv = QPushButton("⬇️ خروجی CSV گردش موجودی")
        turn_csv.clicked.connect(self.export_turnover)
        turn_bar.addWidget(turn_csv)
        turn_bar.addStretch(1)
        tl.addLayout(turn_bar)
        self.turn_tree = table(["کالا", "خرید", "فروش", "موجودی", "ارزش",
                                "گردش (بار)"])
        tl.addWidget(self.turn_tree)
        layout.addWidget(turn_card, 2)

    # ------------------------------------------------------------------ کارها
    def export_month_sales(self) -> None:
        year = self.selected_year or (self.months[0]["jyear"] if self.months else None)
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

    def export_month_cash(self) -> None:
        year = self.selected_year or (self.months[0]["jyear"] if self.months else None)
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
            f"ماه {self.selected_month} سال {self.selected_year}")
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
            if not self.selected_year or self.selected_year not in [m["jyear"] for m in self.months]:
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
