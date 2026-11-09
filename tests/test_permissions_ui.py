"""آزمون دسترسی در رابط کاربری: ادمین/کاربر صفحهٔ تنظیمات را نمی‌بیند."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import tkinter
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _display_available() -> bool:
    try:
        root = tkinter.Tk()
        root.withdraw()
        root.destroy()
        return True
    except tkinter.TclError:
        return False


@unittest.skipUnless(_display_available(), "پنجرهٔ گرافیکی در دسترس نیست")
class NonOwnerNavigationTest(unittest.TestCase):
    def setUp(self):
        from amirhesab.ui.app import AmirApp

        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-perm-"))
        self.old_data_dir = os.environ.get("AMIRHESAB_DATA_DIR")
        os.environ["AMIRHESAB_DATA_DIR"] = str(self.tmp / "data")
        self.app = AmirApp(
            db_path=self.tmp / "test.db", start_hidden=True,
            user={"username": "staff", "name": "کارمند", "role": "admin"})
        self.app.root.update()

    def tearDown(self):
        try:
            self.app.on_close()
        except Exception:
            pass
        if self.old_data_dir is None:
            os.environ.pop("AMIRHESAB_DATA_DIR", None)
        else:
            os.environ["AMIRHESAB_DATA_DIR"] = self.old_data_dir
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_settings_page_and_menu_entry_are_absent(self):
        self.assertNotIn("settings", self.app.hosts)
        self.assertNotIn("settings", self.app.tabs)
        self.assertNotIn("settings", self.app.nav_widgets)
        self.assertNotIn("settings", [g for g in self.app.nav_menus])

    def test_opening_settings_is_blocked_without_crashing(self):
        self.app.select_tab("settings")
        self.app.root.update()
        self.assertNotEqual(self.app._nav_var.get(), "settings")
        self.assertEqual(self.app.current_tab().__class__.__name__, "DashboardTab")

    def test_dashboard_hides_the_update_tool(self):
        dashboard = self.app.tabs["dashboard"]
        texts = []
        for child in dashboard.tools_bar.winfo_children():
            try:
                texts.append(str(child.cget("text")))
            except tkinter.TclError:
                pass
        self.assertFalse(any("به‌روزرسانی برنامه" in text for text in texts))


if __name__ == "__main__":
    unittest.main()
