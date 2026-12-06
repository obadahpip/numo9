"""N-05-T03 — stub PDF template (WeasyPrint, EN / FR keys, Letter 0.75 in).

Acceptance: snapshot; pdfplumber reads the correct net. Also: Letter page with every word inside
the 0.75 in margins (gap-43), the sections and YTD columns, masked account and never the bank
number, employer contributions and vacation balance, French stub for a French employee (labels,
1 892,57 $, Page 1 de 1), re-issue notice with the version, file name, several stubs in one file.
"""

from __future__ import annotations

import datetime as dt
import io
import os
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import pdfplumber
import pytest

from numo9.documents.pdf import LETTER_POINTS
from numo9.leave import ledger
from numo9.leave.models import EntryKind
from numo9.payroll.stub_data import assemble, assemble_run
from numo9.payroll.stub_pdf import MARGIN_INCHES, number, render_stub_pdf, render_stubs_pdf
from numo9.tenancy.context import org_context
from tests.leave_helpers import policy
from tests.payroll_run_helpers import payroll_team
from tests.payroll_stub_helpers import MAYA, add_line, new_run, posted, stub_org
from tests.people_helpers import department, worker

pytestmark = pytest.mark.django_db
SNAPSHOT = Path(__file__).parent / "snapshots" / "payroll_stub_pdf.txt"
DEC_11 = dt.date(2026, 12, 11)


@pytest.fixture
def ctx() -> dict[str, Any]:
    from numo9.orgsettings.service import get_settings

    org = stub_org()
    with org_context(org):
        settings = get_settings(org)
        settings.mailing_line1 = "1200 Bay Street, Suite 400"
        settings.mailing_city = "Toronto"
        settings.mailing_province = "ON"
        settings.mailing_postal_code = "M5R 2A5"
        settings.save()
    team = payroll_team(org)
    maya = worker(
        org,
        status="active",
        employee_number="E-0007",
        address_line1="48 Elm Avenue",
        city="Toronto",
        province="ON",
        postal_code="M4W 1N4",
        pay_method="direct_deposit",
        bank_institution="004",
        bank_transit="12345",
        bank_account="98764521",
    )
    luc = worker(
        org,
        legal_first_name="Luc",
        legal_last_name="Tremblay",
        email="luc@mapleandpine.ca",
        status="active",
        language="fr-ca",
        pay_method="cheque",
    )
    vacation = policy(org)
    with org_context(org):
        ledger.post(
            maya,
            vacation,
            EntryKind.ACCRUAL,
            effective_date=dt.date(2026, 6, 30),
            days=Decimal("7"),
            amount=Decimal("1412.37"),
        )
    pay_run = new_run(org, DEC_11, run_type="correction")
    ops = department(org, "OPS", "Operations")
    line = add_line(pay_run, maya, MAYA, hours="75.00", department=ops)
    other = add_line(pay_run, luc, MAYA)
    pay_run = posted(pay_run, team)
    return {"org": org, "run": pay_run, "line": line, "luc_line": other}


def words(pdf: bytes) -> tuple[str, list[dict[str, Any]], tuple[float, float], int]:
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        page = doc.pages[0]
        text = "\n".join(p.extract_text() or "" for p in doc.pages)
        return text, page.extract_words(), (float(page.width), float(page.height)), len(doc.pages)


def squeezed(text: str) -> str:
    return re.sub(r"\s+", "", text.replace("\xa0", " ").replace(" ", " "))


def test_stub_matches_the_snapshot_and_pdfplumber_reads_the_net(ctx: dict[str, Any]) -> None:
    data = assemble(ctx["line"])
    rendered = render_stub_pdf(data, ctx["org"])
    text, found, size, pages = words(rendered.pdf)
    assert pages == 1 and size == LETTER_POINTS  # 8.5 × 11 in
    margin = MARGIN_INCHES * 72
    width, height = LETTER_POINTS
    footer = [w for w in found if w["top"] >= height - margin]
    assert footer and " ".join(w["text"] for w in footer).endswith("Page 1 of 1")
    for word in found:  # inside the 0.75 in margins (gap-43); the footer in the bottom margin
        assert word["x0"] >= margin - 0.5 and word["x1"] <= width - margin + 0.5, word
        assert word["top"] >= margin - 0.5, word
        assert word in footer or word["bottom"] <= height - margin, word
    # the net pay pdfplumber reads is the run line's net
    match = re.search(r"Take-home pay \(net pay\)\s+\$([\d,]+\.\d\d)", text)
    assert match is not None, text
    assert Decimal(match.group(1).replace(",", "")) == ctx["line"].net == Decimal("1892.57")
    for expected in (
        "Maple & Pine Supply Co.",
        "1200 Bay Street, Suite 400 · Toronto ON M5R 2A5",
        "Pay stub",
        "version 1",
        "Maya Chen",
        "Employee no. E-0007 · Operations",
        "Province of employment Ontario",
        "Regular salary 75.00 2,615.38 2,615.38",
        "DESCRIPTION HOURS RATE CURRENT YEAR TO DATE",
        "Gross pay 2,615.38 2,615.38",
        "CPP contributions 147.61 147.61",
        "Provincial income tax (ON) 128.40 128.40",
        "Total deductions 722.81 722.81",
        "Direct deposit to account •••• 4521",
        "EI (employer) 59.68",
        # 7 days / 1,412.37 banked + this run's N-13 accrual (4 % × 2,615.38 = 104.62)
        "Balance after this pay 7.40 days · 55.50 h",
        "Vacation pay banked $1,516.99",
        "Accrued this pay $104.62",
        "Page 1 of 1",
    ):
        assert squeezed(expected) in squeezed(text), expected
    assert "98764521" not in squeezed(text) and "12345" not in squeezed(text)
    assert rendered.file_name == f"Pay-stub-{ctx['run'].number}-Maya-Chen-v1.pdf"
    if os.environ.get("NUMO9_UPDATE_SNAPSHOTS") or not SNAPSHOT.exists():
        SNAPSHOT.write_text(text + "\n", encoding="utf-8")
    assert squeezed(text) == squeezed(SNAPSHOT.read_text(encoding="utf-8"))


def test_french_stub_for_a_french_employee(ctx: dict[str, Any]) -> None:
    data = assemble(ctx["luc_line"])
    assert data.employee.language == "fr-ca"
    text = squeezed(words(render_stub_pdf(data, ctx["org"]).pdf)[0])
    for expected in (
        "Talon de paie",
        "Gains",
        "Salaire régulier",
        "Retenues",
        "Cotisations au RPC",
        "Impôt fédéral sur le revenu",
        "Salaire net",
        "Payé par chèque",
        "1 892,57 $",
        "Cumul annuel",
        "Page 1 de 1",
    ):
        assert squeezed(expected) in text, expected
    # the same stub in English on request
    english = squeezed(words(render_stub_pdf(data, ctx["org"], language="en-ca").pdf)[0])
    assert squeezed("Paid by cheque") in english


def test_reissued_stub_says_which_version_it_replaces(ctx: dict[str, Any]) -> None:
    data = assemble(ctx["line"])
    rendered = render_stub_pdf(
        data, ctx["org"], version=2, replaces=1, reason="Overtime added by a correction run"
    )
    text = squeezed(words(rendered.pdf)[0])
    assert squeezed("version 2") in text
    assert squeezed("Re-issued — replaces version 1. Reason: Overtime added") in text
    assert rendered.file_name.endswith("-v2.pdf")


def test_several_stubs_one_page_each(ctx: dict[str, Any]) -> None:
    stubs = assemble_run(ctx["run"])
    pdf = render_stubs_pdf(stubs, ctx["org"])
    assert words(pdf)[3] == 2
    with pytest.raises(ValueError):
        render_stubs_pdf([], ctx["org"])


def test_number_format_by_locale() -> None:
    assert number(Decimal("2615.38"), "en-ca") == "2,615.38"
    assert number(Decimal("2615.38"), "fr-ca") == "2\xa0615,38"
    assert number(None, "en-ca") == ""
