"""Loan tie-out (FN-03-T12): the loan account's balance in the ledger against the schedule.

``tieout(organisation)`` → one ``LoanTieout`` per active or paid-off loan with a loan account:

- **ledger** — what the books say is owed (``balances.outstanding``: the loan account's posted
  balance, credit for a borrowed loan, debit for a lent one, plus an opening balance still waiting
  in a draft conversion);
- **schedule** — what the schedule says is owed after the payments posted so far: the amount
  financed (an existing loan's balance as at its onboarding date) once disbursed or opened, less
  the principal (extra included) of every **posted** schedule line; for a line of credit, the
  draws less the repayments recorded on it;
- **difference** = ledger − schedule, with the last posted payment.

The business rule "loan liability in GL = schedule closing balance after each posted payment"
holds when every difference is 0.00. Used by ``manage.py tieout_loans`` (the gate, like
``tieout_books`` and ``tieout_inventory``) and by the exceptions-engine rule
``LOAN_SCHEDULE_MISMATCH`` (K-09 registry, ``numo9.finance.rules``).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db.models import Max, Sum

from numo9.tenancy.context import org_context

from .models import Loan, LoanScheduleLine, LoanStatus, ScheduleLineStatus

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class LoanTieout:
    loan: Loan
    ledger: Decimal
    schedule: Decimal
    last_posted: int | None = None

    @property
    def difference(self) -> Decimal:
        return self.ledger - self.schedule

    @property
    def ok(self) -> bool:
        return self.difference == 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "ledger": f"{self.ledger:.2f}",
            "schedule": f"{self.schedule:.2f}",
            "difference": f"{self.difference:.2f}",
            "last_posted": self.last_posted,
            "account": str(self.loan.loan_account) if self.loan.loan_account else None,
        }


def _started(loan: Loan) -> bool:
    return bool(loan.disbursement_entry_id or loan.opening_source)


def schedule_balance(loan: Loan) -> tuple[Decimal, int | None]:
    """What the schedule says is owed now and the last posted payment (module docstring)."""
    if loan.is_revolving:
        from .revolving import balance_on

        return balance_on(loan), None
    if not _started(loan):
        return ZERO, None
    start = loan.opening_balance if loan.is_existing and loan.opening_balance else loan.principal
    with org_context(loan.organisation):
        posted = LoanScheduleLine.objects.filter(
            organisation=loan.organisation,
            version__loan=loan,
            version__active=True,
            status=ScheduleLineStatus.POSTED,
        ).aggregate(repaid=Sum("principal"), last=Max("n"))
    repaid = Decimal(posted["repaid"] or ZERO)
    return start - repaid, posted["last"]


def tie_out(loan: Loan) -> LoanTieout:
    from .balances import outstanding

    schedule, last = schedule_balance(loan)
    return LoanTieout(loan, outstanding(loan), schedule, last)


def tieout(organisation: Any) -> list[LoanTieout]:
    with org_context(organisation):
        loans = list(
            Loan.objects.filter(
                status__in=(LoanStatus.ACTIVE, LoanStatus.PAID_OFF), loan_account__isnull=False
            )
            .select_related("loan_account", "contact")
            .order_by("pk")
        )
    return [tie_out(loan) for loan in loans]


def differences(organisation: Any) -> list[LoanTieout]:
    return [row for row in tieout(organisation) if not row.ok]


__all__ = ["LoanTieout", "differences", "schedule_balance", "tie_out", "tieout"]
