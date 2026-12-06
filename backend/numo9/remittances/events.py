"""Remittance deadline feed for the deadline calendar (O-04) and the dashboards (K-05 / V-04) —
N-07-T11.

**Event.** Whenever a remittance is created or its due date, amount, payment or status changes,
one business event ``payroll.remittance.deadline`` is published in the same transaction:

- to the transactional outbox (``numo9.jobs.outbox.emit``, D-03b: webhooks, the mobile app, and
  the O-04 regenerate subscription "N-07 schedule change → enqueue regenerate for org"), keyed on
  the remittance and the facts that changed, so a recalculation that changes nothing publishes
  nothing new (the outbox is idempotent per key);
- to the in-process hooks ``DEADLINE_HOOKS`` (``hook(remittance, payload)``): O-04's ``Deadline``
  read model subscribes here when it is built (Phase 4), like it does to ``FILING_EVENTS`` of
  G-03a.

The payload carries O-04's **natural key** ``<org>:payroll_remittance:<registration>:<period
start>`` (regenerating never duplicates), the type ``payroll_remittance``, the RP account, the
period, the due date (and the date before the business-day roll), the status — open / due /
overdue / paid — and O-04's status for it (``upcoming`` / ``due_soon`` / ``overdue`` / ``paid``),
the amount, paid and balance, and the screen's link.

**Dashboards.** The K-05 deadlines widget (and V-04, which reads the same service) gets the
remittances through ``register_provider("payroll_remittances", …)``: every unpaid remittance whose
period ended, and the next one, with the widget's status rule (overdue / due soon within 14 days /
upcoming).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import Remittance, RemittanceStatus

EVENT_TYPE = "payroll.remittance.deadline"
DEADLINE_TYPE = "payroll_remittance"
DUE_SOON_DAYS = 14

#: In-process subscribers (O-04): ``hook(remittance, payload)``, inside the transaction.
DEADLINE_HOOKS: list[Any] = []


def natural_key(remittance: Remittance) -> str:
    key = (
        f"{remittance.organisation.public_id}:{DEADLINE_TYPE}:"
        f"{remittance.registration.public_id}:{remittance.period_start.isoformat()}"
    )
    # the Revenu Québec remittance of the same period has its own deadline (N-07-T06)
    return f"{key}:rq" if remittance.agency == "rq" else key


def calendar_status(remittance: Remittance, today: dt.date) -> str:
    """O-04's status: paid, overdue, due soon (≤ 14 days) or upcoming."""
    if remittance.status == RemittanceStatus.PAID:
        return "paid"
    if remittance.due_date < today:
        return "overdue"
    if (remittance.due_date - today).days <= DUE_SOON_DAYS:
        return "due_soon"
    return "upcoming"


def link(remittance: Remittance) -> str:
    return f"/o/{remittance.organisation.public_id}/payroll/remittances/{remittance.public_id}"


def payload(remittance: Remittance, today: dt.date | None = None) -> dict[str, Any]:
    from numo9.contacts.models import organisation_today

    day = today or organisation_today(remittance.organisation)
    return {
        "natural_key": natural_key(remittance),
        "type": DEADLINE_TYPE,
        "remittance": str(remittance.public_id),
        "registration": str(remittance.registration.public_id),
        "rp_account": remittance.registration.display_number,
        "agency": remittance.agency,
        "remitter_type": remittance.remitter_type,
        "period_start": remittance.period_start.isoformat(),
        "period_end": remittance.period_end.isoformat(),
        "nominal_due_date": remittance.nominal_due_date.isoformat(),
        "due_date": remittance.due_date.isoformat(),
        "status": remittance.status,
        "calendar_status": calendar_status(remittance, day),
        "amount": f"{Decimal(remittance.amount):.2f}",
        "paid_amount": f"{Decimal(remittance.paid_amount):.2f}",
        "balance": f"{remittance.balance:.2f}",
        "href": link(remittance),
    }


def publish(remittance: Remittance) -> Any:
    """Publish the remittance's deadline (module docstring); returns the outbox event."""
    from numo9.jobs.outbox import emit

    body = payload(remittance)
    key = ":".join(
        (
            EVENT_TYPE,
            str(remittance.public_id),
            body["status"],
            body["due_date"],
            body["amount"],
            body["paid_amount"],
        )
    )
    event = emit(
        remittance.organisation,
        EVENT_TYPE,
        key=key[:200],
        aggregate=("remittances.remittance", str(remittance.public_id)),
        payload=body,
    )
    for hook in DEADLINE_HOOKS:
        hook(remittance, body)
    return event


def on_refresh(remittance: Remittance) -> None:
    """``aggregation.AFTER_REFRESH`` hook."""
    publish(remittance)


def on_status(remittance: Remittance, before: str, after: str) -> None:
    """``status.STATUS_HOOKS`` hook."""
    publish(remittance)


def remittance_deadlines(organisation: Any, today: dt.date) -> list[Any]:
    """K-05 / V-04 deadlines provider: unpaid remittances whose period ended, and the next one."""
    from numo9.dashboard.deadlines import Deadline

    found: list[Any] = []
    with org_context(organisation):
        unpaid = (
            Remittance.objects.filter(deleted_at__isnull=True)
            .exclude(status=RemittanceStatus.PAID)
            .select_related("registration", "organisation")
        )
        ended = [
            r for r in unpaid.filter(period_end__lt=today).order_by("period_start") if r.balance > 0
        ]
        upcoming = unpaid.filter(period_end__gte=today).order_by("period_start").first()
        for remittance in [*ended, *([upcoming] if upcoming else [])]:
            state = calendar_status(remittance, today)
            found.append(
                Deadline(
                    kind=DEADLINE_TYPE,
                    label=(
                        _("Revenu Québec payroll remittance %(account)s")
                        if remittance.agency == "rq"
                        else _("Payroll remittance %(account)s")
                    )
                    % {"account": remittance.registration.display_number},
                    period_start=remittance.period_start,
                    period_end=remittance.period_end,
                    due_date=remittance.due_date,
                    payment_due_date=remittance.due_date,
                    status=state,
                    href=link(remittance),
                )
            )
    return found
