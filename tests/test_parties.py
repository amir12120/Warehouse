"""تست دفتر طرف حساب‌ها، پرداخت‌ها و صندوق.

این تست‌ها همان سناریوی واقعی مغازه را می‌سازند: خرید نسیه، فروش نسیه،
دریافت/پرداخت جزئی و صورت‌حساب با ماندهٔ شناور.
"""

from __future__ import annotations

import csv
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core import jalali  # noqa: E402
from amirhesab.core.services import Store, StoreError  # noqa: E402


class PartyTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-party-"))
        self.store = Store(self.tmp / "test.db", auto_backup=False)
        self.jy, self.jm, self.jd = 1405, 3, 10

    def tearDown(self):
        self.store.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def buy(self, qty=10, price=1000, paid=None, party="تأمین‌کننده تست",
            day=5):
        return self.store.add_purchase(
            [{"name": "کالای تست", "qty": qty, "unit_price": price}],
            self.jy, self.jm, day, party=party, paid=paid)

    def ensure_stock(self, qty=50):
        product = self.store.find_product("کالای تست")
        if not product:
            pid = self.store.save_product("کالای تست")
            self.store.add_adjustment(int(pid), new_qty=qty, note="موجودی تست")
            product = self.store.product(int(pid))
        return product

    def sell(self, qty=2, price=1500, paid=None, party="مشتری تست", day=20):
        product = self.ensure_stock()
        return self.store.add_sale(
            [{"product_id": int(product["id"]), "qty": qty, "unit_price": price}],
            self.jy, self.jm, day, party=party, paid=paid)


class TestInvoicePayments(PartyTestBase):
    def test_partial_purchase_creates_supplier_debt_and_cash_out(self):
        result = self.buy(qty=10, price=1000, paid=4000)
        self.assertEqual(int(result["paid"]), 4000)
        self.assertEqual(int(result["remaining"]), 6000)
        self.assertEqual(self.store.cash_balance(), -4000)
        party = self.store.party_by_name("تأمین‌کننده تست")
        self.assertIsNotNone(party)
        self.assertEqual(party["kind"], "supplier")
        self.assertEqual(self.store.party_balance("تأمین‌کننده تست"), -6000)
        self.assertEqual(self.store.payables_total(), 6000)
        self.assertEqual(self.store.receivables_total(), 0)

    def test_partial_sale_creates_customer_receivable(self):
        self.buy(qty=10, price=1000, paid=10000)
        result = self.sell(qty=2, price=1500, paid=1000)
        self.assertEqual(int(result["remaining"]), 2000)
        self.assertEqual(self.store.receivables_total(), 2000)
        self.assertEqual(self.store.party_balance("مشتری تست"), 2000)
        # خرید نقدی ۱۰۰۰۰ از صندوق رفت و فروش نقدی ۱۰۰۰ برگشت
        self.assertEqual(self.store.cash_balance(), -9000)

    def test_full_payment_default_keeps_balance_zero(self):
        self.buy(qty=2, price=1000)
        self.assertEqual(self.store.party_balance("تأمین‌کننده تست"), 0)
        self.assertEqual(self.store.cash_balance(), -2000)

    def test_payment_linked_to_invoice_updates_remaining(self):
        result = self.sell(qty=2, price=1500, paid=1000)
        invoice_id = int(result["invoice_id"])
        self.assertEqual(self.store.invoice_remaining(invoice_id), 2000)
        self.store.add_payment(
            "in", 1500, self.jy, self.jm, 21, party="مشتری تست",
            invoice_id=invoice_id, method="card", note="دریافت با کارت")
        self.assertEqual(self.store.invoice_remaining(invoice_id), 500)
        self.assertEqual(self.store.party_balance("مشتری تست"), 500)
        with self.assertRaises(StoreError):
            self.store.add_payment("in", 501, self.jy, self.jm, 21,
                                   party="مشتری تست", invoice_id=invoice_id)

    def test_wrong_direction_for_invoice_is_rejected(self):
        result = self.buy(qty=1, price=1000, paid=0)
        with self.assertRaises(StoreError):
            self.store.add_payment("in", 10, self.jy, self.jm, 6,
                                   party="تأمین‌کننده تست",
                                   invoice_id=int(result["invoice_id"]))

    def test_editing_invoice_replaces_linked_payment(self):
        result = self.sell(qty=2, price=1500, paid=500)
        invoice_id = int(result["invoice_id"])
        product = self.store.find_product("کالای تست")
        self.assertTrue(product)  # فروش بدون خرید قبلی مجاز است (موجودی منفی)
        self.store.update_invoice(
            invoice_id,
            [{"product_id": int(product["id"]), "qty": 2, "unit_price": 2000}],
            self.jy, self.jm, 20, party="مشتری تست", paid=2500)
        self.assertEqual(self.store.invoice_paid(invoice_id), 2500)
        self.assertEqual(self.store.invoice_remaining(invoice_id), 1500)
        self.assertEqual(self.store.party_balance("مشتری تست"), 1500)
        self.assertEqual(self.store.cash_balance(), 2500)

    def test_delete_invoice_removes_its_payments(self):
        result = self.sell(qty=2, price=1500, paid=3000)
        self.assertEqual(self.store.cash_balance(), 3000)
        self.store.delete_invoice(int(result["invoice_id"]))
        self.assertEqual(self.store.cash_balance(), 0)
        self.assertEqual(self.store.list_payments(), [])


class TestPartyLedger(PartyTestBase):
    def test_statement_running_balance(self):
        sale = self.sell(qty=2, price=1500, paid=1000)   # ۳۰۰۰ بدهی، ۱۰۰۰ پرداخت
        invoice_id = int(sale["invoice_id"])
        self.store.add_payment("in", 500, self.jy, self.jm, 21,
                               party="مشتری تست", invoice_id=invoice_id)
        self.store.add_payment("in", 1500, self.jy, self.jm, 22,
                               party="مشتری تست")
        statement = self.store.party_ledger("مشتری تست")
        self.assertEqual(statement["opening"], 0)
        self.assertEqual(statement["debit_total"], 3000)
        self.assertEqual(statement["credit_total"], 3000)
        self.assertEqual(statement["closing"], 0)
        self.assertEqual(len(statement["rows"]), 4)
        self.assertEqual([r["balance"] for r in statement["rows"]],
                         [3000, 2000, 1500, 0])
        self.assertEqual(statement["label"], "تسویه است")

    def test_statement_range_opening_balance(self):
        self.sell(qty=2, price=1500, paid=1000, day=5)
        self.store.add_payment("in", 1000, self.jy, self.jm, 8,
                               party="مشتری تست")
        statement = self.store.party_ledger(
            "مشتری تست",
            from_iso=jalali.gregorian_str_of(self.jy, self.jm, 10),
            to_iso=jalali.gregorian_str_of(self.jy, self.jm, 30))
        self.assertEqual(statement["opening"], 1000)
        self.assertEqual(statement["closing"], 1000)
        self.assertEqual(statement["rows"], [])

    def test_party_opening_balance_is_included(self):
        self.store.save_party("مشتری قدیمی", kind="customer",
                              opening_balance=7500, phone="09120000000")
        self.assertEqual(self.store.party_balance("مشتری قدیمی"), 7500)
        self.assertEqual(self.store.receivables_total(), 7500)
        statement = self.store.party_ledger("مشتری قدیمی")
        self.assertEqual(statement["opening"], 7500)
        self.assertEqual(statement["rows"], [])

    def test_rename_party_updates_invoice_history(self):
        self.sell(qty=2, price=1500, paid=0, party="مشتری الف")
        party = self.store.party_by_name("مشتری الف")
        self.assertIsNotNone(party)
        self.store.save_party("مشتری ب", party_id=int(party["id"]))
        invoices = self.store.list_invoices(kind="sell")
        self.assertEqual(invoices[0]["party"], "مشتری ب")
        self.assertEqual(self.store.party_balance("مشتری الف"), 0)
        self.assertEqual(self.store.party_balance("مشتری ب"), 3000)

    def test_party_with_history_cannot_be_deleted_but_archives(self):
        self.sell(qty=1, price=1000, paid=0)
        party = self.store.party_by_name("مشتری تست")
        with self.assertRaises(StoreError):
            self.store.delete_party(int(party["id"]))
        self.store.set_party_archived(int(party["id"]), True)
        self.assertEqual(self.store.parties(), [])
        self.assertEqual(len(self.store.parties(include_archived=True)), 1)

    def test_empty_party_can_be_deleted(self):
        party = self.store.save_party("مشتری بدون سابقه", kind="customer")
        self.store.delete_party(int(party["id"]))
        self.assertIsNone(self.store.party_by_name("مشتری بدون سابقه"))

    def test_statement_csv_export(self):
        self.sell(qty=2, price=1500, paid=1000)
        statement = self.store.party_ledger("مشتری تست")
        path = self.tmp / "statement.csv"
        self.store.export_statement_csv(path, statement)
        text = path.read_text(encoding="utf-8-sig")
        self.assertIn("صورت‌حساب", text)
        self.assertIn("ماندهٔ پایانی", text)
        rows = list(csv.reader(text.splitlines()))
        self.assertEqual(rows[0][1], "مشتری تست")


class TestCashBox(PartyTestBase):
    def test_cash_opening_and_movements(self):
        self.store.set_cash_opening(50000, "موجودی اولیه drawer")
        self.assertEqual(self.store.cash_balance(), 50000)
        self.buy(qty=2, price=1000, paid=500)
        self.sell(qty=1, price=1500, paid=1500)
        # خدمات و هزینه هم روی صندوق اثر دارند
        self.store.add_cash_entry("service", "تعمیر", 2000, self.jy, self.jm, 25)
        self.store.add_cash_entry("expense", "اجاره", 1000, self.jy, self.jm, 26)
        self.assertEqual(self.store.cash_balance(), 50000 - 500 + 1500 + 2000 - 1000)
        summary = self.store.cash_summary()
        self.assertEqual(summary["opening"], 50000)
        self.assertEqual(summary["balance"], 52000)
        moves = self.store.cash_movements()
        self.assertEqual(len(moves), 4)
        self.assertEqual(moves[-1]["balance"], 52000)
        path = self.tmp / "till.csv"
        self.store.export_till_csv(path)
        text = path.read_text(encoding="utf-8-sig")
        self.assertIn("ماندهٔ صندوق", text)
        self.assertIn("تعمیر", text)

    def test_manual_deposit_and_withdraw(self):
        self.store.add_payment("in", 10000, self.jy, self.jm, 1,
                               source="deposit", note="واریز")
        self.store.add_payment("out", 3000, self.jy, self.jm, 2,
                               source="withdraw", note="برداشت")
        self.assertEqual(self.store.cash_balance(), 7000)
        moves = self.store.cash_movements()
        self.assertEqual([m["label"] for m in moves], ["واریز به صندوق",
                                                       "برداشت از صندوق"])

    def test_cash_effect_zero_is_ignored(self):
        """گردش‌های قبل از فعال شدن صندوق نباید مانده را جابه‌جا کنند."""
        self.store.add_cash_entry("service", "خدمت قدیمی", 9000,
                                  self.jy, self.jm, 1)
        self.store.db.execute(
            "UPDATE cash_entries SET cash_effect=0 WHERE title='خدمت قدیمی'")
        self.assertEqual(self.store.cash_balance(), 0)
        self.assertEqual(self.store.cash_movements(), [])

    def test_deleting_manual_payment(self):
        payment = self.store.add_payment(
            "in", 5000, self.jy, self.jm, 1, party="مشتری تست",
            source="receive", note="دریافت")
        self.assertEqual(self.store.party_balance("مشتری تست"), -5000)
        self.store.delete_payment(int(payment["id"]))
        self.assertEqual(self.store.party_balance("مشتری تست"), 0)
        self.assertEqual(self.store.cash_balance(), 0)


class TestTillEditing(PartyTestBase):
    """ویرایش گردش‌های صندوق و تسویه/بستانکاری حساب مشتری."""

    def test_edit_manual_payment_updates_cash_and_party(self):
        payment = self.store.add_payment("in", 5000, self.jy, self.jm, 1,
                                         party="مشتری تست", source="receive",
                                         note="دریافت")
        self.store.update_payment(int(payment["id"]), 8000, self.jy, self.jm, 2,
                                  party="مشتری دیگر", method="card", note="اصلاح")
        row = self.store.payment(int(payment["id"]))
        self.assertEqual(int(row["amount"]), 8000)
        self.assertEqual(row["party"], "مشتری دیگر")
        self.assertEqual(row["method"], "card")
        self.assertEqual(row["note"], "اصلاح")
        self.assertEqual(row["jdate"], jalali.format_j(self.jy, self.jm, 2))
        self.assertEqual(self.store.cash_balance(), 8000)
        self.assertEqual(self.store.party_balance("مشتری تست"), 0)
        self.assertEqual(self.store.party_balance("مشتری دیگر"), -8000)

    def test_update_payment_rejects_invalid_amount(self):
        payment = self.store.add_payment("in", 1000, self.jy, self.jm, 1,
                                         source="deposit")
        with self.assertRaises(StoreError):
            self.store.update_payment(int(payment["id"]), 0, self.jy, self.jm, 1)

    def test_invoice_linked_payment_cannot_be_edited(self):
        self.sell(qty=2, price=1500, paid=1000)
        linked = [p for p in self.store.list_payments() if p.get("invoice_id")]
        self.assertTrue(linked)
        with self.assertRaises(StoreError):
            self.store.update_payment(int(linked[0]["id"]), 2000, self.jy, self.jm, 20)

    def test_overpayment_becomes_customer_credit(self):
        self.buy(qty=3, price=1000, paid=1000)
        self.sell(qty=2, price=1500, paid=1000)          # ۲۰۰۰ بدهی
        self.assertEqual(self.store.party_balance("مشتری تست"), 2000)
        self.store.add_payment("in", 5000, self.jy, self.jm, 21, party="مشتری تست")
        # بیشتر از مانده پرداخت شده؛ ۳۰۰۰ تومان بستانکار (اعتبار) می‌شود
        self.assertEqual(self.store.party_balance("مشتری تست"), -3000)
        self.assertEqual(self.store.cash_balance(), 5000)

    def test_delete_cash_entry_used_by_till_page(self):
        entry = self.store.add_cash_entry("service", "تعمیر تست", 4000,
                                          self.jy, self.jm, 12)
        self.assertEqual(self.store.cash_balance(), 4000)
        self.store.delete_cash_entry(int(entry["id"]))
        self.assertEqual(self.store.cash_balance(), 0)
        self.assertEqual(self.store.cash_movements(), [])


class TestServiceReceivable(PartyTestBase):
    """خدمتِ نیمه‌نقدی: اختلافش به حساب طرف حساب اضافه می‌شود."""

    def service(self, amount=250000, received=100000, party="مشتری خدماتی", day=12, **kw):
        return self.store.add_cash_entry(
            "service", "تعمیر نمایشگر", amount, self.jy, self.jm, day,
            party=party, category="تعمیرات", received=received, **kw)

    def test_partial_service_leaves_the_rest_on_the_account(self):
        result = self.service()
        self.assertEqual(int(result["amount"]), 250000)
        self.assertEqual(int(result["received"]), 100000)
        self.assertEqual(int(result["due"]), 150000)
        # فقط پول نقد وارد صندوق می‌شود، نه کل مبلغ خدمت
        self.assertEqual(self.store.cash_balance(), 100000)
        self.assertEqual(self.store.party_balance("مشتری خدماتی"), 150000)
        self.assertEqual(self.store.receivables_total(), 150000)
        # درآمد خدمات همان مبلغ کامل خدمت است
        self.assertEqual(self.store.month_cash_totals(self.jy, self.jm)["service_total"],
                         250000)

    def test_full_received_service_does_not_change_balance(self):
        self.service(amount=200000, received=200000)
        self.assertEqual(self.store.party_balance("مشتری خدماتی"), 0)
        self.assertEqual(self.store.cash_balance(), 200000)

    def test_received_more_than_service_is_rejected(self):
        with self.assertRaises(StoreError):
            self.service(amount=100000, received=150000)
        with self.assertRaises(StoreError):
            self.service(amount=100000, received=-1)

    def test_expense_can_be_paid_partially(self):
        # بدون طرف حساب، هزینهٔ نسیه معنا ندارد و باید خطا بدهد
        with self.assertRaises(StoreError):
            self.store.add_cash_entry("expense", "اجاره", 500000, self.jy, self.jm, 3,
                                      received=100000)
        result = self.store.add_cash_entry("expense", "اجاره", 500000, self.jy, self.jm, 3,
                                           received=100000, party="مالک مغازه")
        self.assertEqual(int(result["received"]), 100000)
        self.assertEqual(int(result["due"]), 400000)
        # فقط پرداختی نقدی از صندوق خارج می‌شود و باقی‌مانده بدهی ماست
        self.assertEqual(self.store.cash_balance(), -100000)
        self.assertEqual(self.store.party_balance("مالک مغازه"), -400000)
        self.assertEqual(self.store.payables_total(), 400000)

    def test_editing_service_keeps_or_changes_received(self):
        result = self.service(amount=300000, received=100000)
        entry_id = int(result["id"])
        # بدون دادن مبلغ دریافتی، همان ۱۰۰٬۰۰۰ حفظ می‌شود
        self.store.update_cash_entry(entry_id, "service", "تعمیر نمایشگر", 300000,
                                     self.jy, self.jm, 12, party="مشتری خدماتی")
        self.assertEqual(int(self.store.cash_entry(entry_id)["cash_amount"]), 100000)
        self.assertEqual(self.store.cash_balance(), 100000)
        # با مبلغ تازه، ماندهٔ حساب هم درست می‌شود
        self.store.update_cash_entry(entry_id, "service", "تعمیر نمایشگر", 300000,
                                     self.jy, self.jm, 12, party="مشتری خدماتی",
                                     received=300000)
        self.assertEqual(self.store.cash_balance(), 300000)
        self.assertEqual(self.store.party_balance("مشتری خدماتی"), 0)

    def test_cash_movements_show_only_received_cash(self):
        self.service()
        moves = [m for m in self.store.cash_movements() if m["kind"] == "service"]
        self.assertEqual(len(moves), 1)
        self.assertEqual(moves[0]["amount"], 100000)
        self.assertEqual(moves[0]["service_amount"], 250000)
        self.assertEqual(moves[0]["balance"], 100000)

    def test_deleting_service_removes_the_receivable(self):
        result = self.service()
        self.store.delete_cash_entry(int(result["id"]))
        self.assertEqual(self.store.party_balance("مشتری خدماتی"), 0)
        self.assertEqual(self.store.cash_balance(), 0)

    def test_ledger_row_carries_service_numbers(self):
        self.service()
        statement = self.store.party_ledger("مشتری خدماتی")
        self.assertEqual(len(statement["rows"]), 1)
        row = statement["rows"][0]
        self.assertEqual(row["kind"], "service")
        self.assertEqual(int(row["debit"]), 250000)
        self.assertEqual(int(row["credit"]), 100000)
        self.assertEqual(int(row["balance"]), 150000)
        self.assertIn("تعمیر نمایشگر", row["title"])
        self.assertIn("دریافت نقدی", row["note"])
        self.assertEqual(statement["service_total"], 250000)
        self.assertEqual(statement["receipt_total"], 100000)
        self.assertEqual(statement["closing"], 150000)

    def test_new_party_from_service_can_be_seen_in_the_list(self):
        self.service(party="مشتری تازه خدماتی")
        names = [r["name"] for r in self.store.party_balances()]
        self.assertIn("مشتری تازه خدماتی", names)
        self.assertEqual(self.store.party_by_name("مشتری تازه خدماتی")["kind"], "customer")


class TestLedgerPrint(PartyTestBase):
    """گردش حساب: اقلام فاکتور، شمارهٔ سندها و جمع‌های پایانی در چاپ."""

    class _Fmt:
        @staticmethod
        def money(value) -> str:
            return f"{int(value or 0):,}"

        @classmethod
        def money_t(cls, value) -> str:
            return f"{cls.money(value)} تومان"

        @staticmethod
        def qty(value) -> str:
            return f"{int(value or 0)}"

        @staticmethod
        def date(value) -> str:
            return str(value or "")

    def test_statement_status_sentences(self):
        from amirhesab.core import printing

        self.assertIn("بدهکار است", printing.statement_status_text("علی", 5000, self._Fmt))
        self.assertIn("طلبکار است", printing.statement_status_text("علی", -5000, self._Fmt))
        self.assertIn("تسویه است", printing.statement_status_text("علی", 0, self._Fmt))
        self.assertIn("علی", printing.statement_status_text("علی", 5000, self._Fmt))

    def test_ledger_rows_carry_invoice_items(self):
        self.buy(qty=10, price=1000, paid=5000)
        stock = self.ensure_stock()
        pid = int(stock["id"])
        self.store.add_sale(
            [{"product_id": pid, "qty": 2, "unit_price": 1500},
             {"product_id": pid, "qty": 1, "unit_price": 2500}],
            self.jy, self.jm, 20, party="مشتری تست", paid=1000)
        statement = self.store.party_ledger("مشتری تست")
        invoice_row = statement["rows"][0]
        self.assertEqual(invoice_row["kind"], "invoice")
        self.assertEqual(len(invoice_row["items"]), 2)
        first = invoice_row["items"][0]
        self.assertEqual(first["product_name"], "کالای تست")
        self.assertEqual(first["qty"], 2)
        self.assertEqual(first["unit_price"], 1500)
        self.assertEqual(first["total"], 3000)
        self.assertEqual(statement["invoice_total"], 5500)
        self.assertEqual(statement["receipt_total"], 1000)

    def test_statement_html_has_items_totals_and_separators(self):
        from amirhesab.core import printing

        self.buy(qty=10, price=1000, paid=5000)
        sale = self.sell(qty=2, price=1500, paid=1000)
        payment = self.store.add_payment("in", 500, self.jy, self.jm, 25,
                                         party="مشتری تست", note="تسویهٔ بخشی")
        self.store.add_cash_entry("service", "تعمیر نمایشگر", 250000, self.jy, self.jm, 26,
                                  party="مشتری تست", received=100000)
        statement = self.store.party_ledger("مشتری تست")
        html = printing.statement_html(statement, self.store, self._Fmt, paper="A4")

        # اقلام فاکتور با قیمت هر قلم
        self.assertIn("کالای تست", html)
        self.assertIn("تعمیر نمایشگر", html)
        # شمارهٔ سند فاکتور و دریافت، همراه با علت (توضیح) پرداخت
        self.assertIn(sale["invoice_no"], html)
        self.assertIn(payment["invoice_no"], html)
        self.assertIn(f"سند {payment['invoice_no']}", html)
        self.assertIn("تسویهٔ بخشی", html)
        # جمع‌های خواسته‌شده و جملهٔ وضعیت
        self.assertIn("جمع فاکتورها", html)
        self.assertIn("جمع دریافتی‌ها", html)
        self.assertIn("جمع پرداختی‌ها", html)
        self.assertIn("جمع کل", html)
        self.assertIn("بدهکار است", html)
        # هر سند یک بلوک با خط فاصله و اقلام یک‌درمیان رنگی
        self.assertIn("hr class='sep'", html)
        self.assertIn("class='zebra'", html)
        self.assertIn("nth-child(even)", html)
        # جدول گردش دیگر با خط دور هر خانه جدا نمی‌شود؛ فقط ردیف‌های یک‌درمیان
        self.assertIn("table.zebra th, table.zebra td { border: 0;", html)

    def test_statement_saves_html_file(self):
        from amirhesab.core import printing

        self.sell(qty=2, price=1500, paid=0)
        statement = self.store.party_ledger("مشتری تست")
        path = self.tmp / "statement.html"
        printing.save_statement_html(path, statement, self.store, self._Fmt)
        text = path.read_text(encoding="utf-8")
        self.assertIn("کالای تست", text)
        self.assertIn("بدهکار است", text)


if __name__ == "__main__":
    unittest.main()
