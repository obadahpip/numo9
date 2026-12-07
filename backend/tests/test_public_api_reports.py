"""W-01-T18 — reports through the public API: the trial balance, profit and loss and balance
sheet by book and date are the web app's own runs — **TB via API = UI TB** row for row — and
unknown reports are 404, bad parameters 400."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.sales.posting import approve
from tests.journal_helpers import people
from tests.public_api_helpers import bearer, issue_key
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = sales_books()
    who = people(books["org"])
    approve(draft(books, [("10", "100.00", "sales.ON.standard")]), who["owner"])
    approve(draft(books, [("3", "250.00", "sales.ON.standard")], province="BC"), who["owner"])
    _key, plain = issue_key(books["org"], ["accounting:read"])
    ui = Client()
    ui.force_login(who["owner"])
    return {**books, **who, "plain": plain, "ui": ui}


def api(ctx: dict[str, Any], report: str, **params: Any) -> Any:
    return Client().get(f"/api/public/v1/reports/{report}", params, headers=bearer(ctx["plain"]))


def ui(ctx: dict[str, Any], report: str, **params: Any) -> Any:
    return ctx["ui"].get(f"/api/v1/o/{ctx['org'].public_id}/reports/{report}/run", params)


@pytest.mark.parametrize("book", ["accounting", "tax"])
def test_trial_balance_equals_the_ui(ctx: dict[str, Any], book: str) -> None:
    through_api = api(ctx, "trial-balance", as_of="2026-12-31", book=book)
    assert through_api.status_code == 200, through_api.content
    screen = ui(ctx, "trial_balance", as_of="2026-12-31", book=book)
    assert screen.status_code == 200, screen.content
    a, b = through_api.json(), screen.json()

    def strip(rows: list[dict[str, Any]]) -> list[tuple[Any, ...]]:
        return [(r["key"], r["label"], r["values"]) for r in rows]

    assert strip(a["rows"]) == strip(b["rows"]) and strip(a["totals"]) == strip(b["totals"])
    assert a["params"]["book"] == book and a["columns"] == b["columns"]
    debit, credit = (sum(float(r["values"][i] or 0) for r in a["rows"]) for i in (0, 1))
    assert round(debit, 2) == round(credit, 2) > 0


def test_profit_and_loss_and_balance_sheet_equal_the_ui(ctx: dict[str, Any]) -> None:
    for slug, report, params in (
        (
            "profit-and-loss",
            "profit_and_loss",
            {"date_from": "2026-01-01", "date_to": "2026-12-31"},
        ),
        ("balance-sheet", "balance_sheet", {"as_of": "2026-12-31"}),
    ):
        a = api(ctx, slug, **params)
        b = ui(ctx, report, **params)
        assert a.status_code == 200 and b.status_code == 200, (a.content, b.content)
        assert [r["values"] for r in a.json()["rows"]] == [r["values"] for r in b.json()["rows"]]


def test_unknown_report_and_bad_parameters(ctx: dict[str, Any]) -> None:
    assert api(ctx, "aged-receivables").status_code == 404
    bad = api(ctx, "trial-balance", as_of="not-a-date")
    assert bad.status_code == 400 and bad["Content-Type"] == "application/problem+json"
