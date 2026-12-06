"""Printable ROE summary (N-09-T06) — WeasyPrint through the A-10 document pipeline
(``numo9.documents.pdf.render_pdf``: Letter, 1 in margins, ``data:``-only fetcher, demo
watermark hook).

The summary is the employer's own record of what is exported to ROE Web, block by block: it is
**not** the Service Canada ROE form (that is issued by ROE Web with its serial number). The SIN is
masked (``*** *** 286``); the validation result is printed at the top so a reviewer sees whether
it is ready. Language: the ``locale`` asked, else the ROE's block 20 language.
"""

from __future__ import annotations

from typing import Any

from numo9.documents.pdf import render_html, render_pdf
from numo9.tenancy.context import org_context

from .identity import employee, employer
from .models import ROE, PaymentBlock, RecallCode, ROEMoneyCode, ROEStatus
from .validation import validate

TEMPLATE = "roe/summary.html"


def summary_context(roe: ROE) -> dict[str, Any]:
    work, who = employer(roe), employee(roe)
    with org_context(roe.organisation):
        periods = list(roe.pay_periods.all().order_by("period_number"))
        payments = list(roe.payments.all().order_by("block", "start_date", "id"))
    names = {(c.block, c.code): c.name for c in ROEMoneyCode.objects.all()}
    report = validate(roe)
    blocks = []
    for block in PaymentBlock:
        rows = [
            {
                "code": p.code,
                "label": names.get((p.block, p.code), ""),
                "start_date": p.start_date,
                "end_date": p.end_date,
                "amount": p.amount,
                "period": p.get_period_display() if p.period else "",
            }
            for p in payments
            if p.block == block
        ]
        blocks.append({"block": block.value, "label": block.label, "rows": rows})
    return {
        "roe": roe,
        "status_label": ROEStatus(roe.status).label,
        "recall_label": RecallCode(roe.recall_code).label,
        "reason": roe.reason,
        "employer": work,
        "employee": who,
        "periods": periods,
        "payments": blocks,
        "has_payments": bool(payments),
        "report": report,
        "errors": report.errors,
        "warnings": report.warnings,
        "issuer": {
            "legal_name": work.name,
            "address_line": work.line1,
            "city": work.city,
            "province": work.province,
            "postal_code": work.postal_code,
        },
    }


def locale_for(roe: ROE, locale: str | None) -> str:
    return locale or ("fr-ca" if roe.language == "F" else "en-ca")


def summary_html(roe: ROE, locale: str | None = None) -> str:
    return render_html(TEMPLATE, summary_context(roe), locale=locale_for(roe, locale))


def summary_pdf(roe: ROE, locale: str | None = None) -> bytes:
    return render_pdf(TEMPLATE, summary_context(roe), locale=locale_for(roe, locale))
