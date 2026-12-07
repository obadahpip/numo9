"""X-02-T26 — PDF template i18n framework on the WeasyPrint pipeline (A-10-T16).

Acceptance: a sample PDF renders accents, « », and no-break spaces correctly (pdfplumber text
check). Also: ``<html lang>`` is the BCP 47 tag, the fonts are embedded, French text is
hyphenated in French, and the Babel filters (money, date_long, percent, quoted).
"""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pdfplumber
import pypdf
import pytest
from django.template import Context, Template

from numo9.documents.pdf import LETTER_POINTS, language_tag, render_html, render_pdf
from numo9.documents.sample_data import sample_context

NBSP = " "


def _french_sample() -> dict[str, Any]:
    context: dict[str, Any] = sample_context()
    context["lines"][0]["description"] = "Révision « été » — façade, août, Noël"
    return context


def test_html_lang_is_the_bcp47_tag() -> None:
    assert language_tag("fr-ca") == "fr-CA" and language_tag("en-ca") == "en-CA"
    html = render_html("documents/sample.html", sample_context(), locale="fr-ca")
    assert '<html lang="fr-CA">' in html
    assert "hyphens: auto" in html


@pytest.mark.parametrize(
    ("template", "locale", "expected"),
    [
        ("{{ day|date_long:'fr-ca' }}", "fr-ca", "7 novembre 2026"),
        ("{{ day|date_long:'en-ca' }}", "en-ca", "November 7, 2026"),
        ("{{ day|docdate:'fr-ca' }}", "fr-ca", "7 nov. 2026"),
        ("{{ amount|money:'fr-ca' }}", "fr-ca", f"1{NBSP}234,56{NBSP}$"),
        ("{{ amount|money:'en-ca' }}", "en-ca", "$1,234.56"),
        ("{{ rate|percent:'fr-ca' }}", "fr-ca", f"13{NBSP}%"),
        ("{{ word|quoted:'fr-ca' }}", "fr-ca", f"«{NBSP}Soumission{NBSP}»"),
        ("{{ word|quoted:'en-ca' }}", "en-ca", "“Soumission”"),
    ],
)
def test_babel_filters(template: str, locale: str, expected: str) -> None:
    rendered = Template("{% load documents %}" + template).render(
        Context(
            {
                "day": dt.date(2026, 11, 7),
                "amount": Decimal("1234.56"),
                "rate": Decimal("13"),
                "word": "Soumission",
            }
        )
    )
    assert rendered == expected


def test_french_pdf_text_keeps_accents_guillemets_and_no_break_spaces() -> None:
    pdf = render_pdf("documents/sample.html", _french_sample(), locale="fr-ca")
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        page = document.pages[0]
        assert (page.width, page.height) == LETTER_POINTS
        text = page.extract_text()
    assert "Révision « été » — façade, août, Noël" in text.replace(NBSP, " ")
    # Amounts stay whole on their line: "1 342,00 $" never splits at its spaces.
    lines = [line.replace(NBSP, " ") for line in text.splitlines()]
    assert any("1 412,50 $" in line for line in lines), lines
    assert "Total ($ CA)" in text.replace(NBSP, " ") or "Total (CAD)" in text


def test_fonts_are_embedded() -> None:
    pdf = render_pdf("documents/sample.html", _french_sample(), locale="fr-ca")
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    resources: Any = reader.pages[0]["/Resources"]
    fonts = resources["/Font"]
    assert fonts
    for ref in fonts.values():
        font = ref.get_object()
        descendants = font.get("/DescendantFonts")
        descriptor = (
            descendants[0].get_object()["/FontDescriptor"]
            if descendants
            else font["/FontDescriptor"]
        )
        descriptor = descriptor.get_object()
        assert any(key in descriptor for key in ("/FontFile", "/FontFile2", "/FontFile3"))


def test_french_prose_is_hyphenated_in_french() -> None:
    from weasyprint import HTML

    word = "anticonstitutionnellement " * 6
    html = (
        '<html lang="fr-CA"><body style="font: 12pt DejaVu Sans">'
        f'<p style="width: 1.1in; hyphens: auto">{word}</p></body></html>'
    )
    pdf = HTML(string=html).write_pdf()
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        text = document.pages[0].extract_text()
    assert any(line.endswith(("-", "‐")) for line in text.splitlines()), text
