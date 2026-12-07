"""Human-readable year-end documents (X-02-T34): the cover letter that goes with a slip, the
T4 / T4A / T5 Summaries and the RL-1 Summary as PDFs, in English or French.

The filed XML (``xmlwriter.build_return``) is language-neutral and never touched here: it
carries codes and amounts only, so it is byte-identical whatever the interface or document
language (tested). These PDFs are for people:

- ``render_cover_letter_pdf(slip, language=None)`` — the letter that goes with an employee's or
  recipient's copy (``yearend/cover_letter.html``): what the slip is, the tax year, the boxes
  that matter most, where it was filed; in the holder's language (``pdf.language_for``);
- ``render_summary_pdf(slip_year, slip_type, language)`` — the Summary's lines with their CRA
  line numbers and names (T4: 14, 16, 16A, 18, 20, 22, 52, 88, 27, 27A, 19, 80, 82, 84/86;
  T4A: 016…048, 088, 101, 082, 084/086; T5: the boxes and 21) — « Sommaire T4 » in French;
- ``render_rl1_summary_pdf(organisation, tax_year)`` — the totals of the RL-1 boxes with Revenu
  Québec's French box titles; the RL-1 is French by nature, so it prints with French labels in
  both locales (Phase 6 §1.4 assumption 5), the English title in brackets for an English UI.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.utils import translation
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.documents.pdf import render_pdf
from numo9.tenancy.context import org_context

from . import boxes as box_catalogue
from .models import Slip, SlipType, SlipYear
from .pdf import language_for, titles

COVER_TEMPLATE = "yearend/cover_letter.html"
SUMMARY_TEMPLATE = "yearend/summary.html"
RL1_TEMPLATE = "yearend/rl1_summary.html"

#: Summary lines that are not slip boxes, by slip type (CRA RC4120 / RC4157 / T4015 wording).
SUMMARY_LINE_LABELS: dict[str, dict[str, Any]] = {
    SlipType.T4: {
        "88": gettext_lazy("Total number of T4 slips filed"),
        "employer_cpp": gettext_lazy("Employer's CPP contributions"),
        "employer_cpp2": gettext_lazy("Employer's second CPP contributions"),
        "employer_ei": gettext_lazy("Employer's EI premiums"),
        "80": gettext_lazy("Total deductions reported"),
        "82": gettext_lazy("Minus: remittances"),
        "84": gettext_lazy("Overpayment"),
        "86": gettext_lazy("Balance due"),
    },
    SlipType.T4A: {
        "088": gettext_lazy("Total number of T4A slips filed"),
        "101": gettext_lazy("Other information amounts not reported in another box"),
        "082": gettext_lazy("Minus: remittances"),
        "084": gettext_lazy("Overpayment"),
        "086": gettext_lazy("Balance due"),
    },
    SlipType.T5: {"21": gettext_lazy("Total number of T5 slips filed")},
}
#: The CRA line number printed for the T4 employer contributions.
LINE_NUMBERS = {"employer_cpp": "27", "employer_cpp2": "27A", "employer_ei": "19"}


def summary_titles() -> dict[str, str]:
    return {
        SlipType.T4: _("T4 Summary"),
        SlipType.T4A: _("T4A Summary"),
        SlipType.T5: _("T5 Summary"),
    }


def _issuer(organisation: Any) -> dict[str, Any]:
    import datetime as dt

    from numo9.sales.pdf import _issuer as issuer_of

    return issuer_of(organisation, dt.date.today())


def summary_context(slip_year: SlipYear, slip_type: str) -> dict[str, Any]:
    """The Summary's printed lines (in the active language)."""
    from .summaries import compute_summary

    result = compute_summary(slip_year, slip_type)
    labels = SUMMARY_LINE_LABELS.get(slip_type, {})
    rows = []
    for code, value in result.lines.items():
        label = labels.get(code) or box_catalogue.label(slip_type, code)
        rows.append(
            {
                "line": LINE_NUMBERS.get(code, code),
                "label": str(label),
                "value": value,
                "is_count": isinstance(value, int),
            }
        )
    return {
        "issuer": _issuer(slip_year.organisation),
        "title": summary_titles()[slip_type],
        "tax_year": slip_year.tax_year,
        "rows": rows,
        "slip_count": result.slip_count,
        "remittances_missing": result.remittances is None and slip_type != SlipType.T5,
    }


def render_summary_pdf(slip_year: SlipYear, slip_type: str, language: str = "en-ca") -> bytes:
    with org_context(slip_year.organisation), translation.override(language):
        context = summary_context(slip_year, slip_type)
    return render_pdf(SUMMARY_TEMPLATE, context, locale=language)


def cover_letter_context(slip: Slip) -> dict[str, Any]:
    from .pdf import _holder

    holder = _holder(slip)
    main = box_catalogue.MAIN_BOXES.get(slip.slip_type, {})
    boxes = [
        {"box": code, "label": str(main[code]), "amount": box_catalogue.money(slip.boxes[code])}
        for code in main
        if code in (slip.boxes or {}) and box_catalogue.money(slip.boxes[code])
    ][:6]
    return {
        "issuer": _issuer(slip.organisation),
        "holder": holder,
        "slip_title": titles().get(slip.slip_type, slip.slip_type),
        "slip_type": slip.slip_type,
        "tax_year": slip.slip_year.tax_year,
        "boxes": boxes,
    }


def render_cover_letter_pdf(slip: Slip, language: str | None = None) -> bytes:
    language = language or language_for(slip)
    with org_context(slip.organisation), translation.override(language):
        context = cover_letter_context(slip)
    return render_pdf(COVER_TEMPLATE, context, locale=language)


def rl1_summary_context(organisation: Any, tax_year: int, language: str) -> dict[str, Any]:
    from .rl1 import box_title, rl1_export

    export = rl1_export(organisation, tax_year)
    totals = export.totals()
    return {
        "issuer": _issuer(organisation),
        "tax_year": tax_year,
        "count": len(export.rows),
        "rows": [
            {
                "box": box,
                "title_fr": box_title(box, "fr"),
                "title_en": box_title(box, "en") if not language.startswith("fr") else "",
                "amount": amount,
            }
            for box, amount in totals.items()
        ],
        "total": sum(totals.values(), Decimal("0")),
    }


def render_rl1_summary_pdf(organisation: Any, tax_year: int, language: str = "fr-ca") -> bytes:
    """RL-1 Summary totals; French labels in both locales (the English title added in brackets
    for an English UI)."""
    with org_context(organisation), translation.override(language):
        context = rl1_summary_context(organisation, tax_year, language)
    return render_pdf(RL1_TEMPLATE, context, locale=language)
