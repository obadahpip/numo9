"""K-08-T13 — PDF / XLSX export of the tax-purpose statements: Letter, 1 in margins, the display
and legal name over the title; the export is the screen (same rows, same values, the side-by-side
explanation rows, the balance sheet's blocks, the notices), snapshot-tested."""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest
from openpyxl import load_workbook
from rest_framework.test import APIClient

from numo9.corptax.provision import confirm
from numo9.corptax.statements import TAX_BS, TAX_IS
from numo9.corptax.statements_api import export_body, export_filename, statement_body
from numo9.corptax.versions import compute
from numo9.orgsettings.service import get_settings
from numo9.reports.exports import render_pdf, render_xlsx
from numo9.tenancy.context import org_context

from .corptax_compliance import build as build_corporation
from .corptax_compliance import load_cases
from .purchase_helpers import member
from .test_report_statement_pdf import inside_margins, matches_snapshot, pdf_text, squeezed

pytestmark = pytest.mark.django_db
D = Decimal
TODAY = dt.date(2027, 2, 1)
CASE = next(case for case in load_cases() if case["name"] == "ccpc_on_basic")


@pytest.fixture
def org() -> Any:
    corporation = build_corporation(CASE)
    with org_context(corporation):
        settings = get_settings(corporation)
        settings.display_name = "MAPLE & PINE"
        settings.legal_name = "Maple & Pine Supply Co. Ltd."
        settings.save()
    compute(corporation, 2026)
    confirm(corporation, 2026, number=1, attested=True)
    return corporation


def body_of(org: Any, report: str, view: str = "tax") -> dict[str, Any]:
    return statement_body(org, report, {"tax_year": 2026, "view": view}, today=TODAY)


def test_income_statement_pdf_is_the_screen(org: Any) -> None:
    screen = body_of(org, TAX_IS)
    printed = export_body(screen)
    assert [r["key"] for r in printed["rows"]] == [r["key"] for r in screen["rows"]]
    pdf = render_pdf(printed)
    text = pdf_text(pdf)
    lines = text.splitlines()
    start = lines.index("MAPLE & PINE")
    assert lines[start : start + 4] == [
        "MAPLE & PINE",
        "Maple & Pine Supply Co. Ltd.",
        "Income statement for tax purposes",
        "1 Jan 2026 to 31 Dec 2026",
    ]
    for row in screen["rows"]:
        assert squeezed(row["label"]) in squeezed(text), row["label"]
    for amount in ("$178,500.00", "$19,883.01", "$158,616.99"):
        assert squeezed(amount) in squeezed(text), amount
    assert squeezed("software, not tax advice") in squeezed(text)
    inside_margins(pdf)
    matches_snapshot(text, "tax_income_statement_pdf.txt")


def test_side_by_side_xlsx_is_the_screen(org: Any) -> None:
    screen = body_of(org, TAX_IS, "side_by_side")
    printed = export_body(screen)
    explain = [r for r in printed["rows"] if r["key"].startswith("explain:")]
    assert explain and explain[0]["kind"] == "text"
    assert any("Only half of meals" in r["label"] for r in explain)
    sheet = load_workbook(io.BytesIO(render_xlsx(printed))).active
    assert sheet is not None
    cells = list(sheet.iter_rows(values_only=True))
    assert cells[0][0] == "Income statement for tax purposes"
    assert "Maple & Pine Supply Co. Ltd." in [row[0] for row in cells[:5]]
    heading = next(i for i, row in enumerate(cells) if row[1] == "Accounting")
    assert cells[heading][1:4] == ("Accounting", "Adjustments", "Tax")
    table = cells[heading + 1 :]
    shown = list(printed["rows"])
    for row, cell in zip(shown, table, strict=False):
        assert cell[0] == row["label"]
        if row["kind"] != "row":
            continue
        for value, found in zip(row["values"], cell[1:4], strict=True):
            assert (D(str(found)) if found is not None else None) == (
                D(value) if value is not None else None
            ), row["key"]
    at = {r["key"]: i for i, r in enumerate(shown)}
    ni = table[at["net_income_for_tax"]]
    # not a plain sum of the rows above: written as the screen's values
    assert [D(str(v)) for v in ni[1:4]] == [D("160116.99"), D("18383.01"), D("178500.00")]


def test_balance_sheet_pdf_with_blocks(org: Any) -> None:
    screen = body_of(org, TAX_BS)
    printed = export_body(screen)
    keys = [r["key"] for r in printed["rows"]]
    assert keys[: len(screen["rows"])] == [r["key"] for r in screen["rows"]]
    assert "block:ucc" in keys and "loss:2024" in keys and "loss:available" in keys
    pdf = render_pdf(printed)
    text = pdf_text(pdf)
    for expected in (
        "Balance sheet for tax purposes",
        "As at 31 Dec 2026",
        "Current income tax payable",
        "$19,883.01",
        "Carrying amount not in a CCA pool",
        "Capital assets — book value to UCC",
        "Non-capital losses carried forward",
        "$177,000.00",
    ):
        assert squeezed(expected) in squeezed(text), expected
    inside_margins(pdf)
    matches_snapshot(text, "tax_balance_sheet_pdf.txt")


def test_export_endpoint(org: Any) -> None:
    client = APIClient()
    client.force_authenticate(member(org, "owner@maple.ca", "owner"))
    base = f"/api/v1/o/{org.public_id}/reports/tax-statements"
    pdf = client.get(f"{base}/is/export", {"tax_year": "2026", "file": "pdf"})
    assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf"
    assert 'filename="income-statement-for-tax-purposes-2026.pdf"' in pdf["Content-Disposition"]
    xlsx = client.get(
        f"{base}/bs/export", {"tax_year": "2026", "file": "xlsx", "view": "side_by_side"}
    )
    assert xlsx.status_code == 200
    assert "balance-sheet-for-tax-purposes-2026-side-by-side.xlsx" in xlsx["Content-Disposition"]
    bad = client.get(f"{base}/is/export", {"tax_year": "2026", "file": "csv"})
    assert bad.status_code == 400 and bad.json()["code"] == "reports.export.format"
    missing = client.get(f"{base}/is/export", {"file": "pdf"})
    assert missing.status_code == 400 and missing.json()["code"] == "reports.param.required"
    assert export_filename(body_of(org, TAX_IS), "pdf").endswith("-2026.pdf")
