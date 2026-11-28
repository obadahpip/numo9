"""D-03b-T13 — property test (Hypothesis): any sequence of invoice approvals, revisions (up and
down, below what is paid), payments received, customer credits applied and refunded, and credit
notes applied keeps the receivables books whole after **every** step:

- **AR control = Σ open current revisions − credits** — the customer's balance on the AR control
  account equals the open balances of the invoices' current revisions less unapplied customer
  credits and what credit notes have left (``numo9.sales.ledger_check``, D-05-T12);
- **TB = 0** — the accounting and tax trial balances net to zero;
- every invoice's status agrees with its current revision (Paid when covered), nothing is ever
  over-allocated, and a refused step changes nothing.

Each sequence has its own customer in one organisation, so after every step the check is that
customer's (``check_ar_control(org, contact)``) and the trial balance; the whole organisation's
``ledger_check`` runs every 25 sequences. Acceptance: 1,000 sequences. Each posts through the
real services (one to eight steps, about a second), so a routine run does 40 and
``NUMO9_REVISION_PROPERTY_EXAMPLES=1000`` runs the acceptance count (the release / nightly
setting).
"""

from __future__ import annotations

import os
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import transaction
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.banking.services import create_bank_account
from numo9.contacts.models import Address, AddressKind
from numo9.ledger.models import LedgerError
from numo9.sales.allocations import open_balance
from numo9.sales.credit_notes import apply_credit_note, credit_invoice
from numo9.sales.credit_notes import approve as approve_note
from numo9.sales.current import current_invoices
from numo9.sales.invoice_status import payment_status
from numo9.sales.ledger_check import (
    ar_control,
    check_ar_control,
    check_trial_balance,
    ledger_check,
)
from numo9.sales.models import CustomerCredit, Invoice, InvoiceLine
from numo9.sales.posting import approve, recalculate
from numo9.sales.receipts import apply_credit, receive_payment, refund_credit
from numo9.sales.revise import revise
from numo9.sales.revisions import build_revision
from numo9.tax.resolver import code_for
from numo9.tenancy.context import org_context
from tests.contact_helpers import contact
from tests.journal_helpers import people
from tests.sales_helpers import DAY, sales_books

pytestmark = pytest.mark.django_db
D = Decimal
ZERO = D("0.00")
SEQUENCES = int(os.environ.get("NUMO9_REVISION_PROPERTY_EXAMPLES", "40"))

cents = st.integers(1, 300_000).map(lambda n: D(n) / 100)
quantities = st.integers(1, 40).map(lambda n: D(n) / 2)  # 0.5 … 20 hours at 100.00
index = st.integers(0, 7)
steps = st.lists(
    st.one_of(
        st.tuples(st.just("invoice"), quantities),
        st.tuples(st.just("revise"), index, quantities),
        st.tuples(st.just("pay"), cents),
        st.tuples(st.just("apply_credit"), index, cents),
        st.tuples(st.just("refund"), cents),
        st.tuples(st.just("credit_note"), index, cents),
    ),
    min_size=1,
    max_size=8,
)


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books("Property Ltd.")
    books.update(people(books["org"]))
    books["bank"] = create_bank_account(books["org"], type="chequing", display_name="TD Chequing")
    books["count"] = 0
    return books


def customer(books: dict[str, Any]) -> Any:
    """A fresh Ontario customer for each sequence (the organisation's books carry over)."""
    books["count"] += 1
    org = books["org"]
    with org_context(org):
        made = contact(org, f"Property customer {books['count']}")
        Address(
            organisation=org, contact=made, kind=AddressKind.BILLING, country="CA", province="ON"
        ).save()
    return made


def new_invoice(books: dict[str, Any], who: Any, quantity: Decimal) -> Invoice:
    org = books["org"]
    with org_context(org):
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
    return approve(invoice, books["owner"])


def step(books: dict[str, Any], who: Any, invoices: list[Invoice], op: tuple[Any, ...]) -> None:
    owner, bank = books["owner"], books["bank"]
    kind = op[0]
    with org_context(books["org"]):
        credits = list(CustomerCredit.objects.filter(contact=who).order_by("pk"))
        live = [credit for credit in credits if credit.remaining > ZERO]
    if kind == "invoice":
        invoices.append(new_invoice(books, who, op[1]))
    elif kind == "revise" and invoices:
        target = invoices[op[1] % len(invoices)]
        with org_context(books["org"]):
            opened = build_revision(Invoice._base_manager.get(pk=target.pk))
        opened.lines[0]["quantity"] = op[2]
        opened.reason = "Property test"
        revise(target, opened, owner)
    elif kind == "pay":
        receive_payment(who, bank, DAY, op[1], owner)
    elif kind == "apply_credit" and invoices and live:
        apply_credit(live[0], invoices[op[1] % len(invoices)], op[2], owner, date=DAY)
    elif kind == "refund" and live:
        refund_credit(live[0], bank, DAY, op[1], owner)
    elif kind == "credit_note" and invoices:
        target = invoices[op[1] % len(invoices)]
        with transaction.atomic():  # one step: "Credit this invoice", approve, apply
            note = approve_note(credit_invoice(target, owner, date=DAY), owner)
            apply_credit_note(note, [(target, op[2])], owner)


def assert_whole(books: dict[str, Any], who: Any) -> None:
    org = books["org"]
    # AR control = Σ open current revisions − credits (the sequence's customer: the steps touch
    # no one else); TB = 0
    assert check_ar_control(org, who) == [] and check_trial_balance(org) == []
    row = ar_control(org, who).get(who.pk)
    with org_context(org):
        items = current_invoices(org, contact=who)
        if row is not None:
            assert row.invoices == sum((item.balance for item in items), ZERO)
            assert row.ledger == row.invoices - row.credits - row.unallocated - row.credit_notes
        for item in items:
            invoice = Invoice._base_manager.get(pk=item.invoice_id)
            assert item.paid + item.credited <= item.total  # never over-covered
            assert open_balance(invoice) == item.balance
            assert invoice.status == payment_status(invoice)
            assert invoice.total == item.total  # the rows hold the current revision


@settings(
    max_examples=SEQUENCES,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(ops=steps)
def test_any_sequence_keeps_ar_equal_to_open_current_revisions(
    books: dict[str, Any], ops: list[tuple[Any, ...]]
) -> None:
    who = customer(books)
    invoices: list[Invoice] = []
    for op in ops:
        before = ar_control(books["org"], who).get(who.pk)
        try:
            step(books, who, invoices, op)
        except (LedgerError, ValidationError):  # a refused step (over-allocation…) changes nothing
            after = ar_control(books["org"], who).get(who.pk)
            assert after == before, f"a refused {op[0]} changed the books"
        assert_whole(books, who)
    if books["count"] % 25 == 1:  # and the whole organisation, every 25 sequences
        assert ledger_check(books["org"]) == []
