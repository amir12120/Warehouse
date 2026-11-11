# -*- coding: utf-8 -*-
from __future__ import annotations
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QComboBox, QFileDialog, QMessageBox)
from PySide6.QtCore import Qt
from .widgets import card, info, warn, error, confirm, primary_btn

class SettingsTab(QWidget):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app; self.store = app.store; self.fmt = app.fmt
        self._data_epoch = None
        layout = QVBoxLayout(self)
        c, cl = card("تنظیمات و پشتیبان")
        row = QHBoxLayout()
        row.addWidget(QLabel("نام فروشگاه:"))
        self.shop_name = QLineEdit(self.store.shop_name() or "")
        row.addWidget(self.shop_name)
        save = primary_btn("ذخیره"); save.clicked.connect(self.save_shop)
        row.addWidget(save)
        cl.addLayout(row)
        backup = QPushButton("⬇️ پشتیبان‌گیری"); backup.clicked.connect(self.backup)
        cl.addWidget(backup)
        layout.addWidget(c, 1)

    def save_shop(self):
        try:
            self.store.set_setting("shop_name", self.shop_name.text().strip())
        except Exception as exc:
            error(self, "ذخیره نشد", str(exc)); return
        self.app.update_shop_name()
        info(self, "ذخیره شد", "نام فروشگاه ذخیره شد.")

    def backup(self):
        path, _ = QFileDialog.getSaveFileName(self, "ذخیرهٔ پشتیبان", "backup.db", "DB (*.db)")
        if not path: return
        try:
            import shutil
            shutil.copyfile(self.store.db_path(), path)
        except Exception as exc:
            error(self, "پشتیبان‌گیری نشد", str(exc)); return
        info(self, "آماده شد", f"فایل ذخیره شد:\n{path}")

    def start_update(self):
        info(self, "به‌روزرسانی", "به‌روزرسانی از داخل برنامه در نسخهٔ Qt در دست توسعه است.")

    def refresh(self):
        self.shop_name.setText(self.store.shop_name() or "")
