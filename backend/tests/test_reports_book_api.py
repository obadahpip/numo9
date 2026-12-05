"""K-07-T14 — the book on report endpoints: ``book`` = accounting | tax | side_by_side on the
ledger reports (side by side: Accounting · Adjustments · Tax per column, adjustments = tax −
accounting), and ``GET reports/book-reconciliation`` (K-07-T11 + T12). Contract: every report
over the ledger declares ``book``; the OpenAPI schema documents both.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.ledger import year_end_fixture
from numo9.reports.engine import registry
from numo9.tenancy.models import OrganisationMember

pytestmark = pytest.mark.django_db
YEAR = {"date_from": "2026-01-01", "date_to": "2026-12-31"}
#: Reports over documents, not the ledger: their figures are the same in both books (source
#: documents post to both books, ADR-0008 §1), so they take no book. The book reconciliation
#: shows both books by definition.
NO_BOOK = {
    "aged_receivables_summary",
    "aged_receivables_detail",
    "aged_payables_summary",
    "aged_payables_detail",
    "ar_control_reconciliation",
    "ap_control_reconciliation",
    "tax_summary",
    "tax_detail",
    "tax_audit",
    "itc_detail",
    "tax_tie_out",
    "book_reconciliation",
    "timesheet",  # J-02-T12: time entries, not ledger lines
    "unbilled-wip",  # J-03-T09: billable entries not invoiced, not ledger lines
    "fixed_asset_continuity",  # I-02-T13: the register rolled forward (accounting book only)
    # H-07: stock reports read the stock movements; inventory isn't book-specific.
    "inventory_valuation",
    "stock_movement_summary",
    "stock_movement_detail",
    "stock_aging",
    "budget_vs_actual",  # K-04-T07: actuals come from the budget's own book (Budget.book)
    "cca_schedule",  # I-03-T22: the UCC pools — the tax book by definition
    "loan_schedule_summary",  # FN-05-T05: the loans' active schedules, not ledger lines
    # K-08: the tax-purpose statements take ``view`` (tax / side_by_side), not a book.
    "tax_income_statement",
    "tax_balance_sheet",
}


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = year_end_fixture.load()
    owner = User.objects.create_user("owner@northwind.ca", name="Owner")
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    client = Client()
    client.force_login(owner)
    return {"org": org, "client": client, "base": f"/api/v1/o/{org.public_id}/reports"}


def total(body: dict[str, Any], key: str) -> list[str | None]:
    values: list[str | None] = next(r for r in body["totals"] if r["key"] == key)["values"]
    return values


def test_side_by_side_profit_and_loss(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    body = client.get(f"{base}/profit-and-loss/run", {**YEAR, "book": "side_by_side"}).json()
    assert [c["key"] for c in body["columns"]] == ["p0:accounting", "p0:adjustments", "p0:tax"]
    assert total(body, "net_income") == ["25000.00", "-1500.00", "23500.00"]
    for row in body["rows"]:
        if row["kind"] == "row":
            accounting, adjustments, tax = (Decimal(v or "0") for v in row["values"])
            assert accounting + adjustments == tax
    assert body["header"]["book_label"] == "Accounting and tax books, side by side"
    # K-07-T16: each figure drills into its own book; an adjustment has no drill.
    row = next(r for r in body["rows"] if r["kind"] == "row" and r["drill"])
    books = [None if c is None else c["book"] for c in row["drill"]["columns"]]
    assert books == ["accounting", None, "tax"]
    tax = client.get(f"{base}/profit-and-loss/run", {**YEAR, "book": "tax"}).json()
    assert total(tax, "net_income") == ["23500.00"] and tax["header"]["book_label"] == "Tax book"


@pytest.mark.parametrize(
    ("slug", "params"),
    [
        ("trial-balance", {"as_of": "2026-12-31"}),
        ("balance-sheet", {"as_of": "2026-12-31"}),
        ("retained-earnings", YEAR),
    ],
)
def test_side_by_side_other_statements(
    ctx: dict[str, Any], slug: str, params: dict[str, str]
) -> None:
    body = ctx["client"].get(f"{ctx['base']}/{slug}/run", {**params, "book": "side_by_side"})
    assert body.status_code == 200, body.content
    data = body.json()
    assert len(data["columns"]) % 3 == 0 and data["columns"][1]["key"].endswith(":adjustments")
    for row in [*data["rows"], *data["totals"]]:
        values = row["values"]
        for i in range(0, len(values), 3):
            if values[i] is not None:
                assert Decimal(values[i]) + Decimal(values[i + 1]) == Decimal(values[i + 2])


def test_unknown_book_refused_and_side_by_side_only_where_supported(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    bad = client.get(f"{base}/profit-and-loss/run", {**YEAR, "book": "both"})
    assert bad.status_code == 400 and bad.json()["code"] == "reports.param.choice"
    bad = client.get(f"{base}/general-ledger/run", {**YEAR, "book": "side_by_side"})
    assert bad.status_code == 400 and bad.json()["code"] == "reports.param.choice"


def test_export_side_by_side(ctx: dict[str, Any]) -> None:
    sent = ctx["client"].get(
        f"{ctx['base']}/profit-and-loss/export", {**YEAR, "book": "side_by_side", "file": "csv"}
    )
    assert sent.status_code == 200
    assert "Adjustments" in sent.content.decode()


def test_book_reconciliation_endpoint(ctx: dict[str, Any]) -> None:
    client, base = ctx["client"], ctx["base"]
    body = client.get(f"{base}/book-reconciliation", YEAR).json()
    assert body["reconciled"] is True and body["summary"]["difference"] == "0.00"
    assert body["summary"]["accounting_net_income"] == "25000.00"
    assert body["summary"]["tax_net_income"] == "23500.00"
    assert {row["section"] for row in body["accounts"]} == {"profit_and_loss", "balance_sheet"}
    assert body["accounts"][0]["causes"][0]["number"]
    schedule = body["schedule1"]
    assert schedule["total_additions"] == "3000.00" and schedule["total_deductions"] == "4500.00"
    assert schedule["reconciled"] is True
    default = client.get(f"{base}/book-reconciliation")
    assert default.status_code == 200 and default.json()["date_from"].endswith("-01-01")
    bad = client.get(
        f"{base}/book-reconciliation", {"date_from": "2026-12-31", "date_to": "2026-01-01"}
    )
    assert bad.status_code == 400 and bad.json()["code"] == "reports.param.invalid"
    bad = client.get(f"{base}/book-reconciliation", {"date_from": "soon"})
    assert bad.status_code == 400


def test_book_reconciliation_permission(ctx: dict[str, Any]) -> None:
    hr = User.objects.create_user("hr@northwind.ca", name="HR")
    OrganisationMember.objects.create(organisation=ctx["org"], user=hr, role="hr")
    other = Client()
    other.force_login(hr)
    assert other.get(f"{ctx['base']}/book-reconciliation", YEAR).status_code == 403


def test_every_ledger_report_takes_a_book() -> None:
    for report in registry:
        names = {spec.name: spec for spec in report.params}
        if report.id in NO_BOOK:
            continue
        assert "book" in names, report.id
        assert {"accounting", "tax"} <= set(names["book"].choices), report.id
        if report.side_by_side:
            assert "side_by_side" in names["book"].choices, report.id


def test_openapi_documents_the_book() -> None:
    from drf_spectacular.generators import SchemaGenerator

    schema = SchemaGenerator().get_schema(request=None, public=True)  # type: ignore[no-untyped-call]
    paths = schema["paths"]
    run = paths["/api/v1/o/{org}/reports/{report}/run"]["get"]
    book = next(p for p in run["parameters"] if p["name"] == "book")
    assert set(book["schema"]["enum"]) == {"accounting", "tax", "side_by_side"}
    assert "/api/v1/o/{org}/reports/book-reconciliation" in paths
