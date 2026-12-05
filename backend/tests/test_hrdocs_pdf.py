"""M-05-T04 — HR letter PDF (WeasyPrint through the A-10 pipeline): Letter, 0.75 in margins,
organisation branding.

Acceptance: the snapshot matches. Also: Letter page size, every text inside the 0.75 in margins,
letterhead with the organisation's accent colour, name and address, a data: logo drawn and a
remote logo never fetched, the footer name can't break out of the CSS string, French letter,
the preview's sample employee.
"""

from __future__ import annotations

import datetime as dt
import io
import os
import re
from pathlib import Path
from typing import Any

import pypdf
import pytest

from numo9.documents.pdf import LETTER_POINTS
from numo9.hrdocs import pdf as letter_pdf
from numo9.hrdocs.merge import MergeContext
from numo9.hrdocs.models import LetterTemplate
from numo9.hrdocs.pdf import MARGIN_INCHES, css_string, letter_html, render_letter_pdf
from numo9.hrdocs.seed import ensure_builtin_templates
from numo9.notifications.models import OrganisationBranding
from numo9.tenancy.context import org_context
from tests.hrdocs_helpers import employer, staff

pytestmark = pytest.mark.django_db
SNAPSHOT = Path(__file__).parent / "snapshots" / "hr_letter_pdf.txt"
TODAY = dt.date(2026, 12, 5)
INPUTS = {
    "salary.annual": "65000",
    "salary.pay_frequency": "biweekly",
    "dates.effective": "2027-01-04",
    "letter.signatory_name": "Dana Lee",
    "letter.signatory_title": "Owner",
}
PIXEL = (
    "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
    "+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = employer()
    people = staff(org)
    ensure_builtin_templates(org)
    with org_context(org):
        offer = LetterTemplate.objects.get(key="employment_offer", language="en-ca")
        OrganisationBranding.objects.create(organisation=org, colour="#0B6E4F")
    return {"org": org, "offer": offer, **people}


def context(ctx: dict[str, Any], **extra: Any) -> MergeContext:
    return MergeContext(ctx["org"], ctx["worker"], inputs=dict(INPUTS), today=TODAY, **extra)


def text_of(pdf: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    raw = "\n".join(page.extract_text() for page in reader.pages)
    return "\n".join(
        line.rstrip() for line in re.sub(r"[ \t]+", " ", raw).splitlines() if line.strip()
    )


def squeezed(text: str) -> str:
    return re.sub(r"\s+", "", text.replace("\xa0", " "))


def origins(page: pypdf.PageObject) -> list[tuple[float, float, str]]:
    found: list[tuple[float, float, str]] = []

    def visit(text: str, cm: list[float], tm: list[float], *_: object) -> None:
        if text.strip():
            found.append((tm[4] * cm[0] + cm[4], tm[5] * cm[3] + cm[5], text.strip()))

    page.extract_text(visitor_text=visit)
    return found


@pytest.mark.gap("gap-43")
def test_letter_pdf_matches_the_snapshot(ctx: dict[str, Any]) -> None:
    rendered = render_letter_pdf(ctx["offer"], context(ctx))
    reader = pypdf.PdfReader(io.BytesIO(rendered.pdf))
    assert len(reader.pages) == 1
    page = reader.pages[0]
    assert (float(page.mediabox.width), float(page.mediabox.height)) == LETTER_POINTS
    margin = MARGIN_INCHES * 72
    width, height = LETTER_POINTS
    points = origins(page)
    footer = {text for _, y, text in points if y < margin}  # the @page bottom margin boxes
    assert footer <= {"Maple & Pine Supply Co. Ltd.", "Page 1 of 1"} and footer
    for x, y, text in points:
        assert margin - 0.5 <= x <= width - margin, text
        assert y <= height - margin, text
    assert min(x for x, _, _ in points) == pytest.approx(margin, abs=2)  # 0.75 in, not 1 in
    text = text_of(rendered.pdf)
    for expected in (
        "Maple & Pine Supply Co.",
        "Maple & Pine Supply Co. Ltd.",
        "200 Bay St",
        "Maya Chen",
        "Dear Maya,",
        "Warehouse Lead",
        "Omar Haddad",
        "4 Jan 2027",
        "$65,000.00",
        "every two weeks",
        "Ontario",
        "Page 1 of 1",
    ):
        assert squeezed(expected) in squeezed(text), expected
    assert rendered.subject == "Offer of employment — Maple & Pine Supply Co."
    assert "border-block-end: 2pt solid #0B6E4F" in rendered.html  # the organisation's accent
    if os.environ.get("NUMO9_UPDATE_SNAPSHOTS") or not SNAPSHOT.exists():
        SNAPSHOT.write_text(text + "\n", encoding="utf-8")
    assert squeezed(text) == squeezed(SNAPSHOT.read_text(encoding="utf-8"))


def test_branding_logo_and_accent(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    with org_context(ctx["org"]):
        row = OrganisationBranding.objects.get()
        row.logo_url = "https://cdn.example.com/logo.png"
        row.save()
    brand = letter_pdf.branding(ctx["org"])
    assert brand == {"accent": "#0B6E4F", "logo": ""}  # a remote logo is never fetched
    html = letter_html(ctx["offer"], context(ctx))
    assert "<img" not in html and '<div class="org-name">Maple &amp; Pine Supply Co.</div>' in html
    monkeypatch.setattr(letter_pdf, "branding", lambda org: {"accent": "#111111", "logo": PIXEL})
    html = letter_html(ctx["offer"], context(ctx))
    assert f'<img src="{PIXEL}"' in html
    assert render_letter_pdf(ctx["offer"], context(ctx)).pdf.startswith(b"%PDF")
    other = employer("No Brand Ltd.")
    assert letter_pdf.branding(other)["accent"] == "#111111"


def test_footer_name_cannot_break_out_of_css() -> None:
    assert (
        css_string('A "B" \\ </style><script>')
        == '"A \\"B\\" \\\\ \\3c /style\\3e \\3c script\\3e "'
    )


def test_french_letter(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        french = LetterTemplate(
            organisation=ctx["org"],
            key="employment_offer",
            letter_type="employment_offer",
            language="fr-ca",
            name="Offre d’emploi",
            subject="Offre d’emploi",
            body="Bonjour {{ worker.first_name }},\n\nVotre salaire : {{ salary.annual }}, "
            "versé {{ salary.pay_frequency }}, dès le {{ dates.effective }}.",
        )
        french.save()
    text = text_of(render_letter_pdf(french, context(ctx, language="fr-ca")).pdf)
    assert "Bonjour Maya," in text
    assert squeezed("65 000,00 $, versé toutes les deux semaines, dès le 4 janv. 2027") in squeezed(
        text
    )
    assert "Page 1 de 1" in text


def test_sample_context_for_the_preview(ctx: dict[str, Any]) -> None:
    sample = letter_pdf.sample_context(ctx["org"])
    html = letter_html(ctx["offer"], sample)
    for expected in ("Maya Chen", "Warehouse Lead", "Omar Haddad", "$65,000.00", "4 Jan 2027"):
        assert expected in html, expected
