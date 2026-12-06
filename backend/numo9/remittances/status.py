"""Remittance status machine, overdue job and reminders (N-07-T08, A-08 jobs, A-07 notifications).

**Status** — derived from the dates and the money, recorded when it changes
(``target(remittance, today)``):

- ``paid`` — something was paid and nothing is left to remit (``balance`` 0);
- ``open`` — the period hasn't ended yet, or there is nothing to remit (amount 0, nothing paid);
- ``overdue`` — after the due date with a balance;
- ``due`` — the period ended, the due date isn't past, a balance remains.

``sync(remittance, today)`` moves the remittance to its target through the allowed transitions
(``TRANSITIONS``): open → due → overdue, any → paid, and back from paid when a run posted after the
payment leaves a balance (N-07-T05 "recalculated after payment"). Each move is one audit event
``remittances.remittance.<status>`` (``changes = {"status": [before, after]}``, meta: period, due
date, amount, balance) and calls the ``STATUS_HOOKS`` (the deadline feed, N-07-T11). It runs after
every recalculation (``aggregation.AFTER_REFRESH``), after a payment (N-07-T09) and in the job.

**Reminders** — 7, 3 and 1 days before the due date, and an overdue notice (milestone 0) the day
after it, each **once** per remittance (``RemittanceReminder``, unique per remittance and
milestone — the job may run twice, late or on two workers); only the latest milestone reached is
sent (a job that missed a day doesn't send three). No reminder for a paid remittance or one with
nothing to remit. Recipients: the organisation's owners, admins and payroll members, in the app
and by email per their preferences (category Reminders).

**Job** ``numo9.remittances.daily`` (Celery beat, hourly: organisations' days start at different
UTC hours) — every remittance not settled: status synced on the organisation's local date, the
reminder due sent; one transaction per remittance under a row lock.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text
from numo9.tenancy.context import org_context

from .models import Remittance, RemittanceReminder, RemittanceStatus

S = RemittanceStatus
ZERO = Decimal("0.00")

TRANSITIONS: dict[str, frozenset[str]] = {
    S.OPEN: frozenset({S.DUE, S.OVERDUE, S.PAID}),
    S.DUE: frozenset({S.OVERDUE, S.PAID, S.OPEN}),
    S.OVERDUE: frozenset({S.PAID, S.OPEN}),
    S.PAID: frozenset({S.OPEN, S.DUE, S.OVERDUE}),
}

#: Called once per status change, inside the transaction: ``hook(remittance, before, after)``.
STATUS_HOOKS: list[Any] = []

#: Reminder milestones: days before the due date; 0 = the overdue notice.
MILESTONES: tuple[int, ...] = (7, 3, 1, 0)

DUE_EVENT = "payroll.remittance_due"
OVERDUE_EVENT = "payroll.remittance_overdue"
#: Revenu Québec remittances (N-07-T06) have their own wording.
RQ_DUE_EVENT = "payroll.rq_remittance_due"
RQ_OVERDUE_EVENT = "payroll.rq_remittance_overdue"
JOB = "numo9.remittances.daily"
RECIPIENT_ROLES: tuple[str, ...] = ("owner", "admin", "payroll")

register_event(DUE_EVENT, NotificationCategory.REMINDERS, title_key="notifications.remittances.due")
register_event(
    OVERDUE_EVENT, NotificationCategory.REMINDERS, title_key="notifications.remittances.overdue"
)
register_text(
    "notifications.remittances.due",
    _("Source deductions of %(amount)s are due in %(days)s days"),
    _(
        "The %(period)s remittance for RP account %(account)s (%(amount)s) is due on "
        "%(due_date)s. Pay it in your bank or CRA My Business Account and record the payment in "
        "Numo9."
    ),
)
register_text(
    "notifications.remittances.overdue",
    _("Source deductions of %(amount)s are overdue"),
    _(
        "The %(period)s remittance for RP account %(account)s was due on %(due_date)s and "
        "%(amount)s is still to remit. The CRA charges penalties and interest on late "
        "remittances: pay it as soon as possible, then record the payment in Numo9."
    ),
)


register_event(
    RQ_DUE_EVENT, NotificationCategory.REMINDERS, title_key="notifications.remittances.rq_due"
)
register_event(
    RQ_OVERDUE_EVENT,
    NotificationCategory.REMINDERS,
    title_key="notifications.remittances.rq_overdue",
)
register_text(
    "notifications.remittances.rq_due",
    _("Québec source deductions of %(amount)s are due in %(days)s days"),
    _(
        "The %(period)s Revenu Québec remittance (QPP, QPIP, Québec income tax, Health Services "
        "Fund) of %(amount)s is due on %(due_date)s. Pay it in your bank or My Account for "
        "businesses and record the payment in Numo9."
    ),
)
register_text(
    "notifications.remittances.rq_overdue",
    _("Québec source deductions of %(amount)s are overdue"),
    _(
        "The %(period)s Revenu Québec remittance was due on %(due_date)s and %(amount)s is still "
        "to remit. Revenu Québec charges penalties and interest on late remittances: pay it as "
        "soon as possible, then record the payment in Numo9."
    ),
)


def period_label(remittance: Remittance) -> str:
    return f"{remittance.period_start.isoformat()} – {remittance.period_end.isoformat()}"


def target(remittance: Remittance, today: dt.date) -> str:
    """The status the remittance should have on ``today`` (module docstring)."""
    amount, paid = Decimal(remittance.amount), Decimal(remittance.paid_amount)
    if paid > 0 and remittance.balance <= 0:
        return S.PAID
    if amount <= 0 or today <= remittance.period_end:
        return S.OPEN
    if today > remittance.due_date:
        return S.OVERDUE
    return S.DUE


def _today(remittance: Remittance, today: dt.date | None) -> dt.date:
    if today is not None:
        return today
    from numo9.contacts.models import organisation_today

    return organisation_today(remittance.organisation)


def sync(remittance: Remittance, today: dt.date | None = None, *, actor: Any = None) -> Remittance:
    """Move ``remittance`` to its status for ``today`` (saves; call inside a transaction)."""
    from numo9.audit.service import record

    before = remittance.status
    after = target(remittance, _today(remittance, today))
    if after == before:
        return remittance
    if after not in TRANSITIONS[before]:  # pragma: no cover - every target is reachable
        raise ValueError(f"remittance status {before} → {after} is not allowed")
    remittance.status = after
    remittance.save(update_fields=["status", "updated_at"])
    record(
        f"remittances.remittance.{after}",
        obj=remittance,
        changes={"status": [before, after]},
        meta={
            "period": period_label(remittance),
            "due_date": remittance.due_date.isoformat(),
            "amount": f"{Decimal(remittance.amount):.2f}",
            "balance": f"{remittance.balance:.2f}",
        },
        actor=actor if getattr(actor, "is_authenticated", False) else None,
    )
    for hook in STATUS_HOOKS:
        hook(remittance, before, after)
    return remittance


def after_refresh(remittance: Remittance) -> None:
    """``aggregation.AFTER_REFRESH`` hook: the status follows every recalculation."""
    sync(remittance)


# ---- reminders -----------------------------------------------------------------------------------


def due_milestone(remittance: Remittance, today: dt.date) -> int | None:
    """The reminder due on ``today``: 7, 3 or 1 days before the due date (the latest reached), 0
    once overdue; None when settled or nothing to remit."""
    if remittance.status == S.PAID or remittance.balance <= 0:
        return None
    left = (remittance.due_date - today).days
    if left < 0:
        return 0
    for milestone in (1, 3, 7):
        if left <= milestone:
            return milestone
    return None


def recipients(organisation: Any) -> list[Any]:
    from numo9.tenancy.models import OrganisationMember

    return [
        member.user
        for member in OrganisationMember.objects.filter(
            organisation=organisation, role__in=RECIPIENT_ROLES
        )
        .select_related("user")
        .order_by("id")
    ]


def link(remittance: Remittance) -> str:
    return f"/o/{remittance.organisation.public_id}/payroll/remittances/{remittance.public_id}"


def _params(remittance: Remittance, days: int) -> dict[str, Any]:
    from numo9.documents.formatting import format_money

    return {
        "amount": format_money(remittance.balance),
        "days": days,
        "period": period_label(remittance),
        "account": remittance.registration.display_number,
        "due_date": remittance.due_date.isoformat(),
    }


def send_reminder(remittance: Remittance, milestone: int) -> bool:
    """Send a milestone's reminder once; False when it was already sent."""
    from numo9.notifications.services import notify

    organisation = remittance.organisation
    try:
        with transaction.atomic(), org_context(organisation):
            row = RemittanceReminder.objects.create(
                organisation=organisation, remittance=remittance, milestone=milestone
            )
            people = recipients(organisation)
            if people:
                rq = remittance.agency == "rq"
                notify(
                    (RQ_OVERDUE_EVENT if rq else OVERDUE_EVENT)
                    if milestone == 0
                    else (RQ_DUE_EVENT if rq else DUE_EVENT),
                    people,
                    organisation=organisation,
                    params=_params(remittance, milestone),
                    link=link(remittance),
                )
            row.recipients = len(people)
            row.save(update_fields=["recipients"])
    except IntegrityError:
        return False
    return True


# ---- the job -------------------------------------------------------------------------------------


def process(remittance_id: int, now: Any = None) -> dict[str, Any]:
    """Sync one remittance and send its due reminder (one transaction, row lock)."""
    from numo9.contacts.models import organisation_today

    with transaction.atomic():
        remittance = (
            Remittance._base_manager.select_for_update()
            .select_related("organisation", "registration")
            .get(pk=remittance_id)
        )
        today = organisation_today(remittance.organisation, now=now or timezone.now())
        with org_context(remittance.organisation):
            before = remittance.status
            sync(remittance, today)
            milestone = due_milestone(remittance, today)
            sent = milestone is not None and send_reminder(remittance, milestone)
    return {"moved": remittance.status != before, "milestone": milestone if sent else None}


def run_daily(now: Any = None) -> dict[str, int]:
    """Every remittance not settled (module docstring); returns counts. Safe to run again."""
    counts = {"checked": 0, "moved": 0, **{f"reminder_{m}": 0 for m in MILESTONES}}
    ids = (
        Remittance._base_manager.filter(deleted_at__isnull=True)
        .exclude(status=S.PAID)
        .order_by("pk")
        .values_list("pk", flat=True)
    )
    for remittance_id in ids:
        result = process(remittance_id, now)
        counts["checked"] += 1
        counts["moved"] += int(result["moved"])
        if result["milestone"] is not None:
            counts[f"reminder_{result['milestone']}"] += 1
    return counts
