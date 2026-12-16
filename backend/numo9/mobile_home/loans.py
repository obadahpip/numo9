"""Mobile loan cards (Y-02-T38) — ``GET /api/v1/mobile/loans``: one card per loan, every figure
from the backend services the web uses (the app never recomputes a loan):

- ``balance`` — the FN-01 register's balance (``finance.balances.outstanding``): the posted
  balance of the loan's own ledger account, which FN-03's payment postings reduce — so the card
  always equals the GL liability (receivable for a loan the organisation lent);
- ``nominal_annual_rate``, ``status``, ``principal`` — the loan (FN-01 ``summary``);
- ``next_payment_date`` / ``next_payment`` and ``maturity`` — the FN-05 loan schedule summary
  (``finance.reports.schedule_summary``) as of the organisation's today, from the loan's active
  schedule version; ``None`` for a line of credit or a loan the report does not include yet;
- ``interest_ytd`` — the FN-05 interest report (accrued interest, the P&L charge) from the first
  day of the financial year to today, the same figure as the portal's loans and the K-01 report;
- ``principal_repaid`` = ``principal`` − ``balance`` (never below zero) and ``progress`` — that
  share of the principal as a ratio with 4 places ("0.1250"), for the card's progress bar;
  ``None`` for a line of credit (no amortisation) or a loan without principal.

Loans listed: not draft, not archived (drafts are web-only set-up), active first then by label.
"""

from __future__ import annotations

import datetime as dt
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from numo9.tenancy.context import org_context

ZERO = Decimal("0.00")
RATIO = Decimal("0.0001")


def _money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


def progress(principal: Decimal | None, balance: Decimal, revolving: bool) -> tuple[Any, Any]:
    """``(principal_repaid, progress)`` as strings, or ``(None, None)`` (module docstring)."""
    if revolving or principal is None or principal <= ZERO:
        return None, None
    repaid = max(principal - balance, ZERO)
    ratio = min(repaid / principal, Decimal(1)).quantize(RATIO, rounding=ROUND_HALF_UP)
    return f"{repaid:.2f}", f"{ratio:.4f}"


def loan_cards(organisation: Any, today: dt.date) -> dict[str, Any]:
    from numo9.finance.api import summary
    from numo9.finance.models import Loan, LoanStatus
    from numo9.finance.reports.interest import interest_report
    from numo9.finance.reports.schedule_summary import schedule_summary
    from numo9.portal.loans import year_start

    with org_context(organisation):
        loans = list(
            Loan.objects.filter(deleted_at__isnull=True, archived_at__isnull=True)
            .exclude(status=LoanStatus.DRAFT)
            .select_related("contact", "loan_account")
        )
        start = year_start(organisation, today)
        scheduled = {s.loan.pk: s for s in schedule_summary(organisation, today).loans}
        interest = {
            row.loan.pk: row
            for row in interest_report(organisation, start, today).rows
            if row.loan is not None
        }
        cards = []
        for loan in loans:
            row = summary(loan)
            balance = Decimal(row["balance"] or "0")
            repaid, share = progress(loan.principal, balance, loan.is_revolving)
            plan = scheduled.get(loan.pk)
            accrued = interest.get(loan.pk)
            cards.append(
                {
                    "id": row["id"],
                    "label": row["label"],
                    "lender": row["contact"]["name"] if row["contact"] else None,
                    "type": row["type"],
                    "direction": row["direction"],
                    "currency": row["currency"],
                    "status": row["status"],
                    "is_revolving": row["is_revolving"],
                    "principal": row["principal"],
                    "balance": row["balance"],
                    "nominal_annual_rate": row["nominal_annual_rate"],
                    "next_payment_date": (
                        plan.next_date.isoformat() if plan and plan.next_date else None
                    ),
                    "next_payment": _money(plan.next_payment) if plan else None,
                    "maturity": plan.maturity.isoformat() if plan and plan.maturity else None,
                    "interest_ytd": f"{accrued.accrued:.2f}" if accrued else "0.00",
                    "principal_repaid": repaid,
                    "progress": share,
                    "href": f"/o/{organisation.public_id}/finance/loans/{row['id']}",
                }
            )
    cards.sort(key=lambda c: (c["status"] != LoanStatus.ACTIVE, c["label"].lower()))
    return {
        "as_of": today.isoformat(),
        "year_start": start.isoformat(),
        "count": len(cards),
        "loans": cards,
    }
