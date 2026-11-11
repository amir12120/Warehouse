# -*- coding: utf-8 -*-
from __future__ import annotations
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QTableWidget, QTableWidgetItem, QFrame)
from PySide6.QtCore import Qt
from ..core import security
from ..ui.theme import COLORS
from .widgets import card, table, fill_table, primary_btn

class DashboardTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        # quick buttons
        bar = QHBoxLayout()
        for text, key in [("🧾  ثبت فروش جدید","sale"),("📥  ورود فاکتور خرید","purchase"),
                          ("💼  ثبت هزینه/خدمت","cash"),("📦  انبار","inventory"),
                          ("💵  صندوق","till"),("👥  طرف حساب‌ها","parties")]:
            b = QPushButton(text); b.clicked.connect(lambda checked=False,k=key: app.select_tab(k))
            bar.addWidget(b)
        layout.addLayout(bar)
        # cards row (simple labels)
        self.cards = {}
        specs = [
            ("today_profit", "سود امروز"),
            ("today_sell", "فروش امروز"),
            ("month_profit", "سود این ماه"),
            ("month_service", "خدمات این ماه"),
            ("month_expense", "هزینه این ماه"),
            ("month_buy", "خرید این ماه"),
            ("last_month_profit", "سود ماه قبل"),
            ("inventory", "ارزش انبار"),
            ("cash", "موجودی صندوق"),
            ("receivables", "طلب از مشتریان"),
            ("payables", "بدهی به تأمین‌کنندگان"),
            ("month_sell", "فروش این ماه"),
        ]
        grid = QHBoxLayout()
        for key, title in specs:
            f = QFrame(); f.setObjectName("card")
            vl = QVBoxLayout(f)
            cap = QLabel(title); cap.setObjectName("muted")
            vl.addWidget(cap)
            lab = QLabel("—"); vl.addWidget(lab)
            self.cards[key] = lab
            grid.addWidget(f)
        layout.addLayout(grid)
        # months table
        c, cl = card("عملکرد ۶ ماه اخیر")
        self.months_tree = table(["ماه","فروش کالا","سود کالا","خدمات","هزینه","سود خالص","فاکتور"])
        cl.addWidget(self.months_tree)
        layout.addWidget(c)
        # invoices
        c2, cl2 = card("آخرین فاکتورها")
        self.inv_tree = table(["تاریخ","نوع","طرف حساب","جمع","سود"])
        cl2.addWidget(self.inv_tree)
        layout.addWidget(c2)
        self.low_label = QLabel("")
        layout.addWidget(self.low_label)
        self.refresh()

    def refresh(self):
        self.store.products(refresh=True)
        ov = self.store.overview()
        today = ov["today"]; month = ov["month"]; last_month = ov["last_month"]
        def setc(key, val):
            if key in self.cards: self.cards[key].setText(str(val))
        setc("today_profit", self.fmt.money_t(int(today.get("net_profit",0))))
        setc("today_sell", self.fmt.money_t(today.get("sell_total",0)))
        setc("month_profit", self.fmt.money_t(int(month.get("net_profit",0))))
        setc("month_service", self.fmt.money_t(month.get("service_total",0)))
        setc("month_expense", self.fmt.money_t(month.get("expense_total",0)))
        setc("month_buy", self.fmt.money_t(month.get("buy_total",0)))
        setc("last_month_profit", self.fmt.money_t(int(last_month.get("net_profit",0))))
        setc("inventory", self.fmt.money_t(ov["inventory_value"]))
        setc("cash", self.fmt.money_t(ov.get("cash_balance",0)))
        setc("receivables", self.fmt.money_t(ov.get("receivables",0)))
        setc("payables", self.fmt.money_t(ov.get("payables",0)))
        setc("month_sell", self.fmt.money_t(month.get("sell_total",0)))
        # months
        months = self.store.months_summary()[:6]
        rows = []
        for m in months:
            rows.append([m["label"], self.fmt.money(m["sell_total"]), self.fmt.money(m["profit"]),
                         self.fmt.money(m["service_total"]), self.fmt.money(m["expense_total"]),
                         self.fmt.money(m["net_profit"]), self.fmt.qty(m["sell_count"])])
        fill_table(self.months_tree, rows)
        # invoices
        invoices = self.store.list_invoices(limit=8)
        rows = []
        for inv in invoices:
            is_sell = inv["kind"]=="sell"
            rows.append([self.fmt.date(inv["jdate"]), "فروش" if is_sell else "خرید",
                         inv["party"] or "—", self.fmt.money(inv["total"]),
                         self.fmt.money(inv["profit"]) if is_sell else "—"])
        fill_table(self.inv_tree, rows)
        if ov.get("low_stock_count"):
            self.low_label.setText("⚠️ کالاهای کم‌موجود: " + "، ".join(ov.get("low_stock_items",[])))
        else:
            self.low_label.setText("")
