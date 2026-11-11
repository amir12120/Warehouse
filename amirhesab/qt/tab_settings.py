# -*- coding: utf-8 -*-
from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QVBoxLayout, QWidget,
)

from .. import APP_NAME, VERSION
from .widgets import card, error, info, primary_btn, warn


class SettingsTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        c, cl = card("تنظیمات فروشگاه")
        row = QHBoxLayout()
        row.addWidget(QLabel("نام فروشگاه:"))
        self.shop_name = QLineEdit(self.store.shop_name() or "")
        row.addWidget(self.shop_name)
        row.addWidget(QLabel("تلفن:"))
        self.shop_phone = QLineEdit(self.store.shop_phone() or "")
        row.addWidget(self.shop_phone)
        cl.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("آدرس:"))
        self.shop_address = QLineEdit(self.store.shop_address() or "")
        row2.addWidget(self.shop_address)
        save = primary_btn("ذخیره")
        save.clicked.connect(self.save_shop)
        row2.addWidget(save)
        cl.addLayout(row2)
        layout.addWidget(c)

        c2, cl2 = card("ظاهر")
        row3 = QHBoxLayout()
        row3.addWidget(QLabel("پوسته:"))
        self.theme = QComboBox()
        self.theme.addItems(["روشن", "تیره"])
        from ..ui import theme as theme_mod
        self.theme.setCurrentIndex(1 if theme_mod.mode() == "dark" else 0)
        self.theme.currentIndexChanged.connect(
            lambda i: self.app.set_theme_mode("dark" if i else "light"))
        row3.addWidget(self.theme)
        bigger = QPushButton("بزرگ‌تر کردن نوشته")
        bigger.clicked.connect(self.app.zoom_in)
        smaller = QPushButton("کوچک‌تر")
        smaller.clicked.connect(self.app.zoom_out)
        reset = QPushButton("اندازهٔ پیش‌فرض")
        reset.clicked.connect(self.app.zoom_reset)
        row3.addWidget(bigger)
        row3.addWidget(smaller)
        row3.addWidget(reset)
        cl2.addLayout(row3)
        layout.addWidget(c2)

        c3, cl3 = card("پشتیبان و بازیابی")
        backup = QPushButton("⬇️ پشتیبان‌گیری")
        backup.clicked.connect(self.backup)
        restore = QPushButton("بازیابی از فایل")
        restore.clicked.connect(self.restore)
        cl3.addWidget(backup)
        cl3.addWidget(restore)
        layout.addWidget(c3)

        c4, cl4 = card("نسخه")
        cl4.addWidget(QLabel(f"{APP_NAME} — نسخهٔ {VERSION}"))
        layout.addWidget(c4, 1)

    def save_shop(self):
        try:
            self.store.set_setting("shop_name", self.shop_name.text().strip())
            self.store.set_setting("shop_phone", self.shop_phone.text().strip())
            self.store.set_setting("shop_address", self.shop_address.text().strip())
        except Exception as exc:
            error(self, "ذخیره نشد", str(exc))
            return
        self.app.update_shop_name()
        info(self, "ذخیره شد", "اطلاعات فروشگاه ذخیره شد.")

    def backup(self):
        path, _ = QFileDialog.getSaveFileName(self, "ذخیرهٔ پشتیبان", "backup.db", "DB (*.db)")
        if not path:
            return
        try:
            self.store.backup_to(path)
        except Exception as exc:
            error(self, "پشتیبان‌گیری نشد", str(exc))
            return
        info(self, "آماده شد", f"فایل ذخیره شد:\n{path}")

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "بازیابی", "", "DB (*.db)")
        if not path:
            return
        try:
            self.store.restore_from(path)
        except Exception as exc:
            error(self, "بازیابی نشد", str(exc))
            return
        self.app.refresh_all()
        info(self, "بازیابی شد", "اطلاعات از فایل پشتیبان خوانده شد.")

    def start_update(self):
        info(self, "به‌روزرسانی", "به‌روزرسانی از داخل برنامه در نسخهٔ Qt هنوز به گیت‌هاب وصل نشده است.")

    def refresh(self):
        self.shop_name.setText(self.store.shop_name() or "")
        self.shop_phone.setText(self.store.shop_phone() or "")
        self.shop_address.setText(self.store.shop_address() or "")
