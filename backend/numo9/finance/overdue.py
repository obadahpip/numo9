"""Missed loan payments (FN-03-T09): overdue after the grace days, accountants told once, optional
late fee.

``mark_overdue(organisation, today)`` — for every active loan with a periodic schedule, each
scheduled (unposted) payment whose date + ``overdue_grace_days`` (5 by default) is **before**
``today`` (the organisation's date) becomes *overdue*: its ``LoanPosting`` payment row is written
with status overdue (a *held* payment stays held — it has its own reason), the loan's
``late_fee_amount`` as its fee, and the organisation's accountants are notified once
(``finance.loan.payment_overdue``, A-07; audited ``finance.loan.payment_overdue``).

When an overdue payment posts — the daily job, "post now" or a bank match — its late fee is added
as a fee line (Dr interest expense, ``posting.post_payment``) and the bank match expects the
payment plus the fee (``expected_amount``). Run by the hourly ``numo9.finance.post_loan_payments``
job after the payments; idempotent.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from numo9.tenancy.context import org_context

from .models import (
    Loan,
    LoanPosting,
    LoanScheduleLine,
    LoanStatus,
    PostingKind,
    PostingSource,
    PostingStatus,
    ScheduleLineStatus,
    payment_key,
)

ZERO = Decimal("0.00")


def is_overdue(loan: Loan, line: LoanScheduleLine, today: dt.date) -> bool:
    return (
        line.status == ScheduleLineStatus.SCHEDULED
        and line.date + dt.timedelta(days=int(loan.overdue_grace_days)) < today
    )


def late_fee_of(loan: Loan, n: int) -> Decimal:
    """The late fee waiting on payment ``n`` (0.00 unless it is overdue with a fee)."""
    row = LoanPosting.objects.filter(
        loan=loan, kind=PostingKind.PAYMENT, n=n, status=PostingStatus.OVERDUE
    ).first()
    return row.fee if row is not None else ZERO


def expected_amount(loan: Loan, line: LoanScheduleLine) -> Decimal:
    """What the bank line of payment ``line`` should be: the payment plus any late fee."""
    return line.payment + late_fee_of(loan, line.n)


def _mark(loan: Loan, line: LoanScheduleLine) -> LoanPosting | None:
    from numo9.audit import service as audit

    from .alerts import alert
    from .posting import money

    with transaction.atomic():
        Loan._base_manager.select_for_update().filter(pk=loan.pk).first()
        found = LoanPosting.objects.filter(
            loan=loan, kind=PostingKind.PAYMENT, n=line.n, deleted_at__isnull=True
        ).first()
        if found is not None and found.status != PostingStatus.OVERDUE:
            return None  # posted or held: its own state
        if found is not None and found.notified_at is not None:
            return None  # told already
        fee = loan.late_fee_amount or ZERO
        row = found or LoanPosting(
            organisation=loan.organisation,
            loan=loan,
            kind=PostingKind.PAYMENT,
            n=line.n,
            source=PostingSource.SCHEDULER,
        )
        row.status = PostingStatus.OVERDUE
        row.idempotency_key = payment_key(loan, line.version.version, line.n)
        row.version = line.version
        row.date = line.date
        row.payment = line.payment + fee
        row.principal = line.principal
        row.interest = line.interest
        row.fee = fee
        row.notified_at = timezone.now()
        row.save()
        audit.record(
            "finance.loan.payment_overdue",
            obj=loan,
            meta={
                "n": line.n,
                "date": line.date.isoformat(),
                "payment": f"{line.payment:.2f}",
                "late_fee": f"{fee:.2f}",
                "grace_days": loan.overdue_grace_days,
            },
            actor=None,
        )
        alert(
            "finance.loan.payment_overdue",
            loan,
            {"n": line.n, "amount": money(line.payment), "date": line.date.isoformat()},
        )
        return row


def mark_overdue(organisation: Any, today: dt.date) -> dict[str, int]:
    """Mark the organisation's missed payments overdue (module docstring): the count marked."""
    marked = 0
    with org_context(organisation):
        loans = Loan.objects.filter(status=LoanStatus.ACTIVE, is_revolving=False).order_by("pk")
        for loan in loans:
            latest = today - dt.timedelta(days=int(loan.overdue_grace_days) + 1)
            lines = (
                LoanScheduleLine.objects.filter(
                    organisation=organisation,
                    version__loan=loan,
                    version__active=True,
                    status=ScheduleLineStatus.SCHEDULED,
                    date__lte=latest,
                )
                .select_related("version")
                .order_by("n")
            )
            for line in lines:
                if _mark(loan, line) is not None:
                    marked += 1
    return {"overdue": marked}


__all__ = ["expected_amount", "is_overdue", "late_fee_of", "mark_overdue"]
