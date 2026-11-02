"""ماشین‌حساب برنامه.

یک پنجرهٔ مستقل و کوچک که با دکمهٔ 🧮 در سرصفحه یا ``Ctrl+K`` باز می‌شود.
دلیل مستقل بودنش: اگر داخل یکی از صفحه‌ها جا می‌گرفت، چیدمان کارت‌ها و دکمه‌های
ثبت فاکتور به هم می‌خورد؛ این‌طور هیچ چیزی در صفحه‌های اصلی جابه‌جا نمی‌شود.

نکته‌های طراحی:

* ورودی با صفحه‌کلید هم کار می‌کند (اعداد فارسی و لاتین، عملگرها، Backspace).
* ارقام نمایش داده‌شده از تنظیم «اعداد فارسی» برنامه پیروی می‌کنند، ولی
  محاسبه همیشه با ارقام لاتین انجام می‌شود تا نتیجه دقیق بماند.
* ارزیابی عبارت با ``ast`` و فقط برای چهار عمل اصلی و درصد؛ هیچ ``eval``
  آزادی اجرا نمی‌شود.
"""

from __future__ import annotations

import ast
import tkinter as tk
from tkinter import ttk
from typing import Optional

from ..core.ptext import fa_digits, format_num, to_latin_digits
from .theme import COLORS, fonts
from .widgets import register_themed

_OPERATORS = {"+", "-", "*", "/", "%", ".", "(", ")"}
_ALIASES = {"×": "*", "÷": "/", "−": "-", "٫": ".", "،": "", ",": ""}
_MAX_LENGTH = 60


def _pretty(expression: str) -> str:
    """نمایش خوانا برای رشتهٔ عبارت (عملگرها با نشانهٔ ریاضی)."""
    return (expression.replace("*", "×").replace("/", "÷")
            .replace("-", "−"))


def evaluate(expression: str) -> Optional[float]:
    """ارزیابیامن عبارت ریاضی. ``None`` یعنی عبارت معتبر نیست."""
    text = to_latin_digits(expression).translate(str.maketrans(_ALIASES))
    text = text.replace("%", "/100").strip()
    if not text:
        return None
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError:
        return None

    allowed = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Add,
               ast.Sub, ast.Mult, ast.Div, ast.USub, ast.UAdd, ast.Mod, ast.Pow)

    def walk(node) -> float:
        if not isinstance(node, allowed):
            raise ValueError("unsupported")
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise ValueError("not a number")
            return float(node.value)
        if isinstance(node, ast.UnaryOp):
            value = walk(node.operand)
            return -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.BinOp):
            left = walk(node.left)
            right = walk(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                if right == 0:
                    raise ZeroDivisionError
                return left / right
            if isinstance(node.op, ast.Mod):
                if right == 0:
                    raise ZeroDivisionError
                return left % right
            if isinstance(node.op, ast.Pow):
                return left ** right
            raise ValueError("unsupported")
        raise ValueError("unsupported")

    try:
        value = walk(tree)
    except (ValueError, ZeroDivisionError, TypeError, OverflowError):
        return None
    if value != value or value in (float("inf"), float("-inf")):   # NaN/بی‌نهایت
        return None
    return value


def format_result(value: float, fa: bool = True) -> str:
    """عدد نتیجه بدون صفرهای اضافه، با جداکنندهٔ هزارگان."""
    if abs(value - round(value)) < 1e-9:
        return format_num(int(round(value)), fa=fa)
    text = f"{value:,.6f}".rstrip("0").rstrip(".")
    return fa_digits(text) if fa else text


class CalculatorDialog(tk.Toplevel):
    """پنجرهٔ ماشین‌حساب (غیرمودال؛ می‌توان کنار فاکتور باز نگه داشت)."""

    KEYS = (
        ("C", "⌫", "%", "÷"),
        ("7", "8", "9", "×"),
        ("4", "5", "6", "−"),
        ("1", "2", "3", "+"),
        ("0", ".", "±", "="),
    )

    def __init__(self, parent, fmt):
        super().__init__(parent)
        self.fmt = fmt
        self.result: Optional[float] = None
        self.title("ماشین‌حساب")
        self.configure(bg=COLORS["card"])
        self.resizable(False, False)
        try:
            self.transient(parent.winfo_toplevel())
        except tk.TclError:
            pass
        self.expr = ""
        self._build()
        # پنجرهٔ ماشین‌حساب هم مثل بقیهٔ برنامه با تغییر حالت روشن/تیره رنگ
        # می‌گیرد؛ وگرنه اگر هنگام تغییر تم باز باشد، متن و زمینه هم‌رنگ
        # می‌شدند و خواندنش سخت بود.
        register_themed(self)
        self._bind_keys()
        self._center(parent)
        self.after(60, self.focus_force)

    def apply_theme(self):
        """پس‌زمینهٔ پنجره را با پالت تازه هماهنگ می‌کند."""
        try:
            self.configure(bg=COLORS["card"])
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ ساخت
    def _build(self):
        body = ttk.Frame(self, style="Card.TFrame", padding=14)
        body.pack(fill="both", expand=True)

        head = ttk.Frame(body, style="Card.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="🧮 ماشین‌حساب", style="CardTitle.TLabel").pack(side="right")
        self.history_label = ttk.Label(head, text="", style="CardMuted.TLabel",
                                       anchor="e")
        self.history_label.pack(side="left", fill="x", expand=True)

        self.display = ttk.Label(body, text="0", style="Card.TLabel",
                                 font=fonts()["huge"], anchor="e", justify="right",
                                 padding=(10, 8))
        self.display.pack(fill="x", pady=(10, 4))

        self.hint = ttk.Label(body, text="با صفحه‌کلید هم می‌توانی تایپ کنی؛ Enter = نتیجه",
                              style="CardMuted.TLabel")
        self.hint.pack(anchor="e", pady=(0, 10))

        grid = ttk.Frame(body, style="Card.TFrame")
        grid.pack(fill="both", expand=True)
        for row_index, row in enumerate(self.KEYS):
            for col_index, label in enumerate(row):
                grid.grid_columnconfigure(col_index, weight=1, uniform="calc")
                style = "Primary.TButton" if label == "=" else "TButton"
                button = ttk.Button(grid, text=label, style=style, width=5,
                                    command=lambda value=label: self.press(value))
                button.grid(row=row_index, column=col_index, sticky="nsew",
                            padx=3, pady=3, ipady=6)

        footer = ttk.Frame(body, style="Card.TFrame")
        footer.pack(fill="x", pady=(10, 0))
        ttk.Button(footer, text="کپی نتیجه", style="Ghost.TButton",
                   command=self.copy_result).pack(side="right")
        ttk.Button(footer, text="بستن", command=self.destroy).pack(side="left")

    def _bind_keys(self):
        self.bind("<Key>", self._on_key)
        self.bind("<Return>", lambda e: self.press("="))
        self.bind("<KP_Enter>", lambda e: self.press("="))
        self.bind("<BackSpace>", lambda e: self.press("⌫"))
        self.bind("<Delete>", lambda e: self.press("C"))
        self.bind("<Control-c>", lambda e: self.copy_result())

    def _center(self, parent):
        try:
            self.update_idletasks()
            width = max(self.winfo_reqwidth(), 320)
            height = self.winfo_reqheight()
            px = parent.winfo_rootx()
            py = parent.winfo_rooty()
            pw = parent.winfo_width()
            ph = parent.winfo_height()
            x = min(max(px + (pw - width) // 2, 0),
                    max(self.winfo_screenwidth() - width, 0))
            y = min(max(py + (ph - height) // 3, 0),
                    max(self.winfo_screenheight() - height, 0))
            self.geometry(f"{width}x{height}+{x}+{y}")
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ رفتار
    def press(self, key: str):
        # دکمه‌های صفحه با نشانه‌های ریاضی نوشته شده‌اند («×» و «÷» و «−») ولی
        # محاسبه با نشانه‌های استاندارد انجام می‌شود؛ همین‌جا یکسان می‌شوند.
        key = _ALIASES.get(key, key)
        if key == "C":
            self.expr = ""
        elif key == "⌫":
            self.expr = self.expr[:-1]
        elif key == "±":
            self._toggle_sign()
        elif key == "=":
            self._evaluate()
            return
        elif key == "%":
            self.expr += "%"
        elif key in _OPERATORS:
            self.expr += key
        elif key.isdigit():
            self.expr += key
        else:
            return
        if len(self.expr) > _MAX_LENGTH:
            self.expr = self.expr[:_MAX_LENGTH]
        self._update_display()

    def _toggle_sign(self):
        """علامت کل عبارت یا آخرین عدد را عوض می‌کند."""
        if not self.expr:
            self.expr = "-"
        elif self.expr.startswith("-"):
            self.expr = self.expr[1:]
        else:
            self.expr = "-" + self.expr

    def _on_key(self, event):
        key = event.keysym
        char = event.char
        if key in ("Escape",):
            self.press("C")
            return "break"
        if key in ("BackSpace", "Return", "KP_Enter", "Delete", "Tab"):
            return None
        mapped = _ALIASES.get(char, char)
        if mapped and (mapped.isdigit() or mapped in _OPERATORS or mapped in "%"):
            self.press(mapped)
            return "break"
        return "break"

    def _update_display(self):
        text = _pretty(to_latin_digits(self.expr)) or "0"
        if self.fmt.fa:
            text = fa_digits(text)
        try:
            self.display.configure(text=text)
        except tk.TclError:
            pass

    def _evaluate(self):
        try:
            current = self.display.cget("text")
        except tk.TclError:
            return
        self.history_label.configure(text=_pretty(to_latin_digits(self.expr)) + " =")
        value = evaluate(self.expr)
        self.result = value
        if value is None:
            try:
                self.display.configure(text="خطا در عبارت")
            except tk.TclError:
                pass
            self.expr = ""
            return
        text = format_result(value, fa=self.fmt.fa)
        try:
            self.display.configure(text=text)
        except tk.TclError:
            return
        # عبارت با نتیجه جایگزین می‌شود تا محاسبهٔ بعدی روی همان ادامه یابد.
        self.expr = str(value)

    def copy_result(self):
        """نتیجه را در حافظه می‌گذارد (برای چسباندن در مبلغ فاکتور)."""
        try:
            text = self.display.cget("text")
            self.clipboard_clear()
            self.clipboard_append(text.replace(",", ""))
            self.history_label.configure(text="نتیجه کپی شد")
        except tk.TclError:
            pass
