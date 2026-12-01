"""R-02-T11 — reports: FX gain/loss and foreign AR/AP aging in the document currency.

Data validation: the aged receivables run with ``currency=USD`` shows only the USD documents in
USD, and its total equals the sum of the open USD documents' balances (invoices less what was
paid, the USD customer credit negative); without a currency every document is in CAD — a USD one
at its document rate — and the total equals the AR control account. The FX gain/loss report
splits the 4520 account into realised (a payment's loss) and unrealised (a revaluation and its
reversal), journal by journal; the net equals the account's movement. Aged payables likewise.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.currencies.revaluation import post_revaluation
from numo9.ledger.reversals import post_due_reversals
from numo9.purchases.bill_posting import approve as approve_bill
from numo9.reports.engine import registry
from numo9.sales.allocations import open_balance
from numo9.sales.models import CustomerCredit, Invoice
from numo9.sales.posting import approve
from numo9.sales.receipts import receive_payment
from numo9.tenancy.context import org_context
from tests.fx_helpers import DAY, D, enable, fx_books, rate, role_balance
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
JUN30, JUL15 = dt.date(2026, 6, 30), dt.date(2026, 7, 15)


def total_of(result: Any) -> Decimal:
    return Decimal(result.totals[-1].values[-1])


@pytest.fixture
def books() -> dict[str, Any]:
    from numo9.banking.services import create_bank_account

    books = fx_books()
    rate(DAY, "1.3684")
    rate(JUN30, "1.3500")
    rate(JUL15, "1.3400")
    owner = books["owner"]
    books["usd"] = create_bank_account(
        books["org"], type="chequing", display_name="USD", currency="USD"
    )
    books["a"] = approve(
        draft(books, [("1", "1000.00", "sales.ON.standard")], currency="USD"), owner
    )
    books["b"] = approve(
        draft(books, [("1", "250.00", "")], currency="USD", tax_mode="no_tax"), owner
    )
    books["cad"] = approve(
        draft(books, [("1", "400.00", "sales.BC.standard")], currency="CAD", province="BC"), owner
    )
    # USD 300 paid on A at 1.35 (realised loss), USD 50 overpaid on B → a USD credit
    receive_payment(
        books["customer"],
        books["usd"],
        JUN30,
        D("300.00"),
        owner,
        allocations=[(books["a"], D("300.00"))],
    )
    receive_payment(
        books["customer"],
        books["usd"],
        JUN30,
        D("300.00"),
        owner,
        allocations=[(books["b"], D("250.00"))],
    )
    return books


def test_usd_aging_is_the_sum_of_the_open_usd_documents(books: dict[str, Any]) -> None:
    org = books["org"]
    report = registry.get("aged_receivables_summary")
    usd = report.run(org, {"as_of": JUL15.isoformat(), "currency": "usd"})
    assert usd.params["currency"] == "USD"
    with org_context(org):
        invoices = Invoice.objects.filter(currency="USD")
        owed = sum((open_balance(i) for i in invoices), D("0"))
        credits = sum((c.remaining for c in CustomerCredit.objects.filter(currency="USD")), D("0"))
    assert owed == D("830.00")  # A: 1,130 − 300; B paid
    assert credits == D("50.00")
    assert total_of(usd) == owed - credits == D("780.00")
    # one customer row: the USD customer; the CAD invoice (BC customer) isn't in it
    assert [row.label for row in usd.rows] == [books["customer"].display_name]
    cad_only = report.run(org, {"as_of": JUL15.isoformat(), "currency": "CAD"})
    assert total_of(cad_only) == D("448.00")  # 400 + GST 5 % + PST 7 %


def test_all_currencies_in_cad_tie_to_the_ar_control_account(books: dict[str, Any]) -> None:
    org = books["org"]
    run = registry.get("aged_receivables_summary").run(org, {"as_of": JUL15.isoformat()})
    # A open 830 × 1.3684 = 1,135.77; credit 50 × 1.35 (its rate) = 67.50; CAD invoice 448.00
    assert total_of(run) == D("1135.77") - D("67.50") + D("448.00")
    assert total_of(run) == role_balance(org, "ar")[0]


def test_fx_gain_loss_report_splits_realised_and_unrealised(books: dict[str, Any]) -> None:
    org = books["org"]
    post_revaluation(org, JUN30, books["owner"])
    post_due_reversals(dt.datetime(2026, 7, 1, 16, 0, tzinfo=dt.UTC))
    run = registry.get("fx_gain_loss").run(
        org, {"date_from": "2026-06-01", "date_to": "2026-07-31"}
    )
    rows = {row.key: row for row in run.rows}
    realised = Decimal(rows["realised-total"].values[0] or 0)
    unrealised = Decimal(rows["unrealised-total"].values[0] or 0)
    # A: 300 × 1.35 = 405.00 vs 410.52 booked (−5.52); B: 337.50 vs 342.10 (−4.60)
    assert realised == D("-10.12")
    assert unrealised == D("0.00")  # the revaluation and its reversal on 1 Jul
    assert len([k for k in rows if k.startswith("journal:")]) == 4  # 2 payments, reval + reversal
    assert total_of(run) == -role_balance(org, "fx_gain_loss")[0]


def test_usd_payables_aging() -> None:
    from numo9.orgsettings.models import TaxRegistration
    from tests.bill_helpers import DAY as BILL_DAY
    from tests.bill_helpers import bill, bill_books

    books = bill_books()
    enable(books["org"])
    rate(BILL_DAY, "1.3684")
    with org_context(books["org"]):
        TaxRegistration(
            organisation=books["org"],
            type="rt",
            number="123456782RT0001",
            effective_from=dt.date(2020, 1, 1),
        ).save()
    approve_bill(
        bill(books, [("1", "500.00")], currency="USD", supplier_invoice_no="U1"), books["owner"]
    )
    approve_bill(bill(books, [("1", "80.00")], supplier_invoice_no="C1"), books["owner"])
    report = registry.get("aged_payables_summary")
    usd = report.run(books["org"], {"as_of": BILL_DAY.isoformat(), "currency": "USD"})
    assert total_of(usd) == D("500.00")
    everything = report.run(books["org"], {"as_of": BILL_DAY.isoformat()})
    assert total_of(everything) == D("684.20") + D("80.00")
