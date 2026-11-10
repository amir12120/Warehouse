"""ابزار توسعه: بررسی اینکه کادرهای مهم هیچ صفحه‌ای بیرون از قاب پنجره نیفتند.

اجرا:  .venv\\Scripts\\python.exe tools\\check_layout.py [عرض پنجره]
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["AMIRHESAB_DATA_DIR"] = str(ROOT / "build" / "layout-check")

from amirhesab.ui.app import AmirApp  # noqa: E402

WIDTH = int(sys.argv[1]) if len(sys.argv) > 1 else 1100

# کادرهایی که کاربر با آن‌ها کار می‌کند و نباید از قاب پنجره بیرون بزنند
WATCH = {
    "sale": ("paid_entry", "discount_entry", "shipping_entry", "remaining_label",
             "qty", "price", "party_picker"),
    "purchase": ("paid_entry", "party_entry", "number_label", "mode_label",
                 "warehouse_combo", "qty", "price"),
    "cash": ("amount", "received", "received_hint"),
    "till": ("search_entry", "party_picker", "customer_hint"),
    "parties": ("search_entry",),
}


def main() -> int:
    app = AmirApp(start_hidden=False)
    app.root.geometry(f"{WIDTH}x800+0+0")
    app.root.update()
    time.sleep(0.6)

    left = int(app.root.winfo_rootx())
    problems = []
    for key, names in WATCH.items():
        app.select_tab(key)
        app.root.update()
        time.sleep(0.35)
        tab = app.tabs[key]
        for name in names:
            widget = getattr(tab, name, None)
            if widget is None or not hasattr(widget, "winfo_ismapped"):
                continue
            if not widget.winfo_ismapped():
                problems.append(f"{key}.{name}: دیده نمی‌شود")
                continue
            x = int(widget.winfo_rootx()) - left
            right = x + int(widget.winfo_width())
            if x < 0 or right > app.root.winfo_width() + 1:
                problems.append(f"{key}.{name}: x={x} تا {right} "
                                f"(عرض پنجره {app.root.winfo_width()})")

    if problems:
        print("مشکل چیدمان:")
        for line in problems:
            print("  ⚠️", line)
    else:
        print(f"همهٔ کادرهای مهم در عرض {WIDTH} داخل قاب هستند.")
    app.on_close()
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
