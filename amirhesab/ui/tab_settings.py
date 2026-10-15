"""تنظیمات برنامه: مشخصات فروشگاه، نمایش، پشتیبان‌گیری و نگهداری انبار."""

from __future__ import annotations

import datetime as _dt
import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, ttk

from .. import APP_NAME, VERSION
from ..core import jalali
from ..core.db import (SCHEMA_VERSION, backups_dir, data_dir, data_info_text,
                       list_backups)
from .theme import COLORS, fonts
from .widgets import Card, confirm, error, info, warn


class SettingsTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt

        self._build_shop_card()
        self._build_view_card()
        self._build_data_card()
        self._build_maintenance_card()
        self._build_about_card()
        self.refresh()

    # ------------------------------------------------------------------ ساخت
    def _build_shop_card(self):
        card = Card(self, "مشخصات فروشگاه")
        card.pack(fill="x")
        row = ttk.Frame(card.body, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text="نام فروشگاه:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.shop_entry = tk.Entry(row, width=32, justify="right", font=fonts()["base"],
                                   bd=1, relief="solid", highlightthickness=0, bg="white")
        self.shop_entry.pack(side="right", padx=(0, 10), ipady=3)
        ttk.Button(row, text="💾 ذخیره", style="Primary.TButton",
                   command=self.save_shop).pack(side="right")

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

    def _build_data_card(self):
        card = Card(self, "داده‌ها و پشتیبان‌گیری")
        card.pack(fill="x", pady=(10, 0))
        body = card.body

        self.path_label = ttk.Label(body, text="", style="CardMuted.TLabel", justify="right")
        self.path_label.pack(anchor="e", pady=(0, 8))

        row = ttk.Frame(body, style="Card.TFrame")
        row.pack(fill="x")
        ttk.Button(row, text="📂 باز کردن پوشهٔ داده",
                   command=self.open_folder).pack(side="right")
        ttk.Button(row, text="💾 پشتیبان‌گیری الان",
                   style="Primary.TButton", command=self.backup_now).pack(side="right", padx=6)
        ttk.Button(row, text="🛡 پشتیبان قبل از به‌روزرسانی برنامه",
                   command=self.backup_before_update).pack(side="right")
        ttk.Button(row, text="♻️ بازگردانی از پشتیبان",
                   command=self.restore_backup).pack(side="right", padx=6)
        ttk.Button(row, text="⬇️ خروجی CSV انبار",
                   command=self.export_inventory).pack(side="left")
        ttk.Button(row, text="⬇️ خروجی CSV فروش‌ها",
                   command=self.export_sales).pack(side="left", padx=6)

        self.backup_label = ttk.Label(body, text="", style="CardMuted.TLabel", justify="right")
        self.backup_label.pack(anchor="e", pady=(8, 0))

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

    def _build_about_card(self):
        card = Card(self, "دربارهٔ برنامه")
        card.pack(fill="x", pady=(10, 0))
        self.about_label = ttk.Label(card.body, text="", style="CardMuted.TLabel",
                                     justify="right")
        self.about_label.pack(anchor="e")

    # ------------------------------------------------------------------ کارها
    def save_shop(self):
        name = self.shop_entry.get().strip()
        self.store.set_setting("shop_name", name)
        self.app.update_shop_name()
        info(self, "ذخیره شد", "نام فروشگاه ذخیره شد.")

    def save_view(self):
        self.store.set_setting("fa_digits", "1" if self.fa_var.get() else "0")
        try:
            low = max(0, int(self.low_entry.get() or 0))
        except ValueError:
            low = 2
        self.store.set_setting("low_stock", str(low))
        self.app.refresh_all()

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
        if not confirm(self, "بازگردانی پشتیبان",
                       "همهٔ اطلاعات فعلی با فایل پشتیبان جایگزین می‌شود.\n"
                       "قبل از بازگردانی، یک پشتیبان از وضعیت فعلی گرفته می‌شود.\n\n"
                       "ادامه بدهم؟", ok_text="بله، بازگردان", danger=True):
            return
        try:
            safety = data_dir() / "قبل-از-بازگردانی.db"
            self.store.backup_to(safety)
            self.store.restore_from(path)
        except Exception as exc:
            error(self, "بازگردانی نشد", str(exc))
            return
        if confirm(self, "بازگردانی انجام شد",
                   "برای دیدن اطلاعات پشتیبان، برنامه باید بسته و دوباره باز شود.\n"
                   "همین حالا بسته شود؟", ok_text="بله، ببند"):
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
        invoices = self.store.db.value("SELECT COUNT(*) FROM invoices", (), 0)
        cash_count = self.store.db.value("SELECT COUNT(*) FROM cash_entries", (), 0)
        products = len(self.store.products())
        self.about_label.configure(
            text=(f"{APP_NAME}\nنسخهٔ برنامه: {VERSION}   •   "
                  f"نسخهٔ ساختار اطلاعات: {self.store.db.schema_version} "
                  f"(این برنامه تا {SCHEMA_VERSION})\n"
                  "ساخته‌شده برای ویندوز ۱۰\n"
                  f"کالاهای ثبت‌شده: {self.fmt.qty(products)}   •   "
                  f"فاکتورها: {self.fmt.qty(invoices)}   •   "
                  f"خدمات/هزینه‌ها: {self.fmt.qty(cash_count)}\n"
                  "اطلاعات در یک فایل دیتابیس روی همین رایانه نگه‌داری می‌شود و "
                  "با به‌روزرسانی برنامه حفظ می‌شود."))
        last = self.store.db.meta_value("last_migration", "") or ""
        if last:
            self.migration_label.configure(text="آخرین به‌روزرسانی ساختار اطلاعات: " + str(last))
        else:
            self.migration_label.configure(
                text="تا حالا به‌روزرسانی ساختار لازم نشده است؛ اطلاعات با این نسخه هماهنگ است.")
