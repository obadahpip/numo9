"""The portal's loans [v2.1] (O-05-T08): one row per loan from the FN-05 reports — never separate
math — so every figure equals the report it comes from:

- ``balance``, ``rate``, ``next_date`` / ``next_payment``, ``maturity``, ``currency``,
  ``direction`` (borrowed / lent) — the **loan schedule summary** as of today
  (``finance.reports.schedule_summary``, FN-05-T05);
- ``interest_ytd`` (accrued: the P&L charge) and ``interest_paid_ytd`` — the **interest report**
  from the first day of the financial year to today, by loan, accounting book
  (``finance.reports.interest.interest_report``, FN-05-T04).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from numo9.tenancy.context import org_context


def year_start(organisation: Any, today: dt.date) -> dt.date:
    from numo9.orgsettings.fiscal import fiscal_year
    from numo9.orgsettings.service import get_settings

    start: dt.date = fiscal_year(get_settings(organisation), today)[0]
    return start


def loan_rows(organisation: Any, today: dt.date) -> dict[str, Any]:
    from numo9.finance.reports.interest import interest_report
    from numo9.finance.reports.schedule_summary import schedule_summary

    with org_context(organisation):
        start = year_start(organisation, today)
        summary = schedule_summary(organisation, today)
        interest = {
            str(row.loan.public_id): row
            for row in interest_report(organisation, start, today).rows
            if row.loan is not None
        }
    loans = []
    for item in summary.loans:
        row = item.as_dict()
        found = interest.get(row["loan"])
        loans.append(
            {
                "id": row["loan"],
                "label": row["label"],
                "direction": row["direction"],
                "currency": row["currency"],
                "balance": row["balance"],
                "rate": row["rate"],
                "next_date": row["next_date"],
                "next_payment": row["next_payment"],
                "maturity": row["maturity"],
                "interest_ytd": f"{found.accrued:.2f}" if found else "0.00",
                "interest_paid_ytd": (
                    f"{found.paid:.2f}" if found and found.paid is not None else "0.00"
                ),
                "href": f"/o/{organisation.public_id}/finance/loans/{row['loan']}",
            }
        )
    return {
        "as_of": today.isoformat(),
        "year_start": start.isoformat(),
        "loans": loans,
        "report_href": f"/o/{organisation.public_id}/reports/loan-schedule-summary",
    }
