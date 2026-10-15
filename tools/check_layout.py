"""بررسی موقت: آیا دکمه‌های پایین هر صفحه داخل پنجرهٔ دیده‌شده هستند؟ (ابزار توسعه)"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["AMIRHESAB_DATA_DIR"] = str(Path(tempfile.mkdtemp(prefix="amirhesab-layout-")))

from amirhesab.core import jalali  # noqa: E402
from amirhesab.ui.app import AmirApp  # noqa: E402


def all_widgets(widget):
    yield widget
    for child in widget.winfo_children():
        yield from all_widgets(child)


def main() -> int:
    app = AmirApp(start_hidden=False)
    store = app.store
    jy, jm, jd = jalali.today()
    store.add_purchase([{"name": "کالای نمونه آزمون چیدمان", "qty": 5,
                         "unit_price": 10000}], jy, jm, jd, party="آزمون")
    store.add_sale([{"product_id": int(store.find_product(
        "کالای نمونه آزمون چیدمان")["id"]), "qty": 1, "unit_price": 15000}], jy, jm, jd)
    app.refresh_all()
    app.root.update()
    time.sleep(0.8)

    print(f"پنجره: {app.root.winfo_width()}x{app.root.winfo_height()} "
          f"در ({app.root.winfo_rootx()},{app.root.winfo_rooty()})")
    print(f"صفحهٔ نمایش: {app.root.winfo_screenwidth()}x{app.root.winfo_screenheight()}")

    problems = 0
    for key in app.tabs:
        app.select_tab(key)
        app.root.update()
        time.sleep(0.35)
        window_bottom = app.root.winfo_rooty() + app.root.winfo_height()
        window_right = app.root.winfo_rootx() + app.root.winfo_width()
        tab = app.tabs[key]
        buttons = [w for w in all_widgets(tab) if w.winfo_class() == "TButton"
                   and w.winfo_height() > 1]
        if not buttons:
            print(f"  {key}: دکمه‌ای نیست")
            continue
        lowest = max(buttons, key=lambda w: w.winfo_rooty() + w.winfo_height())
        bottom = lowest.winfo_rooty() + lowest.winfo_height()
        right = lowest.winfo_rootx() + lowest.winfo_width()
        text = lowest.cget("text")
        inside = bottom <= window_bottom + 2 and right <= window_right + 2
        if not inside:
            problems += 1
        print(f"  {key}: پایین‌ترین دکمه «{text}» → پایین {bottom} از {window_bottom}، "
              f"راست {right} از {window_right} → "
              f"{'دیده می‌شود ✅' if inside else 'بیرون پنجره ❌'}")

    app.on_close()
    print("نتیجه:", "همهٔ دکمه‌ها داخل پنجره هستند." if not problems else
          f"{problems} صفحه دکمهٔ بیرون پنجره دارد.")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
