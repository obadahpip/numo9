"""FN-02-T19 — schedule PDF (WeasyPrint): Letter pages with one-inch margins (the A-10-T16
baseline), headed by the organisation's printed name; the summary and every payment are the
schedule's numbers; the text matches the snapshot (``tests/snapshots/loan_schedule_pdf.txt``;
``NUMO9_UPDATE_SNAPSHOTS=1`` rewrites it)."""

from __future__ import annotations

import datetime as dt
import io
import os
import re
from pathlib import Path
from typing import Any

import pypdf
import pytest

from numo9.documents.pdf import LETTER_POINTS, MARGIN_INCHES, render_html
from numo9.finance.disbursement import disburse
from numo9.finance.schedule_api import schedule_payload
from numo9.finance.schedule_export import pdf_context, write_pdf
from numo9.finance.status import activate
from numo9.orgsettings.service import get_settings
from numo9.tenancy.context import org_context
from tests.finance_helpers import car_loan, chart_org

pytestmark = pytest.mark.django_db
SNAPSHOT = Path(__file__).parent / "snapshots" / "loan_schedule_pdf.txt"
AS_OF = dt.date(2027, 6, 15)
POINTS_PER_INCH = 72


@pytest.fixture
def pdf_and_payload() -> tuple[bytes, dict[str, Any], Any]:
    org = chart_org("Maple & Pine Supply Co.")
    with org_context(org):
        settings = get_settings(org)
        settings.legal_name = "Maple & Pine Supply Co."
        settings.mailing_line1 = "48 Wellington Street East"
        settings.mailing_city, settings.mailing_province = "Toronto", "ON"
        settings.mailing_postal_code = "M5E 1C7"
        settings.save()
    loan = activate(disburse(car_loan(org)))
    payload = schedule_payload(loan, AS_OF)
    return write_pdf(loan, payload, "en-ca"), payload, loan


def text_of(pdf: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    return "\n".join(page.extract_text() for page in reader.pages)


def normalised(text: str) -> str:
    return "\n".join(
        line.rstrip() for line in re.sub(r"[ \t]+", " ", text).splitlines() if line.strip()
    )


def squeezed(text: str) -> str:
    return re.sub(r"\s+", "", text.replace("\xa0", " "))


def test_letter_pages_with_inch_margins(pdf_and_payload: tuple[bytes, dict[str, Any], Any]) -> None:
    pdf, _, _ = pdf_and_payload
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    assert len(reader.pages) >= 2  # 60 payments run over to a second page
    width, height = LETTER_POINTS
    margin = MARGIN_INCHES * POINTS_PER_INCH
    for page in reader.pages:
        assert (float(page.mediabox.width), float(page.mediabox.height)) == LETTER_POINTS
        origins: list[tuple[float, float, str]] = []

        def visit(
            text: str,
            cm: list[float],
            tm: list[float],
            *_: object,
            found: list[tuple[float, float, str]] = origins,
        ) -> None:
            if text.strip():
                found.append((tm[4] * cm[0] + cm[4], tm[5] * cm[3] + cm[5], text.strip()))

        page.extract_text(visitor_text=visit)
        body = [o for o in origins if "Prepared with Numo9" not in o[2] and "Page" not in o[2]]
        assert body
        for x, y, text in body:
            assert margin - 0.5 <= x <= width - margin, text
            assert margin - 0.5 <= y <= height - margin, text


def test_organisation_header_summary_and_lines(
    pdf_and_payload: tuple[bytes, dict[str, Any], Any],
) -> None:
    pdf, payload, loan = pdf_and_payload
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    first = normalised(reader.pages[0].extract_text())
    # the brand header carries the organisation's printed (legal) name, above the title
    lines = first.splitlines()
    assert lines.index("Maple & Pine Supply Co.") < lines.index("Amortization schedule")
    text = normalised(text_of(pdf))
    for expected in (
        "Vehicle loan — RBC Royal Bank",
        "6.99 %",
        "Initial schedule",
        "$692.88",  # payment tile
        "$6,572.56",  # total interest
        "$41,572.56",  # total cost
        "1 Nov 2031",  # payoff date
        "203.88",  # payment 1's interest
        "692.64",  # the final payment
    ):
        assert expected in text, expected
    # every payment of the schedule is in the PDF, numbered 1 … 60
    assert len(payload["lines"]) == 60
    numbers = re.findall(r"^(\d+) \d{1,2} \w{3} \d{4} \$", text, flags=re.MULTILINE)
    assert [int(n) for n in numbers] == list(range(1, 61))
    html = render_html("finance/loan_schedule.html", pdf_context(loan, payload, "en-ca"))
    assert "margin: 1in;" in html and "size: letter;" in html


def test_pdf_matches_the_snapshot(pdf_and_payload: tuple[bytes, dict[str, Any], Any]) -> None:
    pdf, _, _ = pdf_and_payload
    text = normalised(text_of(pdf))
    if os.environ.get("NUMO9_UPDATE_SNAPSHOTS") or not SNAPSHOT.exists():
        SNAPSHOT.write_text(text + "\n", encoding="utf-8")
    # Compared without whitespace: line breaks of text extraction depend on the fonts installed.
    assert squeezed(text) == squeezed(SNAPSHOT.read_text(encoding="utf-8"))


def test_french_pdf() -> None:
    org = chart_org("Érable et Pin ltée")
    loan = activate(disburse(car_loan(org)))
    pdf = write_pdf(loan, schedule_payload(loan, AS_OF), "fr-ca")
    text = normalised(text_of(pdf))
    assert "692,88" in text and "Érable et Pin ltée" in text
