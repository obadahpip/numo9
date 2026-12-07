"""Remittance summary PDF (X-02-T35): the PD7A-style summary of a remittance (N-07-T07) as a
document — « Sommaire des retenues à la source » for a CRA remittance, « Sommaire des retenues
et des cotisations de l'employeur » for a Revenu Québec one.

``render_remittance_summary_pdf(remittance, language=None)`` prints ``summary.pd7a`` on the
document baseline: the RP / RQ account, remitter type, period, due date (rolled to a business
day), gross payroll, employees in the last pay period, the components (RPC / RPC2 / AE / impôt;
RRQ / RRQ2 / RQAP / impôt du Québec / FSS) with the employee and employer shares, the amount,
paid and balance, the Québec note and the runs of the period. The language defaults to the
organisation's document language. Amounts and dates are formatted for the language; nothing
else of the remittance changes.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.utils import translation

from numo9.documents.pdf import render_pdf
from numo9.i18n.documents import document_locales
from numo9.tenancy.context import org_context

from .models import Agency, Remittance
from .summary import pd7a

TEMPLATE = "remittances/summary.html"


def remittance_summary_context(remittance: Remittance) -> dict[str, Any]:
    from numo9.sales.pdf import _issuer

    data = pd7a(remittance)
    day = dt.date.fromisoformat
    return {
        **data,
        "issuer": _issuer(remittance.organisation, remittance.period_end),
        "cra": remittance.agency == Agency.CRA,
        "period_start_date": day(data["period_start"]),
        "period_end_date": day(data["period_end"]),
        "due": day(data["due_date"]),
        "nominal_due": day(data["nominal_due_date"]),
        "gross": Decimal(data["gross_payroll"]),
        "total": Decimal(data["amount"]),
        "paid": Decimal(data["paid_amount"]),
        "owing": Decimal(data["balance"]),
        "rows": [
            {
                "label": row["label"],
                "employee": None if row["employee"] is None else Decimal(row["employee"]),
                "employer": None if row["employer"] is None else Decimal(row["employer"]),
                "total": Decimal(row["total"]),
            }
            for row in data["components"]
        ],
        "run_rows": [
            {**run, "date": day(run["pay_date"]), "share": Decimal(run["amount"])}
            for run in data["runs"]
        ],
    }


def render_remittance_summary_pdf(remittance: Remittance, language: str | None = None) -> bytes:
    if language is None:
        with org_context(remittance.organisation):
            language = document_locales(None, remittance.organisation).primary
    with org_context(remittance.organisation), translation.override(language):
        context = remittance_summary_context(remittance)
    return render_pdf(TEMPLATE, context, locale=language)
