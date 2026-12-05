"""Leave requests: the lifecycle and the balance check (M-03-T07).

    draft ──submit──▶ submitted ──approve──▶ approved
      │                  │  └────reject───▶ rejected
      └──cancel──▶ cancelled ◀──cancel── (submitted, approved)

- ``create(worker, policy, start, end, …)`` — a draft; its working days and hours are worked out
  (``working_days.count``; ``hours`` for part of one day);
- ``preview(worker, policy, start, end, …)`` → ``Preview``: available now (the balance less the
  worker's other submitted requests of the policy), this request, after — and the verdict the
  request modal shows: ``ok``, ``check`` (over the balance, allowed by the policy's negative
  balance down to its limit — amber) or ``fix`` (refused — red). Leave without a balance
  (unpaid, statutory) is always ``ok``;
- ``submit`` — refuses a request of no working day (``leave.request.no_days``), one overlapping
  the worker's own submitted / approved leave (``leave.request.overlap``) and a ``fix`` verdict
  (``leave.request.balance`` / ``leave.request.negative_limit``);
- ``approve`` — re-checks the balance and posts the "taken" entries: one per calendar year the
  leave falls in (``request:<id>:taken:<year>``, linked to the request), **exactly once** — the
  request row is locked, the state checked, and the source keys are unique; leave without a
  balance posts nothing;
- ``reject`` — with a reason (``leave.request.reason``);
- ``cancel`` — a draft or submitted request; an approved one too, with reversing adjustments
  (``request:<id>:cancel:<year>``) giving the days back.

Anything else is refused with ``leave.request.transition``. Routing on submit (manager → HR),
who may decide (no self-approval) and the notifications: ``numo9.leave.routing`` (M-03-T09).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from . import routing, working_days
from .ledger import DAY_PLACES, HOUR_PLACES, ZERO, balance, post, to_hours
from .models import (
    NO_BALANCE_TYPES,
    EntryKind,
    LeaveError,
    LeavePolicy,
    LeaveRequest,
    RequestStatus,
)

S = RequestStatus
TRANSITIONS: dict[str, frozenset[str]] = {
    S.DRAFT: frozenset({S.SUBMITTED, S.CANCELLED}),
    S.SUBMITTED: frozenset({S.APPROVED, S.REJECTED, S.CANCELLED}),
    S.APPROVED: frozenset({S.CANCELLED}),
    S.REJECTED: frozenset(),
    S.CANCELLED: frozenset(),
}
OK, CHECK, FIX = "ok", "check", "fix"


def allowed(request: LeaveRequest) -> list[str]:
    return sorted(TRANSITIONS.get(request.status, frozenset()))


def _require(request: LeaveRequest, target: str) -> None:
    if target not in TRANSITIONS.get(request.status, frozenset()):
        raise LeaveError.on(
            "status",
            _("A leave request can't go from %(current)s to %(target)s.")
            % {"current": S(request.status).label, "target": S(target).label},
            "leave.request.transition",
        )


# ---- working time ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Time:
    days: Decimal
    hours: Decimal
    by_year: dict[int, tuple[Decimal, Decimal]]  # year → (days, hours)


def working_time(
    worker: Any,
    policy: LeavePolicy,
    start: dt.date,
    end: dt.date,
    *,
    starts_afternoon: bool = False,
    ends_morning: bool = False,
    hours: Decimal | None = None,
) -> Time:
    """Days and hours a request takes, per year: weekdays that are not statutory holidays of
    the worker's province (the federal calendar for a policy under the Canada Labour Code) —
    ``working_days.count`` (M-03-T08)."""
    counted = working_days.count(
        worker,
        start,
        end,
        starts_afternoon=starts_afternoon,
        ends_morning=ends_morning,
        jurisdiction=policy.jurisdiction,
    )
    if hours is not None:
        if not counted.days:
            return Time(ZERO, ZERO, {})
        hours = Decimal(hours).quantize(HOUR_PLACES, ROUND_HALF_UP)
        days = (hours / policy.hours_per_day).quantize(DAY_PLACES, ROUND_HALF_UP)
        return Time(days, hours, {start.year: (days, hours)})
    by_year = {year: (days, to_hours(days, policy)) for year, days in counted.by_year.items()}
    return Time(
        counted.days,
        sum((h for _d, h in by_year.values()), ZERO),
        by_year,
    )


def _fill(request: LeaveRequest) -> Time:
    time = working_time(
        request.worker,
        request.policy,
        request.start_date,
        request.end_date,
        starts_afternoon=request.starts_afternoon,
        ends_morning=request.ends_morning,
        hours=request.hours,
    )
    request.days, request.hours_total = time.days, time.hours
    return time


# ---- balance preview ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Preview:
    available: Decimal | None  # days; None for leave without a balance
    requested: Decimal
    after: Decimal | None
    verdict: str  # ok / check / fix
    code: str = ""  # the refusal code of a "fix" verdict


def pending_days(worker: Any, policy: LeavePolicy, exclude: LeaveRequest | None = None) -> Decimal:
    rows = LeaveRequest.objects.filter(
        worker=worker, policy=policy, status=S.SUBMITTED, deleted_at__isnull=True
    )
    if exclude is not None and exclude.pk:
        rows = rows.exclude(pk=exclude.pk)
    total: Decimal | None = rows.aggregate(total=Sum("days"))["total"]
    return total or ZERO


def verdict(
    policy: LeavePolicy, available: Decimal | None, requested: Decimal
) -> tuple[Decimal | None, str, str]:
    if available is None:
        return None, OK, ""
    after = available - requested
    if after >= 0 or requested <= 0:
        return after, OK, ""
    if not policy.allow_negative:
        return after, FIX, "leave.request.balance"
    if policy.negative_limit_days is not None and after < -policy.negative_limit_days:
        return after, FIX, "leave.request.negative_limit"
    return after, CHECK, ""


def preview(
    worker: Any,
    policy: LeavePolicy,
    start: dt.date,
    end: dt.date,
    *,
    starts_afternoon: bool = False,
    ends_morning: bool = False,
    hours: Decimal | None = None,
    exclude: LeaveRequest | None = None,
) -> Preview:
    time = working_time(
        worker,
        policy,
        start,
        end,
        starts_afternoon=starts_afternoon,
        ends_morning=ends_morning,
        hours=hours,
    )
    available: Decimal | None = None
    if policy.leave_type not in NO_BALANCE_TYPES:
        available = balance(worker, policy).days - pending_days(worker, policy, exclude)
    after, word, code = verdict(policy, available, time.days)
    return Preview(available, time.days, after, word, code)


def _check_balance(request: LeaveRequest) -> None:
    seen = preview(
        request.worker,
        request.policy,
        request.start_date,
        request.end_date,
        starts_afternoon=request.starts_afternoon,
        ends_morning=request.ends_morning,
        hours=request.hours,
        exclude=request,
    )
    if seen.verdict != FIX:
        return
    params = {
        "requested": f"{seen.requested.normalize():f}",
        "available": f"{(seen.available or ZERO).normalize():f}",
        "limit": f"{(request.policy.negative_limit_days or ZERO).normalize():f}",
    }
    if seen.code == "leave.request.negative_limit":
        message = (
            _(
                "This request takes %(requested)s days and %(available)s are available: the "
                "policy allows going at most %(limit)s days below zero. Shorten the request."
            )
            % params
        )
    else:
        message = (
            _(
                "This request takes %(requested)s days and only %(available)s are available. "
                "Shorten the request or choose another type of leave."
            )
            % params
        )
    raise LeaveError.on("end_date", message, seen.code)


# ---- lifecycle ---------------------------------------------------------------------------------


def _user(user: Any) -> Any:
    return user if getattr(user, "pk", None) else None


@transaction.atomic
def create(
    worker: Any,
    policy: LeavePolicy,
    start: dt.date,
    end: dt.date,
    *,
    starts_afternoon: bool = False,
    ends_morning: bool = False,
    hours: Decimal | None = None,
    note: str = "",
    user: Any = None,
) -> LeaveRequest:
    """A draft request with its working days worked out."""
    if worker.organisation_id != policy.organisation_id:
        raise LeaveError.on(
            "policy", _("The policy belongs to another organisation."), "leave.entry.organisation"
        )
    request = LeaveRequest(
        organisation_id=worker.organisation_id,
        worker=worker,
        policy=policy,
        start_date=start,
        end_date=end,
        starts_afternoon=starts_afternoon,
        ends_morning=ends_morning,
        hours=hours,
        note=(note or "").strip()[:500],
        created_by=_user(user),
    )
    request.clean()
    _fill(request)
    request.save()
    return request


def _locked(request: LeaveRequest) -> LeaveRequest:
    fresh: LeaveRequest = (
        LeaveRequest.objects.select_for_update()
        .select_related("policy", "worker")
        .get(pk=request.pk)
    )
    return fresh


def _overlaps(request: LeaveRequest) -> bool:
    return bool(
        LeaveRequest.objects.filter(
            worker=request.worker,
            status__in=[S.SUBMITTED, S.APPROVED],
            deleted_at__isnull=True,
            start_date__lte=request.end_date,
            end_date__gte=request.start_date,
        )
        .exclude(pk=request.pk)
        .exists()
    )


@transaction.atomic
def submit(request: LeaveRequest, user: Any = None) -> LeaveRequest:
    request = _locked(request)
    _require(request, S.SUBMITTED)
    _fill(request)
    if request.days <= 0:
        raise LeaveError.on(
            "start_date",
            _("These dates have no working day: choose days the employee works."),
            "leave.request.no_days",
        )
    if _overlaps(request):
        raise LeaveError.on(
            "start_date",
            _("This leave overlaps another request of the same employee."),
            "leave.request.overlap",
        )
    _check_balance(request)
    request.status = S.SUBMITTED
    request.submitted_at = timezone.now()
    request.submitted_by = _user(user)
    routing.apply_route(request)  # manager or HR; they are notified (M-03-T09)
    request.save()
    return request


def post_taken(request: LeaveRequest, user: Any = None) -> int:
    """The "taken" entries of an approved request, one per year — once (source keys)."""
    if request.policy.leave_type in NO_BALANCE_TYPES:
        return 0
    time = _fill(request)
    created = 0
    for year, (days, hours) in sorted(time.by_year.items()):
        if not days:
            continue
        first_day = max(request.start_date, dt.date(year, 1, 1))
        posted = post(
            request.worker,
            request.policy,
            EntryKind.TAKEN,
            effective_date=first_day,
            days=-days,
            hours=-hours,
            source_key=f"request:{request.public_id}:taken:{year}",
            detail={
                "start": request.start_date.isoformat(),
                "end": request.end_date.isoformat(),
            },
            user=user,
            request=request,
        )
        created += int(posted.created)
    return created


@transaction.atomic
def approve(request: LeaveRequest, user: Any = None) -> LeaveRequest:
    request = _locked(request)
    _require(request, S.APPROVED)
    routing.assert_can_decide(request, user)  # no self-approval (M-03-T09)
    _check_balance(request)
    request.status = S.APPROVED
    request.decided_at = timezone.now()
    request.decided_by = _user(user)
    request.save()
    post_taken(request, user)
    routing.decided(request, user)
    return request


@transaction.atomic
def reject(request: LeaveRequest, user: Any = None, reason: str = "") -> LeaveRequest:
    request = _locked(request)
    _require(request, S.REJECTED)
    routing.assert_can_decide(request, user)
    reason = (reason or "").strip()
    if not reason:
        raise LeaveError.on(
            "decision_reason",
            _("Say why the request is rejected: the employee reads it."),
            "leave.request.reason",
        )
    request.status = S.REJECTED
    request.decided_at = timezone.now()
    request.decided_by = _user(user)
    request.decision_reason = reason[:500]
    request.save()
    routing.decided(request, user)
    return request


@transaction.atomic
def cancel(request: LeaveRequest, user: Any = None, reason: str = "") -> LeaveRequest:
    request = _locked(request)
    _require(request, S.CANCELLED)
    was_approved = request.status == S.APPROVED
    request.status = S.CANCELLED
    request.decision_reason = (reason or "").strip()[:500] or request.decision_reason
    request.save()
    if was_approved:
        for entry in request.entries.filter(kind=EntryKind.TAKEN).order_by("pk"):
            post(
                request.worker,
                request.policy,
                EntryKind.ADJUSTMENT,
                effective_date=entry.effective_date,
                days=-entry.days,
                hours=-entry.hours,
                reason=f"Leave request {request.start_date.isoformat()} – "
                f"{request.end_date.isoformat()} cancelled",
                source_key=f"request:{request.public_id}:cancel:{entry.effective_date.year}",
                user=user,
                request=request,
            )
    return request


__all__ = [
    "CHECK",
    "FIX",
    "OK",
    "Preview",
    "Time",
    "allowed",
    "approve",
    "cancel",
    "create",
    "pending_days",
    "post_taken",
    "preview",
    "reject",
    "submit",
    "verdict",
    "working_time",
]
