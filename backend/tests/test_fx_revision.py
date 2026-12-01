"""R-02-T08 — revising a foreign invoice after a partial payment keeps the realised exchange gain
or loss intact, and AR stays consistent.

Property (Hypothesis): a USD invoice at a rate, a partial payment at another rate, a revision up
or down (below what was paid too), then a payment of whatever is still owed at a third rate.
After the revision and after the last payment:

- the realised gain or loss posted by the payments is exactly what it was — a revision moves
  the invoice's own journal (reversal + re-post at the invoice's rate), never the payments';
- **AR consistency**: the customer's AR control balance in CAD equals what its documents carry
  in CAD (``ledger_check.check_ar_control``: the invoice's converted total less the CAD its
  settlements relieved, less the excess moved to a customer credit at the CAD it relieved), the
  USD balance on AR equals what the documents owe in USD, and the trial balance nets to zero;
- once everything owed is paid and no credit is left, AR is 0.00 CAD and 0.00 USD.

Plus the worked example of the docstring of ``release_excess``, in USD.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.banking.services import create_bank_account
from numo9.contacts.models import Address, AddressKind
from numo9.sales.allocations import open_balance
from numo9.sales.ledger_check import check_ar_control, check_trial_balance
from numo9.sales.models import CustomerCredit, Invoice, InvoiceLine
from numo9.sales.posting import approve, recalculate
from numo9.sales.receipts import receive_payment
from numo9.sales.revise import revise
from numo9.sales.revisions import build_revision
from numo9.tax.resolver import code_for
from numo9.tenancy.context import org_context
from tests.contact_helpers import contact
from tests.fx_helpers import DAY, D, enable, role_balance
from tests.journal_helpers import people
from tests.sales_helpers import sales_books

pytestmark = pytest.mark.django_db
ZERO = D("0.00")

rates = st.integers(1_2000, 1_4500).map(lambda n: D(n) / 10_000)  # 1.2000 … 1.4500
quantities = st.integers(1, 40).map(lambda n: D(n) / 2)  # 0.5 … 20 units at USD 100.00
shares = st.integers(1, 99)  # the first payment: 1 … 99 % of the invoice


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books("Revision FX Ltd.")
    books.update(people(books["org"]))
    enable(books["org"])
    books["usd"] = create_bank_account(
        books["org"], type="chequing", display_name="USD", currency="USD"
    )
    books["count"] = 0
    return books


def customer(books: dict[str, Any]) -> Any:
    books["count"] += 1
    org = books["org"]
    with org_context(org):
        made = contact(org, f"US customer {books['count']}", currency="USD")
        Address(
            organisation=org, contact=made, kind=AddressKind.BILLING, country="CA", province="ON"
        ).save()
    return made


def invoice(books: dict[str, Any], who: Any, quantity: Decimal, rate: Decimal) -> Invoice:
    org = books["org"]
    with org_context(org):
        made = Invoice(organisation=org, contact=who, date=DAY, currency="USD", exchange_rate=rate)
        made.save()
        InvoiceLine(
            organisation=org,
            document=made,
            description="Units",
            quantity=quantity,
            unit_price=D("100.00"),
            account=books["revenue"],
            tax_code=code_for("sales.ON.standard", "sales", DAY, org),
        ).save()
        recalculate(made)
    return approve(made, books["owner"])


def revise_to(books: dict[str, Any], target: Invoice, quantity: Decimal) -> None:
    with org_context(books["org"]):
        opened = build_revision(Invoice._base_manager.get(pk=target.pk))
    opened.lines[0]["quantity"] = quantity
    opened.reason = "Quantity corrected"
    revise(target, opened, books["owner"])


def pay(books: dict[str, Any], who: Any, target: Invoice, amount: Decimal, rate: Decimal) -> None:
    receive_payment(
        who,
        books["usd"],
        DAY,
        amount,
        books["owner"],
        allocations=[(target, amount)],
        exchange_rate=rate,
    )


def fx_total(books: dict[str, Any]) -> Decimal:
    return role_balance(books["org"], "fx_gain_loss")[0]


def credits_usd(books: dict[str, Any], who: Any) -> Decimal:
    with org_context(books["org"]):
        return sum((Decimal(c.remaining) for c in CustomerCredit.objects.filter(contact=who)), ZERO)


def assert_consistent(books: dict[str, Any], who: Any, target: Invoice) -> None:
    org = books["org"]
    assert check_ar_control(org, who) == []  # AR in CAD = what the documents carry in CAD
    assert check_trial_balance(org) == []
    with org_context(org):
        owed = open_balance(Invoice._base_manager.get(pk=target.pk))
    assert role_balance(org, "ar", who)[1] == owed - credits_usd(books, who)


@settings(
    max_examples=30,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(
    first=quantities,
    revised=quantities,
    share=shares,
    invoice_rate=rates,
    paid_rate=rates,
    last_rate=rates,
)
def test_revision_after_a_partial_payment_keeps_realised_fx_and_ar_consistent(
    books: dict[str, Any],
    first: Decimal,
    revised: Decimal,
    share: int,
    invoice_rate: Decimal,
    paid_rate: Decimal,
    last_rate: Decimal,
) -> None:
    who = customer(books)
    target = invoice(books, who, first, invoice_rate)
    part = max(D("0.01"), (Decimal(target.total) * share / 100).quantize(D("0.01")))
    pay(books, who, target, part, paid_rate)
    realised = fx_total(books)
    revise_to(books, target, revised)
    assert fx_total(books) == realised  # the revision didn't touch the realised gain or loss
    assert_consistent(books, who, target)
    with org_context(books["org"]):
        owed = open_balance(Invoice._base_manager.get(pk=target.pk))
    if owed > ZERO:
        pay(books, who, target, owed, last_rate)
        assert_consistent(books, who, target)
    if credits_usd(books, who) == ZERO:
        assert role_balance(books["org"], "ar", who) == (ZERO, ZERO)


def test_worked_example(books: dict[str, Any]) -> None:
    """USD 1,000 + HST at 1.3684 (AR 1,546.29); USD 500 paid at 1.35 (relieves 684.20, loss
    9.20); revised to USD 300 + HST = 339.00 — the USD 161.00 paid above it becomes a customer
    credit at the CAD it relieved (220.31), the loss stays 9.20."""
    who = customer(books)
    target = invoice(books, who, D("10"), D("1.3684"))
    pay(books, who, target, D("500.00"), D("1.35"))
    assert fx_total(books) == D("9.20")
    revise_to(books, target, D("3"))
    assert fx_total(books) == D("9.20")
    with org_context(books["org"]):
        credit = CustomerCredit.objects.get(contact=who)
    assert (credit.source, credit.amount) == ("revision", D("161.00"))
    assert role_balance(books["org"], "ar", who) == (D("-220.31"), D("-161.00"))
    assert_consistent(books, who, target)


def test_refunding_the_revision_credit_realises_its_difference(books: dict[str, Any]) -> None:
    """The USD 161.00 credit (220.31 CAD on AR) refunded from the USD account at 1.30 =
    209.30 CAD: gain 11.01, AR 0.00 / 0.00."""
    from numo9.sales.receipts import refund_credit
    from tests.payment_helpers import fund

    who = customer(books)
    target = invoice(books, who, D("10"), D("1.3684"))
    pay(books, who, target, D("500.00"), D("1.35"))
    revise_to(books, target, D("3"))
    with org_context(books["org"]):
        credit = CustomerCredit.objects.get(contact=who)
    fund({**books, "bank": books["usd"]}, "1000.00")
    from tests.fx_helpers import rate

    rate(DAY, "1.30")
    refund_credit(credit, books["usd"], DAY, D("161.00"), books["owner"])
    assert role_balance(books["org"], "ar", who) == (ZERO, ZERO)
    assert fx_total(books) == D("9.20") - D("11.01")
    assert_consistent(books, who, target)
