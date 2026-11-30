"""J-01-T10 — the Project P&L report in the K-01 engine (with the tracking filter).

Acceptance (data validation): on the fixture of ``tests.project_helpers.pnl_books`` the report's
row of each project equals the project page (``projects/<id>/pnl``) for the same range, and the
report total equals the sum of the project pages. Also: the tracking filter keeps only matching
lines, the project and status parameters, the API run, the catalogue and the feature gate.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.projects.models import ProjectStatus
from numo9.reports.engine import ReportError, registry
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.project_helpers import NOV, pnl_books

pytestmark = pytest.mark.django_db
D = Decimal
RANGE = {"date_from": NOV[0].isoformat(), "date_to": NOV[1].isoformat()}


@pytest.fixture
def books() -> dict[str, Any]:
    books = pnl_books()
    books["client"] = Client()
    books["client"].force_login(people(books["org"])["owner"])
    return books


def run(books: dict[str, Any], **params: Any) -> Any:
    return registry.get("project_pnl").run(books["org"], {**RANGE, **params})


def test_report_total_equals_the_project_pages(books: dict[str, Any]) -> None:
    result = run(books)
    rows = {row.key: row.values for row in result.rows}
    assert list(rows) == ["project:FIT-07", "project:RENO-24"]
    page_sums = [D("0")] * 4
    for code in ("RENO-24", "FIT-07"):
        project = books["reno"] if code == "RENO-24" else books["fit"]
        page = books["client"].get(
            f"/api/v1/o/{books['org'].public_id}/projects/{project.public_id}/pnl",
            {"from": RANGE["date_from"], "to": RANGE["date_to"]},
        )
        figures = page.json()["pnl"]
        expected = [D(figures[k]) for k in ("revenue", "direct_cost", "time_cost", "margin")]
        assert rows[f"project:{code}"][:4] == expected
        assert rows[f"project:{code}"][4] == D(figures["margin_pct"])
        page_sums = [a + b for a, b in zip(page_sums, expected, strict=True)]
    (total,) = result.totals
    assert total.values[:4] == page_sums == [D("4750"), D("2000"), D("0"), D("2750")]
    assert total.values[4] == D("57.9")


def test_tracking_filter_keeps_only_matching_lines(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        receivable = books["sales"].__class__.objects.get(code="1200")
        post_journal(
            JournalSpec(
                date=dt.date(2026, 11, 25),
                lines=(
                    LineSpec(receivable, debit=D("100")),
                    LineSpec(
                        books["sales"],
                        credit=D("100"),
                        project=books["reno"],
                        tracking={"region": "East"},
                    ),
                ),
            )
        )
    east = run(books, tracking="region:East")
    assert [(r.key, r.values[0]) for r in east.rows] == [("project:RENO-24", D("100"))]
    everything = run(books)
    assert {r.key: r.values[0] for r in everything.rows}["project:RENO-24"] == D("3850")
    with pytest.raises(ReportError):
        run(books, tracking="bad key:x")


def test_project_and_status_parameters(books: dict[str, Any]) -> None:
    assert [r.key for r in run(books, project="fit-07").rows] == ["project:FIT-07"]
    with org_context(books["org"]):
        books["fit"].status = ProjectStatus.ARCHIVED
        books["fit"].save()
    assert [r.key for r in run(books).rows] == ["project:RENO-24"]
    assert [r.key for r in run(books, status="all").rows] == ["project:FIT-07", "project:RENO-24"]
    assert [r.key for r in run(books, status="archived").rows] == ["project:FIT-07"]


def test_through_the_reports_api(books: dict[str, Any]) -> None:
    base = f"/api/v1/o/{books['org'].public_id}/reports"
    body = books["client"].get(f"{base}/project-pnl/run", RANGE).json()
    assert [c["key"] for c in body["columns"]][:4] == [
        "revenue",
        "direct_cost",
        "time_cost",
        "margin",
    ]
    assert body["totals"][0]["values"][:4] == ["4750.00", "2000.00", "0.00", "2750.00"]
    catalogue = books["client"].get(base).json()
    found = [r for c in catalogue["categories"] for r in c["reports"] if r["id"] == "project_pnl"]
    assert found and found[0]["feature"] == "accounting.projects.read" and found[0]["available"]
