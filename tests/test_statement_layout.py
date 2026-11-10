"""تست چیدمان پنجره‌های گردش حساب و فاکتور.

این تست‌ها یک رگرسیون واقعی را می‌گیرند: محتوای پنجرهٔ گردش حساب از ارتفاع
پنجره بلندتر بود و نوار دکمه‌های پایین (چاپ/ذخیره/بستن) به یک خط نازک تبدیل
می‌شد، پس کاربر فکر می‌کرد امکان چاپ یا دیدن جزئیات وجود ندارد.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import tkinter
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core.services import Store  # noqa: E402
from amirhesab.ui.theme import Fmt, apply as apply_theme  # noqa: E402


def _display_available() -> bool:
    try:
        root = tkinter.Tk()
        root.withdraw()
        root.destroy()
        return True
    except tkinter.TclError:
        return False


@unittest.skipUnless(_display_available(), "بدون نمایشگر گرافیکی")
class WindowLayoutTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-layout-"))
        self.store = Store(self.tmp / "test.db", auto_backup=False)
        self.fmt = Fmt(self.store)
        self.store.add_purchase(
            [{"name": "کالای تست", "qty": 10, "unit_price": 1000}],
            1405, 3, 5, party="مشتری تست", paid=0)
        product = self.store.find_product("کالای تست")
        self.sale = self.store.add_sale(
            [{"product_id": int(product["id"]), "qty": 2, "unit_price": 1500}],
            1405, 3, 20, party="مشتری تست", paid=1000)

    def tearDown(self):
        try:
            self.store.close()
        except Exception:  # noqa: BLE001
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestStatementWindow(WindowLayoutTest):
    def test_footer_and_item_pane_stay_visible(self):
        from amirhesab.ui.tab_parties import StatementDialog

        root = tkinter.Tk()
        # پنجره باید نقشه‌برداری شود؛ در حالت withdraw شده اندازهٔ واقعی
        # دکمه‌ها ۱ پیکسل برمی‌گردد و تست بی‌معنی می‌شود.
        root.geometry("1200x720+80+60")
        apply_theme(root)
        dialog = StatementDialog(root, self.store, self.fmt, "مشتری تست")
        seen = {}

        def probe():
            dialog.update_idletasks()
            bottom = dialog.winfo_rooty() + dialog.winfo_height()
            seen["footer_height"] = dialog.footer.winfo_height()
            seen["footer_inside"] = (
                dialog.footer.winfo_rooty() + dialog.footer.winfo_height()) <= bottom + 2
            seen["buttons"] = [
                button.cget("text") for button in dialog.footer.winfo_children()
                if button.winfo_class() == "TButton" and button.winfo_height() > 10]
            seen["detail_height"] = dialog.detail_tree.winfo_height()
            seen["detail_rows"] = len(dialog.detail_tree.get_children())
            # رگرسیون: وسط‌چین با عرض ۱ پیکسل، پنجرهٔ ۱۱۰۰ پیکسلی را به
            # سمت راست می‌برد و کادرهای تاریخ/دکمه‌ها بیرون صفحه می‌ماندند.
            seen["fits_screen"] = (
                dialog.winfo_rootx() + dialog.winfo_width()
                <= dialog.winfo_screenwidth())
            dialog.destroy()

        dialog.after(350, probe)
        dialog.show()
        root.destroy()

        self.assertGreaterEqual(seen["footer_height"], 30,
                                "نوار دکمه‌های پایین پنجرهٔ گردش حساب دیده نمی‌شود")
        self.assertTrue(seen["footer_inside"],
                        "دکمه‌های چاپ/ذخیره بیرون از پنجرهٔ گردش حساب افتاده‌اند")
        self.assertTrue(any("چاپ" in text for text in seen["buttons"]),
                        "دکمهٔ چاپ در پنجرهٔ گردش حساب نیست")
        self.assertTrue(seen["fits_screen"],
                        "پنجرهٔ گردش حساب از لبهٔ راست صفحه بیرون زده است")
        self.assertGreaterEqual(seen["detail_height"], 40,
                                "قاب اقلام فاکتور در پنجرهٔ گردش حساب جمع شده است")
        self.assertGreaterEqual(seen["detail_rows"], 1,
                                "اقلام فاکتور بدون کلیک نمایش داده نشدند")

    def test_typed_date_range_filters_the_statement(self):
        """تاریخ دستی باید فیلتر کند؛ کاربر لازم نیست حتماً دکمهٔ نمایش را بزند."""
        from amirhesab.ui.tab_parties import StatementDialog

        root = tkinter.Tk()
        root.geometry("1200x720+80+60")
        apply_theme(root)
        dialog = StatementDialog(root, self.store, self.fmt, "مشتری تست")
        try:
            dialog.update()
            dialog.refresh()
            # خرید ۰۳/۰۵، فروش ۰۳/۲۰ و پرداخت همان فروش: سه سند.
            self.assertEqual(len(dialog.tree.tree.get_children()), 3)
            for entry in (dialog.from_date.entry, dialog.to_date.entry):
                entry.delete(0, "end")
                # سال‌آخر، همان قالبی که خیلی از کاربران می‌نویسند.
                entry.insert(0, "20/03/1405")
            dialog.update()
            self.assertEqual(dialog.from_date.get(), (1405, 3, 20))
            dialog.refresh()
            rows = dialog.tree.tree.get_children()
            self.assertEqual(len(rows), 2, "بازهٔ تایپ‌شده روی گردش حساب اعمال نشد")
            for row in rows:
                self.assertIn("۱۴۰۵/۰۳/۲۰",
                              str(dialog.tree.tree.item(row, "values")[0]))

            # Enter داخل کادر تاریخ هم باید جست‌وجو را اجرا کند.
            dialog.from_date.entry.delete(0, "end")
            dialog.from_date.entry.insert(0, "1405/03/05")
            dialog.from_date.entry.focus_force()
            dialog.update()
            dialog.from_date.entry.event_generate("<Return>", when="now")
            dialog.update()
            self.assertEqual(len(dialog.tree.tree.get_children()), 3,
                             "Enter داخل کادر تاریخ، بازه را اعمال نکرد")
        finally:
            dialog.destroy()
            root.destroy()


class TestInvoiceWindows(WindowLayoutTest):
    def test_history_fits_its_viewport_and_shows_items(self):
        from amirhesab.ui.app import AmirApp

        app = AmirApp(db_path=self.tmp / "test.db", start_hidden=False)
        try:
            app.select_tab("history")
            tab = app.tabs["history"]
            tab.refresh()
            app.root.update_idletasks()
            app.root.update()
            text = tab.detail_label.cget("text")
            self.assertIn("کالای تست", text,
                          " اقلام فاکتور در فهرست تاریخچه خلاصه نشده‌اند")
            self.assertIn("جمع فاکتور", text)

            # رگرسیون واقعی: دکمه‌های چاپ/جزئیات و خلاصهٔ اقلام زیر خط دید
            # می‌رفتند چون ارتفاع صفحه از قاب اسکرول‌دار بیشتر بود.
            host = app.hosts["history"]
            canvas = next((child for child in host.winfo_children()
                           if child.winfo_class() == "Canvas"), None)
            self.assertIsNotNone(canvas)
            app.root.update_idletasks()
            overflow = tab.winfo_reqheight() - (canvas.winfo_height() + 1)
            if overflow > 0:
                # روی نمایشگر کوچک (منوی دو‌ردیفه) ممکن است صفحه چند پیکسل
                # بلندتر از قاب باشد؛ در این حالت باید با اسکرول کامل دیده شود
                # و صفحه نباید به‌طور بی‌حساب بلند باشد.
                canvas.yview_moveto(1.0)
                app.root.update_idletasks()
                self.assertAlmostEqual(
                    canvas.yview()[1], 1.0, places=2,
                    msg="انتهای صفحهٔ تاریخچه با اسکرول هم دیده نمی‌شود")
                self.assertLessEqual(
                    overflow, 80,
                    "صفحهٔ تاریخچه بیش از حد بلند است؛ دکمه‌ها از قاب بیرون می‌زنند")
        finally:
            app.on_close()

    def test_invoice_viewer_offers_print_and_keeps_its_footer(self):
        from amirhesab.ui.app import AmirApp
        from amirhesab.ui.widgets import Dialog

        app = AmirApp(db_path=self.tmp / "test.db", start_hidden=False)
        invoice_id = int(self.sale["invoice_id"])
        seen = {}
        original_show = Dialog.show

        def probing_show(dialog, focus_widget=None):
            def probe():
                dialog.update_idletasks()
                seen["footer_height"] = dialog.footer.winfo_height()
                seen["buttons"] = [
                    button.cget("text") for button in dialog.footer.winfo_children()
                    if button.winfo_class() == "TButton" and button.winfo_height() > 10]
                dialog.destroy()

            dialog.after(350, probe)
            return original_show(dialog, focus_widget)

        Dialog.show = probing_show
        try:
            app.show_invoice(invoice_id)
        finally:
            Dialog.show = original_show
            app.on_close()

        self.assertTrue(any("چاپ" in text for text in seen["buttons"]),
                        "دکمهٔ چاپ در پنجرهٔ جزئیات فاکتور نیست")
        self.assertGreaterEqual(seen["footer_height"], 30,
                                "دکمه‌های پنجرهٔ جزئیات فاکتور پنهان شده‌اند")


@unittest.skipUnless(_display_available(), "بدون نمایشگر گرافیکی")
class TestPurchaseHeaderLayout(unittest.TestCase):
    """شماره فاکتور، راهنما و انبار مقصد نباید روی هم بیفتند."""

    def setUp(self):
        import os
        from amirhesab.ui.app import AmirApp

        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-buy-layout-"))
        self.old = os.environ.get("AMIRHESAB_DATA_DIR")
        os.environ["AMIRHESAB_DATA_DIR"] = str(self.tmp / "data")
        self.app = AmirApp(db_path=self.tmp / "test.db", start_hidden=False)
        self.app.root.geometry("1100x800+0+0")
        self.app.select_tab("purchase")
        self.app.root.update()

    def tearDown(self):
        import os
        try:
            self.app.on_close()
        except Exception:
            pass
        if self.old is None:
            os.environ.pop("AMIRHESAB_DATA_DIR", None)
        else:
            os.environ["AMIRHESAB_DATA_DIR"] = self.old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_number_hint_and_warehouse_are_stacked(self):
        tab = self.app.tabs["purchase"]
        self.app.root.update_idletasks()
        ny = int(tab.number_label.winfo_rooty())
        nh = int(tab.number_label.winfo_height())
        my = int(tab.mode_label.winfo_rooty())
        wy = int(tab.warehouse_combo.winfo_rooty())
        self.assertGreaterEqual(my, ny, "راهنمای شماره روی شماره فاکتور افتاده")
        self.assertGreaterEqual(wy, ny + max(nh, 8) - 4,
                                "انبار مقصد روی سطر شماره فاکتور افتاده")
        left = int(self.app.root.winfo_rootx())
        width = int(self.app.root.winfo_width())
        for name in ("number_label", "mode_label", "warehouse_combo", "paid_entry"):
            widget = getattr(tab, name)
            x = int(widget.winfo_rootx()) - left
            right = x + int(widget.winfo_width())
            self.assertGreaterEqual(x, -2, f"{name} از چپ بیرون است")
            self.assertLessEqual(right, width + 4, f"{name} از راست بیرون است")


if __name__ == "__main__":
    unittest.main()
