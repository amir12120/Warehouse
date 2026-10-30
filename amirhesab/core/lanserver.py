"""نمایش موبایلی روی شبکهٔ محلی (فقط خواندنی).

یک وب‌سرور کوچک با کتابخانهٔ استاندارد Python راه می‌افتد و صفحه‌ای سازگار با
موبایل نشان می‌دهد: فروش امروز، سود ماه، صندوق، بدهکاران، چک‌های نزدیک سررسید
و آخرین فاکتورها. هیچ داده‌ای از این مسیر تغییر نمی‌کند و هر درخواست باید
توکن داشته باشد (توکن در تنظیمات ساخته و نمایش داده می‌شود).

این سرور فقط وقتی برنامه باز است کار می‌کند و برای دیدن فروش‌ها از گوشی در
همان وای‌فای فروشگاه است. برای «همگام‌سازی ابری»، پوشهٔ پشتیبان خودکار را
داخل OneDrive / Google Drive بگذار تا نسخهٔ تاریخ‌دار به ابر هم برود.
"""

from __future__ import annotations

import html as _html
import json
import secrets
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

from . import jalali
from .services import Store


def lan_ip() -> str:
    """آدرس IPv4 این رایانه در شبکهٔ محلی (برای باز کردن از گوشی)."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("8.8.8.8", 80))
            return str(sock.getsockname()[0])
        finally:
            sock.close()
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"


def make_token() -> str:
    return secrets.token_urlsafe(16)


class _Handler(BaseHTTPRequestHandler):
    server_version = "AmirHesabMobile/1.0"

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003 - بی‌صدا
        return

    # ------------------------------------------------------------ ابزار
    def _token(self, query: Dict[str, list]) -> str:
        return str((query.get("t") or query.get("token") or [""])[0])

    def _authorized(self, query: Dict[str, list]) -> bool:
        return secrets.compare_digest(self._token(query), self.server.token)  # type: ignore[attr-defined]

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, payload: Dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _with_store(self):
        server = self.server
        store = Store(Path(server.db_path), auto_backup=False, auto_repair=False)  # type: ignore[attr-defined]
        return store

    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if not self._authorized(query):
            if parsed.path in ("/", "/index.html"):
                body = _denied_page().encode("utf-8")
                self._send(403, body, "text/html; charset=utf-8")
            else:
                self._json({"ok": False, "error": "توکن نامعتبر است."}, 403)
            return
        try:
            if parsed.path in ("/", "/index.html"):
                page = _mobile_page(self.server.token)  # type: ignore[attr-defined]
                self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
                return
            if parsed.path == "/api/health":
                self._json({"ok": True, "app": "AmirHesab"})
                return
            if parsed.path == "/api/summary":
                with self.server.lock:  # type: ignore[attr-defined]
                    self._json(self._summary())
                return
            if parsed.path == "/api/sales":
                days = 7
                try:
                    days = min(max(int((query.get("days") or ["7"])[0]), 1), 90)
                except ValueError:
                    pass
                with self.server.lock:  # type: ignore[attr-defined]
                    self._json(self._sales(days))
                return
            self._json({"ok": False, "error": "مسیر پیدا نشد."}, 404)
        except Exception as exc:  # noqa: BLE001 - صفحهٔ خطا به‌جای قطع اتصال
            self._json({"ok": False, "error": f"خطای خواندن اطلاعات: {exc}"}, 500)

    # ------------------------------------------------------------ داده‌ها
    def _summary(self) -> Dict[str, Any]:
        store = self._with_store()
        try:
            today = store.day_summary()
            month = store.month_totals(*jalali.today()[:2])
            debts = store.party_balances(only="receivable")[:10]
            cheques = store.cheque_reminders(days=7)
            return {
                "ok": True,
                "shop": store.shop_name(),
                "generated_at": jalali.format_j(*jalali.today(), fa=False),
                "today": {
                    "jdate": today.get("jdate") or jalali.format_j(*jalali.today()),
                    "sell_total": int(today.get("sell_total") or 0),
                    "profit": int(today.get("profit") or 0),
                    "service_total": int(today.get("service_total") or 0),
                    "expense_total": int(today.get("expense_total") or 0),
                    "net_profit": int(today.get("net_profit") or 0),
                    "invoices": int(today.get("invoices") or 0),
                },
                "month": {
                    "label": month.get("label"),
                    "sell_total": int(month.get("sell_total") or 0),
                    "profit": int(month.get("profit") or 0),
                    "service_total": int(month.get("service_total") or 0),
                    "expense_total": int(month.get("expense_total") or 0),
                    "net_profit": int(month.get("net_profit") or 0),
                    "return_total": int(month.get("return_total") or 0),
                },
                "cash_balance": int(store.cash_balance()),
                "receivables": int(store.receivables_total()),
                "payables": int(store.payables_total()),
                "low_stock": int(store.overview().get("low_stock_count") or 0),
                "debts": [{"name": d["name"], "balance": int(d["balance"]),
                           "phone": d.get("phone") or ""} for d in debts],
                "cheques": [{"party": c["party"], "amount": int(c["amount"]),
                             "due": c["jdate"], "direction": c["direction_label"],
                             "state": c["due_label"]} for c in cheques],
            }
        finally:
            store.close()

    def _sales(self, days: int) -> Dict[str, Any]:
        store = self._with_store()
        try:
            series = store.daily_profit_series(days)[-days:]
            invoices = store.list_invoices(kind="sell", limit=15)
            return {
                "ok": True,
                "days": days,
                "series": [{
                    "date": item["jdate"],
                    "sell": int(item["sell_total"]),
                    "return": int(item["return_total"]),
                    "service": int(item["service"]),
                    "expense": int(item["expense"]),
                    "net": int(item["net_profit"]),
                } for item in series],
                "invoices": [{
                    "date": inv["jdate"], "no": inv["invoice_no"],
                    "party": inv["party"] or "—", "total": int(inv["total"]),
                    "paid": int(inv.get("paid") or 0),
                    "remaining": int(inv.get("remaining") or 0),
                } for inv in invoices],
            }
        finally:
            store.close()


class LanServer:
    """وب‌سرور فقط‌خواندنی موبایل، در یک رشتهٔ پس‌زمینه."""

    def __init__(self, db_path: str | Path, token: str, port: int = 8765):
        self.db_path = str(db_path)
        self.token = token or make_token()
        self.port = int(port)
        self.httpd: Optional[ThreadingHTTPServer] = None
        self.thread: Optional[threading.Thread] = None
        self.error = ""

    def start(self) -> bool:
        if self.httpd is not None:
            return True
        try:
            server = ThreadingHTTPServer(("0.0.0.0", int(self.port)), _Handler)
            server.daemon_threads = True
            server.db_path = self.db_path  # type: ignore[attr-defined]
            server.token = self.token  # type: ignore[attr-defined]
            server.lock = threading.Lock()  # type: ignore[attr-defined]
            server.allow_reuse_address = True
            self.httpd = server
            self.thread = threading.Thread(target=server.serve_forever,
                                           name="AmirHesabLan", daemon=True)
            self.thread.start()
            self.port = int(server.server_address[1])
            self.error = ""
            return True
        except OSError as exc:
            self.error = str(exc)
            self.httpd = None
            return False

    def stop(self) -> None:
        if self.httpd is None:
            return
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:
            pass
        self.httpd = None
        self.thread = None

    def URL(self) -> str:
        return f"http://{lan_ip()}:{self.port}/?t={self.token}"  # noqa: N802


def _denied_page() -> str:
    return ("<!DOCTYPE html><html lang='fa' dir='rtl'><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<body style='font-family:Tahoma;background:#eef2f7;padding:2rem'>"
            "<h2>دسترسی نیاز به توکن دارد</h2>"
            "<p>لینک کامل را از تنظیمات برنامه، بخش «نمایش موبایلی» کپی کنید.</p>"
            "</body></html>")


def _mobile_page(token: str) -> str:
    safe_token = _html.escape(token)
    return """<!DOCTYPE html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>فروشگاه من</title>
<style>
:root { --bg:#eef2f7; --card:#fff; --text:#16232e; --muted:#5d7488; --line:#d8e2ec;
        --ok:#0f7a4f; --bad:#c0392b; --brand:#1e6feb; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--text);
       font-family:Vazirmatn,Tahoma,Arial,sans-serif; padding:12px 12px 32px; }
header { display:flex; justify-content:space-between; align-items:center;
         padding:14px 16px; border-radius:18px; color:#fff;
         background:linear-gradient(135deg,#1b2a38,#1e6feb); box-shadow:0 8px 22px #1e6feb33; }
header h1 { font-size:1.05rem; margin:0; }
header small { opacity:.8; }
.grid { display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-top:12px; }
.card { background:var(--card); border-radius:16px; padding:12px 14px;
        box-shadow:0 6px 18px #16232e14, inset 0 1px 0 #fff; }
.card .label { color:var(--muted); font-size:.72rem; }
.card .value { font-size:1.08rem; font-weight:700; margin-top:4px; }
.wide { grid-column:1/-1; }
.ok { color:var(--ok); } .bad { color:var(--bad); }
h2 { font-size:.92rem; margin:18px 4px 8px; color:var(--muted); font-weight:600; }
.list { background:var(--card); border-radius:16px; overflow:hidden;
        box-shadow:0 6px 18px #16232e14; }
.row { display:flex; justify-content:space-between; gap:8px; padding:11px 14px;
       border-bottom:1px solid var(--line); font-size:.85rem; }
.row:last-child { border-bottom:0; }
.row .sub { color:var(--muted); font-size:.72rem; margin-top:2px; }
.empty { padding:16px; color:var(--muted); font-size:.82rem; text-align:center; }
.chart { display:flex; align-items:flex-end; gap:4px; height:90px; padding:8px 4px 0; }
.chart div { flex:1; min-width:3px; border-radius:4px 4px 0 0; background:var(--ok); }
.chart div.neg { background:var(--bad); }
footer { text-align:center; color:var(--muted); font-size:.7rem; margin-top:18px; }
.error { background:#fdecea; color:var(--bad); padding:10px 14px; border-radius:12px;
         margin-top:12px; display:none; }
@media (min-width:560px) { body { max-width:640px; margin:0 auto; } }
</style></head>
<body>
<header><div><h1 id="shop">فروشگاه</h1><small id="date"></small></div>
        <div style="font-size:1.6rem">📱</div></header>
<div class="error" id="error"></div>
<div class="grid">
  <div class="card"><div class="label">فروش امروز</div><div class="value" id="today-sell">—</div></div>
  <div class="card"><div class="label">سود خالص امروز</div><div class="value ok" id="today-net">—</div></div>
  <div class="card"><div class="label">سود خالص این ماه</div><div class="value" id="month-net">—</div></div>
  <div class="card"><div class="label">موجودی صندوق</div><div class="value" id="cash">—</div></div>
  <div class="card"><div class="label">طلب از مشتریان</div><div class="value ok" id="receivable">—</div></div>
  <div class="card"><div class="label">بدهی به تأمین‌کنندگان</div><div class="value bad" id="payable">—</div></div>
  <div class="card wide"><div class="label">روند سود ۷ روز اخیر</div>
    <div class="chart" id="chart"></div></div>
</div>
<h2>آخرین فاکتورها</h2>
<div class="list" id="invoices"><div class="empty">در حال خواندن…</div></div>
<h2>بدهکاران</h2>
<div class="list" id="debts"><div class="empty">در حال خواندن…</div></div>
<h2>چک‌های نزدیک سررسید</h2>
<div class="list" id="cheques"><div class="empty">در حال خواندن…</div></div>
<footer>نمایش فقط‌خواندنی — به‌روزرسانی خودکار هر ۶۰ ثانیه<br>برنامهٔ حسابداری و انبارداری امیر</footer>
<script>
const TOKEN = "__TOKEN__";
const fmt = n => (Number(n||0)).toLocaleString("fa-IR");
const money = n => fmt(n) + " تومان";
const esc = s => String(s??"").replace(/[&<>"']/g,
  ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
async function get(path) {
  const r = await fetch(path + (path.includes("?") ? "&" : "?") + "t=" + encodeURIComponent(TOKEN),
                         {cache:"no-store"});
  if (!r.ok) throw new Error("خطا " + r.status);
  return await r.json();
}
function row(title, sub, value) {
  return `<div class="row"><div><div>${esc(title)}</div>
          <div class="sub">${esc(sub||"")}</div></div>
          <div>${esc(value)}</div></div>`;
}
async function load() {
  try {
    const s = await get("/api/summary");
    document.getElementById("shop").textContent = s.shop || "فروشگاه";
    document.getElementById("date").textContent = s.today.jdate;
    document.getElementById("today-sell").textContent = money(s.today.sell_total);
    const net = document.getElementById("today-net");
    net.textContent = money(s.today.net_profit);
    net.className = "value " + (s.today.net_profit >= 0 ? "ok" : "bad");
    document.getElementById("month-net").textContent = money(s.month.net_profit);
    document.getElementById("cash").textContent = money(s.cash_balance);
    document.getElementById("receivable").textContent = money(s.receivables);
    document.getElementById("payable").textContent = money(s.payables);
    const sales = await get("/api/sales?days=7");
    const max = Math.max(...sales.series.map(x => Math.abs(x.net)), 1);
    document.getElementById("chart").innerHTML = sales.series.map(x => {
      const h = Math.max(Math.round(Math.abs(x.net)/max*80), 2);
      return `<div class="${x.net < 0 ? "neg" : ""}" style="height:${h}px"
                 title="${x.date}: ${money(x.net)}"></div>`;
    }).join("");
    document.getElementById("invoices").innerHTML = sales.invoices.length
      ? sales.invoices.map(inv => row(inv.party,
          `${inv.date} • ${inv.no} • مانده ${money(inv.remaining)}`,
          money(inv.total))).join("")
      : '<div class="empty">فاکتوری ثبت نشده است</div>';
    document.getElementById("debts").innerHTML = s.debts.length
      ? s.debts.map(d => row(d.name, d.phone || "بدون شماره", money(d.balance))).join("")
      : '<div class="empty">بدهکاری نیست</div>';
    document.getElementById("cheques").innerHTML = s.cheques.length
      ? s.cheques.map(c => row(c.party, `${c.direction} • ${c.due} • ${c.state}`,
                               money(c.amount))).join("")
      : '<div class="empty">چک نزدیک سررسیدی نیست</div>';
    document.getElementById("error").style.display = "none";
  } catch (err) {
    const box = document.getElementById("error");
    box.textContent = "ارتباط با برنامه برقرار نشد: " + err.message;
    box.style.display = "block";
  }
}
load();
setInterval(load, 60000);
</script></body></html>""".replace("__TOKEN__", safe_token)
