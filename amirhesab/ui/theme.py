"""ظاهر برنامه: رنگ‌ها، فونت فارسی و استایل‌های ttk + قالب‌بندی اعداد.

سه چیز اینجا مدیریت می‌شود:

* **پالت رنگ** — ``COLORS`` همیشه همان دیکشنری است و فقط محتوایش عوض می‌شود؛
  چون همهٔ صفحه‌ها ``COLORS`` را با همین ارجاع گرفته‌اند، تغییر حالت روشن/تیره
  بدون ساختن دوبارهٔ صفحه‌ها اعمال می‌گردد.
* **اندازهٔ فونت** — ``SCALE`` یک ضریب است و ``fonts()`` از آن ساخته می‌شود؛
  بزرگ‌نمایی متن، هم استایل‌های ttk و هم ویجت‌های tk قدیمی را به‌روز می‌کند.
* **استایل‌های سه‌بعدی** — کارت‌ها سایه و لبهٔ نئونی دارند و دکمه‌ها لبهٔ
  روشن/تیره؛ همه با همان اندازه‌های قبلی تا چیدمان جابه‌جا نشود.
"""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from typing import Any

from ..core import fontcheck, jalali
from ..core.ptext import fa_digits, format_num, parse_int
from . import rtl

# ------------------------------------------------------------------ پالت‌ها

# کلیدهای مشترک هر دو پالت (همهٔ صفحه‌ها فقط از این‌ها استفاده می‌کنند):
#   bg, card, card_alt, text, muted, line, primary, primary_dark, primary_soft,
#   ok, warn, bad, bad_soft, warn_soft, sel, sidebar
# کلیدهای تازه برای عمق و درخشش:
#   shadow, edge, glow, input_bg, tree_bg, tree_head, tree_head_hover,
#   status_bg, header_2, neon, neon_2, on_primary, chip, scroll, disabled

PALETTES = {
    "light": {
        # زمینهٔ روشن با ته‌رنگ بنفش ملایم: کارت‌های سفید روی آن واضح دیده
        # می‌شوند، در حالی که چشم را خسته نمی‌کند.
        "bg": "#f2eefb",
        "card": "#ffffff",
        "card_alt": "#f8f5fe",
        "text": "#101a26",
        "muted": "#5a6f85",
        "line": "#ddd5ef",
        "primary": "#2563eb",
        "primary_dark": "#1c4fd0",
        "primary_soft": "#e7efff",
        # رنگ‌های وضعیت با کنتراست ≥ ۴٫۵ روی پس‌زمینهٔ روشن انتخاب شده‌اند
        # (تست tests/test_theme_palette.py همین را تضمین می‌کند).
        "ok": "#087a52",
        "warn": "#9c4a06",
        "bad": "#c2261a",
        "bad_soft": "#fdecea",
        "warn_soft": "#fff5e6",
        "sel": "#ded2fb",
        "sidebar": "#0b1726",
        "shadow": "#cec4e6",
        "edge": "#e9e2f7",
        "glow": "#7db2ff",
        "input_bg": "#ffffff",
        "tree_bg": "#ffffff",
        "tree_head": "#efe9fb",
        "tree_head_hover": "#e3daf6",
        "status_bg": "#ece5fa",
        "header_1": "#0b1726",
        "header_2": "#16324f",
        "neon": "#2563eb",
        "neon_2": "#0ea5b7",
        "on_primary": "#ffffff",
        # سرصفحه در هر دو حالت تیره است، پس متن روی آن همیشه روشن می‌شود
        # (قبلاً در حالت روشن متن تیره روی سرصفحهٔ تیره می‌افتاد و خوانده
        # نمی‌شد).
        "on_header": "#eaf1fb",
        # رنگ متن لینکی/شبح روی کارت؛ در حالت تیره روشن‌تر از primary است.
        "link": "#1c4fd0",
        "chip": "#f3eeff",
        # نوار اسکرول عمداً تیره است تا روی زمینهٔ روشن و روی کارت سفید
        # یکدست دیده شود؛ قبلاً (#d3c9e8) تقریباً هم‌رنگ زمینه بود و گم می‌شد.
        "scroll": "#7d6ba8",
        "scroll_hover": "#5f4d8c",
        "scroll_active": "#4a3a72",
        "scroll_trough": "#e4dcf5",
        "scroll_arrow": "#f6f2ff",
        "disabled": "#c0b6d2",
        "hover": "#ebe4f9",
        "pressed": "#ded5f0",
        "button": "#f6f2fd",
        "button_dark": "#cec4e0",
    },
    "dark": {
        # پس‌زمینهٔ صفحه عمداً از کارت تیره‌تر است تا مرز کارت‌ها در حالت تیره
        # هم دیده شود (وگرنه همه‌چیز یک تختهٔ سیاه به هم چسبیده می‌شد).
        "bg": "#0a1118",
        "card": "#1a2431",
        "card_alt": "#202c3b",
        "text": "#e7eef7",
        "muted": "#9db0c6",
        "line": "#26313f",
        "primary": "#3b82f6",
        "primary_dark": "#2563eb",
        "primary_soft": "#17273d",
        "ok": "#34d399",
        "warn": "#fbbf24",
        "bad": "#f87171",
        "bad_soft": "#3a1d20",
        "warn_soft": "#3a2c14",
        "sel": "#1e3a5f",
        "sidebar": "#0a121c",
        "shadow": "#05090d",
        "edge": "#33445a",
        "glow": "#60a5fa",
        "input_bg": "#111a24",
        "tree_bg": "#121b26",
        "tree_head": "#1b2634",
        "tree_head_hover": "#22304a",
        "status_bg": "#101a26",
        "header_1": "#0a121c",
        "header_2": "#0b2b45",
        "neon": "#22d3ee",
        "neon_2": "#a78bfa",
        "on_primary": "#04121f",
        "on_header": "#eaf1fb",
        "link": "#7db2ff",
        "chip": "#1d2b3c",
        # در حالت شب زمینه #0a1118 و کارت #1a2431 است؛ نوار اسکرول باید روشن‌تر
        # از هر دو باشد تا در تاریکی دیده شود (قبلاً #2b3949 روی کارت گم می‌شد).
        "scroll": "#5c7f9e",
        "scroll_hover": "#7ba3c4",
        "scroll_active": "#93bcd9",
        "scroll_trough": "#0d151e",
        # فلش‌ها روی بدنهٔ روشن‌ترِ نوار باید تیره باشند، نه روشن؛ وگرنه در
        # حالت شب روی نوار روشن محو می‌شوند.
        "scroll_arrow": "#0a1118",
        "disabled": "#4a5a6d",
        "hover": "#1d2937",
        "pressed": "#131c27",
        "button": "#1a2432",
        "button_dark": "#0c131c",
    },
}

MODE = "light"

# دیکشنری زندهٔ رنگ‌ها؛ هرگز دوباره ساخته نمی‌شود (فقط به‌روز می‌شود) تا ارجاع‌های
# ``from .theme import COLORS`` در همهٔ صفحه‌ها معتبر بمانند.
COLORS: dict[str, str] = dict(PALETTES["light"])


def mode() -> str:
    """حالت رنگی فعلی: ``light`` یا ``dark``."""
    return MODE


def set_mode(value: str) -> str:
    """تغییر پالت رنگ (بدون ساخت دوبارهٔ صفحه‌ها)."""
    global MODE
    MODE = "dark" if str(value).strip().lower() == "dark" else "light"
    COLORS.clear()
    COLORS.update(PALETTES[MODE])
    return MODE


def toggle_mode() -> str:
    return set_mode("light" if MODE == "dark" else "dark")


def color(key: str, fallback: str = "#000000") -> str:
    """رنگ با کلید، حتی اگر کلید در پالت قدیمی نبود."""
    return COLORS.get(key, fallback)


# ------------------------------------------------------------- اندازهٔ فونت

FONT_CANDIDATES: list[str] = []
FONT_FAMILY = ""
FONT_NOTE = ""
DEFAULT_BASE_SIZE = 9
SCALE = 1.0
# گام‌های آمادهٔ بزرگ‌نمایی متن (درصد)
SCALE_STEPS = (0.85, 1.0, 1.15, 1.3, 1.5, 1.75)
MIN_SCALE, MAX_SCALE = 0.8, 2.0


def _base_size() -> int:
    return max(7, int(round(DEFAULT_BASE_SIZE * SCALE)))


BASE_SIZE = DEFAULT_BASE_SIZE  # برای سازگاری؛ مقدار زندهٔ آن base_size() است


def scale() -> float:
    return SCALE


def set_scale(value: float) -> float:
    """ضریب بزرگ‌نمایی متن را تنظیم می‌کند (بین ۰٫۸ و ۲)."""
    global SCALE, BASE_SIZE
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = 1.0
    SCALE = max(MIN_SCALE, min(MAX_SCALE, value))
    BASE_SIZE = _base_size()
    return SCALE


def step_scale(direction: int) -> float:
    """یک گام بزرگ‌تر/کوچک‌تر (direction=+1 یا -1) با نزدیک‌ترین گام آماده."""
    steps = list(SCALE_STEPS)
    if direction > 0:
        for step in steps:
            if step > SCALE + 1e-6:
                return set_scale(step)
        return set_scale(MAX_SCALE)
    for step in reversed(steps):
        if step < SCALE - 1e-6:
            return set_scale(step)
    return set_scale(MIN_SCALE)


# ------------------------------------------------------------------ قالب اعداد

class Fmt:
    """قالب‌بندی متن‌ها بر اساس تنظیم «اعداد فارسی». """

    def __init__(self, store):
        self.store = store

    @property
    def fa(self) -> bool:
        try:
            return self.store.use_fa_digits()
        except Exception:
            return True

    def num(self, value) -> str:
        return format_num(value, fa=self.fa)

    def qty(self, value) -> str:
        return format_num(value, fa=self.fa)

    def money(self, value) -> str:
        return format_num(value, fa=self.fa)

    def money_t(self, value) -> str:
        return f"{format_num(value, fa=self.fa)} تومان"

    def date(self, jdate: str) -> str:
        return fa_digits(jdate) if self.fa else str(jdate)

    def text(self, value) -> str:
        return fa_digits(value) if self.fa else str(value)

    def today_label(self) -> str:
        jy, jm, jd = jalali.today()
        return jalali.pretty(jy, jm, jd, fa=self.fa)

    def signed_money(self, value) -> str:
        sign = "+" if int(value) > 0 else ("-" if int(value) < 0 else "")
        return f"{sign}{format_num(abs(int(value)), fa=self.fa)}"


# --------------------------------------------------------------- فونت و ثبت

def pick_font(root: tk.Misc) -> str:
    """اولین فونت نصب‌شده‌ای که همهٔ نویسه‌های رابط را رسم می‌کند.

    فقط چک‌کردن نام کافی نیست: فونتی که گلیف ارقام یا نشانه‌ها را ندارد،
    آن‌ها را به فونت دیگری می‌سپارد و رابط دو‌فونتی و ناخوانا می‌شود.
    ``fontcheck`` پوشش cmap را می‌خواند و در نهایت اگر هیچ فونتی تأیید نشد،
    Tahoma (همیشه نصب است) انتخاب می‌شود.
    """
    global FONT_FAMILY, FONT_NOTE
    try:
        families = set(tkfont.families(root))
    except tk.TclError:
        families = set()
    FONT_FAMILY, FONT_NOTE = fontcheck.choose_family(families, FONT_CANDIDATES)
    return FONT_FAMILY


def font_status() -> str:
    """خط وضعیت فونت برای نمایش در صفحهٔ تنظیمات."""
    if not FONT_NOTE:
        return f"فونت برنامه: {FONT_FAMILY}"
    return f"فونت برنامه: {FONT_FAMILY} — {FONT_NOTE}"


def font_warning() -> str:
    """اگر فونت انتخابی تأیید نشده باشد پیام راهنما، وگرنه رشتهٔ خالی."""
    if FONT_NOTE == fontcheck.COMPLETE or not FONT_NOTE:
        return ""
    return (f"فونت «{FONT_FAMILY}» تأیید نشد ({FONT_NOTE}). نصب فونت Vazirmatn "
            "(رایگان) همهٔ اعداد و نشانه‌ها را درست نشان می‌دهد.")


def fonts() -> dict:
    base = _base_size()
    return {
        "base": (FONT_FAMILY, base),
        "small": (FONT_FAMILY, base - 1),
        "bold": (FONT_FAMILY, base, "bold"),
        "title": (FONT_FAMILY, base + 4, "bold"),
        "tab": (FONT_FAMILY, base + 1),
        "mono": (FONT_FAMILY, base),
        "big": (FONT_FAMILY, base + 7, "bold"),
        "huge": (FONT_FAMILY, base + 11, "bold"),
        "money": (FONT_FAMILY, base + 2, "bold"),
        "logo": (FONT_FAMILY, base + 2, "bold"),
    }


def _norm_font(value: Any) -> str:
    """شکل قابل مقایسهٔ یک مشخصات فونت (بدون آکولاد، فاصله و بزرگی حروف)."""
    return (str(value).replace("{", "").replace("}", "")
            .replace(" ", "").lower())


def font_tuple_is(actual: Any, expected: tuple) -> bool:
    """مقایسهٔ سادهٔ مشخصات فونت با یک تاپل (برای به‌روزرسانی ویجت‌های tk)."""
    if not actual:
        return False
    return _norm_font(actual) == _norm_font(" ".join(str(p) for p in expected))


# ------------------------------------------------------------------ استایل‌ها

_STYLE: ttk.Style | None = None


def style() -> ttk.Style | None:
    return _STYLE


def apply(root: tk.Tk) -> ttk.Style:
    """ساخت/به‌روزرسانی همهٔ استایل‌ها از پالت و مقیاس فونت فعلی.

    اجرای چندباره‌اش بی‌خطر است: همان استایل‌ها با رنگ و فونت تازه بازنویسی
    می‌شوند و ویجت‌های موجود (که به نام استایل ارجاع دارند) خودشان به‌روز می‌شوند.
    """
    global _STYLE
    # جهت پاراگراف راست‌به‌چپ برای همهٔ متن‌های نمایشی (یک بار برای همیشه).
    rtl.install()
    # فونت همراه برنامه (Vazirmatn) اول فعال می‌شود تا روی هر ویندوزی — حتی بدون
    # هیچ فونت فارسی نصب‌شده — رابط یکدست و خوانا باشد.
    fontcheck.register_bundled()
    pick_font(root)
    f = fonts()
    root.configure(bg=COLORS["bg"])
    root.option_add("*Font", f["base"])
    root.option_add("*TCombobox*Listbox.font", f["base"])
    root.option_add("*TCombobox*Listbox.justify", "right")
    root.option_add("*TCombobox*Listbox.selectBackground", COLORS["sel"])
    root.option_add("*TCombobox*Listbox.background", COLORS["input_bg"])
    root.option_add("*TCombobox*Listbox.foreground", COLORS["text"])
    root.option_add("*Menu.background", COLORS["card"])
    root.option_add("*Menu.foreground", COLORS["text"])
    root.option_add("*Menu.activeBackground", COLORS["primary_soft"])
    root.option_add("*Menu.activeForeground", COLORS["primary"])

    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    _STYLE = st

    st.configure(".", background=COLORS["bg"], foreground=COLORS["text"],
                 font=f["base"], bordercolor=COLORS["line"],
                 focuscolor=COLORS["glow"])
    st.configure("TFrame", background=COLORS["bg"])
    st.configure("Card.TFrame", background=COLORS["card"], relief="flat")
    st.configure("CardAlt.TFrame", background=COLORS["card_alt"])
    st.configure("Sep.TFrame", background=COLORS["line"])

    st.configure("TLabel", background=COLORS["bg"], foreground=COLORS["text"],
                 font=f["base"])
    st.configure("Card.TLabel", background=COLORS["card"], foreground=COLORS["text"])
    st.configure("Title.TLabel", background=COLORS["bg"], font=f["title"],
                 foreground=COLORS["text"])
    st.configure("CardTitle.TLabel", background=COLORS["card"], font=f["bold"],
                 foreground=COLORS["text"])
    st.configure("Muted.TLabel", background=COLORS["bg"], foreground=COLORS["muted"],
                 font=f["small"])
    st.configure("CardMuted.TLabel", background=COLORS["card"],
                 foreground=COLORS["muted"], font=f["small"])
    st.configure("Field.TLabel", background=COLORS["card"], font=f["small"],
                 foreground=COLORS["muted"])
    st.configure("Money.TLabel", background=COLORS["card"], font=f["money"],
                 foreground=COLORS["ok"])
    st.configure("MoneyBig.TLabel", background=COLORS["card"], font=f["big"],
                 foreground=COLORS["ok"])
    st.configure("Bad.TLabel", background=COLORS["card"], foreground=COLORS["bad"],
                 font=f["small"])
    st.configure("Warn.TLabel", background=COLORS["card"], foreground=COLORS["warn"],
                 font=f["small"])
    st.configure("Stat.TLabel", background=COLORS["card"], font=f["huge"],
                 foreground=COLORS["text"])
    st.configure("StatTitle.TLabel", background=COLORS["card"], font=f["base"],
                 foreground=COLORS["muted"])
    st.configure("Neon.TLabel", background=COLORS["card"], foreground=COLORS["neon"],
                 font=f["bold"])

    # دکمه‌ها: لبهٔ روشن/تیره و سایهٔ داخلی → ظاهر برجستهٔ سه‌بعدی
    st.configure("TButton", padding=(13, 7), font=f["base"],
                 background=COLORS["button"], foreground=COLORS["text"],
                 borderwidth=1, relief="raised", lightcolor=COLORS["card"],
                 darkcolor=COLORS["button_dark"], bordercolor=COLORS["line"],
                 focusthickness=0)
    st.map("TButton",
           background=[("pressed", COLORS["pressed"]), ("active", COLORS["hover"])],
           relief=[("pressed", "sunken"), ("active", "raised")],
           foreground=[("disabled", COLORS["disabled"])])
    st.configure("Primary.TButton", background=COLORS["primary"],
                 foreground=COLORS["on_primary"], font=f["bold"], padding=(15, 8),
                 borderwidth=1, relief="raised", lightcolor=COLORS["glow"],
                 darkcolor=COLORS["primary_dark"],
                 bordercolor=COLORS["primary_dark"])
    st.map("Primary.TButton",
           background=[("pressed", COLORS["primary_dark"]),
                       ("active", COLORS["glow"]),
                       ("disabled", COLORS["disabled"])],
           relief=[("pressed", "sunken"), ("active", "raised")],
           foreground=[("disabled", COLORS["muted"])])
    st.configure("Danger.TButton", background=COLORS["bad"],
                 foreground=COLORS["on_primary"] if MODE == "dark" else "white",
                 font=f["bold"], padding=(15, 8), borderwidth=1, relief="raised",
                 lightcolor=COLORS["bad"], darkcolor=COLORS["bad"],
                 bordercolor=COLORS["bad"])
    st.map("Danger.TButton",
           background=[("pressed", COLORS["bad"]), ("active", COLORS["bad"])],
           relief=[("pressed", "sunken"), ("active", "raised")])
    st.configure("Ghost.TButton", background=COLORS["card"],
                 foreground=COLORS["link"], borderwidth=1, relief="flat",
                 lightcolor=COLORS["card"], darkcolor=COLORS["line"],
                 bordercolor=COLORS["line"])
    st.map("Ghost.TButton", background=[("active", COLORS["primary_soft"])],
           foreground=[("active", COLORS["link"])])

    # دکمهٔ آیکونی نوار بالا (ماشین‌حساب، تغییر تم): کوچک، هم‌اندازهٔ نشان‌ها
    st.configure("Icon.TButton", padding=(8, 3), font=f["tab"],
                 background=COLORS["header_2"], foreground=COLORS["on_header"],
                 borderwidth=1, relief="raised", lightcolor=COLORS["edge"],
                 darkcolor=COLORS["sidebar"], bordercolor=COLORS["line"])
    st.map("Icon.TButton",
           background=[("pressed", COLORS["primary_dark"]),
                       ("active", COLORS["primary"])],
           foreground=[("active", COLORS["on_primary"]),
                       ("pressed", COLORS["on_primary"])],
           relief=[("pressed", "sunken"), ("active", "raised")])

    st.configure("TEntry", fieldbackground=COLORS["input_bg"],
                 foreground=COLORS["text"], insertcolor=COLORS["text"],
                 padding=6, borderwidth=1, relief="solid", insertwidth=2,
                 bordercolor=COLORS["line"], lightcolor=COLORS["card"],
                 darkcolor=COLORS["line"])
    st.map("TEntry",
           bordercolor=[("focus", COLORS["primary"])],
           fieldbackground=[("readonly", COLORS["card_alt"])],
           foreground=[("disabled", COLORS["muted"])])

    st.configure("Bad.TEntry", bordercolor=COLORS["bad"])

    st.configure("TCombobox", fieldbackground=COLORS["input_bg"],
                 foreground=COLORS["text"], padding=4, arrowsize=14,
                 background=COLORS["button"], bordercolor=COLORS["line"],
                 arrowcolor=COLORS["text"])
    st.map("TCombobox",
           fieldbackground=[("readonly", COLORS["input_bg"])],
           bordercolor=[("focus", COLORS["primary"])],
           foreground=[("disabled", COLORS["muted"])])
    st.configure("TSpinbox", fieldbackground=COLORS["input_bg"],
                 foreground=COLORS["text"], padding=4, arrowsize=13,
                 background=COLORS["button"], bordercolor=COLORS["line"])
    st.map("TSpinbox", bordercolor=[("focus", COLORS["primary"])])

    st.configure("TCheckbutton", background=COLORS["card"],
                 foreground=COLORS["text"], font=f["base"],
                 indicatorcolor=COLORS["input_bg"])
    st.map("TCheckbutton",
           background=[("active", COLORS["card"])],
           foreground=[("disabled", COLORS["disabled"])],
           indicatorcolor=[("selected", COLORS["primary"])])
    st.configure("TRadiobutton", background=COLORS["card"],
                 foreground=COLORS["text"], font=f["base"],
                 indicatorcolor=COLORS["input_bg"])
    st.map("TRadiobutton",
           background=[("active", COLORS["card"])],
           indicatorcolor=[("selected", COLORS["primary"])])

    # ارتفاع سطر جدول‌ها با فونت جمع‌وجور تنظیم می‌شود تا سطرهای بیشتری در
    # همان ارتفاع دیده شود (قبلاً حداقل ۲۶ پیکسل بود و فونت کوچک هم همان را
    # می‌گرفت).
    row_height = max(22, int(round(f["base"][1] * 2.6)))
    st.configure("Treeview", background=COLORS["tree_bg"],
                 fieldbackground=COLORS["tree_bg"], foreground=COLORS["text"],
                 rowheight=row_height, font=f["base"], borderwidth=0,
                 bordercolor=COLORS["line"])
    st.map("Treeview", background=[("selected", COLORS["sel"])],
           foreground=[("selected", COLORS["text"])])
    st.configure("Treeview.Heading", background=COLORS["tree_head"],
                 foreground=COLORS["text"], font=f["bold"], padding=(6, 4),
                 relief="raised", lightcolor=COLORS["card"],
                 darkcolor=COLORS["line"], bordercolor=COLORS["line"])
    st.map("Treeview.Heading",
           background=[("active", COLORS["tree_head_hover"])],
           foreground=[("active", COLORS["text"])])

    st.configure("TNotebook", background=COLORS["bg"], borderwidth=0,
                 tabmargins=(6, 6, 6, 0))
    st.configure("TNotebook.Tab", padding=(16, 9), font=f["tab"],
                 background=COLORS["card_alt"], foreground=COLORS["muted"],
                 bordercolor=COLORS["line"], lightcolor=COLORS["card"],
                 darkcolor=COLORS["line"])
    st.map("TNotebook.Tab",
           background=[("selected", COLORS["card"]), ("active", COLORS["hover"])],
           foreground=[("selected", COLORS["primary"])])
    st.configure("TLabelframe", background=COLORS["card"], borderwidth=0)
    st.configure("TLabelframe.Label", background=COLORS["card"], font=f["bold"],
                 foreground=COLORS["text"])
    # نوار اسکرول: تیره و ضخیم‌تر از پیش‌فرض تا در هر دو حالت راحت دیده و
    # گرفته شود. ``lightcolor``/``darkcolor`` لبهٔ برجستهٔ سه‌بعدی می‌سازند و
    # ``arrowcolor`` فلش‌ها را روشن نگه می‌دارد تا روی بدنهٔ تیره گم نشوند.
    st.configure("Vertical.TScrollbar", background=COLORS["scroll"],
                 troughcolor=COLORS["scroll_trough"], borderwidth=0, arrowsize=14,
                 width=15, relief="flat",
                 lightcolor=COLORS["scroll_hover"], darkcolor=COLORS["scroll_active"],
                 arrowcolor=COLORS["scroll_arrow"], gripcount=0)
    st.map("Vertical.TScrollbar",
           background=[("pressed", COLORS["scroll_active"]),
                       ("active", COLORS["scroll_hover"])],
           arrowcolor=[("pressed", COLORS["scroll_arrow"]),
                       ("active", COLORS["scroll_arrow"])])
    st.configure("Horizontal.TScrollbar", background=COLORS["scroll"],
                 troughcolor=COLORS["scroll_trough"], borderwidth=0, arrowsize=14,
                 width=15, relief="flat",
                 lightcolor=COLORS["scroll_hover"], darkcolor=COLORS["scroll_active"],
                 arrowcolor=COLORS["scroll_arrow"], gripcount=0)
    st.map("Horizontal.TScrollbar",
           background=[("pressed", COLORS["scroll_active"]),
                       ("active", COLORS["scroll_hover"])],
           arrowcolor=[("pressed", COLORS["scroll_arrow"]),
                       ("active", COLORS["scroll_arrow"])])
    st.configure("Status.TLabel", background=COLORS["status_bg"],
                 foreground=COLORS["muted"], font=f["small"], padding=(10, 5))
    st.configure("Header.TFrame", background=COLORS["header_1"])
    st.configure("HeaderLabel.TLabel", background=COLORS["header_1"],
                 foreground="#f4f8ff", font=f["title"])
    st.configure("Header.TLabel", background=COLORS["header_1"], foreground="white",
                 font=f["title"])
    st.configure("HeaderMuted.TLabel", background=COLORS["header_1"],
                 foreground="#9fb3c8", font=f["small"])
    st.configure("HeaderNeon.TLabel", background=COLORS["header_1"],
                 foreground=COLORS["neon"], font=f["small"])
    st.configure("CashBadge.TLabel", background=COLORS["header_1"],
                 foreground="#8fe3bd", font=f["bold"], padding=(8, 3))

    # نوار منوی اصلی (بالای صفحه، راست‌به‌چپ)
    st.configure("Nav.TFrame", background=COLORS["card"])
    st.configure("NavSep.TFrame", background=COLORS["line"])
    # اندازهٔ هندسی دکمه‌های منو در حالت عادی و فعال باید یکی باشد؛ وگرنه با هر
    # تعویض صفحه، اندازهٔ دکمه عوض می‌شود و کل صفحه‌ها دوباره چیده و رسم
    # می‌شوند (نیم‌ثانیه در هر کلیک). تفاوت ظاهری فقط با رنگ و استایل است.
    st.configure("Nav.TButton", background=COLORS["card"], foreground=COLORS["text"],
                 font=f["tab"], padding=(14, 8), borderwidth=1, relief="flat",
                 lightcolor=COLORS["card"], darkcolor=COLORS["card"],
                 bordercolor=COLORS["card"])
    st.map("Nav.TButton",
           background=[("pressed", COLORS["primary_soft"]),
                       ("active", COLORS["primary_soft"])],
           relief=[("active", "raised")],
           foreground=[("active", COLORS["primary"])])
    st.configure("NavActive.TButton", background=COLORS["primary"],
                 foreground=COLORS["on_primary"], font=f["bold"], padding=(14, 8),
                 borderwidth=1, relief="raised", lightcolor=COLORS["glow"],
                 darkcolor=COLORS["primary_dark"],
                 bordercolor=COLORS["neon"])
    st.map("NavActive.TButton",
           background=[("pressed", COLORS["primary_dark"]),
                       ("active", COLORS["glow"])],
           relief=[("pressed", "sunken"), ("active", "raised")],
           foreground=[("active", COLORS["on_primary"])])
    st.configure("Nav.TMenubutton", background=COLORS["card"],
                 foreground=COLORS["text"], font=f["tab"], padding=(14, 8),
                 borderwidth=1, relief="flat", arrowsize=13,
                 lightcolor=COLORS["card"], darkcolor=COLORS["card"],
                 bordercolor=COLORS["card"], arrowcolor=COLORS["text"])
    st.map("Nav.TMenubutton",
           background=[("pressed", COLORS["primary_soft"]),
                       ("active", COLORS["primary_soft"])],
           relief=[("active", "raised")],
           foreground=[("active", COLORS["primary"])])
    st.configure("NavActive.TMenubutton", background=COLORS["primary"],
                 foreground=COLORS["on_primary"], font=f["bold"], padding=(14, 8),
                 borderwidth=1, relief="raised", arrowsize=13,
                 lightcolor=COLORS["glow"], darkcolor=COLORS["primary_dark"],
                 bordercolor=COLORS["neon"], arrowcolor=COLORS["on_primary"])
    st.map("NavActive.TMenubutton",
           background=[("pressed", COLORS["primary_dark"]),
                       ("active", COLORS["glow"])],
           relief=[("pressed", "sunken"), ("active", "raised")],
           foreground=[("active", COLORS["on_primary"])])
    # همان اندازه و فاصلهٔ دکمهٔ فعال، فقط درخشان‌تر؛ برای ضربان کوتاه هنگام
    # تعویض صفحه استفاده می‌شود (باید هم‌اندازه باشد تا چیدمان نپرد).
    st.configure("NavGlow.TButton", background=COLORS["glow"],
                 foreground=COLORS["on_primary"], font=f["bold"],
                 padding=(14, 8), borderwidth=1, relief="flat",
                 lightcolor="#ffffff", darkcolor=COLORS["primary_dark"],
                 bordercolor=COLORS["neon"])
    st.configure("NavGlow.TMenubutton", background=COLORS["glow"],
                 foreground=COLORS["on_primary"], font=f["bold"],
                 padding=(14, 8), borderwidth=1, relief="flat", arrowsize=13,
                 lightcolor="#ffffff", darkcolor=COLORS["primary_dark"],
                 bordercolor=COLORS["neon"], arrowcolor=COLORS["on_primary"])
    return st


# --------------------------------------------------- به‌روزرسانی ویجت‌های tk

def _tk_widget_colors(widget) -> dict | None:
    """رنگ‌های مناسب برای ویجت‌های tk کلاسیک، بر اساس نوعشان."""
    kind = widget.winfo_class()
    if kind == "Entry":
        return {"bg": COLORS["input_bg"], "fg": COLORS["text"],
                "insertbackground": COLORS["text"],
                "highlightbackground": COLORS["line"],
                "highlightcolor": COLORS["primary"],
                "selectbackground": COLORS["sel"],
                "selectforeground": COLORS["text"],
                "disabledbackground": COLORS["card_alt"],
                "disabledforeground": COLORS["muted"]}
    if kind in ("Text", "Listbox"):
        return {"bg": COLORS["input_bg"], "fg": COLORS["text"],
                "insertbackground": COLORS["text"],
                "selectbackground": COLORS["sel"],
                "selectforeground": COLORS["text"],
                "highlightbackground": COLORS["line"],
                "highlightcolor": COLORS["primary"]}
    if kind == "Menu":
        return {"bg": COLORS["card"], "fg": COLORS["text"],
                "activebackground": COLORS["primary_soft"],
                "activeforeground": COLORS["primary"],
                "selectcolor": COLORS["primary"]}
    if kind == "Toplevel":
        return {"bg": COLORS["bg"]}
    return None


def color_map_from(old_palette: dict) -> dict:
    """نگاشت «رنگ قدیمی → رنگ تازه» بر اساس کلیدهای پالت."""
    mapping: dict[str, str] = {}
    for key, old_value in (old_palette or {}).items():
        new_value = COLORS.get(key)
        if not new_value or not old_value:
            continue
        mapping[str(old_value).lower()] = new_value
    return mapping


def restyle_legacy(root: tk.Misc, old_base_font: str = "",
                   prefer: dict[int, str] | None = None,
                   color_map: dict[str, str] | None = None) -> int:
    """رنگ و فونت ویجت‌های tk کلاسیک را با پالت/اندازهٔ تازه هماهنگ می‌کند.

    نکتهٔ ایمنی: ویجت‌هایی که رنگشان با هیچ‌یک از رنگ‌های پالت قبلی نمی‌خواند
    (مثل نشان فروشگاه با رنگ برند) دست نمی‌خورند؛ فقط رنگ‌هایی که از خودِ پالت
    آمده‌اند عوض می‌شوند. ویجت‌هایی که خودشان را «تم‌پذیر» ثبت کرده‌اند در
    ``prefer`` می‌آیند.
    """
    prefer = prefer or {}
    color_map = {str(k).lower(): v for k, v in (color_map or {}).items()}
    old_norm = _norm_font(old_base_font) if old_base_font else ""
    changed = 0
    stack = [root]
    while stack:
        widget = stack.pop()
        try:
            stack.extend(widget.winfo_children())
        except tk.TclError:
            continue
        try:
            kind = widget.winfo_class()
        except tk.TclError:
            continue
        # فونت: هر ویجتی که فونتش همان فونت پایهٔ قبلی بود، به اندازهٔ تازه می‌رود.
        if old_norm and kind in ("Entry", "Text", "Listbox", "Label",
                                 "Button", "Checkbutton", "Radiobutton",
                                 "Menu", "Message", "Canvas"):
            try:
                if _norm_font(widget.cget("font")) == old_norm:
                    widget.configure(font=fonts()["base"])
                    changed += 1
            except (tk.TclError, TypeError):
                pass
        forced = prefer.get(id(widget))
        if forced:
            try:
                widget.configure(bg=forced)
                changed += 1
            except tk.TclError:
                pass
            continue
        # ویجت‌های tk با رنگ ثابت (قاب/برچسب/کانواس): فقط اگر رنگشان از پالت
        # قبلی آمده باشد، به معادل تازه‌اش تغییر می‌کند.
        if color_map and kind in ("Frame", "Label", "Canvas", "Toplevel", "Menu"):
            for option in ("bg", "fg", "foreground", "background"):
                try:
                    current = str(widget.cget(option)).lower()
                except tk.TclError:
                    continue
                new_value = color_map.get(current)
                if not new_value:
                    continue
                try:
                    widget.configure(**{option: new_value})
                    changed += 1
                except tk.TclError:
                    continue
            if kind in ("Frame", "Label", "Canvas"):
                continue
        colors = _tk_widget_colors(widget)
        if not colors:
            continue
        for option, value in colors.items():
            try:
                widget.cget(option)
            except tk.TclError:
                continue
            try:
                widget.configure(**{option: value})
                changed += 1
            except tk.TclError:
                continue
    return changed


def base_font_string() -> str:
    """رشتهٔ فونت پایهٔ فعلی (برای مقایسه با ویجت‌های tk)."""
    return " ".join(str(part) for part in fonts()["base"])


def colors_for(widget) -> dict | None:
    """رنگ‌های تم برای یک ویجت کلاسیک (برای ویجت‌های ثبت‌شده در تم)."""
    return _tk_widget_colors(widget)


# ------------------------------------------------------------------ ابزار چیدمان

def field_box(parent, label: str, widget, row: int = 0, col: int = 0,
              padx: int = 6, pady: int = 4, style: str = "Card.TFrame",
              hint: str = ""):
    """برچسب کوچک بالای فیلد با چیدمان راست‌به‌چپ."""
    box = ttk.Frame(parent, style=style)
    box.grid(row=row, column=col, sticky="ew", padx=padx, pady=pady)
    ttk.Label(box, text=label,
              style="Field.TLabel" if style == "Card.TFrame" else "Muted.TLabel"
              ).pack(anchor="e", fill="x")
    widget.pack(anchor="e", fill="x", pady=(2, 0))
    if hint:
        ttk.Label(box, text=hint, style="CardMuted.TLabel").pack(anchor="e")
    return box


def rtl_entry(parent, width: int = 12, **kw) -> tk.Entry:
    """ورودی ساده با متن راست‌چین (برای اعداد و نام‌های فارسی)."""
    kw.setdefault("justify", "right")
    kw.setdefault("bd", 1)
    kw.setdefault("relief", "solid")
    kw.setdefault("highlightthickness", 0)
    kw.setdefault("bg", COLORS["input_bg"])
    kw.setdefault("fg", COLORS["text"])
    kw.setdefault("insertbackground", COLORS["text"])
    kw.setdefault("disabledbackground", COLORS["card_alt"])
    kw.setdefault("disabledforeground", COLORS["muted"])
    return tk.Entry(parent, width=width, font=fonts()["base"], **kw)


def clamp_text_size() -> int:
    """اندازهٔ خوانا برای متن‌های چاپی بر اساس بزرگ‌نمایی (۹ تا ۱۳)."""
    return max(8, min(14, int(round(10 * SCALE))))
