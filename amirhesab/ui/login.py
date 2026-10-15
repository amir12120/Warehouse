"""پنجرهٔ ورود با رمز عددی.

اگر برای برنامه رمز گذاشته شده باشد، اول این پنجره می‌آید و تا رمز درست وارد
نشود پنجرهٔ اصلی باز نمی‌شود. رمز با ارقام انگلیسی یا فارسی هر دو کار می‌کند.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Optional

from .. import APP_NAME
from ..core import security
from .theme import COLORS, fonts

MAX_ATTEMPTS = 5
LOCK_SECONDS = 30


class LoginWindow:
    """پنجرهٔ کوچک ورود؛ خروجی run() یعنی «رمز درست بود؟»"""

    def __init__(self, store, reason: str = ""):
        self.store = store
        self.ok = False
        self.attempts = 0
        self.locked_left = 0
        self._lock_job = None

        self.root = tk.Tk()
        self.root.title(f"ورود به {APP_NAME}")
        self.root.configure(bg=COLORS["card"])
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self._cancel)
        self.root.attributes("-topmost", True)

        body = tk.Frame(self.root, bg=COLORS["card"], padx=26, pady=22)
        body.pack(fill="both", expand=True)

        tk.Label(body, text="🔒", bg=COLORS["card"], font=(fonts()["base"][0], 30)
                 ).pack(pady=(0, 6))
        tk.Label(body, text=self.store.shop_name() or APP_NAME, bg=COLORS["card"],
                 fg=COLORS["text"], font=fonts()["title"]).pack()
        tk.Label(body, text="برای دیدن اطلاعات فروشگاه، رمز ورود را وارد کنید",
                 bg=COLORS["card"], fg=COLORS["muted"], font=fonts()["small"]
                 ).pack(pady=(4, 12))

        self.entry = tk.Entry(body, justify="center", show="●", font=(fonts()["base"][0], 22),
                              width=12, bd=1, relief="solid", highlightthickness=1,
                              highlightbackground=COLORS["line"],
                              highlightcolor=COLORS["primary"], bg="white")
        self.entry.pack(ipady=6)
        self.entry.bind("<Return>", lambda e: self.submit())
        self.entry.bind("<KP_Enter>", lambda e: self.submit())

        pad = tk.Frame(body, bg=COLORS["card"])
        pad.pack(pady=(14, 0))
        keys = [("۷", "7"), ("۸", "8"), ("۹", "9"),
                ("۴", "4"), ("۵", "5"), ("۶", "6"),
                ("۱", "1"), ("۲", "2"), ("۳", "3")]
        for index, (label, _value) in enumerate(keys):
            btn = ttk.Button(pad, text=label, width=4,
                             command=lambda d=_value: self._press(d))
            btn.grid(row=index // 3, column=2 - (index % 3), padx=3, pady=3)
        ttk.Button(pad, text="۰", width=4, command=lambda: self._press("0")
                   ).grid(row=3, column=1, padx=3, pady=3)
        ttk.Button(pad, text="⌫", width=4, command=self._backspace
                   ).grid(row=3, column=2, padx=3, pady=3)
        ttk.Button(pad, text="ورود", width=4, style="Primary.TButton", command=self.submit
                   ).grid(row=3, column=0, padx=3, pady=3)

        self.message = tk.Label(body, text=reason or "", bg=COLORS["card"],
                                fg=COLORS["bad"], font=fonts()["small"], wraplength=330,
                                justify="center")
        self.message.pack(pady=(12, 0))

        links = tk.Frame(body, bg=COLORS["card"])
        links.pack(pady=(8, 0))
        ttk.Button(links, text="رمز را فراموش کردم", command=self._forgot).pack(side="left", padx=4)
        ttk.Button(links, text="بستن برنامه", command=self._cancel).pack(side="left", padx=4)

        self.root.update_idletasks()
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        x = (self.root.winfo_screenwidth() - width) // 2
        y = max((self.root.winfo_screenheight() - height) // 3, 0)
        self.root.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    # ------------------------------------------------------------------ کارها
    def _press(self, digit: str):
        if self.locked_left:
            return
        current = self.entry.get()
        if len(current) < security.MAX_PIN_LENGTH:
            self.entry.delete(0, "end")
            self.entry.insert(0, current + digit)

    def _backspace(self):
        current = self.entry.get()
        self.entry.delete(0, "end")
        self.entry.insert(0, current[:-1])

    def submit(self):
        if self.locked_left:
            return
        pin = security.normalize_pin(self.entry.get())
        if not pin:
            self.message.configure(text="رمز را وارد کنید.", fg=COLORS["bad"])
            return
        if self.store.verify_pin(pin):
            self.ok = True
            self.root.destroy()
            return
        self.attempts += 1
        self.entry.delete(0, "end")
        remaining = MAX_ATTEMPTS - self.attempts
        if remaining <= 0:
            self._start_lock()
            return
        self.message.configure(
            text=f"رمز درست نیست. {remaining} تلاش دیگر مانده است.", fg=COLORS["bad"])

    def _start_lock(self):
        self.locked_left = LOCK_SECONDS
        self._tick_lock()

    def _tick_lock(self):
        if self.locked_left <= 0:
            self.attempts = 0
            self.message.configure(
                text="می‌توانی دوباره رمز را وارد کنی.", fg=COLORS["muted"])
            return
        self.message.configure(
            text=(f"چند بار رمز اشتباه وارد شد. برای امنیت، "
                  f"{self.locked_left} ثانیه صبر کن."), fg=COLORS["bad"])
        self.locked_left -= 1
        self._lock_job = self.root.after(1000, self._tick_lock)

    def _forgot(self):
        self.message.configure(
            text=("اگر رمز را فراموش کرده‌ای، روی همین رایانه این دستور را اجرا کن:\n\n"
                  "AmirHesab.exe --reset-pin\n\n"
                  "یا فایل «بازنشانی-رمز.cmd» را در پوشهٔ برنامه اجرا کن. رمز پاک "
                  "می‌شود و دفعهٔ بعد بدون رمز وارد می‌شوی (اطلاعات فروشگاه پاک "
                  "نمی‌شود)."),
            fg=COLORS["muted"])

    def _cancel(self):
        self.ok = False
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self, timeout_ms: Optional[int] = None) -> bool:
        if timeout_ms:
            self.root.after(timeout_ms, self._cancel)
        self.entry.focus_set()
        self.root.mainloop()
        return bool(self.ok)


def ask_pin(store, reason: str = "") -> bool:
    """اگر رمزی گذاشته شده باشد، پنجرهٔ ورود را نشان بده. True = اجازهٔ ورود."""
    if not store.has_pin():
        return True
    return LoginWindow(store, reason=reason).run()
