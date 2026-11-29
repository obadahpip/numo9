"""K-03-T04 — the aged payables summary and detail on the report engine: on the historical
payables fixture (``ap_aging_helpers``) as at 30 June, each supplier's row is its open items split
by bucket and the report's total is the sum of the open items (1,370.00) — the July payment, the
July holdback release and the July credit application are excluded; the detail lists each document
in its bucket and totals to the summary; the run and export APIs answer."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.reports.engine import registry
from numo9.reports.open_items import open_items
from numo9.tenancy.context import org_context
from tests.ap_aging_helpers import AS_AT, historical_payables

pytestmark = pytest.mark.django_db
D = Decimal
ZERO = D("0")


@pytest.fixture
def books() -> dict[str, Any]:
    return historical_payables()


def test_open_items_as_at_dates(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        june = {i.ref: i.outstanding for i in open_items(org, "payables", AS_AT)}
        july = {i.ref: i.outstanding for i in open_items(org, "payables", dt.date(2026, 7, 31))}
    a, b, c, d, credit = (str(books[k].public_id) for k in ("a", "b", "c", "d", "credit"))
    assert june == {a: D("300.00"), b: D("900.00"), c: D("250.00"), credit: D("-80.00")}
    # 31 July: A paid; B 1,000 − 30 credit (holdback released); D open; credit 50 left.
    assert july == {b: D("970.00"), c: D("250.00"), d: D("400.00"), credit: D("-50.00")}
    with org_context(org):
        today = {i.ref: i.outstanding for i in open_items(org, "payables", dt.date(2026, 12, 31))}
        for key in ("b", "c", "d"):  # today's open items are the bills' amounts due
            books[key].refresh_from_db()
            assert today[str(books[key].public_id)] == books[key].amount_due


def test_summary_totals_are_the_sum_of_open_items(books: dict[str, Any]) -> None:
    org = books["org"]
    result = registry.get("aged_payables_summary").run(org, {"as_of": AS_AT.isoformat()})
    assert [c.key for c in result.columns][-1] == "total"
    rows = {r.label: list(r.values) for r in result.rows}
    cedar, maple = books["supplier"].display_name, books["other"].display_name
    assert list(rows) == [cedar, maple]
    assert rows[cedar] == [D("820.00"), D("300.00"), ZERO, ZERO, ZERO, D("1120.00")]
    assert rows[maple] == [ZERO, ZERO, ZERO, D("250.00"), ZERO, D("250.00")]
    [total] = result.totals
    with org_context(org):
        items = open_items(org, "payables", AS_AT)
    assert total.values[-1] == sum((i.outstanding for i in items), ZERO) == D("1370.00")


def test_detail_lists_documents_in_their_bucket(books: dict[str, Any]) -> None:
    org = books["org"]
    detail = registry.get("aged_payables_detail").run(org, {"as_of": "2026-06-30"})
    summary = registry.get("aged_payables_summary").run(org, {"as_of": "2026-06-30"})
    assert detail.totals[0].values == summary.totals[0].values
    items = [r for r in detail.rows if r.key.startswith("item:")]
    assert len(items) == 4
    a = next(r for r in items if r.label.startswith(books["a"].number))
    assert a.values == [None, D("300.00"), None, None, None, D("300.00")]


def test_run_and_export_api(books: dict[str, Any]) -> None:
    client = Client()
    client.force_login(books["owner"])
    base = f"/api/v1/o/{books['org'].public_id}/reports"
    answer = client.get(f"{base}/aged-payables-summary/run", {"as_of": "2026-06-30"})
    assert answer.status_code == 200, answer.content
    assert answer.json()["totals"][0]["values"][-1] == "1370.00"
    for name in ("csv", "xlsx"):
        exported = client.get(
            f"{base}/aged-payables-detail/export", {"as_of": "2026-06-30", "file": name}
        )
        assert exported.status_code == 200, (name, exported.content[:200])
