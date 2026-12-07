"""Scheduling (G-09-T20, [EXTRA] E1) — "pay later" on the due date, with reminders.

``schedule_payment(obligation, user, scheduled_for, **options)`` — a payment **scheduled** for a
date (today or later, not after the due date — ``taxpayments.schedule.date``), within the
person's approval limit (``taxpayments.schedule.approval``: above it, pay now through the
approval flow) and with the step-up code when the amount needs it (G-09-T14).

``run_due(now=None)`` — the job (``numo9.taxpayments.scheduled``, hourly: organisations' days
start at different UTC hours), each item in its own transaction:

1. every **scheduled** payment whose date has come (organisation's today): on a provider or
   bank-file route it becomes **initiated** and is sent (``provider_route.send``) — **once**
   (the state machine moves it out of *scheduled*; a later run finds nothing); a send error
   leaves it initiated with the error in its events; on the assisted route the people are
   reminded to pay it today (``tax.payment_scheduled_today``, once — milestone ``-1``);
2. **reminders** — every obligation with a balance owing is reminded 3 business days before its
   due date and on the due date (``tax.payment_due``; business days: weekends and federal
   statutory holidays, N-13), each once (``TaxPaymentReminder``, unique per milestone).
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.taxproviders.interface import ProviderError, resolve_route
from numo9.tenancy.context import org_context

from . import notices
from .approvals import DOC_TYPE, _require
from .models import (
    ZERO,
    EventSource,
    PaymentStatus,
    TaxObligation,
    TaxPayment,
    TaxPaymentError,
    TaxPaymentReminder,
)
from .payments import Started, start_payment
from .permissions import PAYMENTS_INITIATE
from .states import transition
from .stepup import require_step_up

logger = logging.getLogger("numo9.taxpayments.scheduling")
JOB = "numo9.taxpayments.scheduled"
SCHEDULED_TODAY = -1


def schedule_payment(
    obligation: TaxObligation,
    user: Any,
    scheduled_for: dt.date,
    *,
    totp_code: str | None = None,
    **options: Any,
) -> Started:
    """Schedule a payment for a date (module docstring)."""
    from numo9.contacts.models import organisation_today
    from numo9.rbac.approvals import can_approve

    organisation = obligation.organisation
    _require(
        user,
        organisation,
        PAYMENTS_INITIATE.key,
        "taxpayments.payment.permission",
        _("You can't pay taxes in this organisation."),
    )
    today = organisation_today(organisation)
    if scheduled_for < today or scheduled_for > obligation.due_date:
        raise TaxPaymentError.on(
            "scheduled_for",
            _("Schedule the payment between today and the due date (%(due)s).")
            % {"due": obligation.due_date.isoformat()},
            "taxpayments.schedule.date",
        )
    amount = options.get("amount")
    value = obligation.balance if amount is None else amount
    if not can_approve(user, DOC_TYPE, value, organisation=organisation):
        raise TaxPaymentError.on(
            "amount",
            _("This amount is over your approval limit: pay it now so an approver can approve it."),
            "taxpayments.schedule.approval",
        )
    require_step_up(user, value, totp_code)
    started = start_payment(obligation, user=user, status=PaymentStatus.SCHEDULED, **options)
    if started.created:
        with org_context(organisation):
            started.payment.scheduled_for = scheduled_for
            started.payment.save(update_fields=["scheduled_for", "updated_at"])
    return started


def business_days_before(day: dt.date, count: int) -> dt.date:
    from numo9.remittances.schedule import BusinessDays

    calendar = BusinessDays()
    current, left = day, count
    while left:
        current -= dt.timedelta(days=1)
        if calendar.is_business_day(current):
            left -= 1
    return current


def remind(obligation: TaxObligation, milestone: int, event: str) -> bool:
    """Send a milestone's reminder once; False when already sent."""
    try:
        with transaction.atomic(), org_context(obligation.organisation):
            row = TaxPaymentReminder.objects.create(
                organisation=obligation.organisation, obligation=obligation, milestone=milestone
            )
            row.recipients = notices.send(event, obligation)
            row.save(update_fields=["recipients"])
    except IntegrityError:
        return False
    return True


def _run_scheduled(payment: TaxPayment, counts: dict[str, int]) -> None:
    from .provider_route import send

    organisation = payment.organisation
    try:
        route = resolve_route(organisation)
    except ProviderError:
        route = None
    if route is None or route.provider is None:
        if remind(payment.obligation, SCHEDULED_TODAY, notices.SCHEDULED_EVENT):
            counts["reminded"] += 1
        return
    moved = transition(
        payment,
        PaymentStatus.INITIATED,
        source=EventSource.SYSTEM,
        note=str(_("Scheduled date reached")),
    )
    counts["initiated"] += 1
    try:
        send(moved)
    except TaxPaymentError as error:
        counts["errors"] += 1
        logger.warning("scheduled tax payment %s not sent: %s", payment.public_id, error.messages)


def run_due(now: Any = None) -> dict[str, int]:
    """The hourly job (module docstring)."""
    from numo9.contacts.models import organisation_today

    moment = now or timezone.now()
    counts = {"initiated": 0, "reminded": 0, "errors": 0, "due_reminders": 0}
    payments = (
        TaxPayment._base_manager.filter(
            status=PaymentStatus.SCHEDULED,
            scheduled_for__isnull=False,
            deleted_at__isnull=True,
        )
        .select_related("organisation", "obligation")
        .order_by("scheduled_for", "pk")
    )
    for payment in payments:
        today = organisation_today(payment.organisation, now=moment)
        if payment.scheduled_for and payment.scheduled_for <= today:
            with org_context(payment.organisation):
                _run_scheduled(payment, counts)
    obligations = TaxObligation._base_manager.filter(
        deleted_at__isnull=True, balance__gt=ZERO
    ).select_related("organisation")
    for obligation in obligations:
        today = organisation_today(obligation.organisation, now=moment)
        if today == obligation.due_date:
            milestone = 0
        elif today == business_days_before(obligation.due_date, 3):
            milestone = 3
        else:
            continue
        if remind(obligation, milestone, notices.DUE_EVENT):
            counts["due_reminders"] += 1
    return counts
