"""A loan's amortisation schedule: the bridge between the FN-01 ``Loan`` and the FN-02 engine,
and the recalculation service (FN-02-T10, ADR-0010 §4–§5).

- ``terms_for(loan)`` — the engine's ``LoanTerms`` of a loan: its own terms, or for an existing
  loan onboarded mid-life (FN-01-T08) the balance at the conversion date, the next payment date
  and the payments left;
- ``events_for(loan)`` — the recalculation events recorded on the loan (``LoanScheduleEvent``) as
  engine events, each with the payment it applies from;
- ``ensure_schedule(loan)`` — the active schedule version, created as version 1 ("Initial
  schedule") the first time it is asked for (an active loan with periodic payments);
- ``version_diff(older, newer)`` — changed lines and totals delta between two versions;
- ``what_if(loan, extra)`` — the schedule with ``extra`` paid with every remaining payment,
  against the current one (interest saved, new payoff date); nothing is saved (FN-02-T13);
- ``preview(loan, event)`` / ``commit(loan, event, reason, user)`` — recalculation: the lines of
  the active version **dated before the event and every posted line** (with the lines between,
  so the kept part is the first ``k`` payments) are kept; the engine regenerates the later lines
  with every recorded event plus the new one. ``commit`` stores the event, a new version with its
  reason (audited), copies the kept rows **unchanged** — amounts, dates, status and posted journal
  — and adds the regenerated rows. A rate change also joins the loan's timeline as a
  ``LoanRateChange``.

A revolving line of credit has no periodic schedule (its interest is worked out per statement
from draws and repayments, ``schedule.loc_schedule``); ``NotPeriodic`` says so.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import (
    Loan,
    LoanRateChange,
    LoanScheduleEvent,
    LoanScheduleLine,
    LoanScheduleVersion,
    ScheduleEventKind,
    ScheduleLineStatus,
)
from .schedule import (
    Continuation,
    Event,
    ExtraPayment,
    LineStatus,
    LoanTerms,
    PaymentHoliday,
    PaymentType,
    RateChange,
    Restructure,
    Schedule,
    ScheduleDiff,
    ScheduleLine,
    continuation,
    diff,
    project,
    resolve_from,
)
from .schedule.dates import BusinessCalendar
from .versions import create_version

HUNDRED = Decimal(100)
INITIAL_REASON = "Initial schedule"


class NotPeriodic(ValidationError):
    """The loan has no periodic schedule (a revolving line of credit, or terms incomplete)."""


class RecalculationRefused(ValidationError):
    """The event can't be applied (after the end of the schedule, everything posted, …)."""


def is_revolving(loan: Loan) -> bool:
    return bool(loan.is_revolving)


def terms_for(loan: Loan, calendar: BusinessCalendar | None = None) -> LoanTerms:
    """The engine terms of ``loan`` (module docstring); ``NotPeriodic`` when it has none."""
    if is_revolving(loan):
        raise NotPeriodic(
            _(
                "A revolving line of credit has no payment schedule: its interest is worked out "
                "on each statement from the draws and repayments."
            ),
            code="finance.schedule.revolving",
        )
    principal: Decimal | None = loan.principal
    first = loan.first_payment_date
    disbursed = loan.disbursement_date
    payments = loan.number_of_payments
    if loan.is_existing and loan.opening_balance and loan.remaining_payments:
        principal = loan.opening_balance
        first = loan.next_payment_date or first
        disbursed = loan.opening_balance_date
        payments = loan.remaining_payments
    if not principal or first is None or not payments:
        raise NotPeriodic(
            _("Enter the amount, the term and the first payment date to see the schedule."),
            code="finance.schedule.incomplete",
        )
    try:
        return LoanTerms(
            principal=principal,
            nominal_rate=loan.annual_rate_fraction,
            payments=payments,
            first_payment_date=first,
            compounding=loan.compounding,  # type: ignore[arg-type]
            payment_frequency=loan.payment_frequency,  # type: ignore[arg-type]
            payment_type=loan.payment_type,  # type: ignore[arg-type]
            balloon=loan.balloon_amount or Decimal("0.00"),
            disbursement_date=disbursed if disbursed and disbursed <= first else None,
            business_day_roll=loan.roll_to_business_day,
            currency=loan.currency,
            payment_amount=loan.payment_amount,
            daily_basis=bool(loan.daily_balance_basis and disbursed),
            rate_change_basis=loan.rate_change_basis,  # type: ignore[arg-type]
            calendar=calendar,
        )
    except ValueError as error:
        raise NotPeriodic(str(error), code="finance.schedule.invalid_terms") from None


def engine_event(row: LoanScheduleEvent) -> Event:
    """A stored event as the engine's event (with its ``from_n``)."""
    if row.kind == ScheduleEventKind.RATE_CHANGE:
        if row.new_rate is None:
            raise ValueError("A rate change event needs its new rate.")
        return RateChange(row.date, row.new_rate / HUNDRED, from_n=row.from_n)
    if row.kind == ScheduleEventKind.EXTRA_PAYMENT:
        if row.amount is None:
            raise ValueError("An extra payment event needs its amount.")
        return ExtraPayment(
            row.date, row.amount, recurring=row.recurring, until=row.until, from_n=row.from_n
        )
    if row.kind == ScheduleEventKind.PAYMENT_HOLIDAY:
        return PaymentHoliday(row.date, row.payments or 1, from_n=row.from_n)
    return Restructure(
        row.date,
        nominal_rate=None if row.new_rate is None else row.new_rate / HUNDRED,
        remaining_payments=row.payments,
        payment_type=PaymentType(row.payment_type) if row.payment_type else None,
        payment_amount=row.payment_amount,
        from_n=row.from_n,
    )


def events_for(loan: Loan) -> list[Event]:
    with org_context(loan.organisation):
        rows = LoanScheduleEvent.objects.filter(loan=loan, deleted_at__isnull=True).order_by(
            "date", "pk"
        )
        return [engine_event(row) for row in rows]


def active_version(loan: Loan) -> LoanScheduleVersion | None:
    with org_context(loan.organisation):
        found: LoanScheduleVersion | None = LoanScheduleVersion.objects.filter(
            loan=loan, active=True
        ).first()
        return found


def stored_rows(version: LoanScheduleVersion) -> list[LoanScheduleLine]:
    with org_context(version.organisation):
        return list(
            LoanScheduleLine.objects.filter(
                organisation=version.organisation, version=version
            ).order_by("n")
        )


def engine_line(row: LoanScheduleLine) -> ScheduleLine:
    """A stored line as an engine line (extra payments are not stored separately: 0)."""
    return ScheduleLine(
        n=row.n,
        due=row.due,
        date=row.date,
        opening=row.opening,
        payment=row.payment,
        interest=row.interest,
        principal=row.principal,
        closing=row.closing,
        cumulative_interest=row.cumulative_interest,
        status=LineStatus(row.status),
    )


def version_diff(older: LoanScheduleVersion, newer: LoanScheduleVersion) -> ScheduleDiff:
    """What changed from one stored version of a loan to another (FN-02-T12)."""
    if older.loan_id != newer.loan_id:
        raise ValueError("Both versions must belong to the same loan.")
    return diff(
        [engine_line(row) for row in stored_rows(older)],
        [engine_line(row) for row in stored_rows(newer)],
    )


def kept_count(rows: list[LoanScheduleLine], event_date: dt.date) -> int:
    """How many first lines a recalculation keeps: through the last line that is dated before
    ``event_date`` or posted."""
    kept = 0
    for row in rows:
        if row.date < event_date or row.status == ScheduleLineStatus.POSTED:
            kept = row.n
    return kept


def projected(loan: Loan) -> Schedule:
    """The schedule of ``loan`` with its recorded events, nothing kept (a draft's preview, the
    first version)."""
    return project(terms_for(loan), events_for(loan))


def ensure_schedule(loan: Loan, user: Any | None = None) -> LoanScheduleVersion:
    """The loan's active version; version 1 ("Initial schedule") is created when there is none."""
    existing = active_version(loan)
    if existing is not None:
        return existing
    schedule = projected(loan)
    with org_context(loan.organisation), transaction.atomic():
        Loan._base_manager.select_for_update().filter(pk=loan.pk).first()
        existing = active_version(loan)
        if existing is not None:
            return existing
        return create_version(loan, schedule, INITIAL_REASON, user)


@dataclass(frozen=True)
class Recalculation:
    """What a recalculation does: the event (with ``from_n``), how many lines it keeps, the
    lines before and the new schedule."""

    event: Event
    kept: int
    before: tuple[ScheduleLine, ...]
    after: Schedule
    version: LoanScheduleVersion | None = None  # the new version once committed

    @property
    def diff(self) -> ScheduleDiff:
        """Before → after: changed lines and totals delta (FN-02-T12)."""
        return diff(self.before, self.after.lines)


def _with_from(event: Event, from_n: int) -> Event:
    from dataclasses import replace

    return replace(event, from_n=from_n)


def preview(loan: Loan, event: Event) -> Recalculation:
    """The new schedule ``event`` would make; nothing is saved."""
    version = ensure_schedule(loan) if not loan.is_draft else None
    terms = terms_for(loan)
    rows = stored_rows(version) if version is not None else []
    before = tuple(engine_line(row) for row in rows) or projected(loan).lines
    kept = kept_count(rows, event.date) if rows else 0
    history = events_for(loan)
    try:
        resolved = _with_from(
            event, event.from_n or resolve_from(terms, event, kept, _horizon(terms, history))
        )
        after = project(terms, [*history, resolved], kept=before[:kept])
    except ValueError as error:
        raise RecalculationRefused(str(error), code="finance.schedule.refused") from None
    return Recalculation(event=resolved, kept=kept, before=before, after=after)


def _horizon(terms: LoanTerms, history: list[Event]) -> int:
    """The number of payments after the recorded restructures."""
    payments = terms.payments
    for event in sorted(history, key=lambda e: e.date):
        if isinstance(event, Restructure) and event.remaining_payments and event.from_n:
            payments = event.from_n - 1 + event.remaining_payments
    return payments


def _row(loan: Loan, event: Event, reason: str, user: Any) -> LoanScheduleEvent:
    row = LoanScheduleEvent(
        organisation=loan.organisation,
        loan=loan,
        kind=event.kind.value,
        date=event.date,
        from_n=event.from_n or 1,
        reason=reason,
        created_by=user,
    )
    if isinstance(event, RateChange):
        row.new_rate = event.nominal_rate * HUNDRED
    elif isinstance(event, ExtraPayment):
        row.amount, row.recurring, row.until = event.amount, event.recurring, event.until
    elif isinstance(event, PaymentHoliday):
        row.payments = event.payments
    else:
        row.new_rate = None if event.nominal_rate is None else event.nominal_rate * HUNDRED
        row.payments = event.remaining_payments
        row.payment_type = event.payment_type.value if event.payment_type else ""
        row.payment_amount = event.payment_amount
    return row


def commit(loan: Loan, event: Event, reason: str, user: Any | None = None) -> Recalculation:
    """Apply ``event``: a new active version keeping the first lines unchanged (module
    docstring). Refused on a draft (its terms are edited directly)."""
    if loan.is_draft:
        raise RecalculationRefused(
            _(
                "A draft loan's terms are edited directly; recalculation events are for active "
                "loans."
            ),
            code="finance.schedule.draft",
        )
    reason = reason.strip()
    if not reason:
        raise RecalculationRefused(
            _("Say why the schedule changes (the lender's notice, an extra payment…)."),
            code="finance.schedule.reason_required",
        )
    with org_context(loan.organisation), transaction.atomic():
        Loan._base_manager.select_for_update().filter(pk=loan.pk).first()
        result = preview(loan, event)
        previous = active_version(loan)
        kept_rows = stored_rows(previous)[: result.kept] if previous is not None else []
        version = create_version(loan, result.after, reason, user, kept=kept_rows)
        row = _row(loan, result.event, reason, user)
        row.version = version
        if isinstance(result.event, RateChange):
            change = LoanRateChange.objects.filter(
                loan=loan, effective_date=result.event.date, deleted_at__isnull=True
            ).first()
            if change is None:
                change = LoanRateChange(
                    organisation=loan.organisation,
                    loan=loan,
                    effective_date=result.event.date,
                    new_rate=result.event.nominal_rate * HUNDRED,
                    reason=reason,
                    created_by=user,
                )
                change.save()
            row.rate_change = change
        row.save()
    return Recalculation(
        event=result.event,
        kept=result.kept,
        before=result.before,
        after=result.after,
        version=version,
    )


@dataclass(frozen=True)
class WhatIf:
    """A what-if projection (FN-02-T13): the current schedule against the same schedule with
    ``extra`` paid with every payment from ``start.n`` on. Nothing is saved."""

    extra: Decimal
    kept: int
    baseline: tuple[ScheduleLine, ...]
    projection: Schedule
    start: Continuation

    @property
    def diff(self) -> ScheduleDiff:
        return diff(self.baseline, self.projection.lines)

    @property
    def interest_saved(self) -> Decimal:
        return self.diff.interest_saved

    @property
    def payments_saved(self) -> int:
        return -self.diff.delta.count


def what_if(loan: Loan, extra: Decimal, as_of: dt.date | None = None) -> WhatIf:
    """What paying ``extra`` more with every payment after ``as_of`` (default: today) would do:
    interest saved and the new payoff date (EXTRA X7); nothing is saved. The payments already
    made (dated on or before ``as_of``) and every posted line are kept."""
    from django.utils import timezone

    if extra < 0:
        raise RecalculationRefused(
            _("Enter an extra amount of zero or more."), code="finance.schedule.extra_negative"
        )
    as_of = as_of or timezone.localdate()
    terms = terms_for(loan)
    version = active_version(loan)
    baseline = (
        tuple(engine_line(row) for row in stored_rows(version))
        if version is not None
        else projected(loan).lines
    )
    kept = 0
    for line in baseline:
        if line.date <= as_of or line.status is LineStatus.POSTED:
            kept = line.n
    if kept >= len(baseline):
        raise RecalculationRefused(
            _("Every payment of this loan is made; there is nothing left to pay early."),
            code="finance.schedule.nothing_left",
        )
    history = events_for(loan)
    start = continuation(terms, history, kept=baseline[:kept])
    if start is None:  # pragma: no cover - kept < len(baseline) means a balance is left
        raise RecalculationRefused(_("The loan is paid off."), code="finance.schedule.paid_off")
    events = list(history)
    if extra > 0:
        events.append(ExtraPayment(start.dates[0].due, extra, recurring=True, from_n=start.n))
    try:
        projection = project(terms, events, kept=baseline[:kept])
    except ValueError as error:
        raise RecalculationRefused(str(error), code="finance.schedule.refused") from None
    return WhatIf(extra=extra, kept=kept, baseline=baseline, projection=projection, start=start)


__all__ = [
    "WhatIf",
    "what_if",
    "INITIAL_REASON",
    "NotPeriodic",
    "Recalculation",
    "RecalculationRefused",
    "active_version",
    "commit",
    "engine_event",
    "engine_line",
    "ensure_schedule",
    "events_for",
    "kept_count",
    "preview",
    "projected",
    "stored_rows",
    "terms_for",
    "version_diff",
]
