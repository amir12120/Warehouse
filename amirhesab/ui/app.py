"""پنجرهٔ اصلی «برنامه حسابداری و انبارداری امیر».

چیدمان از بالا به پایین: سرصفحه (نام فروشگاه و تاریخ) ← نوار منوی راست‌به‌چپ ←
صفحهٔ فعال ← نوار وضعیت. هر صفحه داخل یک قاب اسکرول‌دار می‌نشیند تا روی
نمایشگرهای کوچک هم همهٔ دکمه‌ها در دسترس باشند.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from collections.abc import Mapping
from typing import Any, Dict, Optional

from .. import APP_NAME, VERSION
from ..core import assets, printing, security, sounds
from ..core.lanserver import LanServer, lan_ip, make_token
from ..core.services import Store
from . import anim, theme
from .theme import COLORS, Fmt, apply as apply_theme, fonts
from .widgets import (Dialog, ScrollPage, autowrap_tree, confirm, error,
                      hide_suggestion_popups, info, make_gradient_bar,
                      make_scroll_tree, refresh_themed_widgets, warn)
from .calculator import CalculatorDialog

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


class LazyTabs(Mapping):
    """نگهدار صفحه‌های برنامه که هر صفحه را بار اول ساخته می‌شود.

    ساخت هر سیزده صفحه در شروع برنامه چند ثانیه طول می‌کشید و حجم زیادی از
    حافظه و کار گرافیکی می‌گرفت؛ با این کلاس فقط صفحه‌ای که کاربر باز می‌کند
    ساخته می‌شود و صفحه‌های دیگر اولین بار که لازم شد آماده می‌شوند. رفتار
    ``app.tabs[key]`` و ``app.tabs.get(key)`` مثل قبل است.
    """

    def __init__(self, app, factories: Dict[str, Any]):
        self._app = app
        self._factories = dict(factories)
        self._pages: Dict[str, Any] = {}

    def __getitem__(self, key: str):
        page = self._pages.get(key)
        if page is None:
            if key not in self._factories:
                raise KeyError(key)
            cls, host = self._factories[key]
            page = cls(host.inner, self._app)
            page.pack(fill="both", expand=True)
            self._pages[key] = page
        return page

    def __iter__(self):
        return iter(self._factories)

    def __len__(self) -> int:
        return len(self._factories)

    def __contains__(self, key) -> bool:
        return key in self._factories

    def built_keys(self):
        """کلید صفحه‌هایی که تا حالا ساخته شده‌اند."""
        return list(self._pages)

    def is_built(self, key: str) -> bool:
        return key in self._pages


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
    def __init__(self, db_path=None, start_hidden: bool = False, user=None):
        self.root = tk.Tk()
        self.root.title(APP_NAME)
        # کاربر واردشده: نقش او مشخص می‌کند به تنظیمات/دیتابیس دسترسی دارد یا نه.
        # در آزمون‌های خودکار که کاربری داده نمی‌شود، مدیر اصلی فرض می‌شود.
        self.current_user = dict(user or {"username": "admin", "name": "مدیر اصلی",
                                          "role": "owner"})
        # ابتدا داده خوانده می‌شود تا حالت روشن/تیره و اندازهٔ فونتِ ذخیره‌شده
        # از همان اولین قاب پنجره اعمال شود (نه یک لحظه با تم اشتباه).
        self.store = Store(db_path)
        self.fmt = Fmt(self.store)
        self._load_appearance()
        self._fit_to_screen()
        apply_theme(self.root)
        self._apply_window_icon()

        self._nav_var = tk.StringVar(value="")
        self.tabs: Any = {}
        self.nav_widgets: Dict[str, Any] = {}
        self.nav_menus: Dict[str, Any] = {}
        self.hosts: Dict[str, Any] = {}
        self.lan_server = None
        self._calculator = None
        self._logo_image = None
        # شمارهٔ نسخهٔ داده‌ها؛ با هر ثبت/حذف یکی زیاد می‌شود تا صفحه‌ها فقط
        # وقتی داده عوض شده باشد دوباره پر شوند (نه در هر تعویض صفحه).
        self._data_epoch = 0

        self._build_header()
        self._build_nav()
        self._build_pages()
        self._build_status()
        self.root.bind_all("<MouseWheel>", self._on_mousewheel, add="+")
        self._wrap_job = None
        self.root.bind("<Configure>", self._on_root_configure, add="+")

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<Control-q>", lambda e: self.on_close())
        self._bind_shortcuts()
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
        width = max(960, min(1340, screen_w - 40))
        height = max(560, min(830, screen_h - 90))
        x = max((screen_w - width) // 2, 0)
        y = max((screen_h - height) // 3, 0)
        self.root.geometry(f"{int(width)}x{int(height)}+{int(x)}+{int(y)}")
        # کمترین اندازه هم به صفحهٔ نمایش وابسته است تا روی نمایشگرهای کوچک،
        # پنجره هرگز بزرگ‌تر از صفحه نشود.
        self.root.minsize(max(min(940, screen_w - 60), 640),
                          max(min(600, screen_h - 80), 480))

    # ---------------------------------------------------------- ظاهر و نماد
    def _load_appearance(self):
        """حالت رنگی و اندازهٔ فونتِ ذخیره‌شده را پیش از ساخت پنجره اعمال می‌کند."""
        try:
            saved_mode = str(self.store.setting("theme_mode", "light") or "light")
        except Exception:
            saved_mode = "light"
        theme.set_mode(saved_mode)
        try:
            saved_scale = float(self.store.setting("ui_scale", "1") or 1)
        except (TypeError, ValueError):
            saved_scale = 1.0
        theme.set_scale(saved_scale)

    @staticmethod
    def _load_icon(name: str):
        """بارگذاری آیکون PNG نوار بالا؛ اگر فایل نبود، ``None`` (متن جای آن)."""
        path = assets.asset_path(name)
        if not path:
            return None
        try:
            return tk.PhotoImage(file=str(path))
        except Exception:
            return None

    def _apply_window_icon(self):
        """نماد پنجره (Taskbar) از لوگوی برنامه.

        از بزرگ‌ترین PNG موجود استفاده می‌شود تا ویندوز هنگام تغییر مقیاس
        نمایشگر (۱۲۵٪/۱۵۰٪) آیکون را از نو و شارپ بسازد؛ قبلاً ۶۴ پیکسلی بود
        و در نوار وظیفهٔ پرتراکم تار دیده می‌شد.
        """
        path = assets.logo_png(512)
        if not path:
            return
        try:
            self._window_icon = tk.PhotoImage(file=str(path))
            self.root.iconphoto(True, self._window_icon)
        except Exception:
            pass

    def _draw_logo_plate(self):
        """صفحهٔ پشت لوگو: دایرهٔ تیره با لبهٔ نئونی و سایهٔ نرم (عمق سه‌بعدی).

        فقط چند شکل روی یک کانواس کوچک است، پس هیچ چیدمانی را جابه‌جا نمی‌کند
        و با تغییر تم دوباره کشیده می‌شود.
        """
        plate = getattr(self, "_logo_plate", None)
        if plate is None:
            return
        try:
            plate.configure(bg=COLORS["header_1"])
            plate.delete("plate")
            # سایهٔ پایین (کمی پایین‌تر و تیره‌تر)
            plate.create_oval(5, 9, 51, 55, fill=COLORS["shadow"], outline="",
                              tags="plate")
            # بدنهٔ صفحه با لبهٔ روشن
            plate.create_oval(4, 4, 52, 52, fill=COLORS["header_2"],
                              outline=COLORS["glow"], width=1, tags="plate")
            # درخشش بالای صفحه (حس برجستگی)
            plate.create_arc(8, 8, 48, 48, start=20, extent=140,
                             style="arc", outline=COLORS["neon"], width=1,
                             tags="plate")
        except tk.TclError:
            pass

    def _build_header(self):
        header = ttk.Frame(self.root, style="Header.TFrame", padding=(12, 8))
        header.pack(fill="x")
        self.header = header

        # لوگوی برنامه در نوک سرصفحه: نشان برنامه روی یک صفحهٔ گرد با لبهٔ
        # روشن و سایهٔ ملایم می‌نشیند تا هم هویت برنامه در همهٔ صفحه‌ها دیده
        # شود و هم تخت و چسبیده به پس‌زمینه نباشد. عرضش ثابت است، پس نام بلند
        # فروشگاه هیچ‌وقت روی آن نمی‌افتد.
        self.logo_label = None
        logo_path = assets.logo_png(48)
        if logo_path:
            try:
                self._logo_image = tk.PhotoImage(file=str(logo_path))
                # صفحه ۵۶ پیکسلی و لوگوی ۴۸ پیکسلی: لوگو کامل داخل حلقه
                # می‌نشیند و لبه‌اش بریده نمی‌شود (قبلاً ۶۴ در ۵۲ بریده می‌شد).
                self._logo_plate = tk.Canvas(header, width=56, height=56,
                                             bg=COLORS["header_1"],
                                             highlightthickness=0, bd=0)
                self._logo_plate.pack(side="right", padx=(0, 12))
                self._draw_logo_plate()
                self.logo_label = ttk.Label(self._logo_plate, image=self._logo_image,
                                            style="Header.TLabel", borderwidth=0)
                self.logo_label.place(relx=0.5, rely=0.5, anchor="center")
            except Exception:
                self.logo_label = None

        self.shop_label = ttk.Label(header, text=self.store.shop_name() or APP_NAME,
                                    style="Header.TLabel")
        self.shop_label.pack(side="right")
        self.date_label = ttk.Label(header, text=self.fmt.today_label(),
                                    style="HeaderMuted.TLabel")
        self.date_label.pack(side="right", padx=(14, 0))
        # نشان کاربر واردشده (برای اینکه مدیر بداند با کدام حساب کار می‌کند)
        account = (self.current_user.get("name")
                   or self.current_user.get("username") or "")
        ttk.Label(header,
                  text=f"👤 {account} — {security.role_label(self.current_user.get('role'))}",
                  style="HeaderMuted.TLabel").pack(side="right", padx=(14, 0))

        ttk.Label(header, text=f"نسخهٔ {VERSION}",
                  style="HeaderMuted.TLabel").pack(side="left", padx=(8, 0))
        # موجودی صندوق همیشه در نوار بالا دیده می‌شود.
        self.cash_var = tk.StringVar(value="")
        ttk.Label(header, textvariable=self.cash_var, style="CashBadge.TLabel").pack(
            side="left", padx=(0, 10))

        # دو دکمهٔ آیکونی: ماشین‌حساب و تغییر حالت روشن/تیره.
        # اندازهٔ کوچک و در سرصفحه‌اند تا هیچ کارت یا دکمهٔ صفحه را جابه‌جا نکنند.
        # آیکون‌ها PNG هستند (نه ایموجی) چون ایموجی در فونت رابط رسم نمی‌شد و
        # دکمه خالی دیده می‌شد.
        self._calc_icon = self._load_icon("icon-calc-24.png")
        self._moon_icon = self._load_icon("icon-moon-24.png")
        self._sun_icon = self._load_icon("icon-sun-24.png")
        self.calc_button = ttk.Button(
            header, text="ماشین حساب" if self._calc_icon else "🧮",
            image=self._calc_icon or "", compound="left", style="Icon.TButton",
            takefocus=True, command=self.open_calculator)
        self.calc_button.pack(side="left", padx=(4, 0))
        self.calc_button.bind("<Enter>", lambda e: self.set_status(
            "ماشین‌حساب — با Ctrl+K هم باز می‌شود."))
        self.calc_button.bind("<Leave>", lambda e: self.set_status("آماده"))

        self.theme_button = ttk.Button(header, text="تیره" if self._moon_icon else "🌙",
                                       image=self._moon_icon or "", compound="left",
                                       style="Icon.TButton", takefocus=True,
                                       command=self.toggle_theme_mode)
        self.theme_button.pack(side="left", padx=(4, 0))
        self.theme_button.bind("<Enter>", lambda e: self.set_status(
            "تغییر حالت روشن/تیره — با Ctrl+D هم عوض می‌شود."))
        self.theme_button.bind("<Leave>", lambda e: self.set_status("آماده"))
        self._sync_theme_button()

        # نوار نئونی گرادیانی زیر سرصفحه (فقط ۳ پیکسل، بدون جابه‌جایی محتوا)
        self.accent_bar = make_gradient_bar(self.root, height=3)
        self.accent_bar.pack(fill="x")
        # یک درخشش نرم که هر چند ثانیه آرام روی همین نوار می‌گذرد. فقط جای یک
        # مستطیل روی کانواس عوض می‌شود، پس هیچ چیدمانی را تکان نمی‌دهد.
        self._shimmer = anim.Shimmer(
            self.accent_bar,
            width_of=lambda: self.accent_bar.winfo_width(),
            color=lambda: COLORS.get("glow", "#7db2ff"),
        )
        self._shimmer.start()
        self._pulse = anim.Pulse()
        self._update_cash_badge()

    def _build_nav(self):
        """نوار منو: هر گروه راست‌چین؛ گروه‌های چندصفحه‌ای منوی بازشو دارند.

        به‌جای ``pack`` از ``grid`` استفاده می‌شود تا وقتی پنجره باریک است (یا
        اندازهٔ فونت بزرگ شده) منو در چند ردیف بچیند و هیچ دکمه‌ای بیرون از
        صفحه نماند و روی هم نیفتد.
        """
        nav = ttk.Frame(self.root, style="Nav.TFrame")
        nav.pack(fill="x", padx=10, pady=(6, 0))
        self.nav_bar = nav
        self._nav_items = []
        groups = [g for g in NAV_GROUPS
                  if g[0] != "settings" or
                  security.can_access_settings(self.current_user)]
        for group_key, icon, label, children in groups:
            if len(children) == 1:
                key = children[0][0]
                widget = ttk.Button(nav, text=f"{icon}  {label}", style="Nav.TButton",
                                    command=lambda k=key: self.select_tab(k))
            else:
                widget = ttk.Menubutton(nav, text=f"{icon}  {label}  ▾",
                                        style="Nav.TMenubutton")
                menu = tk.Menu(widget, tearoff=0, font=fonts()["base"],
                               bg=COLORS["card"], fg=COLORS["text"],
                               activebackground=COLORS["primary_soft"],
                               activeforeground=COLORS["primary"],
                               selectcolor=COLORS["primary"],
                               bd=1, relief="flat")
                for key, title, _cls in children:
                    menu.add_command(label=title,
                                     command=lambda k=key: self.select_tab(k))
                widget.configure(menu=menu)
                self.nav_menus[group_key] = menu
            self.nav_widgets[group_key] = widget
            self._nav_items.append((group_key, widget))
        nav.bind("<Configure>", self._layout_nav, add="+")
        self.root.after_idle(self._layout_nav)

    def _layout_nav(self, event=None):
        """چیدن منوها در ردیف‌هایی که به عرض پنجره می‌خورند (راست‌به‌چپ)."""
        nav = getattr(self, "nav_bar", None)
        items = getattr(self, "_nav_items", None)
        if nav is None or not items:
            return
        width = None
        if event is not None and getattr(event, "width", 0) > 1:
            width = int(event.width)
        if not width or width <= 1:
            try:
                width = int(nav.winfo_width())
            except tk.TclError:
                width = 0
        if width <= 1:
            # پنجرهٔ هنوز نمایش‌داده‌نشده (یا کوچک‌شده) عرض واقعی ندارد؛ از
            # عرض پنجرهٔ اصلی استفاده می‌شود تا چیدمان از همان ابتدا درست باشد.
            try:
                width = max(int(self.root.winfo_width()),
                            int(self.root.winfo_reqwidth()), 1024)
            except tk.TclError:
                width = 1024
        gap = 6
        widths = []
        for _key, widget in items:
            try:
                widths.append(int(widget.winfo_reqwidth()))
            except tk.TclError:
                widths.append(84)
        # اگر نه عرض پنجره و نه اندازهٔ دکمه‌ها عوض نشده، چیدن دوباره لازم نیست
        # (وگرنه هر بار <Configure> دوباره چیدمان را تغییر می‌داد).
        signature = (width, tuple(widths))
        if getattr(self, "_nav_signature", None) == signature:
            return
        self._nav_signature = signature
        rows, current, used = [], [], 0
        for (key, widget), needed_size in zip(items, widths):
            needed = needed_size + gap
            if current and used + needed > width:
                rows.append(current)
                current, used = [], 0
            current.append((key, widget))
            used += needed
        if current:
            rows.append(current)
        columns = max(len(row) for row in rows)
        for key, widget in items:
            widget.grid_forget()
        for row_index, row in enumerate(rows):
            for position, (_key, widget) in enumerate(row):
                widget.grid(row=row_index, column=columns - 1 - position,
                            sticky="e", padx=(gap, 0), pady=1)
        for column in range(columns):
            nav.grid_columnconfigure(column, weight=1 if column == 0 else 0)
        nav.grid_columnconfigure(columns - 1, weight=0)

    def _build_pages(self):
        """همهٔ صفحه‌ها روی هم در یک خانه می‌نشینند و فقط صفحهٔ فعال بالا می‌آید.

        قبلاً با هر تعویض صفحه، صفحهٔ قبلی از پنجره برداشته و صفحهٔ تازه دوباره
        جای‌گذاری می‌شد؛ ویندوز مجبور بود کل درخت ویجت‌ها را از نو بچیند و رسم
        کند (نزدیک نیم‌ثانیه). حالا فقط ترتیب روی‌هم‌افتادن عوض می‌شود.
        """
        self.body = ttk.Frame(self.root, style="TFrame")
        self.body.pack(fill="both", expand=True, padx=10, pady=(8, 0))
        self.body.grid_rowconfigure(0, weight=1)
        self.body.grid_columnconfigure(0, weight=1)
        factories = {}
        for key, _title, cls in TAB_SPECS:
            if key == "settings" and \
                    not security.can_access_settings(self.current_user):
                continue
            host = ScrollPage(self.body)
            host.grid(row=0, column=0, sticky="nsew")
            self.hosts[key] = host
            factories[key] = (cls, host)
        self.tabs = LazyTabs(self, factories)

    def _on_root_configure(self, event=None):
        """با تغییر اندازهٔ پنجره، چیدمان دکمه‌ها و منو دوباره تنظیم می‌شود."""
        if event is not None and getattr(event, "widget", None) is not self.root:
            return
        if self._wrap_job is not None:
            try:
                self.root.after_cancel(self._wrap_job)
            except tk.TclError:
                pass
        self._wrap_job = self.root.after(220, self._auto_wrap_rows)

    def _auto_wrap_rows(self):
        """ردیف‌های دکمه‌ای که از عرض صفحه بیرون می‌زنند را چندردیفه کن."""
        self._wrap_job = None
        try:
            if not self.root.winfo_exists():
                return
            tab = self.current_tab()
            if tab is None or not tab.winfo_exists():
                return
            autowrap_tree(tab)
        except tk.TclError:
            # ممکن است پنجره در همین لحظه بسته شده باشد؛ بی‌صدا رد می‌شویم.
            pass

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

    # ------------------------------------------------------- ظاهر، ماشین‌حساب
    def _bind_shortcuts(self):
        """کلیدهای میان‌بر: ماشین‌حساب، بزرگ‌نمایی متن، حالت روشن/تیره."""
        for sequence in ("<Control-k>", "<Control-K>", "<Control-F9>"):
            self.root.bind(sequence, lambda e: self.open_calculator())
        for sequence in ("<Control-plus>", "<Control-equal>", "<Control-KP_Add>",
                         "<Control-greater>"):
            self.root.bind(sequence, lambda e: self.zoom_in())
        for sequence in ("<Control-minus>", "<Control-KP_Subtract>"):
            self.root.bind(sequence, lambda e: self.zoom_out())
        self.root.bind("<Control-Key-0>", lambda e: self.zoom_reset())
        self.root.bind("<Control-d>", lambda e: self.toggle_theme_mode())

    def _sync_theme_button(self):
        """آیکون و متن دکمهٔ تم با حالت فعلی هماهنگ می‌شود (در تیره = خورشید)."""
        try:
            dark = theme.mode() == "dark"
            if dark and self._sun_icon:
                self.theme_button.configure(image=self._sun_icon, text="روشن")
            elif self._moon_icon:
                self.theme_button.configure(image=self._moon_icon, text="تیره")
            else:
                self.theme_button.configure(text="☀️" if dark else "🌙")
        except (tk.TclError, AttributeError):
            pass

    def current_theme_mode(self) -> str:
        return theme.mode()

    def current_font_scale(self) -> float:
        return theme.scale()

    def toggle_theme_mode(self):
        self.set_theme_mode("light" if theme.mode() == "dark" else "dark")

    def set_theme_mode(self, value: str, persist: bool = True):
        """تغییر حالت روشن/تیره و اعمال فوری روی همهٔ صفحه‌ها (بدون ریستارت)."""
        old_palette = dict(COLORS)
        old_font = theme.base_font_string()
        theme.set_mode(value)
        self._repaint(theme.color_map_from(old_palette), old_font)
        if persist:
            self.store.set_setting("theme_mode", theme.mode())
        self.set_status("حالت «{}» اعمال شد.".format(
            "تیره" if theme.mode() == "dark" else "روشن"))

    def set_font_scale(self, value: float, persist: bool = True):
        """بزرگ‌نمایی/کوچک‌نمایی متن روی کل برنامه، بدون تغییر چیدمان کارت‌ها."""
        old_font = theme.base_font_string()
        theme.set_scale(value)
        self._repaint({}, old_font)
        if persist:
            self.store.set_setting("ui_scale", f"{theme.scale():g}")
        self.set_status("اندازهٔ متن: {}٪".format(int(round(theme.scale() * 100))))

    def zoom_in(self):
        self.set_font_scale(theme.step_scale(+1))

    def zoom_out(self):
        self.set_font_scale(theme.step_scale(-1))

    def zoom_reset(self):
        self.set_font_scale(1.0)

    def _repaint(self, color_map: dict, old_font: str):
        """بازکشیدن استایل‌ها، کارت‌ها و ویجت‌های tk قدیمی با پالت/اندازهٔ تازه."""
        try:
            apply_theme(self.root)
            self.root.configure(bg=COLORS["bg"])
            # منوهای بازشو (tk.Menu) بیرون از درخت ویجت‌ها هستند و باید صریحاً
            # رنگ تازه بگیرند، وگرنه متن سفید روی پس‌زمینهٔ روشن می‌ماند.
            for menu in getattr(self, "nav_menus", {}).values():
                try:
                    menu.configure(bg=COLORS["card"], fg=COLORS["text"],
                                   activebackground=COLORS["primary_soft"],
                                   activeforeground=COLORS["primary"],
                                   selectcolor=COLORS["primary"],
                                   font=fonts()["base"])
                except tk.TclError:
                    pass
            theme.restyle_legacy(self.root, old_font, color_map=color_map)
            refresh_themed_widgets()
            self._draw_logo_plate()
            self._sync_theme_button()
            self._layout_nav()
            self._update_cash_badge()
            tab = self.current_tab()
            if tab is not None:
                try:
                    tab.refresh()
                    tab._data_epoch = self._data_epoch
                except Exception:
                    pass
        except tk.TclError:
            pass

    def _stop_animations(self):
        """درخشش نوار و ضربان منو را متوقف می‌کند (هنگام بستن یا تغییر تم)."""
        shimmer = getattr(self, "_shimmer", None)
        if shimmer is not None:
            try:
                shimmer.stop()
            except tk.TclError:
                pass
        pulse = getattr(self, "_pulse", None)
        if pulse is not None:
            try:
                pulse.cancel()
            except tk.TclError:
                pass
        anim.cancel_all()

    def open_calculator(self):
        """باز كردن ماشین‌حساب (فرم مستقل؛ چیزی از چیدمان صفحه‌ها را عوض نمی‌کند)."""
        try:
            if self._calculator is not None and self._calculator.winfo_exists():
                self._calculator.deiconify()
                self._calculator.lift()
                self._calculator.focus_force()
                return
        except tk.TclError:
            pass
        self._calculator = CalculatorDialog(self.root, self.fmt)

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

    def _highlight_nav(self, key: str, animate: bool = True):
        active = GROUP_OF_TAB.get(key)
        for group_key, widget in self.nav_widgets.items():
            kind = "TMenubutton" if isinstance(widget, ttk.Menubutton) else "TButton"
            style = f"NavActive.{kind}" if group_key == active else f"Nav.{kind}"
            try:
                widget.configure(style=style)
            except tk.TclError:
                pass
        # درخشش کوتاه روی دکمهٔ تازه‌فعال: نشانهٔ بصری تعویض صفحه، بدون تغییر
        # اندازه یا جابه‌جایی هیچ دکمه‌ای.
        if not animate or active is None:
            return
        widget = self.nav_widgets.get(active)
        pulse = getattr(self, "_pulse", None)
        if widget is None or pulse is None:
            return
        kind = "TMenubutton" if isinstance(widget, ttk.Menubutton) else "TButton"
        pulse.play(widget, f"NavGlow.{kind}", f"NavActive.{kind}")

    def current_tab(self):
        return self.tabs.get(self._nav_var.get())

    def select_tab(self, key: str):
        """صفحهٔ انتخاب‌شده را بالا بیاور؛ بقیه زیر آن پنهان می‌مانند."""
        # اول بررسی دسترسی (صفحهٔ تنظیمات برای ادمین/کاربر اصلاً ساخته نمی‌شود،
        # پس اگر این بررسی بعد از «صفحه وجود ندارد» بیاید هرگز اجرا نمی‌شد).
        if key == "settings" and not security.can_access_settings(self.current_user):
            self.set_status("تنظیمات، پشتیبان‌گیری و دیتابیس فقط برای مدیر اصلی است.")
            return
        if key not in self.hosts:
            return
        # فهرست بازشوی کالا/طرف حساب نباید روی صفحهٔ تازه بماند.
        hide_suggestion_popups()
        self._nav_var.set(key)
        try:
            self.hosts[key].tkraise()
        except tk.TclError:
            pass
        self._highlight_nav(key)
        tab = self.tabs.get(key)
        if tab is not None:
            # فقط اگر داده از آخرین بار عوض شده باشد صفحه دوباره پر می‌شود؛
            # پر کردن دوبارهٔ صفحهٔ پر از جدول، همان چیزی بود که تعویض صفحه را
            # کند می‌کرد.
            if getattr(tab, "_data_epoch", None) != self._data_epoch:
                try:
                    tab.refresh()
                    tab._data_epoch = self._data_epoch
                except Exception as exc:  # نباید برنامه را از کار بیندازد
                    self.set_status(f"خطا در بروزرسانی صفحه: {exc}")
            # بعد از بروزرسانی، عرض دکمه‌ها/متن‌ها عوض می‌شود؛ اگر ردیفی جا نشد
            # به چند ردیف شکسته می‌شود تا هیچ دکمه‌ای فشرده یا نیمه پنهان نماند.
            self.root.after_idle(lambda t=tab: autowrap_tree(t))

    def refresh_all(self):
        """بعد از هر ثبت/حذف: همهٔ صفحه‌ها با داده‌های تازه بازسازی می‌شوند."""
        self.date_label.configure(text=self.fmt.today_label())
        self._update_cash_badge()
        self._data_epoch += 1
        # صفحه‌هایی که هنوز ساخته نشده‌اند، هنگام اولین باز شدن دادهٔ تازه
        # می‌گیرند؛ لازم نیست همین حالا ساخته شوند.
        for key in self.tabs.built_keys():
            tab = self.tabs[key]
            try:
                tab.refresh()
                tab._data_epoch = self._data_epoch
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
        self._stop_animations()
        if getattr(self, "_closing", False):
            return
        self._closing = True
        if getattr(self, "_wrap_job", None) is not None:
            try:
                self.root.after_cancel(self._wrap_job)
            except tk.TclError:
                pass
            self._wrap_job = None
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
