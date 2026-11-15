"""عکس‌برداری از صفحه‌های برنامه با دادهٔ نمونه (ابزار توسعه، داخل بستهٔ نهایی نمی‌رود).

اجرا:  python tools\\screenshot_demo.py
       python tools\\screenshot_demo.py --only inventory sale
خروجی: docs/shot-*.png

صفحه‌ها با Qt در حالت offscreen رندر و مستقیم از پنجره گرفته می‌شوند؛ پس نیازی
به نمایشگر یا تنظیم اندازهٔ دستی نیست. دو عکس چاپی (فاکتور و صورت‌حساب) از همان
HTML واقعی چاپ ساخته می‌شوند و برای آن‌ها به Edge یا Chrome نیاز است.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

# خروجی UTF-8 تا چاپ متن فارسی روی کنسول‌های غیرفارسی خطا ندهد
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DATA_DIR = Path(tempfile.mkdtemp(prefix="amirhesab-shot-"))
os.environ["AMIRHESAB_DATA_DIR"] = str(DATA_DIR)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QFont, QFontDatabase  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from amirhesab.core import jalali, printing  # noqa: E402
from amirhesab.qt.app import QtApp  # noqa: E402
from amirhesab.qt.login import ensure_qt_app  # noqa: E402

OUT = ROOT / "docs"
OUT.mkdir(exist_ok=True)
WINDOW = (1560, 900)


def load_fonts() -> None:
    """فونت همراه برنامه را در همین اجرا فعال می‌کند.

    در حالت offscreen سیستم‌فونت‌ها شمرده نمی‌شوند؛ پس فونت Vazirmatn را
    مستقیم از assets اضافه می‌کنیم تا متن‌ها به‌جای مربع، فارسی درست بیایند.
    """
    families = []
    candidates = sorted((ROOT / "assets" / "fonts").glob("*.ttf"))
    # ایموجی‌های دکمه‌ها (🧮 🌙 📦 …) فونت خودشان را دارند؛ بدون آن مربع خالی می‌شوند
    emoji_font = Path("C:/Windows/Fonts/seguiemj.ttf")
    if emoji_font.exists():
        candidates.append(emoji_font)
    for path in candidates:
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id >= 0:
            families.extend(QFontDatabase.applicationFontFamilies(font_id))
    if "Vazirmatn" in families:
        QApplication.setFont(QFont("Vazirmatn", 10))


def seed(store):
    """دادهٔ نمونهٔ یک مغازهٔ لوازم موبایل؛ مبالغ و تاریخ‌ها همه واقعی‌اند."""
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
    store.save_party("محمد حسینی", kind="customer", phone="09121112233",
                     opening_balance=350000)
    store.save_party("مریم حسینی‌نژاد", kind="customer", phone="09127778899")
    store.save_party("Ali Rezaei", kind="customer", phone="09121234567")
    store.save_party("پخش موبایل تهران", kind="supplier", phone="02155667788")
    store.save_party("پخش البرز", kind="supplier", phone="02144332211")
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
    # هزینه‌ها و خدمات ماه جاری
    store.add_cash_entry("expense", "اجاره مغازه (ماه جاری)", 4500000, jy, jm, 1,
                         category="اجاره", party="مالک ساختمان")
    store.add_cash_entry("expense", "قبض برق و آب", 380000, jy, jm, 5,
                         category="آب و برق و گاز")
    store.add_cash_entry("service", "تعمیر نمایشگر آیفون 12", 650000, jy, jm,
                         max(jd - 2, 1), category="تعمیرات و تعویض قطعه",
                         party="آقای کریمی", received=400000)
    store.add_cash_entry("service", "فلش و نصب نرم‌افزار", 250000, jy, jm,
                         max(jd - 3, 1), category="فلش و نرم‌افزار",
                         party="مشتری حضوری", received=250000)
    store.add_cash_entry("service", "تعویض گلس", 300000, jy, jm, max(jd - 4, 1),
                         category="تعمیرات و تعویض قطعه", party="خانم موسوی",
                         received=150000)
    store.add_payment("out", 100000, jy, jm, max(jd - 1, 1), party="آقای کریمی",
                      source="pay", method="cash", note="برگشت پول اضافهٔ تعمیر")
    store.add_cash_entry("expense", "اینترنت و تلفن مغازه", 220000,
                         prev_y, prev_m, 10, category="تلفن و اینترنت")
    # برگشت، چک و حد سفارش تا صفحه‌های دیگر هم پر باشند
    pid = int(store.find_product("گلس محافظ صفحه")["id"])
    store.add_return("sell_return", [{"product_id": pid, "qty": 1, "unit_price": 45000}],
                     jy, jm, max(jd - 2, 1), party="آقای رضایی", note="گلس مرجوعی")
    last_day = jalali.month_length(jy, jm)
    store.add_cheque("in", 2000000, jy, jm, min(jd + 4, last_day),
                     party="آقای کریمی", bank="ملت", serial="884512")
    store.add_cheque("out", 850000, jy, jm, max(jd - 2, 1),
                     party="پخش البرز", bank="صادرات", serial="112398")
    for name, level in (("گلس محافظ صفحه", 20), ("باتری آیفون 12", 6),
                        ("کلگی 45 وات شرکت اکس", 5)):
        product = store.find_product(name)
        if product:
            store.set_reorder_level(int(product["id"]), level)


def prefill(app) -> None:
    """صفحه‌های فاکتور و صندوق را مثل یک لحظهٔ واقعی کار پر می‌کند."""
    app.select_tab("purchase")
    purchase = app.tabs["purchase"]
    purchase.date_entry.set(*jalali.today())
    purchase.party_entry.set_name("پخش موبایل تهران")
    for name, qty, price in (("کلگی 25 وات شرکت وای", 5, 58000),
                             ("گلس محافظ صفحه", 20, 28000)):
        purchase.product_entry.set_name(name)
        purchase.qty.set_value(qty)
        purchase.price.set_value(price)
        purchase.add_line()
    app.refresh_all()

    app.select_tab("sale")
    sale = app.tabs["sale"]
    sale.date_entry.set(*jalali.today())
    sale.party_entry.set_name("محمد حسینی")
    for name, qty, price in (("iPhone 13 گوشی دست دوم", 1, 21000000),
                             ("شارژر 20 وات تایپ سی", 2, 260000)):
        sale.product_entry.set_name(name)
        sale.qty.set_value(qty)
        sale.price.set_value(price)
        sale.add_line()
    sale.discount.set_value(300000)
    sale.shipping.set_value(150000)
    sale.paid.set_value(15000000)
    sale._render_lines()
    app.refresh_all()

    app.select_tab("till")
    till = app.tabs["till"]
    till.search_entry.setText("کریمی")
    app.refresh_all()


def render_page(app, key: str, path: Path) -> None:
    app.select_tab(key)
    page = app.tabs[key]
    try:
        page.refresh()
    except Exception:
        pass
    scroll = app.tabs.container(key)
    QApplication.processEvents()
    if scroll is not None:
        scroll.verticalScrollBar().setValue(0)
        scroll.horizontalScrollBar().setValue(0)
    tree = getattr(page, "tree", None)
    if tree is not None and hasattr(tree, "scrollToTop"):
        tree.scrollToTop()
        tree.clearSelection()
    QApplication.processEvents()
    pixmap = app.root.grab()
    pixmap.save(str(path))
    print(f"  {path.name}: {pixmap.width()}x{pixmap.height()}")


def html_shot(html: str, path: Path, size=(1100, 900)) -> bool:
    """HTML چاپی را با Edge/Chrome در حالت headless به تصویر تبدیل می‌کند."""
    browser = printing._browser_executable()
    if not browser:
        print(f"  {path.name}: رد شد (Edge/Chrome پیدا نشد)")
        return False
    html_path = DATA_DIR / f"{path.stem}.html"
    html_path.write_text(html, encoding="utf-8")
    shot_path = DATA_DIR / f"{path.stem}.png"
    result = subprocess.run(
        [browser, "--headless=new", "--disable-gpu", "--no-first-run",
         "--hide-scrollbars", f"--window-size={size[0]},{size[1]}",
         f"--screenshot={shot_path}", html_path.resolve().as_uri()],
        capture_output=True, text=True, timeout=120, check=False)
    if not shot_path.exists() or shot_path.stat().st_size == 0:
        detail = (result.stderr or result.stdout or "").strip()[-300:]
        print(f"  {path.name}: ساخته نشد — {detail}")
        return False
    path.write_bytes(shot_path.read_bytes())
    print(f"  {path.name}: {size[0]}x{size[1]}")
    return True


PAGES = [
    ("dashboard", "shot-1-dashboard.png"),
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
    ("cheques", "shot-14-cheques.png"),
    ("warehouses", "shot-15-warehouses.png"),
]


def main() -> int:
    wanted = sys.argv[2:] if len(sys.argv) > 2 and sys.argv[1] == "--only" else None
    ensure_qt_app()
    load_fonts()
    app = QtApp(db_path=DATA_DIR / "shots.db", start_hidden=True,
                user={"username": "admin", "name": "مدیر اصلی", "role": "owner"})
    seed(app.store)
    app.root.resize(*WINDOW)
    app.root.show()
    QApplication.processEvents()
    prefill(app)

    print("عکس صفحه‌ها:")
    for key, filename in PAGES:
        if wanted and key not in wanted:
            continue
        render_page(app, key, OUT / filename)

    print("عکس‌های چاپی:")
    if not wanted or "invoice-print" in wanted:
        try:
            invoice = (app.store.list_invoices(kind="sell", limit=1) or [{}])[0]
            if invoice.get("id"):
                html = printing.invoice_html(
                    invoice, app.store.invoice_lines(int(invoice["id"])),
                    app.store, app.fmt, paper="A4", auto_print=False)
                html_shot(html, OUT / "shot-12-invoice-print.png")
                html_shot(html, OUT / "shot-invoice-print.png", size=(794, 1123))
        except Exception as exc:  # noqa: BLE001 - عکس شکلی نباید کل ابزار را بخواباند
            print("  فاکتور چاپی ساخته نشد:", exc)
    if not wanted or "statement" in wanted:
        try:
            statement = app.store.party_ledger("آقای رضایی") or {}
            if statement.get("rows"):
                html_shot(printing.statement_html(statement, app.store, app.fmt),
                          OUT / "shot-11-statement.png")
        except Exception as exc:  # noqa: BLE001
            print("  صورت‌حساب چاپی ساخته نشد:", exc)

    app.root.close()
    print("تمام.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
