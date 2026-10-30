"""عکس‌برداری از صفحه‌های برنامه با دادهٔ نمونه (ابزار توسعه، داخل بستهٔ نهایی نمی‌رود).

اجرا:  .venv\\Scripts\\python.exe tools\\screenshot_demo.py
خروجی: docs/shot-*.png
"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
from pathlib import Path

# خروجی UTF-8 تا چاپ متن فارسی روی کنسول‌های غیرفارسی خطا ندهد
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["AMIRHESAB_DATA_DIR"] = str(Path(tempfile.mkdtemp(prefix="amirhesab-shot-")))

from PIL import ImageGrab  # noqa: E402

from amirhesab.core import jalali  # noqa: E402
from amirhesab.ui.app import AmirApp  # noqa: E402

OUT = ROOT / "docs"
OUT.mkdir(exist_ok=True)


def seed(store):
    jy, jm, jd = jalali.today()
    prev_y, prev_m = jalali.add_months(jy, jm, -1)
    products = [
        ("کلگی 25 وات شرکت اکس", "شرکت اکس", "کلگی", 12, 45000),
        ("کلگی 25 وات شرکت وای", "شرکت وای", "کلگی", 6, 52000),
        ("کلگی 45 وات شرکت اکس", "شرکت اکس", "کلگی", 3, 61000),
        ("باتری آیفون 11 اورجینال", "اپل", "باتری", 8, 320000),
        ("باتری آیفون 12", "اپل", "باتری", 5, 410000),
        ("شارژر 20 وات تایپ سی", "انکر", "شارژر", 15, 180000),
        ("هندزفری بلوتوث ایرباد", "سامسونگ", "هندزفری", 4, 950000),
        ("گلس محافظ صفحه", "متفرقه", "گلس", 40, 25000),
        ("iPhone 13 گوشی دست دوم", "اپل", "گوشی", 3, 18500000),
        ("کابل USB نوع C اورجینال", "انکر", "کابل", 20, 90000),
    ]
    # دو مشتری با نام‌های شبیه هم تا انتخاب‌گر مشتری در عکس دیده شود
    store.save_party("محمد حسینی", kind="customer", phone="09121112233",
                     opening_balance=350000)
    store.save_party("مریم حسینی‌نژاد", kind="customer", phone="09127778899")
    store.save_party("Ali Rezaei", kind="customer", phone="09121234567")
    store.add_purchase([{"name": name, "brand": brand, "category": cat, "qty": qty,
                         "unit_price": price}
                        for name, brand, cat, qty, price in products],
                       prev_y, prev_m, 12, party="پخش موبایل تهران")
    # فروش‌های ماه گذشته
    for name, qty, price in [("کلگی 25 وات شرکت اکس", 6, 62000),
                             ("گلس محافظ صفحه", 18, 45000),
                             ("باتری آیفون 11 اورجینال", 3, 420000)]:
        pid = int(store.find_product(name)["id"])
        store.add_sale([{"product_id": pid, "qty": qty, "unit_price": price}],
                       prev_y, prev_m, 20, party="آقای رضایی")
    # خرید و فروش ماه جاری
    store.add_purchase([{"name": "کلگی 25 وات شرکت ماکان", "brand": "شرکت ماکان",
                         "category": "کلگی", "qty": 10, "unit_price": 47000},
                        {"name": "شارژر 20 وات تایپ سی", "brand": "انکر",
                         "category": "شارژر", "qty": 10, "unit_price": 175000}],
                       jy, jm, max(jd - 1, 1), party="پخش البرز")
    for name, qty, price in [("کلگی 25 وات شرکت ماکان", 4, 65000),
                             ("شارژر 20 وات تایپ سی", 5, 240000),
                             ("باتری آیفون 12", 1, 520000)]:
        pid = int(store.find_product(name)["id"])
        store.add_sale([{"product_id": pid, "qty": qty, "unit_price": price}],
                       jy, jm, jd, party="مشتری حضوری")
    # هزینه‌ها و خدمات ماه جاری (برای صفحهٔ «خدمات و هزینه‌ها»)
    store.add_cash_entry("expense", "اجاره مغازه (ماه جاری)", 4500000, jy, jm, 1,
                         category="اجاره", party="مالک ساختمان")
    store.add_cash_entry("expense", "قبض برق و آب", 380000, jy, jm, 5,
                         category="آب و برق و گاز")
    # دو خدمت با دریافتی جزئی: باقی‌مانده به حساب طرف حساب می‌رود
    store.add_cash_entry("service", "تعمیر نمایشگر آیفون 12", 650000, jy, jm, max(jd - 2, 1),
                         category="تعمیرات و تعویض قطعه", party="آقای کریمی",
                         received=400000)
    store.add_cash_entry("service", "فلش و نصب نرم‌افزار", 250000, jy, jm, max(jd - 3, 1),
                         category="فلش و نرم‌افزار", party="مشتری حضوری",
                         received=250000)
    store.add_cash_entry("service", "تعویض گلس", 300000, jy, jm, max(jd - 4, 1),
                         category="تعمیرات و تعویض قطعه", party="خانم موسوی",
                         received=150000)
    # یک «پرداخت به مشتری» تا در دفتر صندوق و گردش حساب دیده شود
    store.add_payment("out", 100000, jy, jm, max(jd - 1, 1), party="آقای کریمی",
                      source="pay", method="cash", note="برگشت پول اضافهٔ تعمیر")
    store.add_cash_entry("expense", "اینترنت و تلفن مغازه", 220000, prev_y, prev_m, 10,
                         category="تلفن و اینترنت")
    # یک برگشت از فروش و دو چک تا صفحه‌های تازه هم در عکس‌ها پر باشند
    pid = int(store.find_product("گلس محافظ صفحه")["id"])
    store.add_return("sell_return", [{"product_id": pid, "qty": 1, "unit_price": 45000}],
                     jy, jm, max(jd - 2, 1), party="آقای رضایی", note="گلس مرجوعی")
    last_day = jalali.month_length(jy, jm)
    store.add_cheque("in", 2000000, jy, jm, min(jd + 4, last_day),
                     party="آقای کریمی", bank="ملت", serial="884512")
    store.add_cheque("out", 850000, jy, jm, max(jd - 2, 1),
                     party="پخش البرز", bank="صادرات", serial="112398")


def main() -> int:
    app = AmirApp(start_hidden=False)
    seed(app.store)
    # خرید دوم با قیمت بالاتر تا هشدار «قیمت خرید عوض شده» در صفحهٔ فروش دیده شود
    jy, jm, jd = jalali.today()
    klg = app.store.find_product("کلگی 25 وات شرکت وای")
    app.store.add_purchase([{"product_id": int(klg["id"]), "qty": 6,
                             "unit_price": 58000}], jy, jm, max(jd - 1, 1),
                           party="پخش شیراز")
    # و یک رمز نمونه تا کارت «رمز ورود» در عکس تنظیمات پر باشد
    app.store.set_pin("1234")
    app.refresh_all()
    screen_w = app.root.winfo_screenwidth()
    screen_h = app.root.winfo_screenheight()
    width = min(1340, screen_w - 40)
    height = min(860, screen_h - 90)
    app.root.geometry(f"{width}x{height}+40+20")
    app.root.update()
    time.sleep(1.0)

    shots = [("dashboard", "shot-1-dashboard.png"),
             ("purchase", "shot-2-purchase.png"),
             ("sale", "shot-3-sale.png"),
             ("inventory", "shot-4-inventory.png"),
             ("reports", "shot-5-reports.png"),
             ("cash", "shot-6-cash.png"),
             ("settings", "shot-7-settings.png"),
             ("history", "shot-8-history.png"),
             ("till", "shot-9-till.png"),
             ("parties", "shot-10-parties.png"),
             ("returns", "shot-13-returns.png"),
             ("cheques", "shot-14-cheques.png")]

    # پیش‌پُر کردن صفحهٔ خرید برای عکس جذاب‌تر (با ستون‌های موجودی)
    purchase = app.tabs["purchase"]
    picker = purchase.picker
    picker.entry.insert(0, "کلگی 25 وات شرکت وای")
    picker._run_search()
    purchase.qty.set_value(5)
    purchase.add_line()
    picker.entry.insert(0, "گلس محافظ صفحه")
    picker._run_search()
    purchase.qty.set_value(20)
    purchase.price.set_value(28000)
    purchase.add_line()
    purchase._render_lines()

    # صفحهٔ فروش: کالایی که قیمتش عوض شده انتخاب شود تا هشدار دیده شود
    sale = app.tabs["sale"]
    sale.party_picker.entry.insert(0, "حسینی")
    sale.party_picker._run_search()
    if sale.party_picker.matches:
        sale.party_picker._accept(str(sale.party_picker.matches[0]["party"]["norm"]))
    sale.discount_entry.set_value(300000)
    sale.shipping_entry.set_value(150000)
    sale.preset_product(app.store.product(int(app.store.find_product(
        "iPhone 13 گوشی دست دوم")["id"])))
    sale.qty.set_value(1)
    sale.price.set_value(21000000)
    sale.add_line()
    sale.picker.entry.insert(0, "باتری آیفون 11")
    sale.picker._run_search()

    # صندوق: یک مشتری انتخاب‌شده تا ماندهٔ حسابش در عکس دیده شود
    till = app.tabs["till"]
    till.party_picker.entry.insert(0, "کریمی")
    till.party_picker._run_search()
    if till.party_picker.matches:
        till.party_picker._accept(str(till.party_picker.matches[0]["party"]["norm"]))
        till._customer_changed(till.party_picker.selected)

    results = []
    for key, filename in shots:
        app.select_tab(key)
        app.root.update()
        time.sleep(0.5)
        if key != "purchase":
            tab = app.tabs[key]
            picker_popup = getattr(tab, "picker", None)
            if picker_popup:
                picker_popup._hide()
            party_popup = getattr(tab, "party_picker", None)
            if party_popup:
                party_popup._hide()
        app.root.lift()
        app.root.attributes("-topmost", True)
        app.root.update()
        time.sleep(0.35)
        x = app.root.winfo_rootx()
        y = app.root.winfo_rooty()
        w = app.root.winfo_width()
        h = app.root.winfo_height()
        image = ImageGrab.grab(bbox=(x, y, x + w, y + h))
        path = OUT / filename
        image.save(path)
        app.root.attributes("-topmost", False)
        results.append((filename, image.size, len(set(image.convert("RGB").getdata()))))

    print("عکس‌ها ذخیره شد:")
    for filename, size, colors in results:
        print(f"  {filename}: {size[0]}x{size[1]} — {colors} رنگ یکتا")

    app.on_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
