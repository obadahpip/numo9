"""The dashboard tile "Loan payments" (FN-03-T17, K-05 widget ``loan_payments``).

``loan_payments(organisation, today)`` — over the active loans with a periodic schedule: the
scheduled (unposted) payments **due this week** (dated today … today + 6 days) and the **overdue**
ones (dated more than the loan's grace days before today — the FN-03-T09 rule), each as a count,
a total and the first five (loan, payment number, date, amount, link to the loan's Postings tab).
Zero of each when there is nothing: the tile shows its one-sentence empty state. Registered in the
widget library (feature ``finance.loans.read``: gated without the Finance product) and the
widget services from ``FinanceConfig.ready``.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext_lazy as _

from numo9.tenancy.context import org_context

from .models import Loan, LoanScheduleLine, LoanStatus, ScheduleLineStatus

KEY = "loan_payments"
WEEK = 6
SHOWN = 5
ZERO = Decimal("0.00")


def _item(organisation: Any, loan: Loan, line: LoanScheduleLine) -> dict[str, Any]:
    return {
        "loan": {"id": str(loan.public_id), "label": loan.label},
        "n": line.n,
        "date": line.date.isoformat(),
        "payment": f"{line.payment:.2f}",
        "href": f"/o/{organisation.public_id}/finance/loans/{loan.public_id}?tab=postings",
    }


def loan_payments(organisation: Any, today: dt.date) -> dict[str, Any]:
    due: list[dict[str, Any]] = []
    overdue: list[dict[str, Any]] = []
    totals = {"due": ZERO, "overdue": ZERO}
    with org_context(organisation):
        loans = {
            loan.pk: loan
            for loan in Loan.objects.filter(status=LoanStatus.ACTIVE, is_revolving=False)
            .select_related("contact")
            .order_by("pk")
        }
        lines = (
            LoanScheduleLine.objects.filter(
                organisation=organisation,
                version__loan_id__in=list(loans),
                version__active=True,
                status=ScheduleLineStatus.SCHEDULED,
                date__lte=today + dt.timedelta(days=WEEK),
            )
            .select_related("version")
            .order_by("date", "n")
        )
        for line in lines:
            loan = loans[line.version.loan_id]
            if line.date + dt.timedelta(days=int(loan.overdue_grace_days)) < today:
                overdue.append(_item(organisation, loan, line))
                totals["overdue"] += line.payment
            elif line.date >= today:
                due.append(_item(organisation, loan, line))
                totals["due"] += line.payment
    return {
        "due_this_week": {
            "count": len(due),
            "amount": f"{totals['due']:.2f}",
            "items": due[:SHOWN],
        },
        "overdue": {
            "count": len(overdue),
            "amount": f"{totals['overdue']:.2f}",
            "items": overdue[:SHOWN],
        },
        "href": f"/o/{organisation.public_id}/finance/loans",
    }


def register() -> None:
    """The widget in the K-05 library and its data service."""
    from numo9.dashboard.data import register_service
    from numo9.dashboard.widgets import LIBRARY, WidgetType

    LIBRARY[KEY] = WidgetType(
        KEY,
        _("Loan payments"),
        _("Loan payments due this week and overdue."),
        "finance.loans.read",
    )
    register_service(KEY, lambda org, user, settings, today: loan_payments(org, today))
