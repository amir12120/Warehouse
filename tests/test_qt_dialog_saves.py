"""ثبت واقعی از دل پنجره‌ها: طرف حساب، دریافت/پرداخت، انبار و چک."""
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


def _listing(store, *names):
    for name in names:
        method = getattr(store, name, None)
        if callable(method):
            return list(method() or [])
    return []


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class DialogSaveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def setUp(self):
        from PySide6.QtWidgets import QMessageBox

        self._info = QMessageBox.information
        self._warn = QMessageBox.warning
        self._error = QMessageBox.critical
        QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
        QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
        QMessageBox.critical = staticmethod(lambda *a, **k: QMessageBox.Ok)

        from amirhesab.core.services import Store
        from amirhesab.ui.theme import Fmt

        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-saves-"))
        self.store = Store(self.tmp / "saves.db", auto_backup=False)
        self.fmt = Fmt(self.store)

    def tearDown(self):
        from PySide6.QtWidgets import QMessageBox

        QMessageBox.information = self._info
        QMessageBox.warning = self._warn
        QMessageBox.critical = self._error
        self.store.close()

    def test_party_form_saves_a_customer(self):
        from amirhesab.qt.dialogs import PartyFormDialog

        dialog = PartyFormDialog(None, self.store, self.fmt)
        try:
            dialog.name_entry.setText("مشتری ثبت‌شده")
            dialog.kind_combo.setCurrentIndex(1)
            dialog.phone_entry.setText("09120000000")
            dialog._save()
            self.assertIsNotNone(dialog.result)
            self.assertIsNotNone(self.store.party_by_name("مشتری ثبت‌شده"))
        finally:
            dialog.deleteLater()

    def test_payment_dialog_registers_a_receipt(self):
        from amirhesab.qt.dialogs import PaymentDialog

        before = len(_listing(self.store, "list_payments", "payments"))
        dialog = PaymentDialog(None, self.store, self.fmt, direction="in",
                               manual=True, amount=15000)
        try:
            dialog.amount.set_value(25000)
            dialog._save()
        finally:
            dialog.deleteLater()
        after = len(_listing(self.store, "list_payments", "payments"))
        self.assertEqual(after, before + 1)

    def test_warehouse_form_saves_and_lists_it(self):
        from amirhesab.qt.dialogs import WarehouseFormDialog

        dialog = WarehouseFormDialog(None, self.store, self.fmt)
        try:
            dialog.name_entry.setText("انبار ثبت‌شده")
            dialog._save()
            names = [str(w.get("name")) for w in self.store.warehouses()]
            self.assertIn("انبار ثبت‌شده", names)
        finally:
            dialog.deleteLater()

    def test_cheque_dialog_registers_a_cheque(self):
        from amirhesab.qt.dialogs import ChequeDialog

        before = len(_listing(self.store, "list_cheques", "cheques"))
        dialog = ChequeDialog(None, self.store, self.fmt)
        try:
            dialog.amount.set_value(450000)
            dialog.party_picker.setEditText("مشتری چک")
            dialog.bank_entry.setText("بانک نمونه")
            dialog.serial_entry.setText("123456")
            dialog._save()
        finally:
            dialog.deleteLater()
        after = len(_listing(self.store, "list_cheques", "cheques"))
        self.assertEqual(after, before + 1)
        self.assertEqual(self.store.consistency_check(), [])


if __name__ == "__main__":
    unittest.main()
