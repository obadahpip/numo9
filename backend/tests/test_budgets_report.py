"""K-04-T07 — Budget vs actual in the K-01 report engine with comparison and drill-down.

Acceptance: figures drill to lines — the actual figure's drill (the K-01 drill-down, narrowed to
the project) totals to the figure, and the budget figure's drill (the budget lines) totals to the
budget figure. Also: variance = actual − budget per row and on net income, the assessment as a
word on every row and total, the default budget, the prior-year comparison column, rows per
project, the outside-the-year warning, the XLSX export of the same body, the catalogue entry.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.reports.engine import registry
from tests.budget_helpers import bva_books, line
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db
D = Decimal
Q1 = {"date_from": "2026-01-01", "date_to": "2026-03-31"}


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = bva_books()
    who = people(books["org"])
    client = Client()
    client.force_login(who["owner"])
    org = books["org"].public_id
    return {
        **books,
        "client": client,
        "run": f"/api/v1/o/{org}/reports/budget-vs-actual/run",
        "drill": f"/api/v1/o/{org}/reports/budget-vs-actual/drill",
        "budgets": f"/api/v1/o/{org}/budgets",
    }


def _run(ctx: dict[str, Any], **params: Any) -> dict[str, Any]:
    response = ctx["client"].get(ctx["run"], {**Q1, **params})
    assert response.status_code == 200, response.content
    body: dict[str, Any] = response.json()
    return body


def _rows(body: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {row["key"]: row for row in [*body["rows"], *body["totals"]]}


def test_registered_in_the_engine() -> None:
    report = registry.get("budget-vs-actual")
    assert report.id == "budget_vs_actual" and report.feature == "accounting.budgets.read"


def test_rows_variance_and_assessment(ctx: dict[str, Any]) -> None:
    body = _run(ctx, budget=str(ctx["budget"].public_id))
    assert [c["key"] for c in body["columns"]] == ["budget", "actual", "variance", "variance_pct"]
    rows = _rows(body)
    assert rows["account:4000"]["values"] == ["32000.00", "31500.00", "-500.00", "-1.60"]
    assert rows["account:5100"]["values"][:3] == ["3000.00", "2750.00", "-250.00"]
    assert rows["account:6200"]["values"] == ["0.00", "300.00", "300.00", None]
    for row in body["rows"]:
        if row["kind"] == "row":
            budget, actual, variance = (D(v) for v in row["values"][:3])
            assert variance == actual - budget
    labels = {k: r["drill"]["assessment_label"] for k, r in rows.items() if r["drill"]}
    assert labels["account:4000"] == "Unfavourable"
    assert labels["account:5100"] == "Favourable"
    assert labels["account:6100"] == "On budget"
    assert labels["total:revenue"] == "Unfavourable"
    net = rows["net_income"]
    assert net["values"] == ["21500.00", "20950.00", "-550.00", "-2.60"]
    assert net["drill"]["assessment"] == "unfavourable"
    assert body["alerts"] == []


def test_the_approved_budget_is_the_default(ctx: dict[str, Any]) -> None:
    assert _rows(_run(ctx))["account:4000"]["values"][0] == "32000.00"


def test_actual_figures_drill_to_the_ledger_lines(ctx: dict[str, Any]) -> None:
    rows = _rows(_run(ctx, budget=str(ctx["budget"].public_id)))
    for key in ("account:4000", "account:5100", "account:6100"):
        figure = rows[key]["values"][1]
        column = rows[key]["drill"]["columns"][1]
        query = {k: v for k, v in column.items() if v not in ("", None)}
        lines = ctx["client"].get(ctx["drill"], query)
        assert lines.status_code == 200, lines.content
        total = D(lines.json()["total"])
        # the drill reads debits − credits; revenue figures are shown credit-positive
        assert abs(total) == D(figure), key
    assert rows["account:4000"]["drill"]["columns"][2] is None  # a variance has no drill


def test_budget_figures_drill_to_the_budget_lines(ctx: dict[str, Any]) -> None:
    rows = _rows(_run(ctx, budget=str(ctx["budget"].public_id)))
    column = rows["account:4000"]["drill"]["columns"][0]
    assert column["kind"] == "budget"
    url = f"{ctx['budgets']}/{column['budget']}/lines"
    query = {"account": column["account"], "from": column["from"], "to": column["to"]}
    answer = ctx["client"].get(url, query).json()
    assert answer["total"] == rows["account:4000"]["values"][0] == "32000.00"
    assert answer["count"] == 4  # 3 months + the RENO-24 line


def test_rows_per_project_drill_to_that_projects_lines(ctx: dict[str, Any]) -> None:
    body = _run(ctx, budget=str(ctx["budget"].public_id), by_project="true")
    rows = _rows(body)
    reno = rows["account:4000:RENO-24"]
    assert reno["label"] == "4000 · Sales · RENO-24"
    assert reno["values"][:3] == ["2000.00", "1200.00", "-800.00"]
    assert rows["account:4000"]["label"].endswith("No project")
    for key, figure in (("account:4000:RENO-24", "1200.00"), ("account:4000", "30300.00")):
        column = rows[key]["drill"]["columns"][1]
        query = {k: v for k, v in column.items() if v not in ("", None)}
        assert abs(D(ctx["client"].get(ctx["drill"], query).json()["total"])) == D(figure)
        budget_column = rows[key]["drill"]["columns"][0]
        lines = ctx["client"].get(
            f"{ctx['budgets']}/{budget_column['budget']}/lines",
            {
                "account": "4000",
                "from": budget_column["from"],
                "to": budget_column["to"],
                "project": budget_column["project"],
            },
        )
        assert lines.json()["total"] == rows[key]["values"][0]


def test_project_filter(ctx: dict[str, Any]) -> None:
    rows = _rows(_run(ctx, budget=str(ctx["budget"].public_id), project="reno-24"))
    assert rows["account:4000:RENO-24"]["values"][:2] == ["2000.00", "1200.00"]
    assert ctx["client"].get(ctx["run"], {**Q1, "project": "NOPE"}).status_code == 400


def test_prior_year_comparison_column(ctx: dict[str, Any]) -> None:
    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec, LineSpec
    from numo9.tenancy.context import org_context

    with org_context(ctx["org"]):
        post_journal(
            JournalSpec(
                date=dt.date(2025, 2, 1),
                lines=(
                    LineSpec(ctx["rent"], debit=D("2000")),
                    LineSpec(ctx["bank"], credit=D("2000")),
                ),
            )
        )
    body = _run(ctx, budget=str(ctx["budget"].public_id), compare="prior_year")
    assert body["columns"][4] == {"key": "comparison", "label": "Prior year actual"}
    rows = _rows(body)
    assert rows["account:6100"]["values"][4] == "2000.00"
    assert rows["account:4000"]["values"][4] == "0.00"
    column = rows["account:6100"]["drill"]["columns"][4]
    assert (column["from"], column["to"]) == ("2025-01-01", "2025-03-31")
    assert rows["net_income"]["values"][4] == "-2000.00"


def test_period_outside_the_budget_year_warns(ctx: dict[str, Any]) -> None:
    body = _run(
        ctx, budget=str(ctx["budget"].public_id), date_from="2027-01-01", date_to="2027-03-31"
    )
    assert [a["code"] for a in body["alerts"]] == ["budgets.report.outside_year"]


def test_unknown_budget_is_refused(ctx: dict[str, Any]) -> None:
    for ref in ("nope", "00000000-0000-4000-8000-000000000000"):
        assert ctx["client"].get(ctx["run"], {**Q1, "budget": ref}).status_code == 400


def test_draft_lines_count_once_approved_budget_reopened(ctx: dict[str, Any]) -> None:
    from numo9.tenancy.context import org_context

    with org_context(ctx["org"]):
        ctx["budget"].status = "draft"
        ctx["budget"].save()
    line(ctx["budget"], ctx["rent"], 2, "100", project=ctx["reno"])
    rows = _rows(_run(ctx, budget=str(ctx["budget"].public_id)))
    assert rows["account:6100"]["values"][0] == "7600.00"


def test_xlsx_export_has_the_same_figures(ctx: dict[str, Any]) -> None:
    import io

    from openpyxl import load_workbook

    org = ctx["org"].public_id
    response = ctx["client"].get(
        f"/api/v1/o/{org}/reports/budget-vs-actual/export",
        {**Q1, "budget": str(ctx["budget"].public_id), "file": "xlsx"},
    )
    assert response.status_code == 200
    book = load_workbook(io.BytesIO(response.content))
    values = [[c.value for c in row] for row in book.active.iter_rows()]
    sales = next(r for r in values if r and str(r[0]).startswith("4000"))
    assert [float(v) for v in sales[1:4]] == [32000.0, 31500.0, -500.0]


def test_without_a_budget_the_report_runs_empty_with_a_warning() -> None:
    from numo9.tenancy.models import Organisation

    org = Organisation.objects.create(name="Empty Co.")
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    body = client.get(f"/api/v1/o/{org.public_id}/reports/budget-vs-actual/run", Q1).json()
    assert [a["code"] for a in body["alerts"]] == ["budgets.report.no_budget"]
    assert body["totals"][0]["values"] == ["0.00", "0.00", "0.00", None]
