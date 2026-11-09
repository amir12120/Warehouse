"""تست ناوبری تازه، اتصال دکمهٔ به‌روزرسانی و دانلود/آپلود دیتابیس."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import tkinter
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core.db import inspect_db  # noqa: E402


def _display_available() -> bool:
    try:
        root = tkinter.Tk()
        root.withdraw()
        root.destroy()
        return True
    except tkinter.TclError:
        return False


@unittest.skipUnless(_display_available(), "پنجرهٔ گرافیکی در دسترس نیست")
class NavigationTest(unittest.TestCase):
    def setUp(self):
        from amirhesab.ui.app import AmirApp

        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-nav-"))
        self.old_data_dir = os.environ.get("AMIRHESAB_DATA_DIR")
        os.environ["AMIRHESAB_DATA_DIR"] = str(self.tmp / "data")
        self.app = AmirApp(db_path=self.tmp / "test.db", start_hidden=True)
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

    def test_menu_order_is_rtl_and_invoices_are_grouped(self):
        from amirhesab.ui.app import NAV_GROUPS

        self.assertEqual([g[0] for g in NAV_GROUPS],
                         ["dashboard", "pos", "invoices", "money", "parties",
                          "stock", "reports", "settings"])
        # «فروش سریع» صفحهٔ تک‌صفحه‌ای است و بلافاصله بعد از داشبورد می‌آید.
        self.assertEqual([c[0] for c in NAV_GROUPS[1][3]], ["pos"])
        self.assertEqual([c[0] for c in NAV_GROUPS[2][3]],
                         ["sale", "purchase", "returns", "history"])
        self.assertEqual([c[0] for c in NAV_GROUPS[3][3]],
                         ["till", "cash", "cheques"])
        self.assertEqual([c[0] for c in NAV_GROUPS[5][3]],
                         ["inventory", "warehouses"])
        # منوی تکراری «انبار» حذف شده و فقط زیر «انبارها» است.
        flat = [c[0] for g in NAV_GROUPS for c in g[3]]
        self.assertNotIn("inventory", [g[0] for g in NAV_GROUPS])
        self.assertIn("inventory", flat)
        # همهٔ ابزارهای ناوبری با چیدمان راست‌به‌چپ چیده شده‌اند: صفحهٔ اول
        # (داشبورد) در راست‌ترین ستون است و هر گروه بعدی یک ستون به چپ می‌رود.
        # این چیدمان با grid انجام می‌شود تا در پنجرهٔ باریک یا با فونت بزرگ،
        # منو در چند ردیف بچیند و هیچ دکمه‌ای از کادر بیرون نزند.
        self.app.root.update_idletasks()
        positions = [self.app.nav_widgets[group[0]] for group in NAV_GROUPS]
        for widget in positions:
            self.assertEqual(widget.winfo_manager(), "grid")
        infos = [widget.grid_info() for widget in positions]
        rows = {}
        for info in infos:
            rows.setdefault(info["row"], []).append(info["column"])
        for columns in rows.values():
            self.assertEqual(columns, sorted(columns, reverse=True))
        # داشبورد (اولین گروه) راست‌ترین ستون است.
        self.assertEqual(infos[0]["column"], max(info["column"] for info in infos))

    def test_selecting_menu_child_swaps_only_that_page(self):
        """صفحه‌ها روی هم می‌مانند و فقط صفحهٔ فعال بالا می‌آید.

        قبلاً صفحهٔ قبلی از پنجره برداشته می‌شد و صفحهٔ تازه جای‌گذاری می‌شد؛
        ویندوز مجبور بود کل صفحه را از نو بچیند و هر تعویض نیم‌ثانیه طول
        می‌کشید. حالا فقط ترتیب روی‌هم‌افتادن عوض می‌شود (آخرین فرزند = بالاترین).
        """
        self.app.select_tab("sale")
        self.assertEqual(self.app.current_tab(), self.app.tabs["sale"])
        self.assertIs(self.app.body.winfo_children()[-1], self.app.hosts["sale"])
        self.assertEqual(self.app.hosts["sale"].winfo_manager(), "grid")

        self.app.select_tab("purchase")
        self.assertEqual(self.app.current_tab(), self.app.tabs["purchase"])
        self.assertIs(self.app.body.winfo_children()[-1], self.app.hosts["purchase"])
        self.assertEqual(self.app.hosts["purchase"].winfo_manager(), "grid")
        self.assertEqual(self.app._nav_var.get(), "purchase")

    def test_page_is_built_once_and_kept_between_switches(self):
        """ساخت صفحه فقط بار اول انجام می‌شود تا تعویض صفحه فوری باشد."""
        self.assertFalse(self.app.tabs.is_built("sale"))
        self.app.select_tab("sale")
        sale = self.app.tabs["sale"]
        self.assertTrue(self.app.tabs.is_built("sale"))
        self.assertFalse(self.app.tabs.is_built("cheques"))

        self.app.select_tab("dashboard")
        self.app.select_tab("sale")
        self.assertIs(self.app.tabs["sale"], sale)

    def test_invoice_save_button_is_not_under_totals_text(self):
        """دکمهٔ ثبت فروش/خرید نباید در همان ردیف متن جمع فاکتور باشد."""
        sale = self.app.tabs["sale"]
        purchase = self.app.tabs["purchase"]
        self.assertNotEqual(sale.save_button.master, sale.totals_label.master)
        self.assertNotEqual(purchase.save_button.master, purchase.total_label.master)
        self.assertEqual(sale.save_button.pack_info().get("side"), "right")
        self.assertEqual(purchase.save_button.pack_info().get("side"), "right")

    def test_long_page_scrolls_to_reach_bottom_buttons(self):
        """تنظیمات از پنجره بلندتر است؛ با اسکرول باید دکمه‌های پایین در دسترس باشند."""
        self.app.root.deiconify()
        self.app.select_tab("settings")
        self.app.root.update()
        host = self.app.hosts["settings"]
        self.assertGreater(host.inner.winfo_reqheight(), host.canvas.winfo_height())
        hosts = [w for w in self._all(host.inner)
                 if getattr(w, "cget", None) and w.winfo_class() == "TButton"]
        download = next(w for w in hosts if "دانلود دیتابیس" in w.cget("text"))
        host.canvas.yview_moveto(1.0)
        self.app.root.update()
        self.assertLessEqual(download.winfo_rooty() + download.winfo_height(),
                             host.canvas.winfo_rooty() + host.canvas.winfo_height() + 2)

    @staticmethod
    def _all(widget):
        yield widget
        for child in widget.winfo_children():
            yield from NavigationTest._all(child)

    def test_dashboard_update_button_starts_real_updater(self):
        from tkinter import ttk

        dashboard = self.app.tabs["dashboard"]
        buttons = []

        def walk(widget):
            yield widget
            for child in widget.winfo_children():
                yield from walk(child)

        for widget in walk(dashboard):
            if isinstance(widget, ttk.Button) and \
                    "به‌روزرسانی برنامه" in str(widget.cget("text")):
                buttons.append(widget)
        self.assertTrue(buttons, "دکمهٔ به‌روزرسانی برنامه در داشبورد پیدا نشد")
        with mock.patch.object(self.app.tabs["settings"], "start_update") as start:
            buttons[0].invoke()
        self.assertEqual(self.app._nav_var.get(), "settings")
        start.assert_called_once()

    def test_open_party_suggestion_closes_when_page_changes(self):
        """فهرست مشتریان/کالاها نباید بعد از عوض‌کردن صفحه روی صفحه بماند."""
        self.app.root.deiconify()
        self.app.store.save_party("مشتری فهرست آزمون", kind="customer",
                                  phone="09120000000")
        self.app.select_tab("cash")
        picker = self.app.tabs["cash"].party_picker
        picker.entry.delete(0, "end")
        picker.entry.insert(0, "مشتری فهرست")
        picker._run_search()
        self.app.root.update()
        popup = picker._popup
        self.assertIsNotNone(popup)
        self.assertTrue(popup.winfo_exists())
        # فوکوس داخل خود فهرست باشد تا حالت خطای گزارش‌شده بازسازی شود.
        picker._tree.focus_set()
        self.app.select_tab("dashboard")
        self.app.root.update()
        self.assertEqual(popup.state(), "withdrawn")

    def test_open_product_suggestion_closes_when_page_changes(self):
        self.app.root.deiconify()
        self.app.store.save_product("کالای فهرست آزمون")
        self.app.select_tab("purchase")
        purchase = self.app.tabs["purchase"]
        purchase.refresh()
        picker = purchase.picker
        picker.entry.delete(0, "end")
        picker.entry.insert(0, "کالای فهرست")
        picker._run_search()
        self.app.root.update()
        popup = picker._popup
        self.assertIsNotNone(popup)
        self.assertTrue(popup.winfo_exists())
        picker._tree.focus_set()
        self.app.select_tab("dashboard")
        self.app.root.update()
        self.assertEqual(popup.state(), "withdrawn")

    def test_header_shows_the_app_logo_above_every_page(self):
        """لوگوی برنامه باید در سرصفحه (بالای همهٔ صفحه‌ها) دیده شود.

        لوگو داخل یک صفحهٔ گرد می‌نشیند و عرض ثابتی دارد، پس نام بلند فروشگاه
        روی آن نمی‌افتد و لوگو کامل (بدون بریدگی) داخل حلقه جا می‌شود.
        """
        self.assertIsNotNone(self.app.logo_label, "لوگوی سرصفحه ساخته نشد")
        self.assertTrue(self.app.logo_label.winfo_exists())
        plate = self.app._logo_plate
        self.assertIsNotNone(plate)
        # لوگو نباید از صفحهٔ پشتش بزرگ‌تر باشد (وگرنه لبه‌اش بریده می‌شود)
        self.assertLessEqual(self.app._logo_image.width(), int(plate.cget("width")))
        self.assertLessEqual(self.app._logo_image.height(), int(plate.cget("height")))
        # سرصفحه بالای صفحهٔ فعال است، نه داخل یکی از صفحه‌ها
        self.assertIs(self.app.logo_label.winfo_toplevel(), self.app.root)
        # آیکون پنجره/نوار وظیفه هم از لوگو گرفته شده است
        self.assertIsNotNone(getattr(self.app, "_window_icon", None))

    def test_switching_pages_does_not_rewalk_the_widget_tree(self):
        """تعویض صفحه نباید هر بار کل درخت ویجت‌ها را برای چندردیفه‌سازی بپیماید.

        پیمایش کامل درخت گران است و قبلاً با هر تعویض اجرا می‌شد؛ حالا نتیجه
        با امضای چیدمان کش می‌شود تا تعویض صفحه فوری بماند.
        """
        from amirhesab.ui import widgets

        self.app.root.deiconify()
        self.app.root.update()
        # دو گذر گرم‌کردن: بار اول صفحه تازه ساخته می‌شود و هنوز عرض واقعی
        # ندارد، بار دوم چیده و امضایش ذخیره می‌شود.
        for _ in range(2):
            for key in ("sale", "purchase", "settings", "dashboard"):
                self.app.select_tab(key)
                self.app.root.update()

        calls = {"n": 0}
        original = widgets.autowrap_row

        def counting(frame, gap=6):
            calls["n"] += 1
            return original(frame, gap)

        saved = widgets.autowrap_row
        widgets.autowrap_row = counting
        try:
            for key in ("sale", "purchase", "settings", "dashboard"):
                self.app.select_tab(key)
                self.app.root.update()
        finally:
            widgets.autowrap_row = saved
        # بعد از گرم‌شدن، تعویض صفحه نباید هیچ ردیفی را دوباره بپیماید؛ اگر کش
        # کار نکند این شمارنده به ده‌ها/صدها می‌رسد.
        self.assertEqual(calls["n"], 0,
                         f"پیمایش ردیف‌ها با تعویض صفحه تکرار شد: {calls['n']}")

    def test_scroll_position_survives_content_remeasure(self):
        """بروزرسانی محتوا نباید صفحه را به بالا بپراند."""
        self.app.root.deiconify()
        self.app.select_tab("settings")
        self.app.root.update()
        host = self.app.hosts["settings"]
        host.canvas.yview_moveto(0.5)
        self.app.root.update()
        before = host.canvas.yview()[0]
        self.assertGreater(before, 0.1)
        # اندازه‌گیری دوبارهٔ ناحیه (همان کاری که بروزرسانی صفحه می‌کند)
        host._apply_region()
        self.app.root.update()
        after = host.canvas.yview()[0]
        self.assertAlmostEqual(before, after, delta=0.05,
                               msg="صفحه هنگام اندازه‌گیری دوباره جابه‌جا شد")

    def test_download_database_writes_valid_copy(self):
        from amirhesab.ui import tab_settings

        self.app.store.save_product("کالای تست دانلود")
        target = self.tmp / "download.db"
        with mock.patch.object(tab_settings.filedialog, "asksaveasfilename",
                               return_value=str(target)), \
             mock.patch.object(tab_settings, "info"):
            self.app.tabs["settings"].download_database()
        self.assertTrue(target.is_file())
        report = inspect_db(target)
        self.assertTrue(report["readable"])
        self.assertEqual(report["integrity"], "ok")
        self.assertGreaterEqual(report["counts"].get("products", 0), 1)

    def test_upload_database_validates_and_replaces(self):
        from amirhesab.ui import tab_settings

        source = self.tmp / "upload.db"
        self.app.store.backup_to(source)
        settings = self.app.tabs["settings"]
        with mock.patch.object(tab_settings.filedialog, "askopenfilename",
                               return_value=str(source)), \
             mock.patch.object(tab_settings, "confirm", return_value=True), \
             mock.patch.object(tab_settings, "info"), \
             mock.patch.object(tab_settings, "error") as error, \
             mock.patch.object(self.app.store, "restore_from") as restore, \
             mock.patch.object(settings, "_relaunch_app") as relaunch:
            settings.upload_database()
        restore.assert_called_once()
        relaunch.assert_not_called()  # فقط با after صدا زده می‌شود
        self.assertFalse(error.called)

    def test_upload_database_rejects_non_database_file(self):
        from amirhesab.ui import tab_settings

        bad = self.tmp / "bad.db"
        bad.write_text("این یک دیتابیس نیست", encoding="utf-8")
        settings = self.app.tabs["settings"]
        with mock.patch.object(tab_settings.filedialog, "askopenfilename",
                               return_value=str(bad)), \
             mock.patch.object(tab_settings, "error") as error, \
             mock.patch.object(self.app.store, "restore_from") as restore:
            settings.upload_database()
        self.assertTrue(error.called)
        restore.assert_not_called()


if __name__ == "__main__":
    unittest.main()
