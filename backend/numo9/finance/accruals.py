"""Month-end accrual of loan interest (FN-03-T06, ADR-0010 §6), reversed on the first day of the
next month by the C-03 automatic reversal.

``accrual_for(loan, period_end)`` — the interest earned from the last payment date to the period
end: the schedule line whose period spans ``period_end`` (previous payment date — the disbursement
or "balance as at" date for the first — before it, payment date after it), its interest × days
elapsed ÷ days in its period, rounded half up to the cent (actual days; for a daily-basis loan the
interest is linear in days, so this is its actual/365 interest to the period end). None when no
period spans the date (before the loan starts, after it is paid off, a payment falls on the period
end itself) or the line is already posted.

``post_accrual(loan, period_end)`` posts it through ``post_journal()`` — journal type
``loan_accrual``, journal category Adjusting, dated the period end, ``auto_reverse_on`` = the next
day (C-03-T09: the ``numo9.ledger.auto_reversals`` job posts the reversal) — borrowed: Dr interest
expense · Cr accrued interest; lent: Dr accrued interest receivable · Cr interest income — once
(idempotency key ``loan:<loan>:accrual:<period end>``, row lock on the loan). A period end in a
locked period or a closed one is *held* with the lock's message like a payment (FN-03-T04) and
retried by the job. A schedule recalculated after the accrual posted needs nothing: the accrual is
reversed the next day and the payment posts the new interest.

``post_accruals(organisation, today)`` — the job's step: when the organisation accrues loan
interest (``FinanceSettings.accrue_loan_interest``, on by default) every active loan with a periodic
schedule accrues to the last month end before ``today`` (held accruals retried); off → nothing.
Lines of credit accrue through their statement interest (FN-03-T10), not here.
"""

from __future__ import annotations

import datetime as dt
import logging
from collections import Counter
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import (
    FinanceSettings,
    Loan,
    LoanPosting,
    LoanScheduleLine,
    LoanStatus,
    PostingKind,
    PostingSource,
    PostingStatus,
    ScheduleLineStatus,
)
from .posting import SOURCE_TYPE, PostingResult, money, person_of, reason_of, refuse

logger = logging.getLogger(__name__)
CENT = Decimal("0.01")


def finance_settings(organisation: Any) -> FinanceSettings:
    """The organisation's Finance settings, created with the defaults when missing."""
    with org_context(organisation):
        found = FinanceSettings.objects.filter(deleted_at__isnull=True).first()
        if found is None:
            found = FinanceSettings(organisation=organisation)
            found.save()
        return found


def accrual_key(loan: Loan, period_end: dt.date) -> str:
    return f"loan:{loan.public_id}:accrual:{period_end.isoformat()}"


def month_end_before(day: dt.date) -> dt.date:
    """The last month end before ``day`` (31 Dec 2026 for any day of January 2027)."""
    return day.replace(day=1) - dt.timedelta(days=1)


@dataclass(frozen=True)
class Accrual:
    n: int
    start: dt.date
    end: dt.date
    days: int
    period_days: int
    line_interest: Decimal
    amount: Decimal


def _start(loan: Loan) -> dt.date | None:
    if loan.is_existing and loan.opening_balance_date:
        return loan.opening_balance_date
    return loan.disbursement_date


def accrual_for(loan: Loan, period_end: dt.date) -> Accrual | None:
    """The interest to accrue at ``period_end`` (module docstring)."""
    with org_context(loan.organisation):
        rows = list(
            LoanScheduleLine.objects.filter(
                organisation=loan.organisation, version__loan=loan, version__active=True
            ).order_by("n")
        )
    previous = _start(loan)
    for row in rows:
        if row.date > period_end:
            if (
                previous is None
                or previous >= period_end
                or row.status == ScheduleLineStatus.POSTED
            ):
                return None
            days, period_days = (period_end - previous).days, (row.date - previous).days
            amount = (row.interest * days / period_days).quantize(CENT, rounding=ROUND_HALF_UP)
            if amount <= 0:
                return None
            return Accrual(row.n, previous, period_end, days, period_days, row.interest, amount)
        previous = row.date
    return None


def post_accrual(loan: Loan, period_end: dt.date, *, user: Any = None) -> PostingResult | None:
    """Post the month-end accrual once (module docstring); None when there is nothing to accrue."""
    from numo9.audit import service as audit
    from numo9.ledger.models import JournalCategory, JournalType
    from numo9.ledger.periods import PeriodClosed
    from numo9.ledger.renumber import acting_as
    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec, LineSpec
    from numo9.orgsettings.locks import LockedPeriod

    person = person_of(user)
    organisation = loan.organisation
    key = accrual_key(loan, period_end)
    with org_context(organisation), transaction.atomic(), acting_as(person):
        locked = Loan._base_manager.select_for_update().get(pk=loan.pk)
        found: LoanPosting | None = LoanPosting.objects.filter(idempotency_key=key).first()
        if found is not None and found.status == PostingStatus.POSTED:
            return PostingResult(found, False)
        if locked.status != LoanStatus.ACTIVE:
            return None
        accrual = accrual_for(locked, period_end)
        if accrual is None:
            return None
        if locked.interest_account_id is None or locked.accrued_interest_account_id is None:
            raise refuse(
                _(
                    "%(loan)s has no interest or accrued interest account, so its interest can't "
                    "be accrued. Confirm its accounts first."
                ),
                "finance.posting.accrual_accounts_missing",
                loan=locked.label,
            )
        description = _("Interest accrued on %(loan)s from %(start)s to %(end)s") % {
            "loan": locked.label,
            "start": accrual.start.isoformat(),
            "end": period_end.isoformat(),
        }
        amount = accrual.amount
        expense = LineSpec(
            account=locked.interest_account,
            debit=amount if locked.is_borrowed else Decimal(0),
            credit=Decimal(0) if locked.is_borrowed else amount,
            description=description,
        )
        accrued = LineSpec(
            account=locked.accrued_interest_account,
            debit=Decimal(0) if locked.is_borrowed else amount,
            credit=amount if locked.is_borrowed else Decimal(0),
            contact=locked.contact if locked.contact_id is not None else None,
            description=description,
        )
        reverse_on = period_end + dt.timedelta(days=1)
        posting = found or LoanPosting(
            organisation=organisation,
            loan=locked,
            kind=PostingKind.ACCRUAL,
            idempotency_key=key,
            created_by=person,
        )
        posting.source = PostingSource.SCHEDULER if person is None else PostingSource.MANUAL
        posting.n = accrual.n
        posting.date = period_end
        posting.period_end = period_end
        posting.reverse_on = reverse_on
        posting.payment = posting.interest = amount
        try:
            entry = post_journal(
                JournalSpec(
                    date=period_end,
                    type=JournalType.LOAN_ACCRUAL,
                    journal_type=JournalCategory.ADJUSTING,
                    narration=description,
                    source_type=SOURCE_TYPE,
                    source_id=str(locked.public_id),
                    auto_reverse_on=reverse_on,
                    lines=[expense, accrued] if locked.is_borrowed else [accrued, expense],
                ),
                organisation=organisation,
                user=person,
            )
        except (LockedPeriod, PeriodClosed) as error:
            code, reason = reason_of(error)
            posting.status = PostingStatus.HELD
            posting.hold_code = code[:60]
            posting.hold_message = (
                _("The interest accrual of %(loan)s at %(date)s (%(amount)s) is held: %(reason)s")
                % {
                    "loan": locked.label,
                    "date": period_end.isoformat(),
                    "amount": money(amount),
                    "reason": reason,
                }
            )[:500]
            posting.save()
            return PostingResult(posting, False)
        posting.status = PostingStatus.POSTED
        posting.entry = entry
        posting.hold_code = posting.hold_message = ""
        posting.save()
        audit.record(
            "finance.loan.interest_accrued",
            obj=locked,
            meta={
                "journal": entry.number,
                "period_end": period_end.isoformat(),
                "amount": f"{amount:.2f}",
                "days": f"{accrual.days}/{accrual.period_days}",
                "reverse_on": reverse_on.isoformat(),
            },
            actor=person,
        )
        return PostingResult(posting, True)


def post_accruals(organisation: Any, today: dt.date) -> dict[str, int]:
    """The job's step (module docstring): counts accrued / held / failed."""
    from .schedules import NotPeriodic, ensure_schedule

    counts: Counter[str] = Counter(accrued=0, accrual_held=0, accrual_failed=0)
    if not finance_settings(organisation).accrue_loan_interest:
        return dict(counts)
    period_end = month_end_before(today)
    with org_context(organisation):
        work: list[tuple[int, dt.date]] = [
            (loan.pk, period_end)
            for loan in Loan.objects.filter(status=LoanStatus.ACTIVE, is_revolving=False).order_by(
                "pk"
            )
        ]
        work += [
            (row.loan_id, row.period_end)
            for row in LoanPosting.objects.filter(
                kind=PostingKind.ACCRUAL,
                status=PostingStatus.HELD,
                period_end__isnull=False,
                deleted_at__isnull=True,
            ).order_by("period_end", "pk")
            if row.period_end is not None and row.period_end != period_end
        ]
        for loan_id, end in work:
            loan = Loan.objects.get(pk=loan_id)
            try:
                ensure_schedule(loan)
                result = post_accrual(loan, end)
            except (NotPeriodic, ValidationError) as error:
                counts["accrual_failed"] += 1
                logger.warning("loan %s accrual at %s skipped: %s", loan.public_id, end, error)
                continue
            if result is None:
                continue
            if result.held:
                counts["accrual_held"] += 1
            elif result.created:
                counts["accrued"] += 1
    return dict(counts)
