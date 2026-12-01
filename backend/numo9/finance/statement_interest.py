"""Line-of-credit interest from the bank statement (FN-03-T10, ADR-0010 §1, §6).

The bank charges a line of credit's interest on its statement; the books follow **the statement**
(that is what left the bank), and Numo9 shows how far it is from its own calculation:

``calculated_interest(loan, start, end)`` — FN-02's daily-balance interest (actual/365 on each
end-of-day balance, ``schedule.loc_schedule``) for the days ``start`` … ``end`` inclusive, from the
draws and repayments recorded on the loan (``LoanEvent``) and its rate changes; the balance before
``start`` is the opening balance.

``post_statement_interest(loan, statement_date, amount, …)`` — posts the **statement's** amount
through ``post_journal()``: journal type ``loan_payment``, Dr interest expense · Cr the bank account
it was taken from (the loan's bank account unless another is given), dated the statement date, once
per statement date (idempotency key ``loan:<loan>:statement:<date>``). The period runs from the day
after the previous posted statement (the first draw for the first one) unless ``period_start`` is
given. The ``LoanPosting`` row keeps the posted ``interest`` (= the statement), the
``calculated_interest`` and the ``variance`` (statement − calculated) — shown, never posted by
itself: a variance usually means a draw, a repayment or a rate change is missing from the loan.
A locked or closed statement date is held like a payment (FN-03-T04).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import (
    Loan,
    LoanEvent,
    LoanPosting,
    LoanRateChange,
    PostingKind,
    PostingSource,
    PostingStatus,
)
from .posting import (
    SOURCE_TYPE,
    PostingResult,
    check_postable,
    money,
    person_of,
    reason_of,
    refuse,
)

ONE_DAY = dt.timedelta(days=1)
HUNDRED = Decimal(100)
CENT = Decimal("0.01")


def statement_key(loan: Loan, statement_date: dt.date) -> str:
    return f"loan:{loan.public_id}:statement:{statement_date.isoformat()}"


def calculated_interest(loan: Loan, start: dt.date, end: dt.date) -> Decimal:
    """Numo9's interest for the days ``start`` … ``end`` (module docstring)."""
    from .revolving import balance_on
    from .schedule import BalanceEvent, RateStep, loc_schedule

    if end < start:
        raise refuse(
            _("The statement date %(end)s is before the period start %(start)s."),
            "finance.posting.statement_period",
            end=end.isoformat(),
            start=start.isoformat(),
        )
    with org_context(loan.organisation):
        events = LoanEvent.objects.filter(
            loan=loan, deleted_at__isnull=True, date__gte=start, date__lte=end
        )
        changes = LoanRateChange.objects.filter(loan=loan, deleted_at__isnull=True)
        schedule = loc_schedule(
            start,
            [end],
            [BalanceEvent(e.date, e.signed_amount) for e in events],
            loan.annual_rate_fraction,
            rate_changes=[RateStep(c.effective_date, c.new_rate / HUNDRED) for c in changes],
            opening_balance=balance_on(loan, start - ONE_DAY),
        )
    return schedule.lines[0].interest


def period_start_of(loan: Loan, statement_date: dt.date) -> dt.date:
    """The day after the previous posted statement, else the first draw."""
    with org_context(loan.organisation):
        previous = (
            LoanPosting.objects.filter(
                loan=loan,
                kind=PostingKind.STATEMENT_INTEREST,
                status=PostingStatus.POSTED,
                period_end__lt=statement_date,
                deleted_at__isnull=True,
            )
            .order_by("-period_end")
            .first()
        )
        if previous is not None and previous.period_end is not None:
            after: dt.date = previous.period_end + ONE_DAY
            return after
        first = (
            LoanEvent.objects.filter(loan=loan, deleted_at__isnull=True).order_by("date").first()
        )
    if first is None:
        raise refuse(
            _("%(loan)s has no draws yet: there is no interest to post."),
            "finance.posting.no_draws",
            loan=loan.label,
        )
    day: dt.date = first.date
    return day


def post_statement_interest(
    loan: Loan,
    statement_date: dt.date,
    amount: Decimal,
    *,
    period_start: dt.date | None = None,
    bank_account: Any = None,
    user: Any = None,
    source: str = PostingSource.STATEMENT,
) -> PostingResult:
    """Post the statement's interest once (module docstring)."""
    from numo9.audit import service as audit
    from numo9.ledger.models import JournalType
    from numo9.ledger.periods import PeriodClosed
    from numo9.ledger.renumber import acting_as
    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec, LineSpec
    from numo9.orgsettings.locks import LockedPeriod
    from numo9.orgsettings.models import LockModule

    person = person_of(user)
    organisation = loan.organisation
    amount = Decimal(str(amount)).quantize(CENT)
    key = statement_key(loan, statement_date)
    with org_context(organisation), transaction.atomic(), acting_as(person):
        locked = Loan._base_manager.select_for_update().get(pk=loan.pk)
        found: LoanPosting | None = LoanPosting.objects.filter(idempotency_key=key).first()
        if found is not None and found.status == PostingStatus.POSTED:
            return PostingResult(found, False)
        if not locked.is_revolving:
            raise refuse(
                _(
                    "%(loan)s isn't a line of credit: its interest posts with its scheduled "
                    "payments."
                ),
                "finance.posting.not_revolving",
                loan=locked.label,
            )
        check_postable(locked)
        if amount <= 0:
            raise refuse(
                _("Enter the interest the statement charged, above zero."),
                "finance.posting.statement_amount",
            )
        bank = bank_account or locked.bank_account
        if bank is None:
            raise refuse(
                _("%(loan)s has no bank account. Choose the account the interest was taken from."),
                "finance.posting.bank_missing",
                loan=locked.label,
            )
        start = period_start or period_start_of(locked, statement_date)
        calculated = calculated_interest(locked, start, statement_date)
        variance = amount - calculated
        description = _("Interest on the %(date)s statement — %(loan)s") % {
            "date": statement_date.isoformat(),
            "loan": locked.label,
        }
        posting = found or LoanPosting(
            organisation=organisation,
            loan=locked,
            kind=PostingKind.STATEMENT_INTEREST,
            idempotency_key=key,
            created_by=person,
        )
        posting.source = source
        posting.date = posting.period_end = statement_date
        posting.period_start = start
        posting.payment = posting.interest = amount
        posting.calculated_interest = calculated
        posting.variance = variance
        try:
            entry = post_journal(
                JournalSpec(
                    date=statement_date,
                    type=JournalType.LOAN_PAYMENT,
                    narration=description,
                    source_type=SOURCE_TYPE,
                    source_id=str(locked.public_id),
                    lines=[
                        LineSpec(
                            account=locked.interest_account,
                            debit=amount,
                            description=description,
                        ),
                        LineSpec(account=bank, credit=amount, description=description),
                    ],
                ),
                organisation=organisation,
                user=person,
                module=LockModule.BANK if getattr(bank, "is_bank", False) else LockModule.GL,
            )
        except (LockedPeriod, PeriodClosed) as error:
            code, reason = reason_of(error)
            posting.status = PostingStatus.HELD
            posting.hold_code = code[:60]
            posting.hold_message = (
                _("The interest of the %(date)s statement (%(amount)s) is held: %(reason)s")
                % {"date": statement_date.isoformat(), "amount": money(amount), "reason": reason}
            )[:500]
            posting.save()
            return PostingResult(posting, False)
        posting.status = PostingStatus.POSTED
        posting.entry = entry
        posting.hold_code = posting.hold_message = ""
        posting.save()
        audit.record(
            "finance.loan.statement_interest_posted",
            obj=locked,
            meta={
                "journal": entry.number,
                "statement_date": statement_date.isoformat(),
                "period_start": start.isoformat(),
                "amount": f"{amount:.2f}",
                "calculated": f"{calculated:.2f}",
                "variance": f"{variance:.2f}",
            },
            actor=person,
        )
        return PostingResult(posting, True)


__all__ = ["calculated_interest", "period_start_of", "post_statement_interest", "statement_key"]
