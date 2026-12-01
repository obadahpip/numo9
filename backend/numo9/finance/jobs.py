"""The daily loan-posting job (FN-03-T05, A-08): due payments post themselves.

``post_due(organisation, today)`` — for each **active** loan of the organisation whose payments post
automatically (``posting_mode`` = auto): every schedule line dated on or before ``today`` (the
organisation's own date) that isn't posted is posted through ``posting.post_payment`` (source
*daily job*). Besides, every **held** payment of any loan (a lock date or a closed period stopped
it, FN-03-T04) is tried again — it posts on its own date once the date is open. Loans posting on
bank match or by confirmation are left to the bank line and to people.

``post_due_all(now)`` — the beat job ``numo9.finance.post_loan_payments``, **hourly** like the
automatic reversals, also posts the month-end interest accruals (``accruals.post_accruals``,
FN-03-T06) and marks missed payments overdue (``overdue.mark_overdue``, FN-03-T09):
organisations' days start at different UTC hours, so each organisation is run with its local date
(A-05 ``local_date``), and an organisation whose day hasn't changed finds nothing new.

**Idempotent across workers.** Each payment posts in its own transaction under the loan's row lock
(``post_payment``): two workers running the job at once, or a worker restarted half-way, find the
payment posted and post nothing — one journal per schedule line (the idempotency key and the
``finance_posting_one_per_payment`` constraint back it up). A loan that can't post (accounts
missing…) is logged and skipped; the others carry on.
"""

from __future__ import annotations

import datetime as dt
import logging
from collections import Counter

from django.core.exceptions import ValidationError
from django.utils import timezone

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .accruals import post_accruals
from .models import (
    Loan,
    LoanPosting,
    LoanScheduleLine,
    LoanStatus,
    PostingKind,
    PostingMode,
    PostingSource,
    PostingStatus,
    ScheduleLineStatus,
)
from .overdue import mark_overdue

logger = logging.getLogger(__name__)
JOB = "numo9.finance.post_loan_payments"


def due_payments(loan: Loan, today: dt.date) -> list[int]:
    """The numbers of the loan's active-schedule payments dated on or before ``today`` that
    aren't posted (scheduled lines; skipped ones have nothing to post)."""
    return list(
        LoanScheduleLine.objects.filter(
            organisation=loan.organisation,
            version__loan=loan,
            version__active=True,
            status=ScheduleLineStatus.SCHEDULED,
            date__lte=today,
        )
        .order_by("n")
        .values_list("n", flat=True)
    )


def _held(organisation: Organisation) -> list[tuple[int, int]]:
    return list(
        LoanPosting.objects.filter(
            organisation=organisation,
            kind=PostingKind.PAYMENT,
            status=PostingStatus.HELD,
            loan__status=LoanStatus.ACTIVE,
            deleted_at__isnull=True,
        )
        .order_by("loan_id", "n")
        .values_list("loan_id", "n")
    )


def post_due(organisation: Organisation, today: dt.date | None = None) -> dict[str, int]:
    """Post the organisation's due payments (module docstring): counts posted / held / failed."""
    from .posting import post_payment
    from .schedules import NotPeriodic, ensure_schedule

    counts: Counter[str] = Counter(posted=0, held=0, failed=0)
    with org_context(organisation):
        today = today or local_today(organisation)
        work: dict[int, set[int]] = {}
        loans = Loan.objects.filter(
            status=LoanStatus.ACTIVE, posting_mode=PostingMode.AUTO, is_revolving=False
        ).order_by("pk")
        for loan in loans:
            try:
                ensure_schedule(loan)
            except (NotPeriodic, ValidationError) as error:
                logger.warning("loan %s has no schedule to post: %s", loan.public_id, error)
                continue
            work.setdefault(loan.pk, set()).update(due_payments(loan, today))
        for loan_id, n in _held(organisation):
            work.setdefault(loan_id, set()).add(int(n))
        for loan_id in sorted(work):
            loan = Loan.objects.get(pk=loan_id)
            for n in sorted(work[loan_id]):
                try:
                    result = post_payment(loan, n, source=PostingSource.SCHEDULER)
                except ValidationError as error:
                    counts["failed"] += 1
                    logger.warning(
                        "loan %s payment %s not posted: %s", loan.public_id, n, error.messages
                    )
                    continue
                if result.held:
                    counts["held"] += 1
                elif result.created:
                    counts["posted"] += 1
    return dict(counts)


def local_today(organisation: Organisation, now: dt.datetime | None = None) -> dt.date:
    from numo9.orgsettings.locks import local_date

    return local_date(organisation, now or timezone.now())


def post_due_all(now: dt.datetime | None = None) -> dict[str, int]:
    """Every organisation on its own date (module docstring)."""
    now = now or timezone.now()
    total: Counter[str] = Counter(posted=0, held=0, failed=0)
    organisations = Organisation.objects.filter(
        pk__in=Loan._base_manager.filter(status=LoanStatus.ACTIVE, deleted_at__isnull=True).values(
            "organisation_id"
        )
    ).order_by("pk")
    for organisation in organisations:
        today = local_today(organisation, now)
        total.update(post_due(organisation, today))
        total.update(post_accruals(organisation, today))
        total.update(mark_overdue(organisation, today))
    return dict(total)
