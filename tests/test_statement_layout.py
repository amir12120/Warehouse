"""پنجرهٔ صورت‌حساب/گردش حساب در رابط Qt: بازهٔ تاریخ، خلاصه و دکمهٔ چاپ."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core.services import Store  # noqa: E402
from amirhesab.ui.theme import Fmt  # noqa: E402

try:
    import PySide6  # noqa: F401
    HAS_QT = True
except Exception:  # noqa: BLE001
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class QtStatementDialogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-statement-"))
        self.store = Store(self.tmp / "test.db", auto_backup=False)
        self.fmt = Fmt(self.store)
        self.store.add_purchase(
            [{"name": "کالای تست", "qty": 10, "unit_price": 1000}],
            1405, 3, 5, party="مشتری تست", paid=0)
        product = self.store.find_product("کالای تست")
        self.store.add_sale(
            [{"product_id": int(product["id"]), "qty": 2, "unit_price": 1500}],
            1405, 3, 20, party="مشتری تست", paid=1000)

    def tearDown(self):
        try:
            self.store.close()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _dialog(self):
        from amirhesab.qt.dialogs import StatementDialog

        return StatementDialog(None, self.store, self.fmt, "مشتری تست")

    def test_typed_date_range_filters_the_statement(self):
        """بازهٔ تایپ‌شده باید روی گردش حساب اعمال شود."""
        dialog = self._dialog()
        try:
            all_rows = dialog.tree.rowCount()
            self.assertGreaterEqual(all_rows, 2)

            dialog.from_date.set(1405, 3, 20)
            dialog.to_date.set(1405, 3, 20)
            dialog.refresh()

            self.assertLess(dialog.tree.rowCount(), all_rows,
                            "بازهٔ تاریخ روی گردش حساب اعمال نشد")
            self.assertGreaterEqual(dialog.tree.rowCount(), 1)
        finally:
            dialog.deleteLater()

    def test_summary_and_print_button_are_present(self):
        from PySide6.QtWidgets import QPushButton

        dialog = self._dialog()
        try:
            self.assertIn("ماندهٔ قبل از بازه", dialog.summary.text())
            self.assertIn("مشتری تست", dialog.summary.text())
            texts = [button.text() for button in dialog.findChildren(QPushButton)]
            self.assertTrue(any("چاپ" in text for text in texts),
                            "دکمهٔ چاپ در پنجرهٔ صورت‌حساب نیست")
        finally:
            dialog.deleteLater()

    def test_print_button_calls_the_statement_printer(self):
        from PySide6.QtWidgets import QPushButton

        dialog = self._dialog()
        try:
            button = next(button for button in dialog.findChildren(QPushButton)
                          if "چاپ" in button.text())
            with mock.patch("amirhesab.qt.dialogs.printing.print_statement") as printer:
                button.click()
            printer.assert_called_once()
        finally:
            dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
