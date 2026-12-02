# -*- coding: utf-8 -*-
"""رابط گرافیکی PySide6 / Qt برای امیرحساب — پنجرهٔ اصلی."""
from __future__ import annotations

import sys
from typing import Any, Dict, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QLayout, QMainWindow, QMenu,
    QPushButton, QStackedWidget, QStatusBar, QVBoxLayout, QWidget,
)

from .. import APP_NAME, VERSION
from ..core import assets, edition, security, sounds
from ..core.lanserver import LanServer, lan_ip, make_token
from ..core.services import Store
from .style import qss
from .widgets import ScrollPage, info, warn, error, confirm, primary_btn
from ..ui.theme import COLORS, Fmt, apply as apply_theme, fonts
from ..ui import theme


class LazyTabs:
    def __init__(self, app, factories):
        self._app = app
        self._factories = dict(factories)
        self._pages = {}
        self._scrolls = {}

    def __getitem__(self, key):
        page = self._pages.get(key)
        if page is None:
            if key not in self._factories:
                raise KeyError(key)
            cls, host = self._factories[key]
            page = cls(host, self._app)
            page_layout = page.layout()
            if page_layout is not None:
                # صفحه نباید زیر حداقل اندازهٔ محتوایش فشرده شود؛ در این حالت
                # نوار اسکرول می‌آید نه اینکه جدول‌ها و کارت‌ها له شوند.
                page_layout.setSizeConstraint(QLayout.SetMinimumSize)
            # هر صفحه داخل یک پوشش اسکرول (ScrollPage) می‌نشیند تا اگر صفحهٔ پرمحتوا از پنجره
            # پهن‌تر شد، بخش سمت راست/چپ آن از دسترس خارج نشود.
            scroll = ScrollPage()
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
            scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
            scroll.setWidget(page)
            self._pages[key] = page
            self._scrolls[key] = scroll
            self._app.stack.addWidget(scroll)
        return page

    def container(self, key):
        """ویجت واقعی داخل QStackedWidget (پوشش اسکرول همان صفحه)."""
        return self._scrolls.get(key)

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    def __contains__(self, key):
        return key in self._factories

    def built_keys(self):
        return list(self._pages)

    def is_built(self, key):
        return key in self._pages


NAV_GROUPS = [
    ("dashboard", "🏠", "داشبورد", [("dashboard", "🏠  داشبورد", None)]),
    ("invoices", "🧾", "فاکتور", [
        ("sale", "🧾  فروش", None),
        ("purchase", "📥  خرید (فاکتور)", None),
        ("returns", "↩️  برگشت از فروش / خرید", None),
        ("history", "🗂  تاریخچهٔ فاکتورها", None),
    ]),
    ("money", "💰", "صندوق", [
        ("till", "💰  صندوق و دریافت از مشتری", None),
        ("cash", "💼  خدمات و هزینه‌ها", None),
        ("cheques", "🧾  چک‌ها و سررسید", None),
    ]),
    ("parties", "👥", "طرف حساب", [("parties", "👥  مشتریان و تأمین‌کنندگان", None)]),
    ("stock", "📦", "انبار", [
        ("inventory", "📦  کالاها", None),
        ("warehouses", "🏬  انبارها", None),
    ]),
    ("reports", "📊", "گزارش‌ها", [("reports", "📈  سود و فروش ماهانه", None)]),
    ("settings", "⚙️", "تنظیمات", [("settings", "⚙️  تنظیمات و پشتیبان", None)]),
]

TAB_CLASSES = {}


def register_tabs():
    global TAB_CLASSES
    from . import (tab_cash, tab_cheques, tab_dashboard, tab_history, tab_inventory,
                   tab_parties, tab_purchase, tab_reports, tab_returns, tab_sale,
                   tab_settings, tab_till, tab_warehouses)
    TAB_CLASSES = {
        "dashboard": tab_dashboard.DashboardTab,
        "sale": tab_sale.SaleTab,
        "purchase": tab_purchase.PurchaseTab,
        "returns": tab_returns.ReturnsTab,
        "history": tab_history.HistoryTab,
        "till": tab_till.TillTab,
        "cash": tab_cash.CashTab,
        "cheques": tab_cheques.ChequesTab,
        "parties": tab_parties.PartiesTab,
        "inventory": tab_inventory.InventoryTab,
        "warehouses": tab_warehouses.WarehouseTab,
        "reports": tab_reports.ReportsTab,
        "settings": tab_settings.SettingsTab,
    }


class QtApp:
    def __init__(self, db_path=None, start_hidden=False, user=None):
        register_tabs()
        self.current_user = dict(user or {"username": "admin", "name": "مدیر اصلی",
                                         "role": "owner"})
        self.store = Store(db_path)
        self.fmt = Fmt(self.store)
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

        self.app = QApplication.instance() or QApplication(sys.argv)
        # راست‌به‌چپ در سطح کل برنامه: همهٔ پنجره‌ها، فهرست‌ها و جداول فارسی
        self.app.setLayoutDirection(Qt.RightToLeft)
        self.root = QMainWindow()
        self.root.setWindowTitle(APP_NAME + (" — نسخهٔ آزمایشی"
                                            if edition.is_demo() else ""))
        self.root.setLayoutDirection(Qt.RightToLeft)
        self.root.setStyleSheet(qss())
        w = 1340
        h = 830
        try:
            screen = self.app.primaryScreen()
            if screen:
                geo = screen.availableGeometry()
                w = max(960, min(1340, geo.width() - 40))
                h = max(560, min(830, geo.height() - 90))
        except Exception:
            pass
        self.root.resize(w, h)

        central = QWidget()
        self.root.setCentralWidget(central)
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # header
        header = QFrame()
        header.setObjectName("header")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(12, 8, 12, 8)
        self.logo_label = QLabel()
        self.logo_label.setToolTip(APP_NAME)
        hl.addWidget(self.logo_label)
        self.update_header_logo()
        self.shop_label = QLabel(self.store.shop_name() or APP_NAME)
        self.shop_label.setObjectName("brand")
        hl.addWidget(self.shop_label)
        self.date_label = QLabel(self.fmt.today_label())
        hl.addWidget(self.date_label)
        account = (self.current_user.get("name") or self.current_user.get("username") or "")
        from ..core import security as _sec
        hl.addWidget(QLabel(f"👤 {account} — {_sec.role_label(self.current_user.get('role'))}"))
        hl.addStretch(1)
        if edition.is_demo():
            state = edition.trial_state()
            badge = QLabel(f"🎁 نسخهٔ آزمایشی — {edition.days_left_text(state)}")
            badge.setToolTip("مهلت آزمایشی از اولین اجرا روی این ویندوز شمرده می‌شود؛ "
                             "پس از پایان آن، برنامه قفل می‌شود.")
            hl.addWidget(badge)
        hl.addWidget(QLabel(f"نسخهٔ {VERSION}"))
        self.cash_var_label = QLabel("")
        hl.addWidget(self.cash_var_label)
        self.calc_button = QPushButton("🧮")
        self.calc_button.clicked.connect(self.open_calculator)
        hl.addWidget(self.calc_button)
        self.theme_button = QPushButton("🌙")
        self.theme_button.clicked.connect(self.toggle_theme_mode)
        hl.addWidget(self.theme_button)
        v.addWidget(header)

        # nav bar
        nav = QFrame()
        nav.setObjectName("navBar")
        navl = QHBoxLayout(nav)
        navl.setContentsMargins(10, 6, 10, 6)
        self.nav_widgets = {}
        groups = [g for g in NAV_GROUPS if g[0] != "settings" or security.can_access_settings(self.current_user)]
        for group_key, icon, label, children in groups:
            if len(children) == 1:
                key = children[0][0]
                btn = QPushButton(f"{icon}  {label}")
                btn.setObjectName("nav")
                btn.setCursor(Qt.PointingHandCursor)
                btn.clicked.connect(lambda checked=False, k=key: self.select_tab(k))
                navl.addWidget(btn)
                self.nav_widgets[group_key] = btn
            else:
                btn = QPushButton(f"{icon}  {label}  ▾")
                btn.setObjectName("nav")
                btn.setCursor(Qt.PointingHandCursor)
                menu = QMenu(btn)
                for key, title, _cls in children:
                    act = menu.addAction(title)
                    act.triggered.connect(lambda checked=False, k=key: self.select_tab(k))
                btn.setMenu(menu)
                navl.addWidget(btn)
                self.nav_widgets[group_key] = btn
        navl.addStretch(1)
        v.addWidget(nav)

        # body / pages
        self.body = QWidget()
        bl = QVBoxLayout(self.body)
        bl.setContentsMargins(10, 8, 10, 0)
        self.stack = QStackedWidget()
        bl.addWidget(self.stack)
        v.addWidget(self.body, 1)

        # status
        self.status_bar = QStatusBar()
        self.root.setStatusBar(self.status_bar)
        self.set_status("به برنامهٔ حسابداری و انبارداری امیر خوش آمدید.")

        self.tabs = None
        self.hosts = {}
        factories = {}
        for key, _title, cls in [(k, t, c) for g in NAV_GROUPS for (k, t, c) in g[3]]:
            if key == "settings" and not security.can_access_settings(self.current_user):
                continue
            host = QWidget()
            self.hosts[key] = host
            factories[key] = (TAB_CLASSES[key], host)
        self.tabs = LazyTabs(self, factories)

        self.lan_server = None
        self._data_epoch = 0
        self._calculator = None

        # load appearance
        self._load_appearance()

        self.root.closeEvent = lambda e: (self.on_close(), e.accept())
        self.select_tab("dashboard")
        self._auto_start_lan()
        self._update_cash_badge()
        self._start_hidden = bool(start_hidden)
        self._update_checker = None
        self._trial_timer = None
        if edition.is_demo():
            self._start_trial_guard()
        if start_hidden:
            self.root.hide()

    def _start_trial_guard(self) -> None:
        """هر نیم ساعت مهلت نسخهٔ آزمایشی بررسی می‌شود.

        برنامه ممکن است چند روز باز بماند؛ پس فقط بررسی هنگام شروع کافی
        نیست و مهلت باید وسط کار هم قفل کند.
        """
        self._trial_timer = QTimer(self.root)
        self._trial_timer.setInterval(30 * 60 * 1000)
        self._trial_timer.timeout.connect(self._check_trial)
        self._trial_timer.start()

    def _check_trial(self) -> None:
        state = edition.trial_state()
        if not state.get("locked"):
            return
        if self._trial_timer is not None:
            self._trial_timer.stop()
        warn(self.root, "مهلت آزمایشی تمام شد", edition.lock_message(state))
        self.on_close()
        self.app.quit()

    def _load_appearance(self):
        pass

    def set_status(self, text):
        self.status_bar.showMessage(text)

    def _update_cash_badge(self):
        try:
            self.cash_var_label.setText(f"صندوق: {self.fmt.money_t(self.store.cash_balance())}")
        except Exception:
            pass

    def current_tab(self):
        key = getattr(self, "_nav_var", "dashboard")
        return self.tabs.get(key) if self.tabs else None

    _nav_var = "dashboard"

    def select_tab(self, key):
        if key == "settings" and not security.can_access_settings(self.current_user):
            self.set_status("تنظیمات، پشتیبان‌گیری و دیتابیس فقط برای مدیر اصلی است.")
            return
        if key not in self.hosts:
            return
        self._nav_var = key
        page = self.tabs[key]
        container = self.tabs.container(key)
        self.stack.setCurrentWidget(container if container is not None else page)
        page.updateGeometry()
        # فوکوس کلید‌ها به فهرست اصلی صفحه برود تا جهت‌نماها همان‌جا کار کنند
        focus_main = getattr(page, "focus_main", None)
        if callable(focus_main):
            try:
                focus_main()
            except Exception:
                pass
        # highlight nav
        active = None
        for gk, icon, label, children in NAV_GROUPS:
            for k, t, c in children:
                if k == key:
                    active = gk
        for gk, w in self.nav_widgets.items():
            w.setObjectName("navActive" if gk == active else "nav")
            w.style().unpolish(w)
            w.style().polish(w)
        tab = self.tabs.get(key)
        if tab is not None:
            if getattr(tab, "_data_epoch", None) != self._data_epoch:
                try:
                    tab.refresh()
                    tab._data_epoch = self._data_epoch
                except Exception as exc:
                    self.set_status(f"خطا در بروزرسانی صفحه: {exc}")
        self._update_cash_badge()

    def refresh_all(self):
        self.date_label.setText(self.fmt.today_label())
        self._update_cash_badge()
        self._data_epoch += 1
        for key in self.tabs.built_keys():
            tab = self.tabs[key]
            try:
                tab.refresh()
                tab._data_epoch = self._data_epoch
            except Exception as exc:
                self.set_status(f"خطا در بروزرسانی صفحهٔ {key}: {exc}")
        self.set_status("اطلاعات بروزرسانی شد.")

    def sell_product(self, product):
        self.select_tab("sale")
        tab = self.tabs.get("sale")
        if product and tab is not None and hasattr(tab, "preset_product"):
            tab.preset_product(product)

    def edit_invoice(self, invoice_id):
        from ..core.services import Store
        invoice = self.store.invoice(int(invoice_id))
        if not invoice:
            return
        key = "sale" if invoice["kind"] == "sell" else "purchase"
        tab = self.tabs[key]
        if getattr(tab, "editing_id", None) and getattr(tab, "editing_id", None) != int(invoice_id):
            if not confirm(self.root, "فاکتور دیگری در حال ویرایش است", "ادامه؟"):
                return
        self.select_tab(key)
        if hasattr(tab, "load_invoice"):
            tab.load_invoice(int(invoice_id))

    def buy_product(self, product):
        self.select_tab("purchase")
        tab = self.tabs.get("purchase")
        if product and tab is not None and hasattr(tab, "preset_product"):
            tab.preset_product(product)

    def show_invoice(self, invoice_id):
        """جزئیات فاکتور: جمع تعداد/ارزش اقلام و جست‌وجوی کالا در همان فاکتور."""
        from .dialogs import InvoiceDetailDialog
        if not self.store.invoice(int(invoice_id)):
            return
        InvoiceDetailDialog(self.root, self.store, self.fmt, int(invoice_id)).exec()

    def update_header_logo(self):
        """لوگوی سربرگ: لوگوی فروشگاه اگر تنظیم شده باشد، وگرنه لوگوی برنامه."""
        pixmap = QPixmap()
        try:
            path = self.store.shop_logo_path()
        except Exception:
            path = None
        if path:
            pixmap = QPixmap(str(path))
        if pixmap.isNull():
            default = assets.logo_png(32)
            if default:
                pixmap = QPixmap(str(default))
        if pixmap.isNull():
            self.logo_label.setPixmap(QPixmap())
            self.logo_label.setText("🧾")
        else:
            self.logo_label.setPixmap(
                pixmap.scaledToHeight(30, Qt.SmoothTransformation))
            self.logo_label.setText("")

    def open_calculator(self):
        from .calculator import CalculatorDialog
        if self._calculator is None:
            self._calculator = CalculatorDialog(self.root, use_fa=self.store.use_fa_digits())
        self._calculator.show()
        self._calculator.raise_()
        self._calculator.activateWindow()

    def toggle_theme_mode(self):
        self.set_theme_mode("light" if theme.mode() == "dark" else "dark")

    def set_theme_mode(self, value, persist=True):
        old = dict(COLORS)
        old_font = theme.base_font_string()
        theme.set_mode(value)
        self.root.setStyleSheet(qss())
        if persist:
            self.store.set_setting("theme_mode", theme.mode())
        self.set_status("حالت «{}» اعمال شد.".format("تیره" if theme.mode() == "dark" else "روشن"))

    def set_font_scale(self, value, persist=True):
        theme.set_scale(value)
        if persist:
            self.store.set_setting("ui_scale", f"{theme.scale():g}")

    def zoom_in(self):
        self.set_font_scale(theme.step_scale(+1))

    def zoom_out(self):
        self.set_font_scale(theme.step_scale(-1))

    def zoom_reset(self):
        self.set_font_scale(1.0)

    def _auto_start_lan(self):
        if str(self.store.setting("lan_enabled", "0")) == "1":
            try:
                self.start_lan()
            except Exception:
                pass

    def start_lan(self, port=None):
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

    def lan_url(self):
        if self.lan_server is not None and self.lan_server.httpd is not None:
            return self.lan_server.URL()
        token = str(self.store.setting("lan_token", "") or "")
        try:
            port = int(self.store.setting("lan_port", "8765") or 8765)
        except ValueError:
            port = 8765
        return f"http://{lan_ip()}:{port}/?t={token}"

    def update_shop_name(self):
        self.shop_label.setText(self.store.shop_name() or APP_NAME)

    def play_startup_sound(self):
        """صدای باز شدن برنامه (اگر در تنظیمات خاموش نشده باشد)."""
        try:
            sounds.play_startup(self.store)
        except Exception:
            pass

    def run(self):
        # برنامه «بزرگ‌شده» باز می‌شود، نه تمام‌صفحهٔ بدون قاب: در حالت تمام‌صفحه
        # نوار عنوان ویندوز پنهان می‌شد و کاربر دکمهٔ کوچک‌کردن، پایین‌فرستادن یا
        # بستن برنامه را نداشت. با maximize همان فضای کاری قبلی هست و دکمه‌های
        # پنجره هم در دسترس‌اند.
        if self._start_hidden:
            self.root.show()
        else:
            self.root.showMaximized()
            # بررسی به‌روزرسانی چند لحظه پس از بالا آمدن پنجره، تا باز شدن
            # برنامه هیچ‌وقت منتظر شبکه نماند.
            QTimer.singleShot(1200, self.check_startup_update)
        self.app.exec()

    def check_startup_update(self) -> None:
        """اگر نسخهٔ تازه‌ای در گیت‌هاب باشد، همان لحظهٔ شروع به کاربر خبر می‌دهد."""
        try:
            from . import update_prompt
            if not update_prompt.enabled():
                return
            self._update_checker = update_prompt.StartupUpdate(self)
            self._update_checker.start()
        except Exception as exc:  # noqa: BLE001 - بررسی آپدیت نباید برنامه را ببندد
            self.set_status(f"بررسی به‌روزرسانی انجام نشد: {exc}")

    def on_close(self):
        try:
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
        self.root.close()

    def quit_app(self):
        self.on_close()
