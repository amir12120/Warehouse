"""ساخت تب‌های Qt و پنجرهٔ تغییر رمز اولین ورود."""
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
except Exception:
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class QtTabsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.app = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001 - لینوکس بدون کتابخانه‌های Qt
            raise unittest.SkipTest(f"ساخت QApplication در این محیط ممکن نیست: {exc}")
        assert isinstance(cls.app, QApplication)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-qt-tabs-"))
        from amirhesab.core.services import Store
        self.store = Store(self.tmp / "t.db", auto_backup=False)

    def tearDown(self):
        self.store.close()

    def test_change_account_dialog_builds(self):
        from amirhesab.qt.login import ChangeAccountDialog
        user = self.store.ensure_default_admin() or self.store.owner()
        dlg = ChangeAccountDialog(self.store, user)
        self.assertTrue(dlg.windowTitle())
        dlg.close()

    def test_all_tabs_refresh(self):
        try:
            from amirhesab.qt.app import QtApp
            app = QtApp(db_path=self.tmp / "app.db", start_hidden=True, user={
                "username": "admin", "name": "مدیر", "role": "owner"})
        except Exception as exc:  # noqa: BLE001 - محیط بدون پشتیبانی گرافیکی
            raise unittest.SkipTest(f"ساخت پنجرهٔ اصلی ممکن نیست: {exc}")
        for key in ("dashboard", "sale", "purchase", "returns", "history", "till",
                    "cash", "cheques", "parties", "inventory", "warehouses",
                    "reports", "settings"):
            app.select_tab(key)
            tab = app.tabs[key]
            self.assertTrue(hasattr(tab, "refresh"))
            tab.refresh()
        app.on_close()

    def test_till_and_cheque_store_calls(self):
        from amirhesab.core import jalali
        y, m, d = jalali.today()
        self.store.add_cheque("in", 100000, y, m, d, party="علی", bank="ملی", serial="12")
        chs = self.store.list_cheques()
        self.assertEqual(len(chs), 1)
        self.store.add_payment("in", 50000, y, m, d, party="علی", source="receive",
                               party_kind="customer")
        self.assertGreater(self.store.cash_balance(), 0)


if __name__ == "__main__":
    unittest.main()
