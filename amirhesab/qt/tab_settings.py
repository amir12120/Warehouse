# -*- coding: utf-8 -*-
"""تنظیمات: اطلاعات فروشگاه، ظاهر، پشتیبان، به‌روزرسانی، کاربران و نمایش موبایلی."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel,
                               QLineEdit, QProgressDialog, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from .. import APP_NAME, VERSION
from ..core import db as db_module
from ..core import edition, licensing, security, updater
from ..core.services import StoreError
from .dialogs import UserFormDialog
from .widgets import (card, confirm, danger_btn, error, fill_table, fit_field, info,
                      muted, primary_btn, selected_id, table, warn)


class SettingsTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        self._latest = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        host = QWidget()
        layout = QVBoxLayout(host)
        scroll.setWidget(host)
        outer.addWidget(scroll)

        # ---------------------------------------------------------- فروشگاه
        shop_card, shop = card("مشخصات فروشگاه")
        row1 = QHBoxLayout()
        row1.addWidget(muted("نام فروشگاه:"))
        self.shop_name = QLineEdit(self.store.shop_name() or "")
        row1.addWidget(fit_field(self.shop_name, "name"), 1)
        row1.addWidget(muted("تلفن:"))
        self.shop_phone = QLineEdit(self.store.shop_phone() or "")
        row1.addWidget(fit_field(self.shop_phone, "code"))
        row1.addStretch(1)
        shop.addLayout(row1)
        row2 = QHBoxLayout()
        row2.addWidget(muted("نشانی:"))
        self.shop_address = QLineEdit(self.store.shop_address() or "")
        row2.addWidget(fit_field(self.shop_address, "note"))
        row2.addStretch(1)
        save = primary_btn("💾 ذخیره")
        save.clicked.connect(self.save_shop)
        row2.addWidget(save)
        shop.addLayout(row2)
        layout.addWidget(shop_card)

        # ------------------------------------------------------------- لوگو
        logo_card, logo_box = card("لوگوی فروشگاه")
        logo_row = QHBoxLayout()
        self.logo_preview = QLabel("—")
        self.logo_preview.setFixedSize(72, 72)
        self.logo_preview.setAlignment(Qt.AlignCenter)
        logo_row.addWidget(self.logo_preview)
        pick_logo = primary_btn("🖼 انتخاب تصویر لوگو")
        pick_logo.clicked.connect(self.pick_logo)
        logo_row.addWidget(pick_logo)
        remove_logo = QPushButton("🗑 حذف لوگو")
        remove_logo.clicked.connect(self.clear_logo)
        logo_row.addWidget(remove_logo)
        logo_row.addWidget(muted(
            "این لوگو در سربرگ همهٔ چاپ‌ها (فاکتور، صورت‌حساب، فهرست‌ها و دفتر صندوق) "
            "کنار نام فروشگاه چاپ می‌شود."), 1)
        logo_box.addLayout(logo_row)
        layout.addWidget(logo_card)

        # ------------------------------------------------------------- ظاهر
        look_card, look = card("ظاهر و خوانایی")
        look_row = QHBoxLayout()
        look_row.addWidget(muted("پوسته:"))
        self.theme = QComboBox()
        self.theme.addItems(["روشن", "تیره"])
        self.theme.setCurrentIndex(1 if self._theme_mode() == "dark" else 0)
        self.theme.currentIndexChanged.connect(
            lambda index: self.app.set_theme_mode("dark" if index else "light"))
        look_row.addWidget(fit_field(self.theme, "combo"))
        look_row.addWidget(muted("اندازهٔ نوشته:"))
        for text, handler in (("بزرگ‌تر", self.app.zoom_in),
                              ("کوچک‌تر", self.app.zoom_out),
                              ("پیش‌فرض", self.app.zoom_reset)):
            button = QPushButton(text)
            button.clicked.connect(handler)
            look_row.addWidget(button)
        look_row.addWidget(muted("اندازهٔ کاغذ چاپ:"))
        self.paper_combo = QComboBox()
        self.paper_combo.addItems(["A4", "A5"])
        saved_paper = str(self.store.setting("paper_size", "A4") or "A4").upper()
        self.paper_combo.setCurrentText("A5" if saved_paper == "A5" else "A4")
        self.paper_combo.currentTextChanged.connect(self._paper_changed)
        look_row.addWidget(fit_field(self.paper_combo, "combo"))
        self.fa_digits = QCheckBox("ارقام فارسی در نمایش")
        self.fa_digits.setChecked(bool(self.store.use_fa_digits()))
        self.fa_digits.stateChanged.connect(self._fa_digits_changed)
        look_row.addWidget(self.fa_digits)
        look_row.addStretch(1)
        look.addLayout(look_row)
        layout.addWidget(look_card)

        # --------------------------------------------------------- پشتیبان
        backup_card, backup = card("پشتیبان و بازیابی")
        backup_row = QHBoxLayout()
        now = primary_btn("⬇️ پشتیبان‌گیری همین حالا")
        now.clicked.connect(self.backup_now)
        backup_row.addWidget(now)
        folder = QPushButton("📂 پوشهٔ پشتیبان‌ها")
        folder.clicked.connect(self.open_backups_folder)
        backup_row.addWidget(folder)
        restore = QPushButton("♻️ بازیابی از پشتیبان انتخاب‌شده")
        restore.clicked.connect(self.restore_backup)
        backup_row.addWidget(restore)
        from_file = QPushButton("♻️ بازیابی از فایل…")
        from_file.clicked.connect(self.restore_file)
        backup_row.addWidget(from_file)
        backup_row.addStretch(1)
        backup.addLayout(backup_row)
        self.backup_tree = table(["فایل پشتیبان", "تاریخ", "حجم (کیلوبایت)"])
        self.backup_tree.setMinimumHeight(160)
        backup.addWidget(self.backup_tree)
        self.backup_hint = muted("هنگام بستن برنامه هم یک پشتیبان خودکار گرفته می‌شود.")
        backup.addWidget(self.backup_hint)
        layout.addWidget(backup_card)

        # ------------------------------------------------------ به‌روزرسانی
        update_card, update = card("به‌روزرسانی برنامه")
        update_row = QHBoxLayout()
        self.update_label = muted(f"نسخهٔ فعلی: {VERSION}")
        update_row.addWidget(self.update_label, 1)
        self.check_btn = primary_btn("🔄 بررسی نسخهٔ جدید")
        self.check_btn.clicked.connect(self.check_update)
        update_row.addWidget(self.check_btn)
        self.install_btn = QPushButton("⬇️ دانلود و نصب نسخهٔ جدید")
        self.install_btn.setEnabled(False)
        self.install_btn.clicked.connect(self.install_update)
        update_row.addWidget(self.install_btn)
        update.addLayout(update_row)
        self.update_notes = muted("برای بررسی نسخهٔ جدید، اینترنت لازم است.")
        update.addWidget(self.update_notes)
        # --- لایسنس: دانلود و نصب نسخهٔ جدید فقط با کد لایسنس همین رایانه
        license_row = QHBoxLayout()
        license_row.addWidget(muted("کد درخواست این رایانه:"))
        self.license_code = QLineEdit(licensing.request_code())
        self.license_code.setReadOnly(True)
        self.license_code.setCursorPosition(0)
        license_row.addWidget(fit_field(self.license_code, "code"))
        copy_code = QPushButton("📋 کپی کد درخواست")
        copy_code.clicked.connect(self.copy_license_code)
        license_row.addWidget(copy_code)
        license_key = primary_btn("🔑 ثبت کد لایسنس")
        license_key.clicked.connect(self.activate_license)
        license_row.addWidget(license_key)
        license_row.addStretch(1)
        update.addLayout(license_row)
        self.license_label = muted("")
        update.addWidget(self.license_label)
        layout.addWidget(update_card)

        # ------------------------------------------------------------ کاربران
        self.users_card, users = card("کاربران برنامه")
        users_row = QHBoxLayout()
        add_user = primary_btn("➕ کاربر جدید")
        add_user.clicked.connect(self.add_user)
        users_row.addWidget(add_user)
        for text, handler in (("✏️ ویرایش", self.edit_user),
                              ("🔑 تغییر رمز", self.change_password),
                              ("🚫 فعال/غیرفعال", self.toggle_user)):
            button = QPushButton(text)
            button.clicked.connect(handler)
            users_row.addWidget(button)
        delete_user = danger_btn("🗑 حذف کاربر")
        delete_user.clicked.connect(self.delete_user)
        users_row.addWidget(delete_user)
        users_row.addStretch(1)
        users.addLayout(users_row)
        self.users_tree = table(["نام کاربری", "نام", "نقش", "وضعیت", "آخرین ورود"])
        self.users_tree.setMinimumHeight(160)
        users.addWidget(self.users_tree)
        layout.addWidget(self.users_card)
        if not security.can_access_settings(self.app.current_user):
            self.users_card.setVisible(False)

        # ---------------------------------------------------- نمایش موبایلی
        lan_card, lan = card("نمایش موبایلی (شبکهٔ محلی)")
        lan_row = QHBoxLayout()
        self.lan_toggle = QPushButton("روشن کردن")
        self.lan_toggle.clicked.connect(self.toggle_lan)
        lan_row.addWidget(self.lan_toggle)
        self.lan_label = muted("خاموش است.")
        lan_row.addWidget(self.lan_label, 1)
        copy = QPushButton("📋 کپی آدرس")
        copy.clicked.connect(self.copy_lan_url)
        lan_row.addWidget(copy)
        lan.addLayout(lan_row)
        layout.addWidget(lan_card)

        # ------------------------------------------------------------ درباره
        about_card, about = card("دربارهٔ برنامه")
        about.addWidget(muted(f"{APP_NAME} — نسخهٔ {VERSION}"))
        about.addWidget(muted(f"فایل اطلاعات: {self.store.db_path()}"))
        about.addWidget(muted(f"پوشهٔ پشتیبان: {self.store.backup_folder()}"))
        about_row = QHBoxLayout()
        open_data = QPushButton("📂 پوشهٔ اطلاعات")
        open_data.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.db_path().parent))))
        about_row.addWidget(open_data)
        check_db = QPushButton("🩺 بررسی سلامت حساب‌ها")
        check_db.clicked.connect(self.check_consistency)
        about_row.addWidget(check_db)
        sync_profit = QPushButton("🔄 هماهنگ‌سازی سود فروش")
        sync_profit.clicked.connect(self.sync_profits)
        about_row.addWidget(sync_profit)
        reset = danger_btn("♻️ بازنشانی تنظیمات")
        reset.clicked.connect(self.reset_settings)
        about_row.addWidget(reset)
        about_row.addStretch(1)
        about.addLayout(about_row)
        layout.addWidget(about_card)
        layout.addStretch(1)
        self.refresh()

    # ------------------------------------------------------------------ کمکی
    @staticmethod
    def _theme_mode() -> str:
        from ..ui import theme as theme_module
        return str(theme_module.mode())

    def refresh(self) -> None:
        self.shop_name.setText(self.store.shop_name() or "")
        self._refresh_logo_preview()
        self.shop_phone.setText(self.store.shop_phone() or "")
        self.shop_address.setText(self.store.shop_address() or "")
        rows = []
        try:
            backups = db_module.list_backups()[:30]
        except Exception:
            backups = []
        for path in backups:
            try:
                size = max(int(Path(path).stat().st_size) // 1024, 0)
                stamp = Path(path).stat().st_mtime
                from datetime import datetime
                when = datetime.fromtimestamp(stamp).strftime("%Y-%m-%d %H:%M")
            except OSError:
                size, when = 0, ""
            rows.append([Path(path).name, when, self.fmt.qty(size)])
        fill_table(self.backup_tree, rows)
        for index, path in enumerate(backups):
            cell = self.backup_tree.item(index, 0)
            if cell is not None:
                cell.setData(Qt.UserRole, str(path))
        self.backup_hint.setText(
            f"{self.fmt.qty(len(backups))} پشتیبان در {self.store.backup_folder()}")
        self._refresh_users()
        self._refresh_license()
        running = self.app.lan_server is not None
        self.lan_toggle.setText("خاموش کردن" if running else "روشن کردن")
        self.lan_label.setText(self.app.lan_url() if running else "خاموش است.")

    def _refresh_users(self) -> None:
        if not security.can_access_settings(self.app.current_user):
            return
        rows, ids = [], []
        try:
            users = self.store.users()
        except Exception:
            users = []
        for user in users:
            ids.append(user.get("id"))
            rows.append([str(user.get("username") or ""),
                         str(user.get("name") or "—"),
                         security.role_label(user.get("role")),
                         "فعال" if user.get("active") else "غیرفعال",
                         str(user.get("last_login") or "—")])
        fill_table(self.users_tree, rows, ids)

    # --------------------------------------------------------------- فروشگاه
    def _paper_changed(self, value: str) -> None:
        """اندازهٔ کاغذ همهٔ چاپ‌ها را ذخیره می‌کند (A4 یا A5)."""
        self.store.set_setting("paper_size", "A5" if str(value).upper() == "A5" else "A4")
        self.app.set_status(f"اندازهٔ کاغذ چاپ روی {value} تنظیم شد.")

    def _refresh_logo_preview(self) -> None:
        from PySide6.QtGui import QPixmap
        from ..core import assets

        try:
            path = self.store.shop_logo_path()
        except Exception:
            path = None
        if not path:
            path = assets.logo_png(64)
        pixmap = QPixmap(str(path)) if path else QPixmap()
        if pixmap.isNull():
            self.logo_preview.setPixmap(QPixmap())
            self.logo_preview.setText("بدون لوگو")
            return
        self.logo_preview.setText("")
        self.logo_preview.setPixmap(pixmap.scaled(
            64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def pick_logo(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "انتخاب لوگوی فروشگاه", "",
            "تصویر (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not path:
            return
        try:
            saved = self.store.set_shop_logo(path)
        except StoreError as exc:
            error(self, "لوگو ذخیره نشد", str(exc))
            return
        self._refresh_logo_preview()
        self.app.update_header_logo()
        info(self, "لوگو ثبت شد", f"لوگو ذخیره شد و از این پس در سربرگ چاپ‌ها می‌آید:\n{saved}")

    def clear_logo(self) -> None:
        if not confirm(self, "حذف لوگو",
                       "لوگوی فروشگاه برداشته شود و لوگوی پیش‌فرض برنامه چاپ شود؟"):
            return
        self.store.clear_shop_logo()
        self._refresh_logo_preview()
        self.app.update_header_logo()

    def save_shop(self) -> None:
        try:
            self.store.set_setting("shop_name", self.shop_name.text().strip())
            self.store.set_setting("shop_phone", self.shop_phone.text().strip())
            self.store.set_setting("shop_address", self.shop_address.text().strip())
        except Exception as exc:  # noqa: BLE001
            error(self, "ذخیره نشد", str(exc))
            return
        self.app.update_shop_name()
        self.app.update_header_logo()
        info(self, "ذخیره شد", "اطلاعات فروشگاه ذخیره شد.")

    def _fa_digits_changed(self, *_args) -> None:
        try:
            self.store.set_setting("fa_digits", "1" if self.fa_digits.isChecked() else "0")
        except Exception as exc:  # noqa: BLE001
            error(self, "ذخیره نشد", str(exc))
            return
        self.app.refresh_all()

    # --------------------------------------------------------------- پشتیبان
    def backup_now(self) -> None:
        default = Path(self.store.backup_folder()) / "backup-manual.db"
        path, _ = QFileDialog.getSaveFileName(self, "ذخیرهٔ پشتیبان", str(default),
                                              "DB (*.db)")
        if not path:
            return
        try:
            self.store.backup_to(path)
        except Exception as exc:  # noqa: BLE001
            error(self, "پشتیبان‌گیری نشد", str(exc))
            return
        self.refresh()
        info(self, "آماده شد", f"فایل پشتیبان ذخیره شد:\n{path}")

    def open_backups_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.backup_folder())))

    def _restore(self, path: str) -> None:
        if not confirm(self, "بازیابی اطلاعات",
                       "اطلاعات فعلی با این پشتیبان جایگزین می‌شود و برنامه بسته می‌شود. "
                       "ادامه می‌دهی؟", danger=True):
            return
        try:
            self.store.restore_from(path)
        except Exception as exc:  # noqa: BLE001
            error(self, "بازیابی نشد", str(exc))
            return
        info(self, "بازیابی شد",
             "اطلاعات از پشتیبان خوانده شد. برنامه بسته می‌شود؛ دوباره بازش کن.")
        self.app.on_close()

    def restore_backup(self) -> None:
        cell = self.backup_tree.currentRow()
        if cell < 0:
            warn(self, "انتخاب نشده", "یک پشتیبان را از فهرست انتخاب کن.")
            return
        item = self.backup_tree.item(cell, 0)
        path = item.data(Qt.UserRole) if item is not None else None
        if path:
            self._restore(str(path))

    def restore_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "بازیابی از فایل", "", "DB (*.db)")
        if path:
            self._restore(path)

    # ------------------------------------------------------------- لایسنس
    def _refresh_license(self) -> bool:
        """وضعیت لایسنس را نشان می‌دهد و دکمه‌های به‌روزرسانی را روشن/خاموش می‌کند."""
        state = licensing.status()
        self.license_label.setText(state["message"])
        active = bool(state["active"])
        self.check_btn.setEnabled(active)
        if not active:
            self.install_btn.setEnabled(False)
        self.license_code.setText(state["request_code"])
        self.license_code.setCursorPosition(0)
        return active

    def copy_license_code(self) -> None:
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(self.license_code.text())
        self.app.set_status("کد درخواست کپی شد؛ آن را برای فروشنده بفرستید.")

    def activate_license(self) -> None:
        """ثبت کد لایسنس دریافتی روی همین رایانه."""
        from PySide6.QtWidgets import QInputDialog
        text, ok = QInputDialog.getMultiLineText(
            self, "ثبت کد لایسنس",
            "کد لایسنس دریافتی را کامل اینجا بچسبانید:")
        if not ok or not str(text or "").strip():
            return
        try:
            payload = licensing.activate(text)
        except licensing.LicenseError as exc:
            error(self, "لایسنس ثبت نشد", str(exc))
            self._refresh_license()
            return
        self._refresh_license()
        customer = str(payload.get("c") or "")
        info(self, "لایسنس فعال شد",
             "این رایانه مجاز به دریافت و نصب نسخه‌های جدید است."
             + (f"\nمشتری: {customer}" if customer else ""))

    # ---------------------------------------------------------- به‌روزرسانی
    def check_update(self) -> None:
        if edition.is_demo():
            warn(self, "نسخهٔ آزمایشی",
                 "نسخهٔ آزمایشی خودکار به‌روزرسانی نمی‌شود. برای ادامهٔ کار، "
                 "نسخهٔ اصلی را از فروشنده بگیرید و نصب کنید؛ اطلاعات این نسخه "
                 "پاک نمی‌شود.")
            return
        if not self._refresh_license():
            warn(self, "لایسنس لازم است",
                 "برای بررسی و دریافت نسخهٔ جدید، اول کد لایسنس این رایانه را ثبت کنید.")
            return
        self.update_label.setText("در حال بررسی نسخهٔ جدید…")
        self.install_btn.setEnabled(False)
        try:
            latest = updater.fetch_latest(15)
        except Exception as exc:  # noqa: BLE001
            self.update_label.setText(f"نسخهٔ فعلی: {VERSION}")
            self.update_notes.setText(str(exc))
            warn(self, "بررسی به‌روزرسانی", str(exc))
            return
        self._latest = latest
        latest_version = updater.version_text(latest["version"])
        if updater.is_newer(latest["version"], VERSION):
            self.update_label.setText(
                f"نسخهٔ تازه پیدا شد: {latest_version} (نسخهٔ فعلی: {VERSION})")
            notes = updater.install_notes(latest.get("notes") or "", 600)
            # مهلت نسخهٔ فعلی هم اینجا ثبت می‌شود تا همان تاریخی که خودکار
            # شمرده می‌شود، با عدد نمایش‌داده‌شده یکی باشد.
            try:
                from ..core import versionlock
                deadline = versionlock.note_release(
                    latest["version"], str(latest.get("published_at") or ""))
            except Exception:  # noqa: BLE001
                deadline = {}
            from .update_prompt import fa_date
            if deadline.get("expired"):
                self.update_notes.setText(
                    f"مهلت استفاده از نسخهٔ {VERSION} تمام شده است (نسخهٔ تازه از "
                    f"{fa_date(deadline.get('started_at'))} منتشر شده). برنامه بدون "
                    "نصب این نسخه باز نمی‌شود.")
            elif deadline.get("deadline"):
                self.update_notes.setText(
                    (notes or "برای دیدن توضیحات، صفحهٔ انتشار را باز کن.")
                    + f"\n\nتا {fa_date(deadline.get('deadline'))} "
                    f"({deadline.get('days_left')} روز) با این نسخه می‌توانید کار کنید.")
            else:
                self.update_notes.setText(notes or "برای دیدن توضیحات، صفحهٔ انتشار را باز کن.")
            self.install_btn.setEnabled(True)
        else:
            self.update_label.setText(f"برنامه به‌روز است: {VERSION}")
            self.update_notes.setText("نسخهٔ جدیدتری برای نصب نیست.")

    def install_update(self) -> None:
        if edition.is_demo():
            warn(self, "نسخهٔ آزمایشی",
                 "نصب نسخهٔ جدید از داخل نسخهٔ آزمایشی انجام نمی‌شود؛ نسخهٔ اصلی "
                 "را جداگانه نصب کنید.")
            return
        state = licensing.status()
        if not state["active"]:
            warn(self, "لایسنس لازم است", state["message"])
            return
        latest = self._latest
        if not latest or not latest.get("url"):
            warn(self, "نسخهٔ جدید", "اول «بررسی نسخهٔ جدید» را بزن.")
            return
        if os.name != "nt":
            warn(self, "فقط ویندوز", "نصب خودکار به‌روزرسانی فقط روی ویندوز پشتیبانی می‌شود.")
            return
        # همان پوشه‌ای که شروع برنامه هم استفاده می‌کند تا بازمانده‌ها یک‌جا
        # پاک شوند (updater.cleanup_downloads).
        target = updater.download_dir() / updater.setup_name(latest["version"])
        target.parent.mkdir(parents=True, exist_ok=True)
        progress = QProgressDialog("دانلود نسخهٔ جدید…", "لغو", 0, 100, self)
        progress.setWindowTitle("به‌روزرسانی")
        progress.setLayoutDirection(Qt.RightToLeft)
        progress.setValue(0)

        def _on_progress(*args):
            total = 0
            done = 0
            if len(args) >= 2:
                done, total = args[0], args[1]
            elif args:
                done = args[0]
            if total:
                progress.setValue(int(min(done / total * 100, 100)))
            else:
                progress.setLabelText(f"دانلود… {self.fmt.money_t(done)} بایت")
            return not progress.wasCanceled()

        try:
            updater.download(str(latest["url"]), target,
                             expected_size=int(latest.get("size") or 0),
                             progress=_on_progress, timeout=120,
                             asset_id=int(latest.get("asset_id") or 0))
        except Exception as exc:  # noqa: BLE001
            progress.close()
            error(self, "دانلود نشد", str(exc))
            return
        progress.close()
        try:
            updater.backup_before_update(self.store, latest["version"])
            prepared = updater.prepare_update(target, latest["version"], os.getpid())
            updater.launch_helper(prepared)
        except Exception as exc:  # noqa: BLE001
            error(self, "نصب نشد", str(exc))
            return
        # کلید لایسنس هنگام شروع نصب مصرف می‌شود؛ برای نصب بعدی کلید تازه لازم است.
        self._refresh_license()
        info(self, "نصب شروع شد",
             "برنامه بسته می‌شود و نسخهٔ جدید نصب می‌گردد. اطلاعاتت حفظ می‌شود.\n\n"
             "این کد لایسنس مصرف شد؛ برای به‌روزرسانی بعدی از فروشنده کد تازه بگیرید.")
        self.app.on_close()

    # ---------------------------------------------------------------- کاربران
    def add_user(self) -> None:
        if UserFormDialog(self, self.store, self.fmt).exec():
            self.refresh()
            info(self, "ثبت شد", "کاربر جدید ثبت شد.")

    def _current_user(self):
        user_id = selected_id(self.users_tree)
        if user_id is None:
            warn(self, "انتخاب نشده", "اول یک کاربر را از فهرست انتخاب کن.")
            return None
        return self.store.user(int(user_id))

    def edit_user(self) -> None:
        user = self._current_user()
        if user and UserFormDialog(self, self.store, self.fmt, user).exec():
            self.refresh()

    def change_password(self) -> None:
        user = self._current_user()
        if not user:
            return
        from PySide6.QtWidgets import QInputDialog
        password, ok = QInputDialog.getText(self, "تغییر رمز",
                                            f"رمز تازه برای «{user.get('username')}»:",
                                            QLineEdit.Password)
        if not ok or not password:
            return
        try:
            self.store.set_user_password(int(user["id"]), password)
        except StoreError as exc:
            error(self, "رمز عوض نشد", str(exc))
            return
        info(self, "تغییر کرد", "رمز کاربر عوض شد.")

    def toggle_user(self) -> None:
        user = self._current_user()
        if not user:
            return
        if str(user.get("role")) == "owner":
            warn(self, "مدیر اصلی", "حساب مدیر اصلی غیرفعال نمی‌شود.")
            return
        try:
            self.store.update_user(int(user["id"]), active=not bool(user.get("active")))
        except StoreError as exc:
            error(self, "انجام نشد", str(exc))
            return
        self.refresh()

    def delete_user(self) -> None:
        user = self._current_user()
        if not user:
            return
        if str(user.get("role")) == "owner":
            warn(self, "مدیر اصلی", "حساب مدیر اصلی حذف نمی‌شود.")
            return
        if not confirm(self, "حذف کاربر", f"کاربر «{user.get('username')}» حذف شود؟",
                       danger=True):
            return
        try:
            self.store.delete_user(int(user["id"]))
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.refresh()

    # ------------------------------------------------------- نمایش موبایلی
    def toggle_lan(self) -> None:
        try:
            if self.app.lan_server is None:
                server = self.app.start_lan()
                if server is None:
                    warn(self, "روشن نشد", "نمایش موبایلی شروع نشد؛ پورت و شبکه را بررسی کن.")
            else:
                self.app.stop_lan()
        except Exception as exc:  # noqa: BLE001
            error(self, "خطا", str(exc))
        self.refresh()

    def copy_lan_url(self) -> None:
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(self.app.lan_url())
        info(self, "کپی شد", "آدرس نمایش موبایلی کپی شد.")

    # --------------------------------------------------------------- درباره
    def check_consistency(self) -> None:
        try:
            problems = self.store.consistency_check()
        except Exception as exc:  # noqa: BLE001
            error(self, "بررسی نشد", str(exc))
            return
        if problems:
            warn(self, "ایراد پیدا شد", "\n".join(problems[:20]))
        else:
            info(self, "سالم است", "همهٔ محاسبات انبار و حساب‌ها درست است.")

    def sync_profits(self) -> None:
        """کنترل سود فروش با دفتر خرید و اصلاح سطرهای ناهماهنگ."""
        try:
            report = self.store.sync_sale_costs(apply=False)
        except Exception as exc:  # noqa: BLE001
            error(self, "بررسی نشد", str(exc))
            return
        if not report["lines"]:
            info(self, "هماهنگ است",
                 "سود همهٔ فاکتورهای فروش با دفتر خرید و انبار می‌خواند.")
            return
        if not confirm(
                self, "هماهنگ‌سازی سود",
                f"{self.fmt.qty(report['lines'])} سطر فروش با دفتر خرید هماهنگ "
                f"نیست و با اصلاح، جمع سود {self.fmt.money_t(report['profit_delta'])} "
                "تغییر می‌کند.\n\nاصلاح شود؟"):
            return
        try:
            result = self.store.sync_sale_costs()
        except Exception as exc:  # noqa: BLE001
            error(self, "هماهنگ نشد", str(exc))
            return
        info(self, "هماهنگ شد",
             f"{self.fmt.qty(result['lines'])} سطر در "
             f"{self.fmt.qty(result['invoices'])} فاکتور اصلاح شد.\n"
             f"تغییر جمع سود: {self.fmt.money_t(result['profit_delta'])}")
        try:
            self.app.refresh_all()
        except Exception:  # noqa: BLE001
            pass
        self.refresh()

    def reset_settings(self) -> None:
        if not security.can_access_settings(self.app.current_user):
            warn(self, "دسترسی", "این کار فقط برای مدیر اصلی است.")
            return
        if not confirm(self, "بازنشانی تنظیمات",
                       "تنظیمات ظاهری و نام فروشگاه به حالت اولیه برمی‌گردد. "
                       "فاکتورها و کالاها دست نمی‌خورند. ادامه؟", danger=True):
            return
        try:
            path = self.store.reset_to_defaults()
        except Exception as exc:  # noqa: BLE001
            error(self, "بازنشانی نشد", str(exc))
            return
        info(self, "بازنشانی شد", f"تنظیمات اولیه اعمال شد.\nپشتیبان: {path}")
        self.app.on_close()
