"""FN-04-T09 — double-count guards.

Regression (acceptance): an E-07 early-payment discount is posted **once** — by the payment —
on bills and on invoices; FN-04's supplier accrual, interest run and their previews never add a
discount posting, and the discount counts as settling the document (no interest on it). Also: the
"interest included" flag on bill lines — stored and returned by the bills API, a supplier whose
interest is on a posted bill line is accrued only after that bill's date, an interest line earns
no interest, FN-04's own interest bill lines carry the flag; interest is refused on an
early-payment discount account.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db.models import Sum
from django.test import Client

from numo9.contacts.models import PaymentTerm
from numo9.finance.credit_accounts import CreditTermsRefused
from numo9.finance.interest_run import commit
from numo9.finance.interest_run import preview as run_preview
from numo9.finance.supplier_interest import accrue, included_until, preview_accrual
from numo9.ledger.models import Account, JournalLine
from numo9.purchases import bill_payments
from numo9.purchases.bill_posting import approve
from numo9.purchases.models import Bill, BillLine
from numo9.sales.posting import approve as approve_invoice
from numo9.sales.receipts import receive_payment
from numo9.tenancy.context import org_context
from tests.bill_helpers import DAY, bill
from tests.payment_helpers import fund, payment_books
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
D = Decimal
LATER = DAY + dt.timedelta(days=90)


@pytest.fixture
def books() -> dict[str, Any]:
    books = payment_books()
    fund(books)
    with org_context(books["org"]):
        term = PaymentTerm.objects.get(code="2_10_net_30")
        term.late_interest_pct = D("1.5")
        term.late_interest_period = "month"
        term.save()
        books["term"] = term
    return books


def discount_lines(books: dict[str, Any], role: str) -> list[tuple[Decimal, Decimal]]:
    with org_context(books["org"]):
        return list(
            JournalLine.objects.filter(account__system_role=role).values_list("debit", "credit")
        )


def test_e07_bill_discount_is_posted_once(books: dict[str, Any]) -> None:
    org = books["org"]
    paid = approve(
        bill(
            books,
            [("1", "100.00")],
            tax="purchase.ON.standard",
            supplier_invoice_no="CS-1",
            terms=books["term"],
        ),
        books["owner"],
    )  # 113.00
    bill_payments.pay_bill(paid, books["bank"], DAY + dt.timedelta(days=5), D("110.74"))
    assert discount_lines(books, "purchase_discounts") == [(D("0.00"), D("2.26"))]
    assert preview_accrual(org, LATER) == []  # paid with the discount: nothing overdue
    assert accrue(org, LATER) == []
    commit(org, LATER)
    assert discount_lines(books, "purchase_discounts") == [(D("0.00"), D("2.26"))]


def test_e07_invoice_discount_is_posted_once(books: dict[str, Any]) -> None:
    from tests.sales_helpers import sales_books

    sales = sales_books("Maple Sales Ltd.")
    sales.update({"owner": books["owner"]})
    org = sales["org"]
    from tests.journal_helpers import people

    sales.update(people(org))
    with org_context(org):
        term = PaymentTerm.objects.get(code="2_10_net_30")
    made = draft(sales, [("1", "100.00", "")])
    with org_context(org):
        made.terms = term
        made.due_date = made.date + dt.timedelta(days=30)
        made.save(update_fields=["terms", "due_date"])
    invoice = approve_invoice(made, sales["owner"])
    from numo9.banking.services import create_bank_account

    bank = create_bank_account(org, type="chequing", display_name="TD Chequing")
    receive_payment(
        invoice.contact, bank, invoice.date + dt.timedelta(days=5), D("98.00"), sales["owner"]
    )
    sales["org"] = org
    assert discount_lines(sales, "sales_discounts") == [(D("2.00"), D("0.00"))]
    assert run_preview(org, LATER).charges == []  # settled by payment + discount
    commit(org, LATER)
    assert discount_lines(sales, "sales_discounts") == [(D("2.00"), D("0.00"))]


def test_interest_included_lines(books: dict[str, Any]) -> None:
    org = books["org"]
    overdue = approve(
        bill(
            books,
            [("1", "1000.00")],
            supplier_invoice_no="CS-10",
            terms=books["term"],
            due_date=DAY,
        ),
        books["owner"],
    )
    # the supplier's next bill carries its interest to 15 Jul on a flagged line
    with_interest = bill(
        books,
        [("1", "400.00"), ("1", "12.33")],
        supplier_invoice_no="CS-11",
        terms=books["term"],
        date=DAY + dt.timedelta(days=30),
        due_date=LATER + dt.timedelta(days=30),
    )
    with org_context(org):
        BillLine.objects.filter(document=with_interest, position=1).update(interest_included=True)
    approve(with_interest, books["owner"])
    assert included_until(org) == {books["supplier"].pk: DAY + dt.timedelta(days=30)}
    (charge,) = preview_accrual(org, LATER)
    (line,) = charge.lines
    # from the interest bill's date (30 days in), not the due date: 1,000 × 18 % × 60 / 365
    assert (line.bill_id, line.calculation.start, line.amount) == (
        overdue.pk,
        DAY + dt.timedelta(days=30),
        D("29.59"),
    )
    made = accrue(org, LATER, books["owner"])
    with org_context(org):
        lines = BillLine.objects.filter(document=made[0].bill)
        assert all(row.interest_included for row in lines)
    # the bill whose second line is interest: once overdue, only its 400.00 earns interest
    (later,) = preview_accrual(org, LATER + dt.timedelta(days=60))
    by_bill = {row.bill_id: row for row in later.lines}
    assert by_bill[with_interest.pk].calculation.balance == D("400.00")


def test_bills_api_stores_and_returns_the_flag(books: dict[str, Any]) -> None:
    client = Client()
    client.force_login(books["owner"])
    base = f"/api/v1/o/{books['org'].public_id}/bills"
    body = {
        "supplier": str(books["supplier"].public_id),
        "date": DAY.isoformat(),
        "supplier_invoice_no": "CS-20",
        "lines": [
            {
                "description": "Lumber",
                "quantity": "1",
                "unit_price": "500.00",
                "account": str(books["expense"].public_id),
            },
            {
                "description": "Interest on overdue balance",
                "quantity": "1",
                "unit_price": "36.00",
                "account": str(books["expense"].public_id),
                "interest_included": True,
            },
        ],
    }
    made = client.post(base, body, content_type="application/json")
    assert made.status_code == 201, made.json()
    assert [row["interest_included"] for row in made.json()["lines"]] == [False, True]
    with org_context(books["org"]):
        stored = Bill.objects.get(public_id=made.json()["id"])
        assert list(
            stored.lines.order_by("position").values_list("interest_included", flat=True)
        ) == [
            False,
            True,
        ]


def test_interest_never_posts_to_a_discount_account(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        discounts = Account.objects.filter(system_role="sales_discounts").first()
        if discounts is None:
            from numo9.ledger.template import discount_account

            discounts = discount_account(org, "sales")
        total = JournalLine.objects.aggregate(n=Sum("debit"))["n"]
    with pytest.raises(CreditTermsRefused) as refused:
        commit(org, LATER, account=discounts)
    assert refused.value.code == "finance.credit_terms.discount_account"
    with org_context(org):
        assert JournalLine.objects.aggregate(n=Sum("debit"))["n"] == total
