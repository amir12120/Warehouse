# -*- coding: utf-8 -*-
"""به‌روزرسانی هنگام باز شدن برنامه.

اگر روی گیت‌هاب نسخهٔ تازه‌تری منتشر شده باشد، همان لحظهٔ باز شدن برنامه به
کاربر خبر می‌دهیم، کد لایسنس همین رایانه را می‌خواهیم و با تأیید او بستهٔ نصب
دانلود و نصب می‌شود. فایل دانلودشده بعد از نصب موفق پاک می‌شود (اسکریپت کمکی
``updater`` آن را برمی‌دارد و بقایای به‌روزرسانی‌های قبلی هم در شروع پاک
می‌شوند).

بررسی نسخه عمداً بدون لایسنس انجام می‌شود تا کاربر تا وقتی کد لایسنس را وارد
نکرده هم بداند نسخهٔ تازه‌ای آمده است؛ خودِ دانلود و نصب همیشه لایسنس معتبر
می‌خواهد (``licensing.require``).
"""

from __future__ import annotations

import os
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit,
                               QProgressDialog, QPushButton, QVBoxLayout)

from .. import VERSION
from ..core import edition, jalali, licensing, updater, versionlock
from .dialogs import BaseDialog
from .widgets import error, muted, primary_btn, warn

SKIP_ENV = "AMIRHESAB_SKIP_UPDATE_CHECK"
_FALSE = ("", "0", "false", "no", "off")


def fa_date(value: Any) -> str:
    """تاریخ ISO ← تاریخ شمسی برای نمایش در پیام‌ها («۱۴۰۵/۰۹/۰۸»)."""
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        moment = datetime.fromisoformat(text[:19])
    except ValueError:
        return text
    return jalali.format_j(*jalali.to_jalali(moment), fa=True)


def enabled() -> bool:
    """آیا بررسی خودکار به‌روزرسانی در این اجرا انجام شود؟"""
    if str(os.environ.get(SKIP_ENV) or "").strip().lower() not in _FALSE:
        return False
    # نسخهٔ آزمایشی هیچ‌وقت خودش را به‌روزرسانی نمی‌کند: بستهٔ عمومی، نسخهٔ
    # اصلی است و نصب بی‌صدای آن یعنی دور زدن لایسنس و مهلت آزمایشی.
    if edition.is_demo():
        return False
    # نصب خودکار فقط روی ویندوز انجام می‌شود؛ روی بقیه سکوها مزاحم نمی‌شویم.
    return sys.platform == "win32"


class StartupUpdateDialog(BaseDialog):
    """اعلام نسخهٔ جدید + گرفتن کد لایسنس برای شروع دانلود و نصب."""

    def __init__(self, parent, latest: Dict[str, Any], state: Dict[str, Any],
                 deadline: Optional[Dict[str, Any]] = None):
        super().__init__(parent, "نسخهٔ جدید برنامه", width=660, height=0)
        self.install = False
        self.license_text = ""
        self.active = bool(state.get("active"))
        self.expired = bool(deadline and deadline.get("expired"))
        version = updater.version_text(latest.get("version"))
        self.body.addWidget(QLabel(
            f"نسخهٔ تازهٔ {version} روی گیت‌هاب منتشر شده است.\n"
            f"نسخهٔ فعلی این رایانه: {VERSION}"))
        if deadline and deadline.get("expired"):
            notice = QLabel(
                f"مهلت استفاده از نسخهٔ {VERSION} تمام شده است: نسخهٔ تازه از "
                f"{fa_date(deadline.get('started_at'))} منتشر شده و مهلت "
                f"{deadline.get('grace_days')} روزهٔ آن گذشته است.\n"
                "برای ادامهٔ کار باید همین حالا نسخهٔ تازه نصب شود.")
            notice.setWordWrap(True)
            notice.setStyleSheet("color:#b3261e; font-weight:600;")
            self.body.addWidget(notice)
        elif deadline and deadline.get("deadline"):
            self.body.addWidget(muted(
                f"تا {fa_date(deadline.get('deadline'))}"
                f" ({deadline.get('days_left')} روز) می‌توانید با این نسخه کار "
                f"کنید؛ بعد از آن فقط نسخهٔ تازه باز می‌شود."))
        notes = updater.install_notes(str(latest.get("notes") or ""), 900)
        notes_label = muted(notes or "برای دیدن توضیحات نسخه، صفحهٔ انتشار را باز کنید.")
        notes_label.setMaximumHeight(190)
        self.body.addWidget(notes_label)

        if self.active:
            self.body.addWidget(muted(
                "لایسنس این رایانه فعال است و با شروع نصب مصرف می‌شود. اگر کد "
                "لایسنس تازه‌ای گرفته‌اید، همان را پایین بچسبانید."))
        else:
            self.body.addWidget(muted(
                "برای دریافت این نسخه، کد لایسنس همین رایانه را از فروشنده "
                "بگیرید و پایین بچسبانید."))

        code_row = QHBoxLayout()
        code_row.addWidget(muted("کد درخواست این رایانه:"))
        self.request_edit = QLineEdit(str(state.get("request_code") or ""))
        self.request_edit.setReadOnly(True)
        self.request_edit.setCursorPosition(0)
        code_row.addWidget(self.request_edit, 1)
        copy = QPushButton("📋 کپی")
        copy.clicked.connect(self._copy_request)
        code_row.addWidget(copy)
        self.body.addLayout(code_row)

        key_row = QHBoxLayout()
        key_row.addWidget(muted("کد لایسنس:"))
        self.license_edit = QLineEdit()
        self.license_edit.setPlaceholderText("AHES1.…")
        key_row.addWidget(self.license_edit, 1)
        self.body.addLayout(key_row)

        actions = QHBoxLayout()
        install = primary_btn("⬇️ دانلود و نصب نسخهٔ جدید")
        install.clicked.connect(self.accept)
        actions.addWidget(install)
        later = QPushButton("بستن برنامه" if self.expired else "بعداً")
        later.clicked.connect(self.reject)
        actions.addWidget(later)
        actions.addStretch(1)
        self.body.addLayout(actions)

    def _copy_request(self) -> None:
        QApplication.clipboard().setText(self.request_edit.text())

    def accept(self) -> None:  # noqa: N802 - امضای Qt
        key = self.license_edit.text().strip()
        if not self.active and not key:
            warn(self, "کد لایسنس لازم است",
                 "برای دانلود و نصب نسخهٔ جدید، کد لایسنس همین رایانه را وارد کنید.")
            return
        self.license_text = key
        self.install = True
        super().accept()


class _Watcher(QObject):
    """سیگنال‌ها را از رشتهٔ پس‌زمینه به رشتهٔ رابط کاربری می‌آورد."""

    latest = Signal(object)
    failed = Signal(str)
    blocked = Signal(object)
    progress = Signal(int, int)
    downloaded = Signal(str)
    download_failed = Signal(str)


class StartupUpdate:
    """بررسی نسخهٔ جدید در شروع برنامه و اجرای دانلود/نصب با تأیید کاربر."""

    def __init__(self, app):
        self.app = app
        self.latest: Dict[str, Any] = {}
        self.target: Optional[Path] = None
        self._progress: Optional[QProgressDialog] = None
        self.expired: Dict[str, Any] = {}
        self._watcher = _Watcher()
        self._watcher.setParent(app.root)
        self._watcher.latest.connect(self._on_latest)
        self._watcher.failed.connect(self._on_failed)
        self._watcher.blocked.connect(self._on_blocked)
        self._watcher.progress.connect(self._on_progress)
        self._watcher.downloaded.connect(self._on_downloaded)
        self._watcher.download_failed.connect(self._on_download_failed)

    # ------------------------------------------------------------- بررسی نسخه
    def start(self) -> None:
        try:
            updater.cleanup_downloads()
        except Exception:  # noqa: BLE001 - پاک‌سازی قبلی نباید شروع را بشکند
            pass
        # اگر مهلت نسخهٔ فعلی قبلاً (در اجراهای پیشین) تمام شده باشد، حتی بدون
        # اینترنت هم این نسخه باز نمی‌ماند؛ یادداشت مهلت بیرون از پوشهٔ برنامه
        # است و با پشتیبان‌گیری/نصب دوباره پاک نمی‌شود.
        try:
            self.expired = versionlock.update_required()
        except Exception:  # noqa: BLE001
            self.expired = {}
        threading.Thread(target=self._fetch, daemon=True).start()

    def _fetch(self) -> None:
        try:
            info = updater.fetch_latest(12, need_license=False)
        except Exception as exc:  # noqa: BLE001 - پیام برای کاربر
            if self.expired:
                payload = dict(self.expired)
                payload["error"] = str(exc)
                self._watcher.blocked.emit(payload)
                return
            self._watcher.failed.emit(str(exc))
            return
        self._watcher.latest.emit(info)

    def _on_failed(self, message: str) -> None:
        # بی‌اینترنتی یا نبود لایسنس نباید باز شدن برنامه را مختل کند.
        first = (message or "").strip().splitlines()[0] if message else ""
        self.app.set_status(f"بررسی نسخهٔ جدید انجام نشد: {first}")

    def _on_blocked(self, payload) -> None:
        """مهلت نسخهٔ فعلی تمام شده و بررسی آنلاین هم ممکن نیست."""
        payload = payload if isinstance(payload, dict) else {}
        version = str(payload.get("version") or "")
        text = (f"نسخهٔ {version} از {fa_date(payload.get('started_at'))} منتشر شده و "
                f"مهلت {payload.get('grace_days')} روزهٔ این نسخه ({VERSION}) "
                "تمام شده است.\n\nبرای ادامهٔ کار، اینترنت را وصل کنید و نسخهٔ تازه "
                "را نصب کنید.")
        detail = str(payload.get("error") or "").strip()
        if detail:
            text += f"\n\nجزئیات بررسی نسخهٔ جدید: {detail.splitlines()[0]}"
        error(self.app.root, "مهلت این نسخه تمام شده", text)
        QTimer.singleShot(200, self.app.root.close)

    def _on_latest(self, info) -> None:
        if not isinstance(info, dict) or not updater.is_newer(info.get("version"), VERSION):
            self.app.set_status(f"برنامه به‌روز است (نسخهٔ {VERSION}).")
            return
        self.latest = dict(info)
        # مهلت استفاده از نسخهٔ فعلی: از تاریخ انتشار نسخهٔ تازه روی گیت‌هاب
        # (و اگر تاریخ نداشت، از اولین باری که این نسخه دیده شده) شمرده می‌شود.
        try:
            deadline = versionlock.note_release(
                info.get("version"), str(info.get("published_at") or ""))
        except Exception:  # noqa: BLE001
            deadline = dict(self.expired) if self.expired else {}
        expired = bool(deadline.get("expired"))
        try:
            state = licensing.status()
        except Exception:  # noqa: BLE001
            state = {"active": False, "request_code": "", "message": ""}
        dialog = StartupUpdateDialog(self.app.root, self.latest, state, deadline)
        if dialog.exec() != QDialog.Accepted or not dialog.install:
            if expired:
                self.app.set_status(
                    "مهلت این نسخه تمام شده است؛ برای ادامه باید نسخهٔ تازه نصب شود.")
                QTimer.singleShot(200, self.app.root.close)
            else:
                self.app.set_status("به‌روزرسانی به بعد موکول شد.")
            return
        try:
            if dialog.license_text:
                licensing.activate(dialog.license_text)
            licensing.require()
        except licensing.LicenseError as exc:
            error(self.app.root, "کد لایسنس لازم است", str(exc))
            if expired:
                QTimer.singleShot(200, self.app.root.close)
            return
        self._start_download()

    # ---------------------------------------------------------------- دانلود
    def _start_download(self) -> None:
        self.target = updater.download_dir() / updater.setup_name(self.latest["version"])
        progress = QProgressDialog("دانلود نسخهٔ جدید…", "", 0, 100, self.app.root)
        progress.setWindowTitle("به‌روزرسانی")
        progress.setLayoutDirection(Qt.RightToLeft)
        progress.setCancelButton(None)
        progress.setMinimumDuration(0)
        progress.setAutoClose(False)
        progress.setValue(0)
        progress.show()
        self._progress = progress
        threading.Thread(target=self._download_worker, daemon=True).start()

    def _download_worker(self) -> None:
        info = self.latest
        try:
            path = updater.download(
                str(info.get("url") or ""), self.target,
                expected_size=int(info.get("size") or 0),
                progress=lambda done, total: self._watcher.progress.emit(
                    int(done), int(total or 0)),
                timeout=180, asset_id=int(info.get("asset_id") or 0))
        except Exception as exc:  # noqa: BLE001 - پیام برای کاربر
            self._watcher.download_failed.emit(str(exc))
            return
        self._watcher.downloaded.emit(str(path))

    def _on_progress(self, done: int, total: int) -> None:
        if self._progress is None:
            return
        if total:
            self._progress.setValue(int(min(done / total * 100, 100)))
        else:
            self._progress.setLabelText(f"دانلود… {done // 1024} کیلوبایت")

    def _close_progress(self) -> None:
        if self._progress is not None:
            self._progress.close()
            self._progress = None

    def _on_download_failed(self, message: str) -> None:
        self._close_progress()
        error(self.app.root, "دانلود نسخهٔ جدید ممکن نشد", message)

    def _on_downloaded(self, path: str) -> None:
        self._close_progress()
        try:
            updater.backup_before_update(self.app.store, self.latest["version"])
            prepared = updater.prepare_update(Path(path), self.latest["version"], os.getpid())
            updater.launch_helper(prepared)
        except Exception as exc:  # noqa: BLE001 - پیام برای کاربر
            error(self.app.root, "نصب نسخهٔ جدید ممکن نشد", str(exc))
            return
        self.app.set_status("نصب نسخهٔ جدید شروع شد؛ برنامه دوباره باز می‌شود.")
        # بستن برنامه تا نصب‌کننده بتواند فایل اجرایی را جای‌گزین کند.
        QTimer.singleShot(400, self.app.root.close)


__all__ = ["SKIP_ENV", "enabled", "StartupUpdateDialog", "StartupUpdate"]
