"""پنجرهٔ اصلی «برنامه حسابداری و انبارداری امیر».

چیدمان از بالا به پایین: سرصفحه (نام فروشگاه و تاریخ) ← نوار منوی راست‌به‌چپ ←
صفحهٔ فعال ← نوار وضعیت. هر صفحه داخل یک قاب اسکرول‌دار می‌نشیند تا روی
نمایشگرهای کوچک هم همهٔ دکمه‌ها در دسترس باشند.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, Optional

from .. import APP_NAME, VERSION
from ..core import printing, sounds
from ..core.lanserver import LanServer, lan_ip, make_token
from ..core.services import Store
from .theme import COLORS, Fmt, apply as apply_theme, fonts
from .widgets import (Dialog, ScrollPage, confirm, error, hide_suggestion_popups,
                      info, make_scroll_tree, warn)

from .tab_cash import CashTab
from .tab_cheques import ChequesTab
from .tab_dashboard import DashboardTab
from .tab_history import HistoryTab
from .tab_inventory import InventoryTab
from .tab_parties import PartiesTab
from .tab_purchase import PurchaseTab
from .tab_reports import ReportsTab
from .tab_returns import ReturnsTab
from .tab_sale import SaleTab
from .tab_settings import SettingsTab
from .tab_till import TillTab
from .tab_warehouses import WarehouseTab

# ------------------------------------------------------------------ ناوبری راست‌به‌چپ
# منوها از راست به چپ چیده می‌شوند و هر گروه می‌تواند چند صفحه داشته باشد:
#   داشبورد | فاکتور (فروش، خرید، تاریخچه) | صندوق (صندوق، خدمات و هزینه‌ها) |
#   طرف حساب | انبار (کالاها، انبارها) | گزارش‌ها | تنظیمات
NAV_GROUPS = [
    ("dashboard", "🏠", "داشبورد", [
        ("dashboard", "🏠  داشبورد", DashboardTab),
    ]),
    ("invoices", "🧾", "فاکتور", [
        ("sale", "🧾  فروش", SaleTab),
        ("purchase", "📥  خرید (فاکتور)", PurchaseTab),
        ("returns", "↩️  برگشت از فروش / خرید", ReturnsTab),
        ("history", "🗂  تاریخچهٔ فاکتورها", HistoryTab),
    ]),
    ("money", "💰", "صندوق", [
        ("till", "💰  صندوق و دریافت از مشتری", TillTab),
        ("cash", "💼  خدمات و هزینه‌ها", CashTab),
        ("cheques", "🧾  چک‌ها و سررسید", ChequesTab),
    ]),
    ("parties", "👥", "طرف حساب", [
        ("parties", "👥  مشتریان و تأمین‌کنندگان", PartiesTab),
    ]),
    ("stock", "📦", "انبار", [
        ("inventory", "📦  کالاها", InventoryTab),
        ("warehouses", "🏬  انبارها", WarehouseTab),
    ]),
    ("reports", "📊", "گزارش‌ها", [
        ("reports", "📈  سود و فروش ماهانه", ReportsTab),
    ]),
    ("settings", "⚙️", "تنظیمات", [
        ("settings", "⚙️  تنظیمات و پشتیبان", SettingsTab),
    ]),
]

# فهرست تختِ صفحه‌ها (برای سازگاری با کدهای قبلی و آزمون‌ها)
TAB_SPECS = [(key, title, cls) for _gkey, _icon, _label, children in NAV_GROUPS
             for key, title, cls in children]

GROUP_OF_TAB = {key: gkey for gkey, _icon, _label, children in NAV_GROUPS
                for key, _title, _cls in children}


class AmirApp:
    def __init__(self, db_path=None, start_hidden: bool = False):
        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self._fit_to_screen()
        apply_theme(self.root)
        self.store = Store(db_path)
        self.fmt = Fmt(self.store)

        self._nav_var = tk.StringVar(value="")
        self.tabs: Dict[str, Any] = {}
        self.nav_widgets: Dict[str, Any] = {}
        self.hosts: Dict[str, Any] = {}
        self.lan_server = None

        self._build_header()
        self._build_nav()
        self._build_pages()
        self._build_status()
        self.root.bind_all("<MouseWheel>", self._on_mousewheel, add="+")

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<Control-q>", lambda e: self.on_close())
        self.select_tab("dashboard")
        if start_hidden:
            self.root.withdraw()
        self._auto_start_lan()

    # ------------------------------------------------------------------ ساخت
    def _fit_to_screen(self):
        """اندازهٔ پنجره به صفحهٔ کاربر محدود می‌شود تا هیچ دکمه‌ای بیرون صفحه نماند.

        قبلاً اندازهٔ ثابت ۱۳۴۰×۸۳۰ بود؛ روی لپ‌تاپ‌های ۷۶۸ پیکسلی، پایین پنجره
        (و دکمه‌های «ثبت فاکتور») بیرون صفحه می‌افتاد و پیدا نمی‌شد.
        """
        try:
            screen_w = self.root.winfo_screenwidth()
            screen_h = self.root.winfo_screenheight()
        except tk.TclError:
            screen_w, screen_h = 1366, 768
        width = max(1024, min(1340, screen_w - 40))
        height = max(600, min(830, screen_h - 90))
        x = max((screen_w - width) // 2, 0)
        y = max((screen_h - height) // 3, 0)
        self.root.geometry(f"{int(width)}x{int(height)}+{int(x)}+{int(y)}")
        self.root.minsize(min(1080, screen_w - 40), min(680, screen_h - 70))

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
        # موجودی صندوق همیشه در نوار بالا دیده می‌شود.
        self.cash_var = tk.StringVar(value="")
        ttk.Label(header, textvariable=self.cash_var, style="CashBadge.TLabel").pack(
            side="left", padx=(0, 12))
        # خط نورانی زیر سرصفحه، ظاهر برنامه‌های حسابداری مدرن را کامل می‌کند.
        accent = tk.Frame(self.root, bg=COLORS["primary"], height=3)
        accent.pack(fill="x")
        self._update_cash_badge()

    def _build_nav(self):
        """نوار منو: هر گروه راست‌چین؛ گروه‌های چندصفحه‌ای منوی بازشو دارند."""
        nav = ttk.Frame(self.root, style="Nav.TFrame")
        nav.pack(fill="x", padx=10, pady=(8, 0))
        self.nav_bar = nav
        for group_key, icon, label, children in NAV_GROUPS:
            if len(children) == 1:
                key = children[0][0]
                widget = ttk.Button(nav, text=f"{icon}  {label}", style="Nav.TButton",
                                    command=lambda k=key: self.select_tab(k))
                widget.pack(side="right")
            else:
                widget = ttk.Menubutton(nav, text=f"{icon}  {label}  ▾",
                                        style="Nav.TMenubutton")
                menu = tk.Menu(widget, tearoff=0, font=fonts()["base"])
                for key, title, _cls in children:
                    menu.add_command(label=title,
                                     command=lambda k=key: self.select_tab(k))
                widget.configure(menu=menu)
                widget.pack(side="right")
            self.nav_widgets[group_key] = widget

    def _build_pages(self):
        self.body = ttk.Frame(self.root, style="TFrame")
        self.body.pack(fill="both", expand=True, padx=10, pady=(8, 0))
        for key, _title, cls in TAB_SPECS:
            host = ScrollPage(self.body)
            page = cls(host.inner, self)
            page.pack(fill="both", expand=True)
            self.tabs[key] = page
            self.hosts[key] = host

    def _on_mousewheel(self, event):
        """چرخ ماوس صفحهٔ فعال را اسکرول می‌کند.

        روی جدول‌ها، کادرهای متنی و لیست‌های بازشو، چرخ خودشان کار می‌کند و
        صفحه نباید هم‌زمان جابه‌جا شود. دیالوگ‌های مستقل هم صفحهٔ زیرین را
        حرکت نمی‌دهند.
        """
        try:
            widget = event.widget
            if widget is None:
                return None
            if widget.winfo_toplevel() is not self.root:
                return None
            if widget.winfo_class() in ("Treeview", "Text", "Listbox",
                                        "TCombobox", "TSpinbox"):
                return None
        except tk.TclError:
            return None
        host = self.hosts.get(self._nav_var.get())
        if host is not None:
            host.scroll_by_wheel(event)
        return "break"

    def _build_status(self):
        self.status_label = ttk.Label(self.root, text="آماده", style="Status.TLabel",
                                      anchor="e")
        self.status_label.pack(fill="x", side="bottom")
        self.set_status("به برنامهٔ حسابداری و انبارداری امیر خوش آمدید.")

    # ------------------------------------------------------------- نمایش موبایلی
    def _auto_start_lan(self):
        if str(self.store.setting("lan_enabled", "0")) == "1":
            try:
                self.start_lan()
            except Exception:
                pass

    def start_lan(self, port: Optional[int] = None) -> "LanServer | None":
        """راه‌اندازی وب‌سرور فقط‌خواندنی موبایل روی شبکهٔ محلی."""
        if self.lan_server is not None and self.lan_server.httpd is not None:
            return self.lan_server
        token = str(self.store.setting("lan_token", "") or "")
        if not token:
            token = make_token()
            self.store.set_setting("lan_token", token)
        try:
            saved_port = int(self.store.setting("lan_port", "8765") or 8765)
        except ValueError:
            saved_port = 8765
        server = LanServer(self.store.db_path(), token, port or saved_port)
        if not server.start():
            self.set_status(f"نمایش موبایلی شروع نشد: {server.error}")
            return None
        self.lan_server = server
        self.store.set_setting("lan_enabled", "1")
        self.store.set_setting("lan_port", str(server.port))
        self.set_status(f"نمایش موبایلی روی {server.URL()} فعال است.")
        return server

    def stop_lan(self):
        if self.lan_server is not None:
            self.lan_server.stop()
            self.lan_server = None
        self.store.set_setting("lan_enabled", "0")
        self.set_status("نمایش موبایلی خاموش شد.")

    def lan_url(self) -> str:
        if self.lan_server is not None and self.lan_server.httpd is not None:
            return self.lan_server.URL()
        token = str(self.store.setting("lan_token", "") or "")
        try:
            port = int(self.store.setting("lan_port", "8765") or 8765)
        except ValueError:
            port = 8765
        return f"http://{lan_ip()}:{port}/?t={token}"

    # ------------------------------------------------------------------ کارها
    def update_shop_name(self):
        self.shop_label.configure(text=self.store.shop_name() or APP_NAME)

    def set_status(self, text: str):
        try:
            self.status_label.configure(text=text)
        except tk.TclError:
            pass

    def _update_cash_badge(self):
        """نمایش موجودی صندوق در سرصفحه (خارج از دسترس نیست، فقط نمایش)."""
        try:
            self.cash_var.set(f"صندوق: {self.fmt.money_t(self.store.cash_balance())}")
        except Exception:
            pass

    def _highlight_nav(self, key: str):
        active = GROUP_OF_TAB.get(key)
        for group_key, widget in self.nav_widgets.items():
            kind = "TMenubutton" if isinstance(widget, ttk.Menubutton) else "TButton"
            style = f"NavActive.{kind}" if group_key == active else f"Nav.{kind}"
            try:
                widget.configure(style=style)
            except tk.TclError:
                pass

    def current_tab(self):
        return self.tabs.get(self._nav_var.get())

    def select_tab(self, key: str):
        """فقط صفحهٔ انتخاب‌شده را نشان بده (بقیه پنهان می‌شوند)."""
        if key not in self.hosts:
            return
        # فهرست بازشوی کالا/طرف حساب نباید روی صفحهٔ تازه بماند.
        hide_suggestion_popups()
        for other, host in self.hosts.items():
            if other == key:
                host.pack(fill="both", expand=True)
            else:
                host.pack_forget()
        self._nav_var.set(key)
        self._highlight_nav(key)
        tab = self.tabs.get(key)
        if tab is not None:
            try:
                tab.refresh()
            except Exception as exc:      # نباید برنامه را از کار بیندازد
                self.set_status(f"خطا در بروزرسانی صفحه: {exc}")

    def refresh_all(self):
        """بعد از هر ثبت/حذف: همهٔ صفحه‌ها با داده‌های تازه بازسازی می‌شوند."""
        self.date_label.configure(text=self.fmt.today_label())
        self._update_cash_badge()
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

    def edit_invoice(self, invoice_id: int):
        """فاکتور ثبت‌شده در صفحهٔ خرید/فروش برای ویرایش باز می‌شود."""
        invoice = self.store.invoice(int(invoice_id))
        if not invoice:
            return
        key = "sale" if invoice["kind"] == "sell" else "purchase"
        tab = self.tabs[key]
        current = getattr(tab, "editing_id", None)
        if current and current != int(invoice_id):
            ok = confirm(self.root, "فاکتور دیگری در حال ویرایش است",
                         "الان یک فاکتور دیگر روی همان صفحه در حال ویرایش است و تا "
                         "ذخیره نکنی، از بین می‌رود.\n\nویرایش همان فاکتور جدید شروع "
                         "شود؟", ok_text="بله، شروع کن")
            if not ok:
                return
        self.select_tab(key)
        tab.load_invoice(int(invoice_id))
        self.set_status(
            f"فاکتور {'فروش' if invoice['kind'] == 'sell' else 'خرید'} شمارهٔ "
            f"{invoice['invoice_no'] or '—'} برای ویرایش باز شد؛ بعد از اصلاح سطرها "
            "دکمهٔ «💾 ذخیرهٔ تغییرات فاکتور» را بزن.")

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
        title = (f"فاکتور {'فروش' if is_sell else 'خرید'} — شمارهٔ "
                 f"{invoice['invoice_no'] or '—'}")
        # ارتفاع از روی محتوا حساب می‌شود (و در Dialog.show به اندازهٔ صفحه
        # محدود می‌گردد) تا دکمه‌های پایین هیچ‌وقت بیرون از پنجره نمانند.
        dlg = Dialog(self.root, title, width=1080)

        info_text = (
            f"تاریخ: {self.fmt.date(invoice['jdate'])}   •   "
            f"{'خریدار' if is_sell else 'تأمین‌کننده'}: {invoice['party'] or '—'}   •   "
            f"شمارهٔ فاکتور: {invoice['invoice_no'] or '—'}   •   "
            f"جمع: {self.fmt.money_t(invoice['total'])}")
        ttk.Label(dlg.body, text=info_text, style="Card.TLabel").pack(anchor="e")
        extra_bits = []
        if int(invoice.get("discount") or 0):
            extra_bits.append(f"تخفیف: {self.fmt.money_t(invoice['discount'])}")
        if int(invoice.get("shipping") or 0):
            extra_bits.append(f"هزینهٔ ارسال: {self.fmt.money_t(invoice['shipping'])}")
        if int(invoice.get("paid") or 0):
            extra_bits.append(f"دریافتی نقدی: {self.fmt.money_t(invoice['paid'])}")
        if extra_bits:
            ttk.Label(dlg.body, text="   •   ".join(extra_bits),
                      style="CardMuted.TLabel").pack(anchor="e", pady=(4, 0))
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

        def _print_invoice():
            try:
                printing.print_invoice(invoice, lines, self.store, self.fmt)
            except Exception as exc:  # noqa: BLE001
                error(dlg, "چاپ ممکن نشد", str(exc))

        ttk.Button(dlg.footer, text="🖶 چاپ با جزئیات", style="Primary.TButton",
                   command=_print_invoice).pack(side="left")
        ttk.Button(dlg.footer, text="🗑 حذف این فاکتور", style="Danger.TButton",
                   command=lambda: self._delete_from_dialog(dlg, invoice)
                   ).pack(side="left", padx=6)
        ttk.Button(dlg.footer, text="✏️ ویرایش این فاکتور",
                   command=lambda: self._edit_from_dialog(dlg, invoice)
                   ).pack(side="left")
        dlg.add_buttons(ok_text="بستن", cancel_text=None)
        dlg.show()

    def _edit_from_dialog(self, dlg, invoice):
        dlg.destroy()
        self.edit_invoice(int(invoice["id"]))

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
        info(self.root, "حذف شد",
             f"فاکتور {kind} شمارهٔ {invoice['invoice_no'] or '—'} حذف شد و موجودی "
             "انبار و سود ماه دوباره محاسبه شد.")

    # ------------------------------------------------------------------ پایان
    def quit_app(self):
        self.on_close()

    def on_close(self):
        """پشتیبان خودکار تاریخ‌دار، صدای خاموش‌شدن و بستن امن برنامه."""
        if getattr(self, "_closing", False):
            return
        self._closing = True
        try:
            self.set_status("در حال گرفتن پشتیبان و بستن برنامه…")
            self.root.update_idletasks()
            self.store.backup_on_close()
        except Exception:
            pass
        try:
            if self.lan_server is not None:
                self.lan_server.stop()
                self.lan_server = None
        except Exception:
            pass
        try:
            sounds.play_shutdown(self.store)
        except Exception:
            pass
        try:
            self.store.close()
        except Exception:
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def play_startup_sound(self):
        """صدای روشن‌شدن را بعد از بالا آمدن پنجرهٔ اصلی پخش کن."""
        try:
            self.root.after(250, lambda: sounds.play_startup(self.store))
        except Exception:
            pass

    def run(self):
        self.root.mainloop()
