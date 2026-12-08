# -*- coding: utf-8 -*-
"""تولید خروجی قابل چاپ برای فاکتورها، صورت‌حساب و فهرست‌ها."""

from __future__ import annotations

import base64
import html as _html
import os
import shutil
import subprocess
import tempfile
import webbrowser
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from .. import APP_NAME

_FONT = "Vazirmatn, Vazir, Tahoma, Arial, sans-serif"


def _safe(value: Any) -> str:
    return _html.escape(str(value if value is not None else ""))


def _logo_uri(store=None) -> str:
    """data URI لوگو: اول لوگوی بارگذاری‌شدهٔ فروشگاه، بعد لوگوی پیش‌فرض برنامه."""
    from . import assets

    if store is not None:
        try:
            path = store.shop_logo_path()
        except Exception:
            path = None
        if path:
            try:
                payload = base64.b64encode(Path(path).read_bytes()).decode("ascii")
                return f"data:image/png;base64,{payload}"
            except OSError:
                pass
    return assets.logo_data_uri()


def _shop_fields(store=None) -> Dict[str, str]:
    """نام/تلفن/نشانی فروشگاه و لوگو برای سربرگ همهٔ چاپ‌ها."""
    fields = {"shop_name": "", "shop_phone": "", "shop_address": "",
              "logo_uri": _logo_uri(store)}
    if store is not None:
        try:
            fields["shop_name"] = store.shop_name() or ""
            fields["shop_phone"] = store.shop_phone() or ""
            fields["shop_address"] = store.shop_address() or ""
        except Exception:
            pass
    return fields


_BASE_CSS = """
@page { size: @PAGE_SIZE@; margin: @MARGIN@; }
* { box-sizing: border-box; }
body { margin: 0; font-family: @FONT@; font-size: @FONT_SIZE@;
       color: #16232e; background: #ffffff; direction: rtl; text-align: right;
       line-height: 1.65; }
/* پیش‌نمایش روی صفحه: همان حاشیهٔ کاغذ تا فاکتور به لبهٔ پنجره نچسبد. */
@media screen {
  body { padding: @MARGIN@; max-width: @PAGE_WIDTH@; margin: 0 auto; }
  .brand, .meta, .pay-box, .summary { max-width: 100%; }
  img, table { max-width: 100%; }
}
h1 { font-size: 1.45em; margin: 0 0 3mm; }
h2 { font-size: 1.05em; margin: 0 0 2mm; color: #1558c0; }
.muted { color: #5d7488; }
.num { font-variant-numeric: tabular-nums; white-space: nowrap; }

/* سربرگ: لوگو، نام فروشگاه و مشخصات تماس */
.brand { display: flex; align-items: center; gap: 4mm; justify-content: space-between;
         border-bottom: 2px solid #1e6feb; padding-bottom: 3mm; margin-bottom: 4mm; }
.brand-main { display: flex; align-items: center; gap: 3mm; min-width: 0; }
.brand-logo { width: @LOGO_SIZE@; height: @LOGO_SIZE@; flex: 0 0 auto;
              border-radius: 3mm; }
.brand-text { min-width: 0; }
.brand strong { font-size: 1.22em; display: block; line-height: 1.4; }
.brand .contact { font-size: .86em; color: #4a6076; margin-top: .4mm; }
.brand-side { text-align: left; font-size: .9em; color: #4a6076;
              display: flex; flex-direction: column; gap: .8mm; align-items: flex-end; }
.doc-chip { display: inline-block; background: #1e6feb; color: #fff;
            border-radius: 2mm; padding: 1mm 3mm; font-weight: 700; font-size: .95em; }

/* کادر مشخصات سند */
.meta { display: flex; gap: 4mm; flex-wrap: wrap; margin-bottom: 3mm; font-size: .93em; }
.meta > div { background: #f2f6fa; border: 1px solid #e0e8f2; border-radius: 2mm;
              padding: 1.6mm 2.6mm; flex: 0 1 auto; min-width: 30mm;
              white-space: nowrap; }
.meta span { display: block; color: #5d7488; font-size: .82em; margin-bottom: .6mm; }
.meta b { font-size: 1.02em; }

table { width: 100%; border-collapse: collapse; margin-top: 3mm; }
th, td { border: 1px solid #b9c7d6; padding: 1.6mm 2mm; vertical-align: top; }
th { background: #e8eef5; font-weight: 600; }
tfoot td { background: #f7fafc; font-weight: 600; }
.totals { margin-top: 4mm; width: 52%; margin-right: auto; border: 0;
          table-layout: auto; }
.totals td { border: 0; padding: 1mm 2mm; white-space: nowrap; }
.totals td:last-child { text-align: left; }
.totals tr:last-child td { border-top: 1px solid #16232e; font-weight: 700;
                           font-size: 1.1em; }
.summary { display: flex; gap: 4mm; flex-wrap: wrap; margin: 3mm 0; }
.summary div { background: #f2f6fa; border-radius: 2mm; padding: 2mm 3mm; }
.note { margin-top: 4mm; font-size: .9em; color: #5d7488; }
.negative { color: #c0392b; }
.positive { color: #0f7a4f; }

/* جدول‌های اقلام و گردش: بدون خط دور هر خانه، با ردیف‌های یک‌درمیان رنگی */
table.zebra { border-collapse: collapse; margin-top: 1.5mm; }
table.zebra th, table.zebra td { border: 0; padding: 1.4mm 2mm; vertical-align: top; }
table.zebra thead th { border-bottom: 1px solid #9fb3c8; background: #e8eef5; }
table.zebra tbody tr:nth-child(odd) td { background: #ffffff; }
table.zebra tbody tr:nth-child(even) td { background: #e9eff6; }
/* ستون‌های عددی فاکتور بدون شکستن خط می‌مانند تا قیمت‌ها دو تکه نشوند. */
table.zebra th, table.zebra td.num { white-space: nowrap; }
table.zebra td.name { white-space: normal; }

.entry { margin: 0; }
.entry-head { display: flex; flex-wrap: wrap; gap: 3mm; align-items: baseline;
              padding: 1.2mm 0; font-weight: 600; }
.entry-head .when { color: #1558c0; font-variant-numeric: tabular-nums; }
.entry-head .what { flex: 1; }
.entry-head .chip { font-weight: 600; font-size: .95em; }
.chip.debit { color: #0f7a4f; }
.chip.credit { color: #c0392b; }
.entry-foot { font-size: .92em; color: #33475b; padding: 1mm 0 0; }
hr.sep { border: 0; border-top: 1px dashed #b9c7d6; margin: 2.5mm 0; }
.grand { margin-top: 4mm; font-size: 1.15em; font-weight: 700; }
.status { margin-top: 1mm; font-size: 1.05em; font-weight: 700; }
.status.debtor { color: #0f7a4f; }
.status.creditor { color: #c0392b; }
"""

# --------------------------- بخش‌های مخصوص فاکتور (روشن و قابل فهم برای مشتری)

_INVOICE_CSS = """
.pay-box { display: flex; gap: 3mm; flex-wrap: wrap; margin-top: 4mm;
           page-break-inside: avoid; }
.pay-card { flex: 1 1 46mm; border: 1px solid #d7e0ec; border-radius: 2.5mm;
            padding: 2.4mm 3mm; background: #f7fafd; }
.pay-card .label { font-size: .84em; color: #5d7488; }
.pay-card .value { font-size: 1.22em; font-weight: 700; margin-top: .8mm; }
.pay-card.due { border-color: #f0b4ad; background: #fdf3f2; }
.pay-card.due .value { color: #c0392b; }
.pay-card.cleared { border-color: #b6e3cd; background: #f1fbf6; }
.pay-card.cleared .value { color: #0f7a4f; }
.pay-card.total { border-color: #9fc0f5; background: #eef4ff; }
.pay-card.total .value { color: #1558c0; }
.words { margin-top: 3mm; background: #f7fafd; border: 1px dashed #b9c7d6;
         border-radius: 2mm; padding: 2mm 3mm; font-size: .95em; }
.words b { font-weight: 700; }
.items-note { font-size: .82em; color: #5d7488; margin-top: 1mm; }
.sign-row { display: flex; gap: 8mm; margin-top: 8mm; page-break-inside: avoid; }
.sign-box { flex: 1; border-top: 1px dashed #9fb3c8; padding-top: 1.5mm;
            font-size: .85em; color: #5d7488; text-align: center; }
.footer-note { margin-top: 6mm; padding-top: 2mm; border-top: 1px solid #e0e8f2;
               font-size: .8em; color: #77879a; display: flex;
               justify-content: space-between; gap: 4mm; flex-wrap: wrap; }
.stamp { font-size: .8em; color: #77879a; }

/* روی گوشی یا پنجرهٔ باریک، فاکتور نباید افقی سرریز کند. */
@media screen and (max-width: 620px) {
  .meta > div { flex: 1 1 100%; }
  .totals { width: 100%; }
  .pay-card { flex: 1 1 100%; }
  .sign-row { display: none; }
  table.zebra th, table.zebra td { padding: 1mm; font-size: .9em; }
}
"""

_THERMAL_CSS = """
body { width: 74mm; font-size: 8.4pt; }
.brand { border-bottom: 1px solid #333; padding-bottom: 2mm; margin-bottom: 2mm; }
.brand-logo { width: 11mm; height: 11mm; }
.brand-side { font-size: 8pt; }
.brand strong { font-size: 1.05em; }
h1 { font-size: 1.1em; }
table.zebra th, table.zebra td { padding: 1mm 1mm; font-size: 8pt; }
.meta { display: block; font-size: 8pt; }
.meta > div { display: block; border: 0; background: transparent; padding: .5mm 0;
              min-width: 0; }
.meta span { display: inline; margin: 0 0 0 1mm; }
.totals { width: 100%; }
.pay-card { flex: 1 1 100%; padding: 1.6mm 2mm; }
.pay-card .value { font-size: 1.05em; }
.pay-box { gap: 1.5mm; }
.sign-row { display: none; }
.footer-note { font-size: 7pt; margin-top: 3mm; }
.words { font-size: 8pt; }
.note { font-size: 7.5pt; }
"""

_PRINT_CSS = """
@media print {
  body { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  thead { display: table-header-group; }
  tr, .pay-box, .pay-card, .sign-row, .words { page-break-inside: avoid;
                                               break-inside: avoid; }
  .entry { page-break-inside: avoid; break-inside: avoid; }
}
"""


def _brand_html(title: str, shop_name: str = "", shop_phone: str = "",
                shop_address: str = "", subtitle: str = "",
                side_html: str = "", show_logo: bool = True,
                logo_uri: Optional[str] = None) -> str:
    """سربرگ مشترک همهٔ خروجی‌های چاپی: لوگو، نام فروشگاه و راه تماس."""
    if logo_uri is None:
        logo_uri = _logo_uri()
    if not show_logo:
        logo_uri = ""
    name = _safe(shop_name or APP_NAME)
    logo = (f'<img class="brand-logo" src="{logo_uri}" alt="لوگو">'
            if logo_uri else "")
    contact = " • ".join(part for part in
                         (_safe(shop_phone) if shop_phone else "",
                          _safe(shop_address) if shop_address else "") if part)
    contact_html = f'<div class="contact">{contact}</div>' if contact else ""
    sub_html = (f'<div class="contact">{_safe(subtitle)}</div>' if subtitle else "")
    side = side_html or f'<div class="doc-chip">{_safe(title)}</div>'
    return (f'<div class="brand"><div class="brand-main">{logo}'
            f'<div class="brand-text"><strong>{name}</strong>{sub_html}{contact_html}'
            f'</div></div><div class="brand-side">{side}</div></div>')


def _page(title: str, body: str, paper: str = "A4", thermal: bool = False,
          auto_print: bool = True, shop_name: str = "", shop_phone: str = "",
          shop_address: str = "", subtitle: str = "", extra_css: str = "",
          footer: str = "", show_logo: bool = True,
          side_html: str = "", logo_uri: Optional[str] = None) -> str:
    """پوستهٔ کامل یک صفحهٔ چاپی (A4 / A5 / رول حرارتی ۸۰ میلی‌متری)."""
    is_a5 = str(paper).upper() == "A5"
    margin = "8mm" if is_a5 else "15mm"
    font_size = "9pt" if is_a5 else "10.5pt"
    page_size = "A5" if is_a5 else "A4"
    logo_size = "16mm" if is_a5 else "20mm"
    page_width = "148mm" if is_a5 else "210mm"
    if thermal:
        margin, font_size, page_size, logo_size = "3mm", "8.4pt", "80mm auto", "11mm"
        page_width = "80mm"
    css = (_BASE_CSS.replace("@PAGE_SIZE@", page_size)
           .replace("@MARGIN@", margin)
           .replace("@FONT_SIZE@", font_size)
           .replace("@LOGO_SIZE@", logo_size)
           .replace("@PAGE_WIDTH@", page_width)
           .replace("@FONT@", _FONT))
    css += _PRINT_CSS
    if extra_css:
        css += extra_css
    if thermal:
        css += _THERMAL_CSS
    brand = _brand_html(title, shop_name, shop_phone, shop_address, subtitle,
                        side_html=side_html, show_logo=show_logo,
                        logo_uri=logo_uri)
    return f"""<!DOCTYPE html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_safe(title)}</title>
<style>{css}</style></head>
<body{' onload="window.print()"' if auto_print else ''}>
{brand}
{body}
{footer}
</body></html>"""


def _open_html(html: str, filename: str) -> Path:
    """ذخیره HTML موقت و باز کردن در مرورگر پیش‌فرض برای چاپ."""
    tmp = Path(tempfile.gettempdir()) / "AmirHesab"
    tmp.mkdir(parents=True, exist_ok=True)
    path = tmp / filename
    path.write_text(html, encoding="utf-8")
    try:
        # as_uri() مسیر ویندوز را درست به file:///C:/... تبدیل می‌کند؛
        # file://C:\... قبلی در بعضی مرورگرها مسیر را نمی‌شناخت.
        webbrowser.open(path.resolve().as_uri())
    except Exception:
        pass
    return path


def _paper_for(store, paper: Optional[str]) -> str:
    """اندازهٔ کاغذ چاپ: مقدار صریح، وگرنه تنظیم «paper_size» (A4/A5)."""
    if paper:
        name = str(paper).strip().upper()
        if name in ("A4", "A5"):
            return name
    if store is not None:
        try:
            saved = str(store.setting("paper_size", "A4") or "A4").strip().upper()
        except Exception:
            saved = "A4"
        if saved in ("A4", "A5"):
            return saved
    return "A4"


def _money(fmt, value) -> str:
    try:
        return fmt.money(int(value or 0))
    except Exception:
        return str(value)


def _money_t(fmt, value) -> str:
    try:
        return fmt.money_t(int(value or 0))
    except Exception:
        return str(value)


def print_invoice(invoice: Dict[str, Any], lines: List[Dict[str, Any]],
                  store, fmt, paper: Optional[str] = None) -> None:
    """چاپ فاکتور خرید/فروش با همهٔ جزئیات (اقلام، تخفیف، ارسال، مانده)."""
    html = invoice_html(invoice, lines, store, fmt, paper=_paper_for(store, paper))
    _open_html(html, f"invoice_{invoice.get('id') or 'new'}.html")


def invoice_html(invoice: Dict[str, Any], lines: List[Dict[str, Any]],
                 store, fmt, paper: str = "A4", thermal: bool = False,
                 auto_print: bool = True) -> str:
    """HTML فاکتور با اقلام یک‌درمیان رنگی و خلاصهٔ روشن برای مشتری.

    هدف این قالب «فهمیدن بدون فکر کردن» است: مشتری در یک نگاه می‌بیند چه
    خریده، چقدر بوده، چقدر پرداخت کرده و چقدر مانده — مبلغ کل و مانده با
    کارت‌های بزرگ و مبلغ به حروف، نه در یک ردیف ریز.
    """
    from .ptext import number_to_words_fa

    labels = {"sell": "فروش", "buy": "خرید", "sell_return": "برگشت از فروش",
              "buy_return": "برگشت از خرید"}
    kind_key = str(invoice.get("kind"))
    kind = labels.get(kind_key, "فروش")
    is_sell = kind_key == "sell"
    # سند برگشت: هر سطر فاکتور مبدأ خودش را دارد و ماندهٔ حساب بعد از سند هم
    # روی همان برگه چاپ می‌شود.
    is_return = kind_key in ("sell_return", "buy_return")
    total = int(invoice.get("total") or 0)
    discount = int(invoice.get("discount") or 0)
    shipping = int(invoice.get("shipping") or 0)
    subtotal = sum(int(line.get("total") or 0) for line in lines)
    if not lines:
        subtotal = total + discount - shipping
    paid_raw = invoice.get("paid")
    paid = int(paid_raw or 0)
    remaining = max(total - paid, 0)
    party = str(invoice.get("party") or "—")

    fields = _shop_fields(store)
    shop = fields["shop_name"]
    shop_phone = fields["shop_phone"]
    shop_address = fields["shop_address"]

    # بدهی طرف حساب تا قبل از همین فاکتور و جمع حساب با احتساب آن؛ مبنای
    # محاسبه دقیقاً همان گردش ثبت‌شده در صورت‌حساب است.
    prior_balance = 0
    try:
        prior_balance = int(store.party_balance_before(
            party, str(invoice.get("gdate") or ""), invoice_id=invoice.get("id")))
    except Exception:
        prior_balance = 0
    account_total = prior_balance + remaining

    rows = []
    for idx, line in enumerate(lines, 1):
        name = line.get("product_name") or line.get("name") or ""
        source_cells = ""
        if is_return:
            source_no = line.get("source_invoice_no") or line.get("invoice_no") or "—"
            source_date = line.get("source_jdate") or line.get("invoice_jdate") or ""
            source_cells = (f"<td class='num'>{_safe(source_no)}</td>"
                            f"<td class='num'>{_safe(fmt.date(source_date) if source_date else '—')}</td>")
        rows.append(
            "<tr>"
            f"<td class='num'>{fmt.qty(idx)}</td><td class='name'>{_safe(name)}</td>"
            f"<td class='num'>{_safe(fmt.qty(int(line.get('qty') or 0)))}</td>"
            f"<td class='num'>{_money(fmt, line.get('unit_price'))}</td>"
            f"<td class='num'>{_money(fmt, line.get('total'))}</td>"
            f"{source_cells}"
            "</tr>")

    totals = [f'<tr><td>جمع کالاها</td><td class="num">{_money_t(fmt, subtotal)}</td></tr>']
    if discount:
        totals.append(f'<tr><td>تخفیف</td><td class="num">− {_money_t(fmt, discount)}</td></tr>')
    if shipping:
        totals.append(f'<tr><td>هزینهٔ ارسال</td><td class="num">+ {_money_t(fmt, shipping)}</td></tr>')
    totals.append(f'<tr><td><b>مبلغ کل فاکتور</b></td>'
                  f'<td class="num"><b>{_money_t(fmt, total)}</b></td></tr>')
    if paid_raw is not None:
        paid_label = "پرداختی نقدی هنگام ثبت" if is_return else "پرداخت‌شده"
        due_row_label = "باقی‌ماندهٔ سند برگشت" if is_return else "مانده (بدهی طرف حساب)"
        totals.append(f'<tr><td>{paid_label}</td><td class="num">{_money_t(fmt, paid)}</td></tr>')
        totals.append(f'<tr><td>{due_row_label}</td>'
                      f'<td class="num">{_money_t(fmt, remaining)}</td></tr>')
    if is_return:
        account_after = int(invoice.get("account_after") or 0)
        totals.append('<tr><td><b>مانده حساب بعد از ثبت این سند</b></td>'
                      f'<td class="num"><b>{_money_t(fmt, account_after)}</b></td></tr>')
    if is_sell:
        totals.append('<tr><td>بدهی قبلی (تا قبل از این فاکتور)</td>'
                      f'<td class="num">{_money_t(fmt, prior_balance)}</td></tr>')
        totals.append('<tr><td><b>جمع حساب مشتری با احتساب بدهی قبلی</b></td>'
                      f'<td class="num"><b>{_money_t(fmt, account_total)}</b></td></tr>')

    # کارت‌های خلاصه: خواناترین بخش فاکتور
    due_class = "due" if remaining else "cleared"
    if is_return:
        account_after = int(invoice.get("account_after") or 0)
        if account_after > 0:
            after_label = "طلب ما بعد از این سند"
        elif account_after < 0:
            after_label = "بدهی ما بعد از این سند"
        else:
            after_label = "تسویه بعد از این سند"
        pay_cards = (
            '<div class="pay-box">'
            f'<div class="pay-card total"><div class="label">مبلغ سند برگشت</div>'
            f'<div class="value">{_money_t(fmt, total)}</div></div>'
            f'<div class="pay-card"><div class="label">پرداختی نقدی</div>'
            f'<div class="value">{_money_t(fmt, paid)}</div></div>'
            f'<div class="pay-card {due_class}"><div class="label">{after_label}</div>'
            f'<div class="value">{_money_t(fmt, abs(account_after))}</div></div>'
            '</div>')
    else:
        due_label = "مانده بدهی شما" if remaining else "تسویه‌شده"
        pay_cards = (
            '<div class="pay-box">'
            f'<div class="pay-card total"><div class="label">مبلغ کل فاکتور</div>'
            f'<div class="value">{_money_t(fmt, total)}</div></div>'
            f'<div class="pay-card"><div class="label">پرداخت‌شده</div>'
            f'<div class="value">{_money_t(fmt, paid)}</div></div>'
            f'<div class="pay-card {due_class}"><div class="label">{due_label}</div>'
            f'<div class="value">{_money_t(fmt, remaining)}</div></div>'
            '</div>')

    words = number_to_words_fa(total)
    words_html = (f'<div class="words">مبلغ به حروف: '
                  f'<b>{_safe(words)} تومان</b></div>' if words else "")

    # تاریخ و شمارهٔ فاکتور در سمت چپ سربرگ (کنار نام فروشگاه) چاپ می‌شوند.
    side_html = (
        f'<div class="doc-chip">فاکتور {kind}</div>'
        f'<div style="margin-top:.8mm">شمارهٔ فاکتور: '
        f'<b>{_safe(invoice.get("invoice_no") or "—")}</b></div>'
        f'<div>تاریخ: <b>{_safe(fmt.date(invoice.get("jdate") or ""))}</b></div>')
    meta = [
        f'<div><span>نوع سند</span><b>فاکتور {kind}</b></div>',
        f'<div><span>{"خریدار" if is_sell else "فروشنده / طرف حساب"}</span>'
        f'<b>{_safe(party)}</b></div>',
    ]
    items_note = (f'<div class="items-note">تعداد اقلام: '
                  f'{fmt.qty(len(lines))} قلم — مبالغ به تومان است.</div>')
    note_html = (f'<div class="note">توضیح: {_safe(invoice.get("note"))}</div>'
                 if invoice.get("note") else "")
    sign_html = (
        '<div class="sign-row">'
        '<div class="sign-box">مهر و امضای فروشنده</div>'
        '<div class="sign-box">امضای خریدار</div>'
        '</div>')
    stamp = ""
    try:
        stamp = fmt.today_label()
    except Exception:
        stamp = ""
    footer = (
        '<div class="footer-note">'
        f'<span class="stamp">تاریخ چاپ: {_safe(stamp)}</span>'
        '<span>با تشکر از خرید شما — این فاکتور سند رسمی حساب شماست.</span>'
        '</div>')

    source_heads = ("<th>شمارهٔ فاکتور مبدأ</th><th>تاریخ فاکتور مبدأ</th>"
                    if is_return else "")
    source_cols = ('<col style="width:26mm"><col style="width:22mm">'
                   if is_return else "")
    column_count = 7 if is_return else 5
    empty_row = f'<tr><td colspan="{column_count}">سندی ثبت نشده است.</td></tr>'
    body = f"""
<div class="meta">{''.join(meta)}</div>
<table class="zebra">
<colgroup><col style="width:9mm"><col><col style="width:16mm">
<col style="width:32mm"><col style="width:32mm">{source_cols}</colgroup>
<thead><tr><th>#</th><th>شرح کالا / خدمت</th><th>تعداد</th>
<th>قیمت واحد (تومان)</th><th>جمع (تومان)</th>{source_heads}</tr></thead>
<tbody>{''.join(rows) or empty_row}</tbody></table>
{items_note}
<table class="totals">
{''.join(totals)}
</table>
{pay_cards}
{words_html}
{note_html}
{sign_html}
<div class="note">این فاکتور سند حساب شماست؛ در صورت اختلاف با فروشگاه تماس بگیرید.</div>
"""

    return _page(f"فاکتور {kind}", body, paper, thermal=thermal,
                 auto_print=auto_print, shop_name=shop, shop_phone=shop_phone,
                 shop_address=shop_address,
                 subtitle="فروش قطعات و لوازم موبایل" if not shop else "",
                 extra_css=_INVOICE_CSS, footer=footer, side_html=side_html,
                 logo_uri=fields["logo_uri"])


def thermal_invoice_html(invoice: Dict[str, Any], lines: List[Dict[str, Any]],
                         store, fmt) -> str:
    """نسخهٔ جمع‌وجور فاکتور برای چاپگر حرارتی ۸۰ میلی‌متری."""
    return invoice_html(invoice, lines, store, fmt, thermal=True)


def print_thermal(invoice: Dict[str, Any], lines: List[Dict[str, Any]],
                  store, fmt) -> None:
    """باز کردن نسخهٔ ۸۰ میلی‌متری در مرورگر برای چاپ روی چاپگر حرارتی.

    اندازهٔ صفحه در CSS روی 80mm تنظیم شده است؛ در پنجرهٔ چاپ مرورگر، همان
    چاپگر حرارتی را انتخاب کن تا فاکتور کوتاه و بدون کاغذ هدر چاپ شود.
    """
    _open_html(thermal_invoice_html(invoice, lines, store, fmt),
               f"thermal_invoice_{invoice.get('id') or 'new'}.html")


def invoice_pdf(invoice: Dict[str, Any], lines: List[Dict[str, Any]], store, fmt,
                path: str | Path | None = None,
                paper: Optional[str] = None) -> Path:
    """ساخت PDF واقعی از فاکتور با Edge/Chrome نصب‌شده روی ویندوز.

    اگر مرورگری برای تبدیل HTML به PDF پیدا نشود، خطای فارسی با راهنمای
    روشن داده می‌شود (به‌جای اینکه فایل ناقص ساخته شود).
    """
    target = Path(path) if path else (
        Path(tempfile.gettempdir()) / "AmirHesab" /
        f"invoice-{invoice.get('invoice_no') or invoice.get('id') or 'new'}.pdf")
    target.parent.mkdir(parents=True, exist_ok=True)
    html = invoice_html(invoice, lines, store, fmt, auto_print=False,
                        paper=_paper_for(store, paper))
    html_path = target.with_suffix(".html")
    html_path.write_text(html, encoding="utf-8")
    browser = _browser_executable()
    if not browser:
        raise RuntimeError(
            "برای ساخت PDF، Microsoft Edge یا Google Chrome لازم است و روی این "
            "رایانه پیدا نشد. فایل HTML فاکتور ساخته شد؛ می‌تونی آن را در مرورگر "
            "باز کنی و با «چاپ → ذخیره به PDF» ذخیره کنی.\n\n"
            f"{html_path}")
    try:
        result = subprocess.run(
            [browser, "--headless=new", "--disable-gpu", "--no-first-run",
             "--no-pdf-header-footer", f"--print-to-pdf={target}",
             html_path.resolve().as_uri()],
            capture_output=True, text=True, timeout=90, check=False)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"ساخت PDF انجام نشد: {exc}") from exc
    if not target.exists() or target.stat().st_size == 0:
        detail = (result.stderr or result.stdout or "").strip()[-500:]
        raise RuntimeError("ساخت PDF انجام نشد؛ مرورگر فایلی نساخت.\n" + detail)
    return target


def _browser_executable() -> Optional[str]:
    """مسیر Edge/Chrome برای تبدیل HTML به PDF (بدون نصب چیز اضافه)."""
    candidates = []
    if os.name == "nt":
        for env in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
            base = os.environ.get(env)
            if not base:
                continue
            candidates.extend([
                str(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
                str(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"),
            ])
    for name in ("msedge", "microsoft-edge", "google-chrome", "chrome", "chromium"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    return None


def _party_phone(store, party: str) -> str:
    try:
        row = store.party_by_name(party) or {}
        return str(row.get("phone") or "").strip()
    except Exception:
        return ""


def _whatsapp_number(phone: str) -> str:
    """شمارهٔ موبایل ایران را به قالب بین‌المللی wa.me تبدیل می‌کند."""
    digits = "".join(ch for ch in str(phone) if ch.isdigit())
    digits = digits.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
    if digits.startswith("0098"):
        digits = digits[4:]
        return "98" + digits
    if digits.startswith("98") and not digits.startswith("980"):
        return digits
    if digits.startswith("0"):
        return "98" + digits[1:]
    if digits.startswith("9") and len(digits) == 10:
        return "98" + digits
    return digits


def invoice_message(invoice: Dict[str, Any], lines: List[Dict[str, Any]],
                    store, fmt) -> str:
    """متن پیام فاکتور برای پیامک/واتساپ."""
    try:
        shop = store.shop_name() or APP_NAME
    except Exception:
        shop = APP_NAME
    total = int(invoice.get("total") or 0)
    paid = int(invoice.get("paid") or 0)
    labels = {"sell": "فروش", "buy": "خرید", "sell_return": "برگشت از فروش",
              "buy_return": "برگشت از خرید"}
    kind = labels.get(str(invoice.get("kind")), "فاکتور")
    parts = [f"{shop}", f"فاکتور {kind} شمارهٔ {invoice.get('invoice_no') or '—'}",
             f"تاریخ: {fmt.date(invoice.get('jdate') or '')}"]
    if invoice.get("party"):
        parts.append(f"طرف حساب: {invoice.get('party')}")
    for line in lines[:5]:
        parts.append(f"• {line.get('product_name') or line.get('name') or ''} × "
                     f"{fmt.qty(int(line.get('qty') or 0))} = "
                     f"{fmt.money(int(line.get('total') or 0))} تومان")
    if len(lines) > 5:
        parts.append(f"و {fmt.qty(len(lines) - 5)} قلم دیگر")
    parts.append(f"جمع کل: {fmt.money_t(total)}")
    if paid:
        parts.append(f"پرداخت‌شده: {fmt.money_t(paid)}")
    remaining = max(total - paid, 0)
    if remaining:
        parts.append(f"مانده: {fmt.money_t(remaining)}")
    parts.append("با تشکر")
    return "\n".join(parts)


def whatsapp_link(invoice: Dict[str, Any], lines: List[Dict[str, Any]], store,
                  fmt) -> str:
    """لینک واتساپ با متن آمادهٔ فاکتور (خالی = شمارهٔ طرف حساب ثبت نشده)."""
    phone = _whatsapp_number(_party_phone(store, str(invoice.get("party") or "")))
    if not phone:
        return ""
    return f"https://wa.me/{phone}?text={quote(invoice_message(invoice, lines, store, fmt))}"


def sms_link(invoice: Dict[str, Any], lines: List[Dict[str, Any]], store, fmt) -> str:
    """لینک پیامک با متن آمادهٔ فاکتور (روی ویندوز اگر پیامک پیش‌فرض نبود، متن کپی می‌شود)."""
    phone = "".join(ch for ch in _party_phone(store, str(invoice.get("party") or ""))
                    if ch.isdigit())
    if not phone:
        return ""
    return f"sms:{phone}?body={quote(invoice_message(invoice, lines, store, fmt))}"


def print_return(ret: Dict[str, Any], lines: List[Dict[str, Any]], store, fmt) -> None:
    """چاپ سند برگشت از فروش/خرید."""
    text = return_html(ret, lines, store, fmt)
    _open_html(text, f"return_{ret.get('id') or 'new'}.html")


def return_html(ret: Dict[str, Any], lines: List[Dict[str, Any]], store, fmt,
                thermal: bool = False) -> str:
    """HTML سند برگشت (همان قالب فاکتور با عنوان برگشت)."""
    invoice = dict(ret)
    invoice.setdefault("invoice_no", ret.get("return_no"))
    invoice.setdefault("paid", ret.get("refund"))
    invoice["kind"] = ret.get("kind") or "sell_return"
    # ماندهٔ حساب بعد از ثبت سند برگشت، برای چاپ روی همان برگه
    try:
        invoice["account_after"] = int(store.party_balance_after(
            str(ret.get("party") or ""), str(ret.get("gdate") or "")))
    except Exception:
        invoice["account_after"] = 0
    body_lines = []
    for line in lines:
        body_lines.append({
            "product_name": line.get("product_name"), "qty": line.get("qty"),
            "unit_price": line.get("unit_price"), "total": line.get("total"),
            # فاکتور مبدأ همین سطر (ممکن است هر سطر از فاکتور دیگری باشد)
            "source_invoice_no": line.get("invoice_no") or "",
            "source_jdate": line.get("invoice_jdate") or ""})
    return invoice_html(invoice, body_lines, store, fmt, thermal=thermal)


def inventory_html(products: List[Dict[str, Any]], fmt, store=None,
                   paper: Optional[str] = None) -> str:
    paper = _paper_for(store, paper)
    """HTML فهرست موجودی انبار با سربرگ فروشگاه."""
    rows = []
    total_value = 0
    for idx, p in enumerate(products, 1):
        stock = int(p.get("stock") or 0)
        avg = int(p.get("avg_cost") or 0)
        val = stock * avg
        total_value += val
        rows.append(
            "<tr>"
            f"<td class='num'>{idx}</td><td>{_safe(p.get('name'))}</td>"
            f"<td>{_safe(p.get('brand') or '')}</td>"
            f"<td class='num'>{_safe(fmt.qty(stock))}</td>"
            f"<td class='num'>{_money(fmt, avg)}</td>"
            f"<td class='num'>{_money_t(fmt, val)}</td></tr>")
    body = f"""
<h2>فهرست موجودی انبار</h2>
<table><thead><tr><th>#</th><th>کالا</th><th>برند/شرکت</th><th>موجودی</th>
<th>میانگین خرید</th><th>ارزش</th></tr></thead>
<tbody>{''.join(rows) or '<tr><td colspan="6">انبار خالی است.</td></tr>'}</tbody></table>
<table class="totals"><tr><td>جمع ارزش کل</td><td class="num">{_money_t(fmt, total_value)}</td></tr></table>
"""
    fields = _shop_fields(store)
    return _page("فهرست موجودی انبار", body, paper, **fields)


def print_inventory(products: List[Dict[str, Any]], fmt,
                    paper: Optional[str] = None, store=None) -> None:
    """چاپ فهرست موجودی انبار."""
    _open_html(inventory_html(products, fmt, store, paper), "inventory_list.html")


def _report_rows_html(rows: List[tuple], cls: str = "") -> str:
    """جدول دوستونی «عنوان/مبلغ» برای خلاصهٔ گزارش."""
    body = "".join(f"<tr><td>{_safe(label)}</td><td class='num'>{value}</td></tr>"
                   for label, value in rows)
    return f"<table class='{cls}'><tbody>{body}</tbody></table>"


def _report_categories_html(title: str, rows: List[Dict[str, Any]], label: str,
                            total: int, fmt) -> str:
    """جدول سرفصل‌ها (قبض، اجاره، اقلام مصرفی، …) با جمع کل زیرش."""
    if not rows:
        return ""
    body = "".join(
        "<tr>"
        f"<td>{_safe(row.get('category') or 'دسته‌بندی‌نشده')}</td>"
        f"<td class='num'>{_safe(fmt.qty(row.get('count') or 0))}</td>"
        f"<td class='num'>{_money(fmt, row.get('amount') or 0)}</td>"
        "</tr>" for row in rows)
    return (f"<h2>{_safe(title)}</h2>"
            "<table><thead><tr><th>سرفصل</th><th>تعداد</th><th>مبلغ</th></tr></thead>"
            f"<tbody>{body}</tbody>"
            "<tfoot><tr><th>جمع کل</th>"
            f"<th class='num'>{_safe(fmt.qty(sum(int(r.get('count') or 0) for r in rows)))}</th>"
            f"<th class='num'>{_money_t(fmt, total)}</th></tr></tfoot></table>"
            f"<p class='muted'>جمع کل {_safe(label)} در این دوره: {_money_t(fmt, total)}</p>")


def report_html(report: Dict[str, Any], fmt, store=None, detailed: bool = False,
                paper: Optional[str] = None) -> str:
    """برگهٔ چاپی گزارش دوره.

    ``detailed=False``: خلاصهٔ یک‌صفحه‌ای (جمع‌های مالی + سرفصل هزینه‌ها).
    ``detailed=True``: همان خلاصه به‌همراه ماه‌های دوره، ریز اقلام هر سرفصل،
    خدمات، فروش به تفکیک کالا، فروش روزانه و فهرست اسناد.
    """
    paper = _paper_for(store, paper)
    value = int(report.get("net_profit") or 0)
    summary_rows = [
        ("فروش کالا", _money_t(fmt, report.get("sell_total") or 0)),
        ("برگشت از فروش", _money_t(fmt, report.get("return_total") or 0)),
        ("فروش خالص", _money_t(fmt, report.get("net_sales") or 0)),
        ("بهای تمام‌شدهٔ کالای فروش‌رفته", _money_t(fmt, report.get("sell_cost") or 0)),
        ("سود ناخالص کالا", _money_t(fmt, report.get("gross_profit") or 0)),
        ("درآمد خدمات", _money_t(fmt, report.get("service_total") or 0)),
        ("جمع هزینه‌ها", _money_t(fmt, report.get("expense_total") or 0)),
        ("سود خالص دوره", _money_t(fmt, value)),
    ]
    head = (f"<h2>خلاصهٔ مالی دوره</h2>"
            f"<p class='muted'>{_safe(report.get('label') or '')} "
            f"({_safe(fmt.qty(report.get('days') or 0))} روز) • "
            f"{_safe(fmt.qty(report.get('sell_count') or 0))} فاکتور فروش • "
            f"{_safe(fmt.qty(report.get('expense_count') or 0))} هزینه ثبت‌شده</p>"
            + _report_rows_html(summary_rows, "totals"))
    parts = [head,
             _report_categories_html("هزینه‌ها به تفکیک سرفصل", report.get("expenses") or [],
                                     "هزینه", int(report.get("expense_total") or 0), fmt),
             _report_categories_html("درآمد خدمات به تفکیک سرفصل", report.get("services") or [],
                                     "درآمد خدمات", int(report.get("service_total") or 0), fmt)]
    if detailed:
        months = report.get("months") or []
        if months:
            rows = "".join(
                "<tr>"
                f"<td>{_safe(item.get('label') or '')}</td>"
                f"<td class='num'>{_money(fmt, item.get('sell_total') or 0)}</td>"
                f"<td class='num'>{_money(fmt, item.get('profit') or 0)}</td>"
                f"<td class='num'>{_money(fmt, item.get('service') or 0)}</td>"
                f"<td class='num'>{_money(fmt, item.get('expense') or 0)}</td>"
                f"<td class='num'>{_money(fmt, item.get('net_profit') or 0)}</td>"
                "</tr>" for item in months)
            parts.append(
                "<h2>ماه‌های دوره</h2>"
                "<table><thead><tr><th>ماه</th><th>فروش کالا</th><th>سود کالا</th>"
                "<th>خدمات</th><th>هزینه</th><th>سود خالص</th></tr></thead>"
                f"<tbody>{rows}</tbody></table>")

        # ریز اقلام هر سرفصل هزینه: «اجاره مغازه» چه چیزهایی و چه مبلغی
        items = report.get("expense_items") or []
        grouped: Dict[str, List[Dict[str, Any]]] = {}
        for item in items:
            grouped.setdefault(str(item.get("category") or ""), []).append(item)
        if grouped:
            parts.append("<h2>ریز هزینه‌ها بر اساس سرفصل</h2>")
            for category, entries in grouped.items():
                body = "".join(
                    "<tr>"
                    f"<td class='num'>{_safe(fmt.date(str(entry.get('jdate') or '')))}"
                    "</td>"
                    f"<td>{_safe(entry.get('title') or '')}"
                    f"{' — ' + _safe(entry.get('party')) if entry.get('party') else ''}"
                    "</td>"
                    f"<td class='num'>{_money(fmt, entry.get('amount') or 0)}</td></tr>"
                    for entry in entries)
                total = sum(int(entry.get("amount") or 0) for entry in entries)
                parts.append(
                    f"<h3>سرفصل: {_safe(category or 'دسته‌بندی‌نشده')}</h3>"
                    "<table><thead><tr><th>تاریخ</th><th>شرح</th><th>مبلغ</th></tr></thead>"
                    f"<tbody>{body}</tbody><tfoot><tr><th>جمع این سرفصل</th><th></th>"
                    f"<th class='num'>{_money_t(fmt, total)}</th></tr></tfoot></table>")

        products = report.get("products") or []
        if products:
            body = "".join(
                "<tr>"
                f"<td>{_safe(item.get('name') or '')}</td>"
                f"<td class='num'>{_safe(fmt.qty(item.get('qty') or 0))}</td>"
                f"<td class='num'>{_money(fmt, item.get('sell_total') or 0)}</td>"
                f"<td class='num'>{_money(fmt, item.get('cost') or 0)}</td>"
                f"<td class='num'>{_money(fmt, item.get('profit') or 0)}</td></tr>"
                for item in products)
            parts.append(
                "<h2>فروش به تفکیک کالا</h2>"
                "<table><thead><tr><th>کالا</th><th>تعداد</th><th>جمع فروش</th>"
                "<th>بهای تمام‌شده</th><th>سود</th></tr></thead>"
                f"<tbody>{body}</tbody></table>")

        series = report.get("series") or []
        if series:
            body = "".join(
                "<tr>"
                f"<td class='num'>{_safe(fmt.date(str(day.get('jdate') or '')))}</td>"
                f"<td class='num'>{_money(fmt, day.get('sell_total') or 0)}</td>"
                f"<td class='num'>{_money(fmt, day.get('profit') or 0)}</td>"
                f"<td class='num'>{_money(fmt, day.get('service') or 0)}</td>"
                f"<td class='num'>{_money(fmt, day.get('expense') or 0)}</td>"
                f"<td class='num'>{_money(fmt, day.get('net_profit') or 0)}</td></tr>"
                for day in series)
            parts.append(
                "<h2>فروش و سود روزانه</h2>"
                "<table><thead><tr><th>تاریخ</th><th>فروش</th><th>سود کالا</th>"
                "<th>خدمات</th><th>هزینه</th><th>سود خالص</th></tr></thead>"
                f"<tbody>{body}</tbody></table>")

        documents = report.get("documents") or []
        if documents:
            shown = documents[:400]
            body = "".join(
                "<tr>"
                f"<td class='num'>{_safe(fmt.date(str(doc.get('jdate') or '')))}</td>"
                f"<td>{_safe(doc.get('kind_label') or '')}</td>"
                f"<td>{_safe(doc.get('title') or '')}</td>"
                f"<td>{_safe(doc.get('party') or '—')}</td>"
                f"<td class='num'>{_money(fmt, doc.get('amount') or 0)}</td></tr>"
                for doc in shown)
            note = ""
            if len(documents) > len(shown):
                note = (f"<p class='muted'>‏{_safe(fmt.qty(len(documents) - len(shown)))} "
                        "سند قدیمی‌تر در این برگه چاپ نشده است.</p>")
            parts.append(
                "<h2>فهرست اسناد دوره</h2>"
                "<table><thead><tr><th>تاریخ</th><th>نوع</th><th>عنوان</th>"
                "<th>طرف حساب</th><th>مبلغ</th></tr></thead>"
                f"<tbody>{body}</tbody></table>{note}")
    kind = "گزارش مالی با جزئیات" if detailed else "گزارش مالی خلاصه"
    footer = ("<p class='muted'>این گزارش از اطلاعات ثبت‌شده در برنامه تهیه شده و "
              "برای پیوست اظهارنامه و گزارش‌های مالیاتی قابل استفاده است.</p>")
    fields = _shop_fields(store)
    return _page(kind, "".join(parts) + footer, paper,
                 subtitle=report.get("label") or "", side_html="", **fields)


def print_report(report: Dict[str, Any], fmt, store=None, detailed: bool = False,
                 paper: Optional[str] = None) -> Path:
    """باز کردن برگهٔ چاپی گزارش در مرورگر (چاپ با Ctrl+P)."""
    suffix = "details" if detailed else "summary"
    filename = (f"report-{report.get('from_iso') or 'from'}-"
                f"{report.get('to_iso') or 'to'}-{suffix}.html")
    return _open_html(report_html(report, fmt, store, detailed, paper), filename)


def statement_flow_labels(party_kind: str) -> tuple[str, str]:
    """برچسب «جمع دریافتی/پرداختی» بر اساس نقش طرف حساب.

    خروجی: (برچسب جمع بستانکار، برچسب جمع بدهکار). برای مشتری، بستانکار یعنی
    دریافتی از او؛ برای تأمین‌کننده، بستانکار یعنی پرداختی به او.
    """
    if str(party_kind or "") == "supplier":
        return "جمع پرداختی‌ها", "جمع دریافتی‌ها"
    return "جمع دریافتی‌ها", "جمع پرداختی‌ها"


def statement_status_text(party: str, closing: int, fmt=None) -> str:
    """جملهٔ وضعیت حساب: «... تومان بدهکار است / طلبکار است / تسویه است»."""
    name = str(party or "").strip() or "این طرف حساب"
    amount = (_money_t(fmt, abs(int(closing))) if fmt is not None
              else f"{abs(int(closing)):,} تومان")
    if closing > 0:
        return f"«{name}» {amount} بدهکار است"
    if closing < 0:
        return f"«{name}» {amount} طلبکار است"
    return f"حساب «{name}» تسویه است"


def statement_html(statement: Dict[str, Any], store, fmt,
                   paper: str = "A4") -> str:
    """HTML صورت‌حساب یک طرف حساب.

    هر سند یک بلوک است: تاریخ و شمارهٔ فاکتور/سند، بعد اقلام همان فاکتور با
    قیمت هر قلم، نهایتاً جمع و مانده؛ بلوک‌ها با یک خط فاصله از هم جدا می‌شوند.
    """
    party = statement.get("party") or {}
    rows = statement.get("rows") or []
    fields = _shop_fields(store)
    shop = fields["shop_name"]
    shop_phone = fields["shop_phone"]
    shop_address = fields["shop_address"]
    meta = [f"طرف حساب: <b>{_safe(party.get('name') or '—')}</b>",
            f"نوع: <b>{_safe(party.get('kind_label') or '—')}</b>"]
    if party.get("phone"):
        meta.append(f"تلفن: <b>{_safe(party['phone'])}</b>")
    if party.get("address"):
        meta.append(f"نشانی: <b>{_safe(party['address'])}</b>")
    if statement.get("from_iso") or statement.get("to_iso"):
        meta.append("بازه: <b>"
                    + _safe(fmt.date(_jdate(statement.get("from_iso"))) if statement.get("from_iso") else "ابتدا")
                    + " تا "
                    + _safe(fmt.date(_jdate(statement.get("to_iso"))) if statement.get("to_iso") else "امروز")
                    + "</b>")
    blocks = []
    for r in rows:
        kind = str(r.get("kind") or "")
        debit = int(r.get("debit") or 0)
        credit = int(r.get("credit") or 0)
        balance = int(r.get("balance") or 0)
        head = [f"<span class='when'>{_safe(fmt.date(r.get('jdate') or ''))}</span>",
                f"<span class='what'>{_safe(r.get('title') or '')}</span>"]
        if kind == "invoice":
            if debit:
                head.append(f"<span class='chip debit'>بدهکار {_money_t(fmt, debit)}</span>")
            else:
                head.append(f"<span class='chip credit'>بستانکار {_money_t(fmt, credit)}</span>")
        elif kind == "service":
            head.append(f"<span class='chip debit'>مبلغ خدمت {_money_t(fmt, debit)}</span>")
        else:
            word = "دریافت" if credit else "پرداخت"
            head.append(f"<span class='chip {'credit' if credit else 'debit'}'>"
                        f"{word} {_money_t(fmt, credit or debit)}</span>")
            # شمارهٔ سند جدا از عنوان چاپ شود تا در صورت‌حساب چاپی هم دیده شود.
            if r.get("ref"):
                head.append(f"<span class='chip'>سند {_safe(r['ref'])}</span>")

        items_html = ""
        items = r.get("items") or []
        if items:
            item_rows = "".join(
                "<tr>"
                f"<td>{_safe(i.get('product_name') or '')}</td>"
                f"<td class='num'>{_safe(fmt.qty(int(i.get('qty') or 0)))}</td>"
                f"<td class='num'>{_money(fmt, i.get('unit_price'))}</td>"
                f"<td class='num'>{_money(fmt, i.get('total'))}</td>"
                "</tr>" for i in items)
            items_html = ("<table class='zebra'><thead><tr><th>کالا</th><th>تعداد</th>"
                          "<th>قیمت واحد (تومان)</th><th>جمع (تومان)</th></tr></thead>"
                          f"<tbody>{item_rows}</tbody></table>")

        foot = []
        if kind == "invoice":
            foot.append(f"جمع فاکتور: <b>{_money_t(fmt, debit or credit)}</b>")
            if int(r.get("discount") or 0):
                foot.append(f"تخفیف {_money_t(fmt, r['discount'])}")
            if int(r.get("shipping") or 0):
                foot.append(f"هزینهٔ ارسال {_money_t(fmt, r['shipping'])}")
        elif kind == "service":
            foot.append(f"دریافتی نقدی: <b>{_money_t(fmt, credit)}</b>")
            foot.append(f"ماندهٔ خدمت: <b>{_money_t(fmt, max(debit - credit, 0))}</b>")
        note = str(r.get("user_note") if kind == "service" else r.get("note") or "")
        if note:
            foot.append(("بابت: " if kind == "payment" else "") + _safe(note))
        foot.append(f"ماندهٔ حساب: <b>{_money_t(fmt, balance)}</b>")
        blocks.append("<div class='entry'>"
                      f"<div class='entry-head'>{''.join(head)}</div>"
                      f"{items_html}"
                      f"<div class='entry-foot'>{' — '.join(foot)}</div>"
                      "</div><hr class='sep'>")

    closing = int(statement.get("closing") or 0)
    status = statement_status_text(str(party.get("name") or ""), closing, fmt)
    status_class = "debtor" if closing > 0 else ("creditor" if closing < 0 else "")
    credit_label, debit_label = statement_flow_labels(party.get("kind") or "")
    totals = (("جمع فاکتورها", statement.get("invoice_total", 0)),
              ("جمع خدمات", statement.get("service_total", 0)),
              (credit_label, statement.get("receipt_total", 0)),
              (debit_label, statement.get("payment_total", 0)))
    # هر چهار جمع همیشه چاپ می‌شوند (حتی صفر) تا صورت‌حساب کامل باشد
    total_rows = "".join(f"<tr><td>{label}</td><td class='num'>{_money_t(fmt, value)}</td></tr>"
                         for label, value in totals)
    body = f"""
<div class="meta">{''.join(f'<span>{m}</span>' for m in meta)}</div>
<div class="summary">
<div>ماندهٔ قبل از بازه: <b>{_money_t(fmt, statement.get('opening'))}</b></div>
<div>جمع بدهکار: <b>{_money_t(fmt, statement.get('debit_total'))}</b></div>
<div>جمع بستانکار: <b>{_money_t(fmt, statement.get('credit_total'))}</b></div>
</div>
{''.join(blocks) or '<div class="muted">گردشی در این بازه ثبت نشده است.</div>'}
<table class="totals">
{total_rows}
<tr><td>جمع کل</td><td class="num">{_money_t(fmt, closing)}</td></tr>
</table>
<div class="status {status_class}">{_safe(status)}</div>
<div class="note">مثبت = از این طرف حساب طلب داریم؛ منفی = به او بدهکاریم.
این صورت‌حساب از فاکتورها، خدمات و پرداخت‌های ثبت‌شده ساخته شده است.</div>
"""
    try:
        stamp = fmt.today_label()
    except Exception:
        stamp = ""
    side_html = ('<div class="doc-chip">صورت‌حساب</div>'
                 f'<div style="margin-top:.8mm">تاریخ چاپ: <b>{_safe(stamp)}</b></div>')
    return _page(f"صورت‌حساب {party.get('name') or ''}", body, paper,
                 shop_name=shop, shop_phone=shop_phone, shop_address=shop_address,
                 side_html=side_html, logo_uri=fields["logo_uri"])


def _jdate(gdate: Optional[str]) -> str:
    if not gdate:
        return ""
    try:
        import datetime as _dt
        from . import jalali
        return jalali.format_j(*jalali.to_jalali(
            _dt.date.fromisoformat(str(gdate))))
    except Exception:
        return str(gdate)


def print_statement(statement: Dict[str, Any], store, fmt,
                    paper: Optional[str] = None) -> None:
    paper = _paper_for(store, paper)
    party = statement.get("party") or {}
    name = str(party.get("name") or "statement")
    safe_name = "".join(ch if ch.isalnum() else "-" for ch in name)[:40]
    _open_html(statement_html(statement, store, fmt, paper),
               f"statement_{safe_name or 'party'}.html")


def save_statement_html(path: str | Path, statement: Dict[str, Any], store,
                        fmt, paper: Optional[str] = None) -> Path:
    path = Path(path)
    path.write_text(statement_html(statement, store, fmt, _paper_for(store, paper)),
                    encoding="utf-8")
    return path


def party_list_html(rows: List[Dict[str, Any]], fmt, store=None,
                    paper: Optional[str] = None,
                    title: str = "فهرست حساب مشتریان و تأمین‌کنندگان") -> str:
    paper = _paper_for(store, paper)
    """HTML فهرست حساب طرف حساب‌ها با سربرگ فروشگاه."""
    body_rows = []
    total_receivable = 0
    total_payable = 0
    for r in rows:
        balance = int(r.get("balance") or 0)
        if balance > 0:
            total_receivable += balance
        else:
            total_payable += -balance
        cls = "positive" if balance > 0 else ("negative" if balance < 0 else "")
        body_rows.append(
            "<tr>"
            f"<td>{_safe(r.get('name'))}</td><td>{_safe(r.get('kind_label'))}</td>"
            f"<td class='num'>{_safe(r.get('phone') or '')}</td>"
            f"<td class='num'>{_safe(fmt.qty(r.get('invoice_count') or 0))}</td>"
            f"<td class='num'>{_safe(fmt.date(r.get('last_jdate') or ''))}</td>"
            f"<td class='num {cls}'>{_money_t(fmt, balance)}</td>"
            "</tr>")
    body = f"""
<h2>{_safe(title)}</h2>
<table><thead><tr><th>نام</th><th>نوع</th><th>تلفن</th><th>تعداد سند</th>
<th>آخرین گردش</th><th>مانده (مثبت = طلب ما)</th></tr></thead>
<tbody>{''.join(body_rows) or '<tr><td colspan="6">طرف حسابی ثبت نشده است.</td></tr>'}</tbody></table>
<div class="summary">
<div>جمع طلب از مشتریان: <b>{_money_t(fmt, total_receivable)}</b></div>
<div>جمع بدهی به تأمین‌کنندگان: <b>{_money_t(fmt, total_payable)}</b></div>
</div>
"""
    fields = _shop_fields(store)
    return _page(title, body, paper, **fields)


def print_party_list(rows: List[Dict[str, Any]], fmt,
                     paper: Optional[str] = None,
                     title: str = "فهرست حساب مشتریان و تأمین‌کنندگان",
                     store=None) -> None:
    _open_html(party_list_html(rows, fmt, store, paper, title), "party_list.html")


def till_html(rows: List[Dict[str, Any]], summary: Dict[str, Any], fmt,
              store=None, paper: Optional[str] = None) -> str:
    paper = _paper_for(store, paper)
    """HTML دفتر صندوق با سربرگ فروشگاه."""
    body_rows = []
    for r in rows:
        body_rows.append(
            "<tr>"
            f"<td class='num'>{_safe(fmt.date(r.get('jdate') or ''))}</td>"
            f"<td class='num'>{_safe(r.get('ref') or '—')}</td>"
            f"<td>{_safe(r.get('label'))}</td>"
            f"<td>{_safe(r.get('description') or '')}"
            + (f"<div class='muted'>{_safe(r.get('party'))}</div>" if r.get("party") else "")
            + "</td>"
            f"<td class='num'>{_money(fmt, r.get('amount')) if r.get('direction') == 'in' else ''}</td>"
            f"<td class='num'>{_money(fmt, r.get('amount')) if r.get('direction') == 'out' else ''}</td>"
            f"<td class='num'>{_money(fmt, r.get('balance'))}</td>"
            "</tr>")
    body = f"""
<h2>دفتر صندوق فروشگاه</h2>
<div class="summary">
<div>موجودی صندوق: <b>{_money_t(fmt, summary.get('balance'))}</b></div>
<div>دریافت‌های بازه: <b>{_money_t(fmt, summary.get('in_total'))}</b></div>
<div>پرداخت‌های بازه: <b>{_money_t(fmt, summary.get('out_total'))}</b></div>
</div>
<table><thead><tr><th>تاریخ</th><th>شمارهٔ سند</th><th>نوع</th>
<th>شرح / طرف حساب</th><th>دریافت</th><th>پرداخت</th><th>ماندهٔ صندوق</th></tr></thead>
<tbody>{''.join(body_rows) or '<tr><td colspan="7">گردشی ثبت نشده است.</td></tr>'}</tbody></table>
<div class="note">ماندهٔ صندوق از موجودی اولیه + دریافت‌ها − پرداخت‌ها به‌دست می‌آید.</div>
"""
    fields = _shop_fields(store)
    return _page("دفتر صندوق", body, paper, **fields)


def print_till(rows: List[Dict[str, Any]], summary: Dict[str, Any], fmt,
               paper: Optional[str] = None, store=None) -> None:
    _open_html(till_html(rows, summary, fmt, store, paper), "till_book.html")
