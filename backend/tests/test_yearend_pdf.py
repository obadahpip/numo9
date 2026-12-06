"""N-08-T17 — slip PDFs (employee copies), EN / FR keys, Letter.

Acceptance: the snapshot matches. Also: Letter page, text inside the 0.75 in margins, the SIN
truncated, the boxes with their names and amounts, other information in its own table, the T4
details (province, dental code), French copy (translated titles, box names, amounts), the
holder's language by default, an amended slip's notice, T4A / T5 copies and several slips in one
file (one page each).
"""

from __future__ import annotations

import io
import os
import re
from pathlib import Path
from typing import Any

import pypdf
import pytest

from numo9.documents.pdf import LETTER_POINTS
from numo9.tenancy.context import org_context
from numo9.yearend.models import ReportType, SlipType
from numo9.yearend.pdf import MARGIN_INCHES, masked_sin, render_slip_pdf, render_slips_pdf
from tests.yearend_helpers import LUC_T4, MAYA_T4, T4_DETAILS, filing_org, slip

pytestmark = pytest.mark.django_db
SNAPSHOT = Path(__file__).parent / "snapshots" / "yearend_t4_slip_pdf.txt"


@pytest.fixture
def ctx() -> dict[str, Any]:
    data = filing_org()
    year = data["year"]
    data["t4"] = slip(
        year,
        slip_type=SlipType.T4,
        worker=data["maya"],
        province="ON",
        boxes=MAYA_T4,
        details=T4_DETAILS,
    )
    return data


def text_of(pdf: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    raw = "\n".join(page.extract_text() for page in reader.pages)
    return "\n".join(
        line.rstrip() for line in re.sub(r"[ \t]+", " ", raw).splitlines() if line.strip()
    )


def squeezed(text: str) -> str:
    return re.sub(r"\s+", "", text.replace("\xa0", " ").replace(" ", " "))


def origins(page: pypdf.PageObject) -> list[tuple[float, float, str]]:
    found: list[tuple[float, float, str]] = []

    def visit(text: str, cm: list[float], tm: list[float], *_: object) -> None:
        if text.strip():
            found.append((tm[4] * cm[0] + cm[4], tm[5] * cm[3] + cm[5], text.strip()))

    page.extract_text(visitor_text=visit)
    return found


def test_t4_copy_matches_the_snapshot(ctx: dict[str, Any]) -> None:
    rendered = render_slip_pdf(ctx["t4"])
    reader = pypdf.PdfReader(io.BytesIO(rendered.pdf))
    assert len(reader.pages) == 1
    page = reader.pages[0]
    assert (float(page.mediabox.width), float(page.mediabox.height)) == LETTER_POINTS
    margin = MARGIN_INCHES * 72
    width, height = LETTER_POINTS
    for x, y, text in origins(page):
        assert margin - 0.5 <= x <= width - margin, text
        assert y <= height - margin, text
    text = text_of(rendered.pdf)
    for expected in (
        "T4",
        "Statement of Remuneration Paid",
        "2026",
        "Original",
        "Copy for the employee",
        "Maple & Pine Supply Co. Ltd.",
        "123456782RP0001",
        "Maya Chen",
        "*** *** 286",
        "Province of employment",
        "Employer-offered dental benefits",
        "Employment income",
        "$68,000.00",
        "Employee's second CPP contributions",
        "$396.00",
        "Other information",
        "Other information 40",
        "$1,200.00",
        "Page 1 of 1",
    ):
        assert squeezed(expected) in squeezed(text), expected
    assert "046454286" not in squeezed(text)  # the full SIN never prints
    assert rendered.file_name == "T4-2026-Maya-Chen.pdf"
    if os.environ.get("NUMO9_UPDATE_SNAPSHOTS") or not SNAPSHOT.exists():
        SNAPSHOT.write_text(text + "\n", encoding="utf-8")
    assert squeezed(text) == squeezed(SNAPSHOT.read_text(encoding="utf-8"))


def test_french_copy_and_holder_language(ctx: dict[str, Any]) -> None:
    text = squeezed(text_of(render_slip_pdf(ctx["t4"], "fr-ca").pdf))
    for expected in (
        "État de la rémunération payée",
        "Année d’imposition",
        "Original",
        "Copie pour l’employé",
        "Revenus d’emploi",
        "68 000,00 $",
        "Autres renseignements",
        "Page 1 de 1",
    ):
        assert squeezed(expected) in text, expected
    with org_context(ctx["org"]):
        ctx["luc"].language = "fr-ca"
        ctx["luc"].save()
    luc = slip(
        ctx["year"],
        slip_type=SlipType.T4,
        worker=ctx["luc"],
        province="QC",
        boxes=LUC_T4,
        details=T4_DETAILS,
    )
    assert "Copiepourl’employé" in squeezed(text_of(render_slip_pdf(luc).pdf))


def test_amended_t4a_t5_and_several_slips(ctx: dict[str, Any]) -> None:
    year, org = ctx["year"], ctx["org"]
    with org_context(org):
        ctx["t4"].is_current = False
        ctx["t4"].save(update_fields=["is_current", "updated_at"])
    amended = slip(
        year,
        slip_type=SlipType.T4,
        worker=ctx["maya"],
        province="ON",
        boxes={**MAYA_T4, "14": "68500.00"},
        details=T4_DETAILS,
        report_type=ReportType.AMENDED,
        replaces=ctx["t4"],
        reason="Bonus missed in December",
    )
    text = squeezed(text_of(render_slip_pdf(amended, "en-ca").pdf))
    assert squeezed("Amended") in text and squeezed("Bonus missed in December") in text
    assert squeezed("This slip replaces the slip issued on") in text
    t4a = slip(year, slip_type=SlipType.T4A, contact=ctx["supplier"], boxes={"048": "4500.00"})
    t4a_text = squeezed(text_of(render_slip_pdf(t4a, "en-ca").pdf))
    assert squeezed("Copy for the recipient") in t4a_text
    assert squeezed("Lakeview Design Inc.") in t4a_text and squeezed("12 Lake Rd") in t4a_text
    assert squeezed("Fees for services") in t4a_text
    t5 = slip(
        year,
        slip_type=SlipType.T5,
        recipient=ctx["investor"],
        boxes={"24": "5000.00", "25": "6900.00", "26": "1036.37"},
        details={"recipient_type": "1", "currency": "CAD"},
    )
    t5_text = squeezed(text_of(render_slip_pdf(t5, "en-ca").pdf))
    assert squeezed("Statement of Investment Income") in t5_text
    assert squeezed("Actual amount of eligible dividends") in t5_text
    assert squeezed("*** *** 787") in t5_text and squeezed("Individual") in t5_text
    combined = pypdf.PdfReader(io.BytesIO(render_slips_pdf([amended, t4a, t5])))
    assert len(combined.pages) == 3


def test_masked_sin() -> None:
    assert masked_sin("046 454 286") == "*** *** 286"
    assert masked_sin("") == "" and masked_sin("12") == ""
