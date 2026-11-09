"""صفحهٔ «فروش سریع» (صندوق): کارت‌های کالا، سبد خرید و تکمیل فروش.

این صفحه برای فروش سریع دم دست طراحی شده است: همهٔ کالاها به‌شکل کارت‌های
رنگی در یک شبکهٔ اسکرول‌دار دیده می‌شوند، با یک کلیک به سبد خرید اضافه
می‌شوند و سبد در ستون کنارِ آن، تعداد هر کالا را با − / + / حذف نشان می‌دهد و
جمع کل را همان لحظه حساب می‌کند. «تکمیل فروش» یک فاکتور فروش نقدی واقعی ثبت
می‌کند (همان مسیر امنِ صفحهٔ فروش: موجودی کم می‌شود و سود ماه ثبت می‌گردد).

منطق خالص سبد و فیلتر کالاها در توابع بالای همین فایل است تا بدون پنجرهٔ
گرافیکی هم قابل آزمون باشد؛ خودِ صفحه فقط همین توابع را صدا می‌زند.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, Iterable, List, Optional

from ..core import jalali
from ..core.services import InsufficientStock, StoreError
from .theme import COLORS, fonts
from .widgets import Card, PartyPicker, confirm, error, info, register_themed, warn

# رنگ کارت‌ها: متن سفید روی همهٔ این رنگ‌ها کنتراست کافی دارد (روشن و تیرهٔ
# برنامه فرقی نمی‌کند، چون کارت رنگ خودش را دارد).
TILE_COLORS = (
    "#15803d",   # سبز
    "#c2410c",   # نارنجی
    "#1d4ed8",   # آبی
    "#0f766e",   # فیروزه‌ای
    "#9f1239",   # زرشکی
    "#6d28d9",   # بنفش
)

TILE_MIN_WIDTH = 168
TILE_HEIGHT = 92
CART_WIDTH = 330
GRID_HEIGHT = 430


# ------------------------------------------------------------------ منطق خالص
def _match(product: Dict[str, Any], query: str) -> bool:
    """آیا کالا با متن جست‌وجو می‌خوانَد؟ (نام، برند و دسته بررسی می‌شوند.)"""
    text = (query or "").strip().lower()
    if not text:
        return True
    haystack = " ".join(str(product.get(key) or "") for key in
                        ("name", "brand", "category")).lower()
    return all(part in haystack for part in text.split())


def filter_products(products: Iterable[Dict[str, Any]], query: str = "",
                    category: str = "", only_in_stock: bool = False
                    ) -> List[Dict[str, Any]]:
    """کالاهای قابل نمایش در شبکه: با فیلتر جست‌وجو، دسته و «فقط موجود».

    کالاهای بایگانی‌شده هرگز نمایش داده نمی‌شوند تا در فروش سریع اشتباهی
    انتخاب نشوند. ترتیب همان ترتیب ورودی (الفباییِ نام) می‌ماند.
    """
    result = []
    for product in products:
        if int(product.get("archived") or 0):
            continue
        if category and str(product.get("category") or "") != category:
            continue
        if only_in_stock and int(product.get("stock") or 0) <= 0:
            continue
        if not _match(product, query):
            continue
        result.append(product)
    return result


def cart_add(cart: List[Dict[str, Any]], product: Dict[str, Any], qty: int = 1,
             unit_price: Optional[int] = None) -> Dict[str, Any]:
    """افزودن کالا به سبد؛ اگر از قبل هست، تعدادش زیاد می‌شود.

    قیمت واحد فقط بار اول (یا اگر صریح داده شود) تعیین می‌گردد تا جمع سبد با
    تغییر قیمت فروش کالا در میانهٔ کار جابه‌جا نشود.
    """
    qty = int(qty or 1)
    if qty <= 0:
        qty = 1
    pid = int(product["id"])
    for line in cart:
        if int(line["product_id"]) == pid:
            line["qty"] = int(line["qty"]) + qty
            if unit_price is not None:
                line["unit_price"] = int(unit_price)
            return line
    price = int(unit_price if unit_price is not None
                else (product.get("sell_price") or product.get("last_sale_price")
                      or product.get("avg_cost") or 0))
    line = {
        "product_id": pid,
        "name": product.get("name") or "",
        "qty": qty,
        "unit_price": price,
        "unit": product.get("unit") or "عدد",
        "category": product.get("category") or "",
        "stock": int(product.get("stock") or 0),
    }
    cart.append(line)
    return line


def cart_change(cart: List[Dict[str, Any]], product_id: int, delta: int) -> None:
    """کم/زیاد کردن تعداد یک سطر سبد؛ تعداد هرگز از ۱ کمتر نمی‌شود."""
    for line in cart:
        if int(line["product_id"]) == int(product_id):
            line["qty"] = max(1, int(line["qty"]) + int(delta))
            return


def cart_remove(cart: List[Dict[str, Any]], product_id: int) -> None:
    """برداشتن یک کالا از سبد."""
    cart[:] = [line for line in cart if int(line["product_id"]) != int(product_id)]


def cart_total(cart: Iterable[Dict[str, Any]]) -> int:
    """جمع مبلغ سبد (تعداد × قیمت واحد)."""
    return sum(int(line["qty"]) * int(line["unit_price"]) for line in cart)


def cart_count(cart: Iterable[Dict[str, Any]]) -> int:
    """تعداد کل اقلام سبد (جمع تعدادها، نه تعداد سطرها)."""
    return sum(int(line["qty"]) for line in cart)


class PosTab(ttk.Frame):
    """صفحهٔ فروش سریع: شبکهٔ کارت کالاها + سبد خرید کنار آن."""

    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self.cart: List[Dict[str, Any]] = []
        self.products: List[Dict[str, Any]] = []
        self._category = ""
        self._query = ""
        self._only_stock = False
        self._show_stock = True
        self._animations = self._load_flag("pos_animations", True)
        self._warehouse_by_name: Dict[str, int] = {}
        self._tiles: List[tk.Widget] = []
        self._columns = 4

        self._build_actions()
        self._build_filters()
        self._build_body()
        register_themed(self)
        self.refresh()

    # ------------------------------------------------------------------ ساخت
    def _load_flag(self, key: str, default: bool) -> bool:
        try:
            value = self.store.setting(key, "1" if default else "0")
        except Exception:
            return default
        return str(value) == "1"

    def _save_flag(self, key: str, enabled: bool) -> None:
        try:
            self.store.set_setting(key, "1" if enabled else "0")
        except Exception:
            pass

    def _build_actions(self):
        """نوار عملیات سریع: پرش به صفحه‌های پرکاربرد + بروزرسانی."""
        card = Card(self, "فروش سریع")
        card.pack(fill="x")
        row = ttk.Frame(card.body, style="Card.TFrame")
        row.pack(fill="x")
        actions = (
            ("📦  کالاها", lambda: self.app.select_tab("inventory")),
            ("🧾  فاکتور فروش", lambda: self.app.select_tab("sale")),
            ("📥  فاکتور خرید", lambda: self.app.select_tab("purchase")),
            ("💰  صندوق", lambda: self.app.select_tab("till")),
            ("🗂  تاریخچه", lambda: self.app.select_tab("history")),
            ("🔄  بروزرسانی", self.refresh),
        )
        for text, command in actions:
            ttk.Button(row, text=text, command=command, style="Ghost.TButton").pack(
                side="right", padx=(0, 6), pady=1)
        # انتخاب انبار: موجودی و کم‌شدن انبار از همین انبار حساب می‌شود.
        self.warehouse_var = tk.StringVar()
        self.warehouse_combo = ttk.Combobox(row, textvariable=self.warehouse_var,
                                            state="readonly", justify="right", width=18)
        self.warehouse_combo.pack(side="left", padx=(6, 0), ipady=3)
        self.warehouse_combo.bind("<<ComboboxSelected>>", lambda e: self._render_tiles())
        ttk.Label(row, text="انبار:", style="Field.TLabel").pack(side="left")

    def _build_filters(self):
        card = Card(self, "کالاها")
        card.pack(fill="x", pady=(10, 0))
        body = card.body

        top = ttk.Frame(body, style="Card.TFrame")
        top.pack(fill="x")
        ttk.Label(top, text="جست‌وجو:", style="Field.TLabel").pack(side="right", padx=(0, 6))
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(top, textvariable=self.search_var, justify="right",
                                      width=34)
        self.search_entry.pack(side="right", ipady=3, padx=(0, 12))
        self.search_entry.bind("<KeyRelease>", lambda e: self._search_changed())
        self.search_entry.bind("<Return>", lambda e: self._add_first_result())
        self.search_entry.bind("<Escape>", lambda e: self._clear_search())
        self.count_label = ttk.Label(top, text="", style="CardMuted.TLabel")
        self.count_label.pack(side="left", padx=(8, 0))
        ttk.Button(top, text="پاک کردن جست‌وجو", style="Ghost.TButton",
                   command=self._clear_search).pack(side="left", padx=(6, 0))

        self.chips_frame = ttk.Frame(body, style="Card.TFrame")
        self.chips_frame.pack(fill="x", pady=(10, 0))
        self._chip_buttons: Dict[str, tk.Button] = {}

        options = ttk.Frame(body, style="Card.TFrame")
        options.pack(fill="x", pady=(8, 0))
        self.only_stock_var = tk.BooleanVar(value=self._only_stock)
        ttk.Checkbutton(options, text="فقط کالاهای موجود",
                        variable=self.only_stock_var,
                        command=self._toggle_only_stock,
                        style="TCheckbutton").pack(side="right", padx=(0, 14))
        self.show_stock_var = tk.BooleanVar(value=self._show_stock)
        ttk.Checkbutton(options, text="نمایش موجودی روی کارت‌ها",
                        variable=self.show_stock_var,
                        command=self._toggle_show_stock,
                        style="TCheckbutton").pack(side="right", padx=(0, 14))
        self.anim_var = tk.BooleanVar(value=self._animations)
        ttk.Checkbutton(options, text="غیرفعال‌سازی انیمیشن کارت‌ها",
                        variable=self.anim_var,
                        command=self._toggle_animations,
                        style="TCheckbutton").pack(side="right")
        ttk.Label(options, text="(روی کارت کلیک کن تا به سبد اضافه شود — Enter هم کار می‌کند)",
                  style="CardMuted.TLabel").pack(side="left", padx=(8, 0))

    def _build_body(self):
        body = ttk.Frame(self, style="TFrame")
        body.pack(fill="both", expand=True, pady=(10, 0))

        # سبد خرید اول از راست چیده می‌شود تا ستون کنارِ شبکه، ثابت بماند.
        self._build_cart(body)

        grid_card = Card(body, "کالاها")
        grid_card.pack(side="left", fill="both", expand=True)
        self.grid_card = grid_card
        holder = ttk.Frame(grid_card.body, style="Card.TFrame")
        holder.pack(fill="both", expand=True)

        self._canvas = tk.Canvas(holder, bg=COLORS["card"], highlightthickness=0,
                                 bd=0, height=GRID_HEIGHT)
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="left", fill="y")
        self._canvas.pack(side="right", fill="both", expand=True)
        self._tiles_frame = tk.Frame(self._canvas, bg=COLORS["card"])
        self._window = self._canvas.create_window((0, 0), window=self._tiles_frame,
                                                  anchor="ne")
        self._tiles_frame.bind("<Configure>", self._sync_scrollregion, add="+")
        self._canvas.bind("<Configure>", self._on_canvas_configure, add="+")
        self._canvas.bind("<MouseWheel>", self._on_grid_wheel, add="+")
        self._tiles_frame.bind("<MouseWheel>", self._on_grid_wheel, add="+")

    def _build_cart(self, parent):
        card = Card(parent, "سبد خرید")
        card.pack(side="right", fill="y", padx=(0, 10))
        body = card.body
        body.configure(width=CART_WIDTH)

        head = ttk.Frame(body, style="Card.TFrame")
        head.pack(fill="x")
        self.cart_title = ttk.Label(head, text="🧺 سبد خرید", style="CardTitle.TLabel")
        self.cart_title.pack(side="right")
        ttk.Button(head, text="🗑  خالی کردن", style="Ghost.TButton",
                   command=self._clear_cart_clicked).pack(side="left")
        self.cart_hint = ttk.Label(head, text="۰ قلم", style="CardMuted.TLabel")
        self.cart_hint.pack(side="left", padx=(8, 0))

        party_row = ttk.Frame(body, style="Card.TFrame")
        party_row.pack(fill="x", pady=(8, 0))
        ttk.Label(party_row, text="مشتری:", style="Field.TLabel").pack(
            side="right", padx=(0, 6))
        self.party_picker = PartyPicker(party_row, self.store, self.fmt,
                                        kind="customer", width=20, allow_free=True)
        self.party_picker.pack(side="right", fill="x", expand=True)

        holder = ttk.Frame(body, style="Card.TFrame")
        holder.pack(fill="both", expand=True, pady=(8, 0))
        self._cart_canvas = tk.Canvas(holder, bg=COLORS["card"], highlightthickness=0,
                                      bd=0, width=CART_WIDTH - 24, height=300)
        cart_scroll = ttk.Scrollbar(holder, orient="vertical",
                                    command=self._cart_canvas.yview)
        self._cart_canvas.configure(yscrollcommand=cart_scroll.set)
        cart_scroll.pack(side="left", fill="y")
        self._cart_canvas.pack(side="right", fill="both", expand=True)
        self._cart_frame = tk.Frame(self._cart_canvas, bg=COLORS["card"])
        self._cart_window = self._cart_canvas.create_window(
            (0, 0), window=self._cart_frame, anchor="ne")
        self._cart_frame.bind("<Configure>", self._sync_cart_region, add="+")
        self._cart_canvas.bind("<Configure>", self._on_cart_configure, add="+")
        for widget in (self._cart_canvas, self._cart_frame):
            widget.bind("<MouseWheel>", self._on_cart_wheel, add="+")

        foot = ttk.Frame(body, style="Card.TFrame")
        foot.pack(fill="x", pady=(10, 0))
        self.total_label = ttk.Label(foot, text="جمع سبد: ۰ تومان",
                                     style="MoneyBig.TLabel", justify="right",
                                     wraplength=CART_WIDTH - 30)
        self.total_label.pack(anchor="e", fill="x")
        ttk.Separator(foot, orient="horizontal").pack(fill="x", pady=(6, 6))
        self.checkout_button = ttk.Button(foot, text="✅ تکمیل فروش (نقدی)",
                                          style="Primary.TButton",
                                          command=self.checkout)
        self.checkout_button.pack(fill="x")
        ttk.Button(foot, text="🧾 انتقال به صفحهٔ فروش (تخفیف/نسیه)",
                   style="Ghost.TButton",
                   command=self.send_to_sale).pack(fill="x", pady=(6, 0))

    # ------------------------------------------------------------------ نمایش
    def apply_theme(self):
        """رنگ‌های tk (کانواس، کارت‌ها و ردیف‌های سبد) را با پالت تازه هماهنگ کن."""
        try:
            self._canvas.configure(bg=COLORS["card"])
            self._tiles_frame.configure(bg=COLORS["card"])
            self._cart_canvas.configure(bg=COLORS["card"])
            self._cart_frame.configure(bg=COLORS["card"])
        except tk.TclError:
            return
        self._render_chips()
        self._render_tiles()
        self._render_cart()

    def _sync_scrollregion(self, _event=None):
        try:
            self._canvas.configure(scrollregion=self._canvas.bbox("all"))
        except tk.TclError:
            pass

    def _sync_cart_region(self, _event=None):
        try:
            self._cart_canvas.configure(scrollregion=self._cart_canvas.bbox("all"))
        except tk.TclError:
            pass

    def _on_canvas_configure(self, event):
        try:
            self._canvas.itemconfigure(self._window, width=max(event.width - 4, 10))
        except tk.TclError:
            return
        columns = max(1, (max(event.width, 1) - 8) // TILE_MIN_WIDTH)
        if columns != self._columns:
            self._columns = columns
            self._render_tiles()

    def _on_cart_configure(self, event):
        try:
            self._cart_canvas.itemconfigure(self._cart_window, width=max(event.width - 4, 10))
        except tk.TclError:
            pass

    def _on_grid_wheel(self, event):
        """چرخ ماوس داخل شبکه، خودِ شبکه را اسکرول می‌کند (نه کل صفحه)."""
        try:
            self._canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        except tk.TclError:
            return None
        return "break"

    def _on_cart_wheel(self, event):
        try:
            self._cart_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        except tk.TclError:
            return None
        return "break"

    def _render_chips(self):
        for child in self.chips_frame.winfo_children():
            child.destroy()
        self._chip_buttons = {}
        categories = self._categories()
        for label in ["همهٔ کالاها"] + categories:
            key = "" if label == "همهٔ کالاها" else label
            active = key == self._category
            button = tk.Button(
                self.chips_frame, text=label, bd=0, relief="flat",
                padx=12, pady=5, cursor="hand2",
                font=fonts()["bold"] if active else fonts()["base"],
                bg=COLORS["primary"] if active else COLORS["chip"],
                fg=COLORS["on_primary"] if active else COLORS["text"],
                activebackground=COLORS["primary_dark"] if active else COLORS["hover"],
                activeforeground=COLORS["on_primary"] if active else COLORS["text"],
                command=lambda k=key: self._select_category(k))
            button.pack(side="right", padx=(0, 6), pady=1)
            self._chip_buttons[key] = button

    def _categories(self) -> List[str]:
        seen = {}
        for product in self.products:
            if int(product.get("archived") or 0):
                continue
            category = str(product.get("category") or "").strip()
            if category:
                seen[category] = None
        return sorted(seen)

    def _render_tiles(self):
        for child in self._tiles_frame.winfo_children():
            child.destroy()
        self._tiles = []
        items = filter_products(self.products, self._query, self._category,
                               self._only_stock)
        self.count_label.configure(
            text="{} کالا".format(self.fmt.qty(len(items))))
        if not items:
            empty = tk.Label(self._tiles_frame, text="کالایی با این فیلتر پیدا نشد.",
                             bg=COLORS["card"], fg=COLORS["muted"],
                             font=fonts()["base"], pady=18)
            empty.grid(row=0, column=0, sticky="nsew")
            self._tiles_frame.grid_columnconfigure(0, weight=1)
            return
        columns = max(1, self._columns)
        for index, product in enumerate(items):
            tile = self._make_tile(product, index)
            tile.grid(row=index // columns, column=index % columns,
                      padx=5, pady=5, sticky="nsew")
            self._tiles.append(tile)
        for column in range(columns):
            self._tiles_frame.grid_columnconfigure(column, weight=1, uniform="tile")
        rows = (len(items) + columns - 1) // columns
        for row in range(rows):
            self._tiles_frame.grid_rowconfigure(row, weight=0)
        self._sync_scrollregion()

    def _make_tile(self, product: Dict[str, Any], index: int) -> tk.Frame:
        bg = TILE_COLORS[index % len(TILE_COLORS)]
        stock = self._stock_of(int(product["id"]))
        tile = tk.Frame(self._tiles_frame, bg=bg, bd=0,
                        highlightthickness=2, highlightbackground=bg,
                        cursor="hand2", height=TILE_HEIGHT)
        tile.grid_propagate(False)

        name = tk.Label(tile, text=str(product["name"]), bg=bg, fg="#ffffff",
                        font=fonts()["bold"], justify="right", anchor="e",
                        wraplength=TILE_MIN_WIDTH - 24)
        name.pack(fill="x", padx=10, pady=(9, 0))
        price = tk.Label(tile, text=self.fmt.money_t(product.get("sell_price") or
                                                     product.get("last_sale_price") or 0),
                         bg=bg, fg="#ffffff", font=fonts()["small"], anchor="e")
        price.pack(fill="x", padx=10)
        if self._show_stock:
            badge_text = "موجودی: {}".format(self.fmt.qty(stock))
            badge_fg = "#ffffff" if stock > 0 else "#ffe4e6"
            badge = tk.Label(tile, text=badge_text, bg=bg, fg=badge_fg,
                             font=fonts()["small"], anchor="e")
            badge.pack(fill="x", padx=10, pady=(2, 0))
        else:
            badge = None

        def _add(_event=None, p=product):
            self._add_to_cart(p)

        widgets = [tile, name, price] + ([badge] if badge is not None else [])
        for widget in widgets:
            widget.bind("<Button-1>", _add)
            widget.bind("<MouseWheel>", self._on_grid_wheel, add="+")
            if self._animations:
                widget.bind("<Enter>", lambda e, t=tile: self._hover(t, True), add="+")
                widget.bind("<Leave>", lambda e, t=tile: self._hover(t, False), add="+")
        return tile

    def _hover(self, tile: tk.Frame, active: bool):
        try:
            tile.configure(highlightbackground="#ffffff" if active else
                           str(tile.cget("bg")))
        except tk.TclError:
            pass

    def _render_cart(self):
        for child in self._cart_frame.winfo_children():
            child.destroy()
        if not self.cart:
            tk.Label(self._cart_frame, text="سبد خالی است؛ روی کارت کالاها کلیک کن.",
                     bg=COLORS["card"], fg=COLORS["muted"], font=fonts()["small"],
                     justify="right", wraplength=CART_WIDTH - 40,
                     pady=16).pack(fill="x")
        else:
            for index, line in enumerate(self.cart):
                self._make_cart_row(line, index)
        total = cart_total(self.cart)
        self.total_label.configure(
            text="جمع سبد: {} تومان".format(self.fmt.money(total)))
        self.cart_hint.configure(
            text="{} قلم".format(self.fmt.qty(cart_count(self.cart))))
        self._sync_cart_region()

    def _make_cart_row(self, line: Dict[str, Any], index: int):
        bg = TILE_COLORS[index % len(TILE_COLORS)]
        pid = int(line["product_id"])
        row = tk.Frame(self._cart_frame, bg=bg, bd=0)
        row.pack(fill="x", pady=(0, 6))

        name = tk.Label(row, text=str(line["name"]), bg=bg, fg="#ffffff",
                        font=fonts()["bold"], anchor="e", justify="right",
                        wraplength=CART_WIDTH - 150)
        name.pack(side="right", fill="x", expand=True, padx=(8, 6), pady=(6, 0))

        meta = tk.Label(row, text="{} × {} = {}".format(
            self.fmt.qty(line["qty"]),
            self.fmt.money(line["unit_price"]),
            self.fmt.money(int(line["qty"]) * int(line["unit_price"]))),
            bg=bg, fg="#ffffff", font=fonts()["small"], anchor="e")
        meta.pack(side="right", fill="x", padx=(8, 6), pady=(0, 6))

        controls = tk.Frame(row, bg=bg)
        controls.pack(side="left", padx=(0, 6), pady=6)
        common = dict(bd=0, relief="flat", bg=bg, fg="#ffffff",
                      activebackground=bg, activeforeground="#ffffff",
                      font=fonts()["bold"], cursor="hand2", width=2)
        tk.Button(controls, text="✕", command=lambda p=pid: self._remove_line(p),
                  **common).pack(side="right")
        tk.Button(controls, text="+", command=lambda p=pid: self._change_qty(p, 1),
                  **common).pack(side="right", padx=(2, 0))
        tk.Label(controls, text=self.fmt.qty(line["qty"]), bg=bg, fg="#ffffff",
                 font=fonts()["bold"], width=3).pack(side="right")
        tk.Button(controls, text="−", command=lambda p=pid: self._change_qty(p, -1),
                  **common).pack(side="right", padx=(0, 2))

    # ------------------------------------------------------------------ رفتار
    def refresh(self):
        """کالاها، دسته‌ها، انبارها و سبد را با داده‌های تازه دوباره بساز."""
        self.products = [dict(p) for p in self.store.products(refresh=True)]
        self._load_warehouses()
        self._render_chips()
        self._render_tiles()
        self._render_cart()
        self.party_picker.reload()

    def _load_warehouses(self):
        try:
            warehouses = self.store.warehouses()
        except Exception:
            warehouses = []
        names = [w["name"] for w in warehouses]
        self.warehouse_combo.configure(values=names)
        self._warehouse_by_name = {w["name"]: int(w["id"]) for w in warehouses}
        if self.warehouse_var.get() in self._warehouse_by_name:
            return
        default = self.store.default_warehouse() if warehouses else None
        if default and default["name"] in self._warehouse_by_name:
            self.warehouse_var.set(default["name"])
        elif names:
            self.warehouse_var.set(names[0])

    def _warehouse_id(self) -> Optional[int]:
        return self._warehouse_by_name.get(self.warehouse_var.get())

    def _stock_of(self, product_id: int) -> int:
        """موجودی کالا در انبار انتخاب‌شده (یا کل انبارها اگر انباری نباشد)."""
        wid = self._warehouse_id()
        try:
            if wid:
                return int(self.store.stock_in_warehouse(int(product_id), int(wid))["qty"])
            product = self.store.product(int(product_id)) or {}
            return int(product.get("stock") or 0)
        except Exception:
            return 0

    def _search_changed(self):
        self._query = self.search_var.get()
        self._render_tiles()

    def _clear_search(self):
        self.search_var.set("")
        self._query = ""
        self._render_tiles()
        try:
            self.search_entry.focus_set()
        except tk.TclError:
            pass

    def _select_category(self, category: str):
        self._category = category
        self._render_chips()
        self._render_tiles()

    def _toggle_only_stock(self):
        self._only_stock = bool(self.only_stock_var.get())
        self._render_tiles()

    def _toggle_show_stock(self):
        self._show_stock = bool(self.show_stock_var.get())
        self._save_flag("pos_show_stock", self._show_stock)
        self._render_tiles()

    def _toggle_animations(self):
        self._animations = not bool(self.anim_var.get())
        self._save_flag("pos_animations", self._animations)
        self._render_tiles()

    def _add_first_result(self):
        items = filter_products(self.products, self._query, self._category,
                                self._only_stock)
        if items:
            self._add_to_cart(items[0])
        else:
            warn(self, "کالایی پیدا نشد",
                 "با این جست‌وجو کالایی نیست؛ متن جست‌وجو را کوتاه‌تر کن.")

    def _add_to_cart(self, product: Dict[str, Any]):
        line = cart_add(self.cart, product)
        self._render_cart()
        self.app.set_status(
            "«{}» به سبد اضافه شد — تعداد: {}".format(
                line["name"], self.fmt.qty(line["qty"])))
        try:
            self._cart_canvas.yview_moveto(1.0)
        except tk.TclError:
            pass

    def _change_qty(self, product_id: int, delta: int):
        cart_change(self.cart, product_id, delta)
        self._render_cart()

    def _remove_line(self, product_id: int):
        cart_remove(self.cart, product_id)
        self._render_cart()

    def _clear_cart_clicked(self):
        if not self.cart:
            return
        if confirm(self, "خالی کردن سبد", "همهٔ اقلام سبد خرید پاک شود؟", danger=True):
            self._clear_cart()

    def _clear_cart(self):
        self.cart = []
        self._render_cart()

    # ------------------------------------------------------------------ ثبت
    def checkout(self):
        """ثبت فروش نقدی از روی سبد (فاکتور واقعی با همان اعتبارسنجی فروش)."""
        if not self.cart:
            warn(self, "سبد خالی است", "اول چند کالا با کلیک روی کارت‌ها به سبد اضافه کن.")
            return
        items = [{"product_id": int(line["product_id"]), "qty": int(line["qty"]),
                  "unit_price": int(line["unit_price"])} for line in self.cart]
        total = cart_total(self.cart)
        jy, jm, jd = jalali.today()
        try:
            result = self.store.add_sale(
                items, jy, jm, jd, party=self.party_picker.text(),
                note="فروش سریع (صندوق)", paid=total,
                warehouse_id=self._warehouse_id())
        except InsufficientStock as exc:
            lines = "\n".join(
                "• {} — موجودی {}، درخواست {}".format(
                    d["name"], self.fmt.qty(d["stock"]), self.fmt.qty(d["qty"]))
                for d in exc.details)
            error(self, "موجودی انبار کافی نیست",
                  "این کالاها موجودی کافی ندارند:\n\n" + lines +
                  "\n\nتعداد سبد را کم کن یا فاکتور را از صفحهٔ فروش با تأیید "
                  "موجودی منفی ثبت کن.")
            return
        except StoreError as exc:
            error(self, "فروش ثبت نشد", str(exc))
            return
        message = ("فروش سریع ثبت شد.\n\n"
                   "شمارهٔ فاکتور: {}\n"
                   "تعداد اقلام: {}\n"
                   "جمع فروش: {} تومان\n"
                   "دریافتی نقدی: {} تومان\n"
                   "سود این فروش: {} تومان").format(
                       result.get("invoice_no") or "—",
                       self.fmt.qty(cart_count(self.cart)),
                       self.fmt.money(result["total"]),
                       self.fmt.money(result.get("paid", result["total"])),
                       self.fmt.money(result["profit"]))
        self._clear_cart()
        self._clear_search()
        self.app.refresh_all()
        info(self, "فروش ثبت شد", message)

    def send_to_sale(self):
        """سبد را به صفحهٔ فروش ببرد تا تخفیف/نسیه/چاپ هم در دسترس باشد."""
        if not self.cart:
            warn(self, "سبد خالی است", "اول چند کالا به سبد اضافه کن.")
            return
        tab = self.app.tabs["sale"]
        tab.clear_all()
        wh_id = self._warehouse_id()
        for line in self.cart:
            pid = int(line["product_id"])
            stock = self._stock_of(pid)
            try:
                cost = int(self.store.stock_in_warehouse(pid, int(wh_id))["avg_cost"]) \
                    if wh_id else 0
            except Exception:
                cost = 0
            latest = int(self.store.buy_price_info(pid)["latest_price"])
            tab.lines.append({
                "product_id": pid,
                "name": line["name"],
                "qty": int(line["qty"]),
                "unit_price": int(line["unit_price"]),
                "cost": cost,
                "latest_buy": latest,
                "allow_negative": int(line["qty"]) > stock,
            })
        tab.party_picker.set_name(self.party_picker.text())
        tab._party_changed(tab.party_picker.selected)
        tab._render_lines()
        self.app.select_tab("sale")
        self.app.set_status("سبد به صفحهٔ فروش منتقل شد؛ تخفیف/نسیه را همان‌جا "
                            "اعمال کن و «ثبت فاکتور فروش» را بزن.")
