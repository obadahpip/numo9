"""Invoice reminders — the eligibility engine (D-07-T03).

``eligibility(invoice, step=None, as_at=…)`` → ``Eligibility``: may a reminder go out for the
invoice today, and for how much? Checked by the daily job (D-07-T04), the schedule preview and
any manual send — the one place the rules live. The first rule that applies is the reason
(``Eligibility.reason``, a stable code the reminder log and the screens show):

1. ``not_posted`` — a draft or an invoice awaiting approval: the customer has no invoice yet;
2. ``void`` — a voided invoice is never reminded;
3. ``paid`` — nothing left to pay on the **current revision** (payments, customer credits and
   credit notes applied, ``sales.current``);
4. ``disputed`` / ``opted_out`` — the customer disputes the invoice, or asked for no reminders
   (``disputes.reminder_block``, D-07-T07);
5. ``paused`` — someone paused the invoice's reminders (``set_reminders_paused``);
6. ``no_due_date`` — steps count from the due date: without one there is nothing to count from;
7. ``below_minimum`` — what is still owing is under the step's ``min_amount``;
8. ``credit_covered`` — the customer's unused credit in the invoice's currency (prepayments,
   overpayments, credit notes not applied: ``current.unapplied_credit``) covers what is owing —
   apply the credit instead of chasing the customer.

An eligible invoice's ``amount_due`` is its open balance at the current revision (a partial
payment is reminded for the remainder), and ``number`` its current number ("101-1").
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.ledger.models import LedgerError
from numo9.tenancy.context import org_context

from .current import ZERO, current_number, current_of, unapplied_credit
from .disputes import reminder_block
from .models import POSTED_STATUSES, Invoice, InvoiceStatus

NOT_POSTED = "not_posted"
VOID = "void"
PAID = "paid"
PAUSED = "paused"
NO_DUE_DATE = "no_due_date"
BELOW_MINIMUM = "below_minimum"
CREDIT_COVERED = "credit_covered"
#: Every reason an invoice is not reminded, in the order they are checked.
REASONS = (
    NOT_POSTED,
    VOID,
    PAID,
    "disputed",
    "opted_out",
    PAUSED,
    NO_DUE_DATE,
    BELOW_MINIMUM,
    CREDIT_COVERED,
)


@dataclass(frozen=True)
class Eligibility:
    reason: str  # "" when a reminder may go out
    amount_due: Decimal = ZERO
    number: str = ""

    @property
    def eligible(self) -> bool:
        return not self.reason


class ReminderRefused(LedgerError):
    """A reminder change the rules refuse (``code`` names the rule)."""


def _today(invoice: Invoice) -> dt.date:
    from django.utils import timezone

    from numo9.orgsettings.locks import local_date

    return local_date(invoice.organisation, timezone.now())


def eligibility(invoice: Invoice, step: Any = None, *, as_at: dt.date | None = None) -> Eligibility:
    """Whether a reminder (of ``step``, for its minimum amount) may go out (module docstring)."""
    day = as_at or _today(invoice)
    if invoice.status not in POSTED_STATUSES:
        return Eligibility(NOT_POSTED)
    if invoice.status == InvoiceStatus.VOID:
        return Eligibility(VOID)
    number = current_number(invoice)
    current = current_of(invoice)
    balance = current.balance if current is not None else ZERO
    if invoice.status == InvoiceStatus.PAID or balance <= ZERO:
        return Eligibility(PAID, ZERO, number)
    blocked = reminder_block(invoice)
    if blocked:
        return Eligibility(blocked, balance, number)
    if invoice.reminders_paused:
        return Eligibility(PAUSED, balance, number)
    if invoice.due_date is None:
        return Eligibility(NO_DUE_DATE, balance, number)
    minimum = Decimal(getattr(step, "min_amount", None) or ZERO)
    if balance < minimum:
        return Eligibility(BELOW_MINIMUM, balance, number)
    if unapplied_credit(invoice.contact, invoice.currency, day) >= balance:
        return Eligibility(CREDIT_COVERED, balance, number)
    return Eligibility("", balance, number)


def set_reminders_paused(invoice: Invoice, paused: bool, user: Any = None) -> Invoice:
    """Pause or resume the invoice's reminders (audited: the invoice is an audited record)."""
    with org_context(invoice.organisation), transaction.atomic():
        locked: Invoice = Invoice._base_manager.select_for_update().get(pk=invoice.pk)
        if locked.status not in POSTED_STATUSES or locked.status == InvoiceStatus.VOID:
            raise ReminderRefused(
                _("Only a posted invoice that isn't void has reminders to pause."),
                code="sales.reminder.not_posted",
            )
        if locked.reminders_paused != paused:
            locked.reminders_paused = paused
            locked.save(update_fields=["reminders_paused", "updated_at"])
        invoice.reminders_paused = locked.reminders_paused
        return locked
