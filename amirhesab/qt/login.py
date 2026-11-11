# -*- coding: utf-8 -*-
from __future__ import annotations

import sys
from typing import Any, Dict, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QDialog, QFormLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout,
)

from .. import APP_NAME
from ..core import security
from ..core.services import StoreError
from .style import qss
from .widgets import error as show_error


class LoginDialog(QDialog):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.user: Optional[Dict[str, Any]] = None
        self.setup = not store.has_users()
        self.setWindowTitle(f"ورود به {APP_NAME}")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setStyleSheet(qss())
        self.setMinimumWidth(420)

        root = QVBoxLayout(self)
        title = QLabel("اولین اجرا — حساب مدیر اصلی را بسازید" if self.setup
                       else "با نام کاربری و رمز خود وارد شوید")
        title.setAlignment(Qt.AlignCenter)
        root.addWidget(title)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        self.username = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        form.addRow("نام کاربری", self.username)
        self.display_name = None
        self.repeat = None
        if self.setup:
            self.display_name = QLineEdit()
            form.addRow("نام نمایشی", self.display_name)
        form.addRow("رمز عبور", self.password)
        if self.setup:
            self.repeat = QLineEdit()
            self.repeat.setEchoMode(QLineEdit.Password)
            form.addRow("تکرار رمز", self.repeat)
        root.addLayout(form)

        go = QPushButton("ورود")
        go.setObjectName("primary")
        go.clicked.connect(self.submit)
        root.addWidget(go)
        self.password.returnPressed.connect(self.submit)

    def submit(self):
        user = self.username.text().strip()
        pwd = self.password.text()
        try:
            if self.setup:
                if self.repeat and pwd != self.repeat.text():
                    show_error(self, "ورود", "تکرار رمز با رمز یکی نیست.")
                    return
                name = (self.display_name.text().strip() if self.display_name else "") or "مدیر اصلی"
                self.user = self.store.create_owner(user, pwd, name)
            else:
                found = self.store.authenticate(user, pwd)
                if not found:
                    show_error(self, "ورود", "نام کاربری یا رمز نادرست است.")
                    return
                self.user = found
        except StoreError as exc:
            show_error(self, "ورود", str(exc))
            return
        except Exception as exc:
            show_error(self, "ورود", str(exc))
            return
        self.accept()


def ensure_qt_app() -> QApplication:
    """مطمئن شو پیش از ساخت هر QWidget، QApplication ساخته شده است.

    پنجرهٔ ورود پیش از پنجرهٔ اصلی ساخته می‌شود؛ اگر QApplication نباشد Qt با
    خطای «Must construct a QApplication before a QWidget» بسته می‌شود (در نسخهٔ
    بسته‌بندی‌شده بدون هیچ پیامی).
    """
    existing = QApplication.instance()
    if existing is not None:
        return existing
    application = QApplication(sys.argv)
    application.setLayoutDirection(Qt.RightToLeft)
    return application


class ChangeAccountDialog(QDialog):
    """تغییر اجباری نام کاربری و رمز در اولین ورود (admin/1111)."""

    def __init__(self, store, user, parent=None):
        super().__init__(parent)
        self.store = store
        self.user_in = dict(user or {})
        self.user: Optional[Dict[str, Any]] = None
        self.setWindowTitle(f"تغییر نام کاربری و رمز — {APP_NAME}")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setStyleSheet(qss())
        self.setMinimumWidth(440)

        root = QVBoxLayout(self)
        title = QLabel("اولین ورود مدیر اصلی")
        title.setAlignment(Qt.AlignCenter)
        root.addWidget(title)
        hint = QLabel(
            "برای امنیت، نام کاربری و رمز پیش‌فرض (admin / 1111) را عوض کنید. "
            "این درخواست فقط همین یک بار نشان داده می‌شود."
        )
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignCenter)
        root.addWidget(hint)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        self.username = QLineEdit(str(self.user_in.get("username") or ""))
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.repeat = QLineEdit()
        self.repeat.setEchoMode(QLineEdit.Password)
        form.addRow("نام کاربری تازه", self.username)
        form.addRow("رمز تازه", self.password)
        form.addRow("تکرار رمز تازه", self.repeat)
        root.addLayout(form)

        go = QPushButton("ذخیره و ادامه")
        go.setObjectName("primary")
        go.clicked.connect(self.submit)
        root.addWidget(go)
        self.repeat.returnPressed.connect(self.submit)

    def submit(self):
        username = security.normalize_username(self.username.text())
        password = self.password.text()
        problem = (security.username_problem(username)
                   or security.password_problem(password))
        if not problem and security.normalize_password(password) != \
                security.normalize_password(self.repeat.text()):
            problem = "رمز و تکرار آن یکسان نیستند."
        if problem:
            show_error(self, "تغییر حساب", problem)
            return
        try:
            self.user = self.store.complete_account_setup(
                int(self.user_in["id"]), username, password)
        except StoreError as exc:
            show_error(self, "تغییر حساب", str(exc))
            return
        self.accept()


def ask_login(store) -> Optional[Dict[str, Any]]:
    ensure_qt_app()
    dlg = LoginDialog(store)
    if dlg.exec() == QDialog.Accepted:
        return dlg.user
    return None


def ask_change_account(store, user) -> Optional[Dict[str, Any]]:
    ensure_qt_app()
    dlg = ChangeAccountDialog(store, user)
    if dlg.exec() == QDialog.Accepted:
        return dlg.user
    return None
