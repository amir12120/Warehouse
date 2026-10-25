"""گزارش‌ها: سود هر ماه، ماه‌های قبل و ریز سود هر کالا."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, ttk
from typing import Any, Dict, List

from .theme import COLORS
from .widgets import Card, Dialog, SortableTree, StatCard, error, info


class ReportsTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self.selected_ym = None

        toolbar = ttk.Frame(self, style="TFrame")
        toolbar.pack(fill="x", pady=(0, 8))
        ttk.Label(toolbar, text="سال:", style="TLabel").pack(side="right", padx=(0, 4))
        self.year_var = tk.StringVar(value="همه سال‌ها")
        self.year_combo = ttk.Combobox(toolbar, values=["همه سال‌ها"], width=14,
                                       textvariable=self.year_var, state="readonly",
                                       justify="right")
        self.year_combo.pack(side="right", padx=(0, 12))
        self.year_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Button(toolbar, text="🔄 بروزرسانی", command=self.refresh).pack(side="right")
        ttk.Button(toolbar, text="⬇️ خروجی CSV فروش‌های ماه",
                   command=self.export_month_csv).pack(side="left")
        ttk.Button(toolbar, text="⬇️ خروجی CSV خدمات و هزینه‌های ماه",
                   command=self.export_month_cash_csv).pack(side="left", padx=6)
        ttk.Button(toolbar, text="👥 حساب مشتریان و تأمین‌کنندگان",
                   command=lambda: self.app.select_tab("parties")).pack(
            side="left", padx=6)

        stats = ttk.Frame(self, style="TFrame")
        stats.pack(fill="x")
        self.stat_net = StatCard(stats, "سود خالص کل دوره")
        self.stat_profit = StatCard(stats, "سود فروش کالا")
        self.stat_service = StatCard(stats, "درآمد خدمات")
        self.stat_expense = StatCard(stats, "هزینه‌ها")
        self.stat_sell = StatCard(stats, "فروش کالا")
        for card in (self.stat_net, self.stat_profit, self.stat_service, self.stat_expense,
                     self.stat_sell):
            card.pack(side="right", fill="x", expand=True, padx=5)

        body = ttk.Frame(self, style="TFrame")
        body.pack(fill="both", expand=True, pady=(10, 0))

        months_card = Card(body, "سود ماه‌به‌ماه (روی هر ماه کلیک کن)")
        months_card.pack(side="right", fill="both", padx=(0, 8))
        self.months_tree = SortableTree(months_card.body, columns=[
            {"key": "month", "title": "ماه", "width": 110, "anchor": "e"},
            {"key": "sell", "title": "فروش کالا", "width": 110, "sort": "sell_raw",
             "numeric": True},
            {"key": "profit", "title": "سود کالا", "width": 105, "sort": "profit_raw",
             "numeric": True},
            {"key": "service", "title": "خدمات", "width": 100, "sort": "service_raw",
             "numeric": True},
            {"key": "expense", "title": "هزینه", "width": 100, "sort": "expense_raw",
             "numeric": True},
            {"key": "net", "title": "سود خالص", "width": 115, "sort": "net_raw",
             "numeric": True},
            {"key": "count", "title": "فاکتور", "width": 65, "sort": "count_raw",
             "numeric": True},
        ], height=9, on_select=self._month_selected)
        self.months_tree.pack(fill="both", expand=True)

        ttk.Label(months_card.body, text="خدمات و هزینه‌های ماه انتخاب‌شده",
                  style="CardMuted.TLabel").pack(anchor="e", pady=(8, 2))
        self.cash_tree = SortableTree(months_card.body, columns=[
            {"key": "date", "title": "تاریخ", "width": 95, "anchor": "e"},
            {"key": "kind", "title": "نوع", "width": 60, "anchor": "center"},
            {"key": "title", "title": "عنوان / شرح", "width": 190, "anchor": "e"},
            {"key": "amount", "title": "مبلغ", "width": 110, "anchor": "center",
             "sort": "amount_raw", "numeric": True},
        ], height=7)
        self.cash_tree.pack(fill="both", expand=True)
        self.cash_tree.tree.tag_configure("expense", foreground=COLORS["bad"])
        self.cash_tree.tree.tag_configure("service", foreground=COLORS["ok"])

        detail_card = Card(body, "ریز سود ماه انتخاب‌شده")
        detail_card.pack(side="right", fill="both", expand=True)
        self.detail_title = ttk.Label(detail_card.body, text="یک ماه را انتخاب کنید",
                                      style="CardTitle.TLabel")
        self.detail_title.pack(anchor="e", pady=(0, 6))

        self.products_tree = SortableTree(detail_card.body, columns=[
            {"key": "name", "title": "کالا", "width": 230, "anchor": "e"},
            {"key": "qty", "title": "تعداد فروش", "width": 90, "sort": "qty_raw",
             "numeric": True},
            {"key": "sell", "title": "جمع فروش", "width": 120, "sort": "sell_raw",
             "numeric": True},
            {"key": "profit", "title": "سود", "width": 110, "sort": "profit_raw",
             "numeric": True},
        ], height=7)
        self.products_tree.pack(fill="both", expand=True)

        ttk.Label(detail_card.body, text="سطرهای فروش", style="CardMuted.TLabel"
                  ).pack(anchor="e", pady=(8, 2))
        self.entries_tree = SortableTree(detail_card.body, columns=[
            {"key": "date", "title": "تاریخ", "width": 100, "anchor": "e"},
            {"key": "name", "title": "کالا", "width": 210, "anchor": "e"},
            {"key": "party", "title": "خریدار", "width": 130, "anchor": "e"},
            {"key": "qty", "title": "تعداد", "width": 60, "anchor": "center"},
            {"key": "price", "title": "فروش", "width": 100, "anchor": "center"},
            {"key": "cost", "title": "خرید", "width": 100, "anchor": "center"},
            {"key": "profit", "title": "سود", "width": 100, "anchor": "center",
             "sort": "profit_raw", "numeric": True},
        ], height=8)
        self.entries_tree.pack(fill="both", expand=True)

        self.refresh()

    # ------------------------------------------------------------------ رخدادها
    def show_parties(self):
        self.app.select_tab("parties")

    def _month_selected(self, row):
        y, m = row.get("__ym")
        if not y:
            return
        self.selected_ym = (int(y), int(m))
        self._render_detail()

    def export_month_cash_csv(self):
        if not self.selected_ym:
            info(self, "ماهی انتخاب نشده", "اول یک ماه را از فهرست سمت راست انتخاب کنید.")
            return
        jy, jm = self.selected_ym
        path = filedialog.asksaveasfilename(
            parent=self, title="ذخیرهٔ خروجی خدمات و هزینه‌های ماه", defaultextension=".csv",
            initialfile=f"خدمات-و-هزینه‌ها-{jy}-{jm:02d}.csv",
            filetypes=[("CSV (اکسل)", "*.csv"), ("همهٔ فایل‌ها", "*.*")])
        if not path:
            return
        try:
            self.store.export_cash_csv(path, jy=jy, jm=jm)
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    def export_month_csv(self):
        if not self.selected_ym:
            info(self, "ماهی انتخاب نشده", "اول یک ماه را از فهرست سمت راست انتخاب کنید.")
            return
        jy, jm = self.selected_ym
        path = filedialog.asksaveasfilename(
            parent=self, title="ذخیرهٔ خروجی فروش ماه", defaultextension=".csv",
            initialfile=f"فروش-{jy}-{jm:02d}.csv",
            filetypes=[("CSV (اکسل)", "*.csv"), ("همهٔ فایل‌ها", "*.*")])
        if not path:
            return
        try:
            self.store.export_sales_csv(path, jy=jy, jm=jm)
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    # ------------------------------------------------------------------ نمایش
    def refresh(self):
        self.store.products(refresh=True)
        years = self.store.years()
        values = ["همه سال‌ها"] + [f"{y}" for y in years]
        self.year_combo.configure(values=values)
        if self.year_var.get() not in values:
            self.year_var.set("همه سال‌ها")
        year = None
        current = self.year_var.get()
        if current and current != "همه سال‌ها":
            year = int(current)

        months = self.store.months_summary(year)
        total_sell = sum(int(m["sell_total"]) for m in months)
        total_profit = sum(int(m["profit"]) for m in months)
        total_service = sum(int(m["service_total"]) for m in months)
        total_expense = sum(int(m["expense_total"]) for m in months)
        total_net = total_profit + total_service - total_expense
        period = f"{self.fmt.qty(len(months))} ماه"

        self.stat_net.set(self.fmt.money_t(total_net),
                          f"کالا {self.fmt.money(total_profit)} + خدمات "
                          f"{self.fmt.money(total_service)} − هزینه "
                          f"{self.fmt.money(total_expense)}",
                          COLORS["ok"] if total_net >= 0 else COLORS["bad"])
        self.stat_profit.set(self.fmt.money_t(total_profit), "سود فروش کالا (بدون هزینه)")
        self.stat_service.set(self.fmt.money_t(total_service),
                              f"{self.fmt.qty(sum(int(m['service_count']) for m in months))}"
                              " خدمت ثبت‌شده")
        self.stat_expense.set(self.fmt.money_t(total_expense),
                              f"{self.fmt.qty(sum(int(m['expense_count']) for m in months))}"
                              " هزینه (اجاره، آب و برق، …)",
                              COLORS["bad"] if total_expense else None)
        self.stat_sell.set(self.fmt.money_t(total_sell),
                           f"{self.fmt.qty(sum(int(m['sell_count']) for m in months))}"
                           f" فاکتور فروش — {period}")

        self.months_tree.set_rows([
            {
                "__iid": f"{m['jyear']}-{m['jmonth']}",
                "__ym": (m["jyear"], m["jmonth"]),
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
                "__tags": ("neg",) if int(m["net_profit"]) < 0 else (),
            }
            for m in months
        ])
        self.months_tree.tree.tag_configure("neg", foreground=COLORS["bad"])

        if self.selected_ym:
            self._render_detail()
        else:
            self.detail_title.configure(text="یک ماه را از فهرست سمت راست انتخاب کن")
            self.products_tree.clear()
            self.entries_tree.clear()
            self.cash_tree.clear()

    def _render_detail(self):
        if not self.selected_ym:
            return
        jy, jm = self.selected_ym
        totals = self.store.month_totals(jy, jm)
        self.detail_title.configure(
            text=(f"{totals['label']}  •  فروش {self.fmt.money_t(totals['sell_total'])}  •  "
                  f"سود کالا {self.fmt.money_t(totals['profit'])}  •  "
                  f"خدمات {self.fmt.money_t(totals['service_total'])}  •  "
                  f"هزینه {self.fmt.money_t(totals['expense_total'])}  •  "
                  f"سود خالص {self.fmt.money_t(totals['net_profit'])}"))
        cash_entries = self.store.month_cash_entries(jy, jm)
        self.cash_tree.set_rows([
            {
                "__iid": str(entry["id"]),
                "date": self.fmt.date(entry["jdate"]),
                "kind": entry["kind_label"],
                "title": entry["title"] + (f" ({entry['category']})" if entry["category"]
                                           else ""),
                "amount": self.fmt.signed_money(entry["signed_amount"]),
                "amount_raw": int(entry["signed_amount"]),
                "__tags": ("expense" if entry["kind"] == "expense" else "service",),
            }
            for entry in cash_entries
        ])
        per_product: List[Dict[str, Any]] = self.store.month_products(jy, jm)
        self.products_tree.set_rows([
            {
                "__iid": str(p["product_id"]),
                "name": p["name"],
                "qty": self.fmt.qty(p["qty"]),
                "sell": self.fmt.money(p["sell_total"]),
                "profit": self.fmt.money(p["profit"]),
                "qty_raw": p["qty"], "sell_raw": p["sell_total"],
                "profit_raw": p["profit"],
            }
            for p in per_product
        ])
        entries = self.store.month_entries(jy, jm)
        self.entries_tree.set_rows([
            {
                "__iid": f"{e['invoice_id']}-{i}",
                "date": self.fmt.date(e["jdate"]),
                "name": e["name"],
                "party": e["party"] or "—",
                "qty": self.fmt.qty(e["qty"]),
                "price": self.fmt.money(e["unit_price"]),
                "cost": self.fmt.money(e["unit_cost"]),
                "profit": self.fmt.money(e["profit"]),
                "profit_raw": e["profit"],
                "__tags": ("neg",) if int(e["profit"]) < 0 else (),
            }
            for i, e in enumerate(entries)
        ])
        self.entries_tree.tree.tag_configure("neg", foreground=COLORS["bad"])


class PartyDialog(Dialog):
    """خلاصهٔ هر تأمین‌کننده/خریدار: تعداد سند، جمع مبلغ و آخرین تاریخ."""

    def __init__(self, parent, store, fmt):
        super().__init__(parent, "خلاصهٔ طرف حساب‌ها", width=820)
        self.fmt = fmt
        rows = store.party_summary()
        total_buy = sum(int(r["total"]) for r in rows if r["kind"] == "buy")
        total_sell = sum(int(r["total"]) for r in rows if r["kind"] == "sell")
        ttk.Label(self.body,
                  text=(f"جمع خرید از تأمین‌کنندگان: {fmt.money_t(total_buy)}   •   "
                        f"جمع فروش به خریداران: {fmt.money_t(total_sell)}"),
                  style="CardMuted.TLabel", justify="right").pack(anchor="e",
                                                                  pady=(0, 8))
        self.tree = tree = SortableTree(self.body, [
            {"key": "party", "title": "طرف حساب", "width": 240, "anchor": "e"},
            {"key": "kind", "title": "نوع", "width": 70, "anchor": "center"},
            {"key": "count", "title": "تعداد سند", "width": 90, "sort": "count_raw",
             "numeric": True},
            {"key": "total", "title": "جمع مبلغ", "width": 160, "sort": "total_raw",
             "numeric": True},
            {"key": "last", "title": "آخرین سند", "width": 110, "anchor": "center"},
        ], height=12)
        tree.pack(fill="both", expand=True)
        tree.set_rows([
            {
                "__iid": f"{r['kind']}-{r['party']}",
                "party": r["party"],
                "kind": r["kind_label"],
                "count": fmt.qty(r["invoices"]),
                "total": fmt.money(r["total"]),
                "last": fmt.date(r["last_jdate"]) if r["last_jdate"] else "—",
                "count_raw": int(r["invoices"]), "total_raw": int(r["total"]),
            }
            for r in rows
        ])
        self.add_buttons(ok_text="بستن", cancel_text=None)
