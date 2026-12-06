"""Slip PDFs — the employee / recipient copies (N-08-T17), WeasyPrint through the A-10 document
pipeline like the HR letters (M-05-T04).

``render_slip_pdf(slip, language=None)`` renders ``yearend/slip.html`` with
``numo9.documents.pdf.render_pdf`` (locale, demo watermark hook, ``data:``-only URL fetcher) and
returns ``RenderedSlip(pdf, html, file_name)``; ``render_slips_pdf(slips)`` puts several copies in
one file (one slip per page) for printing.

- **Page**: Letter 8.5 × 11 in, 0.75 in margins (the M-05 letter geometry), footer with the
  organisation's name and page numbers; the organisation's accent colour (A-07 branding).
- **Language**: English or French — every text is a translation key (gettext msgids, fr_CA
  translated: slip titles "État de la rémunération payée"…, box names from the box catalogue),
  amounts and dates formatted for the locale; by default the holder's language (worker, else
  the transmitter's filing language).
- **Content**: slip type, title, tax year, report type (original / amended / cancelled) and "copy
  for the employee / recipient"; the payer (legal name, address, account number); the holder
  (name, address, the **SIN truncated** to its last three digits — the CRA lets employers
  truncate the SIN on the copies given to individuals; the filed XML carries it in full); T4
  province of employment (box 10), employment code (29), exemptions (28), RPP number (50),
  dental benefits code (45); every box with its number, name and amount; "other information"
  codes in their own table; an amended / cancelled slip says which slip it replaces and why.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from django.utils import translation
from django.utils.translation import gettext as _
from django.utils.translation import pgettext

from numo9.documents.pdf import render_html, render_pdf
from numo9.tenancy.context import org_context

from . import boxes as box_catalogue
from .models import ReportType, Slip, SlipType
from .xmlwriter import filer, holder_name

TEMPLATE = "yearend/slip.html"
MARGIN_INCHES = 0.75


@dataclass(frozen=True)
class RenderedSlip:
    pdf: bytes
    html: str
    file_name: str


def titles() -> dict[str, str]:
    return {
        SlipType.T4: _("Statement of Remuneration Paid"),
        SlipType.T4A: _("Statement of Pension, Retirement, Annuity, and Other Income"),
        SlipType.T5: _("Statement of Investment Income"),
    }


def report_type_labels() -> dict[str, str]:
    return {
        ReportType.ORIGINAL: pgettext("slip report type", "Original"),
        ReportType.AMENDED: pgettext("slip report type", "Amended"),
        ReportType.CANCELLED: pgettext("slip report type", "Cancelled"),
    }


def language_for(slip: Slip) -> str:
    worker: Any = slip.worker
    if worker is not None and worker.language:
        return str(worker.language)
    from .transmitter import transmitter_for

    with org_context(slip.organisation):
        return "fr-ca" if transmitter_for(slip.organisation).language == "F" else "en-ca"


def masked_sin(sin: str) -> str:
    digits = "".join(ch for ch in sin or "" if ch.isdigit())
    return f"*** *** {digits[-3:]}" if len(digits) == 9 else ""


def _holder(slip: Slip) -> SimpleNamespace:
    worker: Any = slip.worker
    recipient: Any = slip.recipient
    contact: Any = slip.contact
    if worker is not None:
        sin = worker.sin
        lines = [worker.address_line1, worker.address_line2]
        city = f"{worker.city} {worker.province or ''} {worker.postal_code}"
    elif recipient is not None:
        sin = recipient.sin
        lines = [recipient.address_line1, recipient.address_line2]
        city = f"{recipient.city} {recipient.province} {recipient.postal_code}"
    else:
        sin = ""
        address = contact.addresses.filter(deleted_at__isnull=True).order_by("kind", "pk").first()
        lines = [address.line1, address.line2] if address is not None else []
        city = (
            f"{address.city} {address.province or ''} {address.postal_code}"
            if address is not None
            else ""
        )
    return SimpleNamespace(
        name=holder_name(slip),
        address=[line for line in lines if line]
        + ([" ".join(city.split())] if city.strip() else []),
        sin=masked_sin(sin),
        employee_number=getattr(worker, "employee_number", "") if worker is not None else "",
    )


def _boxes(slip: Slip) -> tuple[list[SimpleNamespace], list[SimpleNamespace]]:
    amounts = slip.amounts()
    if slip.report_type == ReportType.CANCELLED and not amounts and slip.replaces_id:
        replaced: Any = slip.replaces
        amounts = replaced.amounts()
    main = box_catalogue.MAIN_BOXES[slip.slip_type]
    rows = [
        SimpleNamespace(code=code, label=box_catalogue.label(slip.slip_type, code), amount=value)
        for code, value in amounts.items()
    ]
    return [r for r in rows if r.code in main], [r for r in rows if r.code not in main]


def _details(slip: Slip) -> list[SimpleNamespace]:
    details = slip.details or {}
    found: list[SimpleNamespace] = []
    if slip.slip_type == SlipType.T4:
        found.append(
            SimpleNamespace(code="10", label=_("Province of employment"), value=slip.province)
        )
        exempt = [
            label
            for key, label in (
                ("exempt_cpp_qpp", _("CPP/QPP")),
                ("exempt_ei", _("EI")),
                ("exempt_ppip", _("PPIP")),
            )
            if details.get(key)
        ]
        if exempt:
            found.append(SimpleNamespace(code="28", label=_("Exempt"), value=", ".join(exempt)))
        for code, key, label in (
            ("29", "employment_code", _("Employment code")),
            ("45", "dental_benefit_code", _("Employer-offered dental benefits")),
            ("50", "rpp_number", _("RPP or DPSP registration number")),
        ):
            if details.get(key):
                found.append(SimpleNamespace(code=code, label=label, value=str(details[key])))
    elif slip.slip_type == SlipType.T5 and details.get("recipient_type"):
        from .models import T5RecipientType

        found.append(
            SimpleNamespace(
                code="23",
                label=_("Recipient type"),
                value=str(T5RecipientType(details["recipient_type"]).label),
            )
        )
    return found


def slip_context(slip: Slip, language: str) -> dict[str, Any]:
    from numo9.hrdocs.pdf import branding, css_string

    organisation = slip.organisation
    with org_context(organisation), translation.override(language):
        payer = filer(slip.slip_year, slip.slip_type)
        main, other = _boxes(slip)
        replaced: Any = slip.replaces
        holder_label = (
            _("Copy for the employee")
            if slip.slip_type == SlipType.T4
            else _("Copy for the recipient")
        )
        return {
            "title": f"{SlipType(slip.slip_type).label} — {titles()[slip.slip_type]}",
            "slip_type": SlipType(slip.slip_type).label,
            "slip_title": titles()[slip.slip_type],
            "tax_year": slip.slip_year.tax_year,
            "report_type": report_type_labels()[slip.report_type],
            "amended": slip.report_type != ReportType.ORIGINAL,
            "replaces_date": replaced.created_at.date() if replaced is not None else None,
            "reason": slip.reason,
            "copy_label": holder_label,
            "payer": payer,
            "payer_city": " ".join(f"{payer.city} {payer.province} {payer.postal_code}".split()),
            "holder": _holder(slip),
            "details": _details(slip),
            "boxes": main,
            "other": other,
            "accent": branding(organisation)["accent"],
            "footer_css": css_string(payer.name),
            "organisation": organisation,
        }


def file_name(slip: Slip) -> str:
    name = "".join(ch if ch.isalnum() else "-" for ch in holder_name(slip)).strip("-")
    return f"{slip.slip_type.upper()}-{slip.slip_year.tax_year}-{name or slip.public_id}.pdf"


def render_slip_pdf(slip: Slip, language: str | None = None) -> RenderedSlip:
    """One slip's copy (module docstring)."""
    language = language or language_for(slip)
    context = slip_context(slip, language)
    data: dict[str, Any] = {
        "slips": [context],
        "accent": context["accent"],
        "footer_css": context["footer_css"],
        "title": context["title"],
    }
    pdf = render_pdf(TEMPLATE, data, locale=language)
    html = render_html(TEMPLATE, data, locale=language)
    return RenderedSlip(pdf, html, file_name(slip))


def render_slips_pdf(slips: list[Slip], language: str = "en-ca") -> bytes:
    """Several copies in one file, one slip per page."""
    if not slips:
        raise ValueError("No slip to print.")
    contexts = [slip_context(s, language) for s in slips]
    data = {
        "slips": contexts,
        "accent": contexts[0]["accent"],
        "footer_css": contexts[0]["footer_css"],
        "title": contexts[0]["title"],
    }
    return render_pdf(TEMPLATE, data, locale=language)
