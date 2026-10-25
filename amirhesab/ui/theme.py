"""ظاهر برنامه: رنگ‌ها، فونت فارسی و استایل‌های ttk + قالب‌بندی اعداد."""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

from ..core import fontcheck, jalali
from ..core.ptext import fa_digits, format_num, parse_int

COLORS = {
    "bg": "#eef2f7",
    "card": "#ffffff",
    "card_alt": "#f7fafc",
    "text": "#16232e",
    "muted": "#5d7488",
    "line": "#d8e2ec",
    "primary": "#1e6feb",
    "primary_dark": "#1558c0",
    "primary_soft": "#e6f0ff",
    "ok": "#0f7a4f",
    "warn": "#a85b06",
    "bad": "#c0392b",
    "bad_soft": "#fdecea",
    "warn_soft": "#fff5e6",
    "sel": "#d9e8ff",
    "sidebar": "#1b2a38",
}


# ------------------------------------------------------------------ کمک cụم Bidi (Unicode Bidirectional Algorithm)
# برای نمایش صحیح متن ترکیبی فارسی و انگلیسی از الگوریتم Bidi استفاده می‌کنیم.

from bidi.algorithm import get_display as _bidi_get_display

def detect_dominant_script(text: str) -> str:
    """چک‌کنندهٔ выя겠어ٔ yağane: Persians vs Latin characters count."""
    persian = sum(1 for c in text if '؀' <= c <= 'ۿ' or 'ݐ' <= c <= 'ݿ' or 'ࢠ' <= c <= 'ࣿ')
    latin = sum(1 for c in text if c.isalpha() and c.isascii())
    if persian > latin and persian > 0:
        return 'persian'
    elif latin > 0:
        return 'latin'
    return 'unknown'

def bidi_display(text: str, justify: str = 'right') -> str:
    """
    تولید_display متنی با اعمال الگوریتم Bidi و راست‌چینی مناسب.
    
    - متن صرف فارسی → راست‌چین (justify='right')
    - متن صرف انگلیسی → چپ‌چین (justify='left')  
    - متن ترکیبی → Bidi اعمال شده + راست‌چین parcial
    """
    if not text:
        return text
    
    # تعیین dominante script
    dominant = detect_dominant_script(text)
    
    if dominant == 'persian':
        # فقط فارسی → از 바로 Bidi +justify right
        return _bidi_get_display(text, 'rtl')
    elif dominant == 'latin':
        # فقط انگلیسی → unchanged (LTR already)
        return text
    else:
        # mixte → Bidi applied, majd частично right-justified
        treated = _bidi_get_display(text, 'auto')
        # برای.widgets tkinter،justify right می‌کشد همه‌چیز را از راست(arrange start)
        return treated

# --------------------------------------------------------------- publicadahelper

def safe_justify(text: str, default: str = 'right') -> str:
    """
    چیدمان امن برایウィджет‌های tkinter.
    اگر متن فارسی باشد، justify='right'; اگر انگلیسی، justify='left'.
    """
    if not text:
        return default
    dominant = detect_dominant_script(text)
    return 'right' if dominant == 'persian' else 'left'


# فهرست فونت‌های نامزد و دلیل رد‌شدن فونت‌های نمایشیِ قدیمی در
# ``amirhesab.core.fontcheck`` توضیح داده شده است.
FONT_CANDIDATES = fontcheck.CANDIDATES

FONT_FAMILY = fontcheck.FALLBACK_FAMILY
FONT_NOTE = ""
BASE_SIZE = 11


def pick_font(root: tk.Misc) -> str:
    """اولین فونت نصب‌شده‌ای که همهٔ نویسه‌های رابط را رسم می‌کند.

    فقط چک‌کردن نام کافی نیست: فونتی که گلیف ارقام یا نشانه‌ها را ندارد، آن‌ها را
    به فونت دیگری می‌سپارد و رابط دو‌فونتی و ناخوانا می‌شود. ``fontcheck`` پوشش
    cmap را می‌خواند و در نهایت اگر هیچ فونتی تأیید نشد، Tahoma (همیشه نصب است)
    انتخاب می‌شود.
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
    base = (FONT_FAMILY, BASE_SIZE)
    return {
        "base": base,
        "small": (FONT_FAMILY, BASE_SIZE - 1),
        "bold": (FONT_FAMILY, BASE_SIZE, "bold"),
        "title": (FONT_FAMILY, BASE_SIZE + 4, "bold"),
        "tab": (FONT_FAMILY, BASE_SIZE + 1),
        "mono": (FONT_FAMILY, BASE_SIZE),
        "big": (FONT_FAMILY, BASE_SIZE + 7, "bold"),
        "huge": (FONT_FAMILY, BASE_SIZE + 11, "bold"),
        "money": (FONT_FAMILY, BASE_SIZE + 2, "bold"),
    }


def apply(root: tk.Tk) -> ttk.Style:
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

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(".", background=COLORS["bg"], foreground=COLORS["text"],
                    font=f["base"])
    style.configure("TFrame", background=COLORS["bg"])
    style.configure("Card.TFrame", background=COLORS["card"], relief="flat")
    style.configure("CardAlt.TFrame", background=COLORS["card_alt"])
    style.configure("Sep.TFrame", background=COLORS["line"])

    style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["text"], font=f["base"])
    style.configure("Card.TLabel", background=COLORS["card"], foreground=COLORS["text"])
    style.configure("Title.TLabel", background=COLORS["bg"], font=f["title"],
                    foreground=COLORS["text"])
    style.configure("CardTitle.TLabel", background=COLORS["card"], font=f["bold"])
    style.configure("Muted.TLabel", background=COLORS["bg"], foreground=COLORS["muted"],
                    font=f["small"])
    style.configure("CardMuted.TLabel", background=COLORS["card"], foreground=COLORS["muted"],
                    font=f["small"])
    style.configure("Field.TLabel", background=COLORS["card"], font=f["small"],
                    foreground=COLORS["muted"])
    style.configure("Money.TLabel", background=COLORS["card"], font=f["money"],
                    foreground=COLORS["ok"])
    style.configure("MoneyBig.TLabel", background=COLORS["card"], font=f["big"],
                    foreground=COLORS["ok"])
    style.configure("Bad.TLabel", background=COLORS["card"], foreground=COLORS["bad"],
                    font=f["small"])
    style.configure("Warn.TLabel", background=COLORS["card"], foreground=COLORS["warn"],
                    font=f["small"])
    style.configure("Stat.TLabel", background=COLORS["card"], font=f["huge"],
                    foreground=COLORS["text"])
    style.configure("StatTitle.TLabel", background=COLORS["card"], font=f["base"],
                    foreground=COLORS["muted"])

    style.configure("TButton", padding=(12, 7), font=f["base"],
                    background="#e3eaf2", foreground=COLORS["text"],
                    borderwidth=0, focusthickness=0)
    style.map("TButton",
              background=[("pressed", "#cfdae6"), ("active", "#d8e3ee")],
              foreground=[("disabled", COLORS["muted"])])
    style.configure("Primary.TButton", background=COLORS["primary"], foreground="white",
                    font=f["bold"], padding=(14, 8))
    style.map("Primary.TButton",
              background=[("pressed", COLORS["primary_dark"]), ("active", "#2c7cf5")],
              foreground=[("disabled", "#b9c6d4")])
    style.configure("Danger.TButton", background=COLORS["bad"], foreground="white",
                    font=f["bold"], padding=(14, 8))
    style.map("Danger.TButton", background=[("pressed", "#9c2c22"), ("active", "#d04636")])
    style.configure("Ghost.TButton", background=COLORS["card"], foreground=COLORS["primary"])
    style.map("Ghost.TButton", background=[("active", COLORS["primary_soft"])])

    style.configure("TEntry", fieldbackground="white", padding=6, borderwidth=1,
                    relief="solid", insertwidth=2)
    style.map("TEntry", bordercolor=[("focus", COLORS["primary"])])
    style.configure("Bad.TEntry", bordercolor=COLORS["bad"])

    style.configure("TCombobox", fieldbackground="white", padding=4, arrowsize=14)
    style.configure("TSpinbox", fieldbackground="white", padding=4)

    style.configure("TCheckbutton", background=COLORS["card"], font=f["base"])
    style.map("TCheckbutton", background=[("active", COLORS["card"])])

    style.configure("Treeview", background="white", fieldbackground="white",
                    foreground=COLORS["text"], rowheight=28, font=f["base"],
                    borderwidth=0)
    style.map("Treeview", background=[("selected", COLORS["sel"])],
              foreground=[("selected", COLORS["text"])])
    style.configure("Treeview.Heading", background="#e8eef5", foreground=COLORS["text"],
                    font=f["bold"], padding=(6, 6), relief="flat")
    style.map("Treeview.Heading", background=[("active", "#dbe4ee")])

    style.configure("TNotebook", background=COLORS["bg"], borderwidth=0, tabmargins=(6, 6, 6, 0))
    style.configure("TNotebook.Tab", padding=(16, 9), font=f["tab"], background="#dde5ee",
                    foreground=COLORS["muted"])
    style.map("TNotebook.Tab",
              background=[("selected", COLORS["card"]), ("active", "#e8eef5")],
              foreground=[("selected", COLORS["primary"])])
    style.configure("TLabelframe", background=COLORS["card"], borderwidth=0)
    style.configure("TLabelframe.Label", background=COLORS["card"], font=f["bold"])
    style.configure("Vertical.TScrollbar", background="#cfdae6", troughcolor=COLORS["bg"],
                    borderwidth=0, arrowsize=13)
    style.configure("Status.TLabel", background="#dde5ee", foreground=COLORS["muted"],
                    font=f["small"], padding=(10, 4))
    style.configure("Header.TFrame", background=COLORS["sidebar"])
    style.configure("Header.TLabel", background=COLORS["sidebar"], foreground="white",
                    font=f["title"])
    style.configure("HeaderMuted.TLabel", background=COLORS["sidebar"], foreground="#9fb3c8",
                    font=f["small"])
    style.configure("CashBadge.TLabel", background=COLORS["sidebar"],
                    foreground="#8fe3bd", font=f["bold"], padding=(8, 3))

    # نوار منوی اصلی (بالای صفحه، راست‌به‌چپ)
    style.configure("Nav.TFrame", background=COLORS["card"])
    style.configure("NavSep.TFrame", background=COLORS["line"])
    style.configure("Nav.TButton", background=COLORS["card"], foreground=COLORS["text"],
                    font=f["tab"], padding=(14, 8), borderwidth=0, relief="flat")
    style.map("Nav.TButton",
              background=[("pressed", COLORS["primary_soft"]),
                          ("active", COLORS["primary_soft"])],
              foreground=[("active", COLORS["primary"])])
    style.configure("NavActive.TButton", background=COLORS["primary"],
                    foreground="white", font=f["bold"], padding=(14, 8),
                    borderwidth=0, relief="flat")
    style.map("NavActive.TButton",
              background=[("pressed", COLORS["primary_dark"]),
                          ("active", COLORS["primary_dark"])],
              foreground=[("active", "white")])
    style.configure("Nav.TMenubutton", background=COLORS["card"],
                    foreground=COLORS["text"], font=f["tab"], padding=(14, 8),
                    borderwidth=0, relief="flat", arrowsize=13)
    style.map("Nav.TMenubutton",
              background=[("pressed", COLORS["primary_soft"]),
                          ("active", COLORS["primary_soft"])],
              foreground=[("active", COLORS["primary"])])
    style.configure("NavActive.TMenubutton", background=COLORS["primary"],
                    foreground="white", font=f["bold"], padding=(14, 8),
                    borderwidth=0, relief="flat", arrowsize=13)
    style.map("NavActive.TMenubutton",
              background=[("pressed", COLORS["primary_dark"]),
                          ("active", COLORS["primary_dark"])],
              foreground=[("active", "white")])
    return style


# --------------------------------------------------------------- قالب اعداد

class Fmt:
    """قالب‌بندی متن‌ها بر اساس تنظیم «اعداد فارسی»."""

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


def parse_money(text, default=0) -> int:
    value = parse_int(text, default)
    return default if value is None else int(value)


def field_box(parent, label: str, widget, row: int = 0, col: int = 0,
              padx: int = 6, pady: int = 4, style: str = "Card.TFrame", hint: str = ""):
    """برچسب کوچک بالای فیلد با چیدمان راست‌به‌چپ."""
    box = ttk.Frame(parent, style=style)
    box.grid(row=row, column=col, sticky="ew", padx=padx, pady=pady)
    ttk.Label(box, text=label, style="Field.TLabel" if style == "Card.TFrame" else "Muted.TLabel"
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
    return tk.Entry(parent, width=width, font=fonts()["base"], **kw)
