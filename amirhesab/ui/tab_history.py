"""تاریخچهٔ فاکتورها: جست‌وجو، مشاهدهٔ جزئیات و حذف فاکتور (با برگشت انبار)."""

from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import filedialog, ttk
from typing import Any, Dict, Optional

from ..core.services import StoreError
from ..core import printing
from .theme import COLORS, fonts
from .widgets import (Card, DateEntry, Dialog, SortableTree, confirm, error, info, warn)

KINDS = [("همه", ""), ("فروش", "sell"), ("خرید", "buy")]


class HistoryTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, style="TFrame", padding=12)
        self.app = app
        self.store = app.store
        self.fmt = app.fmt
        self._date_job: Optional[str] = None

        toolbar = Card(self, "جست‌وجو در فاکتورها")
        toolbar.pack(fill="x")
        row = toolbar.body

        ttk.Label(row, text="نوع:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.kind_var = tk.StringVar(value="همه")
        combo = ttk.Combobox(row, values=[name for name, _ in KINDS],
                             textvariable=self.kind_var, state="readonly", width=8,
                             justify="right")
        combo.pack(side="right", padx=(0, 14))

        ttk.Label(row, text="از تاریخ:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.from_date = DateEntry(row, allow_empty=True, width=12,
                                   on_change=self._schedule_date_refresh,
                                   on_enter=self.refresh)
        self.from_date.clear()
        self.from_date.pack(side="right", padx=(0, 14))

        ttk.Label(row, text="تا تاریخ:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.to_date = DateEntry(row, allow_empty=True, width=12,
                                 on_change=self._schedule_date_refresh,
                                 on_enter=self.refresh)
        self.to_date.clear()
        self.to_date.pack(side="right", padx=(0, 14))

        ttk.Label(row, text="جست‌وجو:", style="Field.TLabel").pack(side="right", padx=(0, 4))
        self.text_entry = tk.Entry(row, width=22, justify="right", font=fonts()["base"],
                                   bd=1, relief="solid", highlightthickness=0, bg="white")
        self.text_entry.pack(side="right", padx=(0, 14), ipady=3)
        self.text_entry.bind("<Return>", lambda e: self.refresh())

        ttk.Button(row, text="🔍 جست‌وجو", style="Primary.TButton",
                   command=self.refresh).pack(side="right", padx=(0, 6))
        ttk.Button(row, text="پاک کردن فیلترها", command=self.clear_filters).pack(side="right")

        # دکمه‌ها بالای جدول می‌نشینند، نه پایین آن. صفحه‌های برنامه داخل یک قاب
        # اسکرول‌دار هستند؛ وقتی ارتفاع محتوا از دید بیشتر می‌شد، نوارد دکمه‌های
        # پایین زیر خط دید می‌رفت و کاربر فکر می‌کرد چاپ/جزئیات وجود ندارد.
        footer = ttk.Frame(self, style="TFrame")
        footer.pack(fill="x", pady=(8, 0))
        ttk.Button(footer, text="👁 مشاهدهٔ جزئیات", command=self._open_selected
                   ).pack(side="right")
        ttk.Button(footer, text="🖶 چاپ فاکتور", command=self.print_invoice
                   ).pack(side="right", padx=6)
        ttk.Button(footer, text="📤 خروجی و ارسال…",
                   command=self.open_export_dialog).pack(side="right", padx=6)
        ttk.Button(footer, text="✏️ ویرایش فاکتور", style="Primary.TButton",
                   command=self.edit_invoice).pack(side="right", padx=6)
        ttk.Button(footer, text="🗑 حذف فاکتور", style="Danger.TButton",
                   command=self.delete_invoice).pack(side="right")
        self.summary = ttk.Label(footer, text="", style="Muted.TLabel")
        self.summary.pack(side="left")

        # خلاصهٔ اقلام فاکتورِ انتخاب‌شده، همیشه بالای جدول و در دید.
        # باید کوتاه باشد: صفحه داخل قاب اسکرول‌دار است و هر سطر اضافه،
        # دکمه‌های چاپ را دوباره زیر خط دید می‌برد. جزئیات کامل با دکمهٔ
        # «مشاهدهٔ جزئیات» و یا چاپ در دسترس است.
        self.detail_label = ttk.Label(self, text="", style="Muted.TLabel",
                                       justify="right", wraplength=1200)
        self.detail_label.pack(anchor="e", fill="x", pady=(4, 0))

        card = Card(self, "فاکتورها")
        card.pack(fill="both", expand=True, pady=(8, 0))
        columns = [
            {"key": "date", "title": "تاریخ", "width": 110, "anchor": "e"},
            {"key": "kind", "title": "نوع", "width": 70, "anchor": "center"},
            {"key": "party", "title": "طرف حساب", "width": 200, "anchor": "e"},
            {"key": "no", "title": "شمارهٔ فاکتور", "width": 120, "anchor": "center"},
            {"key": "lines", "title": "اقلام", "width": 80, "anchor": "center",
             "sort": "lines_raw", "numeric": True},
            {"key": "total", "title": "جمع", "width": 140, "anchor": "center",
             "sort": "total_raw", "numeric": True},
            {"key": "profit", "title": "سود", "width": 130, "anchor": "center",
             "sort": "profit_raw", "numeric": True},
            {"key": "note", "title": "توضیح", "width": 180, "anchor": "e"},
        ]
        # ارتفاع ۶ سطر تا دکمه‌های چاپ/ارسال و خلاصهٔ اقلام همیشه در قاب دید بمانند.
        self.tree = SortableTree(card.body, columns, height=6, on_double=self._open,
                                 on_select=self._show_details)
        self.tree.pack(fill="both", expand=True)
        self.tree.tree.tag_configure("sell", foreground=COLORS["ok"])
        self.tree.tree.tag_configure("buy", foreground=COLORS["text"])

        self.refresh()

    # ------------------------------------------------------------------ کمکی
    def _open(self, row):
        invoice_id = row.get("__invoice_id")
        if invoice_id:
            self.app.show_invoice(int(invoice_id))

    def _open_selected(self):
        row = self.tree.selected()
        if not row:
            warn(self, "فاکتور انتخاب نشده", "اول یک فاکتور را از فهرست انتخاب کنید.")
            return
        self._open(row)

    def _schedule_date_refresh(self):
        if not getattr(self, "from_date", None) or not getattr(self, "to_date", None):
            return
        if not self.from_date.is_valid() or not self.to_date.is_valid():
            return
        start, end = self.from_date.get(), self.to_date.get()
        if start and end and _iso(start) > _iso(end):
            return
        if self._date_job:
            try:
                self.after_cancel(self._date_job)
            except tk.TclError:
                pass
        self._date_job = self.after(400, self._refresh_from_dates)

    def _refresh_from_dates(self):
        self._date_job = None
        if self.winfo_exists():
            self.refresh()

    def clear_filters(self):
        self.kind_var.set("همه")
        self.from_date.clear()
        self.to_date.clear()
        self.text_entry.delete(0, "end")
        self.refresh()

    def edit_invoice(self):
        """بارگذاری فاکتور انتخاب‌شده در صفحهٔ خرید/فروش برای ویرایش."""
        row = self.tree.selected()
        if not row:
            warn(self, "فاکتور انتخاب نشده", "اول یک فاکتور را از فهرست انتخاب کنید.")
            return
        invoice_id = int(row["__invoice_id"])
        invoice = self.store.invoice(invoice_id)
        if not invoice:
            return
        kind = "فروش" if invoice["kind"] == "sell" else "خرید"
        if not confirm(
                self, f"ویرایش فاکتور {kind}",
                f"فاکتور {kind} شمارهٔ {invoice['invoice_no'] or '—'} "
                f"(تاریخ {self.fmt.date(invoice['jdate'])}) در صفحهٔ "
                f"«{'فروش' if invoice['kind'] == 'sell' else 'خرید'}» باز می‌شود تا "
                "سطرها را اصلاح کنی.\n\n"
                "با ذخیرهٔ تغییرات، موجودی انبار و سود ماه خودکار اصلاح می‌شود.",
                ok_text="بله، ویرایش کن"):
            return
        self.app.edit_invoice(invoice_id)

    def delete_invoice(self):
        row = self.tree.selected()
        if not row:
            warn(self, "فاکتور انتخاب نشده", "اول یک فاکتور را از فهرست انتخاب کنید.")
            return
        invoice_id = int(row["__invoice_id"])
        invoice = self.store.invoice(invoice_id)
        if not invoice:
            return
        kind = "فروش" if invoice["kind"] == "sell" else "خرید"
        message = (f"فاکتور {kind} شمارهٔ {invoice['invoice_no'] or '—'} "
                   f"به تاریخ {self.fmt.date(invoice['jdate'])} "
                   f"با جمع {self.fmt.money_t(invoice['total'])} حذف شود؟\n\n"
                   "موجودی انبار و سود ماه هم اصلاح می‌شود و این کار برگشت‌پذیر نیست.")
        if not confirm(self, "حذف فاکتور", message, ok_text="بله، حذف کن", danger=True):
            return
        try:
            result = self.store.delete_invoice(invoice_id)
        except StoreError as exc:
            error(self, "حذف نشد", str(exc))
            return
        self.app.refresh_all()
        info(self, "حذف شد",
             f"فاکتور {kind} حذف شد و موجودی {self.fmt.qty(result['products'])} کالا "
             "دوباره محاسبه شد.")

    # ------------------------------------------------------------------ بروزرسانی
    def refresh(self):
        if self._date_job:
            try:
                self.after_cancel(self._date_job)
            except tk.TclError:
                pass
            self._date_job = None
        self.store.products(refresh=True)
        kind = dict(KINDS).get(self.kind_var.get(), "")
        from_date = self.from_date.get()
        to_date = self.to_date.get()
        from_iso = None
        to_iso = None
        if from_date:
            from_iso = _iso(from_date)
        if to_date:
            to_iso = _iso(to_date)
        invoices = self.store.list_invoices(
            kind=kind or None, from_iso=from_iso, to_iso=to_iso,
            text=self.text_entry.get().strip())

        rows = []
        total_sell = 0
        total_profit = 0
        for inv in invoices:
            is_sell = inv["kind"] == "sell"
            if is_sell:
                total_sell += int(inv["total"])
                total_profit += int(inv["profit"])
            rows.append({
                "__iid": str(inv["id"]),
                "__invoice_id": inv["id"],
                "date": self.fmt.date(inv["jdate"]),
                "kind": "فروش" if is_sell else "خرید",
                "party": inv["party"] or "—",
                "no": inv["invoice_no"] or "—",
                "lines": self.fmt.qty(inv["lines"]),
                "total": self.fmt.money(inv["total"]),
                "profit": self.fmt.money(inv["profit"]) if is_sell else "—",
                "note": inv["note"] or "",
                "lines_raw": inv["lines"], "total_raw": inv["total"],
                "profit_raw": inv["profit"],
                "__tags": ("sell",) if is_sell else ("buy",),
            })
        self.tree.set_rows(rows)
        # اولین فاکتور خودکار انتخاب شود تا اقلامش از همان ابتدا دیده شود.
        self.detail_label.configure(text="")
        children = self.tree.tree.get_children()
        if children:
            self.tree.tree.selection_set(children[0])
            self.tree.tree.see(children[0])
            # پر کردن مستقیم، تا حتی وقتی صفحه پس از رفرش هنوز نقشه‌برداری
            # نشده هم اقلام فاکتور نمایش داده شوند.
            self._show_details(self.tree._raw.get(children[0]))
        self.summary.configure(
            text=(f"{self.fmt.qty(len(rows))} فاکتور   •   جمع فروش: "
                  f"{self.fmt.money_t(total_sell)}   •   جمع سود: "
                  f"{self.fmt.money_t(total_profit)}"))

    def _show_details(self, row):
        """خلاصهٔ اقلام فاکتور انتخاب‌شده را بالای فهرست نشان می‌دهد."""
        if not row or not self.winfo_exists():
            return
        self.detail_label.configure(text="")
        invoice_id = row.get("__invoice_id")
        if not invoice_id:
            return
        invoice = self.store.invoice(int(invoice_id))
        if not invoice:
            return
        lines = self.store.invoice_lines(int(invoice_id))
        parts = []
        for line in lines[:4]:
            parts.append(f"{line['product_name']} × {self.fmt.qty(line['qty'])}"
                         f" ({self.fmt.money(line['unit_price'])})")
        if len(lines) > 4:
            parts.append(f"و {self.fmt.qty(len(lines) - 4)} قلم دیگر")
        bits = [f"اقلام فاکتور {invoice.get('invoice_no') or '—'}: " + " • ".join(parts)]
        if int(invoice.get("discount") or 0):
            bits.append(f"تخفیف: {self.fmt.money_t(invoice['discount'])}")
        if int(invoice.get("shipping") or 0):
            bits.append(f"هزینهٔ ارسال: {self.fmt.money_t(invoice['shipping'])}")
        bits.append(f"جمع فاکتور: {self.fmt.money_t(invoice['total'])}")
        if int(invoice.get("paid") or 0):
            bits.append(f"دریافتی نقدی: {self.fmt.money_t(invoice['paid'])}")
        self.detail_label.configure(text="   •   ".join(bits))

    def open_export_dialog(self):
        """پنجرهٔ خروجی/ارسال؛ بدون منوهای اضافی Tk تا در آزمون‌ها محدود نشود."""
        invoice, lines = self._selected_invoice()
        if not invoice:
            return
        dlg = Dialog(self, "خروجی و ارسال فاکتور", width=560)
        ttk.Label(dlg.body,
                  text=(f"فاکتور {invoice.get('invoice_no') or '—'} — "
                        f"{invoice.get('party') or 'بدون طرف حساب'}\n"
                        f"جمع: {self.fmt.money_t(invoice.get('total'))}"),
                  style="Card.TLabel", justify="right").pack(anchor="e", pady=(0, 10))
        ttk.Button(dlg.body, text="📄 ذخیره به PDF", style="Primary.TButton",
                   command=lambda: (dlg.destroy(), self.export_pdf())).pack(
            fill="x", pady=3)
        ttk.Button(dlg.body, text="🧾 چاپ روی چاپگر حرارتی ۸۰ میلی‌متری",
                   command=lambda: (dlg.destroy(), self.print_thermal())).pack(
            fill="x", pady=3)
        ttk.Button(dlg.body, text="💬 ارسال با واتساپ",
                   command=lambda: (dlg.destroy(), self.send_whatsapp())).pack(
            fill="x", pady=3)
        ttk.Button(dlg.body, text="✉️ ارسال با پیامک",
                   command=lambda: (dlg.destroy(), self.send_sms())).pack(
            fill="x", pady=3)
        dlg.add_buttons(ok_text="بستن", cancel_text=None)
        dlg.show()

    def _selected_invoice(self):
        row = self.tree.selected()
        if not row:
            warn(self, "فاکتور انتخاب نشده", "اول یک فاکتور را از فهرست انتخاب کنید.")
            return None, None
        invoice = self.store.invoice(int(row["__invoice_id"]))
        if not invoice:
            return None, None
        return invoice, self.store.invoice_lines(int(invoice["id"]))

    def export_pdf(self):
        invoice, lines = self._selected_invoice()
        if not invoice:
            return
        default = f"فاکتور-{invoice.get('invoice_no') or invoice['id']}.pdf"
        path = filedialog.asksaveasfilename(
            parent=self, title="ذخیرهٔ فاکتور به PDF", defaultextension=".pdf",
            initialfile=default.replace("/", "-"),
            filetypes=[("PDF", "*.pdf"), ("همهٔ فایل‌ها", "*.*")])
        if not path:
            return
        try:
            target = printing.invoice_pdf(invoice, lines, self.store, self.fmt,
                                          path=path)
        except Exception as exc:  # noqa: BLE001
            error(self, "ساخت PDF ممکن نشد", str(exc))
            return
        info(self, "PDF آماده شد", f"فایل ذخیره شد:\n{target}")

    def print_thermal(self):
        invoice, lines = self._selected_invoice()
        if not invoice:
            return
        try:
            printing.print_thermal(invoice, lines, self.store, self.fmt)
        except Exception as exc:  # noqa: BLE001
            error(self, "چاپ حرارتی ممکن نشد", str(exc))

    def send_whatsapp(self):
        invoice, lines = self._selected_invoice()
        if not invoice:
            return
        link = printing.whatsapp_link(invoice, lines, self.store, self.fmt)
        if not link:
            warn(self, "شمارهٔ واتساپ ثبت نشده",
                 "برای این طرف حساب شماره‌ای در صفحهٔ «مشتریان و تأمین‌کنندگان» "
                 "ثبت نشده است. اول شماره‌اش را در همان صفحه وارد کن.")
            return
        try:
            webbrowser.open(link)
        except Exception as exc:  # noqa: BLE001
            error(self, "واتساپ باز نشد", str(exc))

    def send_sms(self):
        invoice, lines = self._selected_invoice()
        if not invoice:
            return
        link = printing.sms_link(invoice, lines, self.store, self.fmt)
        if not link:
            warn(self, "شمارهٔ طرف حساب ثبت نشده",
                 "اول شمارهٔ او را در صفحهٔ «مشتریان و تأمین‌کنندگان» ثبت کن.")
            return
        message = printing.invoice_message(invoice, lines, self.store, self.fmt)
        try:
            opened = webbrowser.open(link)
        except Exception:
            opened = False
        # روی بعضی ویندوزها برنامهٔ پیامک پیش‌فرض وجود ندارد؛ متن آماده در
        # حافظه کپی می‌شود تا کاربر در واتساپ/پیامک بچسباند.
        if not opened:
            try:
                self.clipboard_clear()
                self.clipboard_append(message)
            except tk.TclError:
                pass
            info(self, "متن فاکتور آماده است",
                 "برنامهٔ پیامک پیش‌فرض باز نشد؛ متن فاکتور در حافظه کپی شد.\n"
                 "می‌توانی آن را در پیامک یا واتساپ بچسبانی.\n\n" + message)

    def print_invoice(self):
        row = self.tree.selected()
        if not row:
            warn(self, "فاکتور انتخاب نشده", "اول یک فاکتور را از فهرست انتخاب کنید.")
            return
        invoice_id = int(row["__invoice_id"])
        invoice = self.store.invoice(invoice_id)
        if not invoice:
            return
        lines = self.store.invoice_lines(invoice_id)
        paper = "A4"
        try:
            from tkinter import simpledialog
            choice = simpledialog.askstring(
                "سایز کاغذ", "سایز کاغذ را انتخاب کنید: A4 یا A5", parent=self,
                initialvalue="A4")
            if choice:
                paper = choice.strip().upper()
                if paper not in ("A4", "A5"):
                    paper = "A4"
        except Exception:
            pass
        try:
            printing.print_invoice(invoice, lines, self.store, self.fmt, paper=paper)
        except Exception as exc:
            error(self, "چاپ ممکن نشد", str(exc))


def _iso(date_tuple) -> str:
    from ..core import jalali
    return jalali.gregorian_str_of(date_tuple[0], date_tuple[1], date_tuple[2])
