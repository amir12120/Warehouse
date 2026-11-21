"""ناوبری رابط Qt: ترتیب منو، تب‌های تنبل، لوگوی سربرگ و پشتیبان‌گیری/بازیابی."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import PySide6  # noqa: F401
    HAS_QT = True
except Exception:  # noqa: BLE001
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 نصب نیست")
class QtNavigationTest(unittest.TestCase):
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

        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-nav-"))
        self.app = qt_app_module.QtApp(
            db_path=self.tmp / "test.db", start_hidden=True,
            user={"username": "admin", "name": "مدیر", "role": "owner"})

    def tearDown(self):
        try:
            self.app.on_close()
        except Exception:  # noqa: BLE001
            pass

    def test_menu_order_keeps_invoices_under_one_menu(self):
        from amirhesab.qt.app import NAV_GROUPS

        self.assertEqual([g[0] for g in NAV_GROUPS],
                         ["dashboard", "invoices", "money", "parties", "stock",
                          "reports", "settings"])
        self.assertEqual([c[0] for c in NAV_GROUPS[1][3]],
                         ["sale", "purchase", "returns", "history"])
        self.assertEqual([c[0] for c in NAV_GROUPS[2][3]],
                         ["till", "cash", "cheques"])
        self.assertEqual([c[0] for c in NAV_GROUPS[4][3]],
                         ["inventory", "warehouses"])
        # منوی تکراری «انبار» حذف شده و فقط زیر «انبارها» است.
        flat = [c[0] for g in NAV_GROUPS for c in g[3]]
        self.assertNotIn("inventory", [g[0] for g in NAV_GROUPS])
        self.assertIn("inventory", flat)
        # هر گروه یک دکمه در نوار ناوبری دارد.
        self.assertEqual(set(self.app.nav_widgets), {g[0] for g in NAV_GROUPS})

    def test_page_is_built_once_and_kept_between_switches(self):
        """ساخت صفحه فقط بار اول انجام می‌شود و شیء صفحه عوض نمی‌شود."""
        self.assertFalse(self.app.tabs.is_built("sale"))
        self.assertFalse(self.app.tabs.is_built("cheques"))

        self.app.select_tab("sale")
        sale = self.app.tabs["sale"]
        self.assertTrue(self.app.tabs.is_built("sale"))
        self.assertIs(self.app.stack.currentWidget(), self.app.tabs.container("sale"))

        self.app.select_tab("dashboard")
        self.app.select_tab("sale")
        self.assertIs(self.app.tabs["sale"], sale)
        self.assertIs(self.app.current_tab(), sale)

    def test_dashboard_shortcut_opens_the_sale_invoice(self):
        from PySide6.QtWidgets import QPushButton

        dashboard = self.app.tabs["dashboard"]
        button = next(button for button in dashboard.findChildren(QPushButton)
                      if "ثبت فروش جدید" in button.text())
        button.click()
        self.assertEqual(self.app._nav_var, "sale")
        self.assertIs(self.app.current_tab(), self.app.tabs["sale"])

    def test_every_page_sits_in_a_scroll_wrapper(self):
        from amirhesab.qt.widgets import ScrollPage

        for key in ("sale", "settings"):
            self.app.select_tab(key)
            container = self.app.tabs.container(key)
            self.assertIsInstance(container, ScrollPage)
            self.assertTrue(container.widgetResizable())
            self.assertIs(container.widget(), self.app.tabs[key])

    def test_header_shows_the_shop_logo_above_pages(self):
        """لوگو در سربرگ (بیرون از صفحه‌ها) است، نه داخل یکی از صفحه‌ها."""
        self.assertFalse(self.app.logo_label.pixmap().isNull(),
                         "لوگوی سربرگ بارگذاری نشد")
        self.assertEqual(self.app.logo_label.text(), "")
        node = self.app.logo_label.parentWidget()
        ancestors = []
        while node is not None:
            ancestors.append(node)
            node = node.parentWidget()
        self.assertNotIn(self.app.tabs.container("dashboard"), ancestors,
                         "لوگو داخل صفحه آمده، نه در سربرگ بالای همهٔ صفحه‌ها")
        self.assertTrue(self.app.shop_label.text().strip())

    def test_backup_now_writes_a_readable_database(self):
        from amirhesab.core.db import inspect_db
        from amirhesab.qt import tab_settings

        self.app.store.save_product("کالای تست پشتیبان")
        target = self.tmp / "backup.db"
        settings = self.app.tabs["settings"]
        with mock.patch.object(tab_settings.QFileDialog, "getSaveFileName",
                               return_value=(str(target), "")), \
             mock.patch.object(tab_settings, "info"):
            settings.backup_now()

        self.assertTrue(target.is_file())
        report = inspect_db(target)
        self.assertTrue(report["readable"])
        self.assertEqual(report["integrity"], "ok")
        self.assertGreaterEqual(report["counts"].get("products", 0), 1)

    def test_restore_waits_for_confirmation(self):
        """بازیابی بدون تأیید کاربر نباید اطلاعات را عوض کند."""
        from amirhesab.qt import tab_settings

        source = self.tmp / "source.db"
        self.app.store.backup_to(source)
        settings = self.app.tabs["settings"]
        with mock.patch.object(tab_settings.QFileDialog, "getOpenFileName",
                               return_value=(str(source), "")), \
             mock.patch.object(tab_settings, "confirm", return_value=False), \
             mock.patch.object(tab_settings, "info"), \
             mock.patch.object(self.app.store, "restore_from") as restore:
            settings.restore_file()

        restore.assert_not_called()

    def test_restore_reports_a_missing_file_without_touching_the_data(self):
        from amirhesab.qt import tab_settings

        settings = self.app.tabs["settings"]
        with mock.patch.object(tab_settings.QFileDialog, "getOpenFileName",
                               return_value=(str(self.tmp / "nope.db"), "")), \
             mock.patch.object(tab_settings, "confirm", return_value=True), \
             mock.patch.object(tab_settings, "error") as error:
            settings.restore_file()

        self.assertTrue(error.called)
        # اتصال دیتابیس باز مانده و اطلاعات سالم است.
        self.assertIsInstance(self.app.store.products(), list)


if __name__ == "__main__":
    unittest.main()
