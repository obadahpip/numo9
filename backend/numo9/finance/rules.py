"""The exceptions-engine rule of the loans (FN-03-T12, K-09 registry, EXTRA X13):
**LOAN_SCHEDULE_MISMATCH** — a loan account's balance in the general ledger differs from what the
schedule says is owed after the payments posted (``numo9.finance.tieout``): a payment posted by
hand to the loan account, a loan journal reversed without recalculating, a disbursement missing…
One finding per loan, critical. The plan names it ``loan_schedule_mismatch``; the registry's codes
are upper case. Registered from ``FinanceConfig.ready``."""

from __future__ import annotations

from collections.abc import Iterable

from django.utils.translation import gettext_lazy

from numo9.assurance.models import Severity
from numo9.assurance.rules.base import Context, Hit, Rule, register


@register
class LoanScheduleMismatch(Rule):
    code = "LOAN_SCHEDULE_MISMATCH"
    name = gettext_lazy("Loan balance differs from its schedule")
    description = gettext_lazy(
        "A loan account's balance in the general ledger isn't what the loan's schedule says is "
        "owed after the payments posted."
    )
    explanation = gettext_lazy(
        "%(loan)s: %(account)s shows %(ledger)s owed in the general ledger but the schedule shows "
        "%(schedule)s after the payments posted (difference %(difference)s). Look for a payment "
        "posted by hand to the loan account or a loan journal reversed without recalculating; "
        "post the payment from the loan's Postings tab or record the change on the schedule."
    )
    default_severity = Severity.CRITICAL
    money_keys = ("ledger", "schedule", "difference")

    def evaluate(self, ctx: Context) -> Iterable[Hit]:
        from numo9.finance.tieout import differences

        for row in differences(ctx.organisation):
            loan = row.loan
            yield Hit(
                "finance.Loan",
                str(loan.public_id),
                loan.label,
                abs(row.difference),
                {
                    "loan": loan.label,
                    "account": str(loan.loan_account) if loan.loan_account else "—",
                    "ledger": f"{row.ledger:.2f}",
                    "schedule": f"{row.schedule:.2f}",
                    "difference": f"{row.difference:.2f}",
                    "last_posted": row.last_posted,
                },
            )
