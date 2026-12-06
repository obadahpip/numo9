"""ROE reminders (N-09-T07; A-07 notifications, A-08 jobs).

An ROE is due within **5 calendar days** after the end of the pay period in which the worker's
earnings were interrupted (``ROE.due_on``; docs/payroll/roe.md). The hourly job
``numo9.roe.daily`` reminds the organisation's owners, admins and payroll members:

- **due** — from the day after the interruption, during those 5 days, while the ROE isn't
  submitted: for every ROE in draft or ready (the interruption is its block 11, the last day for
  which paid; due date ``ROE.due_on``) and for every worker terminated in the last
  ``LOOKBACK_DAYS`` days without an ROE reaching the termination date (interruption = the
  termination date; due date = 5 days after it at the earliest — the final pay period end isn't
  known yet);
- **overdue** — the day after the due date, still not submitted.

Each reminder is sent **once** per worker, interruption date and milestone (``ROEReminder``,
unique — the job may run twice, late or on two workers); only the latest milestone reached is
sent (a job that missed the window sends the overdue notice alone). Amended ROEs (block 2) are
corrections, not interruptions: no reminder. Unpaid leave of 7 days or more becomes an
interruption once the leave / payroll data marks it (M-03 / N-09-T03 seam:
``INTERRUPTION_SOURCES``).

In the app and by email per the recipients' preferences (category Reminders), linking to the ROE
form (or the new-ROE form for the worker).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text
from numo9.tenancy.context import org_context

from .models import DUE_DAYS, ROE, ReminderMilestone, ROEReminder, ROEStatus

DUE_EVENT = "payroll.roe_due"
OVERDUE_EVENT = "payroll.roe_overdue"
JOB = "numo9.roe.daily"
RECIPIENT_ROLES: tuple[str, ...] = ("owner", "admin", "payroll")
#: Terminations older than this are not chased by a first reminder (deployment, old data).
LOOKBACK_DAYS = 45

register_event(DUE_EVENT, NotificationCategory.REMINDERS, title_key="notifications.roe.due")
register_event(OVERDUE_EVENT, NotificationCategory.REMINDERS, title_key="notifications.roe.overdue")
register_text(
    "notifications.roe.due",
    _("Record of Employment for %(worker)s due by %(due_date)s"),
    _(
        "%(worker)s's insurable earnings stopped on %(interruption)s. The Record of Employment is "
        "due in ROE Web within 5 calendar days after the end of the final pay period "
        "(%(due_date)s). Review the ROE data in Numo9, export it and record the serial number "
        "once it is submitted."
    ),
)
register_text(
    "notifications.roe.overdue",
    _("Record of Employment for %(worker)s is overdue"),
    _(
        "The Record of Employment for %(worker)s was due on %(due_date)s and isn't recorded as "
        "submitted. Submit it in ROE Web as soon as possible, then record its serial number in "
        "Numo9."
    ),
)


@dataclass(frozen=True)
class Interruption:
    """A worker's interruption of earnings that needs an ROE."""

    organisation: Any
    worker: Any
    interruption_on: dt.date
    due_on: dt.date
    roe: ROE | None


#: Extra sources of interruptions (e.g. unpaid leave ≥ 7 days, N-09-T03): ``f(today) →
#: iterable of Interruption``.
INTERRUPTION_SOURCES: list[Callable[[dt.date], Iterable[Interruption]]] = []


def milestone(item: Interruption, today: dt.date) -> str | None:
    """The reminder due on ``today`` (module docstring)."""
    if today > item.due_on:
        return ReminderMilestone.OVERDUE
    if today > item.interruption_on:
        return ReminderMilestone.DUE
    return None


def open_roes() -> Iterable[Interruption]:
    rows = (
        ROE._base_manager.filter(
            deleted_at__isnull=True,
            amends__isnull=True,
            status__in=[ROEStatus.DRAFT, ROEStatus.READY],
        )
        .select_related("organisation", "worker")
        .order_by("pk")
    )
    for roe in rows:
        yield Interruption(roe.organisation, roe.worker, roe.last_day_paid, roe.due_on, roe)


def terminations_without_roe(today: dt.date) -> Iterable[Interruption]:
    from numo9.people.models import Worker

    since = today - dt.timedelta(days=LOOKBACK_DAYS)
    workers = (
        Worker._base_manager.filter(
            deleted_at__isnull=True,
            termination_date__isnull=False,
            termination_date__gte=since,
            termination_date__lt=today,
        )
        .select_related("organisation")
        .order_by("pk")
    )
    for worker in workers:
        stopped = worker.termination_date
        if stopped is None:  # pragma: no cover - filtered above
            continue
        covered = ROE._base_manager.filter(
            worker=worker,
            deleted_at__isnull=True,
            final_pay_period_end__gte=stopped,
        ).exists()
        if not covered:
            yield Interruption(
                worker.organisation,
                worker,
                stopped,
                stopped + dt.timedelta(days=DUE_DAYS),
                None,
            )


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


def link(item: Interruption) -> str:
    base = f"/o/{item.organisation.public_id}/payroll/roe"
    if item.roe is not None:
        return f"{base}/{item.roe.public_id}"
    return f"{base}/new?worker={item.worker.public_id}"


def worker_name(worker: Any) -> str:
    first = worker.preferred_name or worker.legal_first_name
    return f"{first} {worker.legal_last_name}".strip()


def send(item: Interruption, step: str) -> bool:
    """Send ``step``'s reminder for ``item`` once; False when it was already sent."""
    from numo9.notifications.services import notify

    organisation = item.organisation
    try:
        with transaction.atomic(), org_context(organisation):
            row = ROEReminder.objects.create(
                organisation=organisation,
                worker=item.worker,
                roe=item.roe,
                interruption_on=item.interruption_on,
                due_on=item.due_on,
                milestone=step,
            )
            people = recipients(organisation)
            if people:
                notify(
                    OVERDUE_EVENT if step == ReminderMilestone.OVERDUE else DUE_EVENT,
                    people,
                    organisation=organisation,
                    params={
                        "worker": worker_name(item.worker),
                        "interruption": item.interruption_on.isoformat(),
                        "due_date": item.due_on.isoformat(),
                    },
                    link=link(item),
                )
            row.recipients = len(people)
            row.save(update_fields=["recipients"])
    except IntegrityError:
        return False
    return True


def _today(organisation: Any, now: Any) -> dt.date:
    from numo9.contacts.models import organisation_today

    return organisation_today(organisation, now=now or timezone.now())


def run_daily(now: Any = None) -> dict[str, int]:
    """Every open interruption (module docstring); returns counts. Safe to run again."""
    counts = {"checked": 0, "due": 0, "overdue": 0}
    utc_today = (now or timezone.now()).date()
    sources: list[Iterable[Interruption]] = [
        open_roes(),
        terminations_without_roe(utc_today + dt.timedelta(days=1)),
        *(source(utc_today) for source in INTERRUPTION_SOURCES),
    ]
    for source in sources:
        for item in source:
            counts["checked"] += 1
            today = _today(item.organisation, now)
            step = milestone(item, today)
            if step is not None and send(item, step):
                counts[step] += 1
    return counts
