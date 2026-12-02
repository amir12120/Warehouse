"""برنامه حسابداری و انبارداری امیر — نقطهٔ ورود.

اجرا:
    python main.py                    اجرای معمولی (اگر رمز گذاشته شده باشد، اول رمز)
    python main.py --selftest         آزمون خودکار همهٔ صفحه‌ها (نیاز به محیط گرافیکی)
    python main.py --selftest-qt      آزمون خودکار صفحه‌های Qt (بدون نیاز به نمایشگر، offscreen)
    python main.py --selftest-core    آزمون منطق برنامه بدون رابط گرافیکی
    python main.py --data-dir PATH    ذخیرهٔ اطلاعات در مسیر دلخواه
    python main.py --data-info        گزارش وضعیت فایل اطلاعات (بدون تغییر)
    python main.py --upgrade-data     به‌روزرسانی ساختار اطلاعات + پشتیبان خودکار
    python main.py --reset-pin        پاک کردن رمز ورود (اگر رمز را فراموش کرده‌ای)
    python main.py --set-pin 0000     گذاشتن رمز ورود روی یک عدد دلخواه (بازیابی رمز فراموش‌شده)
    python main.py --version          نمایش نسخهٔ برنامه و نسخهٔ ساختار اطلاعات
    python main.py --check-update     بررسی وجود نسخهٔ جدید در گیت‌هاب (بدون نصب)
    python main.py --request-code     چاپ کد درخواست این رایانه (برای گرفتن لایسنس)
    python main.py --activate-license KEY   ثبت کد لایسنس روی همین رایانه
    python main.py --license-status   وضعیت لایسنس (کد خروج ۰ یعنی فعال)

نکته: در نسخهٔ بسته‌بندی‌شده (exe) پنجرهٔ کنسول وجود ندارد؛ پس گزارش آزمون
خودکار در فایل مقصد متغیر محیطی AMIRHESAB_SELFTEST_REPORT نوشته می‌شود.
"""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _dpi_aware():
    """وضوح متن روی نمایشگرهای با مقیاس بالاتر از ۱۰۰٪ در ویندوز."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)   # type: ignore[attr-defined]
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()    # type: ignore[attr-defined]
            except Exception:
                pass


def _load_bundled_fonts() -> None:
    """فونت‌های همراه برنامه (Vazirmatn) را برای همین اجرا فعال کن.

    روی ویندوز این کار فونت را بدون نصب و بدون دسترسی مدیر فعال می‌کند؛ روی
    سیستم‌های دیگر بی‌اثر است. اگر فونت پوشش کافی نداشته باشد هم برنامه کار
    می‌کند و ``theme.font_warning()`` هشدار می‌دهد.
    """
    try:
        from amirhesab.core import fontcheck
        fontcheck.register_bundled()
    except Exception:  # noqa: BLE001 - نبود فونت نباید برنامه را ببندد
        pass


def _emit(text: str):
    """چاپ در کنسول (اگر باشد) — در حالت پنجره‌ای stdout وجود ندارد.

    اگر متغیر محیطی AMIRHESAB_OUTPUT_FILE تنظیم شده باشد، متن داخل آن فایل هم
    نوشته می‌شود (برای نصب‌کننده/اسکریپت انتشار و پشتیبانی در نسخهٔ پنجره‌ای).
    """
    try:
        if sys.stdout is not None:
            # کنسول ویندوز گاهی cp1252 است و نوشتن متن فارسی استثنا می‌دهد؛
            # با utf-8 و errors=replace هیچ گزارشی گم نمی‌شود.
            try:
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
            sys.stdout.write(text + "\n")
            sys.stdout.flush()
    except Exception:
        pass
    target = os.environ.get("AMIRHESAB_OUTPUT_FILE")
    if target:
        try:
            Path(target).parent.mkdir(parents=True, exist_ok=True)
            with open(target, "a", encoding="utf-8") as fh:
                fh.write(text + "\n")
        except OSError:
            pass


def _parse_args(argv):
    """پارامترهای خط فرمان: --data-dir، --selftest، --data-info، --version"""
    options = {"data_dir": None, "selftest": False, "selftest_core": False,
               "selftest_qt": False,
               "data_info": False, "upgrade_data": False, "version": False,
               "reset_pin": False, "set_pin": None, "check_update": False,
               "request_code": False, "license_status": False,
               "activate_license": None}
    for index, arg in enumerate(argv):
        if arg == "--selftest-core":
            options["selftest_core"] = True
        elif arg == "--selftest-qt":
            options["selftest_qt"] = True
        elif arg == "--selftest":
            options["selftest"] = True
        elif arg == "--data-info":
            options["data_info"] = True
        elif arg == "--upgrade-data":
            options["upgrade_data"] = True
        elif arg == "--reset-pin":
            options["reset_pin"] = True
        elif arg == "--set-pin" and index + 1 < len(argv):
            options["set_pin"] = argv[index + 1]
        elif arg.startswith("--set-pin="):
            options["set_pin"] = arg.split("=", 1)[1]
        elif arg in ("--version", "-v"):
            options["version"] = True
        elif arg == "--check-update":
            options["check_update"] = True
        elif arg == "--request-code":
            options["request_code"] = True
        elif arg == "--license-status":
            options["license_status"] = True
        elif arg == "--activate-license" and index + 1 < len(argv):
            options["activate_license"] = argv[index + 1]
        elif arg.startswith("--activate-license="):
            options["activate_license"] = arg.split("=", 1)[1]
        elif arg == "--data-dir" and index + 1 < len(argv):
            options["data_dir"] = argv[index + 1]
        elif arg.startswith("--data-dir="):
            options["data_dir"] = arg.split("=", 1)[1]
    return options


def run_license_command(action: str, value: str = "") -> int:
    """فرمان‌های لایسنس برای نصب‌کننده؛ پنجرهٔ برنامه باز نمی‌شود.

    ``request-code`` کد درخواست همین رایانه را چاپ می‌کند، ``activate`` کد را
    بررسی و در پوشهٔ دادهٔ ویندوز ذخیره می‌کند و ``status`` وضعیت را می‌گوید.
    کد خروج ۰ یعنی موفق/فعال و ۲ یعنی کد نامعتبر یا لایسنس غیرفعال.

    نسخهٔ دمو هیچ لایسنسی نمی‌پذیرد؛ تنها راه ادامه، نصب نسخهٔ اصلی است.
    """
    from amirhesab.core import edition, licensing

    if edition.is_demo():
        _emit("Demo edition: license keys are not accepted here. "
              "Install the full version to keep using the program.")
        return 2

    try:
        if action == "request-code":
            _emit(licensing.request_code())
            return 0
        if action == "activate":
            payload = licensing.activate(value)
            line = "License activated"
            customer = str(payload.get("c") or "")
            if customer:
                line += f" — {customer}"
            expires = str(payload.get("x") or "")
            line += f" — valid until {expires}" if expires else " — no expiry date"
            _emit(line)
            return 0
        if action == "status":
            state = licensing.status()
            _emit(state.get("message") or "")
            return 0 if state.get("active") else 2
    except licensing.LicenseError as exc:
        # پیام اصلی را همان برنامه می‌سازد (فارسی)؛ سرخط انگلیسی هم برای کنسول
        # ویندوزهای غیرفارسی می‌آید.
        _emit("License key was rejected: " + str(exc))
        return 2
    except Exception as exc:              # noqa: BLE001 - نصب‌کننده باید دلیل را ببیند
        _emit(f"License check failed: {exc}")
        return 2
    _emit(f"Unknown license command: {action}")
    return 2


def _data_problem_message(exc) -> tuple[str, str]:
    """(تیتر، متن) پیام فارسی برای خطاهای فایل اطلاعات."""
    from amirhesab.core.db import (AppVersionTooNewError, DataTooNewError,
                                   MigrationError, backups_dir)

    if isinstance(exc, AppVersionTooNewError):
        return ("نسخهٔ قدیمی", str(exc))
    if isinstance(exc, DataTooNewError):
        return ("فایل اطلاعات جدیدتر است",
                "اطلاعات فروشگاه تو با نسخهٔ جدیدتری از برنامه ذخیره شده است.\n\n"
                f"ساختار فایل: نسخهٔ {exc.db_version}\n"
                f"این برنامه: تا نسخهٔ {exc.app_version}\n\n"
                "برای اینکه اطلاعات خراب نشود برنامه باز نمی‌شود. لطفاً آخرین نسخهٔ "
                "برنامه را نصب کن. (نسخهٔ فعلی فایل حفظ می‌شود.)")
    if isinstance(exc, MigrationError):
        parts = ["به‌روزرسانی ساختار اطلاعات انجام نشد و هیچ تغییری روی اطلاعات ثبت نشد.\n",
                 str(exc)]
        if exc.backup:
            parts.append("\nپشتیبان گرفته‌شده:\n" + str(exc.backup))
        parts.append("\nپوشهٔ پشتیبان‌ها: " + str(backups_dir()))
        return ("به‌روزرسانی اطلاعات ناتمام ماند", "\n".join(parts))
    return ("خطای برنامه", str(exc))


def _report_problem(exc) -> None:
    title, message = _data_problem_message(exc)
    try:
        log_dir = os.path.join(os.environ.get("LOCALAPPDATA", "."), "AmirHesab")
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, "error.log"), "a", encoding="utf-8") as fh:
            fh.write(f"[{title}]\n{message}\n{traceback.format_exc()}\n")
    except Exception:
        pass
    try:
        import tkinter.messagebox as mb
        mb.showerror(title, message)
    except Exception:
        _emit(f"{title}\n{message}")


def _report_demo_locked(state) -> None:
    """پیام پایان مهلت آزمایشی و بستن برنامه (نسخهٔ دمو)."""
    from amirhesab.core import edition

    title = "مهلت نسخهٔ آزمایشی تمام شد"
    message = edition.lock_message(state)
    try:
        log_dir = os.path.join(os.environ.get("LOCALAPPDATA", "."), "AmirHesab")
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, "error.log"), "a", encoding="utf-8") as fh:
            fh.write(f"[{title}] last_day={state.get('last_day')}\n")
    except Exception:
        pass
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
        from PySide6.QtCore import Qt

        app = QApplication.instance() or QApplication([])
        box = QMessageBox(QMessageBox.Critical, title, message, QMessageBox.Ok)
        box.setLayoutDirection(Qt.RightToLeft)
        box.exec()
    except Exception:
        try:
            import tkinter.messagebox as mb
            mb.showerror(title, message)
        except Exception:
            _emit(f"{title}\n{message}")


def _report_old_version(exc) -> None:
    """پیام روشن وقتی نسخهٔ در حال اجرا از نسخهٔ نصب‌شده روی رایانه قدیمی‌تر است."""
    title = "نسخهٔ قدیمی"
    message = str(exc) + "\n\nنسخهٔ تازه را از صفحهٔ Releases بگیرید و نصب کنید."
    try:
        log_dir = os.path.join(os.environ.get("LOCALAPPDATA", "."), "AmirHesab")
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, "error.log"), "a", encoding="utf-8") as fh:
            fh.write(f"[{title}] {message}\n")
    except Exception:
        pass
    try:
        import tkinter.messagebox as mb
        mb.showerror(title, message)
    except Exception:
        _emit(f"{title}\n{message}")


def run_app(data_dir: str | None = None) -> int:
    from amirhesab.core import single_instance
    from amirhesab.core.db import AppVersionTooNewError, DataTooNewError, MigrationError
    from amirhesab.core.services import Store
    from amirhesab.qt.app import QtApp
    from amirhesab.qt.login import ask_login

    # فقط یک نسخه از برنامه می‌تواند روی این رایانه باز باشد؛ وگرنه دو پنجره
    # هم‌زمان روی همان فایل اطلاعات می‌نویسند.
    lock = single_instance.acquire()
    if lock is None:
        message = single_instance.already_running_message("امیرحساب")
        try:
            import tkinter.messagebox as mb
            mb.showwarning("برنامه باز است", message)
        except Exception:
            _emit(message)
        return 0

    path = Path(data_dir) / "amirhesab.db" if data_dir else None

    # قفل نسخه: بعد از هر به‌روزرسانی، نسخهٔ قدیمی‌تر روی همین رایانه اجرا
    # نمی‌شود و نسخهٔ تازه‌تر هم کمترین نسخهٔ مجاز را بالا می‌برد.
    from amirhesab.core import versionlock

    try:
        versionlock.guard()
    except versionlock.OldVersionError as exc:
        single_instance.release(lock)
        _report_old_version(exc)
        return 3

    # نسخهٔ دمو: مهلت آزمایشی از اولین اجرا روی همین ویندوز شمرده می‌شود.
    # پس از پایان مهلت، هیچ صفحه‌ای باز نمی‌شود (نه فقط بعضی امکانات).
    from amirhesab.core import edition
    if edition.is_demo():
        state = edition.ensure_started()
        if state["locked"]:
            single_instance.release(lock)
            _report_demo_locked(state)
            return 4

    # دروازهٔ ورود: نام کاربری و رمز (یا ساخت مدیر اصلی در اولین اجرا).
    try:
        guard = Store(path, auto_backup=False, auto_repair=False)
    except (MigrationError, DataTooNewError, AppVersionTooNewError) as exc:
        single_instance.release(lock)
        _report_problem(exc)
        return 2
    try:
        user = ask_login(guard)
        # اولین ورود مدیر اصلی: تا نام کاربری و رمز عوض نشود، پنجرهٔ اصلی
        # باز نمی‌شود (رمز پیش‌فرض admin/1111 فقط یک بار کار می‌کند).
        if user and user.get("must_change"):
            from amirhesab.qt.login import ask_change_account
            user = ask_change_account(guard, user)
    finally:
        try:
            guard.close()
        except Exception:
            pass
    if not user:
        single_instance.release(lock)
        return 0

    try:
        app = QtApp(db_path=path, user=user)
    except (MigrationError, DataTooNewError, AppVersionTooNewError) as exc:
        single_instance.release(lock)
        _report_problem(exc)
        return 2
    # صدای روشن‌شدن، پس از ورود موفق و بالا آمدن پنجرهٔ اصلی
    app.play_startup_sound()
    app.run()
    single_instance.release(lock)
    return 0


def run_selftest() -> int:
    """همهٔ صفحه‌ها را می‌سازد، دادهٔ نمونه می‌ریزد و مسیرهای اصلی را می‌آزماید."""
    import tempfile

    from amirhesab.core import jalali, printing, security
    from amirhesab.core.services import Store
    from amirhesab.core import db as db_module
    from amirhesab.ui import (tab_cash, tab_history, tab_inventory, tab_parties,
                              tab_purchase, tab_reports, tab_sale,
                              tab_settings, tab_till, tab_warehouses)
    from amirhesab.ui import widgets as widgets_module
    from amirhesab.ui.app import AmirApp
    from amirhesab import VERSION
    from amirhesab.ui.widgets import LineEditDialog

    tmp = Path(tempfile.mkdtemp(prefix="amirhesab-selftest-"))
    checks = []
    crashed = ""
    app = None

    try:
        # در آزمون خودکار، پنجره‌های پیام نباید منتظر کاربر بمانند
        def _noop(*_args, **_kwargs):
            return True

        for module in (tab_purchase, tab_sale, tab_cash, tab_inventory, tab_reports,
                       tab_history, tab_settings, tab_warehouses, tab_parties,
                       tab_till, widgets_module):
            for name in ("info", "warn", "error"):
                setattr(module, name, _noop)
            setattr(module, "confirm", _noop)

        app = AmirApp(db_path=tmp / "selftest.db", start_hidden=True)
        store: Store = app.store

        # --- فونت: فونتی که گلیف بعضی نویسه‌ها را ندارد، آن‌ها را به فونت دیگری
        # می‌سپارد و رابط دو‌فونتی و اعداد ناخوانا می‌شوند.
        from amirhesab.core import fontcheck as fontcheck_module
        from amirhesab.ui import theme as theme_module

        font_path = fontcheck_module.font_file(theme_module.FONT_FAMILY)
        font_missing = fontcheck_module.missing_chars(font_path) if font_path else []
        checks.append((
            f"فونت «{theme_module.FONT_FAMILY}» همهٔ اعداد و نشانه‌ها را دارد"
            + (f" (کمبود: {' '.join(font_missing[:5])})" if font_missing else ""),
            not font_missing,
        ))

        jy, jm, jd = jalali.today()
        store.add_purchase([
            {"name": "کلگی 25 وات شرکت اکس", "brand": "شرکت اکس", "category": "کلگی",
             "qty": 10, "unit_price": 45000},
            {"name": "کلگی 25 وات شرکت وای", "brand": "شرکت وای", "category": "کلگی",
             "qty": 4, "unit_price": 52000},
            {"name": "باتری آیفون 11", "brand": "اپل", "category": "باتری",
             "qty": 3, "unit_price": 320000},
        ], jy, jm, jd, party="پخش تست")
        checks.append(("ثبت فاکتور خرید", len(store.products()) == 3))

        for key in app.tabs:
            app.select_tab(key)
            app.root.update()
        checks.append(("ساخت و بروزرسانی همهٔ صفحه‌ها", True))

        # --- انتخابگر کالا: همان رفتاری که کاربر خواسته
        purchase = app.tabs["purchase"]
        picker = purchase.picker
        picker.entry.delete(0, "end")
        picker.entry.insert(0, "کلگی")
        picker._run_search()
        names = [m["product"]["name"] for m in picker.matches]
        picker._hide()
        checks.append(("تایپ «کلگی» فهرست کلگی‌ها را می‌آورد",
                       len(names) == 2 and all("کلگی" in n for n in names)))

        picker.entry.delete(0, "end")
        picker.entry.insert(0, "25 وات")
        picker._run_search()
        names = [m["product"]["name"] for m in picker.matches]
        picker._hide()
        checks.append(("تایپ «25 وات» همهٔ ۲۵ وات‌ها را می‌آورد", len(names) == 2))

        picker.entry.delete(0, "end")
        picker.entry.insert(0, "کلگی 25 وات شرکت اکس")
        picker._run_search()
        picked = picker.selected
        picker._hide()
        checks.append(("نام کامل، کالای موجود را انتخاب می‌کند",
                       picked is not None and picked["name"] == "کلگی 25 وات شرکت اکس"))

        # --- کالای جدید از راه صفحهٔ خرید ساخته شود
        picker.entry.delete(0, "end")
        picker.entry.insert(0, "کلگی 25 وات شرکت ماکان")
        picker._run_search()
        picker._hide()
        purchase.qty.set_value(3)
        purchase.price.set_value(48000)
        purchase.add_line()
        purchase.save()
        app.root.update()
        new_product = store.find_product("کلگی 25 وات شرکت ماکان")
        checks.append(("کالای تازه خودکار در انبار ساخته شد", new_product is not None))
        checks.append(("موجودی کالای جدید درست ثبت شد",
                       new_product is not None and
                       int(store.product(int(new_product["id"]))["stock"]) == 3))

        # --- فروش از راه صفحهٔ فروش
        sale = app.tabs["sale"]
        klg = store.find_product("کلگی 25 وات شرکت اکس")
        sale.preset_product(klg)
        sale.qty.set_value(2)
        sale.price.set_value(60000)
        sale.add_line()
        sale.save()
        app.root.update()
        after_stock = int(store.product(int(klg["id"]))["stock"])
        month = store.month_totals(jy, jm)
        checks.append(("فروش، موجودی انبار را کم کرد", after_stock == 8))
        checks.append(("سود به سود همین ماه اضافه شد",
                       int(month["profit"]) == (60000 - 45000) * 2))

        # --- داشبورد و گزارش‌ها با داده‌های واقعی بالا بیایند
        app.select_tab("dashboard")
        app.tabs["dashboard"].refresh()
        checks.append(("داشبورد بدون خطا بروزرسانی شد", True))
        app.select_tab("reports")
        reports = app.tabs["reports"]
        reports.refresh()
        reports.months_tree.select_first()
        app.root.update()
        checks.append(("گزارش سود ماهانه ساخته شد", True))

        # --- حذف فاکتور از راه تاریخچه
        app.tabs["history"].refresh()
        invoices = store.list_invoices(kind="sell")
        if invoices:
            store.delete_invoice(int(invoices[0]["id"]))
            app.refresh_all()
            app.root.update()
        checks.append(("حذف فاکتور، موجودی را برگرداند",
                       int(store.product(int(klg["id"]))["stock"]) == 10))
        checks.append(("محاسبات انبار سالم است", store.consistency_check() == []))

        # --- انبار: فیلتر و مرتب‌سازی
        inventory = app.tabs["inventory"]
        inventory.search_entry.delete(0, "end")
        inventory.search_entry.insert(0, "25 وات")
        inventory.refresh()
        filtered = inventory.tree.row_count()
        inventory.search_entry.delete(0, "end")
        inventory.refresh()
        checks.append(("فیلتر انبار بر اساس «25 وات»", filtered == 3))

        # --- خدمات و هزینه‌ها: ثبت هزینه و خدمت از رابط کاربری
        cash = app.tabs["cash"]
        app.select_tab("cash")
        profit_before = int(store.month_totals(jy, jm)["profit"])
        cash.kind_combo.current(0)          # هزینه
        cash._kind_changed()
        cash.date.set(jy, jm, jd)
        cash.title_entry.insert(0, "اجاره مغازه")
        cash.category.set("اجاره")
        cash.amount.set_value(5000000)
        cash.save()
        app.root.update()
        month = store.month_totals(jy, jm)
        checks.append(("ثبت هزینه از تب خدمات و هزینه‌ها",
                       int(month["expense_total"]) == 5000000))
        checks.append(("هزینه از سود همان ماه کم شد",
                       int(month["net_profit"]) == profit_before - 5000000))

        cash.kind_combo.current(1)          # خدمت
        cash._kind_changed()
        cash.title_entry.insert(0, "تعمیر نمایشگر")
        cash.category.set("تعمیرات و تعویض قطعه")
        cash.amount.set_value(350000)
        cash.save()
        app.root.update()
        month = store.month_totals(jy, jm)
        checks.append(("ثبت خدمت و اضافه شدن به درآمد همان ماه",
                       int(month["service_total"]) == 350000))
        checks.append(("سود خالص ماه = کالا + خدمات − هزینه",
                       int(month["net_profit"]) == profit_before + 350000 - 5000000))

        cash.refresh()
        checks.append(("فهرست خدمات و هزینه‌ها پر شد", cash.tree.row_count() == 2))
        cash.tree.select_first()
        first = cash.tree.selected()
        cash._load_entry(first)
        cash.amount.set_value(400000)
        cash.save()
        app.root.update()
        edited = store.cash_entry(int(first["__entry_id"]))
        checks.append(("ویرایش ثبت خدمات/هزینه",
                       edited is not None and int(edited["amount"]) == 400000))

        cash.refresh()
        cash.tree.select_first()
        row = cash.tree.selected()
        entry_id = int(row["__entry_id"])
        cash.delete_selected()
        app.root.update()
        checks.append(("حذف ثبت خدمات/هزینه", store.cash_entry(entry_id) is None))

        # --- گزارش ماهانه باید خدمات و هزینه ماه را نشان بدهد
        app.select_tab("reports")
        reports = app.tabs["reports"]
        reports.refresh()
        reports.months_tree.select_first()
        app.root.update()
        selected = reports.months_tree.selected() or {}
        month_row = store.month_totals(*selected.get("__ym", (jy, jm)))
        checks.append(("ستون خدمات و هزینه در گزارش ماهانه هست",
                       "service" in selected and "expense" in selected and "net" in selected))
        checks.append(("ریز خدمات/هزینه‌های ماه در گزارش دیده می‌شود",
                       reports.cash_tree.row_count() ==
                       len(store.month_cash_entries(*selected.get("__ym", (jy, jm))))))
        checks.append(("سود خالص گزارش با فرمول کالا+خدمات−هزینه می‌خواند",
                       int(month_row["net_profit"]) == int(month_row["profit"])
                       + int(month_row["service_total"]) - int(month_row["expense_total"])))
        # --- اندازهٔ پنجره نباید از صفحهٔ نمایش بزرگ‌تر باشد (دکمهٔ ثبت گم نشود)
        geometry = app.root.geometry()
        try:
            size = geometry.split("+")[0]
            win_w, win_h = (int(x) for x in size.split("x"))
        except ValueError:
            win_w = win_h = 0
        checks.append(("اندازهٔ پنجره با صفحهٔ نمایش جور است (دکمهٔ ثبت بیرون صفحه نمی‌افتد)",
                       0 < win_w <= app.root.winfo_screenwidth() and
                       0 < win_h <= app.root.winfo_screenheight()))

        # --- شمارهٔ خودکار، ویرایش سطر و ویرایش فاکتور خرید
        app.select_tab("purchase")
        purchase = app.tabs["purchase"]
        purchase.refresh()
        purchase.picker.entry.delete(0, "end")
        purchase.picker.entry.insert(0, "شارژر تایپ سی انکر")
        purchase.picker._run_search()
        purchase.picker._hide()
        purchase.qty.set_value(5)
        purchase.price.set_value(180000)
        purchase.add_line()
        line_dialog = LineEditDialog(purchase, store, app.fmt, purchase.lines[0],
                                     allow_new=True)
        line_dialog.qty.set_value(7)
        line_dialog.price.set_value(160000)
        line_dialog._save()
        edited_line = dict(line_dialog.result or {})
        if edited_line:
            purchase.lines[0] = edited_line
            purchase._render_lines()
        checks.append(("ویرایش سطر پیش از ثبت، تعداد و قیمت را اصلاح کرد",
                       int(edited_line.get("qty") or 0) == 7 and
                       int(edited_line.get("unit_price") or 0) == 160000))
        purchase.save()
        app.root.update()
        charger = store.find_product("شارژر تایپ سی انکر")
        checks.append(("کالای تازه از فاکتور خرید به انبار اضافه شد",
                       charger is not None and
                       int(store.product(int(charger["id"]))["stock"]) == 7))
        checks.append(("قیمت خرید سطر اصلاح‌شده در انبار ثبت شد",
                       charger is not None and
                       int(store.product(int(charger["id"]))["avg_cost"]) == 160000))

        buy_invoices = store.list_invoices(kind="buy")
        buy_numbers = [inv["invoice_no"] for inv in buy_invoices]
        checks.append(("شمارهٔ فاکتور خرید خودکار و یکتا صادر شد",
                       bool(buy_numbers) and all(buy_numbers) and
                       len(set(buy_numbers)) == len(buy_numbers)))
        edited_invoice_id = int(buy_invoices[0]["id"])
        edited_number = buy_invoices[0]["invoice_no"]
        purchase.load_invoice(edited_invoice_id)
        checks.append(("فاکتور خرید برای ویرایش در همان صفحه بارگذاری شد",
                       purchase.editing_id == edited_invoice_id and
                       len(purchase.lines) == len(store.invoice_lines(edited_invoice_id))))
        purchase.lines[0]["qty"] = 9
        purchase.save()
        app.root.update()
        checks.append(("ویرایش فاکتور خرید، موجودی انبار را اصلاح کرد",
                       int(store.product(int(charger["id"]))["stock"]) == 9))
        checks.append(("ویرایش فاکتور، شمارهٔ فاکتور را عوض نکرد",
                       store.invoice(edited_invoice_id)["invoice_no"] == edited_number))

        # --- هشدار قیمت خرید جدید در فاکتور فروش
        app.select_tab("sale")
        sale = app.tabs["sale"]
        klg = store.find_product("کلگی 25 وات شرکت اکس")
        store.add_purchase([{"product_id": int(klg["id"]), "qty": 3,
                             "unit_price": 99999}], jy, jm, jd, party="پخش گران‌تر")
        sale.refresh()
        sale.preset_product(store.product(int(klg["id"])))
        app.root.update()
        notice = sale.info_buyprice.cget("text")
        checks.append(("هشدار تغییر قیمت خرید در فاکتور فروش دیده می‌شود",
                       "قیمت خرید" in notice and app.fmt.money_t(99999) in notice))
        sale.qty.set_value(1)
        sale.price.set_value(120000)
        sale.add_line()
        checks.append(("سطر فروش، قیمت خرید جدید را نگه می‌دارد",
                       int(sale.lines[-1].get("latest_buy") or 0) == 99999))
        sale.save()
        app.root.update()
        sell_numbers = [inv["invoice_no"] for inv in store.list_invoices(kind="sell")]
        checks.append(("شمارهٔ فاکتور فروش خودکار و یکتا صادر شد",
                       bool(sell_numbers) and all(sell_numbers) and
                       len(set(sell_numbers)) == len(sell_numbers)))
        checks.append(("شمارهٔ خرید و فروش با هم تداخل ندارند",
                       not (set(buy_numbers) & set(sell_numbers))))

        # --- ویرایش فاکتور فروش از تاریخچه (همان دکمهٔ «ویرایش فاکتور»)
        sell_id = int(store.list_invoices(kind="sell")[0]["id"])
        app.edit_invoice(sell_id)
        app.root.update()
        checks.append(("دکمهٔ ویرایش، فاکتور را در صفحهٔ فروش باز می‌کند",
                       sale.editing_id == sell_id and
                       len(sale.lines) == len(store.invoice_lines(sell_id))))
        stock_before_cancel = int(store.product(int(klg["id"]))["stock"])
        sale.cancel_invoice_edit()
        checks.append(("انصراف از ویرایش، موجودی را دست نمی‌زند",
                       int(store.product(int(klg["id"]))["stock"]) == stock_before_cancel))

        # --- حذف کالا از انبار
        app.select_tab("inventory")
        inventory = app.tabs["inventory"]
        inventory.refresh()
        hist_pid = int(store.find_product("کلگی 25 وات شرکت اکس")["id"])
        inventory.tree.tree.selection_set(str(hist_pid))
        inventory.delete_product()
        checks.append(("حذف کالای دارای سابقه رد می‌شود", store.product(hist_pid) is not None))
        fresh_pid = store.save_product("کالای آزمایشی حذف")
        inventory.refresh()
        inventory.tree.tree.selection_set(str(fresh_pid))
        inventory.delete_product()
        checks.append(("حذف کالای بدون سابقه انجام می‌شود", store.product(fresh_pid) is None))

        # --- انبارهای چندگانه: انتقال، موجودی راکد، طرف حساب‌ها و به‌روزرسان
        from amirhesab.ui.tab_warehouses import AgingDialog, TransferDialog, UomDialog
        from amirhesab.ui.tab_reports import PartyDialog
        app.select_tab("warehouses")
        wh_tab = app.tabs["warehouses"]
        wh_tab.refresh()
        second_wh = store.save_warehouse("انبار آزمون رابط")
        app.refresh_all()
        wh_tab.refresh()
        transfer_product = store.find_product("کلگی 25 وات شرکت اکس")
        transfer_pid = int(transfer_product["id"])
        main_wh = store.default_warehouse_id()
        source_before = store.stock_in_warehouse(transfer_pid, main_wh)["qty"]
        transfer_dialog = TransferDialog(wh_tab, store, app.fmt, main_wh, transfer_pid)
        transfer_dialog.to_var.set("انبار آزمون رابط")
        transfer_dialog.qty_entry.set_value(1)
        transfer_dialog._save()
        app.root.update()
        checks.append(("دکمهٔ انتقال، کالا را به انبار دیگر می‌برد",
                       source_before > 0 and
                       store.stock_in_warehouse(transfer_pid, main_wh)["qty"] == source_before - 1 and
                       store.stock_in_warehouse(transfer_pid, second_wh)["qty"] == 1))
        checks.append(("انتقال، جمع موجودی و ارزش کل را تغییر نمی‌دهد",
                       store.consistency_check() == [] and
                       store.transfer_history(product_id=transfer_pid)))
        aging_dialog = AgingDialog(wh_tab, store, app.fmt, main_wh)
        aging_rows = aging_dialog.tree.row_count()
        aging_dialog.destroy()
        checks.append(("گزارش موجودی راکد باز می‌شود",
                       aging_rows == len(store.aging_report(90, warehouse_id=main_wh))))
        uom_dialog = UomDialog(wh_tab, store, app.fmt, transfer_pid, main_wh)
        uom_dialog.unit_var.set("کارتن")
        uom_dialog.factor.set_value(12)
        uom_dialog._add()
        uoms = store.product_uoms(transfer_pid)
        checks.append(("تعریف واحد فرعی (کارتن = ۱۲ عدد) ذخیره می‌شود",
                       len(uoms) == 1 and uoms[0]["name"] == "کارتن" and
                       float(uoms[0]["factor"]) == 12))
        uom_dialog.tree.tree.selection_set(str(uoms[0]["id"]))
        uom_dialog._delete()
        checks.append(("حذف واحد فرعی، موجودی انبار را تغییر نمی‌دهد",
                       store.product_uoms(transfer_pid) == [] and
                       store.stock_in_warehouse(transfer_pid, main_wh)["qty"] > 0))
        uom_dialog.destroy()
        party_dialog = PartyDialog(app.tabs["reports"], store, app.fmt)
        party_rows = party_dialog.tree.row_count()
        party_dialog.destroy()
        checks.append(("خلاصهٔ طرف حساب‌ها ساخته می‌شود",
                       party_rows == len(store.party_summary())))

        # --- دفتر مشتری/تأمین‌کننده، صورت‌حساب و صندوق
        linked_sale = store.add_sale(
            [{"product_id": transfer_pid, "qty": 1, "unit_price": 120000}],
            jy, jm, jd, party="مشتری آزمون رابط", paid=50000)
        app.refresh_all()
        app.select_tab("parties")
        parties_tab = app.tabs["parties"]
        parties_tab.refresh()
        checks.append(("صفحهٔ طرف حساب‌ها ماندهٔ مشتری را نشان می‌دهد",
                       parties_tab.tree.row_count() == len(store.party_balances()) and
                       any(r["name"] == "مشتری آزمون رابط"
                           for r in store.party_balances())))
        statement_dialog = tab_parties.StatementDialog(
            parties_tab, store, app.fmt, "مشتری آزمون رابط")
        statement_dialog.refresh()
        statement_rows = statement_dialog.tree.row_count()
        statement_closing = int(statement_dialog.statement.get("closing") or 0)
        statement_dialog.destroy()
        checks.append(("صورت‌حساب و گردش حساب مشتری ساخته می‌شود",
                       statement_rows >= 2 and statement_closing == 70000))

        app.select_tab("till")
        till_tab = app.tabs["till"]
        till_tab.refresh()
        checks.append(("دفتر صندوق همهٔ گردش‌ها را نشان می‌دهد",
                       till_tab.tree.row_count() == len(store.cash_movements()) and
                       store.cash_balance() == int(till_tab.summary["balance"])))
        cash_before = store.cash_balance()
        pay_dialog = tab_parties.PaymentDialog(
            till_tab, store, app.fmt, "in", party="مشتری آزمون رابط")
        pay_dialog.amount.set_value(20000)
        pay_dialog.note_entry.insert(0, "دریافت آزمون رابط")
        pay_dialog._save()
        checks.append(("پنجرهٔ دریافت از مشتری پرداخت را ثبت می‌کند",
                       pay_dialog.result is not None and
                       store.cash_balance() == cash_before + 20000 and
                       store.party_balance("مشتری آزمون رابط") == 50000))
        app.refresh_all()
        checks.append(("ماندهٔ صندوق در نوار بالای برنامه دیده می‌شود",
                       bool(app.cash_var.get()) and
                       app.fmt.money(store.cash_balance()) in app.cash_var.get()))
        checks.append(("همهٔ گردش‌های فاکتور و پرداخت در صندوق سالم است",
                       store.consistency_check() == []))

        # --- دکمه‌های به‌روزرسانی تنظیمات (بدون تماس با اینترنت)
        settings_tab = app.tabs["settings"]
        checks.append(("دکمهٔ به‌روزرسانی در تنظیمات فعال است",
                       str(settings_tab.update_button.cget("state")) == "normal" and
                       "به‌روزرسانی" in str(settings_tab.update_button.cget("text"))))
        checks.append(("نسخهٔ فعلی در بخش دربارهٔ برنامه دیده می‌شود",
                       VERSION in str(settings_tab.about_label.cget("text"))))

        # --- نمایش اعداد و تاریخ فارسی
        store.set_setting("fa_digits", "1")
        checks.append(("اعداد رابط با ارقام فارسی نمایش داده می‌شوند",
                       app.fmt.qty(1234567) == "۱,۲۳۴,۵۶۷" and
                       app.fmt.date("1405/07/22") == "۱۴۰۵/۰۷/۲۲"))
        store.set_setting("fa_digits", "0")
        checks.append(("خاموش کردن اعداد فارسی ارقام لاتین می‌دهد",
                       app.fmt.qty(1234567) == "1,234,567"))
        store.set_setting("fa_digits", "1")

        # --- همهٔ دکمه‌های همهٔ صفحه‌ها به یک کار وصل باشند
        import tkinter as _tk
        from tkinter import ttk as _ttk

        def _buttons(widget):
            yield widget
            for child in widget.winfo_children():
                yield from _buttons(child)

        unwired = []
        for key, tab in app.tabs.items():
            for widget in _buttons(tab):
                if isinstance(widget, _ttk.Button):
                    try:
                        command = widget.cget("command")
                    except _tk.TclError:
                        command = ""
                    if not str(command).strip():
                        unwired.append(f"{key}:{widget.cget('text')}")
        checks.append(("همهٔ دکمه‌های صفحه‌ها به یک کار وصل‌اند" + (
            " (" + "، ".join(unwired[:3]) + ")" if unwired else ""),
            not unwired))

        # --- ظاهر تازه: لوگو، حالت تیره، بزرگ‌نمایی فت، منوی چندردیفه
        checks.append(("لوگوی برنامه در سرصفحه دیده می‌شود",
                       getattr(app, "logo_label", None) is not None))
        before_bg = theme_module.COLORS["bg"]
        app.set_theme_mode("dark")
        app.root.update()
        checks.append(("حالت تیره فوراً روی رنگ پس‌زمینه اعمال می‌شود",
                       theme_module.COLORS["bg"] != before_bg and
                       theme_module.mode() == "dark"))
        app.set_theme_mode("light")
        app.root.update()
        checks.append(("برگشت به حالت روشن هم بی‌درنگ اعمال می‌شود",
                       theme_module.COLORS["bg"] == before_bg and
                       theme_module.mode() == "light"))

        base_before = theme_module.fonts()["base"][1]
        app.set_font_scale(1.3)
        app.root.update()
        base_big = theme_module.fonts()["base"][1]
        checks.append(("بزرگ‌نمایی فت اندازهٔ متن را زیاد می‌کند",
                       base_big > base_before))
        app.set_font_scale(1.0)
        app.root.update()
        checks.append(("برگشت اندازهٔ فت به حالت معمولی",
                       theme_module.fonts()["base"][1] == base_before))

        # منو در پنجرهٔ باریک باید چندردیفه بچیند و هیچ دکمه‌ای روی دیگری نیفتد
        try:
            app.root.deiconify()
            app.root.geometry("920x680")
            app.root.update()
            app._nav_signature = None
            app._layout_nav()
            app.root.update()
            rows = {}
            for key, widget in app._nav_items:
                info = widget.grid_info()
                rows.setdefault(int(info["row"]), []).append(widget)
            overlap = False
            outside = False
            nav_left = app.nav_bar.winfo_rootx()
            nav_right = nav_left + app.nav_bar.winfo_width()
            for widgets_in_row in rows.values():
                spans = sorted((w.winfo_rootx(), w.winfo_rootx() + w.winfo_width())
                               for w in widgets_in_row)
                for (start_a, end_a), (start_b, _end_b) in zip(spans, spans[1:]):
                    if end_a > start_b + 1:
                        overlap = True
                for start, end in spans:
                    if start < nav_left - 1 or end > nav_right + 1:
                        outside = True
            checks.append(("منو در پنجرهٔ باریک چندردیفه می‌شود و روی هم نمی‌افتد",
                           bool(rows) and not overlap and not outside))
        finally:
            app.root.withdraw()
            app.root.update()

        # ماشین‌حساب: باز شدن، محاسبه و بستن
        app.open_calculator()
        calc = app._calculator
        app.root.update()
        for key in ("7", "×", "8", "="):
            calc.press(key)
        result_text = str(calc.display.cget("text"))
        calc.destroy()
        app._calculator = None
        checks.append(("ماشین‌حساب باز می‌شود و ۷×۸ را ۵۶ حساب می‌کند",
                       calc.result == 56 and
                       ("56" in result_text or "۵۶" in result_text)))

        # فاکتور چاپی: لوگو، بلوک پرداخت و مبلغ به حروف
        printed_invoice = store.list_invoices(kind="sell")
        if printed_invoice:
            doc = store.invoice(int(printed_invoice[0]["id"]))
            doc_lines = store.invoice_lines(int(printed_invoice[0]["id"]))
            html = printing.invoice_html(doc, doc_lines, store, app.fmt)
            checks.append(("فاکتور چاپی، لوگو و سربرگ فروشگاه را دارد",
                           "data:image/png;base64" in html and
                           "brand-logo" in html))
            checks.append(("فاکتور چاپی، مبلغ کل و مانده را برجسته نشان می‌دهد",
                           "مبلغ کل فاکتور" in html and
                           "مانده (بدهی طرف حساب)" in html and
                           "مبلغ به حروف" in html))

        # --- قفل رمز ورود
        store.set_pin("1234")
        checks.append(("قفل رمز ورود فعال می‌شود",
                       store.has_pin() and store.verify_pin("1234") and
                       not store.verify_pin("0000")))
        store.clear_pin("1234")
        checks.append(("برداشتن رمز با رمز درست انجام می‌شود", not store.has_pin()))

        checks.append(("ساختار اطلاعات با نسخهٔ برنامه هماهنگ است",
                       store.db.schema_version == db_module.SCHEMA_VERSION))
        checks.append(("فایل اطلاعات سالم و بدون اختلاف است",
                       store.consistency_check() == []))
    except Exception:
        crashed = traceback.format_exc()
        checks.append(("اجرای بدون خطا", False))
    finally:
        if app is not None:
            try:
                app.on_close()
            except Exception:
                pass

    ok = all(bool(passed) for _name, passed in checks) and not crashed
    report = ["=== آزمون خودکار رابط کاربری ==="]
    report += [("[OK]   " if passed else "[FAIL] ") + name for name, passed in checks]
    if crashed:
        report += ["", "--- متن خطا ---", crashed]
    report += [f"محل دادهٔ آزمون: {tmp}",
               "نتیجه: " + ("همه‌چیز درست است." if ok else "ایراد پیدا شد!")]
    text = "\n".join(report)
    _emit(text)
    target = os.environ.get("AMIRHESAB_SELFTEST_REPORT")
    if target:
        try:
            Path(target).parent.mkdir(parents=True, exist_ok=True)
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(text + "\n")
        except OSError:
            pass
    return 0 if ok else 1


def _emit_report(title: str, checks, crashed: str = "") -> int:
    """نوشتن گزارش یک آزمون خودکار و برگرداندن کد خروج."""
    ok = all(bool(passed) for _name, passed in checks) and not crashed
    report = [f"=== {title} ==="]
    report += [("[OK]   " if passed else "[FAIL] ") + name for name, passed in checks]
    if crashed:
        report += ["", "--- متن خطا ---", crashed]
    report += ["نتیجه: " + ("همه‌چیز درست است." if ok else "ایراد پیدا شد!")]
    text = "\n".join(report)
    _emit(text)
    target = os.environ.get("AMIRHESAB_SELFTEST_REPORT")
    if target:
        try:
            Path(target).parent.mkdir(parents=True, exist_ok=True)
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(text + "\n")
        except OSError:
            pass
    return 0 if ok else 1


def run_core_selftest() -> int:
    """آزمون بدون رابط گرافیکی: منطق انبار، سود، خدمات/هزینه‌ها و فایل اطلاعات.

    روی سرورهای ساخت (CI) که پنجرهٔ گرافیکی ندارند و برای بررسی سریع نسخهٔ
    نصب‌شده مناسب است (به Tkinter نیازی ندارد).
    """
    import tempfile

    from amirhesab.core import db as db_module
    from amirhesab.core import fontcheck
    from amirhesab.core import jalali, security
    from amirhesab.core.services import Store, StoreError

    tmp = Path(tempfile.mkdtemp(prefix="amirhesab-core-selftest-"))
    previous = os.environ.get("AMIRHESAB_DATA_DIR")
    os.environ["AMIRHESAB_DATA_DIR"] = str(tmp)
    checks = []
    crashed = ""
    store = None
    try:
        store = Store(tmp / "amirhesab.db", auto_backup=False)
        checks.append(("نسخهٔ ساختار اطلاعات با نسخهٔ برنامه هماهنگ است",
                       store.db.schema_version == db_module.SCHEMA_VERSION))
        checks.append(("جدول خدمات و هزینه‌ها ساخته شده است",
                       "cash_entries" in store.db._table_names()))

        # --- فونت همراه برنامه: ضامن اینکه هر انتشار فونت کاملی را با خود دارد.
        # این بررسی به پنجره نیاز ندارد، پس روی سرور ساخت و روی exe ساخته‌شده
        # (که فونت را در _MEIPASS دارد) هم اجرا می‌شود.
        fonts = fontcheck.bundled_fonts()
        gaps = {family: chars for family, chars in
                ((family, fontcheck.missing_chars(path))
                 for family, path in fonts.items()) if chars}
        checks.append(("فونت فارسی همراه برنامه هست (Vazirmatn)",
                       "Vazirmatn" in fonts))
        checks.append(("فونت همراه برنامه همهٔ اعداد و نشانه‌های رابط را رسم می‌کند",
                       bool(fonts) and not gaps))

        jy, jm, jd = jalali.today()
        store.add_purchase([
            {"name": "کلگی 25 وات شرکت تست", "qty": 10, "unit_price": 45000},
            {"name": "باتری آیفون 11 تست", "qty": 5, "unit_price": 320000},
        ], jy, jm, jd, party="تأمین‌کنندهٔ آزمون")
        checks.append(("کالاها با میانگین قیمت خرید ثبت شدند",
                       len(store.products()) == 2 and
                       int(store.find_product("کلگی 25 وات شرکت تست")["avg_cost"]) == 45000))

        pid = int(store.find_product("کلگی 25 وات شرکت تست")["id"])
        sale = store.add_sale([{"product_id": pid, "qty": 2, "unit_price": 60000}],
                              jy, jm, jd, party="مشتری آزمون")
        checks.append(("فروش، سود و موجودی را درست حساب کرد",
                       int(sale["profit"]) == 30000 and
                       int(store.product(pid)["stock"]) == 8))

        store.add_cash_entry("expense", "اجاره مغازه (آزمون)", 5000000, jy, jm, 1)
        store.add_cash_entry("service", "تعمیر نمایشگر (آزمون)", 350000, jy, jm, 2)
        month = store.month_totals(jy, jm)
        checks.append(("سود خالص ماه = کالا + خدمات − هزینه",
                       int(month["net_profit"]) == int(month["profit"])
                       + int(month["service_total"]) - int(month["expense_total"])))
        checks.append(("خدمات و هزینه‌ها روی انبار اثر ندارند",
                       int(store.product(pid)["stock"]) == 8))

        invoice = store.list_invoices(kind="sell")[0]
        store.delete_invoice(int(invoice["id"]))
        checks.append(("حذف فاکتور، موجودی و سود را برگرداند",
                       int(store.product(pid)["stock"]) == 10 and
                       int(store.month_totals(jy, jm)["profit"]) == 0))
        checks.append(("محاسبات انبار سالم است", store.consistency_check() == []))

        # --- شمارهٔ خودکار اسناد (خرید، فروش، هزینه، خدمت)
        second_buy = store.add_purchase(
            [{"name": "کالای شماره‌دار", "qty": 1, "unit_price": 5000}], jy, jm, jd)
        second_sale = store.add_sale(
            [{"product_id": pid, "qty": 1, "unit_price": 60000}], jy, jm, jd)
        numbers = [inv["invoice_no"] for inv in store.list_invoices()] \
            + [row["invoice_no"] for row in store.list_cash_entries()]
        checks.append(("هر سند شمارهٔ خودکار گرفت",
                       bool(second_buy["invoice_no"]) and bool(second_sale["invoice_no"])
                       and all(numbers)))
        checks.append(("شمارهٔ اسناد تکراری نیست", len(set(numbers)) == len(numbers)))
        checks.append(("شمارهٔ فاکتورهای خرید و فروش جدا از هم است",
                       second_buy["invoice_no"] != second_sale["invoice_no"]))

        # --- ویرایش فاکتور: موجودی و میانگین قیمت اصلاح می‌شود
        store.update_invoice(int(second_buy["invoice_id"]),
                             [{"product_id": int(store.find_product("کالای شماره‌دار")["id"]),
                               "qty": 4, "unit_price": 6000}], jy, jm, jd)
        numbered = store.find_product("کالای شماره‌دار")
        checks.append(("ویرایش فاکتور خرید، موجودی و میانگین قیمت را اصلاح کرد",
                       int(store.product(int(numbered["id"]))["stock"]) == 4 and
                       int(store.product(int(numbered["id"]))["avg_cost"]) == 6000))
        sale_to_edit = store.list_invoices(kind="sell")[0]
        store.update_invoice(int(sale_to_edit["id"]),
                             [{"product_id": pid, "qty": 2, "unit_price": 65000}],
                             jy, jm, jd)
        checks.append(("ویرایش فاکتور فروش، سود و موجودی را بازمحاسبه کرد",
                       int(store.product(pid)["stock"]) == 8 and
                       int(store.month_totals(jy, jm)["profit"]) == (65000 - 45000) * 2))
        checks.append(("محاسبات انبار بعد از ویرایش سالم است",
                       store.consistency_check() == []))

        # --- قیمت خرید جدید
        store.add_purchase([{"product_id": pid, "qty": 2, "unit_price": 55000}], jy, jm, jd)
        price_info = store.buy_price_info(pid)
        checks.append(("تغییر قیمت خرید جدید تشخیص داده می‌شود",
                       price_info["changed"] and price_info["latest_price"] == 55000
                       and price_info["previous_price"] == 45000))

        # --- طرف حساب، پرداخت و صندوق
        store.add_purchase(
            [{"product_id": pid, "qty": 1, "unit_price": 10000}],
            jy, jm, jd, party="تأمین‌کنندهٔ آزمون", paid=4000)
        supplier = store.party_by_name("تأمین‌کنندهٔ آزمون")
        checks.append(("طرف حساب از فاکتور خرید ساخته می‌شود",
                       supplier is not None and supplier["kind"] == "supplier"))
        checks.append(("ماندهٔ تأمین‌کننده و جمع بدهی درست است",
                       store.party_balance("تأمین‌کنندهٔ آزمون") == -6000 and
                       store.payables_total() >= 6000))
        cash_before = store.cash_balance()
        store.add_payment("out", 1000, jy, jm, jd,
                          party="تأمین‌کنندهٔ آزمون", source="pay",
                          method="card", note="پرداخت آزمون")
        checks.append(("پرداخت به تأمین‌کننده از صندوق کم می‌کند",
                       store.cash_balance() == cash_before - 1000 and
                       store.party_balance("تأمین‌کنندهٔ آزمون") == -5000))
        statement = store.party_ledger("تأمین‌کنندهٔ آزمون")
        checks.append(("صورت‌حساب تأمین‌کننده گردش و مانده را نشان می‌دهد",
                       len(statement["rows"]) >= 2 and statement["closing"] < 0))
        store.set_cash_opening(250000, "موجودی آزمون")
        checks.append(("تنظیم موجودی اولیهٔ صندوق اعمال می‌شود",
                       store.cash_balance() == cash_before - 1000 + 250000))

        # --- گروه طرف حساب و گزارش گردش موجودی
        store.save_party("گروه آزمون", party_group="همکار")
        checks.append(("گروه طرف حساب ذخیره و فهرست می‌شود",
                       "همکار" in store.party_groups() and
                       len(store.parties(group="همکار")) == 1))
        turnover = store.inventory_turnover()
        checks.append(("گزارش گردش موجودی برای همهٔ کالاها ساخته می‌شود",
                       len(turnover) == len(store.products()) and
                       any(int(row["sold"]) for row in turnover)))

        # --- حذف کالا
        temp_pid = store.save_product("کالای بدون سابقه (آزمون)")
        store.delete_product(temp_pid)
        checks.append(("کالای بدون سابقه حذف می‌شود", store.product(temp_pid) is None))
        try:
            store.delete_product(pid)
            checks.append(("حذف کالای دارای سابقه رد می‌شود", False))
        except StoreError:
            checks.append(("حذف کالای دارای سابقه رد می‌شود", True))

        # --- رمز ورود
        store.set_pin("1234")
        checks.append(("رمز ورود ذخیره و بررسی می‌شود",
                       store.has_pin() and store.verify_pin("1234")
                       and not store.verify_pin("9999")))
        store.clear_pin("1234")
        checks.append(("رمز برداشته می‌شود", not store.has_pin()))

        # --- کاربران و سطوح دسترسی
        owner = store.owner()
        checks.append(("حساب پیش‌فرض مدیر اصلی با admin/1111 وارد می‌شود",
                       store.has_users() and owner is not None and
                       owner["role"] == "owner" and
                       store.authenticate("admin", "1111") is not None and
                       store.authenticate("admin", "0000") is None))
        checks.append(("اولین ورود مدیر اصلی تغییر نام کاربری و رمز می‌خواهد",
                       bool(owner and owner.get("must_change"))))
        store.add_user("فروشنده", "5678", role="admin", name="فروشندهٔ مغازه")
        admin = store.user_by_username("فروشنده")
        checks.append(("ادمین بدون دسترسی به تنظیمات و مدیریت کاربران است",
                       admin is not None and
                       store.authenticate("فروشنده", "5678") is not None and
                       not security.can_manage_users(admin) and
                       not security.can_access_settings(admin)))
        checks.append(("امنیت حساب‌ها بدون نمک و هش رمز به رابط می‌رود",
                       "hash" not in admin and "salt" not in admin))

        try:
            store.add_cash_entry("expense", "", 0, jy, jm, 1)
            checks.append(("جلوی ثبت نادرست خدمات/هزینه گرفته می‌شود", False))
        except StoreError:
            checks.append(("جلوی ثبت نادرست خدمات/هزینه گرفته می‌شود", True))

        backup = store.backup_to(tmp / "backup-test.db")
        info = db_module.inspect_db(backup)
        checks.append(("پشتیبان‌گیری و خواندن فایل اطلاعات درست کار می‌کند",
                       info["readable"] and info["integrity"] == "ok" and
                       info["counts"].get("cash_entries") == 2))
        checks.append(("گزارش ماهانه خدمات و هزینه‌ها را نشان می‌دهد",
                       any(int(m["service_total"]) or int(m["expense_total"])
                           for m in store.months_summary())))
    except Exception:
        crashed = traceback.format_exc()
        checks.append(("اجرای بدون خطا", False))
    finally:
        if store is not None:
            try:
                store.close()
            except Exception:
                pass
        if previous is None:
            os.environ.pop("AMIRHESAB_DATA_DIR", None)
        else:
            os.environ["AMIRHESAB_DATA_DIR"] = previous
    return _emit_report("آزمون خودکار منطق برنامه (بدون رابط گرافیکی)", checks, crashed)


def run_selftest_qt() -> int:
    """آزمون خودکار صفحه‌های Qt بدون نیاز به نمایشگر (QT_QPA_PLATFORM=offscreen).

    همهٔ صفحه‌ها ساخته و بروزرسانی می‌شوند، سپس مسیرهای اصلی حسابداری از دل
    همان ویجت‌ها اجرا می‌شوند تا هم منطق و هم اتصال دکمه‌ها آزموده شود.
    """
    import tempfile

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    checks = []
    tmp = Path(tempfile.mkdtemp(prefix="amirhesab-qt-selftest-"))
    app = None

    def _noop(*_args, **_kwargs):
        return True

    def _check(name: str, ok: bool) -> None:
        checks.append((name, bool(ok)))

    try:
        from amirhesab.core import jalali
        from amirhesab.qt import (app as qt_app_module, tab_cash, tab_cheques,
                                  tab_dashboard, tab_history, tab_inventory,
                                  tab_parties, tab_purchase, tab_reports,
                                  tab_returns, tab_sale, tab_settings, tab_till,
                                  tab_warehouses, dialogs as dialogs_module)
        from amirhesab.qt.login import ensure_qt_app

        for module in (qt_app_module, dialogs_module, tab_cash, tab_cheques,
                       tab_dashboard, tab_history, tab_inventory, tab_parties,
                       tab_purchase, tab_reports, tab_returns, tab_sale,
                       tab_settings, tab_till, tab_warehouses):
            for name in ("info", "warn", "error"):
                setattr(module, name, _noop)
            setattr(module, "confirm", _noop)

        ensure_qt_app()
        app = qt_app_module.QtApp(db_path=tmp / "qt-selftest.db", start_hidden=True,
                                  user={"username": "admin", "name": "مدیر",
                                        "role": "owner"})
        store = app.store
        jy, jm, jd = jalali.today()

        store.add_purchase([
            {"name": "کلگی 25 وات شرکت اکس", "brand": "شرکت اکس", "category": "کلگی",
             "qty": 10, "unit_price": 45000},
            {"name": "باتری آیفون 11", "brand": "اپل", "category": "باتری",
             "qty": 3, "unit_price": 320000},
        ], jy, jm, jd, party="پخش تست")
        _check("ثبت فاکتور خرید", len(store.products()) == 2)

        keys = ("dashboard", "sale", "purchase", "returns", "history", "till",
                "cash", "cheques", "parties", "inventory", "warehouses",
                "reports", "settings")
        built = []
        for key in keys:
            app.select_tab(key)
            tab = app.tabs[key]
            tab.refresh()
            built.append(key)
        _check("ساخت و بروزرسانی همهٔ صفحه‌ها", len(built) == len(keys))

        # --- فروش از راه صفحهٔ فروش
        sale = app.tabs["sale"]
        app.select_tab("sale")
        product = store.find_product("کلگی 25 وات شرکت اکس")
        sale.party_entry.set_name("مشتری تست")
        sale.product_entry.set_name(product["name"])
        sale.qty.set_value(2)
        sale.price.set_value(60000)
        sale.add_line()
        _check("افزودن سطر در فاکتور فروش", len(sale.lines) == 1)
        sale.paid.set_value(50000)
        sale.save()
        _check("ثبت فاکتور فروش از رابط", len(store.list_invoices(kind="sell")) == 1)
        _check("فروش موجودی انبار را کم کرد",
               int(store.product(int(product["id"]))["stock"]) == 8)

        # --- پرداخت جزئی: فقط بخشی از حساب تسویه می‌شود
        before = store.party_balance("مشتری تست")
        dialog = dialogs_module.PaymentDialog(app.tabs["till"], store, app.fmt,
                                              direction="in", party="مشتری تست",
                                              party_kind="customer")
        dialog.amount.set_value(20000)
        dialog._save()
        after = store.party_balance("مشتری تست")
        _check("پرداخت جزئی فقط بخشی از حساب را تسویه می‌کند",
               dialog.result is not None and after == before - 20000)

        # --- چک و برگشت و انتقال انبار
        store.add_cheque("in", 150000, jy, jm, jd, party="مشتری تست",
                         bank="ملی", serial="1001")
        cheques = app.tabs["cheques"]
        cheques.refresh()
        _check("ثبت چک و نمایش در دفتر چک", len(store.list_cheques()) == 1)

        invoice = store.list_invoices(kind="sell")[0]
        line = store.invoice_lines(int(invoice["id"]))[0]
        store.add_return("sell_return",
                         [{"product_id": int(line["product_id"]), "qty": 1,
                           "unit_price": int(line["unit_price"])}],
                         jy, jm, jd, party="مشتری تست", refund=0,
                         original_invoice_id=int(invoice["id"]))
        returns_tab = app.tabs["returns"]
        returns_tab.refresh()
        _check("ثبت برگشت از فروش و بازگشت کالا به انبار",
               int(store.product(int(line["product_id"]))["stock"]) == 9)

        second = store.save_warehouse("انبار تست")
        store.transfer_stock(int(line["product_id"]), store.default_warehouse_id(),
                             int(second), 1, jy, jm, jd, note="آزمون")
        warehouse_tab = app.tabs["warehouses"]
        warehouse_tab.refresh()
        _check("انتقال کالا بین انبارها",
               int(store.stock_in_warehouse(int(line["product_id"]), int(second))["qty"]) == 1)

        # --- صندوق، خدمات و طرف حساب‌ها
        store.add_cash_entry("expense", "هزینهٔ تست", 25000, jy, jm, jd,
                             category="سایر")
        for key in ("till", "cash", "parties", "reports", "dashboard", "history"):
            app.select_tab(key)
            app.tabs[key].refresh()
        _check("دفتر صندوق و خدمات بروز می‌شوند", app.tabs["till"].tree.rowCount() >= 1)
        _check("فهرست طرف حساب‌ها مانده را نشان می‌دهد",
               app.tabs["parties"].tree.rowCount() >= 2)
        _check("گزارش ماهانه ساخته می‌شود", app.tabs["reports"].months_tree.rowCount() >= 1)

        # --- تنظیمات: کاربران، پشتیبان و نسخه
        settings = app.tabs["settings"]
        settings.refresh()
        _check("صفحهٔ تنظیمات نسخه را نشان می‌دهد",
               from_version_in := (__import__("amirhesab").VERSION in settings.update_label.text()))
        _check("فهرست کاربران در تنظیمات ساخته می‌شود",
               settings.users_tree.rowCount() >= 1)

        # --- خدمات با دریافتی جزئی و صفحهٔ خدمات
        cash_tab = app.tabs["cash"]
        app.select_tab("cash")
        cash_tab.kind_combo.setCurrentIndex(1)
        cash_tab.title_entry.setText("تعمیر نمایشگر")
        cash_tab.amount.set_value(100000)
        cash_tab.received.set_value(40000)
        cash_tab.party.set_name("مشتری تست")
        cash_tab.save()
        services = [row for row in store.list_cash_entries(kind="service")
                    if row.get("title") == "تعمیر نمایشگر"]
        _check("خدمت با دریافتی جزئی ثبت شد", len(services) == 1)
        _check("باقی‌ماندهٔ خدمت به حساب طرف حساب رفت",
               bool(services) and int(services[0].get("due") or 0) == 60000)
        cash_tab.refresh()
        _check("صفحهٔ خدمات ردیف تازه را نشان می‌دهد", cash_tab.tree.rowCount() >= 1)
        if services:
            updated = store.update_cash_entry(
                int(services[0]["id"]), "service", "تعمیر نمایشگر", 120000, jy, jm, jd,
                category="سایر", party="مشتری تست", received=120000)
            _check("ویرایش خدمت مبلغ و دریافتی را اصلاح کرد",
                   int(updated.get("amount") or 0) == 120000)

        # --- شمارش انبار و حد سفارش
        from amirhesab.qt.dialogs import ReconcileDialog
        warehouse_id = store.default_warehouse_id()
        preview = store.reconcile_preview(warehouse_id)
        reconcile = ReconcileDialog(app.tabs["warehouses"], store, app.fmt, warehouse_id)
        ledger_qty = int(preview[0]["ledger_qty"])
        reconcile.tree.cellWidget(0, 2).setText(str(ledger_qty + 2))
        reconcile._save()
        _check("شمارش انبار و ثبت مغایرت",
               bool(reconcile.result and reconcile.result.get("changed")))
        after = store.stock_in_warehouse(int(preview[0]["product_id"]), warehouse_id)
        _check("مغایرت شمارش موجودی را اصلاح کرد", int(after["qty"]) == ledger_qty + 2)
        product_id = int(preview[0]["product_id"])
        _check("کاردکس گردش کالا را دارد", bool(store.cardex(product_id, warehouse_id)))
        store.set_reorder_level(product_id, 999)
        _check("حد سفارش ذخیره شد",
               any(int(row.get("reorder_level") or 0) == 999
                   for row in store.warehouse_stock_rows(warehouse_id)
                   if int(row["product_id"]) == product_id))

        # --- یادآوری بدهی و نمودار سود
        store.add_sale([{"product_id": product_id, "qty": 1, "unit_price": 50000}],
                       jy, jm, jd, party="بدهکار آزمایشی", paid=0)
        reminders = store.debt_reminders()
        target = next((row for row in reminders
                       if str(row.get("name") or "") == "بدهکار آزمایشی"), None)
        message = str(target.get("message") or "") if target else ""
        from amirhesab.core.ptext import format_num
        _check("متن یادآوری بدهی ساخته می‌شود",
               target is not None and "ماندهٔ حساب" in message
               and format_num(50000, fa=False) in message)

        # --- خوانایی در حالت روز و شب
        from amirhesab.qt.style import qss as _qss
        from amirhesab.ui import theme as _theme
        _previous_mode = _theme.mode()
        _contrast = True
        for _mode in ("light", "dark"):
            _theme.set_mode(_mode)
            _style = _qss()
            _text = _theme.COLORS["text"]
            _contrast = (_contrast and f"color: {_text}" in _style
                         and f"background: {_theme.COLORS['card']}" in _style)
        _theme.set_mode(_previous_mode)
        app.root.setStyleSheet(_qss())
        _check("منوها و متن‌ها در حالت روز و شب خوانا هستند", _contrast)

        # --- تاریخچهٔ فاکتورها
        history = app.tabs["history"]
        history.kind_combo.setCurrentIndex(0)
        history.from_date.clear()
        history.to_date.clear()
        history.search.clear()
        history.refresh()
        _check("تاریخچهٔ فاکتورها فاکتورهای ثبت‌شده را نشان می‌دهد",
               history.tree.rowCount() >= 1)
        _check("فیلتر تاریخ تاریخچه پیش‌فرض خالی است",
               history.from_date.get() is None and history.to_date.get() is None
               and history.tree.rowCount() == len(store.list_invoices()))

        # --- برگشت کالا با انتخاب طرف حساب
        from amirhesab.qt import dialogs as _dialogs
        return_dialog = _dialogs.ReturnDialog(app.tabs["returns"], store, app.fmt)
        _check("پنجرهٔ برگشت هم فهرست طرف حساب دارد هم فهرست فاکتور",
               return_dialog.party_picker.completer() is not None
               and return_dialog.invoice_combo.count() >= 1)
        return_dialog.close()

        # --- حذف طرف حساب بدون گردش
        fresh = store.save_party("مشتری بدون سند آزمایشی", kind="customer")
        fresh_id = int(fresh["id"]) if isinstance(fresh, dict) else int(fresh)
        _check("طرف حساب تازه هیچ گردشی ندارد", store.party_usage(fresh_id) == 0)
        store.delete_party(fresh_id)
        _check("طرف حساب بدون گردش حذف شد", store.party(fresh_id) is None)

        # --- سربرگ فاکتور و صورت‌حساب
        from amirhesab.core import printing as _printing
        if not store.shop_name():
            store.set_setting("shop_name", "فروشگاه آزمون")
        shop_name = store.shop_name()
        invoice_row = store.invoice(int(store.list_invoices(kind="sell")[0]["id"]))
        invoice_lines = store.invoice_lines(int(invoice_row["id"]))
        invoice_html = _printing.invoice_html(invoice_row, invoice_lines, store, app.fmt)
        _check("سربرگ فاکتور نام فروشگاه و تاریخ/شمارهٔ سمت چپ را دارد",
               bool(shop_name) and shop_name in invoice_html
               and invoice_html.index("brand-side") < invoice_html.index("شمارهٔ فاکتور"))
        _check("فاکتور بدهی قبلی و جمع حساب مشتری را نشان می‌دهد",
               "بدهی قبلی" in invoice_html and "جمع حساب مشتری" in invoice_html)
        statement_doc = store.party_ledger(str(invoice_row.get("party") or ""))
        statement_html = _printing.statement_html(statement_doc, store, app.fmt)
        _check("سربرگ صورت‌حساب نام فروشگاه و تاریخ چاپ را دارد",
               bool(shop_name) and shop_name in statement_html
               and "تاریخ چاپ" in statement_html)
        reports_tab = app.tabs["reports"]
        _check("صفحهٔ گزارش‌ها جدول‌ها را فشرده نمی‌کند",
               reports_tab.months_tree.minimumHeight() >= 150
               and reports_tab.expense_tree.minimumHeight() >= 200
               and reports_tab.docs_tree.minimumHeight() >= 200)
        series = store.daily_profit_series(14)
        _check("سری سود روزانه ۱۴ روز است", len(series) == 14)
        _check("سود خالص = سود + خدمات − هزینه",
               all(int(item["net_profit"]) == int(item["profit"]) +
                   int(item["service"]) - int(item["expense"]) for item in series))
        reports = app.tabs["reports"]
        _check("گزارش دوره با بازهٔ تاریخ ساخته شد",
               bool(reports.report.get("from_iso")) and bool(reports.report.get("to_iso")))
        modes_ok = True
        try:
            for index in range(reports.mode_combo.count()):
                reports.mode_combo.setCurrentIndex(index)
            for index in range(reports.gran_combo.count()):
                reports.gran_combo.setCurrentIndex(index)
        except Exception:
            modes_ok = False
        _check("نمودار گزارش در همهٔ حالت‌ها رسم شد", modes_ok)

        # --- همهٔ پنجره‌های گفت‌وگو ساخته می‌شوند
        from amirhesab.qt import dialogs as dialog_module
        payments = store.list_payments()
        factories = [
            lambda: dialog_module.PaymentDialog(app.tabs["till"], store, app.fmt,
                                                party="مشتری تست"),
            lambda: dialog_module.OpeningDialog(app.tabs["till"], store, app.fmt),
            lambda: dialog_module.PartyFormDialog(app.tabs["parties"], store, app.fmt),
            lambda: dialog_module.StatementDialog(app.tabs["parties"], store, app.fmt,
                                                  "مشتری تست"),
            lambda: dialog_module.ChequeDialog(app.tabs["cheques"], store, app.fmt),
            lambda: dialog_module.ReturnDialog(app.tabs["returns"], store, app.fmt),
            lambda: dialog_module.WarehouseFormDialog(app.tabs["warehouses"], store,
                                                      app.fmt),
            lambda: dialog_module.TransferDialog(app.tabs["warehouses"], store, app.fmt),
            lambda: dialog_module.AgingDialog(app.tabs["warehouses"], store, app.fmt),
            lambda: dialog_module.UomDialog(app.tabs["warehouses"], store, app.fmt,
                                            product_id=product_id),
            lambda: dialog_module.ReorderDialog(app.tabs["warehouses"], store, app.fmt),
            lambda: dialog_module.UserFormDialog(app.tabs["settings"], store, app.fmt),
            lambda: dialog_module.CalculatorDialog(app.root),
        ]
        if payments:
            factories.append(
                lambda: dialog_module.PaymentEditDialog(app.tabs["till"], store, app.fmt,
                                                        int(payments[0]["id"])))
        opened = 0
        for factory in factories:
            widget = factory()
            opened += 1
            widget.close()
        _check("همهٔ پنجره‌های گفت‌وگو ساخته می‌شوند", opened == len(factories) and opened >= 13)

        # --- قیمت‌ها در فهرست انبار
        inventory_tab = app.tabs["inventory"]
        app.select_tab("inventory")
        inventory_tab.search_entry.setText("کلگی 25 وات شرکت اکس")
        inventory_tab.refresh()
        sample = store.find_product("کلگی 25 وات شرکت اکس")
        row_text = [inventory_tab.tree.item(0, column).text()
                    for column in range(inventory_tab.tree.columnCount())]
        _check("قیمت‌ها در فهرست انبار درست نمایش داده می‌شوند",
               sample is not None and row_text[5] == app.fmt.money(sample["avg_cost"])
               and row_text[6] == app.fmt.money(sample.get("sell_price") or 0))
        inventory_tab.search_entry.setText("")

        _check("همهٔ محاسبات انبار و حساب‌ها سالم است", store.consistency_check() == [])
        _check("ماندهٔ صندوق با گردش‌ها می‌خواند",
               store.cash_balance() == store.cash_summary()["balance"])
    except Exception:
        import traceback
        checks.append(("اجرای آزمون بدون خطا", False))
        _emit(traceback.format_exc())
    finally:
        if app is not None:
            try:
                app.on_close()
            except Exception:
                pass

    lines = [f"[{'OK' if ok else 'FAIL'}] {name}" for name, ok in checks]
    failed = [name for name, ok in checks if not ok]
    total = len(checks)
    lines.append(f"نتیجه: {total - len(failed)} از {total} بررسی موفق")
    text = "\n".join(lines)
    _emit(text)
    target = os.environ.get("AMIRHESAB_SELFTEST_REPORT")
    if target:
        try:
            Path(target).parent.mkdir(parents=True, exist_ok=True)
            Path(target).write_text(text + "\n", encoding="utf-8")
        except OSError:
            pass
    return 1 if failed else 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    options = _parse_args(argv)
    data_dir = options["data_dir"]
    if data_dir:
        os.environ["AMIRHESAB_DATA_DIR"] = data_dir

    if options["version"]:
        from amirhesab import VERSION
        from amirhesab.core.db import SCHEMA_VERSION
        _emit(f"AmirHesab {VERSION} — نسخهٔ ساختار اطلاعات: {SCHEMA_VERSION}")
        return 0
    if options["request_code"]:
        return run_license_command("request-code")
    if options["activate_license"] is not None:
        return run_license_command("activate", options["activate_license"])
    if options["license_status"]:
        return run_license_command("status")
    if options["data_info"]:
        from amirhesab.core.db import data_info_text
        _emit(data_info_text())
        return 0
    if options["check_update"]:
        from amirhesab import VERSION
        from amirhesab.core import updater
        try:
            info = updater.fetch_latest()
        except Exception as exc:              # noqa: BLE001 - پیام برای کاربر
            _emit(f"بررسی به‌روزرسانی ممکن نشد: {exc}")
            return 2
        latest = updater.version_text(info["version"])
        if updater.is_newer(info["version"], VERSION):
            _emit(f"نسخهٔ جدید موجود است: {latest} (نسخهٔ فعلی: {VERSION})")
            _emit("آدرس دانلود: " + info["url"])
        else:
            _emit(f"برنامه به‌روز است: {VERSION} (آخرین نسخه: {latest})")
        return 0
    if options["upgrade_data"]:
        # به‌روزرسانی ساختار اطلاعات بدون باز کردن پنجرهٔ برنامه (برای نصب‌کننده و پشتیبانی)
        from amirhesab.core.db import Database, data_info_text
        try:
            database = Database()
        except Exception as exc:
            title, message = _data_problem_message(exc)
            _emit(f"{title}\n{message}")
            return 2
        _emit(database.migration_summary())
        if database.migration_backup:
            _emit("پشتیبان قبل از به‌روزرسانی: " + str(database.migration_backup))
        database.close()
        _emit(data_info_text())
        return 0

    if options["set_pin"] is not None:
        # بازیابی رمز فراموش‌شده: گذاشتن یک رمز تازه روی همین رایانه
        # (اطلاعات فروشگاه دست‌نخورده می‌ماند؛ فقط رمز ورود عوض می‌شود)
        from amirhesab.core import security
        from amirhesab.core.services import Store, StoreError
        pin = security.normalize_pin(options["set_pin"])
        problem = security.pin_problem(pin)
        if problem:
            _emit(problem + "\n"
                  f"The PIN must be {security.MIN_PIN_LENGTH} to "
                  f"{security.MAX_PIN_LENGTH} digits (0-9).")
            return 2
        try:
            store = Store(auto_backup=False, auto_repair=False)
        except Exception as exc:  # noqa: BLE001
            title, message = _data_problem_message(exc)
            _emit(f"{title}\n{message}")
            return 2
        try:
            store.set_pin(pin)
            # همان رمز روی حساب مدیر اصلی هم گذاشته می‌شود تا ورود با
            # نام کاربری «admin» و همین رمز انجام شود (مسیر بازیابی رمز).
            owner = store.owner()
            if owner:
                store.set_user_password(int(owner["id"]), pin)
                # کاربر همین حالا رمز دلخواه گذاشته است؛ تغییر اجباری لازم نیست.
                store.update_user(int(owner["id"]), must_change=False)
            else:
                store.create_owner("admin", pin, name="مدیر اصلی")
        except StoreError as exc:
            _emit(str(exc))
            return 2
        finally:
            store.close()
        _emit(f"The main admin password was reset.\n"
              f"Username: admin\nNew password: {pin}\n"
              "Open the app and sign in with this username and password.\n"
              "Your shop data (products, invoices, services and expenses) "
              "was not touched.")
        return 0

    if options["reset_pin"]:
        # بازنشانی رمز ورود روی همین رایانه (اطلاعات فروشگاه دست‌نخورده می‌ماند)
        from amirhesab.core import security
        from amirhesab.core.db import Database
        try:
            database = Database()
        except Exception as exc:
            title, message = _data_problem_message(exc)
            _emit(f"{title}\n{message}")
            return 2
        had_pin = bool(database.meta_value(security.KEY_HASH))
        had_users = int(database.value("SELECT COUNT(*) FROM users", (), 0) or 0)
        try:
            with database.transaction():
                for key in (security.KEY_SALT, security.KEY_HASH,
                            security.KEY_ITERATIONS, security.KEY_SET_AT):
                    database.conn.execute("DELETE FROM meta WHERE key=?", (key,))
                database.conn.execute("DELETE FROM users")
        finally:
            database.close()
        if had_pin or had_users:
            _emit("The login accounts were reset.\n"
                  "The next launch signs in with admin / 1111 and asks for a new "
                  "username and password.\n"
                  "Your shop data (products, invoices, services and expenses) "
                  "was not touched.")
        else:
            _emit("No login account was set for this app.")
        return 0

    if options["selftest_core"]:
        return run_core_selftest()

    if options["selftest_qt"]:
        return run_selftest_qt()

    _dpi_aware()
    _load_bundled_fonts()   # پیش از ساخته شدن پنجره، تا Tk فونت را ببیند
    if options["selftest"]:
        return run_selftest()
    try:
        return run_app(data_dir)
    except Exception:
        details = traceback.format_exc()
        try:
            log_dir = os.path.join(os.environ.get("LOCALAPPDATA", "."), "AmirHesab")
            os.makedirs(log_dir, exist_ok=True)
            with open(os.path.join(log_dir, "error.log"), "a", encoding="utf-8") as fh:
                fh.write(details + "\n")
        except Exception:
            pass
        try:
            import tkinter.messagebox as mb
            mb.showerror("خطای برنامه",
                         "برنامه با خطا بسته شد. متن خطا در فایل error.log ذخیره شد.\n\n"
                         + details[-1500:])
        except Exception:
            _emit(details)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
