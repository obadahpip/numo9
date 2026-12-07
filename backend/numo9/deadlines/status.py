"""Deadline status resolver (O-04-T11).

A deadline is **done** when its source says so, else its status is the time status:

- ``filed`` — a GST/HST or QST **return** whose filing period is marked filed (G-03 / G-04
  mark-filed: ``FilingPeriod.status = filed``, or a filed / amended ``TaxReturn`` of the period);
  **slips** of a year with a CRA XML filing of that slip type (N-08 ``SlipFiling``); an
  **engagement** completed or billed (O-02);
- ``paid`` — a **payment** deadline (GST/HST, QST, instalments, payroll remittance, corporate
  instalment or balance due) whose G-09 obligation is paid (``taxpayments.downstream
  .deadline_key`` = the deadline's natural key), a filing period marked paid (G-09 downstream), a
  payroll remittance paid in N-07;
- otherwise **overdue** once ``now`` is past ``due_at`` (23:59:59 of the due date in the
  organisation's time zone), **due soon** within ``DUE_SOON_DAYS`` (14, the G-03a / N-07 / K-05
  rule), else **upcoming**.

``facts(ctx)`` reads the sources once per organisation (a few queries, cached on the context);
``resolve_planned(ctx, item, now, sticky)`` gives a generated row's status (a deadline already
marked done stays done — ``sticky``); ``current(deadline, now)`` is what the API shows: the stored
done status, else the time status against the request's ``now`` (so "overdue" never waits for
the next regeneration). ``mark_paid`` is the G-09 ``PAID_HOOKS`` subscriber.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from .models import DONE_STATUSES, DeadlineStatus, DeadlineType

DUE_SOON_DAYS = 14

RETURN_TYPES = frozenset({DeadlineType.GST_HST_RETURN, DeadlineType.QST_RETURN})
SALES_PAYMENT_TYPES = frozenset({DeadlineType.GST_HST_PAYMENT, DeadlineType.QST_PAYMENT})
SLIP_TYPES = frozenset({DeadlineType.T4, DeadlineType.T4A, DeadlineType.T5})


def time_status(due_at: dt.datetime, now: dt.datetime) -> str:
    if now > due_at:
        return DeadlineStatus.OVERDUE
    if due_at - now <= dt.timedelta(days=DUE_SOON_DAYS):
        return DeadlineStatus.DUE_SOON
    return DeadlineStatus.UPCOMING


def resolve(deadline: Any, now: dt.datetime, done: str = "") -> str:
    return done or time_status(deadline.due_at, now)


def current(deadline: Any, now: dt.datetime) -> str:
    """The status to show now: done stays done, else the time status at ``now``."""
    if deadline.status in DONE_STATUSES:
        return str(deadline.status)
    return time_status(deadline.due_at, now)


@dataclass
class Facts:
    filed_periods: set[str] = field(default_factory=set)
    paid_periods: set[str] = field(default_factory=set)
    paid_keys: set[str] = field(default_factory=set)
    paid_remittances: set[str] = field(default_factory=set)
    filed_slips: set[tuple[str, int]] = field(default_factory=set)
    #: period id → its current return (public id); deadline key → (obligation id, started)
    returns: dict[str, str] = field(default_factory=dict)
    obligations: dict[str, tuple[str, bool]] = field(default_factory=dict)
    part_paid_remittances: set[str] = field(default_factory=set)
    slip_years: dict[int, str] = field(default_factory=dict)


def load_facts() -> Facts:
    """The organisation's done marks (inside its ``org_context``)."""
    from numo9.remittances.models import Remittance, RemittanceStatus
    from numo9.tax.models import FilingPeriod, PeriodStatus, ReturnStatus, TaxReturn
    from numo9.taxpayments.downstream import deadline_key
    from numo9.taxpayments.models import IN_FLIGHT, ObligationStatus, TaxObligation, TaxPayment
    from numo9.yearend.models import SlipFiling, SlipYear

    found = Facts()
    for public_id, status in FilingPeriod.objects.values_list("public_id", "status"):
        if status == PeriodStatus.FILED:
            found.filed_periods.add(str(public_id))
        elif status == PeriodStatus.PAID:
            found.paid_periods.add(str(public_id))
    found.filed_periods |= {
        str(p)
        for p in TaxReturn.objects.filter(
            deleted_at__isnull=True, status__in=(ReturnStatus.FILED, ReturnStatus.AMENDED)
        ).values_list("period__public_id", flat=True)
    }
    in_flight = set(
        TaxPayment.objects.filter(status__in=IN_FLIGHT, deleted_at__isnull=True).values_list(
            "obligation_id", flat=True
        )
    )
    for obligation in TaxObligation.objects.filter(deleted_at__isnull=True).select_related(
        "registration", "organisation"
    ):
        key = deadline_key(obligation)
        if obligation.status == ObligationStatus.PAID:
            found.paid_keys.add(key)
        started = obligation.pk in in_flight or obligation.status in (
            ObligationStatus.PAID,
            ObligationStatus.PARTLY_PAID,
        )
        found.obligations[key] = (str(obligation.public_id), started)
    for period_id, return_id in (
        TaxReturn.objects.filter(deleted_at__isnull=True)
        .order_by("period_id", "version")
        .values_list("period__public_id", "public_id")
    ):
        found.returns[str(period_id)] = str(return_id)  # the latest version wins
    found.part_paid_remittances = {
        str(p)
        for p in Remittance.objects.filter(deleted_at__isnull=True, paid_amount__gt=0)
        .exclude(status=RemittanceStatus.PAID)
        .values_list("public_id", flat=True)
    }
    found.slip_years = {
        int(year): str(status)
        for year, status in SlipYear.objects.values_list("tax_year", "status")
    }
    found.paid_remittances = {
        str(p)
        for p in Remittance.objects.filter(
            deleted_at__isnull=True, status=RemittanceStatus.PAID
        ).values_list("public_id", flat=True)
    }
    found.filed_slips = {
        (str(slip_type), int(year))
        for slip_type, year in SlipFiling.objects.values_list("slip_type", "slip_year__tax_year")
    }
    return found


def facts(ctx: Any) -> Facts:
    cached: Facts | None = ctx.cache.get("facts")
    if cached is None:
        cached = ctx.cache["facts"] = load_facts()
    return cached


def source_done(ctx: Any, item: Any) -> str:
    """``filed`` / ``paid`` when the item's source says so, else ''."""
    known = facts(ctx)
    type_ = item.type
    details = item.details or {}
    if type_ in RETURN_TYPES:
        return DeadlineStatus.FILED if item.source_ref in known.filed_periods else ""
    if item.natural_key in known.paid_keys:
        return DeadlineStatus.PAID
    if type_ in SALES_PAYMENT_TYPES and not details.get("instalment"):
        return DeadlineStatus.PAID if item.source_ref in known.paid_periods else ""
    if type_ == DeadlineType.PAYROLL_REMITTANCE:
        paid = item.source_ref in known.paid_remittances
        return DeadlineStatus.PAID if paid else ""
    if type_ in SLIP_TYPES:
        year = int(details.get("tax_year") or 0)
        return DeadlineStatus.FILED if (str(type_), year) in known.filed_slips else ""
    if type_ == DeadlineType.ENGAGEMENT:
        done = details.get("engagement_status") in ("completed", "billed")
        return DeadlineStatus.FILED if done else ""
    return ""


def started(ctx: Any, item: Any) -> bool | None:
    """Has the work begun (the risk badge, O-04-T12 / T15)? ``None`` when nothing tells."""
    known = facts(ctx)
    type_ = item.type
    details = item.details or {}
    if type_ in RETURN_TYPES:
        return item.source_ref in known.returns
    if type_ == DeadlineType.PAYROLL_REMITTANCE:
        if item.source_ref in known.part_paid_remittances:
            return True
        return bool(known.obligations.get(item.natural_key, ("", False))[1])
    if type_ in SALES_PAYMENT_TYPES or type_ in (
        DeadlineType.CORP_INSTALMENT,
        DeadlineType.CORP_BALANCE_DUE,
    ):
        return bool(known.obligations.get(item.natural_key, ("", False))[1])
    if type_ in SLIP_TYPES or type_ == DeadlineType.RL1:
        status = known.slip_years.get(int(details.get("tax_year") or 0), "")
        return status in ("reviewed", "generated", "amended")
    if type_ == DeadlineType.ENGAGEMENT:
        return details.get("engagement_status") in (
            "in_progress",
            "in_review",
            "completed",
            "billed",
        )
    return None


def enrich(ctx: Any, item: Any) -> None:
    """Add the links' targets and the "work started" fact to a generated row's details."""
    known = facts(ctx)
    details = item.details
    if item.type in RETURN_TYPES or item.type in SALES_PAYMENT_TYPES:
        found = known.returns.get(item.source_ref)
        if found:
            details["return"] = found
    obligation = known.obligations.get(item.natural_key)
    if obligation:
        details["obligation"] = obligation[0]
    details["started"] = started(ctx, item)


def resolve_planned(ctx: Any, item: Any, now: dt.datetime, sticky: str = "") -> str:
    """A generated row's status (module docstring)."""
    return source_done(ctx, item) or sticky or time_status(item.due_at, now)


def mark_paid(obligation: Any, payload: dict[str, Any]) -> int:
    """G-09 paid (``taxpayments.downstream.PAID_HOOKS``): the obligation's payment deadline is
    paid now — found by the natural key G-09 publishes (``payload["deadline"]["natural_key"]``).
    Returns the rows changed (0 when the calendar has no such deadline yet: the regeneration
    that follows resolves it from the obligation)."""
    from django.utils import timezone

    from numo9.tenancy.context import org_context

    from .models import Deadline

    key = ((payload or {}).get("deadline") or {}).get("natural_key")
    if not key:
        return 0
    with org_context(obligation.organisation):
        changed: int = (
            Deadline.objects.filter(natural_key=key, deleted_at__isnull=True)
            .exclude(status=DeadlineStatus.PAID)
            .update(status=DeadlineStatus.PAID, paid_at=timezone.now())
        )
    return changed
