"""انیمیشن‌های کوتاه و کم‌مصرف رابط.

Tk نه شفافیت دارد و نه موتور انیمیشن؛ پس همهٔ حرکت‌ها با ``after`` و تغییر
کوچک‌ترین بخش ممکن (رنگ یک برچسب، جای یک شکل روی کانواس) انجام می‌شود. هر
انیمیشن با ۱۶ میلی‌ثانیه فریم (~۶۰ فریم بر ثانیه) شروع می‌شود، ولی اگر پنجره
بسته شود یا انیمیشن دیگری جای آن را بگیرد، بی‌صدا متوقف می‌شود؛ هیچ منبعی
باز نمی‌ماند و رابط کند نمی‌شود.
"""

from __future__ import annotations

import math
import re
import tkinter as tk
from typing import Callable, List, Optional

# فریم‌های انیمیشن. ۱۶ms یعنی ~۶۰ فریم؛ برای تغییر رنگ و جابه‌جایی چند شکل
# کاملاً روان دیده می‌شود و پردازنده را هم درگیر نمی‌کند.
FRAME_MS = 16

_FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_SEPARATORS = "٬،,"
_NUMBER_RE = re.compile(r"([+-]?)([0-9۰-۹][0-9۰-۹٬،,]*)")


# انیمیشن‌های در جریان. هنگام بستن برنامه یک‌جا لغو می‌شوند تا هیچ فریمی روی
# پنجرهٔ بسته‌شده اجرا نشود (و خطای «invalid command name» در کنسول نماند).
_ACTIVE: List["Tween"] = []


def cancel_all() -> None:
    """همهٔ انیمیشن‌های در جریان را متوقف می‌کند."""
    for tween in list(_ACTIVE):
        tween.cancel()


# ------------------------------------------------------------------ نرم‌سازی

def ease_out_cubic(t: float) -> float:
    """شروع سریع، پایان نرم (برای شمارش اعداد و درخشش)."""
    return 1 - (1 - t) ** 3


def ease_in_out(t: float) -> float:
    """نرم در دو سر (برای حرکت‌های رفت‌وبرگشتی)."""
    return 0.5 - 0.5 * math.cos(t * math.pi)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


# --------------------------------------------------------------------- پویا

class Tween:
    """یک مقدار عددی را در مدت مشخص با نرمی از مبدأ به مقصد می‌برد.

    ``on_frame`` در هر فریم مقدار میانی را می‌گیرد و ``on_done`` در پایان
    صدا زده می‌شود. اگر ویجت بین این دو از بین برود، انیمیشن خودش می‌ایستد.
    """

    def __init__(self, widget: tk.Misc, start: float, end: float,
                 duration: int = 420,
                 on_frame: Optional[Callable[[float], None]] = None,
                 on_done: Optional[Callable[[], None]] = None,
                 easing: Callable[[float], float] = ease_out_cubic):
        self.widget = widget
        # فریم‌ها از پنجرهٔ اصلی زمان‌بندی می‌شوند، نه از خود ویجت: اگر ویجت
        # میان انیمیشن بازسازی شود، فریم بعدی روی یک ویجت مرده اجرا نمی‌شود.
        try:
            self._host = widget.winfo_toplevel()
        except (tk.TclError, AttributeError):
            self._host = widget
        self.start = float(start)
        self.end = float(end)
        self.duration = max(int(duration), FRAME_MS)
        self.on_frame = on_frame
        self.on_done = on_done
        self.easing = easing
        self._job: Optional[str] = None
        self._started_at = 0.0
        self.value = self.start

    def start_now(self) -> "Tween":
        if self not in _ACTIVE:
            _ACTIVE.append(self)
        try:
            self._started_at = self._host.tk.call("clock", "milliseconds") / 1000.0
            self._step()
        except tk.TclError:
            pass
        return self

    def cancel(self) -> None:
        try:
            _ACTIVE.remove(self)
        except ValueError:
            pass
        if self._job is None:
            return
        try:
            self._host.after_cancel(self._job)
        except tk.TclError:
            pass
        self._job = None

    def _elapsed(self) -> float:
        now = self._host.tk.call("clock", "milliseconds") / 1000.0
        return max(0.0, (now - self._started_at) * 1000.0)

    def _step(self) -> None:
        self._job = None
        try:
            if not self.widget.winfo_exists():
                return
        except tk.TclError:
            return
        elapsed = self._elapsed()
        ratio = min(1.0, elapsed / self.duration)
        self.value = lerp(self.start, self.end, self.easing(ratio))
        if self.on_frame is not None:
            try:
                self.on_frame(self.value)
            except tk.TclError:
                self.cancel()
                return
        if ratio >= 1.0:
            try:
                _ACTIVE.remove(self)
            except ValueError:
                pass
            if self.on_done is not None:
                try:
                    self.on_done()
                except tk.TclError:
                    pass
            return
        try:
            self._job = self._host.after(FRAME_MS, self._step)
        except tk.TclError:
            self._job = None


# ------------------------------------------------------- شمارش عددی در برچسب

def _digits_to_int(raw: str) -> Optional[int]:
    text = raw.replace("٬", "").replace("،", "").replace(",", "")
    sign = -1 if text.startswith("-") else 1
    text = text.lstrip("+-")
    total = 0
    for ch in text:
        if ch in _FA_DIGITS:
            total = total * 10 + _FA_DIGITS.index(ch)
        elif ch.isdigit():
            total = total * 10 + int(ch)
        else:
            return None
    return sign * total


def _format_like(template: str, value: int) -> str:
    """عدد را با همان ارقام و جداکنندهٔ متن نمونه قالب‌بندی می‌کند."""
    fa = any(ch in _FA_DIGITS for ch in template)
    separator = next((sep for sep in _SEPARATORS if sep in template), "")
    sign = "-" if value < 0 else ("+" if template.lstrip("\u202b \u200c").startswith("+") else "")
    digits = str(abs(int(value)))
    if separator:
        groups = []
        while len(digits) > 3:
            groups.insert(0, digits[-3:])
            digits = digits[:-3]
        groups.insert(0, digits)
        digits = separator.join(groups)
    if fa:
        digits = "".join(_FA_DIGITS[int(ch)] if ch.isdigit() else ch for ch in digits)
    return f"{sign}{digits}"


def number_span(text: str) -> Optional[tuple]:
    """جای «عدد» در یک متن آماده‌شده (برای شمارش فقط همان بخش)."""
    match = _NUMBER_RE.search(text)
    if not match:
        return None
    return match.start(), match.end()


def animate_number_text(label, target: str, duration: int = 520) -> Optional[Tween]:
    """عدد داخل برچسب را از صفر تا مقدار نهایی می‌شمارد.

    ظاهر متن (پیشوند/پسوند، ارقام فارسی، جداکنندهٔ هزارگان) دست‌نخورده می‌ماند؛
    فقط خود عدد تغییر می‌کند. اگر متنی عدد نداشته باشد، کاری نمی‌کند.
    """
    span = number_span(target)
    if span is None:
        return None
    start, end = span
    prefix, suffix = target[:start], target[end:]
    value = _digits_to_int(target[start:end])
    if value is None:
        return None
    span_template = target[start:end]

    def draw(current: float) -> None:
        label.configure(text=f"{prefix}{_format_like(span_template, int(round(current)))}{suffix}")

    return Tween(label, 0.0, float(value), duration=duration,
                 on_frame=draw, on_done=lambda: label.configure(text=target)).start_now()


def cancel_tweens(widget, attribute: str = "_anim_tween") -> None:
    """انیمیشن قبلی همان ویجت را متوقف می‌کند (تا دو انیمیشن روی هم نیفتند)."""
    old = getattr(widget, attribute, None)
    if old is not None:
        old.cancel()
    setattr(widget, attribute, None)


# --------------------------------------------------------------- درخشش نوار

class Shimmer:
    """یک درخشش نرم که آرام روی نوار نئونی سرصفحه جابه‌جا می‌شود.

    روی همان کانواس نوار (که فقط ۳ پیکسل ارتفاع دارد) یک مستطیل روشن‌تر
    حرکت می‌کند؛ نه چیدمان را عوض می‌کند و نه ویجت تازه‌ای می‌سازد. بین دو
    دورهٔ حرکت، انیمیشن کاملاً می‌ایستد تا وقتی پنجره بی‌کار است پردازنده
    درگیر نشود.
    """

    def __init__(self, canvas: tk.Canvas, width_of: Callable[[], int],
                 color: Callable[[], str], height: int = 3,
                 band: int = 160, step_px: int = 14, period_ms: int = 5200,
                 pause_ms: int = 2600):
        self.canvas = canvas
        try:
            self._host = canvas.winfo_toplevel()
        except (tk.TclError, AttributeError):
            self._host = canvas
        self.width_of = width_of
        self.color = color
        self.height = height
        self.band = band
        self.step = step_px
        self.period = period_ms
        self.pause = pause_ms
        self._job: Optional[str] = None
        self._x = 0
        self._item: Optional[int] = None
        self._running = False

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._schedule(self.period)

    def stop(self) -> None:
        self._running = False
        if self._job is not None:
            try:
                self._host.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        self._remove_item()

    def _remove_item(self) -> None:
        if self._item is not None:
            try:
                self.canvas.delete(self._item)
            except tk.TclError:
                pass
            self._item = None

    def _schedule(self, delay: int) -> None:
        try:
            self._job = self._host.after(delay, self._begin_sweep)
        except tk.TclError:
            self._job = None

    def _begin_sweep(self) -> None:
        self._job = None
        if not self._running:
            return
        try:
            if not self.canvas.winfo_exists() or not self.canvas.winfo_ismapped():
                self._schedule(self.pause)
                return
            width = max(self.width_of(), 1)
            self._x = -self.band
            self._item = self.canvas.create_rectangle(
                self._x, 0, self._x + self.band, self.height,
                fill=self.color(), outline="")
        except tk.TclError:
            self._schedule(self.pause)
            return
        self._step()

    def _step(self) -> None:
        self._job = None
        if not self._running or self._item is None:
            return
        try:
            width = max(self.width_of(), 1)
            self._x += self.step
            if self._x > width:
                self._remove_item()
                self._schedule(max(self.pause, self.period - 1800))
                return
            self.canvas.coords(self._item, self._x, 0, self._x + self.band, self.height)
            self._job = self._host.after(40, self._step)
        except tk.TclError:
            self._job = None


# ------------------------------------------------------- ضربان دکمهٔ فعال منو

class Pulse:
    """یک درخشش کوتاه روی دکمهٔ فعال منو پس از تعویض صفحه."""

    def __init__(self, duration: int = 190):
        self.duration = duration
        self._jobs: List[str] = []
        self._target = None

    def play(self, widget, bright_style: str, normal_style: str) -> None:
        self.cancel()
        self._target = widget
        try:
            widget.configure(style=bright_style)

            def settle() -> None:
                try:
                    if widget.winfo_exists() and str(widget.cget("style")) == bright_style:
                        widget.configure(style=normal_style)
                except tk.TclError:
                    pass

            self._jobs.append(widget.after(self.duration, settle))
        except tk.TclError:
            pass

    def cancel(self) -> None:
        for job in self._jobs:
            if job is None:
                continue
            try:
                if self._target is not None:
                    self._target.after_cancel(job)
            except tk.TclError:
                pass
        self._jobs = []
        self._target = None
