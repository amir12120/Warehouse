"""پنجرهٔ ورود با نام کاربری و رمز.

هر کاربر نام کاربری و رمز خودش را دارد. اگر هنوز هیچ حسابی ساخته نشده باشد
(اولین اجرا)، همین پنجره حساب **مدیر اصلی** را می‌سازد؛ مدیر اصلی همهٔ
دسترسی‌ها را دارد و بقیهٔ کاربران به تنظیمات و دیتابیس دسترسی ندارند.

رمزها با PBKDF2-HMAC-SHA256 و نمک تصادفی ذخیره می‌شوند؛ متن رمز هیچ‌وقت در فایل
اطلاعات نوشته نمی‌شود. نام کاربری به حروف بزرگ/کوچک حساس نیست.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, Optional

from .. import APP_NAME
from ..core import security
from ..core.services import StoreError
from .theme import COLORS, fonts

MAX_ATTEMPTS = 5
LOCK_SECONDS = 30


class LoginWindow:
    """پنجرهٔ ورود؛ خروجی run() یعنی «کاربر واردشده» یا None."""

    def __init__(self, store, reason: str = ""):
        self.store = store
        self.user: Optional[Dict[str, Any]] = None
        self.attempts = 0
        self.locked_left = 0
        self.setup = not store.has_users()

        self.root = tk.Tk()
        self.root.title(f"ورود به {APP_NAME}")
        self.root.configure(bg=COLORS["card"])
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self._cancel)
        self.root.attributes("-topmost", True)

        body = tk.Frame(self.root, bg=COLORS["card"], padx=26, pady=22)
        body.pack(fill="both", expand=True)

        tk.Label(body, text="🔐", bg=COLORS["card"],
                 font=(fonts()["base"][0], 28)).pack(pady=(0, 4))
        tk.Label(body, text=store.shop_name() or APP_NAME, bg=COLORS["card"],
                 fg=COLORS["text"], font=fonts()["title"]).pack()
        tk.Label(body,
                 text=("اولین اجرا — حساب مدیر اصلی را بسازید" if self.setup
                       else "با نام کاربری و رمز خود وارد شوید"),
                 bg=COLORS["card"], fg=COLORS["muted"],
                 font=fonts()["small"]).pack(pady=(4, 12))

        self.username = self._field(body, "نام کاربری", secret=False)
        self.display_name = None
        if self.setup:
            self.display_name = self._field(body, "نام نمایشی (اختیاری)", secret=False)
        self.password = self._field(body, "رمز عبور", secret=True)
        self.repeat = None
        if self.setup:
            self.repeat = self._field(body, "تکرار رمز عبور", secret=True)

        buttons = tk.Frame(body, bg=COLORS["card"])
        buttons.pack(pady=(16, 0))
        self.login_button = ttk.Button(buttons, text="ورود", width=10,
                                       style="Primary.TButton", command=self.submit)
        self.login_button.pack(side="right", padx=4)
        ttk.Button(buttons, text="بستن برنامه", width=12,
                   command=self._cancel).pack(side="right", padx=4)

        self.message = tk.Label(body, text=reason or "", bg=COLORS["card"],
                                fg=COLORS["bad"], font=fonts()["small"],
                                wraplength=340, justify="center")
        self.message.pack(pady=(12, 0))

        hint = ("برای بازیابی رمز فراموش‌شده، فایل «بازنشانی-رمز.cmd» را در پوشهٔ "
                "برنامه اجرا کنید.")
        owner = store.owner() if store.has_users() else None
        if owner and owner.get("must_change"):
            hint = ("اولین ورود مدیر اصلی — نام کاربری: admin و رمز: 1111\n" + hint)
        tk.Label(body, text=hint, bg=COLORS["card"], fg=COLORS["muted"],
                 font=fonts()["small"], wraplength=340,
                 justify="center").pack(pady=(6, 0))

        self.root.update_idletasks()
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        x = (self.root.winfo_screenwidth() - width) // 2
        y = max((self.root.winfo_screenheight() - height) // 3, 0)
        self.root.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    # ------------------------------------------------------------------ ساخت
    def _field(self, parent, label: str, secret: bool) -> tk.Entry:
        row = tk.Frame(parent, bg=COLORS["card"])
        row.pack(fill="x", pady=(6, 0))
        tk.Label(row, text=label + ":", bg=COLORS["card"], fg=COLORS["text"],
                 font=fonts()["small"], width=16, anchor="e").pack(side="right")
        entry = tk.Entry(row, justify="right", font=fonts()["base"], width=22,
                         show="●" if secret else "", bd=1, relief="solid",
                         highlightthickness=0, bg="white")
        entry.pack(side="right", ipady=4)
        entry.bind("<Return>", lambda e: self.submit())
        entry.bind("<KP_Enter>", lambda e: self.submit())
        return entry

    # ------------------------------------------------------------------ کارها
    def submit(self):
        if self.locked_left:
            return
        username = security.normalize_username(self.username.get())
        password = self.password.get()
        if not username:
            self.message.configure(text="نام کاربری را وارد کنید.", fg=COLORS["bad"])
            self.username.focus_set()
            return
        if not password:
            self.message.configure(text="رمز عبور را وارد کنید.", fg=COLORS["bad"])
            self.password.focus_set()
            return
        if self.setup:
            self._create_owner(username, password)
            return
        user = self.store.authenticate(username, password)
        if user:
            self.user = user
            self.root.destroy()
            return
        self.attempts += 1
        self.password.delete(0, "end")
        remaining = MAX_ATTEMPTS - self.attempts
        if remaining <= 0:
            self._start_lock()
            return
        self.message.configure(
            text=f"نام کاربری یا رمز درست نیست. {remaining} تلاش دیگر مانده است.",
            fg=COLORS["bad"])
        self.password.focus_set()

    def _create_owner(self, username: str, password: str) -> None:
        repeat = self.repeat.get() if self.repeat is not None else password
        problem = (security.username_problem(username)
                   or security.password_problem(password))
        if not problem and security.normalize_password(password) != \
                security.normalize_password(repeat):
            problem = "رمز و تکرار آن یکسان نیستند."
        if problem:
            self.message.configure(text=problem, fg=COLORS["bad"])
            return
        name = self.display_name.get().strip() if self.display_name is not None else ""
        try:
            owner = self.store.create_owner(username, password,
                                            name=name or "مدیر اصلی")
        except StoreError as exc:
            self.message.configure(text=str(exc), fg=COLORS["bad"])
            return
        self.user = self.store.authenticate(username, password) or owner
        self.root.destroy()

    def _start_lock(self):
        self.locked_left = LOCK_SECONDS
        self._tick_lock()

    def _tick_lock(self):
        if self.locked_left <= 0:
            self.attempts = 0
            self.message.configure(
                text="می‌توانید دوباره نام کاربری و رمز را وارد کنید.",
                fg=COLORS["muted"])
            return
        self.message.configure(
            text=(f"چند بار رمز اشتباه وارد شد. برای امنیت، "
                  f"{self.locked_left} ثانیه صبر کنید."), fg=COLORS["bad"])
        self.locked_left -= 1
        self.root.after(1000, self._tick_lock)

    def _cancel(self):
        self.user = None
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self, timeout_ms: Optional[int] = None) -> Optional[Dict[str, Any]]:
        if timeout_ms:
            self.root.after(timeout_ms, self._cancel)
        (self.password if self.setup else self.username).focus_set()
        self.root.mainloop()
        return self.user


def ask_login(store, reason: str = "") -> Optional[Dict[str, Any]]:
    """نمایش پنجرهٔ ورود/ساخت مدیر اصلی؛ خروجی کاربر واردشده یا None."""
    return LoginWindow(store, reason=reason).run()


def ask_pin(store, reason: str = "") -> bool:
    """سازگاری با نسخه‌های قبل: آیا کاربر اجازهٔ ورود گرفت؟"""
    if not store.has_users() and not store.has_pin():
        return True
    return ask_login(store, reason=reason) is not None


class ChangeAccountWindow:
    """تغییر اجباری نام کاربری و رمز در اولین ورود مدیر اصلی.

    تا وقتی نام کاربری و رمز عوض نشوند، پنجرهٔ اصلی برنامه باز نمی‌شود؛ پس
    رمز پیش‌فرض admin/1111 فقط برای همان یک بار کار می‌کند.
    """

    def __init__(self, store, user):
        self.store = store
        self.user = dict(user or {})
        self.result: Optional[Dict[str, Any]] = None

        self.root = tk.Tk()
        self.root.title(f"تغییر نام کاربری و رمز — {APP_NAME}")
        self.root.configure(bg=COLORS["card"])
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self._cancel)
        self.root.attributes("-topmost", True)

        body = tk.Frame(self.root, bg=COLORS["card"], padx=26, pady=22)
        body.pack(fill="both", expand=True)
        tk.Label(body, text="🔐", bg=COLORS["card"],
                 font=(fonts()["base"][0], 26)).pack(pady=(0, 4))
        tk.Label(body, text="اولین ورود مدیر اصلی", bg=COLORS["card"],
                 fg=COLORS["text"], font=fonts()["title"]).pack()
        tk.Label(body,
                 text=("برای امنیت، نام کاربری و رمز پیش‌فرض (admin / 1111) را عوض "
                       "کنید. این درخواست فقط همین یک بار نشان داده می‌شود."),
                 bg=COLORS["card"], fg=COLORS["muted"], font=fonts()["small"],
                 wraplength=360, justify="center").pack(pady=(4, 12))

        self.username = self._field(body, "نام کاربری تازه")
        self.username.insert(0, str(self.user.get("username") or ""))
        self.password = self._field(body, "رمز تازه", secret=True)
        self.repeat = self._field(body, "تکرار رمز تازه", secret=True)

        buttons = tk.Frame(body, bg=COLORS["card"])
        buttons.pack(pady=(16, 0))
        ttk.Button(buttons, text="ذخیره و ادامه", width=14, style="Primary.TButton",
                   command=self.submit).pack(side="right", padx=4)
        ttk.Button(buttons, text="بستن برنامه", width=12,
                   command=self._cancel).pack(side="right", padx=4)

        self.message = tk.Label(body, text="", bg=COLORS["card"],
                                fg=COLORS["bad"], font=fonts()["small"],
                                wraplength=360, justify="center")
        self.message.pack(pady=(12, 0))

        self.root.update_idletasks()
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        x = (self.root.winfo_screenwidth() - width) // 2
        y = max((self.root.winfo_screenheight() - height) // 3, 0)
        self.root.geometry(f"+{max(x, 0)}+{max(y, 0)}")

    def _field(self, parent, label: str, secret: bool = False) -> tk.Entry:
        row = tk.Frame(parent, bg=COLORS["card"])
        row.pack(fill="x", pady=(6, 0))
        tk.Label(row, text=label + ":", bg=COLORS["card"], fg=COLORS["text"],
                 font=fonts()["small"], width=16, anchor="e").pack(side="right")
        entry = tk.Entry(row, justify="right", font=fonts()["base"], width=22,
                         show="●" if secret else "", bd=1, relief="solid",
                         highlightthickness=0, bg="white")
        entry.pack(side="right", ipady=4)
        entry.bind("<Return>", lambda e: self.submit())
        return entry

    def submit(self):
        username = security.normalize_username(self.username.get())
        password = self.password.get()
        problem = (security.username_problem(username)
                   or security.password_problem(password))
        if not problem and security.normalize_password(password) != \
                security.normalize_password(self.repeat.get()):
            problem = "رمز و تکرار آن یکسان نیستند."
        if problem:
            self.message.configure(text=problem, fg=COLORS["bad"])
            return
        try:
            self.result = self.store.complete_account_setup(
                int(self.user["id"]), username, password)
        except StoreError as exc:
            self.message.configure(text=str(exc), fg=COLORS["bad"])
            return
        self.root.destroy()

    def _cancel(self):
        self.result = None
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def run(self) -> Optional[Dict[str, Any]]:
        self.username.focus_set()
        self.root.mainloop()
        return self.result
