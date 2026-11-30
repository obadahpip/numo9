"""Store an engine ``Schedule`` as a loan's next schedule version (FN-02-T03, ADR-0010 §5).

``create_version(loan, schedule, reason, user)`` — in one transaction, with the loan row locked
(two recalculations of one loan can't take the same number): the next version number, the
previous active version switched off, the new version saved active with its reason (audited:
``finance.loanscheduleversion.created`` / ``.updated`` for the one switched off) and one
``LoanScheduleLine`` per engine line, status *scheduled*. The recalculation engine (FN-02-T10)
builds on this; it copies posted lines itself.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.db.models import Max

from numo9.tenancy.context import org_context

from .models import Loan, LoanScheduleLine, LoanScheduleVersion
from .schedule import Schedule


def create_version(
    loan: Loan, schedule: Schedule, reason: str, user: Any | None = None
) -> LoanScheduleVersion:
    organisation = loan.organisation
    with org_context(organisation), transaction.atomic():
        Loan._base_manager.select_for_update().filter(pk=loan.pk).first()
        versions = LoanScheduleVersion._base_manager.filter(loan=loan)
        last = versions.aggregate(last=Max("version"))["last"] or 0
        for previous in versions.filter(active=True):
            previous.active = False
            previous.save(update_fields=["active", "updated_at"])
        version = LoanScheduleVersion(
            organisation=organisation,
            loan=loan,
            version=last + 1,
            reason=reason,
            active=True,
            created_by=user,
        )
        version.save()
        LoanScheduleLine._base_manager.bulk_create(
            [
                LoanScheduleLine(
                    organisation=organisation,
                    version=version,
                    n=line.n,
                    due=line.due,
                    date=line.date,
                    opening=line.opening,
                    payment=line.payment,
                    interest=line.interest,
                    principal=line.principal,
                    closing=line.closing,
                    cumulative_interest=line.cumulative_interest,
                )
                for line in schedule.lines
            ]
        )
    return version
