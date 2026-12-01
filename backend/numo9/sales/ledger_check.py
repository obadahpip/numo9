"""Receivables ledger check (D-05-T12): the AR control account agrees with the documents.

``ar_control(organisation)`` → per customer (contact id) an ``ArControl``: the **ledger** — the
customer's balance on the accounts receivable control account (posted journal lines, debits −
credits) — and what the documents say it should be::

    Σ open balances of the current revisions (InvoiceCurrent, D-03b-T12)
    − unapplied customer credits (overpayments, prepayments, excess moved off a revised invoice)
    − payment amounts neither allocated nor held as a credit
    − what posted credit notes have left (not applied, not refunded)

``check_ar_control(organisation, contact=None)`` — a failure per customer whose two figures
differ, and one for the organisation's total (``contact``: that customer alone);
``check_trial_balance(organisation)`` — the accounting and tax trial balances net to zero
(Σ debit = Σ credit). ``ledger_check(organisation)`` runs both: an empty list means the
receivables books are consistent. Each failure is ``{"check", "contact",
"expected", "actual"}`` (amounts as text with two decimals).

**Foreign currency** (R-02-T08): the ledger is in CAD, so each foreign document counts at the CAD
it carries on AR — an invoice its converted total less the CAD its settlements relieved
(``numo9.sales.fx``), a customer credit / credit note what it was booked at less what its
applications and refunds carried, an unallocated payment at its rate. Base-currency documents
count at their own amounts (rate 1).

The check reads the books as they stand now (every posted journal, every live allocation): a
revision reverses the previous version on its own date and re-posts on the invoice date, so the
current state is the invariant every change must keep — the property test of D-03b-T13 runs it
after each step. Run it with ``manage.py ledger_check [--org PUBLIC_ID]`` and the
``data_validation`` tests on the fixture invoices.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db.models import Sum

from numo9.currencies.conversion import to_base
from numo9.currencies.rates import base_currency
from numo9.ledger.models import LOCKED_STATUSES, Book, JournalLine, SystemRole
from numo9.tenancy.context import org_context

from .current import NOTES_LIVE, current_invoices
from .fx import rate_of, relieved
from .models import CreditNote, CustomerCredit, CustomerPayment, Invoice, PaymentStatus

ZERO = Decimal("0.00")
CENT = Decimal("0.01")


def _money(value: Any) -> Decimal:
    return Decimal(value or 0).quantize(CENT)


@dataclass
class ArControl:
    """One customer's AR control balance and what its documents add up to."""

    contact_id: int
    ledger: Decimal = ZERO
    invoices: Decimal = ZERO  # Σ open balances of the current revisions
    credits: Decimal = ZERO  # unapplied customer credits
    unallocated: Decimal = ZERO  # payments neither allocated nor held as a credit
    credit_notes: Decimal = ZERO  # what posted credit notes have left

    @property
    def expected(self) -> Decimal:
        return self.invoices - self.credits - self.unallocated - self.credit_notes


def _posted_lines(organisation: Any) -> Any:
    return JournalLine._base_manager.filter(
        organisation=organisation, entry__status__in=sorted(LOCKED_STATUSES)
    )


def ar_control(organisation: Any, contact: Any = None) -> dict[int, ArControl]:
    """Per customer: the ledger and the documents' figures (module docstring); one customer's
    only when ``contact`` is given."""
    rows: dict[int, ArControl] = {}
    mine: dict[str, Any] = {} if contact is None else {"contact": contact}

    def row(contact_id: int) -> ArControl:
        return rows.setdefault(contact_id, ArControl(contact_id))

    base = base_currency(organisation)
    with org_context(organisation):
        ledger = (
            _posted_lines(organisation)
            .filter(account__system_role=SystemRole.AR, book__in=(Book.BOTH, Book.ACCOUNTING))
            .filter(**mine)
            .values("contact_id")
            .annotate(debit=Sum("debit"), credit=Sum("credit"))
            .order_by()
        )
        for found in ledger:
            if found["contact_id"] is not None:
                row(found["contact_id"]).ledger = _money(found["debit"]) - _money(found["credit"])
            else:  # an AR line without a customer can't be matched to any document
                row(0).ledger += _money(found["debit"]) - _money(found["credit"])
        items = current_invoices(organisation, contact=contact)
        foreign = {
            invoice.pk: invoice
            for invoice in Invoice._base_manager.filter(
                pk__in=[item.invoice_id for item in items]
            ).exclude(currency=base)
        }
        for item in items:
            invoice = foreign.get(item.invoice_id)
            if invoice is None:
                row(item.contact_id).invoices += item.balance
            elif item.balance > ZERO:  # R-02-T08: the CAD it still carries
                row(item.contact_id).invoices += to_base(
                    Decimal(invoice.total), rate_of(invoice)
                ) - relieved(invoice)
        held: dict[int, Decimal] = defaultdict(lambda: ZERO)
        for credit in CustomerCredit._base_manager.filter(organisation=organisation, **mine):
            row(credit.contact_id).credits += (
                _money(credit.remaining)
                if credit.currency == base
                else _credit_carried(credit, base)
            )
            if credit.payment_id is not None:
                held[credit.payment_id] += _money(credit.amount)
        for payment in CustomerPayment._base_manager.filter(
            organisation=organisation, status=PaymentStatus.POSTED, **mine
        ):
            loose = _money(payment.unallocated) - held[payment.pk]
            if loose > ZERO:
                row(payment.contact_id).unallocated += (
                    loose if payment.currency == base else to_base(loose, rate_of(payment))
                )
        for note in CreditNote._base_manager.filter(
            organisation=organisation, status__in=NOTES_LIVE, deleted_at__isnull=True, **mine
        ):
            row(note.contact_id).credit_notes += (
                _money(note.remaining) if note.currency == base else _note_carried(note)
            )
    return rows


def _credit_carried(credit: CustomerCredit, base: str) -> Decimal:
    """A foreign customer credit's CAD on AR: what it was booked at less what its live
    applications and its refunds carried (each at the credit's rate)."""
    rate = rate_of(credit)
    applied = sum(
        (
            to_base(Decimal(row.amount), rate)
            for row in credit.allocations.filter(reversed_at__isnull=True)
        ),
        ZERO,
    )
    refunded = sum(
        (to_base(Decimal(row.amount), rate) for row in credit.refunds.all()),
        ZERO,
    )
    return to_base(Decimal(credit.amount), rate) - applied - refunded


def _note_carried(note: CreditNote) -> Decimal:
    """A foreign credit note's CAD on AR: its converted total less what its live applications
    and its refunds carried at its rate."""
    rate = rate_of(note)
    applied = sum(
        (
            to_base(Decimal(row.amount), rate)
            for row in note.applications.filter(reversed_at__isnull=True)
        ),
        ZERO,
    )
    refunded = sum((to_base(Decimal(row.amount), rate) for row in note.refunds.all()), ZERO)
    return to_base(Decimal(note.total), rate) - applied - refunded


def _fail(check: str, contact: str, expected: Decimal, actual: Decimal) -> dict[str, str]:
    return {
        "check": check,
        "contact": contact,
        "expected": f"{expected:.2f}",
        "actual": f"{actual:.2f}",
    }


def check_ar_control(organisation: Any, contact: Any = None) -> list[dict[str, str]]:
    """AR control = Σ open current revisions − credits, per customer and in total (one
    customer's when ``contact`` is given)."""
    from numo9.contacts.models import Contact

    rows = ar_control(organisation, contact)
    names = dict(Contact._base_manager.filter(pk__in=list(rows)).values_list("pk", "display_name"))
    failures = [
        _fail("ar_control", names.get(contact_id, "(no customer)"), found.expected, found.ledger)
        for contact_id, found in sorted(rows.items())
        if found.expected != found.ledger
    ]
    expected = sum((found.expected for found in rows.values()), ZERO)
    actual = sum((found.ledger for found in rows.values()), ZERO)
    if expected != actual:
        failures.append(_fail("ar_control_total", "", expected, actual))
    return failures


def check_trial_balance(organisation: Any) -> list[dict[str, str]]:
    """Each book's trial balance nets to zero."""
    from numo9.ledger.trial_balance import trial_balance

    failures = []
    with org_context(organisation):
        for book in (Book.ACCOUNTING, Book.TAX):
            tb = trial_balance(book)
            if not tb.balanced:
                failures.append(_fail(f"trial_balance_{book}", "", tb.total_debit, tb.total_credit))
    return failures


def ledger_check(organisation: Any) -> list[dict[str, str]]:
    """Every receivables check (module docstring); empty = consistent."""
    return [*check_ar_control(organisation), *check_trial_balance(organisation)]
