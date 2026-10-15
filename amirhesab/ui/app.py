"""پنجرهٔ اصلی «برنامه حسابداری و انبارداری امیر»."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, Optional

from .. import APP_NAME, VERSION
from ..core import jalali
from ..core.services import Store
from .theme import COLORS, Fmt, apply as apply_theme, fonts
from .widgets import Dialog, confirm, error, info, make_scroll_tree

from .tab_cash import CashTab
from .tab_dashboard import DashboardTab
from .tab_history import HistoryTab
from .tab_inventory import InventoryTab
from .tab_purchase import PurchaseTab
from .tab_reports import ReportsTab
from .tab_sale import SaleTab
from .tab_settings import SettingsTab

TAB_SPECS = [
    ("dashboard", "🏠  داشبورد", DashboardTab),
    ("sale", "🧾  فروش", SaleTab),
    ("purchase", "📥  خرید (فاکتور)", PurchaseTab),
    ("cash", "💼  خدمات و هزینه‌ها", CashTab),
    ("inventory", "📦  انبار", InventoryTab),
    ("reports", "📈  سود و فروش ماهانه", ReportsTab),
    ("history", "🗂  تاریخچهٔ فاکتورها", HistoryTab),
    ("settings", "⚙️  تنظیمات و پشتیبان", SettingsTab),
]


class AmirApp:
    def __init__(self, db_path=None, start_hidden: bool = False):
        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self.root.geometry("1340x830")
        self.root.minsize(1080, 680)
        apply_theme(self.root)
        self.store = Store(db_path)
        self.fmt = Fmt(self.store)

        self._build_header()
        self._build_tabs()
        self._build_status()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<Control-q>", lambda e: self.on_close())
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        if start_hidden:
            self.root.withdraw()

    # ------------------------------------------------------------------ ساخت
    def _build_header(self):
        header = ttk.Frame(self.root, style="Header.TFrame", padding=(14, 10))
        header.pack(fill="x")
        self.shop_label = ttk.Label(header, text=self.store.shop_name() or APP_NAME,
                                    style="Header.TLabel")
        self.shop_label.pack(side="right")
        self.date_label = ttk.Label(header, text=self.fmt.today_label(),
                                    style="HeaderMuted.TLabel")
        self.date_label.pack(side="right", padx=(14, 0))
        ttk.Label(header, text=f"{APP_NAME} — نسخهٔ {VERSION}",
                  style="HeaderMuted.TLabel").pack(side="left")

    def _build_tabs(self):
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=(10, 0))
        self.tabs: Dict[str, Any] = {}
        for key, title, cls in TAB_SPECS:
            frame = cls(self.notebook, self)
            self.notebook.add(frame, text=title)
            self.tabs[key] = frame

    def _build_status(self):
        self.status_var = tk.StringVar(value="آماده")
        ttk.Label(self.root, textvariable=self.status_var, style="Status.TLabel",
                  anchor="e").pack(fill="x", side="bottom")
        self.set_status("به برنامهٔ حسابداری و انبارداری امیر خوش آمدید.")

    # ------------------------------------------------------------------ کارها
    def update_shop_name(self):
        self.shop_label.configure(text=self.store.shop_name() or APP_NAME)

    def set_status(self, text: str):
        self.status_var.set(text)

    def current_tab(self):
        try:
            index = self.notebook.index(self.notebook.select())
        except tk.TclError:
            return None
        key, _, _ = TAB_SPECS[index]
        return self.tabs.get(key)

    def _on_tab_changed(self, _event=None):
        tab = self.current_tab()
        if tab is not None:
            try:
                tab.refresh()
            except Exception as exc:      # نباید برنامه را از کار بیندازد
                self.set_status(f"خطا در بروزرسانی صفحه: {exc}")

    def select_tab(self, key: str):
        for index, (tab_key, _, _) in enumerate(TAB_SPECS):
            if tab_key == key:
                self.notebook.select(index)
                tab = self.tabs.get(key)
                if tab is not None:
                    tab.refresh()
                return

    def refresh_all(self):
        """بعد از هر ثبت/حذف: همهٔ صفحه‌ها با داده‌های تازه بازسازی می‌شوند."""
        self.date_label.configure(text=self.fmt.today_label())
        for key in self.tabs:
            try:
                self.tabs[key].refresh()
            except Exception as exc:
                self.set_status(f"خطا در بروزرسانی صفحهٔ {key}: {exc}")
        self.set_status("اطلاعات بروزرسانی شد.")

    def sell_product(self, product: Dict[str, Any]):
        self.select_tab("sale")
        tab = self.tabs["sale"]
        if product:
            tab.preset_product(product)

    def buy_product(self, product: Dict[str, Any]):
        self.select_tab("purchase")
        tab = self.tabs["purchase"]
        if product:
            tab.preset_product(product)

    # ------------------------------------------------------------------ جزئیات فاکتور
    def show_invoice(self, invoice_id: int):
        invoice = self.store.invoice(invoice_id)
        if not invoice:
            return
        is_sell = invoice["kind"] == "sell"
        title = f"فاکتور {'فروش' if is_sell else 'خرید'} — شمارهٔ {invoice['id']}"
        dlg = Dialog(self.root, title)
        dlg.geometry("1000x580")

        info_text = (
            f"تاریخ: {self.fmt.date(invoice['jdate'])}   •   "
            f"{'خریدار' if is_sell else 'تأمین‌کننده'}: {invoice['party'] or '—'}   •   "
            f"شماره فاکتور: {invoice['invoice_no'] or '—'}   •   "
            f"جمع: {self.fmt.money_t(invoice['total'])}")
        ttk.Label(dlg.body, text=info_text, style="Card.TLabel").pack(anchor="e")
        if is_sell:
            ttk.Label(dlg.body,
                      text=(f"قیمت خرید اقلام: {self.fmt.money_t(invoice['total_cost'])}   •   "
                            f"سود این فاکتور: {self.fmt.money_t(invoice['profit'])}"),
                      style="Money.TLabel").pack(anchor="e", pady=(4, 0))
        if invoice["note"]:
            ttk.Label(dlg.body, text=f"توضیح: {invoice['note']}",
                      style="CardMuted.TLabel").pack(anchor="e", pady=(4, 0))

        frame, tree = make_scroll_tree(dlg.body, [
            {"key": "row", "title": "#", "width": 40, "anchor": "center"},
            {"key": "name", "title": "کالا", "width": 280, "anchor": "e"},
            {"key": "qty", "title": "تعداد", "width": 70, "anchor": "center"},
            {"key": "price", "title": "قیمت واحد", "width": 120, "anchor": "center"},
            {"key": "cost", "title": "قیمت خرید", "width": 120, "anchor": "center"},
            {"key": "total", "title": "جمع", "width": 130, "anchor": "center"},
            {"key": "profit", "title": "سود", "width": 110, "anchor": "center"},
        ], height=14)
        frame.pack(fill="both", expand=True, pady=(10, 0))
        lines = self.store.invoice_lines(invoice_id)
        for index, line in enumerate(lines, start=1):
            tree.insert("", "end", values=(
                self.fmt.qty(index), line["product_name"], self.fmt.qty(line["qty"]),
                self.fmt.money(line["unit_price"]),
                self.fmt.money(line["unit_cost"]) if is_sell else "—",
                self.fmt.money(line["total"]),
                self.fmt.money(line["profit"]) if is_sell else "—"))

        ttk.Button(dlg.footer, text="🗑 حذف این فاکتور", style="Danger.TButton",
                   command=lambda: self._delete_from_dialog(dlg, invoice)
                   ).pack(side="left")
        dlg.add_buttons(ok_text="بستن", cancel_text=None)
        dlg.show()

    def _delete_from_dialog(self, dlg, invoice):
        kind = "فروش" if invoice["kind"] == "sell" else "خرید"
        if not confirm(dlg, "حذف فاکتور",
                       f"فاکتور {kind} به تاریخ {self.fmt.date(invoice['jdate'])} "
                       f"با جمع {self.fmt.money_t(invoice['total'])} حذف شود؟\n\n"
                       "موجودی انبار و سود ماه اصلاح می‌شود.",
                       ok_text="بله، حذف کن", danger=True):
            return
        self.store.delete_invoice(int(invoice["id"]))
        dlg.destroy()
        self.refresh_all()
        info(self.root, "حذف شد", "فاکتور حذف شد و انبار دوباره محاسبه شد.")

    # ------------------------------------------------------------------ پایان
    def quit_app(self):
        self.on_close()

    def on_close(self):
        try:
            self.store.close()
        except Exception:
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self):
        self.root.mainloop()
