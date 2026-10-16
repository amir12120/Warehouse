# -*- coding: utf-8 -*-
"""تولید خروجی قابل چاپ برای فاکتورها و فهرست موجودی."""

from __future__ import annotations

import os
import tempfile
import webbrowser
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import APP_NAME


def _open_html(html: str, filename: str) -> None:
    """ذخیره HTML موقت و باز کردن در مرورگر پیش‌فرض برای چاپ."""
    try:
        tmp = Path(tempfile.gettempdir()) / "AmirHesab"
        tmp.mkdir(parents=True, exist_ok=True)
        path = tmp / filename
        path.write_text(html, encoding="utf-8")
        webbrowser.open(f"file://{path.resolve()}")
    except Exception:
        pass


def print_invoice(invoice: Dict[str, Any], lines: List[Dict[str, Any]],
                  store, fmt, paper: str = "A4") -> None:
    """چاپ فاکتور خرید/فروش."""
    kind = "فروش" if invoice.get("kind") == "sell" else "خرید"
    total = int(invoice.get("total") or 0)
    profit = int(invoice.get("profit") or 0)
    css_a4 = "body{margin:20mm;font-family:Tahoma,Arial,sans-serif;font-size:11pt;direction:rtl;text-align:right} table{width:100%;border-collapse:collapse;margin-top:10mm} th,td{border:1px solid #000;padding:4pt;font-size:10pt} .header{margin-bottom:5mm} .totals{margin-top:5mm;text-align:left}"
    css_a5 = "body{margin:10mm;font-family:Tahoma,Arial,sans-serif;font-size:9pt;direction:rtl;text-align:right} table{width:100%;border-collapse:collapse;margin-top:5mm} th,td{border:1px solid #000;padding:2pt;font-size:8pt} .header{margin-bottom:3mm} .totals{margin-top:3mm;text-align:left}"
    css = css_a5 if paper.upper() == "A5" else css_a4
    rows = []
    for idx, line in enumerate(lines, 1):
        name = line.get("product_name") or line.get("name") or ""
        qty = fmt.qty(int(line.get("qty") or 0)) if hasattr(fmt, "qty") else str(line.get("qty") or 0)
        price = fmt.money(int(line.get("unit_price") or 0)) if hasattr(fmt, "money") else str(line.get("unit_price") or 0)
        t = fmt.money(int(line.get("total") or 0)) if hasattr(fmt, "money") else str(line.get("total") or 0)
        rows.append(f"<tr><td>{idx}</td><td>{name}</td><td>{qty}</td><td>{price}</td><td>{t}</td></tr>")
    html = f"""<!DOCTYPE html><html lang="fa" dir="rtl"><head><meta charset="utf-8"><title>فاکتور {kind}</title><style>{css}</style></head>
    <body onload="window.print()">
    <div class="header">
    <div><strong>{APP_NAME}</strong></div>
    <div>نوع: {kind} | شماره: {invoice.get('invoice_no') or '—'} | تاریخ: {invoice.get('jdate') or ''}</div>
    <div>طرف حساب: {invoice.get('party') or '—'} | توضیح: {invoice.get('note') or '—'}</div>
    </div>
    <table>
    <thead><tr><th>#</th><th>کالا</th><th>تعداد</th><th>قیمت واحد</th><th>جمع</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
    </table>
    <div class="totals">جمع کل: {fmt.money_t(total) if hasattr(fmt, 'money_t') else total}</div>
    """
    if kind == "فروش" and profit:
        html += f"<div class=\"totals\">سود: {fmt.money_t(profit) if hasattr(fmt, 'money_t') else profit}</div>"
    html += "</body></html>"
    _open_html(html, f"invoice_{invoice.get('id') or 'new'}.html")


def print_inventory(products: List[Dict[str, Any]], fmt, paper: str = "A4") -> None:
    """چاپ فهرست موجودی انبار."""
    css_a4 = "body{margin:15mm;font-family:Tahoma,Arial,sans-serif;font-size:10pt;direction:rtl;text-align:right} table{width:100%;border-collapse:collapse;margin-top:5mm} th,td{border:1px solid #000;padding:3pt;font-size:9pt} .header{margin-bottom:3mm}"
    css_a5 = "body{margin:8mm;font-family:Tahoma,Arial,sans-serif;font-size:8pt;direction:rtl;text-align:right} table{width:100%;border-collapse:collapse;margin-top:3mm} th,td{border:1px solid #000;padding:2pt;font-size:7pt} .header{margin-bottom:2mm}"
    css = css_a5 if paper.upper() == "A5" else css_a4
    rows = []
    total_value = 0
    for idx, p in enumerate(products, 1):
        stock = int(p.get("stock") or 0)
        avg = int(p.get("avg_cost") or 0)
        val = stock * avg
        total_value += val
        rows.append(
            f"<tr><td>{idx}</td><td>{p.get('name')}</td><td>{p.get('brand') or ''}</td>"
            f"<td>{fmt.qty(stock) if hasattr(fmt,'qty') else stock}</td>"
            f"<td>{fmt.money(avg) if hasattr(fmt,'money') else avg}</td>"
            f"<td>{fmt.money_t(val) if hasattr(fmt,'money_t') else val}</td></tr>"
        )
    html = f"""<!DOCTYPE html><html lang="fa" dir="rtl"><head><meta charset="utf-8"><title>فهرست موجودی انبار</title><style>{css}</style></head>
    <body onload="window.print()">
    <div class="header"><strong>{APP_NAME}</strong> - فهرست موجودی انبار</div>
    <table>
    <thead><tr><th>#</th><th>کالا</th><th>برند/شرکت</th><th>موجودی</th><th>میانگین خرید</th><th>ارزش</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
    </table>
    <div style="margin-top:5mm;text-align:left">جمع ارزش کل: {fmt.money_t(total_value) if hasattr(fmt,'money_t') else total_value}</div>
    </body></html>"""
    _open_html(html, "inventory_list.html")
