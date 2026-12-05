"""L-02-T05 — Refresh all: one request per workbook refresh, results cached by ledger version.

Acceptance: 500 GL cells refresh in < 2 s. Also: one grouped ledger query per book on a cold
cache and none on a warm one, a posting makes a new ledger version (no stale value served), the
values are stored for an editor and not for a reader, a tab read carries the reader's values and
the ledger version.
"""

from __future__ import annotations

import datetime as dt
import time
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.sheets.models import CellData
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.ledger_helpers import account, post_for_test
from tests.sheet_helpers import first_sheet, workbook
from tests.sheet_ledger_helpers import D, person_with

pytestmark = pytest.mark.django_db

ACCOUNTS = 50
ROWS = 500


@pytest.fixture
def ctx() -> dict[str, Any]:
    cache.clear()
    org = Organisation.objects.create(name="Maple Bakery Inc.")
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    with org_context(org):
        cash = account(org, "1000", "Chequing", subtype="bank")
        expenses = [account(org, str(5000 + i), f"Expense {i}") for i in range(ACCOUNTS)]
        for month in range(1, 13):
            lines = [LineSpec(e, debit=D(f"{100 + i}.{month:02d}")) for i, e in enumerate(expenses)]
            total = sum((line.debit for line in lines), D(0))
            post_for_test(
                JournalSpec(
                    date=dt.date(2026, month, 15), lines=(*lines, LineSpec(cash, credit=total))
                )
            )
    book = workbook(org)
    sheet = first_sheet(book)
    cells: dict[str, Any] = {}
    for row in range(1, ROWS + 1):
        code = 5000 + (row - 1) % ACCOUNTS
        cells[f"A{row}"] = code
        book_name = "tax" if row % 2 else "accounting"
        cells[f"B{row}"] = {
            "f": f'=GL(A{row},"2026-01-01","2026-{1 + row % 12:02d}-28","{book_name}")'
        }
    cells["C1"] = {"f": f"=SUM(B1:B{ROWS})"}
    with org_context(org):
        CellData.objects.filter(worksheet=sheet).update(cells=cells)
    base = f"/api/v1/o/{org.public_id}/sheets/{book.public_id}"
    return {"org": org, "client": client, "base": base, "sheet": sheet, "cash": cash, **who}


def expected(row: int) -> float:
    i = (row - 1) % ACCOUNTS
    months = 1 + row % 12
    return round(sum(100 + i + m / 100 for m in range(1, months + 1)), 2)


def refresh(ctx: dict[str, Any], client: Client | None = None) -> tuple[dict[str, Any], int, float]:
    with CaptureQueriesContext(connection) as queries:
        start = time.perf_counter()
        response = (client or ctx["client"]).post(f"{ctx['base']}/refresh")
        took = time.perf_counter() - start
    assert response.status_code == 200, response.content
    ledger = sum(1 for q in queries.captured_queries if "ledger_journalline" in q["sql"])
    return response.json(), ledger, took


def test_500_gl_cells_refresh_in_under_2_seconds(ctx: dict[str, Any]) -> None:
    # a running server has its URLconf and views imported: load them before timing
    assert ctx["client"].get(ctx["base"]).status_code == 200
    body, ledger_queries, took = refresh(ctx)
    values = body["tabs"][0]["values"]
    assert body["ledger_cells"] == ROWS
    for row in (1, 2, 37, 250, 499, 500):
        assert values[f"B{row}"] == pytest.approx(expected(row)), row
    assert values["C1"] == pytest.approx(sum(expected(r) for r in range(1, ROWS + 1)))
    assert took < 2.0, f"refresh took {took:.2f} s"
    assert ledger_queries == 2  # one grouped query per book (accounting, tax)

    again, ledger_again, took_again = refresh(ctx)
    assert again["tabs"][0]["values"] == values
    assert ledger_again == 0 and took_again < took  # every figure from the cache
    assert again["ledger_version"] == body["ledger_version"]


def test_a_posting_makes_a_new_version_and_new_values(ctx: dict[str, Any]) -> None:
    body, _, _ = refresh(ctx)
    with org_context(ctx["org"]):
        rent = account(ctx["org"], "4999", "Placeholder")  # noqa: F841 — chart change too
        from numo9.ledger.models import Account

        first = Account.objects.get(code="5000")
        post_for_test(
            JournalSpec(
                date=dt.date(2026, 1, 20),
                lines=(
                    LineSpec(first, debit=D("1000.00")),
                    LineSpec(ctx["cash"], credit=D("1000.00")),
                ),
            )
        )
    later, ledger_queries, _ = refresh(ctx)
    assert later["ledger_version"] != body["ledger_version"]
    assert ledger_queries == 2
    assert later["tabs"][0]["values"]["B1"] == pytest.approx(expected(1) + 1000)


def test_values_are_stored_for_an_editor_only(ctx: dict[str, Any]) -> None:
    reader = person_with(ctx["org"], ["accounting.sheets.view", "accounting.accounts.view"])
    viewer = Client()
    viewer.force_login(reader)
    refresh(ctx, viewer)
    with org_context(ctx["org"]):
        stored = CellData.objects.get(worksheet=ctx["sheet"]).cells
    assert "v" not in stored["B1"]
    refresh(ctx)
    with org_context(ctx["org"]):
        stored = CellData.objects.get(worksheet=ctx["sheet"]).cells
    assert stored["B1"]["v"] == pytest.approx(expected(1))


def test_a_tab_read_carries_the_values_and_the_ledger_version(ctx: dict[str, Any]) -> None:
    body = ctx["client"].get(f"{ctx['base']}/tabs/{ctx['sheet'].public_id}").json()
    assert body["cells"]["B3"]["v"] == pytest.approx(expected(3))
    assert body["values"]["B3"] == pytest.approx(expected(3))
    assert isinstance(body["ledger_version"], str) and body["ledger_version"]
