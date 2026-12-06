"""P-02-T18 — receivables stay whole under online payments (Hypothesis).

**AR decreases by exactly the payment**: every online payment that succeeds moves the customer's
AR control balance down by exactly its amount at the moment it is posted (also when the invoice
was revised between the intent and the charge, or was already covered and the money becomes the
customer's credit); a replayed success or a failed payment moves nothing.

**AR = Σ open current revisions**: any sequence of revisions (up and down, below what is paid),
full and partial online payments, failures, replays of the last success and "stale" payments
(intent made, invoice revised, then the charge succeeds) keeps the customer's AR control equal to
the open balances of its invoices' current revisions less its credits
(``numo9.sales.ledger_check``), the trial balance at zero, every open balance between zero and
the current total, and one D-05 payment per succeeded online payment.

Each sequence has its own customer and invoice in one connected organisation (the fake Stripe
gateway; events go through the real Connect processor). Acceptance: 1,000 sequences —
``NUMO9_PAY_PROPERTY_EXAMPLES=1000``; a routine run does 40.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.test import override_settings
from hypothesis import HealthCheck, event, given, settings
from hypothesis import strategies as st

from numo9.contacts.models import Address, AddressKind
from numo9.i18n.errors import CatalogueError
from numo9.ledger.models import LedgerError
from numo9.payments.intents import prepare_intent
from numo9.payments.models import OnlinePayment, OnlinePaymentStatus
from numo9.payments.paylinks import issue_link
from numo9.payments.resolver import resolve
from numo9.sales.current import current_invoices, open_balance
from numo9.sales.ledger_check import ar_control, check_ar_control, check_trial_balance
from numo9.sales.models import CustomerPayment, Invoice, InvoiceLine
from numo9.sales.posting import approve, recalculate
from numo9.sales.revise import revise
from numo9.sales.revisions import build_revision
from numo9.tax.resolver import code_for
from numo9.tenancy.context import org_context
from tests.contact_helpers import contact
from tests.paylink_helpers import DAY, intent_event, invoice_books
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway

pytestmark = pytest.mark.django_db
D = Decimal
ZERO = D("0.00")
SEQUENCES = int(os.environ.get("NUMO9_PAY_PROPERTY_EXAMPLES", "40"))

quantities = st.integers(1, 40).map(lambda n: D(n) / 2)  # 0.5 … 20 hours at 100.00 + HST
share = st.one_of(st.none(), st.integers(1, 100))  # full balance, or a percentage of it
steps = st.lists(
    st.one_of(
        st.tuples(st.just("revise"), quantities),
        st.tuples(st.just("pay"), share),
        st.tuples(st.just("fail"), share),
        st.tuples(st.just("replay")),
        st.tuples(st.just("stale"), quantities),
    ),
    min_size=1,
    max_size=8,
)


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def books() -> dict[str, Any]:
    made = invoice_books("AR Property Ltd.")
    made["count"] = 0
    return made


def sequence_start(books: dict[str, Any], quantity: Decimal) -> dict[str, Any]:
    """A fresh Ontario customer with one approved invoice and a pay link allowing partials."""
    books["count"] += 1
    org = books["org"]
    with org_context(org):
        who = contact(org, f"Online customer {books['count']}")
        Address(
            organisation=org, contact=who, kind=AddressKind.BILLING, country="CA", province="ON"
        ).save()
        invoice = Invoice(organisation=org, contact=who, date=DAY)
        invoice.save()
        InvoiceLine(
            organisation=org,
            document=invoice,
            description="Hours",
            quantity=quantity,
            unit_price=D("100.00"),
            account=books["revenue"],
            tax_code=code_for("sales.ON.standard", "sales", DAY, org),
        ).save()
        recalculate(invoice)
    invoice = approve(invoice, books["owner"])
    _link, token = issue_link(invoice, allow_partial=True)
    return {"who": who, "invoice": invoice, "token": token, "last": None, "succeeded": set()}


def ledger(books: dict[str, Any], who: Any) -> Decimal:
    row = ar_control(books["org"], who).get(who.pk)
    return row.ledger if row is not None else ZERO


def amount_for(books: dict[str, Any], run: dict[str, Any], part: int | None) -> Decimal | None:
    if part is None:
        return None
    with org_context(books["org"]):
        balance = open_balance(Invoice._base_manager.get(pk=run["invoice"].pk))
    return max(D("0.01"), (balance * part / 100).quantize(D("0.01")))


def do_revise(books: dict[str, Any], run: dict[str, Any], quantity: Decimal) -> None:
    with org_context(books["org"]):
        opened = build_revision(Invoice._base_manager.get(pk=run["invoice"].pk))
    opened.lines[0]["quantity"] = quantity
    opened.reason = "Property test"
    revise(run["invoice"], opened, books["owner"])


def succeed(books: dict[str, Any], run: dict[str, Any], payment: OnlinePayment) -> None:
    """Deliver the success; AR must drop by exactly the amount (once)."""
    who = run["who"]
    first = payment.pk not in run["succeeded"]
    before = ledger(books, who)
    intent_event(books, payment, "succeeded")
    expected = before - payment.amount if first else before
    assert ledger(books, who) == expected, "AR did not move by exactly the payment"
    run["succeeded"].add(payment.pk)
    run["last"] = payment


def step(books: dict[str, Any], run: dict[str, Any], op: tuple[Any, ...]) -> None:
    kind, who = op[0], run["who"]
    if kind == "revise":
        do_revise(books, run, op[1])
    elif kind in ("pay", "fail"):
        payment, _secret = prepare_intent(resolve(run["token"]), amount_for(books, run, op[1]))
        if kind == "pay":
            succeed(books, run, payment)
        else:
            before = ledger(books, who)
            intent_event(books, payment, "payment_failed")
            assert ledger(books, who) == before, "a failed payment moved AR"
    elif kind == "replay" and run["last"] is not None:
        succeed(books, run, run["last"])
    elif kind == "stale":
        payment, _secret = prepare_intent(resolve(run["token"]))
        do_revise(books, run, op[1])
        succeed(books, run, payment)


def assert_whole(books: dict[str, Any], run: dict[str, Any]) -> None:
    org, who = books["org"], run["who"]
    assert check_ar_control(org, who) == [] and check_trial_balance(org) == []
    row = ar_control(org, who).get(who.pk)
    with org_context(org):
        items = current_invoices(org, contact=who)
        if row is not None:
            assert row.invoices == sum((item.balance for item in items), ZERO)
            assert row.ledger == row.expected
        for item in items:
            invoice = Invoice._base_manager.get(pk=item.invoice_id)
            assert ZERO <= item.balance <= item.total
            assert open_balance(invoice) == item.balance
        succeeded = OnlinePayment.objects.filter(
            invoice=run["invoice"], status=OnlinePaymentStatus.SUCCEEDED
        )
        assert succeeded.count() == len(run["succeeded"])
        assert CustomerPayment.objects.filter(contact=who).count() == len(run["succeeded"])


@settings(
    max_examples=SEQUENCES,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(first=quantities, ops=steps)
def test_online_payments_keep_ar_equal_to_open_current_revisions(
    books: dict[str, Any], first: Decimal, ops: list[tuple[Any, ...]]
) -> None:
    run = sequence_start(books, first)
    for op in ops:
        before = ledger(books, run["who"])
        try:
            step(books, run, op)
            event(f"{op[0]}: done")
        except (CatalogueError, LedgerError, ValidationError):  # refused (paid, amount…)
            event(f"{op[0]}: refused")
            assert ledger(books, run["who"]) == before, f"a refused {op[0]} changed AR"
        assert_whole(books, run)
