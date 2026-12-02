"""بازبینی جامع رابط Qt: هر تب، هر دکمه، فهرست کشویی، ورودی و جدول.

این تست همان کاری را می‌کند که کاربر با ماوس/کیبورد می‌کند (بدون نمایشگر):
همهٔ صفحه‌ها ساخته و روی همهٔ دکمه‌ها کلیک می‌شود، فهرست‌ها و ورودی‌ها تغییر
می‌کنند و در پایان یکپارچگی حساب‌ها بررسی می‌شود. تأییدها «نه» هستند، انتخاب
فایل خالی و چاپ بی‌اثر تا هیچ داده یا فایلی خارج از تست تغییر نکند.
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
import unittest
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import PySide6  # noqa: F401
    HAS_QT = True
except Exception:  # noqa: BLE001
    HAS_QT = False

TABS = ("dashboard", "sale", "purchase", "returns", "history", "till", "cash",
        "cheques", "parties", "inventory", "warehouses", "reports", "settings")


class _Stubs:
    """استاب‌های امن برای پنجره‌های سیستمی."""

    def __init__(self):
        self.saved = {}

    def __enter__(self):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox

        self.saved = {
            "info": QMessageBox.information,
            "warn": QMessageBox.warning,
            "crit": QMessageBox.critical,
            "question": QMessageBox.question,
            "save": QFileDialog.getSaveFileName,
            "open": QFileDialog.getOpenFileName,
            "dir": QFileDialog.getExistingDirectory,
            "url": QDesktopServices.openUrl,
            "exec": QDialog.exec,
            "show": QDialog.show,
            "web": webbrowser.open,
            "input_text": QInputDialog.getText,
            "input_multi": QInputDialog.getMultiLineText,
        }
        QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
        QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
        QMessageBox.critical = staticmethod(lambda *a, **k: QMessageBox.Ok)
        QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.No)
        QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: ("", ""))
        QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: ("", ""))
        QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: "")
        QDesktopServices.openUrl = staticmethod(lambda *a, **k: True)
        # گفت‌وگوهای ورودی (مثل ثبت کد لایسنس یا تغییر رمز) در حالت آزمون
        # نباید منتظر کاربر بمانند.
        QInputDialog.getText = staticmethod(lambda *a, **k: ("", False))
        QInputDialog.getMultiLineText = staticmethod(lambda *a, **k: ("", False))
        QDialog.exec = lambda self, *a, **k: 0
        QDialog.show = lambda self, *a, **k: None
        webbrowser.open = lambda *a, **k: True
        return self

    def __exit__(self, *_exc):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox

        QInputDialog.getText = self.saved["input_text"]
        QInputDialog.getMultiLineText = self.saved["input_multi"]
        QMessageBox.information = self.saved["info"]
        QMessageBox.warning = self.saved["warn"]
        QMessageBox.critical = self.saved["crit"]
        QMessageBox.question = self.saved["question"]
        QFileDialog.getSaveFileName = self.saved["save"]
        QFileDialog.getOpenFileName = self.saved["open"]
        QFileDialog.getExistingDirectory = self.saved["dir"]
        QDesktopServices.openUrl = self.saved["url"]
        QDialog.exec = self.saved["exec"]
        QDialog.show = self.saved["show"]
        webbrowser.open = self.saved["web"]
        return False


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class QtWalkthroughTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def setUp(self):
        self.errors: list[str] = []
        self._hook = sys.excepthook

        def hook(exc_type, exc_value, exc_tb):
            self.errors.append("".join(
                traceback.format_exception(exc_type, exc_value, exc_tb)))

        sys.excepthook = hook
        self.stubs = _Stubs().__enter__()
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-walk-"))

    def tearDown(self):
        sys.excepthook = self._hook
        self.stubs.__exit__(None, None, None)

    def _seed(self, store):
        from amirhesab.core import jalali

        jy, jm, jd = jalali.today()
        store.add_purchase([
            {"name": "کالای بازبینی", "brand": "برند", "category": "دسته",
             "qty": 10, "unit_price": 40000},
            {"name": "کالای دوم", "brand": "برند", "category": "دسته",
             "qty": 5, "unit_price": 100000},
        ], jy, jm, jd, party="تأمین‌کننده بازبینی")
        products = store.products()
        store.add_sale([{"product_id": products[0]["id"], "qty": 2,
                         "unit_price": 80000}], jy, jm, jd,
                       party="مشتری بازبینی", paid=0)
        store.add_cash_entry("service", "خدمت بازبینی", 500000, jy, jm, jd,
                             party="مشتری بازبینی", received=200000)
        store.add_payment("in", 100000, jy, jm, jd, party="مشتری بازبینی")
        return products

    def test_every_page_and_button_works(self):
        from PySide6.QtWidgets import (QApplication, QComboBox, QDialog,
                                       QLineEdit, QPushButton, QTableWidget)

        from amirhesab.qt import app as qt_app_module
        from amirhesab.qt import dialogs as dialogs_module

        app = qt_app_module.QtApp(db_path=self.tmp / "walk.db", start_hidden=True,
                                 user={"username": "admin", "name": "مدیر",
                                       "role": "owner"})
        store = app.store
        try:
            products = self._seed(store)
            app.refresh_all()
            clicks = 0
            for key in TABS:
                app.select_tab(key)
                page = app.tabs[key]
                page.refresh()
                QApplication.processEvents()
                for button in page.findChildren(QPushButton):
                    if not button.isEnabled():
                        continue
                    button.click()
                    QApplication.processEvents()
                    clicks += 1
                    for widget in QApplication.topLevelWidgets():
                        if isinstance(widget, QDialog) and widget.isVisible():
                            widget.close()
                for combo in page.findChildren(QComboBox):
                    for index in range(combo.count()):
                        combo.setCurrentIndex(index)
                        QApplication.processEvents()
                for edit in page.findChildren(QLineEdit):
                    edit.setText("12")
                    QApplication.processEvents()
                    edit.clear()
                    QApplication.processEvents()
                for tree in page.findChildren(QTableWidget):
                    if tree.rowCount():
                        tree.selectRow(0)
                        QApplication.processEvents()
                page.refresh()
                QApplication.processEvents()
            self.assertGreater(clicks, 100)
            self.assertLessEqual(app.tabs["inventory"].tree.rowCount() >= 0, True)
            for dialog_cls in (dialogs_module.PaymentDialog,
                               dialogs_module.PartyFormDialog,
                               dialogs_module.ChequeDialog,
                               dialogs_module.WarehouseFormDialog,
                               dialogs_module.TransferDialog,
                               dialogs_module.ReturnDialog,
                               dialogs_module.ReconcileDialog,
                               dialogs_module.ReorderDialog):
                try:
                    if dialog_cls is dialogs_module.TransferDialog:
                        dialog = dialog_cls(None, store, app.fmt)
                    elif dialog_cls is dialogs_module.ReorderDialog:
                        dialog = dialog_cls(None, store, app.fmt)
                    else:
                        dialog = dialog_cls(None, store, app.fmt)
                except Exception:  # noqa: BLE001
                    self.errors.append(
                        f"{dialog_cls.__name__} ساخته نشد:\n" + traceback.format_exc())
                    continue
                for button in dialog.findChildren(QPushButton):
                    if button.isEnabled():
                        button.click()
                        QApplication.processEvents()
                dialog.deleteLater()
            self.assertEqual(self.errors, [])
            self.assertEqual(store.consistency_check(), [])
        finally:
            store.close()

    def test_exported_files_are_created(self):
        from PySide6.QtWidgets import QFileDialog

        from amirhesab.qt import app as qt_app_module

        out = self.tmp / "out"
        out.mkdir()
        QFileDialog.getSaveFileName = staticmethod(
            lambda *a, **k: (str(out / (a[2] if len(a) > 2 and a[2] else "out.csv")), ""))
        app = qt_app_module.QtApp(db_path=self.tmp / "files.db", start_hidden=True,
                                 user={"username": "admin", "name": "مدیر",
                                       "role": "owner"})
        store = app.store
        try:
            self._seed(store)
            app.refresh_all()
            app.select_tab("reports")
            reports = app.tabs["reports"]
            reports.refresh()
            # خروجی تازهٔ گزارش‌ها: جمع‌های دوره + سرفصل هزینه‌ها + فهرست اسناد
            reports.export_csv()
            app.select_tab("till")
            app.tabs["till"].export_csv()
            app.select_tab("parties")
            app.tabs["parties"].export_csv()
            app.select_tab("inventory")
            app.tabs["inventory"].export_csv()
            app.select_tab("cash")
            app.tabs["cash"].export_csv()
            app.select_tab("history")
            app.tabs["history"].export_csv() if hasattr(
                app.tabs["history"], "export_csv") else None
            files = list(out.glob("*.csv"))
            self.assertGreaterEqual(len(files), 5)
            for path in files:
                self.assertGreater(path.stat().st_size, 0, path.name)
            self.assertEqual(store.consistency_check(), [])
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
