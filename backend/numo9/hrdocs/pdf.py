"""HR letter PDF (M-05-T04) — WeasyPrint through the A-10 document pipeline.

``render_letter_pdf(template, context)`` resolves the template's merge tags for the context
(``numo9.hrdocs.merge``), renders ``hrdocs/letter.html`` with ``numo9.documents.pdf.render_pdf``
(locale, demo watermark hook, ``data:``-only URL fetcher — a document never reaches the network)
and returns ``RenderedLetter(pdf, subject, html, values)``.

Page: Letter 8.5 × 11 in with **0.75 in margins** (the M-05 card; gap-43 — the A-10 baseline's
1 in suits invoices, letters use the narrower inch margin), footer with the organisation's name and
page numbers. Branding: the organisation's email-branding accent colour (A-07-T04, black when
none or invalid) and its logo when it is a ``data:image/…`` URI (a remote logo URL is never
fetched — the letterhead falls back to the organisation's name), legal name, address, telephone
and email from organisation settings (A-05).

``sample_context(organisation)`` — the preview's sample employee (Maya Chen, Toronto) when the
editor has no real one (M-05-T08).
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from django.utils.safestring import mark_safe

from numo9.documents.pdf import render_html as render_document_html
from numo9.documents.pdf import render_pdf

from .merge import MergeContext, render_html, render_text, resolve, tags_in
from .models import LetterTemplate

TEMPLATE = "hrdocs/letter.html"
MARGIN_INCHES = 0.75
DEFAULT_ACCENT = "#111111"
COLOUR = re.compile(r"^#[0-9A-Fa-f]{6}$")
DATA_IMAGE = re.compile(r"^data:image/(png|jpeg|gif|svg\+xml|webp);base64,[A-Za-z0-9+/=\s]+$")


@dataclass(frozen=True)
class RenderedLetter:
    pdf: bytes
    subject: str
    html: str
    values: dict[str, str | None]


def css_string(text: str) -> str:
    """A CSS string literal of ``text`` that can't end the string or the ``<style>`` element."""
    escaped = (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", " ")
        .replace("<", "\\3c ")
        .replace(">", "\\3e ")
    )
    return mark_safe(f'"{escaped}"')  # noqa: S308 — every special character escaped above


def branding(organisation: Any) -> dict[str, str]:
    """Accent colour and ``data:`` logo of the organisation (or its practice's) branding."""
    from numo9.notifications.models import OrganisationBranding

    row = OrganisationBranding._base_manager.filter(
        organisation=organisation, deleted_at__isnull=True
    ).first()
    colour = getattr(row, "colour", "") or ""
    logo = getattr(row, "logo_url", "") or ""
    return {
        "accent": colour if COLOUR.match(colour) else DEFAULT_ACCENT,
        "logo": logo if DATA_IMAGE.match(logo) else "",
    }


def _context(template: LetterTemplate, context: MergeContext) -> dict[str, Any]:
    keys = set(tags_in(template.body)) | set(tags_in(template.subject))
    org_keys = ("org.legal_name", "org.display_name", "org.address", "org.city_line")
    values = resolve(context, keys | set(org_keys) | {"org.phone", "org.email"})
    brand = branding(context.organisation)
    name = values["org.display_name"] or values["org.legal_name"] or context.organisation.name
    return {
        "values": values,
        "title": render_text(template.subject, values) or template.name,
        "subject": render_text(template.subject, values),
        "body": render_html(template.body, values),
        "accent": brand["accent"],
        "logo": brand["logo"],
        "footer_css": css_string(values["org.legal_name"] or name),
        "org": SimpleNamespace(
            name=name,
            legal_name=values["org.legal_name"] or name,
            address=values["org.address"] or "",
            city_line=values["org.city_line"] or "",
            phone=values["org.phone"] or "",
            email=values["org.email"] or "",
        ),
        "organisation": context.organisation,
    }


def letter_html(template: LetterTemplate, context: MergeContext) -> str:
    """The letter's HTML (what the live preview shows), without making the PDF."""
    return render_document_html(TEMPLATE, _context(template, context), locale=context.language)


def render_letter_pdf(template: LetterTemplate, context: MergeContext) -> RenderedLetter:
    data = _context(template, context)
    pdf = render_pdf(TEMPLATE, data, locale=context.language)
    html = render_document_html(TEMPLATE, data, locale=context.language)
    return RenderedLetter(pdf, data["subject"], html, data["values"])


def sample_context(organisation: Any, language: str = "en-ca", user: Any = None) -> MergeContext:
    """A context whose worker, position and pay are the Canadian sample (preview only)."""

    sample = SimpleNamespace(
        pk=None,
        preferred_name="",
        legal_first_name="Maya",
        legal_last_name="Chen",
        legal_name="Maya Chen",
        employee_number="E-0001",
        email="maya.chen@example.ca",
        address_line1="88 Queen St W",
        address_line2="",
        city="Toronto",
        province="ON",
        postal_code="M5H 2N2",
        province_of_employment="ON",
        hire_date=dt.date(2026, 1, 5),
        termination_date=None,
    )
    ctx = MergeContext(
        organisation,
        None,
        language=language,
        user=user,
        inputs={
            "salary.annual": "65000",
            "salary.hourly": "31.25",
            "salary.pay_frequency": "biweekly",
            "dates.effective": "2027-01-04",
            "dates.last_day": "2027-01-29",
            "letter.signatory_title": "Owner",
        },
    )
    ctx.worker = sample
    manager = SimpleNamespace(legal_name="Omar Haddad")
    ctx._cache["assignment"] = SimpleNamespace(
        position=SimpleNamespace(
            title="Warehouse Lead", department=SimpleNamespace(name="Operations")
        ),
        manager=manager,
        manager_id=1,
    )
    ctx._cache["manager_title"] = "Operations Manager"
    ctx._cache["pay"] = None
    return ctx
