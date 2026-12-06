"""Year-end carry-over (M-03-T06): cap, expiry, next year's grants — once per organisation and year.

The leave year is the calendar year. When an organisation's own date (A-05 ``local_date``: days
start at different UTC hours) reaches 1 January, the daily beat job ``numo9.leave.year_end``
(``dispatch``) starts the organisation job ``numo9.leave.carry_over`` for the year that ended,
with ``start_job(key=<year>)`` — the job's idempotency key is **organisation + year**. The job
(``close_year``):

1. for every policy with a balance and every worker with entries in it, takes the balance on
   31 December and posts one ``carry_over`` entry (``carry_over:<year>``) dated 31 December:
   minus the days over the policy's ``carry_over_cap_days`` (empty = everything is carried, 0 =
   nothing is), zero when everything is carried — the entry still records the balance, the cap,
   what was carried and forfeited (``detail``). A negative balance is carried as is. When the
   policy has ``carry_over_expiry_months`` and days were carried, ``expires_on`` is the last day
   of that month of the new year (3 months → 31 March);
2. makes the new year's yearly grants (``grant_year``) for the employees the grant policies apply
   to on 1 January;
3. records ``LeaveYearEnd(year)`` with the counts — the mark that the year is closed: the
   dispatcher doesn't start it again (job runs are purged after 30 days, the mark stays), and a
   second run finds it and does nothing. The job is atomic: entries and mark commit together.

**Expiry** — carried days not used by ``expires_on`` lapse. The same dispatcher starts
``numo9.leave.expire_carried`` (key: the organisation's date) when a carry-over entry has passed
its date without an ``expiry:<year>`` entry; ``expire_due`` posts minus what is left of the
carried days (carried − days used after the year end up to the expiry date, never more than the
balance then), zero when all were used.

Entries posted after the year was closed but dated in it (a late pay run) don't change its
carry-over: the year is closed, a correction is an adjustment.
"""

from __future__ import annotations

import datetime as dt
import logging
from collections import Counter
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .accrual import applies_to, grant_year
from .ledger import ZERO, balance, post, to_hours
from .models import (
    NO_BALANCE_TYPES,
    AccrualMethod,
    EntryKind,
    LeaveEntry,
    LeavePolicy,
    LeaveYearEnd,
)

logger = logging.getLogger(__name__)
DISPATCH_JOB = "numo9.leave.year_end"
CARRY_OVER_JOB = "numo9.leave.carry_over"
EXPIRY_JOB = "numo9.leave.expire_carried"


def expiry_date(year: int, months: int) -> dt.date:
    """The last day of month ``months`` of the year after ``year``."""
    month = months % 12 or 12
    year_after = year + 1 + (months - 1) // 12
    first_of_next = dt.date(year_after + (month == 12), month % 12 + 1, 1)
    return first_of_next - dt.timedelta(days=1)


def _carry(policy: LeavePolicy, worker: Any, year: int) -> str:
    """Post the year's carry-over entry of one worker and policy; returns what happened."""
    year_end = dt.date(year, 12, 31)
    held = balance(worker, policy, as_of=year_end)
    cap = policy.carry_over_cap_days
    forfeited = held.days - cap if cap is not None and held.days > cap else ZERO
    carried = held.days - forfeited
    months = policy.carry_over_expiry_months
    expires = expiry_date(year, months) if months and carried > 0 else None
    posted = post(
        worker,
        policy,
        EntryKind.CARRY_OVER,
        effective_date=year_end,
        days=-forfeited,
        hours=-to_hours(forfeited, policy),
        expires_on=expires,
        source_key=f"carry_over:{year}",
        detail={
            "year": year,
            "balance": str(held.days),
            "cap": None if cap is None else str(cap),
            "carried": str(carried),
            "forfeited": str(forfeited),
        },
    )
    if not posted.created:
        return "existing"
    return "capped" if forfeited else "carried"


def close_year(organisation: Organisation, year: int) -> dict[str, Any]:
    """Close the organisation's leave ``year`` (module docstring); once."""
    from numo9.people.models import Worker, WorkerStatus

    counts: Counter[str] = Counter()
    with org_context(organisation), transaction.atomic():
        if LeaveYearEnd.objects.filter(year=year).exists():
            return {"status": "already_closed", "year": year}
        policies = list(
            LeavePolicy.objects.filter(deleted_at__isnull=True)
            .exclude(leave_type__in=NO_BALANCE_TYPES)
            .order_by("pk")
        )
        for policy in policies:
            worker_ids = (
                LeaveEntry.objects.filter(policy=policy, effective_date__lte=dt.date(year, 12, 31))
                .values_list("worker_id", flat=True)
                .distinct()
            )
            for worker in Worker.objects.filter(pk__in=list(worker_ids)).order_by("pk"):
                counts[_carry(policy, worker, year)] += 1
        new_year = dt.date(year + 1, 1, 1)
        employed = Worker.objects.filter(
            deleted_at__isnull=True, status__in=[WorkerStatus.ACTIVE, WorkerStatus.ON_LEAVE]
        ).order_by("pk")
        for policy in policies:
            if policy.accrual_method != AccrualMethod.ANNUAL_GRANT or not policy.active:
                continue
            for worker in employed:
                if applies_to(policy, worker, new_year) and grant_year(policy, worker, year + 1):
                    counts["granted"] += 1
        result = {"status": "closed", "year": year, **{k: counts[k] for k in sorted(counts)}}
        LeaveYearEnd.objects.create(organisation=organisation, year=year, result=result)
    logger.info("leave year %s closed for %s: %s", year, organisation.public_id, result)
    return result


def _due_carry_overs(today: dt.date) -> Any:
    """Carry-over entries past their expiry date that have no expiry entry yet."""
    lapsed = LeaveEntry.objects.filter(
        worker=OuterRef("worker"),
        policy=OuterRef("policy"),
        kind=EntryKind.EXPIRY,
        effective_date=OuterRef("expires_on"),
    )
    return LeaveEntry.objects.filter(
        kind=EntryKind.CARRY_OVER, expires_on__isnull=False, expires_on__lt=today
    ).exclude(Exists(lapsed))


def _used_after(entry: LeaveEntry, expires: dt.date) -> Decimal:
    """Days taken out of the balance after the year end up to the expiry date."""
    used = LeaveEntry.objects.filter(
        worker_id=entry.worker_id,
        policy_id=entry.policy_id,
        effective_date__gt=entry.effective_date,
        effective_date__lte=expires,
        days__lt=0,
    ).exclude(kind__in=[EntryKind.CARRY_OVER, EntryKind.EXPIRY])
    total = sum((row.days for row in used), ZERO)
    return -total


def expire_due(organisation: Organisation, today: dt.date) -> dict[str, int]:
    """Lapse the carried days whose expiry date is before ``today`` (module docstring)."""
    counts: Counter[str] = Counter(expired=0, used=0, existing=0)
    with org_context(organisation), transaction.atomic():
        for entry in _due_carry_overs(today).select_related("policy", "worker").order_by("pk"):
            year = entry.effective_date.year
            expires: dt.date = entry.expires_on or entry.effective_date  # filtered: never empty
            carried = Decimal(entry.detail.get("carried", "0"))
            left = carried - _used_after(entry, expires)
            held = balance(entry.worker, entry.policy, as_of=expires).days
            lapse = max(ZERO, min(left, held))
            posted = post(
                entry.worker,
                entry.policy,
                EntryKind.EXPIRY,
                effective_date=expires,
                days=-lapse,
                hours=-to_hours(lapse, entry.policy),
                source_key=f"expiry:{year}",
                detail={"year": year, "carried": str(carried), "lapsed": str(lapse)},
            )
            if not posted.created:
                counts["existing"] += 1
            else:
                counts["expired" if lapse else "used"] += 1
    return dict(counts)


def dispatch(now: dt.datetime | None = None) -> dict[str, int]:
    """Start the due year-end and expiry jobs of every organisation with leave policies."""
    from numo9.jobs.runtime import start_job
    from numo9.orgsettings.locks import local_date

    from .tasks import carry_over_job, expire_carried_job

    now = now or timezone.now()
    counts: Counter[str] = Counter(started=0, duplicate=0, closed=0, expiries=0)
    organisations = Organisation.objects.filter(
        pk__in=LeavePolicy._base_manager.filter(deleted_at__isnull=True).values("organisation_id")
    ).order_by("pk")
    for organisation in organisations:
        today = local_date(organisation, now)
        year = today.year - 1
        with org_context(organisation):
            closed = LeaveYearEnd.objects.filter(year=year).exists()
            expiring = _due_carry_overs(today).exists()
        if closed:
            counts["closed"] += 1
        else:
            run = start_job(carry_over_job, organisation=organisation, key=str(year), year=year)
            counts["started" if getattr(run, "started_now", False) else "duplicate"] += 1
        if expiring:
            start_job(
                expire_carried_job,
                organisation=organisation,
                key=today.isoformat(),
                today=today.isoformat(),
            )
            counts["expiries"] += 1
    return dict(counts)


__all__ = [
    "CARRY_OVER_JOB",
    "DISPATCH_JOB",
    "EXPIRY_JOB",
    "close_year",
    "dispatch",
    "expire_due",
    "expiry_date",
]
