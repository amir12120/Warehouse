"""داشبورد: سود امروز/این ماه/ماه‌های قبل و وضعیت انبار."""

from __future__ import annotations

from tkinter import ttk

from ..core import security
from .theme import COLORS
from .widgets import Card, SortableTree, StatCard


class DashboardTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt

        # ردیف اول: کارهای روزمره. ردیف دوم: ابزارهای نگه‌داری. در پنجرهٔ
        # ۱۰۸۰ پیکسلی، هشت دکمه در یک ردیف جا نمی‌شدند و دکمهٔ به‌روزرسانی
        # نصفه دیده می‌شد.
        bar = ttk.Frame(self, style="TFrame")
        bar.pack(fill="x")
        ttk.Button(bar, text="🧾  ثبت فروش جدید", style="Primary.TButton",
                   command=lambda: app.select_tab("sale")).pack(side="right")
        ttk.Button(bar, text="📥  ورود فاکتور خرید",
                   command=lambda: app.select_tab("purchase")).pack(side="right", padx=6)
        ttk.Button(bar, text="💼  ثبت هزینه/خدمت",
                   command=lambda: app.select_tab("cash")).pack(side="right")
        ttk.Button(bar, text="📦  انبار",
                   command=lambda: app.select_tab("inventory")).pack(side="right")
        ttk.Button(bar, text="💵  صندوق",
                   command=lambda: app.select_tab("till")).pack(side="right", padx=6)
        ttk.Button(bar, text="👥  طرف حساب‌ها",
                   command=lambda: app.select_tab("parties")).pack(side="right")

        tools = ttk.Frame(self, style="TFrame")
        tools.pack(fill="x", pady=(6, 8))
        self.tools_bar = tools
        ttk.Label(tools, text="ابزارهای برنامه:", style="Muted.TLabel").pack(side="right")
        # به‌روزرسانی از صفحهٔ تنظیمات انجام می‌شود؛ برای ادمین/کاربر که به
        # تنظیمات دسترسی ندارند، دکمه هم نمایش داده نمی‌شود.
        if security.can_access_settings(self.app.current_user):
            ttk.Button(tools, text="⬆️  به‌روزرسانی برنامه", style="Ghost.TButton",
                       command=self.start_update).pack(side="right", padx=6)
        ttk.Button(tools, text="🔄  بروزرسانی صفحه", style="Ghost.TButton",
                   command=self.refresh).pack(side="right")

        # ---------------------------------------------------------- کارت‌های آمار
        grid = ttk.Frame(self, style="TFrame")
        grid.pack(fill="x")
        specs = [
            ("today_profit", "سود خالص امروز"),
            ("today_sell", "فروش امروز"),
            ("month_profit", "سود خالص این ماه"),
            ("month_service", "درآمد خدمات این ماه"),
            ("month_expense", "هزینه‌های این ماه"),
            ("month_buy", "خرید این ماه"),
            ("last_month_profit", "سود خالص ماه گذشته"),
            ("inventory", "ارزش انبار (به قیمت خرید)"),
            ("cash", "موجودی صندوق"),
            ("receivables", "طلب از مشتریان"),
            ("payables", "بدهی به تأمین‌کنندگان"),
            ("month_sell", "فروش این ماه"),
        ]
        self.cards = {}
        for index, (key, title) in enumerate(specs):
            card = StatCard(grid, title)
            col = 3 - (index % 4)
            card.grid(row=index // 4, column=col, sticky="nsew", padx=5, pady=5)
            grid.columnconfigure(col, weight=1)
            self.cards[key] = card

        # ---------------------------------------------------------- جدول‌ها
        bottom = ttk.Frame(self, style="TFrame")
        bottom.pack(fill="both", expand=True, pady=(10, 0))

        months_card = Card(bottom, "عملکرد ۶ ماه اخیر")
        months_card.pack(side="right", fill="both", expand=True, padx=(0, 8))
        self.months_tree = SortableTree(months_card.body, columns=[
            {"key": "month", "title": "ماه", "width": 110, "anchor": "e"},
            {"key": "sell", "title": "فروش کالا", "width": 110, "sort": "sell_raw",
             "numeric": True},
            {"key": "profit", "title": "سود کالا", "width": 110, "sort": "profit_raw",
             "numeric": True},
            {"key": "service", "title": "خدمات", "width": 100, "sort": "service_raw",
             "numeric": True},
            {"key": "expense", "title": "هزینه", "width": 100, "sort": "expense_raw",
             "numeric": True},
            {"key": "net", "title": "سود خالص", "width": 120, "sort": "net_raw",
             "numeric": True},
            {"key": "count", "title": "فاکتور", "width": 70, "sort": "count_raw",
             "numeric": True},
        ], height=7)
        self.months_tree.pack(fill="both", expand=True)

        inv_card = Card(bottom, "آخرین فاکتورها")
        inv_card.pack(side="right", fill="both", expand=True)
        self.inv_tree = SortableTree(inv_card.body, columns=[
            {"key": "date", "title": "تاریخ", "width": 110, "anchor": "e"},
            {"key": "kind", "title": "نوع", "width": 60, "anchor": "center"},
            {"key": "party", "title": "طرف حساب", "width": 160, "anchor": "e"},
            {"key": "total", "title": "جمع", "width": 120, "sort": "total_raw", "numeric": True},
            {"key": "profit", "title": "سود", "width": 110, "sort": "profit_raw", "numeric": True},
        ], height=7, on_double=self._open_invoice)
        self.inv_tree.pack(fill="both", expand=True)

        self.low_label = ttk.Label(self, text="", style="Muted.TLabel")
        self.low_label.pack(anchor="e", pady=(8, 0), fill="x")

    # ------------------------------------------------------------------ رخدادها
    def start_update(self):
        """دکمهٔ داشبورد همان به‌روزرسانی واقعی برنامه را شروع می‌کند."""
        self.app.select_tab("settings")
        tab = self.app.tabs.get("settings")
        if tab is not None:
            tab.start_update()

    def _open_invoice(self, row):
        invoice_id = row.get("__invoice_id")
        if invoice_id:
            self.app.show_invoice(int(invoice_id))

    # ------------------------------------------------------------------ بروزرسانی
    def refresh(self):
        self.store.products(refresh=True)
        ov = self.store.overview()
        today = ov["today"]
        month = ov["month"]
        last_month = ov["last_month"]

        today_net = int(today.get("net_profit", 0))
        self.cards["today_profit"].set(
            self.fmt.money(today_net) + " تومان",
            (f"کالا {self.fmt.money(today.get('profit', 0))} + خدمات "
             f"{self.fmt.money(today.get('service_total', 0))} − هزینه "
             f"{self.fmt.money(today.get('expense_total', 0))}"),
            COLORS["ok"] if today_net >= 0 else COLORS["bad"])
        self.cards["today_sell"].set(
            self.fmt.money(today.get("sell_total", 0)),
            f"خرید امروز: {self.fmt.money(today.get('buy_total', 0))}")
        month_net = int(month.get("net_profit", 0))
        self.cards["month_profit"].set(
            self.fmt.money_t(month_net),
            f"{month.get('label', '')} — کالا {self.fmt.money(month.get('profit', 0))} + "
            f"خدمات {self.fmt.money(month.get('service_total', 0))} − "
            f"هزینه {self.fmt.money(month.get('expense_total', 0))}",
            COLORS["ok"] if month_net >= 0 else COLORS["bad"])
        self.cards["month_service"].set(
            self.fmt.money_t(month.get("service_total", 0)),
            f"{self.fmt.qty(month.get('service_count', 0))} خدمت ثبت‌شده",
            COLORS["ok"] if int(month.get("service_total", 0)) else None)
        self.cards["month_expense"].set(
            self.fmt.money_t(month.get("expense_total", 0)),
            f"{self.fmt.qty(month.get('expense_count', 0))} هزینه (اجاره، آب و برق، …)",
            COLORS["bad"] if int(month.get("expense_total", 0)) else None)
        self.cards["month_buy"].set(
            self.fmt.money_t(month.get("buy_total", 0)),
            f"{self.fmt.qty(month.get('buy_count', 0))} فاکتور خرید")
        last_net = int(last_month.get("net_profit", 0))
        self.cards["last_month_profit"].set(
            f"{'+' if last_net > 0 else ''}{self.fmt.money(last_net)}",
            f"{last_month.get('label', '')} — فروش "
            f"{self.fmt.money(last_month.get('sell_total', 0))}، هزینه "
            f"{self.fmt.money(last_month.get('expense_total', 0))}",
            COLORS["ok"] if last_net >= 0 else COLORS["bad"])
        self.cards["inventory"].set(
            self.fmt.money_t(ov["inventory_value"]),
            f"{self.fmt.qty(ov['product_count'])} کالا در انبار")
        cash = int(ov.get("cash_balance", 0))
        self.cards["cash"].set(
            self.fmt.money_t(cash),
            "دریافت‌ها − پرداخت‌ها + موجودی اولیه",
            COLORS["ok"] if cash >= 0 else COLORS["bad"])
        receivables = int(ov.get("receivables", 0))
        self.cards["receivables"].set(
            self.fmt.money_t(receivables),
            "از مشتریان طلب داریم",
            COLORS["ok"] if receivables else None)
        payables = int(ov.get("payables", 0))
        self.cards["payables"].set(
            self.fmt.money_t(payables),
            "به تأمین‌کنندگان بدهکاریم",
            COLORS["bad"] if payables else None)
        self.cards["month_sell"].set(
            self.fmt.money_t(month.get("sell_total", 0)),
            f"{self.fmt.qty(month.get('sell_count', 0))} فاکتور فروش — "
            f"{month.get('label', '')}")

        months = self.store.months_summary()[:6]
        rows = []
        for m in months:
            rows.append({
                "__iid": f"{m['jyear']}-{m['jmonth']}",
                "month": m["label"],
                "sell": self.fmt.money(m["sell_total"]),
                "profit": self.fmt.money(m["profit"]),
                "service": self.fmt.money(m["service_total"]),
                "expense": self.fmt.money(m["expense_total"]),
                "net": self.fmt.money(m["net_profit"]),
                "count": self.fmt.qty(m["sell_count"]),
                "sell_raw": m["sell_total"], "profit_raw": m["profit"],
                "service_raw": m["service_total"], "expense_raw": m["expense_total"],
                "net_raw": m["net_profit"], "count_raw": m["sell_count"],
                "__tags": ("loss",) if int(m["net_profit"]) < 0 else (),
            })
        self.months_tree.tree.tag_configure("loss", foreground=COLORS["bad"])
        self.months_tree.set_rows(rows)

        invoices = self.store.list_invoices(limit=8)
        rows = []
        for inv in invoices:
            is_sell = inv["kind"] == "sell"
            rows.append({
                "__iid": str(inv["id"]),
                "__invoice_id": inv["id"],
                "date": self.fmt.date(inv["jdate"]),
                "kind": "فروش" if is_sell else "خرید",
                "party": inv["party"] or "—",
                "total": self.fmt.money(inv["total"]),
                "profit": self.fmt.money(inv["profit"]) if is_sell else "—",
                "total_raw": inv["total"], "profit_raw": inv["profit"],
                "__tags": ("sell",) if is_sell else ("buy",),
            })
        self.inv_tree.tree.tag_configure("sell", foreground=COLORS["ok"])
        self.inv_tree.tree.tag_configure("buy", foreground=COLORS["text"])
        self.inv_tree.set_rows(rows)

        if ov["low_stock_count"]:
            self.low_label.configure(
                text="⚠️ کالاهای کم‌موجود: " + "، ".join(ov["low_stock_items"]),
                foreground=COLORS["warn"])
        else:
            self.low_label.configure(text="", foreground=COLORS["muted"])
