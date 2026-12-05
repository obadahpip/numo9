"""L-02-T04 — GL, GLBAL, TB, GLTAX and ASSETNBV in the server evaluator.

Acceptance: each function's fixture is correct (sheets-ledger-functions.md §1 – §3), plus the
T03 acceptance on values: a renumbered account (5000 → 5010) keeps its value.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest

from numo9.ledger.models import JournalEntry
from numo9.ledger.renumber import renumber_account
from numo9.ledger.validation import LineSpec
from numo9.sheets.accounts import bind
from numo9.sheets.formula import recalculate
from numo9.sheets.formula.values import to_json
from numo9.sheets.ledger import Chart
from numo9.sheets.ledger_functions import ledger_scope
from numo9.tax.models import TaxLine
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.ledger_helpers import account
from tests.sheet_ledger_helpers import D, Ledger, build_ledger, post

pytestmark = pytest.mark.django_db

YEAR = '"2026-01-01","2026-12-31"'


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple Bakery Inc.")


@pytest.fixture(autouse=True)
def _active(org: Organisation) -> Iterator[None]:
    with org_context(org):
        yield


@pytest.fixture
def ledger(org: Organisation) -> Ledger:
    return build_ledger(org)


def value(org: Organisation, formula: str, cells: dict[str, Any] | None = None) -> Any:
    sheet = {**(cells or {}), "Z1": {"f": formula}} if formula else dict(cells or {})
    with ledger_scope(org, system=True):
        found = recalculate({"Sheet1": sheet})
    return to_json(found[("Sheet1", "Z1")])


def err(code: str) -> dict[str, str]:
    return {"error": code}


def test_gl_movements(ledger: Ledger, org: Organisation) -> None:
    assert value(org, f'=GL("5000",{YEAR})') == 2400
    assert value(org, f'=GL("4000:4999",{YEAR})') == -10000  # the reversed sale nets out
    assert value(org, '=GL("1000",46022+1,46387)') == 2584.6  # date serials (2026)
    assert value(org, '=GL("1000","2026-07-01","2026-09-30")') == -6000
    assert value(org, f'=GL("6400",{YEAR},"tax")') == 1500
    assert value(org, f'=GL("6400",{YEAR},"TAX")') == 1500
    assert value(org, f'=GL("6400",{YEAR},"both")') == 0
    assert value(org, f'=GL("6400",{YEAR},)') == 1000  # empty book → accounting
    assert value(org, f"=GL(5000,{YEAR})") == 2400  # a number is its text form
    assert value(org, f"=GL(B1,{YEAR})", {"B1": 5100}) == 315.4  # a code from a cell
    assert value(org, f'=GL("9000:9999",{YEAR})') == 0  # a range with no account
    assert value(org, f'=-GL("4000",{YEAR})+GL("5000:5999",{YEAR})') == 12715.4


def test_glbal_and_tb(ledger: Ledger, org: Organisation) -> None:
    assert value(org, '=GLBAL("1000","2026-12-31")') == 2584.6
    assert value(org, '=GLBAL("1000","2027-12-31")') == 2634.6  # the 2027 sale
    assert value(org, '=GLBAL("1810","2026-12-31","tax")') == -1500
    assert value(org, '=GLBAL("1000","2026-03-14")') == 0
    assert value(org, '=TB("*","2026-12-31")') == 0
    assert value(org, '=TB("*","2026-12-31","tax")') == 0
    assert value(org, '=TB("5000:6999","2026-12-31","tax")') == 4215.4
    assert value(org, '=TB("5000","2026-12-31")') == 2400


def test_argument_errors(ledger: Ledger, org: Organisation) -> None:
    assert value(org, f'=GL("7777",{YEAR})') == err("#N/A")
    assert value(org, '=GL("5000","2026-13-01","2026-12-31")') == err("#VALUE!")
    assert value(org, '=GL("5000","31/12/2026","2026-12-31")') == err("#VALUE!")
    assert value(org, '=GL("5000","2026-12-31","2026-01-01")') == err("#VALUE!")
    assert value(org, '=GL("5000",TRUE,"2026-01-01")') == err("#VALUE!")
    assert value(org, '=GLBAL("5000",-5)') == err("#VALUE!")
    assert value(org, f'=GL("5000",{YEAR},"cash")') == err("#VALUE!")
    assert value(org, f'=GL("*",{YEAR})') == err("#VALUE!")
    assert value(org, f'=GL("",{YEAR})') == err("#VALUE!")
    assert value(org, f'=GL("5000:",{YEAR})') == err("#VALUE!")
    assert value(org, f"=GL(1/0,{YEAR})") == err("#DIV/0!")
    assert value(org, '=GL("5000","2026-01-01")') == err("#ERROR!")
    assert value(org, '=GLTAX("x",1,2,3)') == err("#ERROR!")


def test_without_a_ledger_scope_the_value_is_na(ledger: Ledger) -> None:
    found = recalculate({"Sheet1": {"A1": {"f": f'=GL("5000",{YEAR})'}}})
    assert to_json(found[("Sheet1", "A1")]) == err("#N/A")


def test_a_renumbered_account_keeps_its_value(ledger: Ledger, org: Organisation) -> None:
    cell = bind({"f": f'=GL("5000",{YEAR})'}, None, Chart(org))
    renumber_account(ledger.acc["rent"], "5010")
    newcomer = account(org, "5000", "Rent — storage")
    post(
        LineSpec(newcomer, debit=D("99.00")),
        LineSpec(ledger.acc["cash"], credit=D("99.00")),
        date=dt.date(2026, 5, 1),
    )
    assert value(org, "", {"Z1": cell}) == 2400  # still the renumbered account
    assert value(org, f'=GL("5000",{YEAR})') == 99  # an unbound code: today's holder


def _tax_line(entry: JournalEntry, code: str, kind: str, tax: str, side: str = "sales") -> None:
    TaxLine(
        organisation=entry.organisation,
        entry=entry,
        line_no=1,
        date=entry.date,
        side=side,
        code=code,
        kind=kind,
        tax=Decimal(tax),
        basis=Decimal(tax) * 10,
    ).save()


def test_gltax(ledger: Ledger, org: Organisation) -> None:
    entry = JournalEntry.objects.filter(date=dt.date(2026, 3, 15)).first()
    assert entry is not None
    _tax_line(entry, "sales.ON.standard", "hst", "1300.00")
    later = JournalEntry.objects.filter(date=dt.date(2026, 6, 30)).first()
    assert later is not None
    _tax_line(later, "purchase.QC.standard", "qst", "31.46", side="purchase")
    _tax_line(later, "sales.ON.standard", "hst", "-130.00")
    assert value(org, f'=GLTAX("sales.ON.standard",{YEAR})') == 1170
    assert value(org, '=GLTAX("SALES.on.standard","2026-01-01","2026-03-31")') == 1300
    assert value(org, f'=GLTAX("gst_hst",{YEAR})') == 1170
    assert value(org, f'=GLTAX("qst",{YEAR})') == 31.46
    assert value(org, f'=GLTAX("sales.zero_rated",{YEAR})') == 0
    assert value(org, '=GLTAX("qst","2026-12-31","2026-01-01")') == err("#VALUE!")
    assert value(org, f'=GLTAX("",{YEAR})') == err("#VALUE!")


def test_assetnbv_register_and_ucc() -> None:
    from tests.asset_helpers import org_with_chart
    from tests.cca_helpers import pool
    from tests.depreciation_helpers import registered_asset

    org = org_with_chart("Refined Interiors Inc.")
    with org_context(org):
        registered_asset(org)  # Furniture and fixtures, 10,000.00 from 1 Jul 2026
        assert value(org, '=ASSETNBV("Furniture and fixtures","2026-12-31")') == 10000
        assert value(org, '=ASSETNBV("furniture AND fixtures","2026-06-01")') == 0
        assert value(org, '=ASSETNBV("*","2026-12-31")') == 10000
        assert value(org, '=ASSETNBV("Spaceships","2026-12-31")') == err("#N/A")
        assert value(org, '=ASSETNBV("*","2026-12-31","both")') == err("#VALUE!")
        pool(
            org,
            2025,
            "8",
            opening_ucc="8000.00",
            max_cca="1600.00",
            claim="1600.00",
            closing_ucc="6400.00",
        )
        assert value(org, '=ASSETNBV("8","2026-06-30","tax")') == 6400
        assert value(org, '=ASSETNBV("Class 8","2026-06-30","tax")') == 6400
        assert value(org, '=ASSETNBV("Furniture and fixtures","2026-06-30","tax")') == 6400
        assert value(org, '=ASSETNBV("8","2025-06-30","tax")') == err("#N/A")
        assert value(org, '=ASSETNBV("10","2026-06-30","tax")') == err("#N/A")
