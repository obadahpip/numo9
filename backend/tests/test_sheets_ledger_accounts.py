"""L-02-T03 — account references of ledger formulas stored by id, shown with the current code.

Acceptance: renumber 5000 → 5010 keeps the reference (the GL value itself: test_sheets_ledger_
functions.py::test_a_renumbered_account_keeps_its_value). Also: the server binds codes on save
(a browser's ``a`` is ignored), keeps a bound account when the code is reused by another account,
rewrites only the code literals of GL / GLBAL / TB, leaves ranges and cell codes alone, and
validates the stored ``a``.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.test import Client

from numo9.ledger.renumber import renumber_account
from numo9.sheets.accounts import bind, literal_codes, resolve, rewrite_codes, show
from numo9.sheets.cells import validate_cell
from numo9.sheets.ledger import Chart
from numo9.sheets.models import CellData
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.ledger_helpers import account
from tests.sheet_helpers import first_sheet, workbook

pytestmark = pytest.mark.django_db

FORMULA = '=GL("5000","2026-01-01","2026-12-31","tax")+GLBAL("1000",46387)'


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple Bakery Inc.")
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    with org_context(org):
        rent = account(org, "5000", "Rent")
        cash = account(org, "1000", "Chequing", subtype="bank")
    book = workbook(org)
    sheet = first_sheet(book)
    url = f"/api/v1/o/{org.public_id}/sheets/{book.public_id}/tabs/{sheet.public_id}"
    return {"org": org, "client": client, "rent": rent, "cash": cash, "sheet": sheet, "url": url}


def save(ctx: dict[str, Any], cells: dict[str, Any], base: int = 0) -> Any:
    changes = [{"cell": k, "set": v} for k, v in cells.items()]
    response = ctx["client"].post(
        f"{ctx['url']}/patch",
        {"base_version": base, "changes": changes},
        content_type="application/json",
    )
    assert response.status_code == 200, response.content
    return response.json()


def stored(ctx: dict[str, Any]) -> dict[str, Any]:
    with org_context(ctx["org"]):
        cells: dict[str, Any] = CellData.objects.get(worksheet=ctx["sheet"]).cells
    return cells


def test_codes_are_bound_to_account_ids_on_save(ctx: dict[str, Any]) -> None:
    save(ctx, {"B2": {"f": FORMULA, "a": {"5000": "forged"}}, "B3": "5000"})
    cell = stored(ctx)["B2"]
    assert cell["a"] == {"5000": str(ctx["rent"].public_id), "1000": str(ctx["cash"].public_id)}
    assert cell["f"] == FORMULA


def test_renumber_shows_the_new_code_and_keeps_the_account(ctx: dict[str, Any]) -> None:
    save(ctx, {"B2": {"f": FORMULA}, "C2": {"f": '=IF(A1="5000",GL("5000:5999",1,2),0)'}})
    with org_context(ctx["org"]):
        renumber_account(ctx["rent"], "5010")
        newcomer = account(ctx["org"], "5000", "Rent — storage")
    body = ctx["client"].get(ctx["url"]).json()
    cell = body["cells"]["B2"]
    assert cell["f"] == '=GL("5010","2026-01-01","2026-12-31","tax")+GLBAL("1000",46387)'
    assert cell["a"]["5010"] == str(ctx["rent"].public_id)
    # ranges and other text are never rewritten
    assert body["cells"]["C2"]["f"] == '=IF(A1="5000",GL("5000:5999",1,2),0)'
    with org_context(ctx["org"]):
        chart = Chart(ctx["org"])
    found = resolve("5000", stored(ctx)["B2"]["a"], chart)
    assert found is not None and found.id == ctx["rent"].pk  # not the newcomer
    assert resolve("5000", {}, chart).id == newcomer.pk  # type: ignore[union-attr]
    # saving the shown text again keeps the same account
    save(ctx, {"B2": {"f": cell["f"]}}, base=1)
    assert stored(ctx)["B2"]["a"]["5010"] == str(ctx["rent"].public_id)


def test_an_unknown_code_is_not_bound_until_it_exists(ctx: dict[str, Any]) -> None:
    save(ctx, {"B2": {"f": '=GL("7777",1,2)'}})
    assert "a" not in stored(ctx)["B2"]
    with org_context(ctx["org"]):
        later = account(ctx["org"], "7777", "Bank charges")
    save(ctx, {"B2": {"f": '=GL("7777",1,2)', "z": "currency"}}, base=1)
    assert stored(ctx)["B2"]["a"] == {"7777": str(later.public_id)}


def test_literal_codes_and_rewrite() -> None:
    codes = literal_codes('=GL("5000",1,2)+TB("1000:1999",3)+GLBAL(A5,1)+gl( "6100" ,1,2)')
    assert sorted(codes) == ["5000", "6100"]
    assert literal_codes('=TB("*",1)+GLTAX("5000",1,2)') == []
    assert literal_codes("=GL(") == []
    text = '=gl( "5000" ,1,2)&"5000"&GLTAX("5000",1,2)&TB("5000",3)&SUM(5000)'
    assert (
        rewrite_codes(text, {"5000": "5010"})
        == '=gl( "5010" ,1,2)&"5000"&GLTAX("5000",1,2)&TB("5010",3)&SUM(5000)'
    )


def test_show_and_bind_without_a_chart_change(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        chart = Chart(ctx["org"])
    cell = bind({"f": FORMULA}, None, chart)
    assert show(cell, chart) is cell  # nothing renumbered: unchanged
    assert bind("text", None, chart) == "text"


def test_validation_of_the_stored_references() -> None:
    validate_cell("A1", {"f": '=GL("5000",1,2)', "a": {"5000": "x"}})
    for bad in ({"v": 1, "a": {"5000": "x"}}, {"f": "=1", "a": []}, {"f": "=1", "a": {"": "x"}}):
        with pytest.raises(ValidationError) as caught:
            validate_cell("A1", bad)
        assert caught.value.code == "sheets.cell.accounts"
