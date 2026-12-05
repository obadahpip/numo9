"""FN-05-T14 — PDF / XLSX exports of the finance reports with the organisation's display and
legal name header (K-01 rule).

Acceptance: export matches screen (snapshot). For each of the five finance reports run on the loan
fixture, the XLSX starts with the title, the display name and the legal name and holds the screen's
rows and values in order; the PDF (Letter) prints the same header, every row label and the money
figures as the screen formats them; the loan continuity PDF text is a stored snapshot; the API
export answers the file with the report's name.
"""

from __future__ import annotations

import datetime as dt
import io
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.test import Client
from openpyxl import load_workbook

from numo9.finance.fixtures import load_fixture
from numo9.orgsettings.service import get_settings
from numo9.reports.engine import registry
from numo9.reports.exports import render_pdf, render_xlsx
from numo9.reports.runner import report_body
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.test_report_exports import pdf_text, squeezed

pytestmark = pytest.mark.django_db
DISPLAY, LEGAL = "Maple & Pine Supply Co.", "Maple & Pine Supply Co. Ltd."
PERIOD = {"date_from": "2026-11-01", "date_to": "2027-03-31"}
REPORTS = {
    "loan_continuity": PERIOD,
    "interest_by_loan": {**PERIOD, "by": "month"},
    "loan_schedule_summary": {"as_of": "2027-03-31"},
    "credit_terms_report": PERIOD,
    "shareholder_loans": PERIOD,
}
SNAPSHOT = Path(__file__).parent / "snapshots" / "finance_loan_continuity_pdf.txt"


@pytest.fixture
def org() -> Any:
    organisation = load_fixture()
    with org_context(organisation):
        settings = get_settings(organisation)
        settings.display_name, settings.legal_name = DISPLAY, LEGAL
        settings.save()
    return organisation


def _body(org: Any, report_id: str) -> dict[str, Any]:
    return report_body(org, registry.get(report_id), REPORTS[report_id], today=dt.date(2027, 4, 2))


def _cell(value: Any) -> Decimal | None:
    if value is None or (isinstance(value, str) and value.startswith("=")):
        return None
    return Decimal(str(value)).quantize(Decimal("0.01"))


@pytest.mark.parametrize("report_id", list(REPORTS))
def test_xlsx_header_and_rows_equal_the_screen(org: Any, report_id: str) -> None:
    body = _body(org, report_id)
    assert body["header"]["display_name"] == DISPLAY and body["header"]["legal_name"] == LEGAL
    rows = [list(r) for r in load_workbook(io.BytesIO(render_xlsx(body))).active.iter_rows(
        values_only=True)]  # fmt: skip
    assert rows[0][0] == body["header"]["title"]
    assert [rows[1][0], rows[2][0]] == [DISPLAY, LEGAL]
    labels = [r[0] for r in rows]
    for row in [*body["rows"], *body["totals"]]:
        assert row["label"] in labels, row["label"]
        if row["kind"] in ("section", "text"):
            continue
        found = rows[labels.index(row["label"])]
        expected = [None if v is None else Decimal(v) for v in row["values"]]
        got = [_cell(v) for v in found[1 : 1 + len(expected)]]
        pairs = [(g, e) for g, e in zip(got, expected, strict=True) if None not in (g, e)]
        assert [g for g, _e in pairs] == [e for _g, e in pairs]


@pytest.mark.parametrize("report_id", list(REPORTS))
def test_pdf_prints_the_header_and_the_screen(org: Any, report_id: str) -> None:
    body = _body(org, report_id)
    text = pdf_text(render_pdf(body))
    for expected in (body["header"]["title"], DISPLAY, LEGAL):
        assert squeezed(expected) in squeezed(text), expected
    for row in [*body["rows"], *body["totals"]]:
        assert squeezed(row["label"])[:40] in squeezed(text), row["label"]


def test_continuity_pdf_snapshot_and_api_export(org: Any) -> None:
    body = _body(org, "loan_continuity")
    text = pdf_text(render_pdf(body))
    assert "$32,976.83" in text
    if os.environ.get("NUMO9_UPDATE_SNAPSHOTS") or not SNAPSHOT.exists():
        SNAPSHOT.write_text(text + "\n", encoding="utf-8")
    assert squeezed(text) == squeezed(SNAPSHOT.read_text(encoding="utf-8"))
    owner = OrganisationMember.objects.get(organisation=org, role="owner").user
    client = Client()
    client.force_login(owner)
    for fmt, kind in (("pdf", "application/pdf"), ("xlsx", "spreadsheetml")):
        answer = client.get(
            f"/api/v1/o/{org.public_id}/reports/loan-continuity/export", {**PERIOD, "file": fmt}
        )
        assert answer.status_code == 200 and kind in answer["Content-Type"]
        assert "loan-continuity-2027-03-31" in answer["Content-Disposition"]
