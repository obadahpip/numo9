"""Schedule exports (FN-02-T14, T19): the amortisation schedule as a spreadsheet (XLSX) or a PDF.

``export(loan, payload, fmt, locale)`` → ``(bytes, content type, file name)`` from the schedule
payload of the API (``schedule_api.schedule_payload``), so the files show exactly what the screen
shows. The PDF is a Letter page with one-inch margins (``documents/base.html``, A-10-T16) headed by
the organisation's printed name; text a spreadsheet could run as a formula is neutralised.
"""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from typing import Any

from django.utils import translation
from django.utils.translation import gettext as _

from numo9.audit.exports import CONTENT_TYPES, _safe
from numo9.documents.formatting import format_date, format_money

from .models import Loan

MONEY = ("opening", "payment", "extra", "interest", "principal", "closing", "cumulative_interest")


def columns() -> list[str]:
    return [
        _("No."),
        _("Payment date"),
        _("Opening balance"),
        _("Payment"),
        _("Extra"),
        _("Interest"),
        _("Principal"),
        _("Closing balance"),
        _("Cumulative interest"),
        _("Status"),
    ]


def status_label(status: str) -> str:
    return {
        "scheduled": _("Scheduled"),
        "posted": _("Posted"),
        "skipped": _("Skipped"),
    }.get(status, status)


def organisation_name(loan: Loan) -> str:
    from numo9.orgsettings.service import get_settings

    settings = get_settings(loan.organisation)
    return settings.printed_name or loan.organisation.name


def _as_date(value: Any) -> dt.date | None:
    if value is None or isinstance(value, dt.date):
        return value
    return dt.date.fromisoformat(str(value))


def _rate(value: Any, locale: str) -> str:
    """``6.99 %`` (en-CA, as before) / ``6,99 %`` (fr-CA, decimal comma, no-break space)."""
    from numo9.i18n import fmt

    number = fmt.decimal(Decimal(value).normalize(), locale)
    return f"{number}\u00a0%" if locale.lower().startswith("fr") else f"{number} %"


def summary_lines(loan: Loan, payload: dict[str, Any], locale: str) -> list[tuple[str, str]]:
    """The summary tiles as (label, value) pairs, formatted for ``locale``."""
    summary = payload["summary"]

    def money(value: str | None) -> str:
        return format_money(Decimal(value), locale) if value is not None else "—"

    def date(value: Any) -> str:
        day = _as_date(value)
        return format_date(day, locale) if day is not None else "—"

    version = payload.get("version")
    return [
        (_("Loan"), loan.label),
        (_("Annual rate"), _rate(payload["nominal_annual_rate"], locale)),
        (_("Currency"), payload["currency"]),
        (
            _("Schedule version"),
            f"{version['version']} — {version['reason']}" if version else _("Preview"),
        ),
        (_("Payment"), money(summary["payment"])),
        (_("Number of payments"), str(summary["count"])),
        (_("Total interest"), money(summary["total_interest"])),
        (_("Total cost"), money(summary["total_cost"])),
        (_("Interest this year (calendar)"), money(summary["interest_ytd_calendar"])),
        (_("Interest this fiscal year"), money(summary["interest_ytd_fiscal"])),
        (_("Interest remaining"), money(summary["interest_remaining"])),
        (_("Payoff date"), date(summary["payoff_date"])),
        (_("As of"), date(summary["as_of"])),
    ]


def write_xlsx(loan: Loan, payload: dict[str, Any], locale: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    with translation.override(locale):
        book = Workbook()
        sheet = book.active
        sheet.title = _("Schedule")[:31]
        sheet.append([_safe(organisation_name(loan))])
        sheet["A1"].font = Font(bold=True)
        for label, value in summary_lines(loan, payload, locale):
            sheet.append([label, _safe(value)])
        sheet.append([])
        sheet.append(columns())
        for cell in sheet[sheet.max_row]:
            cell.font = Font(bold=True)
        for line in payload["lines"]:
            sheet.append(
                [
                    line["n"],
                    _as_date(line["date"]),
                    *[Decimal(line[name]) for name in MONEY],
                    status_label(line["status"]),
                ]
            )
            row = sheet.max_row
            sheet.cell(row=row, column=2).number_format = "yyyy-mm-dd"
            for index in range(3, 3 + len(MONEY)):
                sheet.cell(row=row, column=index).number_format = "#,##0.00"
        out = io.BytesIO()
        book.save(out)
    return out.getvalue()


def pdf_context(loan: Loan, payload: dict[str, Any], locale: str) -> dict[str, Any]:
    with translation.override(locale):
        return {
            "issuer": {"legal_name": organisation_name(loan)},
            "loan_label": loan.label,
            "summary": summary_lines(loan, payload, locale),
            "columns": columns(),
            "rows": [
                {
                    "n": line["n"],
                    "date": format_date(_as_date(line["date"]), locale),  # type: ignore[arg-type]
                    "money": [format_money(Decimal(line[name]), locale) for name in MONEY],
                    "status": status_label(line["status"]),
                    "muted": line["status"] != "scheduled",
                }
                for line in payload["lines"]
            ],
        }


def write_pdf(loan: Loan, payload: dict[str, Any], locale: str) -> bytes:
    from numo9.documents.pdf import render_pdf

    return render_pdf(
        "finance/loan_schedule.html", pdf_context(loan, payload, locale), locale=locale
    )


def filename(loan: Loan, fmt: str) -> str:
    stem = "".join(c if c.isalnum() or c in "-_" else "-" for c in (loan.reference or "loan"))
    return f"schedule-{stem.strip('-') or 'loan'}.{fmt}"


def export(loan: Loan, payload: dict[str, Any], fmt: str, locale: str) -> tuple[bytes, str, str]:
    writer = {"xlsx": write_xlsx, "pdf": write_pdf}[fmt]
    return writer(loan, payload, locale), CONTENT_TYPES[fmt], filename(loan, fmt)
