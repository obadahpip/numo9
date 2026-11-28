"""K-03-T03 — the aged receivables summary and detail on the report engine: on the historical
fixture (``ar_aging_helpers``) as at 30 June, each customer's row is its open items split by
bucket, the report's total is the sum of the open items (1,207.50) — the July payment and the July
credit-note application are excluded; the detail lists each document in its bucket and totals to
the summary; buckets and the aging basis are parameters; the run and export APIs answer."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.reports.engine import ReportError, registry
from numo9.reports.open_items import open_items
from numo9.tenancy.context import org_context
from tests.ar_aging_helpers import AS_AT, historical_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    return historical_books()


def values(row: Any) -> list[Decimal | None]:
    return list(row.values)


def test_summary_totals_are_the_sum_of_open_items(books: dict[str, Any]) -> None:
    org = books["org"]
    result = registry.get("aged_receivables_summary").run(org, {"as_of": AS_AT.isoformat()})
    assert [c.key for c in result.columns] == [
        "current",
        "1_30",
        "31_60",
        "61_90",
        "over_90",
        "total",
    ]
    rows = {r.label: values(r) for r in result.rows}
    on, bc = books["on"].display_name, books["bc"].display_name
    assert list(rows) == sorted(rows, key=str.lower)
    assert rows[on] == [D("920.50"), D("63.00"), D("0"), D("0"), D("0"), D("983.50")]
    assert rows[bc] == [D("0"), D("0"), D("0"), D("224.00"), D("0"), D("224.00")]
    [total] = result.totals
    with org_context(org):
        items = open_items(org, "receivables", AS_AT)
    assert total.values[-1] == sum((i.outstanding for i in items), D("0")) == D("1207.50")
    assert total.values[:-1] == [D("920.50"), D("63.00"), D("0"), D("224.00"), D("0")]


def test_payments_after_the_as_at_date_are_excluded(books: dict[str, Any]) -> None:
    org = books["org"]
    june = registry.get("aged_receivables_summary").run(org, {"as_of": "2026-06-30"})
    july = registry.get("aged_receivables_summary").run(org, {"as_of": "2026-07-31"})
    on = books["on"].display_name
    june_on = {r.label: r for r in june.rows}[on]
    july_on = {r.label: r for r in july.rows}[on]
    assert june_on.values[1] == D("63.00")  # A is open on 30 June: paid on 10 July
    # 31 July: A paid; B 997.00 (20.00 of the credit note applied on 5 July) now 1–30 days;
    # D 339.00 current; prepayment −40.00 and the rest of the credit note −36.50 current.
    assert july_on.values == [D("262.50"), D("997.00"), D("0"), D("0"), D("0"), D("1259.50")]


def test_detail_lists_documents_in_their_bucket(books: dict[str, Any]) -> None:
    org = books["org"]
    detail = registry.get("aged_receivables_detail").run(org, {"as_of": "2026-06-30"})
    summary = registry.get("aged_receivables_summary").run(org, {"as_of": "2026-06-30"})
    assert detail.totals[0].values == summary.totals[0].values
    items = [r for r in detail.rows if r.key.startswith("item:")]
    assert len(items) == 5
    a = next(r for r in items if r.label.startswith(books["a"].number))
    assert a.values == [None, D("63.00"), None, None, None, D("63.00")]
    assert "30 days" in a.label
    sections = [r.label for r in detail.rows if r.kind == "section"]
    assert sections == sorted(sections, key=str.lower)
    for row in (r for r in detail.rows if r.key.startswith("contact-total:")):
        public = row.key.split(":", 1)[1]
        start = next(i for i, r in enumerate(detail.rows) if r.key == f"section:{public}")
        end = detail.rows.index(row)
        assert row.values[-1] == sum(r.values[-1] or D("0") for r in detail.rows[start + 1 : end])


def test_buckets_and_basis_are_parameters(books: dict[str, Any]) -> None:
    org = books["org"]
    report = registry.get("aged_receivables_summary")
    custom = report.run(org, {"as_of": "2026-06-30", "buckets": "45", "age_by": "invoice_date"})
    assert [c.key for c in custom.columns] == ["current", "1_45", "over_45", "total"]
    bc = {r.label: r for r in custom.rows}[books["bc"].display_name]
    assert bc.values == [D("0"), D("0"), D("224.00"), D("224.00")]  # dated 15 March: 107 days
    assert custom.totals[0].values[-1] == D("1207.50")  # the buckets only split the total
    with pytest.raises(ReportError) as error:
        report.run(org, {"buckets": "60,30"})
    assert error.value.code == "reports.aging.edges"


def test_run_api(books: dict[str, Any]) -> None:
    client = Client()
    client.force_login(books["owner"])
    base = f"/api/v1/o/{books['org'].public_id}/reports"
    answer = client.get(f"{base}/aged-receivables-summary/run", {"as_of": "2026-06-30"})
    assert answer.status_code == 200, answer.content
    body = answer.json()
    assert body["totals"][0]["values"][-1] == "1207.50"
    assert body["params"]["as_of"] == "2026-06-30"
    assert client.get(f"{base}/aged-receivables-detail/run").status_code == 200  # today
    for name in ("csv", "xlsx"):
        exported = client.get(
            f"{base}/aged-receivables-detail/export", {"as_of": "2026-06-30", "file": name}
        )
        assert exported.status_code == 200, (name, exported.content[:200])
