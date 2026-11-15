# -*- coding: utf-8 -*-
"""اندازهٔ کادرهای ورودی: هر کادر به اندازهٔ محتوایش، نه تُنُک و نه تمام‌عرض.

قاعدهٔ برنامه در `amirhesab/qt/widgets.py` (`FIELD_WIDTHS` / `fit_field`) است.
اینجا همان قاعده روی صفحه‌های واقعی سنجیده می‌شود تا یک تغییر بعدی دوباره
کادر «نام کالا» را کوچک یا کادر «نام مشتری» را هم‌عرض کل ردیف نکند.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import PySide6  # noqa: F401
    HAS_QT = True
except Exception:  # noqa: BLE001
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class FieldWidthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def setUp(self):
        from PySide6.QtWidgets import QApplication, QDialog

        from amirhesab.qt import app as qt_app_module

        self.qapp = QApplication.instance()
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-widths-"))
        self.app = qt_app_module.QtApp(
            db_path=self.tmp / "w.db", start_hidden=True,
            user={"username": "admin", "name": "مدیر", "role": "owner"})
        self.app.root.resize(1280, 860)
        self.app.root.show()
        self.qapp.processEvents()
        self._dialog_exec = QDialog.exec
        self.dialogs = []
        QDialog.exec = lambda dialog, *a, **k: 0  # دیالوگ‌ها فقط ساخته می‌شوند

    def tearDown(self):
        from PySide6.QtWidgets import QDialog

        QDialog.exec = self._dialog_exec
        for dialog in self.dialogs:
            dialog.deleteLater()
        self.app.root.close()

    # ------------------------------------------------------------------ کمکی
    def _pick(self, key: str):
        from PySide6.QtWidgets import QApplication

        self.app.select_tab(key)
        page = self.app.tabs[key]
        page.refresh()
        QApplication.processEvents()
        return page

    def _rows(self, dialog):
        """(برچسب، ویجت) هر ردیف فرم‌های داخل یک پنجره."""
        from PySide6.QtWidgets import QFormLayout, QLabel

        rows = []
        for form in dialog.findChildren(QFormLayout):
            for index in range(form.rowCount()):
                label = form.itemAt(index, QFormLayout.LabelRole)
                field = form.itemAt(index, QFormLayout.FieldRole)
                if label is None or field is None or field.widget() is None:
                    continue
                text = label.widget().text() if isinstance(label.widget(), QLabel) else ""
                rows.append((text, field.widget()))
        return rows

    # ------------------------------------------------------------------ تست‌ها
    def test_customer_and_supplier_boxes_are_not_full_width(self):
        sale = self._pick("sale")
        self.assertGreaterEqual(sale.party_entry.width(), 200)
        self.assertLessEqual(sale.party_entry.width(), 340)

        purchase = self._pick("purchase")
        self.assertGreaterEqual(purchase.party_entry.width(), 200)
        self.assertLessEqual(purchase.party_entry.width(), 340)
        # انتخاب انبار مقصد نباید له‌شده باشد
        self.assertGreaterEqual(purchase.warehouse_combo.width(), 150)

        cash = self._pick("cash")
        self.assertLessEqual(cash.party.width(), 340)

    def test_product_dialog_gives_names_room_and_numbers_their_own_width(self):
        from PySide6.QtWidgets import QApplication, QDialog

        inventory = self._pick("inventory")
        seen = {}
        original_exec = self._dialog_exec

        def spy(dialog, *args, **kwargs):
            dialog.show()
            dialog.adjustSize()
            QApplication.processEvents()
            for text, widget in self._rows(dialog):
                seen[text] = (widget, widget.width())
            self.dialogs.append(dialog)
            return 0

        QDialog.exec = spy
        try:
            inventory.new_product()
        finally:
            QDialog.exec = original_exec

        name_widget, name_width = seen["نام کالا *"]
        level_widget, level_width = seen["حد سفارش"]
        self.assertGreaterEqual(name_width, 300, "کادر نام کالا دوباره تُنُک شده")
        self.assertGreaterEqual(level_width, 100, "کادر حد سفارش دوباره تُنُک شده")
        self.assertLess(level_width, name_width, "کادر عددی نباید هم‌عرض نام کالا باشد")
        self.assertGreaterEqual(name_widget.minimumWidth(), 300)

    def test_form_dialogs_size_each_field_by_its_content(self):
        from PySide6.QtWidgets import QApplication

        from amirhesab.qt import dialogs as dialogs_module

        for factory in (
            lambda: dialogs_module.PartyFormDialog(None, self.app.store, self.app.fmt),
            lambda: dialogs_module.ChequeDialog(None, self.app.store, self.app.fmt),
            lambda: dialogs_module.TransferDialog(None, self.app.store, self.app.fmt),
            lambda: dialogs_module.UserFormDialog(None, self.app.store, self.app.fmt),
            lambda: dialogs_module.ReorderDialog(None, self.app.store, self.app.fmt),
        ):
            dialog = factory()
            self.dialogs.append(dialog)
            dialog.show()
            dialog.adjustSize()
            QApplication.processEvents()
            for text, widget in self._rows(dialog):
                # هیچ کادری داخل فرم نباید تمام‌عرض پنجره بخورد
                self.assertLessEqual(widget.width(), dialog.width() - 100,
                                     f"کادر «{text}» در {type(dialog).__name__} بیش از حد پهن است")
                # و هیچ کادری نباید له‌شده باشد
                self.assertGreaterEqual(widget.width(), 90,
                                        f"کادر «{text}» در {type(dialog).__name__} بیش از حد کوچک است")


if __name__ == "__main__":
    unittest.main()
