"""Pay stub PDFs (N-05-T03) — WeasyPrint through the A-10 document pipeline, like the HR letters
(M-05) and the slip copies (N-08-T17).

``render_stub_pdf(data, version=1, …)`` renders ``payroll/stub.html`` from a ``StubData``
(N-05-T02) with ``numo9.documents.pdf.render_pdf`` (locale, demo watermark hook, ``data:``-only
URL fetcher) and returns ``RenderedStub(pdf, html, file_name)``; ``render_stubs_pdf(stubs)`` puts
several stubs in one file (one stub per page) for printing.

- **Page**: Letter 8.5 × 11 in, 0.75 in margins, footer with the employer's name and "Page n of
  m"; the organisation's accent colour (A-07 branding); layout of the N-05-T01 frame 500.
- **Language**: the employee's (``Worker.language``) unless one is given — every text is a
  translation key (fr_CA translated: Talon de paie, Salaire net…); the item labels are assembled
  in that language (``stub_data`` builds under ``translation.override``); amounts, hours and
  dates in the locale (``2,615.38`` / ``2 615,38``; the net pay with its currency sign).
- **Figures**: exactly the ``StubData`` values — the PDF never recalculates.
- **Version**: the stub version (1, 2 after a re-issue, N-05-T10) is printed in the header; a
  re-issued stub carries "Re-issued — replaces version 1." and the reason.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

from django.utils import translation

from numo9.documents.formatting import NBSP, format_money
from numo9.documents.pdf import render_html, render_pdf
from numo9.i18n.locale import normalise_locale

from .stub_data import StubData

TEMPLATE = "payroll/stub.html"
MARGIN_INCHES = 0.75
DEFAULT_LANGUAGE = "en-ca"


@dataclass(frozen=True)
class RenderedStub:
    pdf: bytes
    html: str
    file_name: str


def language_of(data: StubData, language: str | None = None) -> str:
    return normalise_locale(language or data.employee.language) or DEFAULT_LANGUAGE


def number(value: Decimal | None, language: str) -> str:
    """``2,615.38`` (en-CA) / ``2 615,38`` (fr-CA); empty for None."""
    if value is None:
        return ""
    text = f"{Decimal(value):,.2f}"
    if language == "fr-ca":
        return text.replace(",", NBSP).replace(".", ",")
    return text


def _province(code: str) -> str:
    from numo9.orgsettings.validators import Province

    try:
        return str(Province(code).label)
    except ValueError:
        return code


def _rows(rows: list[Any], language: str) -> list[SimpleNamespace]:
    return [
        SimpleNamespace(
            label=row.label,
            quantity=number(row.quantity, language) if row.quantity is not None else "",
            rate=number(row.rate, language) if row.rate is not None else "",
            current=number(row.current, language),
            ytd=number(row.ytd, language),
        )
        for row in rows
    ]


def stub_context(
    data: StubData,
    language: str,
    *,
    version: int = 1,
    replaces: int | None = None,
    reason: str = "",
) -> dict[str, Any]:
    """One stub's template values, in ``language``."""
    from django.utils.translation import gettext as _

    with translation.override(language):
        sections = [
            SimpleNamespace(
                key=section.key,
                title=section.title,
                rows=_rows(section.rows, language),
                current=number(section.current, language),
                ytd=number(section.ytd, language),
            )
            for section in data.sections
        ]
        employer_section = next((s for s in sections if s.key == "employer"), None)
        meta = [
            _("Employee no. %(number)s") % {"number": data.employee.number}
            if data.employee.number
            else "",
            data.employee.department,
        ]
        vacation = data.vacation
        return {
            "anchor": f"{data.line_id}",
            "employer": data.employer,
            "employer_address": " · ".join(data.employer.address),
            "run_number": data.run_number,
            "version": version,
            "reissue": replaces is not None,
            "replaces": replaces,
            "reason": reason,
            "employee": data.employee,
            "employee_meta": " · ".join(part for part in meta if part),
            "period_start": data.period_start,
            "period_end": data.period_end,
            "pay_date": data.pay_date,
            "province": _province(data.province) if data.province else "",
            "sections": [s for s in sections if s.key != "employer"],
            "employer_section": employer_section,
            "gross": number(data.gross, language),
            "gross_ytd": number(data.gross_ytd, language),
            "net": format_money(data.net, language),
            "net_ytd": format_money(data.net_ytd, language),
            "pay_method": data.pay_method,
            "deposit_account": data.deposit_account,
            "vacation": (
                SimpleNamespace(
                    days=number(vacation.days, language),
                    hours=number(vacation.hours, language),
                    amount=(
                        format_money(vacation.amount, language)
                        if vacation.amount is not None
                        else None
                    ),
                    accrued_amount=(
                        format_money(vacation.accrued_amount, language)
                        if vacation.accrued_amount is not None
                        else None
                    ),
                )
                if vacation is not None
                else None
            ),
            "footer": f"{data.employer.name} · {_('Pay stub')} {data.run_number} · "
            f"{data.employee.name}",
        }


def _document(contexts: list[dict[str, Any]], organisation: Any, language: str) -> dict[str, Any]:
    from django.utils.translation import gettext as _

    from numo9.hrdocs.pdf import branding, css_string

    with translation.override(language):
        first = contexts[0]
        footer = first["footer"] if len(contexts) == 1 else first["employer"].name
        return {
            "stubs": contexts,
            "accent": branding(organisation)["accent"],
            "footer_css": css_string(footer),
            "title": f"{_('Pay stub')} {first['run_number']} — {first['employee'].name}",
            "organisation": organisation,
        }


def file_name(data: StubData, version: int = 1) -> str:
    name = "".join(ch if ch.isalnum() else "-" for ch in data.employee.name).strip("-")
    return f"Pay-stub-{data.run_number}-{name or data.line_id}-v{version}.pdf"


def render_stub_pdf(
    data: StubData,
    organisation: Any,
    *,
    language: str | None = None,
    version: int = 1,
    replaces: int | None = None,
    reason: str = "",
) -> RenderedStub:
    """One stub (module docstring)."""
    language = language_of(data, language)
    context = stub_context(data, language, version=version, replaces=replaces, reason=reason)
    document = _document([context], organisation, language)
    pdf = render_pdf(TEMPLATE, document, locale=language)
    html = render_html(TEMPLATE, document, locale=language)
    return RenderedStub(pdf, html, file_name(data, version))


def render_stubs_pdf(
    stubs: list[StubData], organisation: Any, *, language: str = DEFAULT_LANGUAGE
) -> bytes:
    """Several stubs in one file, one per page, in ``language`` (printing a run)."""
    if not stubs:
        raise ValueError("No stub to print.")
    contexts = [stub_context(data, language) for data in stubs]
    return render_pdf(TEMPLATE, _document(contexts, organisation, language), locale=language)


__all__ = [
    "MARGIN_INCHES",
    "RenderedStub",
    "file_name",
    "language_of",
    "number",
    "render_stub_pdf",
    "render_stubs_pdf",
    "stub_context",
]
