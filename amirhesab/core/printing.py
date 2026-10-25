# -*- coding: utf-8 -*-
"""تولید خروجی قابل چاپ برای فاکتورها، صورت‌حساب و فهرست‌ها."""

from __future__ import annotations

import html as _html
import tempfile
import webbrowser
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import APP_NAME

_FONT = "Vazirmatn, Vazir, Tahoma, Arial, sans-serif"


def _safe(value: Any) -> str:
    return _html.escape(str(value if value is not None else ""))


def _page(title: str, body: str, paper: str = "A4") -> str:
    margin = "8mm" if str(paper).upper() == "A5" else "15mm"
    font_size = "8.5pt" if str(paper).upper() == "A5" else "10.5pt"
    return f"""<!DOCTYPE html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8">
<title>{_safe(title)}</title>
<style>
@page {{ size: {('A5' if str(paper).upper() == 'A5' else 'A4')}; margin: {margin}; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font-family: {_FONT}; font-size: {font_size};
        color: #16232e; direction: rtl; text-align: right; }}
h1 {{ font-size: 1.5em; margin: 0 0 3mm; }}
h2 {{ font-size: 1.05em; margin: 0 0 2mm; color: #1558c0; }}
.muted {{ color: #5d7488; }}
.brand {{ display: flex; justify-content: space-between; align-items: flex-start;
          border-bottom: 2px solid #1e6feb; padding-bottom: 3mm; margin-bottom: 4mm; }}
.brand strong {{ font-size: 1.25em; }}
.meta {{ display: flex; gap: 6mm; flex-wrap: wrap; margin-bottom: 3mm; font-size: .92em; }}
table {{ width: 100%; border-collapse: collapse; margin-top: 3mm; }}
th, td {{ border: 1px solid #b9c7d6; padding: 1.6mm 2mm; vertical-align: top; }}
th {{ background: #e8eef5; font-weight: 600; }}
tfoot td {{ background: #f7fafc; font-weight: 600; }}
.num {{ font-variant-numeric: tabular-nums; white-space: nowrap; }}
.totals {{ margin-top: 4mm; width: 45%; margin-right: auto; border: 0; }}
.totals td {{ border: 0; padding: 1mm 2mm; }}
.totals tr:last-child td {{ border-top: 1px solid #16232e; font-weight: 700; font-size: 1.1em; }}
.summary {{ display: flex; gap: 4mm; flex-wrap: wrap; margin: 3mm 0; }}
.summary div {{ background: #f2f6fa; border-radius: 2mm; padding: 2mm 3mm; }}
.note {{ margin-top: 4mm; font-size: .9em; color: #5d7488; }}
.negative {{ color: #c0392b; }}
.positive {{ color: #0f7a4f; }}
</style></head>
<body onload="window.print()">
<div class="brand"><div><strong>{_safe(APP_NAME)}</strong><div class="muted">صورت‌حساب و گزارش رسمی</div></div>
<div class="muted">{_safe(title)}</div></div>
{body}
</body></html>"""


def _open_html(html: str, filename: str) -> Path:
    """ذخیره HTML موقت و باز کردن در مرورگر پیش‌فرض برای چاپ."""
    tmp = Path(tempfile.gettempdir()) / "AmirHesab"
    tmp.mkdir(parents=True, exist_ok=True)
    path = tmp / filename
    path.write_text(html, encoding="utf-8")
    try:
        webbrowser.open(f"file://{path.resolve()}")
    except Exception:
        pass
    return path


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
                  store, fmt, paper: str = "A4") -> None:
    """چاپ فاکتور خرید/فروش."""
    kind = "فروش" if invoice.get("kind") == "sell" else "خرید"
    total = int(invoice.get("total") or 0)
    paid = invoice.get("paid")
    rows = []
    for idx, line in enumerate(lines, 1):
        name = line.get("product_name") or line.get("name") or ""
        rows.append(
            "<tr>"
            f"<td class='num'>{idx}</td><td>{_safe(name)}</td>"
            f"<td class='num'>{_safe(fmt.qty(int(line.get('qty') or 0)))}</td>"
            f"<td class='num'>{_money(fmt, line.get('unit_price'))}</td>"
            f"<td class='num'>{_money(fmt, line.get('total'))}</td>"
            "</tr>")
    shop = ""
    try:
        shop = store.shop_name() or ""
    except Exception:
        pass
    body = f"""
<div class="meta"><span>نوع: <b>فاکتور {kind}</b></span>
<span>شماره: <b>{_safe(invoice.get('invoice_no') or '—')}</b></span>
<span>تاریخ: <b>{_safe(fmt.date(invoice.get('jdate') or ''))}</b></span>
<span>طرف حساب: <b>{_safe(invoice.get('party') or '—')}</b></span></div>
{f'<div class="muted">فروشگاه: {_safe(shop)}</div>' if shop else ''}
<table><thead><tr><th>#</th><th>کالا</th><th>تعداد</th><th>قیمت واحد</th><th>جمع</th></tr></thead>
<tbody>{''.join(rows) or '<tr><td colspan="5">سندی ثبت نشده است.</td></tr>'}</tbody></table>
<table class="totals">
<tr><td>جمع کل</td><td class="num">{_money_t(fmt, total)}</td></tr>
{'' if paid is None else f'<tr><td>پرداخت‌شده</td><td class="num">{_money_t(fmt, paid)}</td></tr>'}
{'' if paid is None else f'<tr><td>مانده</td><td class="num">{_money_t(fmt, max(total - int(paid or 0), 0))}</td></tr>'}
</table>
{f'<div class="note">توضیح: {_safe(invoice.get("note"))}</div>' if invoice.get("note") else ''}
"""
    _open_html(_page(f"فاکتور {kind}", body, paper),
               f"invoice_{invoice.get('id') or 'new'}.html")


def print_inventory(products: List[Dict[str, Any]], fmt, paper: str = "A4") -> None:
    """چاپ فهرست موجودی انبار."""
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
    _open_html(_page("فهرست موجودی انبار", body, paper), "inventory_list.html")


def statement_html(statement: Dict[str, Any], store, fmt,
                   paper: str = "A4") -> str:
    """HTML صورت‌حساب یک طرف حساب (برای چاپ یا ذخیرهٔ فایل)."""
    party = statement.get("party") or {}
    rows = statement.get("rows") or []
    shop = ""
    try:
        shop = store.shop_name() or ""
    except Exception:
        pass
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
    body_rows = []
    for r in rows:
        body_rows.append(
            "<tr>"
            f"<td class='num'>{_safe(fmt.date(r.get('jdate') or ''))}</td>"
            f"<td>{_safe(r.get('title') or '')}"
            + (f"<div class='muted'>{_safe(r.get('note'))}</div>" if r.get("note") else "")
            + "</td>"
            f"<td class='num'>{_money(fmt, r.get('debit'))}</td>"
            f"<td class='num'>{_money(fmt, r.get('credit'))}</td>"
            f"<td class='num'>{_money(fmt, r.get('balance'))}</td>"
            "</tr>")
    closing = int(statement.get("closing") or 0)
    closing_class = "positive" if closing > 0 else ("negative" if closing < 0 else "")
    body = f"""
<div class="meta">{''.join(f'<span>{m}</span>' for m in meta)}</div>
{f'<div class="muted">فروشگاه: {_safe(shop)}</div>' if shop else ''}
<div class="summary">
<div>ماندهٔ قبل از بازه: <b>{_money_t(fmt, statement.get('opening'))}</b></div>
<div>جمع بدهکار: <b>{_money_t(fmt, statement.get('debit_total'))}</b></div>
<div>جمع بستانکار: <b>{_money_t(fmt, statement.get('credit_total'))}</b></div>
</div>
<table><thead><tr><th>تاریخ</th><th>شرح</th><th>بدهکار (طلب ما)</th>
<th>بستانکار (بدهی ما)</th><th>مانده</th></tr></thead>
<tbody>{''.join(body_rows) or '<tr><td colspan="5">گردشی در این بازه ثبت نشده است.</td></tr>'}</tbody></table>
<table class="totals">
<tr><td>ماندهٔ پایانی</td><td class="num {closing_class}">{_money_t(fmt, closing)}</td></tr>
<tr><td>وضعیت</td><td class="{closing_class}">{_safe(statement.get('label') or '')}</td></tr>
</table>
<div class="note">مثبت = از این طرف حساب طلب داریم؛ منفی = به او بدهکاریم.
این صورت‌حساب از فاکتورها و پرداخت‌های ثبت‌شده ساخته شده است.</div>
"""
    return _page(f"صورت‌حساب {party.get('name') or ''}", body, paper)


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
                    paper: str = "A4") -> None:
    party = statement.get("party") or {}
    name = str(party.get("name") or "statement")
    safe_name = "".join(ch if ch.isalnum() else "-" for ch in name)[:40]
    _open_html(statement_html(statement, store, fmt, paper),
               f"statement_{safe_name or 'party'}.html")


def save_statement_html(path: str | Path, statement: Dict[str, Any], store,
                        fmt, paper: str = "A4") -> Path:
    path = Path(path)
    path.write_text(statement_html(statement, store, fmt, paper), encoding="utf-8")
    return path


def print_party_list(rows: List[Dict[str, Any]], fmt, paper: str = "A4",
                     title: str = "فهرست حساب مشتریان و تأمین‌کنندگان") -> None:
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
    _open_html(_page(title, body, paper), "party_list.html")


def print_till(rows: List[Dict[str, Any]], summary: Dict[str, Any], fmt,
               paper: str = "A4") -> None:
    body_rows = []
    for r in rows:
        body_rows.append(
            "<tr>"
            f"<td class='num'>{_safe(fmt.date(r.get('jdate') or ''))}</td>"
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
<table><thead><tr><th>تاریخ</th><th>نوع</th><th>شرح / طرف حساب</th><th>دریافت</th>
<th>پرداخت</th><th>ماندهٔ صندوق</th></tr></thead>
<tbody>{''.join(body_rows) or '<tr><td colspan="6">گردشی ثبت نشده است.</td></tr>'}</tbody></table>
<div class="note">ماندهٔ صندوق از موجودی اولیه + دریافت‌ها − پرداخت‌ها به‌دست می‌آید.</div>
"""
    _open_html(_page("دفتر صندوق", body, paper), "till_book.html")
