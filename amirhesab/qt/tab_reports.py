# -*- coding: utf-8 -*-
from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .widgets import card, fill_table, table


class ReportsTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        c, cl = card("سود و فروش ماهانه")
        self.months_tree = table(
            ["ماه", "فروش کالا", "سود کالا", "خدمات", "هزینه", "سود خالص", "فاکتور"])
        cl.addWidget(self.months_tree)
        layout.addWidget(c)
        c2, cl2 = card("گردش موجودی کالا")
        self.turn_tree = table(["کالا", "خرید", "فروش", "مانده", "گردش"])
        cl2.addWidget(self.turn_tree)
        layout.addWidget(c2, 1)
        c3, cl3 = card("هزینه و خدمت همین ماه")
        self.cash_tree = table(["تاریخ", "نوع", "عنوان", "مبلغ"])
        cl3.addWidget(self.cash_tree)
        layout.addWidget(c3)

    def refresh(self):
        months = self.store.months_summary()[:12]
        rows = []
        for m in months:
            rows.append([
                m["label"], self.fmt.money(m["sell_total"]), self.fmt.money(m["profit"]),
                self.fmt.money(m["service_total"]), self.fmt.money(m["expense_total"]),
                self.fmt.money(m["net_profit"]), self.fmt.qty(m["sell_count"]),
            ])
        fill_table(self.months_tree, rows)
        try:
            turns = self.store.inventory_turnover()
            trows = [[
                t.get("name") or t.get("product_name") or "",
                self.fmt.qty(t.get("buy_qty") or t.get("purchased") or 0),
                self.fmt.qty(t.get("sell_qty") or t.get("sold") or 0),
                self.fmt.qty(t.get("qty") or t.get("stock") or 0),
                t.get("turnover") or t.get("rate") or "—",
            ] for t in turns[:80]]
            fill_table(self.turn_tree, trows)
        except Exception:
            pass
        try:
            if months:
                y, m = months[0]["jyear"], months[0]["jmonth"]
                ce = self.store.month_cash_entries(y, m)
                rows2 = [[r.get("jdate", ""), r.get("kind", ""), r.get("title", ""),
                          self.fmt.money(r.get("amount", 0))] for r in ce]
                fill_table(self.cash_tree, rows2)
        except Exception:
            pass
