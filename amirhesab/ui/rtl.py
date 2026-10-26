"""جهت پاراگراف راست‌به‌چپ برای همهٔ متن‌های نمایشی.

چرا این فایل لازم است؟

Tk روی ویندوز متن را با GDI می‌کشد و GDI خودش الگوریتم دوجهته (bidi) و اتصال
حروف فارسی را انجام می‌دهد؛ پس متن فارسی درست نمایش داده می‌شود. ولی «جهت
پاراگراف» را از اولین نویسهٔ قویِ رشته می‌گیرد. یعنی جمله‌ای مثل

    «کلگی 25 وات شرکت اکس»        → چون با فارسی شروع می‌شود، راست‌به‌چپ است ✔
    «Samsung گلکسی A54»            → چون با انگلیسی شروع می‌شود، چپ‌به‌راست می‌شود ✘

و در حالت دوم ترتیب کلمات فارسی و انگلیسی به‌هم می‌ریزد. راه‌حل استاندارد،
گذاشتن نویسهٔ کنترلی «RLE» (U+202B) در ابتدای خط و «PDF» (U+202C) در پایان آن
است: این دو نویسه جهت پاراگراف را راست‌به‌چپ می‌کنند و خودشان هیچ عرضی ندارند
(در فونت رسم نمی‌شوند). با این کار GDI خودش ترتیب حروف و کلمات را درست می‌چیند.

نکته‌های مهم:

* این تبدیل فقط روی متنِ *نمایشی* اعمال می‌شود (برچسب‌ها، دکمه‌ها، جدول‌ها،
  عنوان کارت‌ها و پیام‌ها). متن ورودی کاربر (Entry) و دادهٔ ذخیره‌شده در دیتابیس
  دست‌نخورده می‌ماند؛ وگرنه جست‌وجو، مرتب‌سازی و ذخیره خراب می‌شد.
* خط‌به‌خط اعمال می‌شود تا مسیر فایل یا متن انگلیسی در یک خط جدا، چپ‌به‌راست
  بماند.
* ``strip_marks`` برای وقتی است که متنِ آماده‌شده برای نمایش را دوباره
  می‌خوانیم (مثلاً در آزمون‌ها).
"""

from __future__ import annotations

from typing import Any

RLE = "\u202b"   # RIGHT-TO-LEFT EMBEDDING
PDF = "\u202c"   # POP DIRECTIONAL FORMATTING
MARKS = (RLE, PDF)

# بازه‌های یونیکدِ خط‌های راست‌به‌چپ (فارسی، عربی، عبری و شکل‌های نمایشی)
_RTL_RANGES = (
    (0x0590, 0x05FF),   # عبری
    (0x0600, 0x06FF),   # عربی/فارسی
    (0x0700, 0x074F),   # سریانی
    (0x0750, 0x077F),   # عربی مکمل
    (0x0780, 0x07BF),   # تهانا
    (0x08A0, 0x08FF),   # عربی توسعه‌یافتهٔ A
    (0xFB1D, 0xFDFF),   # شکل‌های نمایشی عبری/عربی
    (0xFE70, 0xFEFF),   # شکل‌های نمایشی عربی B
    (0x10800, 0x10FFF),  # خط‌های باستانی راست‌به‌چپ
    (0x1E800, 0x1EFFF),
)


def _is_rtl_char(ch: str) -> bool:
    code = ord(ch)
    for start, end in _RTL_RANGES:
        if start <= code <= end:
            return True
    return False


def has_rtl(text: Any) -> bool:
    """آیا در متن نویسهٔ راست‌به‌چپ (فارسی/عربی) هست؟"""
    if not isinstance(text, str):
        return False
    return any(_is_rtl_char(ch) for ch in text)


def rtl(text: Any) -> Any:
    """متن را برای نمایشِ راست‌به‌چپ آماده کن (خط‌به‌خط، بی‌اثر روی غیر رشته)."""
    if not isinstance(text, str) or not text:
        return text
    if "\n" not in text:
        return _wrap_line(text)
    return "\n".join(_wrap_line(line) for line in text.split("\n"))


def _wrap_line(line: str) -> str:
    if not has_rtl(line):
        return line
    if line.startswith(RLE) and line.endswith(PDF):
        return line                      # قبلاً آماده شده است
    return RLE + line + PDF


def strip_marks(text: Any) -> Any:
    """حذف نویسه‌های جهت (برای خواندن متنِ آماده‌شده برای نمایش)."""
    if not isinstance(text, str):
        return text
    for mark in MARKS:
        if mark in text:
            text = text.replace(mark, "")
    return text


# ---------------------------------------------------------------- اتصال به ویجت‌ها
#
# متن‌ها در سراسر برنامه با ttk/tk ساخته می‌شوند؛ به‌جای تغییر صدها خطِ رابط،
# همان چند نقطه‌ای که متن به ویجت می‌رسد یک‌بار و برای همیشه پوشش داده می‌شود.
# نصب دو بار بی‌خطر است (نشانهٔ _rtl_installed).

_installed = False


def _prep_kwargs(kw: dict) -> dict:
    text = kw.get("text")
    if isinstance(text, str):
        kw["text"] = rtl(text)
    values = kw.get("values")
    if isinstance(values, (list, tuple)):
        kw["values"] = [rtl(v) if isinstance(v, str) else v for v in values]
    return kw


def _wrap_init(original):
    def wrapper(self, *args, **kwargs):  # noqa: ANN001
        return original(self, *args, **_prep_kwargs(kwargs))
    wrapper.__name__ = getattr(original, "__name__", "wrapper")
    wrapper.__doc__ = original.__doc__
    return wrapper


def _wrap_configure(original):
    def wrapper(self, *args, **kwargs):  # noqa: ANN001
        # configure(cnf_dict) هم پذیرفته می‌شود
        if args and isinstance(args[0], dict):
            args = (_prep_kwargs(dict(args[0])),) + tuple(args[1:])
        return original(self, *args, **_prep_kwargs(kwargs))
    wrapper.__name__ = getattr(original, "__name__", "wrapper")
    wrapper.__doc__ = original.__doc__
    return wrapper


def _install_text_widgets() -> None:
    import tkinter as tk
    from tkinter import ttk

    targets = [tk.Label, tk.Button, tk.Checkbutton, tk.Radiobutton, tk.Message,
               ttk.Label, ttk.Button, ttk.Checkbutton, ttk.Radiobutton,
               ttk.Labelframe, ttk.Menubutton]
    for cls in targets:
        if getattr(cls, "_rtl_installed", False):
            continue
        for name in ("__init__", "configure", "config"):
            method = getattr(cls, name, None)
            if method is None:
                continue
            wrapped = _wrap_init(method) if name == "__init__" else _wrap_configure(method)
            setattr(cls, name, wrapped)
        cls._rtl_installed = True


def _install_treeview() -> None:
    from tkinter import ttk

    tree = ttk.Treeview
    if getattr(tree, "_rtl_installed", False):
        return

    original_insert = tree.insert

    def insert(self, parent, index, iid=None, **kw):  # noqa: ANN001
        values = kw.get("values")
        if isinstance(values, (list, tuple)):
            kw["values"] = [rtl(v) if isinstance(v, str) else v for v in values]
        if isinstance(kw.get("text"), str):
            kw["text"] = rtl(kw["text"])
        return original_insert(self, parent, index, iid=iid, **kw)

    original_heading = tree.heading

    def heading(self, column, option=None, **kw):  # noqa: ANN001
        if "text" in kw:
            kw["text"] = rtl(kw["text"])
        if option == "text" and kw:
            pass
        return original_heading(self, column, option, **kw)

    original_item = tree.item

    def item(self, iid, option=None, **kw):  # noqa: ANN001
        if "text" in kw:
            kw["text"] = rtl(kw["text"])
        values = kw.get("values")
        if isinstance(values, (list, tuple)):
            kw["values"] = [rtl(v) if isinstance(v, str) else v for v in values]
        return original_item(self, iid, option, **kw)

    tree.insert = insert
    tree.heading = heading
    tree.item = item
    tree._rtl_installed = True


def _install_notebook() -> None:
    from tkinter import ttk

    nb = ttk.Notebook
    if getattr(nb, "_rtl_installed", False):
        return

    original_add = nb.add

    def add(self, child, **kw):  # noqa: ANN001
        return original_add(self, child, **_prep_kwargs(kw))

    original_tab = nb.tab

    def tab(self, tab_id, option=None, **kw):  # noqa: ANN001
        return original_tab(self, tab_id, option, **_prep_kwargs(kw))

    nb.add = add
    nb.tab = tab
    nb._rtl_installed = True


def install() -> None:
    """آماده‌سازی یک‌بارهٔ ویجت‌ها (چند بار صدا زدنش بی‌خطر است)."""
    global _installed
    if _installed:
        return
    _install_text_widgets()
    _install_treeview()
    _install_notebook()
    _installed = True
