"""ویجت‌های اختصاصی برنامه.

مهم‌ترینشان «انتخابگر کالا» است: همان مکانیزمی که کاربر خواسته —
با تایپ «کلگی» فهرست همهٔ کلگی‌ها و با تایپ «25 وات» همهٔ ۲۵ وات‌ها را نشان می‌دهد
و اگر جنس نبود، اجازهٔ ساخت کالای جدید می‌دهد.
"""

from __future__ import annotations

import tkinter as tk
import weakref
from tkinter import ttk
from typing import Any, Callable, Dict, List, Optional

from ..core import jalali
from ..core.ptext import format_num, format_thousands, parse_int
from . import anim, theme
from .theme import COLORS, fonts


POPUP_MAX_ROWS = 10

# ویجت‌هایی که رنگشان را خودشان می‌کشند (Canvas/قاب سفارشی) و با تغییر تم
# باید دوباره رنگ‌آمیزی شوند. ضعیف نگه داشته می‌شوند تا پنجرهٔ بسته‌شده آزاد شود.
_THEMED_WIDGETS: "weakref.WeakSet[Any]" = weakref.WeakSet()


def register_themed(widget) -> None:
    """ثبت ویجتی که متد ``apply_theme`` دارد تا با تغییر تم به‌روز شود."""
    try:
        _THEMED_WIDGETS.add(widget)
    except TypeError:
        pass


def refresh_themed_widgets() -> int:
    """اعمال دوبارهٔ تم روی همهٔ ویجت‌های ثبت‌شده (کارت، صفحهٔ اسکرول‌دار)."""
    count = 0
    for widget in list(_THEMED_WIDGETS):
        try:
            widget.apply_theme()
            count += 1
        except (tk.TclError, RuntimeError, AttributeError):
            pass
    return count


def make_gradient_bar(parent, colors: Optional[tuple] = None, height: int = 3,
                      step: int = 24):
    """نوار باریک نئونی (گرادیان افقی) برای زیر سرصفحه و بالای نوار منو.

    از یک Canvas با چند مستطیل باریک ساخته می‌شود چون ttk گرادیان ندارد. ارتفاع
    ثابت و کم است، پس هیچ محتوایی را جابه‌جا نمی‌کند.
    """
    bar = tk.Canvas(parent, height=height, highlightthickness=0, bd=0,
                    bg=COLORS["header_1"])

    def _paint(_event=None):
        try:
            width = max(bar.winfo_width(), 1)
            bar.delete("grad")
            start, end = colors or (COLORS["neon"], COLORS["neon_2"])
            rgb_a = _hex_rgb(start)
            rgb_b = _hex_rgb(end)
            segments = max(2, min(64, int(width / 30)))
            seg_w = width / segments
            for index in range(segments):
                ratio = index / max(segments - 1, 1)
                fill = _mix(rgb_a, rgb_b, ratio)
                bar.create_rectangle(index * seg_w, 0, (index + 1) * seg_w + 1,
                                     height, fill=fill, outline="", tags="grad")
        except tk.TclError:
            pass

    bar.bind("<Configure>", _paint, add="+")
    bar.after_idle(_paint)
    register_themed(bar)
    return bar


def _hex_rgb(value: str) -> tuple:
    value = value.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a: tuple, b: tuple, ratio: float) -> str:
    ratio = max(0.0, min(1.0, ratio))
    return "#%02x%02x%02x" % tuple(
        int(round(x + (y - x) * ratio)) for x, y in zip(a, b))

# فهرست‌های بازشوی انتخاب کالا/طرف حساب پنجرهٔ Toplevel جدا هستند و اگر با
# فوکوس روی خود فهرست صفحه عوض شود، ممکن است روی صفحهٔ تازه بمانند. هر
# انتخابگر خودش را اینجا ثبت می‌کند تا هنگام تغییر صفحه همه با هم بسته شوند.
_SUGGESTION_PICKERS: "weakref.WeakSet[Any]" = weakref.WeakSet()


def hide_suggestion_popups() -> None:
    """همهٔ فهرست‌های بازشوی کالا و طرف حساب را ببند."""
    for picker in list(_SUGGESTION_PICKERS):
        try:
            picker._hide()
        except (tk.TclError, AttributeError):
            pass


def safe_focus(widget) -> None:
    """فوکوس روی ویجت، حتی اگر پنجره پیش از اجرای کارِ زمان‌بندی‌شده بسته شود."""
    try:
        if widget.winfo_exists():
            widget.focus_set()
    except (tk.TclError, AttributeError):
        pass


# ------------------------------------------------------------------ صفحهٔ اسکرول‌دار

class ScrollPage(ttk.Frame):
    """میزبان یک صفحهٔ بلند با نوار اسکرول عمودی.

    روی نمایشگرهای ۷۶۸ پیکسلی، تنظیمات و بعضی صفحه‌ها بلندتر از پنجره بودند و
    کارت‌های پایینی (مثل دانلود دیتابیس یا به‌روزرسانی) اصلاً دیده نمی‌شدند.
    """

    #: یک پلهٔ چرخ ماوس چند پیکسل صفحه را جابه‌جا کند (۵۲ = رفتار استاندارد ویندوز)
    WHEEL_PIXELS = 52

    def __init__(self, parent, style: str = "TFrame"):
        super().__init__(parent, style=style)
        self.canvas = tk.Canvas(self, bg=COLORS["bg"], highlightthickness=0, bd=0,
                                # گام اسکرول یک پیکسل است تا جابه‌جایی نرم و
                                # پیوسته باشد (پیش‌فرض ۵۲ پیکسل می‌پرید).
                                yscrollincrement=1)
        register_themed(self)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.vsb.pack(side="left", fill="y")
        self.canvas.pack(side="right", fill="both", expand=True)
        self.inner = ttk.Frame(self.canvas, style=style)
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self._last_width = -1
        self._region_job: Optional[str] = None
        self._wheel_delta = 0
        self._wheel_job: Optional[str] = None
        self.inner.bind("<Configure>", self._sync_region)
        self.canvas.bind("<Configure>", self._sync_width)

    def apply_theme(self):
        """کانواس صفحه با رنگ پس‌زمینهٔ پالت تازه هماهنگ می‌شود."""
        try:
            self.canvas.configure(bg=COLORS["bg"])
        except tk.TclError:
            pass

    def _sync_region(self, _event=None):
        """محاسبهٔ اندازهٔ محتوا را به یک فرصت بیکاری موکول می‌کند.

        هر تغییر اندازهٔ محتوا (که هنگام ساخت یا بروزرسانی صفحه ده‌ها بار رخ
        می‌دهد) قبلاً بلافاصله ``bbox`` می‌گرفت و کل صفحه را دوباره می‌چید؛
        همان چیزی که باز شدن صفحه‌ها را کند می‌کرد.
        """
        if self._region_job is not None:
            return
        try:
            self._region_job = self.after_idle(self._apply_region)
        except tk.TclError:
            self._region_job = None

    def _apply_region(self):
        self._region_job = None
        try:
            # نقطهٔ دید فعلی (به پیکسل) را نگه می‌داریم: اگر محتوا هنگام
            # بروزرسانی یک لحظه کوتاه‌تر اندازه گرفته شود، ناحیهٔ اسکرول کوچک
            # می‌شد و صفحه با یک پرش به بالا می‌پرید.
            old_top = self.canvas.canvasy(0)
            old_height = getattr(self, "_region_height", 0)
            height = max(self.inner.winfo_reqheight(), self.canvas.winfo_height())
            width = max(self.canvas.winfo_width(), 1)
            self.canvas.configure(scrollregion=(0, 0, width, height))
            self._region_height = height
            if old_top > 0 and height > 0 and height != old_height:
                # همان جای قبلی را در ناحیهٔ تازه پیدا می‌کنیم (نه پرش به بالا).
                self.canvas.yview_moveto(min(old_top / height, 1.0))
        except tk.TclError:
            pass

    def _sync_width(self, event):
        # تغییر چندپیکسلی عرض (بازشدن نوار اسکرول) نباید کل صفحه را از نو بچیند.
        if event.width == self._last_width:
            return
        self._last_width = event.width
        try:
            self.canvas.itemconfigure(self._window, width=max(event.width, 1))
        except tk.TclError:
            pass
        self._sync_region()

    def scroll_by_wheel(self, event) -> bool:
        """چرخ ماوس را جمع می‌کند و در یک فریم جابه‌جا می‌کند.

        چرخ سریع ماوس ده‌ها رویداد پشت‌سرهم می‌فرستد؛ اجرای بی‌درنگ همهٔ آن‌ها
        صفحه را قفل می‌کرد. اینجا مجموع حرکت در یک قدم جمع می‌شود، پس هر فریم
        حداکثر یک بار رسم می‌شود.
        """
        if not event.delta:
            return False
        self._wheel_delta += int(event.delta)
        if self._wheel_job is None:
            try:
                self._wheel_job = self.after(10, self._flush_wheel)
            except tk.TclError:
                self._wheel_job = None
        return True

    def _flush_wheel(self):
        self._wheel_job = None
        delta, self._wheel_delta = self._wheel_delta, 0
        if not delta:
            return
        pixels = round(-delta / 120 * self.WHEEL_PIXELS)
        if not pixels:
            pixels = -1 if delta > 0 else 1
        try:
            # در هر فریم بیش از یک صفحه جابه‌جا نمی‌شویم تا صفحه «نپرد».
            limit = max(self.canvas.winfo_height(), 80)
            pixels = max(-limit, min(limit, pixels))
            self.canvas.yview_scroll(pixels, "units")
        except tk.TclError:
            pass

    def cancel_pending_jobs(self):
        """کارهای موکول (اسکرول/اندازه) را لغو می‌کند؛ هنگام بستن پنجره."""
        for job in (self._region_job, self._wheel_job):
            if job is None:
                continue
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        self._region_job = None
        self._wheel_job = None

    def reset_scroll(self):
        try:
            self.canvas.yview_moveto(0)
        except tk.TclError:
            pass


# ------------------------------------------------------------------ کارت‌ها

def rounded_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float,
                 radius: float, **kwargs) -> int:
    """مستطیل با گوشه‌های گرد روی Canvas (برای ظاهر سه‌بعدی کارت‌ها)."""
    radius = max(min(radius, (x2 - x1) / 2, (y2 - y1) / 2), 0.5)
    points = [
        x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius,
        x2, y2 - radius, x2, y2, x2 - radius, y2, x1 + radius, y2,
        x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=14, **kwargs)


class Card(ttk.Frame):
    """قاب سفید با گوشه‌های گرد و سایهٔ ملایم (ظاهر سه‌بعدی).

    ساختار: یک Canvas پس‌زمینه که مستطیل گرد و سایه را می‌کشد و یک قاب داخلی
    که محتوا داخل آن می‌نشیند. همهٔ صفحه‌ها فقط ``card.body`` را می‌شناسند، پس
    این تغییر ظاهری هیچ محتوایی را جابه‌جا نمی‌کند.
    """

    PAD_X = 10
    PAD_Y = 8
    RADIUS = 14

    def __init__(self, parent, title: str = "", padding: int = 12,
                 style: str = "Card.TFrame"):
        super().__init__(parent, style="TFrame", padding=0)
        self.style_name = style
        # عرض درخواستی کوچک تا کارت‌های کنار هم (مثلاً پنج کارت گزارش) در
        # پنجرهٔ ۱۳۶۶ پیکسلی جا شوند؛ عرض واقعی را همان قاب/گرید می‌دهد.
        self.canvas = tk.Canvas(self, bg=COLORS["bg"], highlightthickness=0, bd=0,
                                width=120, height=24)
        self.canvas.pack(fill="both", expand=True)
        self.inner = ttk.Frame(self.canvas, style=style, padding=padding)
        self._window = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self._title = ttk.Label(self.inner, text=title, style="CardTitle.TLabel")
        if title:
            self._title.pack(anchor="e", pady=(0, 8))
        self.body = ttk.Frame(self.inner, style=style)
        self.body.pack(fill="both", expand=True)
        self.inner.bind("<Configure>", self._sync, add="+")
        self.canvas.bind("<Configure>", self._sync, add="+")
        self.after_idle(self._sync)
        register_themed(self)

    def apply_theme(self):
        """کارت با رنگ/سایه/لبهٔ پالت تازه دوباره کشیده می‌شود."""
        try:
            self.canvas.configure(bg=COLORS["bg"])
        except tk.TclError:
            pass
        self._sync_key = None
        self._sync()

    def _sync(self, _event=None):
        try:
            req_w = self.inner.winfo_reqwidth() + self.PAD_X * 2
            req_h = self.inner.winfo_reqheight() + self.PAD_Y * 2
            # عرض واقعی کارت مرجع است، نه عرض درخواستی محتوا؛ وگرنه یک جملهٔ
            # بلند، کل کارت را از قاب پنجره بیرون می‌زند و لبهٔ راستش گم می‌شود.
            current_w = self.canvas.winfo_width()
            width = current_w if current_w > 1 else req_w
            height = max(self.canvas.winfo_height(), req_h)
            # اگر اندازه و جای کارت عوض نشده، کشیدن دوبارهٔ سایه و کادر فقط
            # وقت و رسم تلف‌کردن است (هنگام چیده شدن صفحه‌ها صدها بار صدا زده
            # می‌شود).
            sync_key = (width, height, req_h)
            if getattr(self, "_sync_key", None) == sync_key:
                return
            self._sync_key = sync_key
            if int(self.canvas.cget("height")) != int(req_h):
                self.canvas.configure(height=int(req_h))
            self.canvas.itemconfigure(
                self._window, width=max(width - self.PAD_X * 2, 20),
                height=max(height - self.PAD_Y * 2, 20))
            self.canvas.coords(self._window, self.PAD_X, self.PAD_Y)
            self.canvas.delete("cardbg")
            # سایهٔ چندلایه: عمق سه‌بعدی بدون تغییر اندازهٔ کارت. سه لایهٔ
            # پشت‌سرهم سایهٔ نرم می‌سازند و لبهٔ بالای کارت یک خط روشن می‌گیرد
            # تا کارت از زمینه «برجسته» دیده شود، نه چسبیده به آن.
            rounded_rect(self.canvas, 9, 11, width - 1, height - 1,
                         self.RADIUS, fill=COLORS["shadow"], outline="",
                         tags="cardbg")
            rounded_rect(self.canvas, 6, 8, width - 3, height - 3,
                         self.RADIUS, fill=COLORS["shadow"], outline="",
                         tags="cardbg")
            rounded_rect(self.canvas, 4, 5, width - 4, height - 4,
                         self.RADIUS, fill=COLORS["shadow"], outline="",
                         tags="cardbg")
            rounded_rect(self.canvas, 1, 1, width - 7, height - 7,
                         self.RADIUS, fill=COLORS["card"], outline=COLORS["edge"],
                         width=1, tags="cardbg")
            # خط روشن بالای کارت (لبهٔ نور) — فقط یک خط یک‌پیکسلی داخلی است
            self.canvas.create_line(self.RADIUS, 2, max(width - self.RADIUS - 7, 20), 2,
                                    fill=COLORS["card_alt"], width=1, tags="cardbg")
            self.canvas.tag_lower("cardbg")
        except tk.TclError:
            pass

    def set_title(self, text: str):
        self._title.configure(text=text)
        if text and not self._title.winfo_ismapped():
            self._title.pack(anchor="e", pady=(0, 8), before=self.body)


def wrap_with(label, container, margin: int = 56):
    """عرض شکستن متن برچسب را با عرض واقعی قاب هماهنگ می‌کند.

    مسیرهای بلند ویندوز قبلاً عرض درخواستی کارت را از پنجره بزرگ‌تر می‌کردند
    و لبهٔ راست کارت بیرون از صفحه می‌افتاد.
    """
    def _apply(_event=None):
        try:
            width = container.winfo_width()
            if width > 80:
                label.configure(wraplength=max(width - margin, 220))
        except tk.TclError:
            pass
    container.bind("<Configure>", _apply, add="+")
    label.after_idle(_apply)
    return label


def _pack_side(widget):
    """(side، padx) یک ویجت با چیدمان pack، یا None اگر grid/place است."""
    try:
        info = widget.pack_info()
    except (tk.TclError, AttributeError):
        return None
    try:
        padx = int(info.get("padx", 0) or 0)
    except (TypeError, ValueError):
        padx = 0
    return str(info.get("side")), padx


def _row_width(widgets) -> int:
    total = 0
    for widget in widgets:
        try:
            total += int(widget.winfo_reqwidth())
        except tk.TclError:
            pass
    return total


def autowrap_row(frame, gap: int = 6) -> bool:
    """اگر ردیفی از دکمه‌ها از عرض قاب بیرون بزند، آن را چندردیفه می‌کند.

    چرا لازم است: در پنجرهٔ باریک یا با فونت بزرگ، ردیف‌های دکمه‌ایی که با
    ``pack(side="right")`` چیده شده‌اند آخرین دکمه‌شان را تا چند پیکسل فشرده
    می‌کنند و متن/آیکونش ناخوانا و غیرقابل کلیک می‌شود (مثلاً «افزودن به
    فاکتور» با عرض ۱۳ پیکسل). این تابع در همان حالت، چیدمان را به ``grid``
    تبدیل می‌کند تا در چند ردیف بشیند و هیچ دکمه‌ای فشرده نشود.
    """
    try:
        children = [c for c in frame.winfo_children() if c.winfo_manager() == "pack"]
    except tk.TclError:
        return False
    if len(children) < 3:
        return False
    sides = {}
    for child in children:
        info = _pack_side(child)
        if info is None or info[0] not in ("right", "left"):
            return False
        sides[child] = info
    width = frame.winfo_width()
    if width <= 1:
        width = frame.winfo_reqwidth()
    if width <= 1:
        return False
    total = _row_width(children) + gap * len(children)
    if total <= width:
        return False

    # ترتیب نمایش: اول آیتم‌های راست‌چین (از راست)، بعد چپ‌چین‌ها
    ordered = ([c for c in children if sides[c][0] == "right"]
               + [c for c in children if sides[c][0] == "left"])
    frame._autowrapped = True  # نشانه برای جلوگیری از پردازش دوباره

    def _relayout(event=None):
        available = None
        if event is not None and getattr(event, "width", 0) > 1:
            available = int(event.width)
        if not available or available <= 1:
            try:
                available = int(frame.winfo_width())
            except tk.TclError:
                return
        if available <= 1:
            return
        rows, current, used = [], [], 0
        for child in ordered:
            try:
                needed = int(child.winfo_reqwidth()) + gap + sides[child][1]
            except tk.TclError:
                needed = 100
            if current and used + needed > available:
                rows.append(current)
                current, used = [], 0
            current.append(child)
            used += needed
        if current:
            rows.append(current)
        if not rows:
            return
        columns = max(len(row) for row in rows)
        # امضا فقط به «چند ستون و هر ردیف چند دکمه» بستگی دارد، نه به عرض دقیق؛
        # چون خودِ چیدمان (grid) با عرض کشسان می‌شود. اگر ساختار ردیف‌ها عوض
        # نشده باشد، دوباره چیدن همهٔ دکمه‌ها فقط وقت و رسم تلف‌کردن است —
        # همان چیزی که باز شدن و جابه‌جایی صفحه‌ها را کند می‌کرد.
        signature = (columns, tuple(len(row) for row in rows))
        if getattr(frame, "_wrap_signature", None) == signature:
            return
        passes = getattr(frame, "_wrap_passes", 0) + 1
        frame._wrap_passes = passes
        if passes > 12:
            # تور ایمنی: بعد از چند بار چیدمان، دیگر به تغییر عرض واکنش نمی‌دهیم.
            try:
                frame.unbind("<Configure>")
            except tk.TclError:
                pass
            return
        frame._wrap_signature = signature
        for child in ordered:
            child.grid_forget()
        for row_index, row in enumerate(rows):
            for position, child in enumerate(row):
                child.grid(row=row_index, column=columns - 1 - position,
                           sticky="e", padx=(gap + sides[child][1], 0), pady=1)
        for column in range(columns):
            frame.grid_columnconfigure(column, weight=1 if column == 0 else 0)

    for child in children:
        child.pack_forget()
    frame.bind("<Configure>", _relayout, add="+")
    frame.after_idle(_relayout)
    return True


def autowrap_tree(root, gap: int = 6) -> int:
    """همهٔ ردیف‌های فشرده زیر یک پنجره/صفحه را چندردیفه می‌کند.

    پیمایش درخت ویجت‌ها گران است و قبلاً با هر تعویض صفحه یک بار کامل اجرا
    می‌شد. حالا نتیجهٔ هر پیمایش با یک «امضای چیدمان» روی خود صفحه ذخیره
    می‌شود؛ تا وقتی عرض پنجره و اندازهٔ فونت عوض نشده باشد، پیمایش دوباره
    انجام نمی‌شود و تعویض صفحه فوری می‌ماند.
    """
    signature = _layout_signature(root, gap)
    if signature is not None and getattr(root, "_autowrap_signature", None) == signature:
        return 0
    converted = 0
    stack = [root]
    while stack:
        widget = stack.pop()
        try:
            stack.extend(widget.winfo_children())
        except tk.TclError:
            continue
        if getattr(widget, "_autowrapped", False):
            continue
        try:
            if widget.winfo_class() in ("TFrame", "Frame", "Frame"):
                if autowrap_row(widget, gap=gap):
                    converted += 1
        except tk.TclError:
            continue
    if signature is not None:
        try:
            root._autowrap_signature = signature
        except (tk.TclError, AttributeError):
            pass
    return converted


def _layout_signature(root, gap: int):
    """(عرض، گام، اندازهٔ فونت) — کلید تشخیص «چیدمان عوض شده یا نه»."""
    try:
        width = int(root.winfo_width())
    except (tk.TclError, AttributeError):
        return None
    if width <= 1:
        return None
    try:
        from .theme import fonts
        size = int(fonts()["base"][1])
    except Exception:  # noqa: BLE001 - نبود تم نباید چیدمان را بشکند
        size = 0
    return (width, gap, size)


class SplitFooter(ttk.Frame):
    """فوتر دوخطی: جمع/خلاصه بالا، دکمه‌ها پایین.

    اگر متن جمع و دکمه‌ها در یک ردیف باشند، در عرض معمولی پنجره متن روی دکمهٔ
    ثبت می‌افتد و کاربر آن را نمی‌بیند.
    """

    def __init__(self, parent, style: str = "Card.TFrame"):
        super().__init__(parent, style=style)
        self.meta = ttk.Frame(self, style=style)
        self.meta.pack(fill="x")
        self.actions = ttk.Frame(self, style=style)
        self.actions.pack(fill="x", pady=(6, 0))


class StatCard(Card):
    """کارت آمار داشبورد با همان قاب سه‌بعدی و گوشهٔ گرد.

    متن‌ها با عرض واقعی کارت شکسته می‌شوند تا در پنجره‌های کوچک، جمله‌های
    بلند از لبهٔ کارت بیرون نزنند.
    """

    def __init__(self, parent, title: str):
        super().__init__(parent, padding=12)
        self.title_label = ttk.Label(self.body, text=title, style="StatTitle.TLabel",
                                     justify="right")
        self.title_label.pack(anchor="e", fill="x")
        self.value = ttk.Label(self.body, text="—", style="Stat.TLabel",
                               justify="right")
        self.value.pack(anchor="e", fill="x", pady=(4, 0))
        self.hint = ttk.Label(self.body, text="", style="CardMuted.TLabel",
                              justify="right")
        self.hint.pack(anchor="e", fill="x")
        self.bind("<Configure>", self._wrap_text, add="+")
        self.after_idle(self._wrap_text)

    def _wrap_text(self, _event=None):
        try:
            width = max(self.canvas.winfo_width() - 44, 140)
            self.title_label.configure(wraplength=width)
            self.value.configure(wraplength=width)
            self.hint.configure(wraplength=width)
        except tk.TclError:
            pass

    def set(self, value: str, hint: str = "", color: Optional[str] = None):
        # کارت‌هایی که روی صفحه دیده می‌شوند، عددشان به‌جای پرش یک‌باره، کوتاه
        # بالا می‌شمارد؛ اگر کارت پنهان باشد یا عدد عوض نشده باشد، همان متن
        # مستقیم گذاشته می‌شود (بدون هزینهٔ اضافه).
        previous = getattr(self, "_last_value", None)
        self._last_value = value
        animate = (value != previous and self.winfo_ismapped()
                   and anim.number_span(value) is not None)
        if animate:
            anim.cancel_tweens(self.value)
            tween = anim.animate_number_text(self.value, value)
            if tween is not None:
                setattr(self.value, "_anim_tween", tween)
            else:
                self.value.configure(text=value)
        else:
            anim.cancel_tweens(self.value)
            self.value.configure(text=value)
        if color:
            self.value.configure(foreground=color)
        else:
            self.value.configure(foreground=COLORS["text"])
        self.hint.configure(text=hint)
        self._wrap_text()


def make_scroll_tree(parent, columns: List[Dict[str, Any]], height: int = 12,
                     selectmode: str = "browse"):
    """Treeview با اسکرول‌بار (چیدمان ساده)."""
    frame = ttk.Frame(parent, style="Card.TFrame")
    keys = [c["key"] for c in columns]
    tree = ttk.Treeview(frame, columns=keys, show="headings", height=height,
                        selectmode=selectmode)
    for col in columns:
        tree.heading(col["key"], text=col["title"], anchor=col.get("anchor", "e"))
        tree.column(col["key"], width=col.get("width", 110),
                    anchor=col.get("anchor", "e"), stretch=col.get("stretch", False),
                    minwidth=col.get("minwidth", 60))
    vsb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    hsb = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
    tree.grid(row=0, column=0, sticky="nsew")
    vsb.grid(row=0, column=1, sticky="ns")
    hsb.grid(row=1, column=0, sticky="ew")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    return frame, tree


class SortableTree(ttk.Frame):
    """جدول با هدرهای قابل کلیک برای مرتب‌سازی و نگه‌داشتن دادهٔ خام هر سطر."""

    def __init__(self, parent, columns: List[Dict[str, Any]], height: int = 12,
                 on_double: Optional[Callable[[Dict[str, Any]], None]] = None,
                 on_select: Optional[Callable[[Dict[str, Any]], None]] = None,
                 selectmode: str = "browse"):
        super().__init__(parent, style="Card.TFrame")
        self.columns = columns
        self._raw: Dict[str, Dict[str, Any]] = {}
        self._on_double = on_double
        self._on_select = on_select
        self._sort_key: Optional[str] = None
        self._sort_desc = False
        self._rows: List[Dict[str, Any]] = []

        container, self.tree = make_scroll_tree(self, columns, height=height,
                                                selectmode=selectmode)
        container.pack(fill="both", expand=True)
        self.container = container
        for col in columns:
            key = col["key"]
            if col.get("sortable", True):
                self.tree.heading(key, command=lambda k=key: self.sort_by(k))
        self.tree.bind("<Double-1>", self._handle_double)
        self.tree.bind("<<TreeviewSelect>>", self._handle_select)

    # ---------------------------------------------------------- داده‌ها
    def set_rows(self, rows: List[Dict[str, Any]]):
        """rows: هر سطر یک دیکشنری با کلیدهای ستون‌ها + '__iid' و '__tags' اختیاری."""
        self._rows = list(rows)
        self._render()

    def _render(self):
        selected = self.selected()
        selected_iid = selected.get("__iid") if selected else None
        self.tree.delete(*self.tree.get_children())
        self._raw = {}
        for index, row in enumerate(self._rows):
            iid = str(row.get("__iid", index))
            values = [row.get(col["key"], "") for col in self.columns]
            tags = tuple(row.get("__tags", ()))
            self.tree.insert("", "end", iid=iid, values=values, tags=tags)
            self._raw[iid] = row
        self._apply_sort()
        if selected_iid is not None and str(selected_iid) in self._raw:
            self.tree.selection_set(str(selected_iid))

    def sort_by(self, key: str, desc: Optional[bool] = None):
        if desc is None:
            if self._sort_key == key:
                self._sort_desc = not self._sort_desc
            else:
                self._sort_desc = False
        else:
            self._sort_desc = desc
        self._sort_key = key
        self._apply_sort()

    def _apply_sort(self):
        key = self._sort_key
        if not key:
            return
        col = next((c for c in self.columns if c["key"] == key), None)
        if not col:
            return
        sort_field = col.get("sort", key)
        numeric = col.get("numeric", False)

        def sort_key(row: Dict[str, Any]):
            value = row.get(sort_field if sort_field in row else key, "")
            if numeric:
                try:
                    return float(value)
                except (TypeError, ValueError):
                    return float("-inf")
            return str(value)

        ordered = sorted(self._rows, key=sort_key, reverse=self._sort_desc)
        self._rows = ordered
        for index, row in enumerate(ordered):
            iid = str(row.get("__iid", index))
            self.tree.move(iid, "", index)
        # نشانگر مرتب‌سازی روی هدر
        for col_def in self.columns:
            base = col_def["title"]
            if col_def["key"] == key:
                base = f"{base} {'▼' if self._sort_desc else '▲'}"
            self.tree.heading(col_def["key"], text=base)

    # ---------------------------------------------------------- رخدادها
    def _handle_double(self, _event=None):
        row = self.selected()
        if row and self._on_double:
            self._on_double(row)

    def _handle_select(self, _event=None):
        row = self.selected()
        if row and self._on_select:
            self._on_select(row)

    def selected(self) -> Optional[Dict[str, Any]]:
        sel = self.tree.selection()
        if not sel:
            return None
        return self._raw.get(sel[0])

    def select_first(self):
        children = self.tree.get_children()
        if children:
            self.tree.selection_set(children[0])
            self.tree.focus(children[0])

    def row_count(self) -> int:
        return len(self.tree.get_children())

    def clear(self):
        self._rows = []
        self._render()


# ------------------------------------------------------------------ تقویم

class CalendarPopup(tk.Toplevel):
    """تقویم کوچک شمسی برای انتخاب سریع تاریخ."""

    def __init__(self, parent, on_pick, jy=None, jm=None):
        super().__init__(parent)
        self.on_pick = on_pick
        self.overrideredirect(True)
        self.configure(bg=COLORS["line"])
        self.transient(parent.winfo_toplevel())
        jy_today, jm_today, jd_today = jalali.today()
        self.jy = jy or jy_today
        self.jm = jm or jm_today
        self.selected = (jy_today, jm_today, jd_today)

        outer = tk.Frame(self, bg=COLORS["card"], bd=0)
        outer.pack(fill="both", expand=True, padx=1, pady=1)

        header = tk.Frame(outer, bg=COLORS["card"])
        header.pack(fill="x", padx=6, pady=(6, 2))
        self.next_btn = ttk.Button(header, text="›", width=3, command=lambda: self._shift(1))
        self.next_btn.pack(side="right")
        self.month_label = ttk.Label(header, text="", style="CardTitle.TLabel")
        self.month_label.pack(side="right", expand=True, padx=8)
        self.prev_btn = ttk.Button(header, text="‹", width=3, command=lambda: self._shift(-1))
        self.prev_btn.pack(side="right")

        self.grid_frame = tk.Frame(outer, bg=COLORS["card"])
        self.grid_frame.pack(padx=6, pady=2)

        footer = tk.Frame(outer, bg=COLORS["card"])
        footer.pack(fill="x", padx=6, pady=(2, 6))
        ttk.Button(footer, text="امروز", width=8,
                   command=self._pick_today).pack(side="right")
        ttk.Button(footer, text="بستن", width=6, command=self.destroy).pack(side="right", padx=4)

        self._build()
        self.bind("<Escape>", lambda e: self.destroy())

    def _shift(self, delta: int):
        self.jy, self.jm = jalali.add_months(self.jy, self.jm, delta)
        self._build()

    def _build(self):
        for child in self.grid_frame.winfo_children():
            child.destroy()
        self.month_label.configure(text=f"{jalali.month_name(self.jm)} {self.jy}")
        for col, name in enumerate(jalali.WEEKDAYS):
            tk.Label(self.grid_frame, text=name[0], bg=COLORS["card"], width=4,
                     fg=COLORS["muted"], font=fonts()["small"]).grid(row=0, column=col,
                                                                     padx=1, pady=1)
        length = jalali.month_length(self.jy, self.jm)
        first_wd = jalali.weekday(self.jy, self.jm, 1)
        today = jalali.today()
        row = 1
        col = first_wd
        for day in range(1, length + 1):
            is_today = (self.jy, self.jm, day) == today
            bg = COLORS["primary_soft"] if is_today else COLORS["card"]
            btn = tk.Button(self.grid_frame, text=str(day), width=3, bd=0,
                            bg=bg, activebackground=COLORS["sel"], relief="flat",
                            font=fonts()["small"],
                            command=lambda d=day: self._pick(d))
            btn.grid(row=row, column=col, padx=1, pady=1)
            col += 1
            if col > 6:
                col = 0
                row += 1

    def _pick(self, day: int):
        self.selected = (self.jy, self.jm, day)
        self.on_pick(*self.selected)
        self.destroy()

    def _pick_today(self):
        jy, jm, jd = jalali.today()
        self.selected = (jy, jm, jd)
        self.on_pick(jy, jm, jd)
        self.destroy()


class DateEntry(ttk.Frame):
    """ورودی تاریخ شمسی با تقویم بازشو (ویندوز: تایپ 1405/07/22 هم قبول است)."""

    def __init__(self, parent, allow_empty: bool = False, width: int = 12,
                 on_change: Optional[Callable[[], None]] = None,
                 on_enter: Optional[Callable[[], None]] = None):
        super().__init__(parent, style="Card.TFrame")
        self.allow_empty = allow_empty
        self.on_change = on_change
        self.on_enter = on_enter
        self.var = tk.StringVar()
        self.entry = tk.Entry(self, textvariable=self.var, width=width, justify="center",
                              font=fonts()["base"], bd=1, relief="solid",
                              highlightthickness=1, highlightbackground=COLORS["line"],
                              highlightcolor=COLORS["primary"], bg="white")
        self.entry.pack(side="right", fill="x", expand=True)
        self.btn = ttk.Button(self, text="📅", width=3, command=self.open_calendar)
        self.btn.pack(side="right", padx=(4, 0))
        # Enter داخل کادر تاریخ، همان کار دکمهٔ جست‌وجو/نمایش را می‌کند؛ کاربر
        # بعد از تایپ تاریخ لازم نیست ماوس را به دکمه برساند.
        self.entry.bind("<Return>", self._enter)
        self._popup: Optional[tk.Toplevel] = None
        self.var.trace_add("write", lambda *_: self._check())
        self.set_today()

    # ---------------------------------------------------------- API
    def set_today(self):
        jy, jm, jd = jalali.today()
        self.set(jy, jm, jd)

    def set(self, jy: int, jm: int, jd: int):
        self.var.set(jalali.format_j(jy, jm, jd))

    def clear(self):
        self.var.set("")

    def get(self) -> Optional[tuple]:
        text = self.var.get().strip()
        if not text:
            return None
        return jalali.parse_j(text)

    def is_valid(self) -> bool:
        if not self.var.get().strip():
            return self.allow_empty
        return self.get() is not None

    def _check(self):
        ok = self.is_valid()
        self.entry.configure(highlightbackground=COLORS["line"] if ok else COLORS["bad"])
        if self.on_change:
            self.on_change()

    def _enter(self, _event=None):
        if self.on_enter:
            self.on_enter()
            return "break"
        return None

    def open_calendar(self):
        # کلیک دوباره روی آیکن تقویم، تقویم باز را می‌بندد (وگرنه هر کلیک
        # یک پنجرهٔ تازه روی قبلی باز می‌کرد).
        if self._popup is not None and self._popup.winfo_exists():
            self._popup.destroy()
            self._popup = None
            return
        current = self.get() or jalali.today()
        popup = CalendarPopup(self, on_pick=self._picked, jy=current[0], jm=current[1])
        popup.update_idletasks()
        popup_w, popup_h = popup.winfo_width(), popup.winfo_height()
        x = self.winfo_rootx() + max(self.winfo_width() - popup_w, 0)
        y = self.winfo_rooty() + self.winfo_height() + 2
        # اگر زیر کادر جا نیست، بالای آن باز شود؛ و هیچ‌وقت بیرون صفحه نرود.
        if y + popup_h > self.winfo_screenheight():
            y = self.winfo_rooty() - popup_h - 2
        x = min(max(x, 0), max(self.winfo_screenwidth() - popup_w, 0))
        y = min(max(y, 0), max(self.winfo_screenheight() - popup_h, 0))
        popup.geometry(f"+{int(x)}+{int(y)}")
        # روی ویندوز، پنجرهٔ overrideredirect تا وقتی صریحاً بالا نیاید،
        # با اینکه Tk آن را mapped می‌داند، دیده نمی‌شود (مخصوصاً وقتی داخل
        # یک پنجرهٔ مودال با grab_set باز شود). اول geometry را پردازش کن،
        # بعد lift؛ اگر lift قبل از update باشد، تقویم به گوشهٔ (0,0) می‌پرد.
        popup.update()
        popup.lift()
        # اگر پنجرهٔ مودالی که تقویم داخلش باز شده خودش topmost باشد (یا
        # ویندوز پنجره‌های overrideredirect را پایین نگه دارد)، فقط lift کافی
        # نیست و تقویم پشت پنجره می‌ماند. topmost آن را قطعاً روی صفحه می‌آورد؛
        # بعد از انتخاب روز یا بستن، همان‌جا destroy می‌شود.
        popup.attributes("-topmost", True)
        popup.focus_set()
        self._popup = popup

    def _picked(self, jy, jm, jd):
        self.set(jy, jm, jd)
        if self.on_change:
            self.on_change()


# ------------------------------------------------------------------ انتخاب کالا

class ProductPicker(ttk.Frame):
    """ورودی نام کالا با فهرست پیشنهاد زنده.

    - تایپ «کلگی» → همهٔ کلگی‌ها
    - تایپ «25 وات» → همهٔ ۲۵ وات‌ها (حتی اگر «25W» نوشته شده باشد)
    - اگر کالای تازه‌ای باشد، گزینهٔ «ایجاد کالای جدید» نشان داده می‌شود
    """

    def __init__(self, parent, store, fmt, on_pick=None, on_new=None,
                 allow_new: bool = False, width: int = 40, height: int = POPUP_MAX_ROWS,
                 on_change=None, on_enter=None,
                 extra_text: Optional[Callable[[Dict[str, Any]], str]] = None):
        super().__init__(parent, style="Card.TFrame")
        self.store = store
        self.fmt = fmt
        self.on_pick = on_pick
        self.on_new = on_new
        self.on_change = on_change
        self.on_enter = on_enter
        self.extra_text = extra_text
        self.allow_new = allow_new
        self.max_rows = height
        self.selected: Optional[Dict[str, Any]] = None
        self.matches: List[Dict[str, Any]] = []
        self._popup = None
        self._tree = None
        self._timer = None
        self._new_iid = "__new__"
        _SUGGESTION_PICKERS.add(self)

        self.entry = tk.Entry(self, width=width, justify="right", font=fonts()["base"],
                              bd=1, relief="solid", highlightthickness=1,
                              highlightbackground=COLORS["line"],
                              highlightcolor=COLORS["primary"], bg="white")
        self.entry.pack(fill="x", ipady=4)
        self.entry.bind("<KeyRelease>", self._on_key_release)
        self.entry.bind("<Down>", self._focus_popup)
        self.entry.bind("<Return>", self._on_return)
        self.entry.bind("<KP_Enter>", self._on_return)
        self.entry.bind("<Escape>", lambda e: self._hide())
        self.entry.bind("<FocusIn>", lambda e: self._schedule())
        self.entry.bind("<FocusOut>", lambda e: self.after(150, self._hide_if_unfocused))
        self.bind("<Destroy>", self._on_destroy)
        # وقتی صفحه پنهان می‌شود، فهرست باز هم باید بسته شود.
        self.bind("<Unmap>", lambda e: self._hide(), add="+")

    # ---------------------------------------------------------- API عمومی
    def text(self) -> str:
        return self.entry.get().strip()

    def set_product(self, product: Optional[Dict[str, Any]], notify: bool = True):
        self._hide()
        if not product:
            self.selected = None
            self.entry.delete(0, "end")
            return
        self.selected = product
        self.entry.delete(0, "end")
        self.entry.insert(0, product["name"])
        self._mark_ok(True)
        if notify and self.on_pick:
            self.on_pick(product)

    def clear(self, keep_focus: bool = True):
        self._hide()
        self.selected = None
        self.entry.delete(0, "end")
        self.matches = []
        if keep_focus:
            self.entry.focus_set()

    def focus_input(self):
        self.entry.focus_set()

    def refresh_selection(self):
        """بعد از تغییر موجودی/قیمت، اطلاعات کالای انتخاب‌شده را تازه کن."""
        if self.selected:
            fresh = self.store.product(int(self.selected["id"]))
            if fresh:
                self.selected = fresh

    # ---------------------------------------------------------- جست‌وجو
    def _on_key_release(self, event):
        if event.keysym in ("Up", "Down", "Return", "KP_Enter", "Escape", "Tab",
                            "ISO_Left_Tab", "Shift_L", "Shift_R", "Control_L",
                            "Control_R", "Alt_L", "Alt_R"):
            return
        self._schedule()

    def _schedule(self):
        if self._timer:
            try:
                self.after_cancel(self._timer)
            except Exception:
                pass
        self._timer = self.after(120, self._run_search)

    def _run_search(self):
        self._timer = None
        text = self.text()
        if not text:
            self.selected = None
            self._mark_ok(True)
            self._hide()
            if self.on_change:
                self.on_change(None)
            return
        self.matches = self.store.search(text, limit=30)
        exact = self.store.find_product(text)
        self.selected = exact
        self._mark_ok(True)
        if self.on_change:
            self.on_change(self.selected)
        self._show_popup(text, exact)

    # ---------------------------------------------------------- پنجرهٔ پیشنهاد
    def _ensure_popup(self):
        if self._popup and self._popup.winfo_exists():
            return
        self._popup = tk.Toplevel(self)
        self._popup.overrideredirect(True)
        self._popup.configure(bg=COLORS["primary"])
        self._popup.transient(self.winfo_toplevel())
        holder = tk.Frame(self._popup, bg=COLORS["card"])
        holder.pack(fill="both", expand=True, padx=1, pady=1)
        columns = ("name", "brand", "stock", "price")
        self._tree = ttk.Treeview(holder, columns=columns, show="headings",
                                  height=self.max_rows, selectmode="browse")
        self._tree.heading("name", text="کالا", anchor="e")
        self._tree.heading("brand", text="برند / دسته", anchor="e")
        self._tree.heading("stock", text="موجودی", anchor="center")
        self._tree.heading("price", text="آخرین خرید", anchor="e")
        self._tree.column("name", width=250, anchor="e", stretch=False)
        self._tree.column("brand", width=140, anchor="e", stretch=False)
        self._tree.column("stock", width=70, anchor="center", stretch=False)
        self._tree.column("price", width=110, anchor="e", stretch=False)
        self._tree.tag_configure("new", background="#eafaf1", foreground=COLORS["ok"])
        self._tree.tag_configure("exact", background=COLORS["primary_soft"])
        self._tree.pack(fill="both", expand=True)
        hint = tk.Label(holder, bg=COLORS["card"], fg=COLORS["muted"], anchor="e",
                        font=fonts()["small"],
                        text="Enter = انتخاب ٭ ↓ = رفتن به فهرست ٭ Esc = بستن")
        hint.pack(fill="x", padx=6, pady=(0, 4))
        self._tree.bind("<Return>", self._pick_current)
        self._tree.bind("<KP_Enter>", self._pick_current)
        self._tree.bind("<ButtonRelease-1>", self._pick_current)
        self._tree.bind("<Double-1>", self._pick_current)
        self._tree.bind("<Escape>", lambda e: self._hide())
        self._tree.bind("<FocusOut>", lambda e: self.after(150, self._hide_if_unfocused))
        self._tree.bind("<Up>", self._leave_popup)

    def _show_popup(self, text: str, exact: Optional[Dict[str, Any]]):
        matches = self.matches
        show_new = self.allow_new and not exact
        if not matches and not show_new:
            self._hide()
            return
        self._ensure_popup()
        tree = self._tree
        tree.delete(*tree.get_children())
        rows = matches[: self.max_rows]
        for match in rows:
            product = match["product"]
            extra = ""
            if self.extra_text:
                try:
                    extra = self.extra_text(product)
                except Exception:
                    extra = ""
            brand = product["brand"] or product["category"] or extra or "—"
            tags = ("exact",) if match["exact"] else ()
            tree.insert("", "end", iid=str(product["id"]),
                        values=(product["name"], brand,
                                self.fmt.qty(product["stock"]),
                                self.fmt.money(product["last_buy_price"])),
                        tags=tags)
        if show_new:
            tree.insert("", "end", iid=self._new_iid,
                        values=(f"➕ کالای جدید: {text}", "ثبت خودکار در انبار", "", ""),
                        tags=("new",))
        self._position()
        self._popup.deiconify()
        self._popup.lift()
        if rows or show_new:
            first = tree.get_children()[0]
            tree.selection_set(first)
            tree.focus(first)

    def _position(self):
        try:
            width = max(self.entry.winfo_width(), 620)
            x = self.entry.winfo_rootx() + self.entry.winfo_width() - width
            y = self.entry.winfo_rooty() + self.entry.winfo_height() + 2
            rows = min(max(len(self._tree.get_children()), 2), self.max_rows)
            height = 34 + rows * 29
            self._popup.geometry(f"{int(width)}x{int(height)}+{int(max(x, 0))}+{int(y)}")
        except tk.TclError:
            pass

    def _hide(self):
        if self._popup and self._popup.winfo_exists():
            self._popup.withdraw()

    def _hide_if_unfocused(self):
        if not self._popup or not self._popup.winfo_exists() or not self.winfo_exists():
            return
        try:
            focused = self.focus_get()
        except (KeyError, tk.TclError):
            focused = None
        if focused is None:
            self._hide()
            return
        path = str(focused)
        if path.startswith(str(self._tree)) or path.startswith(str(self.entry)) or \
                path.startswith(str(self._popup)):
            return
        self._hide()

    def _focus_popup(self, _event=None):
        if self._popup and self._popup.winfo_exists() and self._popup.winfo_viewable():
            self._tree.focus_set()
            if not self._tree.selection() and self._tree.get_children():
                first = self._tree.get_children()[0]
                self._tree.selection_set(first)
            return "break"
        self._run_search()
        return None

    def _leave_popup(self, _event=None):
        self.entry.focus_set()
        return "break"

    def _pick_current(self, _event=None):
        if not self._tree:
            return
        sel = self._tree.selection()
        if not sel:
            return
        iid = sel[0]
        self._accept(iid)

    def _accept(self, iid: str):
        if iid == self._new_iid:
            text = self.text()
            self._hide()
            if self.on_new:
                self.on_new(text)
            return
        product = self.store.product(int(iid))
        if not product:
            return
        self.set_product(product)
        self._hide()

    # ---------------------------------------------------------- کلیدها
    def _on_return(self, _event=None):
        if self._popup and self._popup.winfo_exists() and self._popup.winfo_viewable():
            sel = self._tree.selection()
            if sel:
                self._accept(sel[0])
                if self.on_enter:
                    self.on_enter()
                return "break"
        text = self.text()
        if not text:
            return "break"
        if self.selected:
            if self.on_pick:
                self.on_pick(self.selected)
        elif self.matches:
            product = self.matches[0]["product"]
            self.set_product(product)
        elif self.allow_new and self.on_new:
            self._hide()
            self.on_new(text)
        if self.on_enter:
            self.on_enter()
        return "break"

    def _mark_ok(self, ok: bool):
        self.entry.configure(highlightbackground=COLORS["line"] if ok else COLORS["bad"])

    def _on_destroy(self, _event=None):
        if self._popup and self._popup.winfo_exists():
            try:
                self._popup.destroy()
            except tk.TclError:
                pass


# ------------------------------------------------------------------ انتخاب طرف حساب

class PartyPicker(ttk.Frame):
    """ورودی نام مشتری/تأمین‌کننده با فهرست پیشنهاد زنده.

    با نوشتن بخشی از نام (مثلاً «رضا»)، همهٔ مشتریانی که نامشان با آن می‌خواند —
    همراه با ماندهٔ حسابشان — باز می‌شوند؛ با انتخاب هر سطر، نام دقیق همان مشتری
    در فاکتور می‌نشیند تا فاکتور به حساب همان حساب اضافه شود، نه یک نام تازه.
    """

    def __init__(self, parent, store, fmt, kind: Optional[str] = None, width: int = 30,
                 on_pick: Optional[Callable[[Dict[str, Any]], None]] = None,
                 on_change: Optional[Callable[[Optional[Dict[str, Any]]], None]] = None,
                 allow_free: bool = True, show_all: bool = False):
        super().__init__(parent, style="Card.TFrame")
        self.store = store
        self.fmt = fmt
        self.kind = kind
        self.on_pick = on_pick
        self.on_change = on_change
        self.allow_free = allow_free
        self.show_all = bool(show_all)
        self.selected: Optional[Dict[str, Any]] = None
        self.matches: List[Dict[str, Any]] = []
        self._rows: Optional[List[Dict[str, Any]]] = None
        self._popup = None
        self._tree = None
        self._timer = None
        _SUGGESTION_PICKERS.add(self)

        self.entry = tk.Entry(self, width=width, justify="right", font=fonts()["base"],
                              bd=1, relief="solid", highlightthickness=1,
                              highlightbackground=COLORS["line"],
                              highlightcolor=COLORS["primary"], bg="white")
        self.entry.pack(fill="x", ipady=3)
        self.entry.bind("<KeyRelease>", self._on_key_release)
        self.entry.bind("<Down>", self._focus_popup)
        self.entry.bind("<Return>", self._on_return)
        self.entry.bind("<KP_Enter>", self._on_return)
        self.entry.bind("<Escape>", lambda e: self._hide())
        self.entry.bind("<FocusIn>", lambda e: self._schedule())
        self.entry.bind("<FocusOut>", lambda e: self.after(150, self._hide_if_unfocused))
        self.bind("<Destroy>", self._on_destroy)
        # وقتی صفحه پنهان می‌شود، فهرست باز هم باید بسته شود.
        self.bind("<Unmap>", lambda e: self._hide(), add="+")

    # ---------------------------------------------------------- API عمومی
    def text(self) -> str:
        return self.entry.get().strip()

    def set_name(self, name: str, notify: bool = False):
        self._hide()
        name = str(name or "")
        self.entry.delete(0, "end")
        if name:
            self.entry.insert(0, name)
        self.selected = self._exact_row(name) if name else None
        if notify and self.on_pick and self.selected:
            self.on_pick(self.selected)

    def clear(self, keep_focus: bool = False):
        self._hide()
        self.selected = None
        self.matches = []
        self.entry.delete(0, "end")
        if keep_focus:
            self.entry.focus_set()

    def focus_input(self):
        self.entry.focus_set()

    def balance(self) -> int:
        """ماندهٔ طرف حساب انتخاب‌شده (مثبت = از او طلب داریم)."""
        row = self.selected or self._exact_row(self.text())
        return int(row.get("balance") or 0) if row else 0

    # ---------------------------------------------------------- جست‌وجو
    def _all_rows(self) -> List[Dict[str, Any]]:
        if self._rows is None:
            self._rows = self.store.party_balances(kind=self.kind)
        return self._rows

    def reload(self):
        """فهرست و ردیف انتخاب‌شده را با مانده‌های تازه بازخوانی می‌کند.

        فقط خالی‌کردن حافظه کافی نیست: خودِ ``selected`` یک دیکشنری قدیمی بود و
        راهنمای بالای فرم پس از دریافت/پرداخت، ماندهٔ قبلی را نشان می‌داد.
        """
        name = (self.selected or {}).get("name") or self.text()
        self._rows = None
        self.selected = self._exact_row(name) if name else None

    def _exact_row(self, name: str) -> Optional[Dict[str, Any]]:
        from ..core.ptext import normalize

        needle = normalize(name)
        if not needle:
            return None
        for row in self._all_rows():
            if normalize(row.get("name") or "") == needle:
                return row
        return None

    def _on_key_release(self, event):
        if event.keysym in ("Up", "Down", "Return", "KP_Enter", "Escape", "Tab",
                            "ISO_Left_Tab", "Shift_L", "Shift_R", "Control_L",
                            "Control_R", "Alt_L", "Alt_R"):
            return
        self._schedule()

    def _schedule(self):
        if self._timer:
            try:
                self.after_cancel(self._timer)
            except Exception:
                pass
        self._timer = self.after(120, self._run_search)

    def _run_search(self):
        from ..core.search import search_parties

        self._timer = None
        text = self.text()
        exact = self._exact_row(text) if text else None
        self.selected = exact
        if not text:
            if self.show_all:
                # در فرم خدمات/هزینه، با کلیک روی کادر همهٔ مشتریان و
                # تأمین‌کنندگان باز می‌شوند تا از بین آن‌ها انتخاب شود.
                self.matches = [{"party": row, "exact": False}
                                for row in self._all_rows()[:30]]
                self._show_popup(text, None)
            else:
                self.matches = []
                self._hide()
            if self.on_change:
                self.on_change(None)
            return
        self.matches = search_parties(self._all_rows(), text, limit=30)
        if self.on_change:
            self.on_change(exact)
        self._show_popup(text, exact)

    # ---------------------------------------------------------- پنجرهٔ پیشنهاد
    def _ensure_popup(self):
        if self._popup and self._popup.winfo_exists():
            return
        self._popup = tk.Toplevel(self)
        self._popup.overrideredirect(True)
        self._popup.configure(bg=COLORS["primary"])
        self._popup.transient(self.winfo_toplevel())
        holder = tk.Frame(self._popup, bg=COLORS["card"])
        holder.pack(fill="both", expand=True, padx=1, pady=1)
        columns = ("name", "kind", "phone", "balance")
        self._tree = ttk.Treeview(holder, columns=columns, show="headings", height=8,
                                  selectmode="browse")
        self._tree.heading("name", text="نام طرف حساب", anchor="e")
        self._tree.heading("kind", text="نوع", anchor="center")
        self._tree.heading("phone", text="تلفن", anchor="center")
        self._tree.heading("balance", text="مانده (مثبت = طلب ما)", anchor="center")
        self._tree.column("name", width=240, anchor="e", stretch=False)
        self._tree.column("kind", width=110, anchor="center", stretch=False)
        self._tree.column("phone", width=110, anchor="center", stretch=False)
        self._tree.column("balance", width=160, anchor="center", stretch=False)
        self._tree.tag_configure("exact", background=COLORS["primary_soft"])
        self._tree.pack(fill="both", expand=True)
        tk.Label(holder, bg=COLORS["card"], fg=COLORS["muted"], anchor="e",
                 font=fonts()["small"],
                 text="Enter = انتخاب ٭ ↓ = رفتن به فهرست ٭ Esc = بستن").pack(
            fill="x", padx=6, pady=(0, 4))
        self._tree.bind("<Return>", self._pick_current)
        self._tree.bind("<KP_Enter>", self._pick_current)
        self._tree.bind("<ButtonRelease-1>", self._pick_current)
        self._tree.bind("<Escape>", lambda e: self._hide())
        self._tree.bind("<FocusOut>", lambda e: self.after(150, self._hide_if_unfocused))
        self._tree.bind("<Up>", self._leave_popup)

    def _show_popup(self, text: str, exact: Optional[Dict[str, Any]]):
        if not self.matches:
            self._hide()
            return
        self._ensure_popup()
        tree = self._tree
        tree.delete(*tree.get_children())
        for match in self.matches[:12]:
            row = match["party"]
            balance = int(row.get("balance") or 0)
            tree.insert("", "end", iid=str(row["norm"]),
                        values=(row.get("name") or "", row.get("kind_label") or "",
                                row.get("phone") or "—",
                                self.fmt.signed_money(balance)),
                        tags=("exact",) if match["exact"] else ())
        self._position()
        self._popup.deiconify()
        self._popup.lift()
        first = tree.get_children()[0]
        tree.selection_set(first)
        tree.focus(first)

    def _position(self):
        try:
            width = max(self.entry.winfo_width(), 620)
            x = self.entry.winfo_rootx() + self.entry.winfo_width() - width
            y = self.entry.winfo_rooty() + self.entry.winfo_height() + 2
            rows = min(max(len(self._tree.get_children()), 2), 12)
            height = 34 + rows * 29
            self._popup.geometry(f"{int(width)}x{int(height)}+{int(max(x, 0))}+{int(y)}")
        except tk.TclError:
            pass

    def _hide(self):
        if self._popup and self._popup.winfo_exists():
            self._popup.withdraw()

    def _hide_if_unfocused(self):
        if not self._popup or not self._popup.winfo_exists() or not self.winfo_exists():
            return
        try:
            focused = self.focus_get()
        except (KeyError, tk.TclError):
            focused = None
        if focused is None:
            return
        path = str(focused)
        if path.startswith(str(self._tree)) or path.startswith(str(self.entry)) or \
                path.startswith(str(self._popup)):
            return
        self._hide()

    def _focus_popup(self, _event=None):
        if self._popup and self._popup.winfo_exists() and self._popup.winfo_viewable():
            self._tree.focus_set()
            return "break"
        self._run_search()
        return None

    def _leave_popup(self, _event=None):
        self.entry.focus_set()
        return "break"

    def _pick_current(self, _event=None):
        if not self._tree:
            return
        sel = self._tree.selection()
        if not sel:
            return
        self._accept(sel[0])

    def _accept(self, iid: str):
        for row in self._all_rows():
            if str(row.get("norm")) == str(iid):
                self.selected = row
                self.entry.delete(0, "end")
                self.entry.insert(0, row.get("name") or "")
                self._hide()
                if self.on_change:
                    self.on_change(row)
                if self.on_pick:
                    self.on_pick(row)
                return
        self._hide()

    def _on_return(self, _event=None):
        if self._popup and self._popup.winfo_exists() and self._popup.winfo_viewable():
            sel = self._tree.selection()
            if sel:
                self._accept(sel[0])
                return "break"
        text = self.text()
        if text:
            exact = self._exact_row(text)
            if exact:
                self.selected = exact
                if self.on_pick:
                    self.on_pick(exact)
            elif self.matches:
                self._accept(str(self.matches[0]["party"]["norm"]))
        return "break"

    def _on_destroy(self, _event=None):
        if self._popup and self._popup.winfo_exists():
            try:
                self._popup.destroy()
            except tk.TclError:
                pass


# ------------------------------------------------------------------ ورودی‌ها

class MoneyEntry(tk.Entry):
    """ورودی مبلغ به تومان.

    هنگام تایپ، هر سه رقم از راست یک جداکننده می‌گذارد (3000 → «3,000») تا
    تعداد صفرها اشتباه شمرده نشود. ارقام فارسی، کاما و مقدار چسبانده‌شده هم
    درست خوانده می‌شوند.
    """

    thousands = True

    def __init__(self, parent, value: int = 0, width: int = 14, on_enter=None,
                 thousands: Optional[bool] = None):
        super().__init__(parent, width=width, justify="center", font=fonts()["base"],
                         bd=1, relief="solid", highlightthickness=1,
                         highlightbackground=COLORS["line"],
                         highlightcolor=COLORS["primary"], bg="white")
        self.on_enter = on_enter
        if thousands is not None:
            self.thousands = bool(thousands)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<KeyRelease>", self._on_key_release, add="+")
        self.bind("<Return>", self._on_enter_pressed)
        self.bind("<KP_Enter>", self._on_enter_pressed)
        self.set_value(value)

    # --------------------------------------------------------- جداکنندهٔ رقم
    def _digit_count_right(self) -> int:
        """چند رقم سمت راست نشانگر (cursor) است — برای نگه‌داشتن جایش."""
        try:
            cursor = int(self.index("insert"))
        except (ValueError, TypeError, tk.TclError):
            return 0
        return sum(1 for ch in self.get()[cursor:] if ch.isdigit())

    def _restore_cursor(self, digits_right: int):
        text = self.get()
        if digits_right <= 0:
            self.icursor("end")
            return
        seen = 0
        index = 0
        for pos in range(len(text) - 1, -1, -1):
            if text[pos].isdigit():
                seen += 1
                if seen == digits_right + 1:
                    index = pos + 1
                    break
        while index < len(text) and text[index] in (",", "٬", "\u066c"):
            index += 1
        self.icursor(index)

    def _grouped(self, value: Optional[int]) -> str:
        if value is None:
            return ""
        return format_thousands(value) if self.thousands else str(int(value))

    def _on_key_release(self, event=None):
        """بازچینش رقم‌ها بعد از هر تایپ، بدون جابه‌جا کردن نشانگر."""
        if not self.thousands:
            return
        if event is not None and event.keysym in (
                "Left", "Right", "Up", "Down", "Home", "End", "Tab",
                "Shift_L", "Shift_R", "Control_L", "Control_R", "Escape"):
            return
        raw = self.get()
        if raw.strip() in ("", "-"):
            return
        value = parse_int(raw, None)
        if value is None:
            return
        digits_right = self._digit_count_right()
        text = self._grouped(value)
        if text == raw:
            return
        self.delete(0, "end")
        self.insert(0, text)
        self._restore_cursor(digits_right)

    def _on_enter_pressed(self, _event=None):
        self._on_focus_out()
        if self.on_enter:
            self.on_enter()
        return "break"

    def get_value(self, default: Optional[int] = None) -> Optional[int]:
        return parse_int(self.get(), default)

    def set_value(self, value: Optional[int]):
        self.delete(0, "end")
        if value is None:
            return
        self.insert(0, self._grouped(int(value)))

    def _on_focus_in(self, _event=None):
        # کل عدد انتخاب می‌شود تا تایپ تازه جایگزینش شود (اشتباه صفرها کمتر می‌شود)
        self.selection_range(0, "end")
        self.icursor("end")

    def _on_focus_out(self, _event=None):
        value = self.get_value(0) or 0
        self.delete(0, "end")
        self.insert(0, self._grouped(value))


class QtyEntry(MoneyEntry):
    """ورودی تعداد (بدون جداکنندهٔ هزارگان)."""

    thousands = False

    def __init__(self, parent, value: int = 1, width: int = 8, on_enter=None):
        super().__init__(parent, value=value, width=width, on_enter=on_enter,
                         thousands=False)


# ------------------------------------------------------------------ دیالوگ‌ها

class Dialog(tk.Toplevel):
    """پایهٔ همهٔ پنجره‌های مودال برنامه (فارسی و راست‌چین)."""

    def __init__(self, parent, title: str, width: Optional[int] = None, height: Optional[int] = None):
        super().__init__(parent)
        self.parent = parent
        self.result = None
        self.title(title)
        self.configure(bg=COLORS["card"])
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.body = tk.Frame(self, bg=COLORS["card"], padx=16, pady=14)
        self.body.pack(fill="both", expand=True)
        self.footer = tk.Frame(self, bg=COLORS["card"], padx=16, pady=10)
        self.footer.pack(fill="x")
        ttk.Label(self.body, text=title, style="CardTitle.TLabel").pack(anchor="e",
                                                                       pady=(0, 10))
        # اندازه بعد از چیدن محتوا گذاشته می‌شود؛ اگر فقط عرض داده شده باشد،
        # ارتفاع از روی محتوا حساب می‌شود. (قبلاً geometry("600") خطای Tcl می‌داد
        # و پنجره‌های ویرایش/اصلاح باز نمی‌شدند.)
        self._fixed_width = int(width) if width else 0
        self._fixed_height = int(height) if height else 0
        self._focus_jobs: List[str] = []
        self.bind("<Escape>", lambda e: self.on_cancel())

    def focus_after(self, widget, delay: int = 80) -> None:
        """فوکوس با تأخیر؛ اگر پنجره زودتر بسته شود، کار زمان‌بندی‌شده لغو می‌شود."""
        self._focus_jobs.append(self.after(delay, lambda: safe_focus(widget)))

    def destroy(self):
        for job in self._focus_jobs:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        self._focus_jobs = []
        super().destroy()

    def add_buttons(self, ok_text: str = "ثبت", cancel_text: Optional[str] = "انصراف",
                    danger: bool = False, on_ok=None):
        if cancel_text:
            ttk.Button(self.footer, text=cancel_text,
                       command=self.on_cancel).pack(side="right", padx=(6, 0))
        if ok_text:
            style = "Danger.TButton" if danger else "Primary.TButton"
            ttk.Button(self.footer, text=ok_text, style=style,
                       command=on_ok or self.on_ok).pack(side="right")
        return self

    def show(self, focus_widget=None) -> Any:
        self.update_idletasks()
        if self._fixed_width:
            height = self._fixed_height or self.winfo_reqheight()
            # هیچ پنجره‌ای بلندتر یا پهن‌تر از صفحه باز نشود؛ وگرنه دکمه‌های
            # پایین/کنار (چاپ، ذخیره، بستن) بیرون از نمایشگر می‌مانند و کاربر
            # فکر می‌کند چنین کاری وجود ندارد. این موضوع روی نمایشگرهای کوچک
            # یا وقتی مقیاس ویندوز ۱۲۵٪ است واقعاً رخ می‌داد.
            width = self._fixed_width
            screen_width = self.winfo_screenwidth()
            screen_height = self.winfo_screenheight()
            if screen_width > 360:
                width = min(width, screen_width - 40)
            if screen_height > 320:
                height = min(height, screen_height - 80)
            self.geometry(f"{width}x{height}")
        self._center()
        self.deiconify()
        self.grab_set()
        if focus_widget is not None:
            focus_widget.focus_set()
        self.wait_window(self)
        return self.result

    def _center(self):
        try:
            # geometry() هنوز اعمال نشده و winfo_width() معمولاً ۱ برمی‌گردد؛
            # اگر با همان ۱ وسط‌چین کنیم، پنجرهٔ ۱۱۰۰ پیکسلی به سمت راست
            # می‌پرد و کادرهای تاریخ/دکمه‌هایش بیرون صفحه می‌مانند.
            self.update_idletasks()
            width = self.winfo_width()
            height = self.winfo_height()
            if width <= 1:
                width = self._fixed_width or self.winfo_reqwidth()
            if height <= 1:
                height = self._fixed_height or self.winfo_reqheight()
            parent = self.parent.winfo_toplevel()
            x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - height) // 3
            # هیچ لبه‌ای بیرون نمایشگر نماند (راست/چپ/بالا/پایین).
            screen_w = self.winfo_screenwidth()
            screen_h = self.winfo_screenheight()
            x = min(max(x, 0), max(screen_w - width, 0))
            y = min(max(y, 0), max(screen_h - height, 0))
            self.geometry(f"+{x}+{y}")
        except tk.TclError:
            pass

    def on_ok(self):
        self.result = True
        self.destroy()

    def on_cancel(self):
        self.result = None
        self.destroy()


def info(parent, title: str, message: str, ok_text: str = "باشه"):
    dlg = Dialog(parent, title)
    ttk.Label(dlg.body, text=message, style="Card.TLabel", justify="right",
              wraplength=460).pack(anchor="e", fill="x")
    dlg.add_buttons(ok_text=ok_text, cancel_text=None)
    dlg.show()


def error(parent, title: str, message: str):
    info(parent, title, message, ok_text="متوجه شدم")


def warn(parent, title: str, message: str):
    info(parent, title, message, ok_text="باشه")


def confirm(parent, title: str, message: str, ok_text: str = "بله، انجام بده",
            danger: bool = False) -> bool:
    dlg = Dialog(parent, title)
    ttk.Label(dlg.body, text=message, style="Card.TLabel", justify="right",
              wraplength=460).pack(anchor="e", fill="x")
    dlg.add_buttons(ok_text=ok_text, danger=danger)
    return bool(dlg.show())


class LineEditDialog(Dialog):
    """ویرایش یک سطر فاکتور پیش از ثبت (کالا، تعداد و قیمت).

    کاربر می‌تواند اشتباهش را همین‌جا درست کند: کالا را از فهرست بردارد یا نام را
    عوض کند، تعداد و قیمت را اصلاح کند. خروجی: دیکشنری سطر یا None.
    """

    def __init__(self, parent, store, fmt, line: Dict[str, Any], allow_new: bool = False,
                 price_label: str = "قیمت خرید واحد", title: str = "ویرایش سطر فاکتور"):
        super().__init__(parent, title, width=620)
        self.store = store
        self.fmt = fmt
        self.allow_new = allow_new
        self.line = dict(line)
        self.result: Optional[Dict[str, Any]] = None

        body = self.body
        ttk.Label(body, text="کالا:", style="Field.TLabel").pack(anchor="e")
        self.picker = ProductPicker(body, store, fmt, allow_new=allow_new, width=56,
                                    on_change=self._changed)
        self.picker.pack(fill="x", pady=(4, 0))
        product = store.product(int(line["product_id"])) if line.get("product_id") else None
        if product:
            self.picker.set_product(product, notify=False)
        else:
            self.picker.entry.insert(0, line.get("name", ""))

        row = ttk.Frame(body, style="Card.TFrame")
        row.pack(fill="x", pady=(12, 0))
        ttk.Label(row, text="تعداد:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.qty = QtyEntry(row, value=int(line.get("qty") or 1), width=8,
                            on_enter=lambda: self.price.focus_set())
        self.qty.pack(side="right", padx=(0, 16), ipady=3)
        ttk.Label(row, text=price_label + ":", style="Field.TLabel").pack(side="right",
                                                                         padx=(0, 4))
        self.price = MoneyEntry(row, value=int(line.get("unit_price") or 0), width=12,
                                on_enter=lambda: getattr(self, 'sell_price').focus_set() if hasattr(self, 'sell_price') else self._save)
        self.price.pack(side="right", padx=(0, 12), ipady=3)
        if allow_new or line.get('product_id'):
            ttk.Label(row, text="قیمت فروش:", style="Field.TLabel").pack(side="right", padx=(0, 4))
            sell = 0
            if line.get('sell_price') is not None:
                sell = int(line.get('sell_price') or 0)
            elif line.get('product_id'):
                prod = store.product(int(line.get('product_id')))
                if prod:
                    sell = int(prod.get('sell_price') or 0)
            self.sell_price = MoneyEntry(row, value=sell, width=12, on_enter=self._save)
            self.sell_price.pack(side="right", ipady=3)

        self.hint = ttk.Label(body, text="", style="CardMuted.TLabel", justify="right")
        self.hint.pack(anchor="e", fill="x", pady=(10, 0))
        # بعد از آماده شدن همهٔ ویجت‌ها، جست‌وجو اجرا می‌شود تا پیام راهنما پر شود
        self.picker._run_search()
        self._changed(self.picker.selected)

        self.add_buttons(ok_text="💾 ذخیرهٔ سطر", on_ok=self._save,
                         cancel_text="انصراف (سطر دست‌نخورده می‌ماند)")
        self.after(80, self.picker.focus_input)

    def _changed(self, product):
        if product:
            # با انتخاب کالای تازه، قیمت فروش پیشنهادی همان کالا بیاید؛ ولی
            # وقتی همین کالای قبلی دوباره انتخاب شده، مقدار دستیِ کاربر را
            # بازنویسی نکن.
            if (hasattr(self, "sell_price")
                    and int(product["id"]) != int(self.line.get("product_id") or 0)):
                self.sell_price.set_value(int(product.get("sell_price") or 0))
            self.hint.configure(
                text=(f"{product['name']} — موجودی انبار: {self.fmt.qty(product['stock'])} "
                      f"{product['unit']} • میانگین خرید: {self.fmt.money(product['avg_cost'])}"))
        else:
            self.hint.configure(text=self.picker.text())

    def _save(self):
        name = self.picker.text().strip()
        if not name:
            warn(self, "نام کالا خالی است", "نام جنس را بنویسید یا از فهرست انتخاب کنید.")
            self.picker.focus_input()
            return
        qty = self.qty.get_value(0) or 0
        if qty <= 0:
            warn(self, "تعداد نامعتبر", "تعداد باید بزرگ‌تر از صفر باشد.")
            self.qty.focus_set()
            return
        price = self.price.get_value(0) or 0
        if price < 0:
            warn(self, "قیمت نامعتبر", "قیمت نمی‌تواند منفی باشد.")
            return
        product = self.picker.selected or self.store.find_product(name)
        if product is None and not self.allow_new:
            warn(self, "این کالا در انبار نیست",
                 "برای فروش باید کالا در انبار تعریف شده باشد؛ از فهرست پیشنهادها "
                 "انتخاب کنید.")
            self.picker.focus_input()
            return
        self.result = {
            "product_id": int(product["id"]) if product else None,
            "name": product["name"] if product else name,
            "brand": (product["brand"] if product else self.line.get("brand", "")),
            "category": (product["category"] if product else self.line.get("category", "")),
            "qty": qty,
            "unit_price": price,
            "is_new": product is None,
        }
        if hasattr(self, 'sell_price'):
            self.result["sell_price"] = int(self.sell_price.get_value(0) or 0)
        self.destroy()
