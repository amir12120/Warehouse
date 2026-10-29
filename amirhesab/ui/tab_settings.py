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
from ..core import jalali, security, updater
from ..core.db import (SCHEMA_VERSION, backups_dir, data_dir, data_info_text,
                       inspect_db, list_backups)
from ..core.services import StoreError
from .theme import COLORS, font_status, font_warning, fonts
from .widgets import Card, Dialog, confirm, error, info, warn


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
        self._build_view_card()
        self._build_security_card()
        self._build_numbering_card()
        self._build_update_card()
        self._build_data_card()
        self._build_maintenance_card()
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

    def _build_security_card(self):
        card = Card(self, "رمز ورود (امنیت برنامه)")
        card.pack(fill="x", pady=(10, 0))
        body = card.body
        self.pin_label = ttk.Label(body, text="", style="CardMuted.TLabel", justify="right")
        self.pin_label.pack(anchor="e", pady=(0, 8))
        row = ttk.Frame(body, style="Card.TFrame")
        row.pack(fill="x")
        self.pin_button = ttk.Button(row, text="🔑 گذاشتن رمز", style="Primary.TButton",
                                     command=self.manage_pin)
        self.pin_button.pack(side="right")
        self.pin_remove_button = ttk.Button(row, text="🔓 برداشتن رمز", command=self.remove_pin)
        ttk.Label(row, text="رمز حداقل ۴ رقم است؛ هر بار باز شدن برنامه پرسیده می‌شود.",
                  style="CardMuted.TLabel").pack(side="right", padx=(0, 12))

    def _build_numbering_card(self):
        card = Card(self, "شمارهٔ خودکار اسناد")
        card.pack(fill="x", pady=(10, 0))
        self.number_label = ttk.Label(card.body, text="", style="CardMuted.TLabel",
                                      justify="right")
        self.number_label.pack(anchor="e")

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

    # ------------------------------------------------------------------ رمز ورود
    def manage_pin(self):
        dialog = PinDialog(self, self.store, changing=self.store.has_pin())
        if dialog.show():
            self.refresh()
            info(self, "رمز ثبت شد",
                 "از این به بعد هر بار که برنامه باز شود، رمز پرسیده می‌شود.\n\n"
                 "اگر رمز را فراموش کردی، روی همین رایانه فایل «بازنشانی-رمز.cmd» را "
                 "اجرا کن یا دستور AmirHesab.exe --reset-pin را بزن؛ اطلاعات فروشگاه "
                 "پاک نمی‌شود.")

    def remove_pin(self):
        if not self.store.has_pin():
            warn(self, "رمزی گذاشته نشده", "برای برنامه رمزی تنظیم نشده است.")
            return
        dialog = PinDialog(self, self.store, removing=True)
        if dialog.show():
            self.refresh()
            info(self, "رمز برداشته شد", "از این به بعد برنامه بدون رمز باز می‌شود.")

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
             "این فایل را هر جا نگه داری، با دکمهٔ «آپلود دیتابیس» قابل بازگردانی است.")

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
                f"رکوردها: {counts or '—'}\n\n"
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
        if self.store.has_pin():
            since = self.store.pin_set_at()
            self.pin_label.configure(
                text=("وضعیت: رمز گذاشته شده است" + (f" (از تاریخ {since})" if since else "")
                      + "\nبا هر بار باز شدن برنامه، رمز پرسیده می‌شود."),
                foreground=COLORS["ok"])
            self.pin_button.configure(text="🔑 تغییر رمز")
            self.pin_remove_button.pack(side="right", padx=6)
        else:
            self.pin_label.configure(
                text=("وضعیت: رمزی گذاشته نشده — هر کسی که این رایانه را باز کند، "
                      "اطلاعات فروش را می‌بیند."),
                foreground=COLORS["warn"])
            self.pin_button.configure(text="🔑 گذاشتن رمز")
            self.pin_remove_button.pack_forget()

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


class PinDialog(Dialog):
    """گذاشتن، تغییر یا برداشتن رمز ورود."""

    def __init__(self, parent, store, changing: bool = False, removing: bool = False):
        title = ("برداشتن رمز ورود" if removing else
                 ("تغییر رمز ورود" if changing else "گذاشتن رمز ورود"))
        super().__init__(parent, title, width=470)
        self.store = store
        self.changing = changing
        self.removing = removing
        self.result = False

        body = self.body
        ttk.Label(body,
                  text=("رمز فقط رقم است و حداقل ۴ رقم." if not removing else
                        "برای برداشتن رمز، رمز فعلی را وارد کن."),
                  style="CardMuted.TLabel", justify="right").pack(anchor="e", pady=(0, 6))

        self.current = None
        self.new = None
        self.repeat = None
        if changing or removing:
            self.current = self._field(body, "رمز فعلی")
        if not removing:
            self.new = self._field(body, "رمز جدید")
            self.repeat = self._field(body, "تکرار رمز جدید")

        self.add_buttons(ok_text="اعمال", on_ok=self._apply, danger=removing)
        focus = self.current if (changing or removing) else self.new
        self.after(80, focus.focus_set)

    def _field(self, parent, label: str) -> tk.Entry:
        ttk.Label(parent, text=label, style="Field.TLabel").pack(anchor="e", pady=(8, 0))
        entry = tk.Entry(parent, justify="center", show="●", font=fonts()["base"],
                         width=18, bd=1, relief="solid", highlightthickness=0, bg="white")
        entry.pack(anchor="e", ipady=4)
        entry.bind("<Return>", lambda e: self._apply())
        return entry

    def _apply(self):
        try:
            if self.removing:
                self.store.clear_pin(self.current.get())
            elif self.changing:
                pin = security.normalize_pin(self.new.get())
                problem = security.pin_problem(pin)
                if problem:
                    warn(self, "رمز نامعتبر", problem)
                    self.new.focus_set()
                    return
                if pin != security.normalize_pin(self.repeat.get()):
                    warn(self, "رمزها یکسان نیستند", "رمز جدید و تکرار آن یکی نیست.")
                    self.repeat.delete(0, "end")
                    self.repeat.focus_set()
                    return
                self.store.set_pin(pin, current_pin=self.current.get())
            else:
                pin = security.normalize_pin(self.new.get())
                problem = security.pin_problem(pin)
                if problem:
                    warn(self, "رمز نامعتبر", problem)
                    self.new.focus_set()
                    return
                if pin != security.normalize_pin(self.repeat.get()):
                    warn(self, "رمزها یکسان نیستند", "رمز جدید و تکرار آن یکی نیست.")
                    self.repeat.delete(0, "end")
                    self.repeat.focus_set()
                    return
                self.store.set_pin(pin)
        except StoreError as exc:
            error(self, "انجام نشد", str(exc))
            if self.current is not None:
                self.current.delete(0, "end")
                self.current.focus_set()
            return
        self.result = True
        self.destroy()
