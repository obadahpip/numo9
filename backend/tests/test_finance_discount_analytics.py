"""FN-04-T10 — discount analytics: captured vs missed by supplier / customer and by month,
amounts and counts.

Acceptance (data validation): the totals equal the discount accounts in the GL — captured =
movement of Purchase discounts received (or Sales discounts given) in the period + the tax share
E-07 posted to the ITC / tax accounts for terms that reduce the tax, difference 0.00; a manual
journal to the discount account shows as a difference (the canary). Also: missed discounts per
supplier (paid after the window, never paid), payments outside the period left out, grouping by
month, the sales side.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db.models import Sum

from numo9.banking.services import create_bank_account
from numo9.contacts.models import PaymentTerm
from numo9.finance.discount_analytics import discount_analytics
from numo9.ledger.models import Account, JournalLine, JournalType
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.purchases import bill_payments
from numo9.purchases.bill_posting import approve
from numo9.sales.posting import approve as approve_invoice
from numo9.sales.receipts import receive_payment
from numo9.tenancy.context import org_context
from tests.bill_helpers import DAY, bill
from tests.journal_helpers import people
from tests.payment_helpers import fund, payment_books
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db
D = Decimal
JUNE = (dt.date(2026, 6, 1), dt.date(2026, 6, 30))
TODAY = dt.date(2026, 7, 15)


def gl_movement(org: Any, role: str, start: dt.date, end: dt.date) -> Decimal:
    """Independent read of the account's movement: debits − credits in the period."""
    with org_context(org):
        sums = JournalLine.objects.filter(
            account__system_role=role, entry__date__gte=start, entry__date__lte=end
        ).aggregate(d=Sum("debit"), c=Sum("credit"))
    return (sums["d"] or D(0)) - (sums["c"] or D(0))


@pytest.fixture
def purchases() -> dict[str, Any]:
    books = payment_books()
    fund(books)
    org = books["org"]
    with org_context(org):
        books["term"] = PaymentTerm.objects.get(code="2_10_net_30")
        books["adjusting"] = PaymentTerm.objects.create(
            organisation=org,
            name_i18n={"en-ca": "2/10 net 30, tax adjusted"},
            days=30,
            discount_pct=D("2"),
            discount_days=10,
            discount_tax_adjust=True,
        )

    def taxed(number: str, supplier: str = "supplier", term: str = "term", **kw: Any) -> Any:
        return approve(
            bill(
                books,
                [("1", "100.00")],
                tax="purchase.ON.standard",
                supplier=supplier,
                supplier_invoice_no=number,
                terms=books[term],
                **kw,
            ),
            books["owner"],
        )  # 113.00, discount 2.26

    pay = bill_payments.pay_bill
    pay(taxed("A-1"), books["bank"], DAY + dt.timedelta(days=5), D("110.74"))  # captured 2.26
    pay(taxed("A-2", term="adjusting"), books["bank"], DAY, D("110.74"))  # 2.00 + 0.26 HST
    pay(taxed("B-1", "other"), books["bank"], DAY + dt.timedelta(days=20), D("113.00"))  # missed
    taxed("B-2", "other")  # never paid: missed 2.26
    early = taxed("A-0", date=dt.date(2026, 5, 20))
    pay(early, books["bank"], dt.date(2026, 5, 25), D("110.74"))  # May: outside June
    return books


def test_purchase_totals_tie_out_to_the_gl(purchases: dict[str, Any]) -> None:
    org = purchases["org"]
    found = discount_analytics(org, "purchase", *JUNE, today=TODAY)
    rows = {g.label: (g.captured_count, g.captured, g.missed_count, g.missed) for g in found.groups}
    assert rows == {
        "Cedar Supply Co.": (2, D("4.52"), 0, D("0.00")),
        "Maple Hardware Ltd": (0, D("0.00"), 2, D("4.52")),
    }
    assert (found.captured, found.missed, found.captured_count, found.missed_count) == (
        D("4.52"),
        D("4.52"),
        2,
        2,
    )
    # the GL: Purchase discounts received moved −4.26 (credits) and 0.26 went to the ITC
    assert gl_movement(org, "purchase_discounts", *JUNE) == D("-4.26")
    assert (found.gl_discount, found.gl_tax_share, found.difference) == (
        D("4.26"),
        D("0.26"),
        D("0.00"),
    )
    assert found.as_dict()["tieout"]["difference"] == "0.00"
    assert found.as_dict()["share"] == "50.0"


def test_a_manual_posting_to_the_discount_account_shows_as_a_difference(
    purchases: dict[str, Any],
) -> None:
    org = purchases["org"]
    with org_context(org):
        discounts = Account.objects.get(system_role="purchase_discounts")
        post_journal(
            JournalSpec(
                date=DAY,
                type=JournalType.MANUAL,
                narration="Reclass",
                lines=[
                    LineSpec(purchases["expense"], debit=D("1.00")),
                    LineSpec(discounts, credit=D("1.00")),
                ],
            ),
            organisation=org,
            user=purchases["owner"],
        )
    found = discount_analytics(org, "purchase", *JUNE, today=TODAY)
    assert found.difference == D("-1.00")


def test_grouped_by_month(purchases: dict[str, Any]) -> None:
    found = discount_analytics(
        purchases["org"], "purchase", dt.date(2026, 5, 1), JUNE[1], group_by="month", today=TODAY
    )
    rows = {g.key: (g.captured_count, g.captured, g.missed_count, g.missed) for g in found.groups}
    assert rows == {
        "2026-05": (1, D("2.26"), 0, D("0.00")),
        "2026-06": (2, D("4.52"), 2, D("4.52")),
    }
    assert found.difference == D("0.00")


def test_sales_side_ties_out(db: Any) -> None:
    books = sales_books("Maple Sales Ltd.")
    books.update(people(books["org"]))
    org = books["org"]
    with org_context(org):
        term = PaymentTerm.objects.get(code="2_10_net_30")
    bank = create_bank_account(org, type="chequing", display_name="TD Chequing")

    def invoice(province: str, price: str) -> Any:
        made = draft(books, [("1", price, "")], province=province)
        with org_context(org):
            made.terms = term
            made.due_date = made.date + dt.timedelta(days=30)
            made.save(update_fields=["terms", "due_date"])
        return approve_invoice(made, books["owner"])

    on = invoice("ON", "100.00")
    bc = invoice("BC", "250.00")
    invoice("QC", "400.00")  # never paid: missed 8.00
    receive_payment(on.contact, bank, DAY + dt.timedelta(days=3), D("98.00"), books["owner"])
    receive_payment(bc.contact, bank, DAY + dt.timedelta(days=8), D("245.00"), books["owner"])
    found = discount_analytics(org, "sales", *JUNE, today=TODAY)
    rows = {g.label: (g.captured, g.missed) for g in found.groups}
    assert rows == {
        "ON Customer Ltd": (D("2.00"), D("0.00")),
        "BC Customer Ltd": (D("5.00"), D("0.00")),
        "QC Customer Ltd": (D("0.00"), D("8.00")),
    }
    assert gl_movement(org, "sales_discounts", *JUNE) == D("7.00")
    assert (found.captured, found.gl_discount, found.difference) == (
        D("7.00"),
        D("7.00"),
        D("0.00"),
    )
