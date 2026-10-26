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


if __name__ == "__main__":
    unittest.main()
