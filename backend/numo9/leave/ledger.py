"""The leave balance ledger (M-03-T04): post entries, read balances.

A worker's balance for a policy is **the sum of their ``LeaveEntry`` rows** (append-only) — days,
hours and, when entries carry one, a dollar amount. Nothing stores a balance, so it can't drift
from its history.

- ``post(worker, policy, kind, effective_date=…, days=… | hours=…, …)`` — adds one entry. Give
  days or hours (the other is converted with ``policy.hours_per_day``), or both. With a
  ``source_key`` the post is **idempotent**: a second post with the same key returns the first
  entry (``Posted.created`` False) — the database's unique constraint settles a race;
- ``adjust(worker, policy, days=… | hours=…, effective_date=…, reason=…, user=…)`` — a manual
  correction, either sign, with a required reason (the entry's audit event keeps who and why);
- ``balance(worker, policy, as_of=None)`` → ``LeaveBalance`` (days, hours, amount, entry count) up
  to and including ``as_of``;
- ``statement(worker, policy, year=None)`` — the entries in date order with the running balance
  (the Leave tab's ledger, M-03-T14), starting from the balance brought forward.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.utils.translation import gettext_lazy as _

from .models import NO_BALANCE_TYPES, REMOVING_KINDS, EntryKind, LeaveEntry, LeaveError, LeavePolicy

ZERO = Decimal("0")
DAY_PLACES = Decimal("0.0001")
HOUR_PLACES = Decimal("0.01")
CENT = Decimal("0.01")


def to_hours(days: Decimal, policy: LeavePolicy) -> Decimal:
    return (Decimal(days) * policy.hours_per_day).quantize(HOUR_PLACES, ROUND_HALF_UP)


def to_days(hours: Decimal, policy: LeavePolicy) -> Decimal:
    return (Decimal(hours) / policy.hours_per_day).quantize(DAY_PLACES, ROUND_HALF_UP)


@dataclass(frozen=True)
class LeaveBalance:
    """A balance: the sums of the entries (``amount`` only counts entries that carry one)."""

    days: Decimal = ZERO
    hours: Decimal = ZERO
    amount: Decimal = ZERO
    entries: int = 0


@dataclass(frozen=True)
class Posted:
    entry: LeaveEntry
    created: bool


@dataclass(frozen=True)
class StatementLine:
    entry: LeaveEntry
    days: Decimal  # running balance after this entry
    hours: Decimal


def _entries(worker: Any, policy: LeavePolicy) -> Any:
    return LeaveEntry.objects.filter(worker=worker, policy=policy)


def balance(worker: Any, policy: LeavePolicy, as_of: dt.date | None = None) -> LeaveBalance:
    rows = _entries(worker, policy)
    if as_of is not None:
        rows = rows.filter(effective_date__lte=as_of)
    sums = rows.aggregate(
        days=Sum("days"), hours=Sum("hours"), amount=Sum("amount"), entries=Count("id")
    )
    return LeaveBalance(
        days=sums["days"] or ZERO,
        hours=sums["hours"] or ZERO,
        amount=sums["amount"] or ZERO,
        entries=sums["entries"] or 0,
    )


def _check(worker: Any, policy: LeavePolicy, kind: str, days: Decimal, reason: str) -> None:
    if worker.organisation_id != policy.organisation_id:
        raise LeaveError.on(
            "policy",
            _("The policy belongs to another organisation."),
            "leave.entry.organisation",
        )
    if policy.leave_type in NO_BALANCE_TYPES:
        raise LeaveError.on(
            "policy",
            _("Unpaid leave and statutory holidays don't have a balance."),
            "leave.entry.no_balance",
        )
    if kind not in EntryKind.values:
        raise LeaveError.on("kind", _("Unknown leave entry."), "leave.entry.kind")
    if kind == EntryKind.ACCRUAL and days < 0:
        raise LeaveError.on("days", _("An accrual can't be negative."), "leave.entry.sign")
    if kind in REMOVING_KINDS and days > 0:
        raise LeaveError.on(
            "days", _("This entry can only take days off the balance."), "leave.entry.sign"
        )
    if kind == EntryKind.ADJUSTMENT and not reason.strip():
        raise LeaveError.on("reason", _("Say why the balance is adjusted."), "leave.entry.reason")


def post(
    worker: Any,
    policy: LeavePolicy,
    kind: str,
    *,
    effective_date: dt.date,
    days: Decimal | None = None,
    hours: Decimal | None = None,
    amount: Decimal | None = None,
    rate: Decimal | None = None,
    reason: str = "",
    source_key: str = "",
    detail: dict[str, Any] | None = None,
    expires_on: dt.date | None = None,
    user: Any = None,
    **extra: Any,
) -> Posted:
    """Add one entry (module docstring). ``extra`` sets further fields (e.g. ``request``)."""
    if days is None and hours is None:
        raise LeaveError.on("days", _("Give the days or hours of the entry."), "leave.entry.zero")
    if days is None:
        days = to_days(hours or ZERO, policy)
    else:
        days = Decimal(days).quantize(DAY_PLACES, ROUND_HALF_UP)
    if hours is None:
        hours = to_hours(days, policy)
    else:
        hours = Decimal(hours).quantize(HOUR_PLACES, ROUND_HALF_UP)
    if amount is not None:
        amount = Decimal(amount).quantize(CENT, ROUND_HALF_UP)
    reason = (reason or "").strip()
    _check(worker, policy, kind, days, reason)
    if (days > 0 and hours < 0) or (days < 0 and hours > 0):
        raise LeaveError.on(
            "hours", _("Days and hours of an entry go the same way."), "leave.entry.sign"
        )
    if kind == EntryKind.ADJUSTMENT and days == 0 and hours == 0 and not amount:
        raise LeaveError.on("days", _("An adjustment can't be zero."), "leave.entry.zero")
    if source_key:
        existing = _entries(worker, policy).filter(source_key=source_key).first()
        if existing is not None:
            return Posted(existing, False)
    entry = LeaveEntry(
        organisation_id=worker.organisation_id,
        worker=worker,
        policy=policy,
        kind=kind,
        effective_date=effective_date,
        days=days,
        hours=hours,
        amount=amount,
        rate=rate,
        reason=reason[:500],
        source_key=source_key,
        detail=detail or {},
        expires_on=expires_on,
        created_by=user if getattr(user, "pk", None) else None,
        **extra,
    )
    try:
        with transaction.atomic():
            entry.save()
    except IntegrityError:
        # Another process posted the same source key a moment ago: that entry stands.
        existing = (
            _entries(worker, policy).filter(source_key=source_key).first() if source_key else None
        )
        if existing is None:
            raise
        return Posted(existing, False)
    return Posted(entry, True)


def adjust(
    worker: Any,
    policy: LeavePolicy,
    *,
    effective_date: dt.date,
    reason: str,
    days: Decimal | None = None,
    hours: Decimal | None = None,
    user: Any = None,
) -> LeaveEntry:
    """A manual correction (either sign) with its reason; audited through the entry."""
    return post(
        worker,
        policy,
        EntryKind.ADJUSTMENT,
        effective_date=effective_date,
        days=days,
        hours=hours,
        reason=reason,
        user=user,
    ).entry


def statement(worker: Any, policy: LeavePolicy, year: int | None = None) -> list[StatementLine]:
    """Entries in date order with the running balance; for a ``year``, the year's entries
    starting from the balance brought forward from earlier years."""
    rows = _entries(worker, policy)
    days = hours = ZERO
    if year is not None:
        brought = balance(worker, policy, as_of=dt.date(year - 1, 12, 31))
        days, hours = brought.days, brought.hours
        rows = rows.filter(Q(effective_date__year=year))
    lines = []
    for entry in rows.order_by("effective_date", "id"):
        days += entry.days
        hours += entry.hours
        lines.append(StatementLine(entry, days, hours))
    return lines


__all__ = [
    "LeaveBalance",
    "Posted",
    "StatementLine",
    "adjust",
    "balance",
    "post",
    "statement",
    "to_days",
    "to_hours",
]
