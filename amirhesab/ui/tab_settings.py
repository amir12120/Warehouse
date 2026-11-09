"""تنظیمات برنامه: مشخصات فروشگاه، نمایش، پشتیبان‌گیری و نگهداری انبار."""

from __future__ import annotations

import datetime as _dt
import os
import queue
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from .. import APP_NAME, VERSION
from ..core import jalali, security, sounds, updater
from ..core.db import (SCHEMA_VERSION, backups_dir, data_dir, data_info_text,
                       inspect_db, list_backups)
from ..core.services import StoreError
from .theme import COLORS, font_status, font_warning, fonts
from .widgets import (Card, Dialog, SortableTree, confirm, error, info, warn,
                      wrap_with)


def _pin_state(report) -> str:
    """آیا رمز ورود در یک فایل پشتیبان/دیتابیس هست؟ (برای نمایش در تأییدیه‌ها)"""
    try:
        return "دارد" if report.get("meta", {}).get(security.KEY_HASH) else "ندارد"
    except Exception:  # noqa: BLE001
        return "نامعلوم"


class SettingsTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt

        self._update_queue: "queue.Queue" = queue.Queue()
        self._update_busy = False
        self._update_info = None

        self._build_shop_card()
        self._build_appearance_card()
        self._build_view_card()
        self._build_users_card()
        self._build_numbering_card()
        self._build_update_card()
        self._build_data_card()
        self._build_autobackup_card()
        self._build_sound_card()
        self._build_lan_card()
        self._build_maintenance_card()
        self.refresh()

    # ------------------------------------------------------------------ ساخت
    def _build_shop_card(self):
        card = Card(self, "مشخصات فروشگاه (روی فاکتور چاپی می‌آید)")
        card.pack(fill="x")
        row = ttk.Frame(card.body, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="نام فروشگاه:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.shop_entry = tk.Entry(row, width=32, justify="right", font=fonts()["base"],
                                   bd=1, relief="solid", highlightthickness=0,
                                   bg=COLORS["input_bg"], fg=COLORS["text"],
                                   insertbackground=COLORS["text"])
        self.shop_entry.pack(side="right", padx=(0, 10), ipady=3)
        ttk.Button(row, text="💾 ذخیره", style="Primary.TButton",
                   command=self.save_shop).pack(side="right")

        # تلفن و نشانی برای سربرگ فاکتور؛ مشتری باید بداند از کجا و با چه
        # شماره‌ای خرید کرده است. هر دو اختیاری‌اند (خالی = چاپ نمی‌شود).
        row2 = ttk.Frame(card.body, style="Card.TFrame")
        row2.pack(fill="x", pady=(8, 0))
        ttk.Label(row2, text="تلفن فروشگاه:", style="Field.TLabel").pack(
            side="right", padx=(0, 6))
        self.phone_entry = tk.Entry(row2, width=18, justify="right",
                                    font=fonts()["base"], bd=1, relief="solid",
                                    highlightthickness=0, bg=COLORS["input_bg"],
                                    fg=COLORS["text"],
                                    insertbackground=COLORS["text"])
        self.phone_entry.pack(side="right", padx=(0, 14), ipady=3)
        ttk.Label(row2, text="نشانی:", style="Field.TLabel").pack(
            side="right", padx=(0, 6))
        self.address_entry = tk.Entry(row2, width=36, justify="right",
                                      font=fonts()["base"], bd=1, relief="solid",
                                      highlightthickness=0, bg=COLORS["input_bg"],
                                      fg=COLORS["text"],
                                      insertbackground=COLORS["text"])
        self.address_entry.pack(side="right", ipady=3)
        ttk.Button(row2, text="💾 ذخیره", style="Primary.TButton",
                   command=self.save_shop).pack(side="right", padx=(0, 10))

    def _build_appearance_card(self):
        """حالت رنگ و بزرگ‌نمایی متن — روی نمایشگرهای کوچک و چشم‌های خسته.

        تغییرها همان لحظه اعمال می‌شوند و در فایل اطلاعات ذخیره می‌گردند تا با
        دفعهٔ بعد باز شدن برنامه هم باقی بمانند.
        """
        card = Card(self, "ظاهر برنامه (حالت تیره و بزرگ‌نمایی متن)")
        card.pack(fill="x", pady=(10, 0))
        body = card.body

        row = ttk.Frame(body, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="حالت رنگی:", style="Field.TLabel").pack(side="right",
                                                                       padx=(0, 6))
        self.theme_var = tk.StringVar(value="روشن")
        self.theme_combo = ttk.Combobox(row, textvariable=self.theme_var, state="readonly",
                                        width=10, justify="right",
                                        values=["روشن", "تیره"])
        self.theme_combo.pack(side="right", padx=(0, 18))
        self.theme_combo.bind("<<ComboboxSelected>>", lambda e: self._theme_changed())

        ttk.Label(row, text="اندازهٔ متن:", style="Field.TLabel").pack(side="right",
                                                                        padx=(0, 6))
        self.scale_var = tk.StringVar(value="معمولی (۱۰۰٪)")
        self.scale_combo = ttk.Combobox(row, textvariable=self.scale_var, state="readonly",
                                        width=16, justify="right",
                                        values=[label for _value, label in self._scale_choices()])
        self.scale_combo.pack(side="right", padx=(0, 12))
        self.scale_combo.bind("<<ComboboxSelected>>", lambda e: self._scale_changed())
        ttk.Button(row, text="بازگشت به پیش‌فرض", style="Ghost.TButton",
                   command=self.reset_appearance).pack(side="right", padx=(0, 8))

        ttk.Label(body,
                  text=("با Ctrl+Plus و Ctrl+Minus هم می‌توانی متن را بزرگ و کوچک کنی و "
                        "با Ctrl+D حالت تیره را عوض کنی. همهٔ صفحه‌ها با هماهنگی تغییر "
                        "می‌کنند و دکمه‌ها بیرون از کادر نمی‌افتند."),
                  style="CardMuted.TLabel", justify="right", wraplength=880
                  ).pack(anchor="e", pady=(8, 0))
        self.appearance_note = ttk.Label(body, text="", style="CardMuted.TLabel",
                                         justify="right", wraplength=880)
        self.appearance_note.pack(anchor="e")

    # ----------------------------------------------------- گزینه‌های ظاهر
    @staticmethod
    def _scale_choices():
        return ((0.85, "کوچک (۸۵٪)"), (1.0, "معمولی (۱۰۰٪)"),
                (1.15, "بزرگ (۱۱۵٪)"), (1.3, "خیلی بزرگ (۱۳۰٪)"),
                (1.5, "بزرگ‌ترین (۱۵۰٪)"))

    def _refresh_appearance(self):
        """کمبوهای تم و اندازهٔ متن با وضعیت واقعیِ برنامه هماهنگ می‌شوند.

        حالت رنگی از خودِ تم زنده خوانده می‌شود، نه فقط از مقدار ذخیره‌شده؛
        وگرنه اگر تم با میان‌بر (Ctrl+D) یا از جای دیگری عوض شود، کمبو مقدار
        قدیمی نشان می‌دهد.
        """
        try:
            from . import theme as _theme
            dark = _theme.mode() == "dark"
        except Exception:  # noqa: BLE001 - نبود تم نباید صفحه را بشکند
            dark = str(self.store.setting("theme_mode", "light")) == "dark"
        self.theme_var.set("تیره" if dark else "روشن")
        current = float(self.app.current_font_scale() or 1.0)
        label = next((l for value, l in self._scale_choices()
                      if abs(value - current) < 0.001), None)
        if label is None:
            label = f"سفارشی ({int(round(current * 100))}٪)"
        self.scale_var.set(label)
        if hasattr(self, "appearance_note"):
            self.appearance_note.configure(
                text=f"وضعیت فعلی: حالت {'تیره' if dark else 'روشن'} • "
                     f"اندازهٔ متن {int(round(current * 100))}٪")

    def _theme_changed(self):
        mode = "dark" if self.theme_var.get() == "تیره" else "light"
        self.app.set_theme_mode(mode)
        self.refresh()

    def _scale_changed(self):
        choices = dict(self._scale_choices())
        label = self.scale_var.get()
        value = next((v for v, l in self._scale_choices() if l == label), 1.0)
        self.app.set_font_scale(value)
        self.refresh()

    def reset_appearance(self):
        self.app.set_theme_mode("light")
        self.app.set_font_scale(1.0)
        self.refresh()
        info(self, "انجام شد", "حالت روشن و اندازهٔ متن معمولی برگشت.")

    def _build_view_card(self):
        card = Card(self, "نمایش و هشدارها")
        card.pack(fill="x", pady=(10, 0))
        row = ttk.Frame(card.body, style="Card.TFrame")
        row.pack(fill="x")

        self.fa_var = tk.BooleanVar(value=self.store.use_fa_digits())
        ttk.Checkbutton(row, text="نمایش اعداد به فارسی (۱۲۳)",
                        variable=self.fa_var, command=self.save_view).pack(side="right",
                                                                          padx=(0, 20))
        ttk.Label(row, text="هشدار کم‌موجودی وقتی موجودی کمتر یا مساوی:",
                  style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.low_entry = tk.Entry(row, width=6, justify="center", font=fonts()["base"],
                                  bd=1, relief="solid", highlightthickness=0, bg="white")
        self.low_entry.pack(side="right", ipady=3)
        ttk.Button(row, text="ذخیره", command=self.save_view).pack(side="right", padx=8)

    def _build_users_card(self):
        card = Card(self, "کاربران برنامه (ورود با نام کاربری و رمز)")
        card.pack(fill="x", pady=(10, 0))
        body = card.body
        self.users_label = wrap_with(
            ttk.Label(body, text="", style="CardMuted.TLabel", justify="right",
                      wraplength=900), card.canvas)
        self.users_label.pack(anchor="e", pady=(0, 8))
        row = ttk.Frame(body, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Button(row, text="➕ کاربر جدید", style="Primary.TButton",
                   command=self.add_user).pack(side="right")
        ttk.Button(row, text="✏️ ویرایش", command=self.edit_user).pack(side="right", padx=6)
        ttk.Button(row, text="🔑 تغییر رمز",
                   command=self.change_user_password).pack(side="right")
        ttk.Button(row, text="⛔ غیرفعال / فعال",
                   command=self.toggle_user_active).pack(side="right", padx=6)
        self.users_tree = SortableTree(body, columns=[
            {"key": "username", "title": "نام کاربری", "width": 150, "anchor": "e"},
            {"key": "name", "title": "نام", "width": 160, "anchor": "e"},
            {"key": "role", "title": "نقش", "width": 110, "anchor": "center"},
            {"key": "status", "title": "وضعیت", "width": 90, "anchor": "center"},
            {"key": "last", "title": "آخرین ورود", "width": 110, "anchor": "center"},
        ], height=4)
        self.users_tree.pack(fill="x", pady=(6, 0))

    def _build_numbering_card(self):
        card = Card(self, "شمارهٔ خودکار اسناد")
        card.pack(fill="x", pady=(10, 0))
        self.number_label = wrap_with(
            ttk.Label(card.body, text="", style="CardMuted.TLabel",
                      justify="right", wraplength=900), card.canvas)
        self.number_label.pack(anchor="e")

    def _build_data_card(self):
        card = Card(self, "داده‌ها و پشتیبان‌گیری")
        card.pack(fill="x", pady=(10, 0))
        body = card.body

        self.path_label = wrap_with(
            ttk.Label(body, text="", style="CardMuted.TLabel", justify="right",
                      wraplength=900), card.canvas)
        self.path_label.pack(anchor="e", pady=(0, 8))

        row = ttk.Frame(body, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Button(row, text="📂 باز کردن پوشهٔ داده",
                   command=self.open_folder).pack(side="right")
        ttk.Button(row, text="⬇️ دانلود دیتابیس", style="Primary.TButton",
                   command=self.download_database).pack(side="right", padx=6)
        ttk.Button(row, text="⬆️ آپلود دیتابیس",
                   command=self.upload_database).pack(side="right")
        ttk.Button(row, text="♻️ بازگردانی از پشتیبان",
                   command=self.restore_backup).pack(side="right", padx=6)

        row2 = ttk.Frame(body, style="Card.TFrame")
        row2.pack(fill="x", pady=(8, 0))
        ttk.Button(row2, text="🛡 پشتیبان قبل از به‌روزرسانی برنامه",
                   command=self.backup_before_update).pack(side="right")
        ttk.Button(row2, text="↺ تنظیمات پیش‌فرض",
                   style="Ghost.TButton", command=self.reset_to_defaults).pack(
            side="right", padx=6)
        ttk.Button(row2, text="⬇️ خروجی CSV انبار",
                   command=self.export_inventory).pack(side="left")
        ttk.Button(row2, text="⬇️ خروجی CSV فروش‌ها",
                   command=self.export_sales).pack(side="left", padx=6)

        self.backup_label = wrap_with(
            ttk.Label(body, text="", style="CardMuted.TLabel", justify="right",
                      wraplength=900), card.canvas)
        self.backup_label.pack(anchor="e", pady=(8, 0))

    def _build_autobackup_card(self):
        card = Card(self, "پشتیبان خودکار هنگام بستن برنامه")
        card.pack(fill="x", pady=(10, 0))
        body = card.body
        self.auto_backup_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(body, text="بعد از هر بار بستن برنامه، یک نسخهٔ پشتیبان ذخیره شود",
                        variable=self.auto_backup_var,
                        command=self.save_auto_backup).pack(anchor="e")

        row = ttk.Frame(body, style="Card.TFrame")
        row.pack(fill="x", pady=(8, 0))
        ttk.Label(row, text="مسیر ذخیره:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.backup_dir_var = tk.StringVar(value="")
        entry = tk.Entry(row, textvariable=self.backup_dir_var, justify="left",
                         font=fonts()["base"], bd=1, relief="solid",
                         highlightthickness=0, bg="white")
        entry.pack(side="right", fill="x", expand=True, padx=(0, 8), ipady=3)
        ttk.Button(row, text="📁 انتخاب پوشه",
                   command=self.choose_backup_dir).pack(side="right")
        ttk.Button(row, text="💾 ذخیره مسیر", style="Primary.TButton",
                   command=self.save_auto_backup).pack(side="right", padx=6)

        row2 = ttk.Frame(body, style="Card.TFrame")
        row2.pack(fill="x", pady=(8, 0))
        ttk.Button(row2, text="🛡 همین حالا پشتیبان بگیر",
                   command=self.backup_auto_now).pack(side="right")
        ttk.Button(row2, text="📂 باز کردن پوشهٔ پشتیبان",
                   command=self.open_backup_folder).pack(side="right", padx=6)
        self.auto_backup_label = ttk.Label(body, text="", style="CardMuted.TLabel",
                                           justify="right", wraplength=980)
        self.auto_backup_label.pack(anchor="e", fill="x", pady=(8, 0))
        ttk.Label(body, text=("نام فایل خودکار با تاریخ شمسی و ساعت ۲۴ساعته ساخته می‌شود؛ "
                              "مثلاً AmirHesab-backup-1405-08-09-23-59.db تا آخرین بکاپ "
                              "به‌راحتی در پوشه پیدا شود. اگر مسیر خالی باشد، پوشهٔ "
                              "پیش‌فرض پشتیبان‌ها استفاده می‌شود."),
                  style="CardMuted.TLabel", justify="right").pack(anchor="e", fill="x",
                                                                 pady=(4, 0))

    def _build_sound_card(self):
        card = Card(self, "صداهای برنامه")
        card.pack(fill="x", pady=(10, 0))
        row = ttk.Frame(card.body, style="Card.TFrame")
        row.pack(fill="x")
        self.sound_start_var = tk.BooleanVar(value=True)
        self.sound_stop_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(row, text="صدای روشن شدن (بعد از وارد کردن رمز)",
                        variable=self.sound_start_var,
                        command=self.save_sound_settings).pack(side="right", padx=(0, 18))
        ttk.Checkbutton(row, text="صدای خاموش شدن (هنگام بستن برنامه)",
                        variable=self.sound_stop_var,
                        command=self.save_sound_settings).pack(side="right", padx=(0, 18))
        ttk.Button(row, text="▶ آزمایش صدای روشن",
                   command=lambda: sounds.play_test(self.store, "startup")).pack(side="left")
        ttk.Button(row, text="▶ آزمایش صدای خاموش",
                   command=lambda: sounds.play_test(self.store, "shutdown")).pack(
            side="left", padx=6)

    def _build_lan_card(self):
        card = Card(self, "نمایش موبایلی روی شبکهٔ محلی (دیدن فروش از گوشی)")
        card.pack(fill="x", pady=(10, 0))
        body = card.body
        row = ttk.Frame(body, style="Card.TFrame")
        row.pack(fill="x")
        self.lan_enabled_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text="فعال باشد", variable=self.lan_enabled_var,
                        command=self.toggle_lan).pack(side="right", padx=(0, 16))
        ttk.Label(row, text="پورت:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.lan_port_entry = tk.Entry(row, width=8, justify="center",
                                       font=fonts()["base"], bd=1, relief="solid",
                                       highlightthickness=0, bg="white")
        self.lan_port_entry.pack(side="right", padx=(0, 14), ipady=3)
        ttk.Button(row, text="🔄 راه‌اندازی", command=self.start_lan).pack(side="right")
        ttk.Button(row, text="⏹ خاموش", command=self.stop_lan).pack(side="right", padx=6)
        ttk.Button(row, text="📋 کپی لینک", command=self.copy_lan_link).pack(side="left")
        ttk.Button(row, text="🌐 باز کردن در این رایانه",
                   command=self.open_lan_link).pack(side="left", padx=6)

        self.lan_link_label = ttk.Label(body, text="", style="Money.TLabel",
                                        justify="right", wraplength=1000)
        self.lan_link_label.pack(anchor="e", fill="x", pady=(8, 0))
        ttk.Label(body, text=("گوشی و این رایانه باید به یک وای‌فای وصل باشند؛ لینک را در "
                              "مرورگر گوشی باز کن. این صفحه فقط خواندنی است و با بستن "
                              "برنامه خاموش می‌شود. برای نگه‌داری نسخهٔ ابری، پوشهٔ پشتیبان "
                              "خودکار را داخل OneDrive یا Google Drive بگذار تا نسخهٔ "
                              "تاریخ‌دار به ابر هم برود."),
                  style="CardMuted.TLabel", justify="right").pack(anchor="e", fill="x",
                                                                 pady=(4, 0))

    def toggle_lan(self):
        if self.lan_enabled_var.get():
            self.start_lan()
        else:
            self.stop_lan()

    def start_lan(self):
        try:
            port = int(self.lan_port_entry.get().strip() or 8765)
        except ValueError:
            warn(self, "پورت نامعتبر", "شمارهٔ پورت باید عدد باشد (مثلاً 8765).")
            return
        server = self.app.start_lan(port)
        if server is None:
            self.lan_enabled_var.set(False)
            error(self, "نمایش موبایلی شروع نشد",
                  "پورت " + str(port) + " آزاد نیست یا دسترسی شبکه ممکن نشد.\n"
                  "پورت دیگری (مثلاً 8899) را امتحان کن.")
            self._refresh_lan()
            return
        self._refresh_lan()
        info(self, "نمایش موبایلی فعال شد",
             "لینک را در مرورگر گوشی باز کن (گوشی و رایانه روی یک وای‌فای):\n\n"
             + server.URL())

    def stop_lan(self):
        self.app.stop_lan()
        self.lan_enabled_var.set(False)
        self._refresh_lan()

    def copy_lan_link(self):
        url = self.app.lan_url()
        try:
            self.clipboard_clear()
            self.clipboard_append(url)
        except Exception:
            pass
        info(self, "لینک کپی شد", "لینک نمایش موبایلی در حافظه کپی شد:\n\n" + url)

    def open_lan_link(self):
        import webbrowser
        url = self.app.lan_url()
        try:
            webbrowser.open(url)
        except Exception as exc:  # noqa: BLE001
            warn(self, "باز نشد", f"مرورگر باز نشد: {exc}\n\n{url}")

    def _refresh_lan(self):
        active = (self.app.lan_server is not None
                  and self.app.lan_server.httpd is not None)
        self.lan_enabled_var.set(active)
        try:
            self.lan_port_entry.delete(0, "end")
            self.lan_port_entry.insert(0, str(self.app.lan_server.port if active else
                                             self.store.setting("lan_port", "8765")))
        except Exception:
            pass
        if active:
            self.lan_link_label.configure(
                text="فعال — لینک گوشی: " + self.app.lan_url(),
                foreground=COLORS["ok"])
        else:
            self.lan_link_label.configure(
                text="خاموش — برای دیدن فروش از گوشی، «فعال باشد» را بزن.",
                foreground=COLORS["muted"])

    def _build_maintenance_card(self):
        card = Card(self, "نگهداری")
        card.pack(fill="x", pady=(10, 0))
        row = ttk.Frame(card.body, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Button(row, text="🛠 بازسازی محاسبات انبار (موجودی و میانگین قیمت)",
                   command=self.recalc).pack(side="right")
        ttk.Button(row, text="🔍 بررسی سلامت فایل اطلاعات",
                   command=self.check_data).pack(side="right", padx=6)
        self.recalc_label = ttk.Label(card.body, text="", style="CardMuted.TLabel",
                                      justify="right")
        self.recalc_label.pack(anchor="e", pady=(8, 0))
        self.migration_label = ttk.Label(card.body, text="", style="CardMuted.TLabel",
                                        justify="right")
        self.migration_label.pack(anchor="e", pady=(4, 0))

    def _build_update_card(self):
        card = Card(self, "درباره و به‌روزرسانی برنامه")
        card.pack(fill="x", pady=(10, 0))
        body = card.body
        self.about_label = ttk.Label(body, text="", style="CardMuted.TLabel",
                                     justify="right", wraplength=980)
        self.about_label.pack(anchor="e", fill="x")

        action = ttk.Frame(body, style="Card.TFrame")
        action.pack(fill="x", pady=(8, 0))
        self.update_button = ttk.Button(
            action, text="⬆️ بررسی و به‌روزرسانی", style="Primary.TButton",
            command=self.start_update)
        self.update_button.pack(side="right")
        ttk.Button(action, text="🌐 صفحهٔ دانلود در گیت‌هاب",
                   command=self.open_download_page).pack(side="right", padx=(0, 8))
        self.update_status = ttk.Label(action, text="", style="CardMuted.TLabel",
                                       justify="right")
        self.update_status.pack(side="right", padx=(0, 14))

    # -------------------------------------------------------- به‌روزرسانی
    def open_download_page(self):
        """اگر دانلود خودکار ممکن نشد، کاربر به صفحهٔ رسمی نسخه‌ها می‌رود."""
        import webbrowser
        try:
            webbrowser.open(updater.RELEASES_PAGE)
        except Exception as exc:
            warn(self, "باز نشد", f"مرورگر باز نشد: {exc}\n\n{updater.RELEASES_PAGE}")

    def start_update(self):
        """دکمهٔ به‌روزرسانی: بررسی، دانلود، پشتیبان و نصب را خودکار انجام می‌دهد."""
        if self._update_busy:
            return
        self._update_busy = True
        self.update_button.configure(state="disabled", text="… در حال بررسی")
        self.update_status.configure(text="در حال بررسی نسخهٔ جدید در گیت‌هاب…",
                                     foreground=COLORS["muted"])
        threading.Thread(target=self._check_worker, daemon=True).start()
        self.after(120, self._poll_update)

    def _check_worker(self):
        try:
            self._update_queue.put(("checked", updater.fetch_latest()))
        except Exception as exc:              # noqa: BLE001 - برای نمایش به کاربر
            self._update_queue.put(("error", exc))

    def _download_worker(self, info):
        try:
            name = updater.SETUP_NAME.format(
                version=updater.version_text(info["version"]))
            dest = Path(tempfile.gettempdir()) / "AmirHesabUpdate" / name
            updater.download(
                info["url"], dest, expected_size=int(info.get("size") or 0),
                asset_id=int(info.get("asset_id") or 0),
                progress=lambda done, total: self._update_queue.put(
                    ("progress", (done, total))))
            self._update_queue.put(("downloaded", (info, dest)))
        except Exception as exc:              # noqa: BLE001
            self._update_queue.put(("error", exc))

    def _poll_update(self):
        try:
            while True:
                kind, payload = self._update_queue.get_nowait()
                self._handle_update_event(kind, payload)
        except queue.Empty:
            pass
        if self._update_busy:
            self.after(120, self._poll_update)

    def _finish_update(self, text: str, color: str | None = None):
        self._update_busy = False
        self.update_button.configure(state="normal", text="⬆️ بررسی و به‌روزرسانی")
        self.update_status.configure(text=text, foreground=color or COLORS["muted"])

    def _handle_update_event(self, kind: str, payload):
        if kind == "error":
            self._finish_update("بررسی/دانلود به‌روزرسانی انجام نشد.", COLORS["bad"])
            error(self, "به‌روزرسانی انجام نشد", str(payload))
            return
        if kind == "progress":
            done, total = payload
            if total:
                percent = min(99, int(done * 100 / max(total, 1)))
                self.update_status.configure(
                    text=(f"در حال دانلود نسخهٔ {updater.version_text(self._update_info['version'])}"
                          f" — {self.fmt.qty(percent)}٪"))
            else:
                self.update_status.configure(
                    text=(f"در حال دانلود — {self.fmt.qty(done // 1024)} کیلوبایت"))
            return
        if kind == "checked":
            release = payload
            if not updater.is_newer(release["version"], VERSION):
                self._finish_update(
                    f"نسخهٔ شما به‌روز است ({VERSION}).", COLORS["ok"])
                info(self, "به‌روز هستید",
                     f"نسخهٔ نصب‌شدهٔ برنامه ({VERSION}) آخرین نسخه است؛ "
                     "کار دیگری لازم نیست.")
                return
            self._update_info = release
            notes = updater.install_notes(release.get("notes") or "")
            message = (f"نسخهٔ جدید {updater.version_text(release['version'])} موجود است.\n"
                       f"نسخهٔ فعلی شما: {VERSION}\n\n"
                       + ((notes + "\n\n") if notes else "")
                       + "اطلاعات فروشگاه شما بیرون از پوشهٔ برنامه است و قبل از نصب "
                         "هم یک پشتیبان گرفته می‌شود؛ پس پاک نمی‌شود.\n\n"
                         "دانلود و نصب خودکار انجام شود؟")
            if not confirm(self, "نسخهٔ جدید موجود است", message,
                           ok_text="بله، به‌روزرسانی کن"):
                self._finish_update("به‌روزرسانی به‌خواست شما لغو شد.")
                return
            self.update_status.configure(text="در حال دانلود بستهٔ نصب…")
            threading.Thread(target=self._download_worker, args=(release,),
                             daemon=True).start()
            return
        if kind == "downloaded":
            release, zip_path = payload
            self.update_status.configure(text="گرفتن پشتیبان و آماده‌سازی نصب…")
            try:
                backup = updater.backup_before_update(self.store, release["version"])
                prepared = updater.prepare_update(zip_path, release["version"])
                if not updater.is_frozen():
                    self._finish_update(
                        "بسته دانلود و بررسی شد؛ نصب خودکار فقط در نسخهٔ نصب‌شده "
                        "انجام می‌شود.", COLORS["warn"])
                    info(self, "بستهٔ به‌روزرسانی آماده است",
                         "این اجرا از سورس است، پس فایل‌ها عوض نشدند. بستهٔ رسمی در "
                         "پوشهٔ موقت دانلود و سالم تشخیص داده شد.\n\n"
                         f"پشتیبان: {backup}\n{zip_path}")
                    return
                updater.launch_helper(prepared)
            except Exception as exc:          # noqa: BLE001
                self._finish_update("آماده‌سازی نصب انجام نشد.", COLORS["bad"])
                error(self, "نصب انجام نشد", str(exc))
                return
            self._finish_update(
                "نسخهٔ جدید نصب می‌شود و برنامه دوباره باز می‌شود…", COLORS["ok"])
            version = updater.version_text(release["version"])
            info(self, "آمادهٔ نصب",
                 f"نسخهٔ {version} دانلود شد و از اطلاعات شما پشتیبان گرفته شد:\n"
                 f"{backup}\n\n"
                 "برنامه بسته می‌شود، نسخهٔ جدید نصب می‌شود و خودکار باز می‌شود. "
                 "این کار چند ثانیه طول می‌کشد؛ لطفاً برنامه را دستی باز نکنید.")
            self.after(800, self.app.quit_app)
            return
        self._finish_update("وضعیت نامشخص در به‌روزرسانی.", COLORS["warn"])

    # ------------------------------------------------------------------ کارها
    def save_shop(self):
        name = self.shop_entry.get().strip()
        self.store.set_setting("shop_name", name)
        self.store.set_setting("shop_phone", self.phone_entry.get().strip())
        self.store.set_setting("shop_address", self.address_entry.get().strip())
        self.app.update_shop_name()
        info(self, "ذخیره شد",
             "نام، تلفن و نشانی فروشگاه ذخیره شد و از این پس روی فاکتور چاپی می‌آید.")

    def save_auto_backup(self):
        path = self.backup_dir_var.get().strip()
        if path:
            try:
                Path(path).mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                error(self, "مسیر نامعتبر", f"این پوشه ساخته نشد:\n{exc}")
                return
        self.store.set_setting("backup_on_close",
                               "1" if self.auto_backup_var.get() else "0")
        self.store.set_setting("backup_dir", path)
        self.refresh()
        info(self, "ذخیره شد",
             "پشتیبان خودکار هنگام بستن برنامه "
             + ("فعال شد." if self.auto_backup_var.get() else "خاموش شد.")
             + f"\nمسیر: {path or self.store.backup_folder()}")

    def choose_backup_dir(self):
        folder = filedialog.askdirectory(
            parent=self, title="انتخاب پوشهٔ ذخیرهٔ پشتیبان خودکار",
            initialdir=self.backup_dir_var.get() or str(self.store.backup_folder()))
        if folder:
            self.backup_dir_var.set(folder)
            self.save_auto_backup()

    def open_backup_folder(self):
        path = self.store.backup_folder()
        try:
            path.mkdir(parents=True, exist_ok=True)
            if sys.platform.startswith("win"):
                os.startfile(str(path))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception as exc:
            warn(self, "باز نشد", f"پوشه باز نشد: {exc}\nمسیر: {path}")

    def backup_auto_now(self):
        try:
            target = self.store.backup_on_close(force=True)
        except Exception as exc:  # noqa: BLE001
            error(self, "پشتیبان‌گیری نشد", str(exc))
            return
        self.refresh()
        info(self, "پشتیبان گرفته شد",
             f"نسخهٔ پشتیبان با نام تاریخ‌دار ذخیره شد:\n{target}")

    def save_sound_settings(self):
        self.store.set_setting("sound_startup",
                               "1" if self.sound_start_var.get() else "0")
        self.store.set_setting("sound_shutdown",
                               "1" if self.sound_stop_var.get() else "0")

    def save_view(self):
        self.store.set_setting("fa_digits", "1" if self.fa_var.get() else "0")
        try:
            low = max(0, int(self.low_entry.get() or 0))
        except ValueError:
            low = 2
        self.store.set_setting("low_stock", str(low))
        self.app.refresh_all()

    # ------------------------------------------------------------------ کاربران
    def _selected_user(self):
        selection = self.users_tree.tree.selection()
        if not selection:
            return None
        return self.store.user(int(selection[0]))

    def add_user(self):
        dialog = UserDialog(self, self.store, mode="add")
        if dialog.show():
            self.refresh()
            info(self, "کاربر ساخته شد",
                 "کاربر تازه می‌تواند با نام کاربری و رمز خودش وارد شود.\n\n"
                 "ادمین و کاربر به تنظیمات، دیتابیس و مدیریت کاربران دسترسی ندارند.")

    def edit_user(self):
        user = self._selected_user()
        if not user:
            warn(self, "کاربری انتخاب نشده", "اول یک کاربر را در جدول انتخاب کنید.")
            return
        if user.get("role") == "owner":
            warn(self, "مدیر اصلی", "حساب مدیر اصلی از این فرم تغییر نمی‌کند.")
            return
        dialog = UserDialog(self, self.store, user=user, mode="edit")
        if dialog.show():
            self.refresh()

    def change_user_password(self):
        user = self._selected_user()
        if not user:
            warn(self, "کاربری انتخاب نشده", "اول یک کاربر را در جدول انتخاب کنید.")
            return
        dialog = UserDialog(self, self.store, user=user, mode="password")
        if dialog.show():
            self.refresh()
            info(self, "رمز عوض شد", f"رمز کاربر «{user['username']}» تغییر کرد.")

    def toggle_user_active(self):
        user = self._selected_user()
        if not user:
            warn(self, "کاربری انتخاب نشده", "اول یک کاربر را در جدول انتخاب کنید.")
            return
        if user.get("role") == "owner":
            warn(self, "مدیر اصلی", "حساب مدیر اصلی غیرفعال نمی‌شود.")
            return
        target = not bool(user.get("active"))
        if not target and not confirm(
                self, "غیرفعال کردن کاربر",
                f"کاربر «{user['username']}» دیگر نتواند وارد شود؟"):
            return
        try:
            self.store.update_user(int(user["id"]), active=target)
        except StoreError as exc:
            error(self, "انجام نشد", str(exc))
            return
        self.refresh()

    def _refresh_users(self):
        users = self.store.users(include_inactive=True)
        self.users_tree.set_rows([
            {
                "__iid": str(u["id"]),
                "username": u["username"],
                "name": u.get("name") or "—",
                "role": u.get("role_label") or security.role_label(u.get("role")),
                "status": "فعال" if int(u.get("active") or 0) else "غیرفعال",
                "last": self.fmt.date(u["last_login"]) if u.get("last_login") else "—",
                "__tags": () if int(u.get("active") or 0) else ("off",),
            }
            for u in users
        ])
        owners = sum(1 for u in users if u.get("role") == "owner")
        self.users_tree.tree.tag_configure("off", foreground=COLORS["muted"])
        self.users_label.configure(
            text=(f"{self.fmt.qty(len(users))} کاربر — {self.fmt.qty(owners)} مدیر اصلی.\n"
                  "فقط مدیر اصلی به تنظیمات، دیتابیس و مدیریت کاربران دسترسی دارد؛ "
                  "ادمین و کاربر فقط بخش‌های فروش، خرید، انبار، طرف حساب و گزارش‌ها "
                  "را می‌بینند."))

    def open_folder(self):
        path = str(data_dir())
        try:
            if sys.platform.startswith("win"):
                os.startfile(path)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception as exc:
            warn(self, "باز نشد", f"پوشه باز نشد: {exc}\nمسیر: {path}")

    def download_database(self):
        """دانلود یک نسخهٔ سالم از فایل دیتابیس (برای نگه‌داری یا انتقال)."""
        default_name = "amirhesab-" + jalali.format_j(
            *jalali.today(), fa=False).replace("/", "-") + ".db"
        path = filedialog.asksaveasfilename(
            parent=self, title="دانلود دیتابیس برنامه", defaultextension=".db",
            initialfile=default_name,
            filetypes=[("پایگاه‌دادهٔ برنامه", "*.db"), ("همهٔ فایل‌ها", "*.*")])
        if not path:
            return
        try:
            self.store.backup_to(path)
        except Exception as exc:  # noqa: BLE001
            error(self, "دانلود نشد", str(exc))
            return
        try:
            size = Path(path).stat().st_size / 1024
            size_text = f"{size:,.0f} کیلوبایت"
        except OSError:
            size_text = "—"
        info(self, "دیتابیس دانلود شد",
             f"یک نسخهٔ کامل و سالم از اطلاعات ذخیره شد:\n{path}\n\n"
             f"حجم: {size_text}\n"
             "همهٔ کالاها، فاکتورها و اسناد، طرف حساب‌ها، صندوق، انبارها، تنظیمات "
             "و رمز ورود برنامه در همین یک فایل هستند.\n"
             "این فایل را هر جا نگه داری، با دکمهٔ «آپلود دیتابیس» قابل بازگردانی است "
             "(حتی روی یک ویندوز تازه).")

    def upload_database(self):
        """آپلود فایل دیتابیس، بررسی سلامت و جایگزینی اطلاعات فعلی."""
        path = filedialog.askopenfilename(
            parent=self, title="انتخاب فایل دیتابیس برای آپلود",
            filetypes=[("پایگاه‌دادهٔ برنامه", "*.db"), ("همهٔ فایل‌ها", "*.*")])
        if not path:
            return
        source = Path(path)
        if source.suffix.lower() != ".db":
            warn(self, "فایل نامعتبر", "فایل انتخابی باید پسوند .db داشته باشد.")
            return
        report = inspect_db(source)
        if not report["readable"]:
            error(self, "فایل قابل خواندن نیست",
                  "این فایل یک دیتابیس سالم برنامه نیست.\n\n"
                  f"جزئیات: {report['error'] or 'فایل باز نشد.'}")
            return
        if report["integrity"] != "ok":
            error(self, "فایل آسیب‌دیده است",
                  "بررسی سلامت فایل موفق نشد و برای جلوگیری از خرابی اطلاعات، "
                  f"آپلود انجام نشد.\n\nنتیجه: {report['integrity']}")
            return
        if not (1 <= int(report["schema_version"]) <= SCHEMA_VERSION):
            error(self, "نسخهٔ فایل ناسازگار است",
                  f"نسخهٔ ساختار این فایل {report['schema_version']} است ولی این برنامه "
                  f"تا نسخهٔ {SCHEMA_VERSION} را می‌شناسد.")
            return
        counts = "، ".join(f"{k}: {v}" for k, v in report["counts"].items() if v)
        if not confirm(
                self, "آپلود دیتابیس",
                "اطلاعات فعلی با محتوای این فایل جایگزین می‌شود.\n"
                f"فایل: {source.name}\nنسخهٔ ساختار: {report['schema_version']}\n"
                f"فروشگاه: {report['meta'].get('shop_name') or '—'}\n"
                f"رکوردها: {counts or '—'}\n"
                f"رمز ورود در این فایل: {_pin_state(report)}\n\n"
                "قبل از جایگزینی، یک نسخهٔ امن از اطلاعات فعلی گرفته می‌شود.\n"
                "ادامه بدهم؟", ok_text="بله، آپلود کن", danger=True):
            return
        safety = data_dir() / "قبل-از-آپلود-دیتابیس.db"
        try:
            self.store.backup_to(safety)
            self.store.restore_from(source)
        except Exception as exc:  # noqa: BLE001
            error(self, "آپلود انجام نشد",
                  f"اطلاعات جایگزین نشد.\n\n{exc}\n\n"
                  f"نسخهٔ امن قبلی: {safety}")
            return
        info(self, "آپلود انجام شد",
             "فایل دیتابیس جایگزین شد. برنامه برای اعمال کامل بسته و دوباره باز "
             "می‌شود؛ اطلاعات همین حالا در فایل جدید است.\n\n"
             f"پشتیبان وضعیت قبلی: {safety}")
        self.after(600, self._relaunch_app)

    def _relaunch_app(self):
        """اجرای دوبارهٔ برنامه پس از جایگزینی فایل دیتابیس."""
        try:
            if getattr(sys, "frozen", False):
                args = [sys.executable] + sys.argv[1:]
                cwd = str(Path(sys.executable).parent)
            else:
                args = [sys.executable] + sys.argv
                cwd = str(Path(sys.argv[0]).resolve().parent)
            subprocess.Popen(args, cwd=cwd, close_fds=True)
        except Exception as exc:  # noqa: BLE001
            warn(self, "بازکردن دوباره ممکن نشد",
                 f"برنامه را دستی باز کن.\n\n{exc}")
        self.app.quit_app()

    def backup_now(self):
        default_name = "پشتیبان-امیر-" + jalali.format_j(*jalali.today(), fa=False).replace(
            "/", "-") + ".db"
        path = filedialog.asksaveasfilename(
            parent=self, title="ذخیرهٔ نسخهٔ پشتیبان", defaultextension=".db",
            initialfile=default_name,
            filetypes=[("پایگاه‌دادهٔ برنامه", "*.db"), ("همهٔ فایل‌ها", "*.*")])
        if not path:
            return
        try:
            self.store.backup_to(path)
        except Exception as exc:
            error(self, "پشتیبان‌گیری نشد", str(exc))
            return
        info(self, "پشتیبان گرفته شد", f"فایل پشتیبان ذخیره شد:\n{path}")

    def restore_backup(self):
        path = filedialog.askopenfilename(
            parent=self, title="انتخاب فایل پشتیبان",
            initialdir=str(backups_dir()),
            filetypes=[("پایگاه‌دادهٔ برنامه", "*.db"), ("همهٔ فایل‌ها", "*.*")])
        if not path:
            return
        source = Path(path)
        report = inspect_db(source)
        if not report["readable"]:
            error(self, "فایل قابل خواندن نیست",
                  "این فایل یک دیتابیس سالم برنامه نیست.\n\n"
                  f"جزئیات: {report['error'] or 'فایل باز نشد.'}")
            return
        if report["integrity"] != "ok":
            error(self, "فایل آسیب‌دیده است",
                  "بررسی سلامت فایل موفق نشد و برای جلوگیری از خرابی اطلاعات، "
                  f"بازگردانی انجام نشد.\n\nنتیجه: {report['integrity']}")
            return
        if not (1 <= int(report["schema_version"]) <= SCHEMA_VERSION):
            error(self, "نسخهٔ فایل ناسازگار است",
                  f"نسخهٔ ساختار این فایل {report['schema_version']} است ولی این برنامه "
                  f"تا نسخهٔ {SCHEMA_VERSION} را می‌شناسد.")
            return
        counts = "، ".join(f"{k}: {v}" for k, v in report["counts"].items() if v)
        if not confirm(self, "بازگردانی پشتیبان",
                       "همهٔ اطلاعات فعلی با فایل پشتیبان جایگزین می‌شود.\n"
                       f"فایل: {source.name}\n"
                       f"فروشگاه: {report['meta'].get('shop_name') or '—'}\n"
                       f"رکوردها: {counts or '—'}\n"
                       f"رمز ورود در این پشتیبان: {_pin_state(report)}\n"
                       "قبل از بازگردانی، یک پشتیبان از وضعیت فعلی گرفته می‌شود.\n\n"
                       "ادامه بدهم؟", ok_text="بله، بازگردان", danger=True):
            return
        try:
            safety = data_dir() / "قبل-از-بازگردانی.db"
            self.store.backup_to(safety)
            self.store.restore_from(source)
        except Exception as exc:
            error(self, "بازگردانی نشد", str(exc))
            return
        pin_note = ("\n\nاگر رمز داخل این پشتیبان با رمزی که الان می‌زنی فرق دارد، "
                    "بعد از باز شدن برنامه همان رمز پشتیبان پرسیده می‌شود."
                    if report["meta"].get(security.KEY_HASH) else "")
        if confirm(self, "بازگردانی انجام شد",
                   "برای دیدن اطلاعات پشتیبان، برنامه باید بسته و دوباره باز شود.\n"
                   f"فروشگاه بازگردانده‌شده: {report['meta'].get('shop_name') or '—'}"
                   + pin_note + "\n\nهمین حالا بسته شود؟", ok_text="بله، ببند"):
            self.app.quit_app()

    def backup_before_update(self):
        """پشتیبان با نام نسخه‌دار در پوشهٔ backups — قبل از نصب نسخهٔ جدید برنامه."""
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        target = backups_dir() / f"amirhesab-before-update-v{VERSION}-{stamp}.db"
        try:
            self.store.backup_to(target)
        except Exception as exc:
            error(self, "پشتیبان‌گیری نشد", str(exc))
            return
        self.refresh()
        info(self, "پشتیبان گرفته شد",
             "یک نسخهٔ کامل از اطلاعات فعلی ذخیره شد:\n\n"
             f"{target}\n\n"
             "حتی اگر برنامه را به نسخهٔ جدید به‌روزرسانی کنی، اطلاعات همین‌جا "
             "محفوظ می‌ماند و در صورت نیاز می‌توانی همین فایل را بازگردانی کنی.")

    def check_data(self):
        """گزارش وضعیت فایل اطلاعات: نسخهٔ ساختار، تعداد رکوردها و سلامت فایل."""
        report = data_info_text(self.store.db_path())
        problems = self.store.consistency_check()
        if problems:
            report += "\n\n⚠️ اختلاف در محاسبات انبار: " + "؛ ".join(problems)
        else:
            report += "\n\nمحاسبات انبار: سالم."
        info(self, "سلامت فایل اطلاعات", report)

    def reset_to_defaults(self):
        """همهٔ داده‌ها را به حالت کارخانه بازگرداند و کاربر را اخطار می‌دهد."""
        if not confirm(self, "بازگرداندن به تنظیمات پیش‌فرض",
                       "همهٔ اطلاعات (کالا، فاکتورها، حرکات انبار و تنظیمات) \n"
                       "به حالت کارخانه بازگردانده می‌شود.\n\n"
                       "این عمل غیرقابل بازگشت است. آیا مطمئن هستید؟",
                       ok_text="بله، بازگردان", danger=True):
            return
        try:
            backup = self.store.reset_to_defaults()
        except Exception as exc:
            error(self, "بازگرداندگی نشد", str(exc))
            return
        # فرم‌های باز ممکن است به کالا/طرف حساب‌های حذف‌شده اشاره کنند؛ پاک شوند.
        for key, method in (("sale", "clear_all"), ("purchase", "clear_all"),
                            ("cash", "clear_form")):
            tab = self.app.tabs.get(key)
            clear = getattr(tab, method, None) if tab is not None else None
            if callable(clear):
                try:
                    clear()
                except Exception:
                    pass
        self.app.refresh_all()
        info(self, "بازگرداندگی انجام شد",
             "همهٔ داده‌ها به تنظیمات پیش‌فرض برنامه بازگردانده شد.\n\n"
             f"پشتیبان وضعیت قبلی: {backup}\n\n"
             "برنامه برای شروع تازه بسته و دوباره باز می‌شود.")
        self.after(400, self._relaunch_app)

    def export_inventory(self):
        path = filedialog.asksaveasfilename(
            parent=self, title="خروجی فهرست انبار", defaultextension=".csv",
            initialfile="فهرست-انبار.csv",
            filetypes=[("CSV (اکسل)", "*.csv"), ("همهٔ فایل‌ها", "*.*")])
        if not path:
            return
        try:
            self.store.export_inventory_csv(path)
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    def export_sales(self):
        path = filedialog.asksaveasfilename(
            parent=self, title="خروجی همهٔ فروش‌ها", defaultextension=".csv",
            initialfile="فروش‌ها.csv",
            filetypes=[("CSV (اکسل)", "*.csv"), ("همهٔ فایل‌ها", "*.*")])
        if not path:
            return
        try:
            self.store.export_sales_csv(path)
        except OSError as exc:
            error(self, "خروجی گرفته نشد", str(exc))
            return
        info(self, "خروجی آماده شد", f"فایل ذخیره شد:\n{path}")

    def recalc(self):
        if not confirm(self, "بازسازی محاسبات",
                       "موجودی و میانگین قیمت همهٔ کالاها از روی گردش‌های ثبت‌شده "
                       "دوباره محاسبه می‌شود. ادامه؟"):
            return
        count = self.store.recalc_all()
        problems = self.store.consistency_check()
        self.app.refresh_all()
        if problems:
            self.recalc_label.configure(text="اختلاف باقی مانده: " + "؛ ".join(problems),
                                        foreground=COLORS["bad"])
        else:
            self.recalc_label.configure(
                text=f"محاسبات {self.fmt.qty(count)} کالا بازسازی شد و همه‌چیز درست است.",
                foreground=COLORS["ok"])

    # ------------------------------------------------------------------ بروزرسانی
    def refresh(self):
        self.shop_entry.delete(0, "end")
        self.shop_entry.insert(0, self.store.shop_name())
        self.phone_entry.delete(0, "end")
        self.phone_entry.insert(0, self.store.shop_phone())
        self.address_entry.delete(0, "end")
        self.address_entry.insert(0, self.store.shop_address())
        self._refresh_appearance()
        self.fa_var.set(self.store.use_fa_digits())
        self.low_entry.delete(0, "end")
        self.low_entry.insert(0, str(self.store.low_stock()))
        self.path_label.configure(
            text=(f"محل ذخیرهٔ اطلاعات: {self.store.db_path()}\n"
                  "این پوشه بیرون از پوشهٔ برنامه است؛ پس نصب یا به‌روزرسانی برنامه "
                  "هیچ‌وقت اطلاعات را پاک نمی‌کند."))
        backups = list_backups()
        if backups:
            self.backup_label.configure(
                text=f"پشتیبان‌ها: {self.fmt.qty(len(backups))} فایل "
                     f"(آخرین: {backups[-1].name}) — پوشه: {backups_dir()}")
        else:
            self.backup_label.configure(text=f"پوشهٔ پشتیبان‌ها: {backups_dir()}")
        self.auto_backup_var.set(str(self.store.setting("backup_on_close", "1")) == "1")
        self.backup_dir_var.set(str(self.store.setting("backup_dir", "") or ""))
        self.sound_start_var.set(str(self.store.setting("sound_startup", "1")) == "1")
        self.sound_stop_var.set(str(self.store.setting("sound_shutdown", "1")) == "1")
        last_backup = str(self.store.setting("last_backup_path", "") or "")
        last_at = str(self.store.setting("last_backup_at", "") or "")
        self.auto_backup_label.configure(
            text=("وضعیت: " + ("فعال" if self.auto_backup_var.get() else "خاموش")
                  + f"   •   پوشهٔ فعلی: {self.store.backup_folder()}"
                  + (f"\nآخرین پشتیبان: {last_backup}" + (f"  ({last_at})" if last_at else "")
                     if last_backup else "\nهنوز پشتیبان خودکاری ثبت نشده است.")))
        self._refresh_lan()
        invoices = self.store.db.value("SELECT COUNT(*) FROM invoices", (), 0)
        cash_count = self.store.db.value("SELECT COUNT(*) FROM cash_entries", (), 0)
        products = len(self.store.products())
        about = (f"{APP_NAME}\nنسخهٔ برنامه: {VERSION}   •   "
                 f"نسخهٔ ساختار اطلاعات: {self.store.db.schema_version} "
                 f"(این برنامه تا {SCHEMA_VERSION})\n"
                 "ساخته‌شده برای ویندوز ۱۰\n"
                 f"کالاهای ثبت‌شده: {self.fmt.qty(products)}   •   "
                 f"فاکتورها: {self.fmt.qty(invoices)}   •   "
                 f"خدمات/هزینه‌ها: {self.fmt.qty(cash_count)}\n"
                 "اطلاعات در یک فایل دیتابیس روی همین رایانه نگه‌داری می‌شود و "
                 "با به‌روزرسانی برنامه حفظ می‌شود.\n"
                 f"{font_status()}")
        problem = font_warning()
        if problem:
            about += f"\n⚠️ {problem}"
        self.about_label.configure(text=about)
        if not self._update_busy:
            self.update_status.configure(
                text=f"نسخهٔ نصب‌شده: {VERSION} — برای بررسی نسخهٔ جدید دکمه را بزنید.")
        self._refresh_users()

        jy, _, _ = jalali.today()
        lines = []
        for kind, label in (("buy", "خرید"), ("sell", "فروش"),
                            ("expense", "هزینه"), ("service", "خدمت")):
            recent = self.store.invoice_numbers(kind, limit=3)
            lines.append(f"• {label}: شمارهٔ بعدی {self.store.peek_invoice_no(kind, jy)}"
                         + (f" — آخرین صادرشده: {recent[0]}" if recent else ""))
        self.number_label.configure(
            text=("چهار نوع سند شماره‌گذاری جداگانه دارند و شماره‌ها هرگز تکرار "
                  "نمی‌شوند.\n" + "\n".join(lines)))

        last = self.store.db.meta_value("last_migration", "") or ""
        if last:
            self.migration_label.configure(text="آخرین به‌روزرسانی ساختار اطلاعات: " + str(last))
        else:
            self.migration_label.configure(
                text="تا حالا به‌روزرسانی ساختار لازم نشده است؛ اطلاعات با این نسخه هماهنگ است.")


class UserDialog(Dialog):
    """افزودن کاربر، ویرایش کاربر یا تغییر رمز او."""

    def __init__(self, parent, store, user=None, mode: str = "add"):
        title = {"add": "کاربر جدید", "edit": "ویرایش کاربر",
                 "password": "تغییر رمز کاربر"}[mode]
        super().__init__(parent, title, width=480)
        self.store = store
        self.user = user or {}
        self.mode = mode
        self.result = False
        self.active = tk.BooleanVar(value=bool(self.user.get("active", 1)))

        body = self.body
        self.username = None
        self.name = None
        self.role = None
        self.password = None
        self.repeat = None
        if mode in ("add", "edit"):
            self.username = self._field(body, "نام کاربری")
            self.name = self._field(body, "نام نمایشی (اختیاری)")
            ttk.Label(body, text="نقش:", style="Field.TLabel").pack(
                anchor="e", pady=(8, 0))
            self.role = ttk.Combobox(body, state="readonly", justify="right",
                                     values=["ادمین", "کاربر"])
            self.role.set("ادمین")
            self.role.pack(anchor="e")
        if mode in ("add", "password"):
            ttk.Label(body, text="رمز حداقل ۴ نویسه است.",
                      style="CardMuted.TLabel").pack(anchor="e", pady=(8, 0))
            self.password = self._field(body, "رمز عبور", secret=True)
            self.repeat = self._field(body, "تکرار رمز عبور", secret=True)
        if mode == "edit":
            ttk.Checkbutton(body, text="فعال (می‌تواند وارد شود)",
                            variable=self.active).pack(anchor="e", pady=(10, 0))
        if self.user:
            if self.username is not None:
                self.username.insert(0, self.user.get("username", ""))
                self.name.insert(0, self.user.get("name", ""))
                self.role.set(security.role_label(self.user.get("role")))
                if self.user.get("role") == "owner":
                    self.role.configure(state="disabled")

        self.add_buttons(ok_text="ذخیره", on_ok=self._apply)
        focus = self.username or self.password
        self.after(80, focus.focus_set)

    def _field(self, parent, label: str, secret: bool = False) -> tk.Entry:
        ttk.Label(parent, text=label, style="Field.TLabel").pack(anchor="e", pady=(8, 0))
        entry = tk.Entry(parent, justify="right", show="●" if secret else "",
                         font=fonts()["base"], width=24, bd=1, relief="solid",
                         highlightthickness=0, bg="white")
        entry.pack(anchor="e", ipady=4)
        entry.bind("<Return>", lambda e: self._apply())
        return entry

    def _apply(self):
        role = "admin"
        if self.role is not None:
            role = "admin" if str(self.role.get()) == "ادمین" else "user"
        try:
            if self.mode == "add":
                password = self.password.get()
                problem = security.password_problem(password)
                if problem:
                    warn(self, "رمز نامعتبر", problem)
                    return
                if security.normalize_password(password) != \
                        security.normalize_password(self.repeat.get()):
                    warn(self, "رمزها یکسان نیستند", "رمز و تکرار آن یکی نیست.")
                    self.repeat.delete(0, "end")
                    self.repeat.focus_set()
                    return
                self.store.add_user(self.username.get(), password, role,
                                    self.name.get())
            elif self.mode == "edit":
                self.store.update_user(int(self.user["id"]),
                                       username=self.username.get(),
                                       name=self.name.get(), role=role,
                                       active=bool(self.active.get()))
            else:
                password = self.password.get()
                problem = security.password_problem(password)
                if problem:
                    warn(self, "رمز نامعتبر", problem)
                    return
                if security.normalize_password(password) != \
                        security.normalize_password(self.repeat.get()):
                    warn(self, "رمزها یکسان نیستند", "رمز و تکرار آن یکی نیست.")
                    self.repeat.delete(0, "end")
                    self.repeat.focus_set()
                    return
                self.store.set_user_password(int(self.user["id"]), password)
        except StoreError as exc:
            error(self, "انجام نشد", str(exc))
            return
        self.result = True
        self.destroy()
