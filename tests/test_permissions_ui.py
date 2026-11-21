"""آزمون دسترسی در رابط Qt: کاربر غیرمالک صفحهٔ تنظیمات را نمی‌بیند."""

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
class NonOwnerNavigationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from amirhesab.qt.login import ensure_qt_app
        try:
            cls.qapp = ensure_qt_app()
        except Exception as exc:  # noqa: BLE001
            raise unittest.SkipTest(f"ساخت QApplication ممکن نیست: {exc}")

    def setUp(self):
        from amirhesab.qt import app as qt_app_module

        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-perm-"))
        self.app = qt_app_module.QtApp(
            db_path=self.tmp / "test.db", start_hidden=True,
            user={"username": "staff", "name": "کارمند", "role": "admin"})

    def tearDown(self):
        try:
            self.app.on_close()
        except Exception:  # noqa: BLE001
            pass

    def test_settings_page_and_menu_entry_are_absent(self):
        self.assertNotIn("settings", self.app.hosts)
        self.assertNotIn("settings", self.app.tabs)
        self.assertNotIn("settings", self.app.nav_widgets)
        # بقیهٔ صفحه‌ها برای این نقش باز است.
        self.assertIn("sale", self.app.hosts)
        self.assertIn("reports", self.app.hosts)

    def test_opening_settings_is_blocked_without_crashing(self):
        self.app.select_tab("settings")
        self.assertNotEqual(self.app._nav_var, "settings")
        self.assertEqual(self.app.current_tab().__class__.__name__, "DashboardTab")
        self.assertIn("مدیر اصلی", self.app.status_bar.currentMessage())


if __name__ == "__main__":
    unittest.main()
