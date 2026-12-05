"""G-07-T05 — Schedule 100 / 125 aggregation from the tax-book trial balance, computed totals.

Acceptance (data validation): on the fixture 2599 = 3640 (total assets = total liabilities and
shareholder equity). Also: every line is the Σ of the tax-book figures of its accounts (the
accounting-only amortization is not in, the tax-only CCA is), contra accounts come out negative,
the computed totals and the retained-earnings roll, the tie-out to the K-07 tax-book trial balance
is 0.00 everywhere, a closed year exports the same lines as an open one, a blocked account is left
out (and blocks), a mapping dated after the year end doesn't apply, and the whole-dollar version
balances with its rounding on 3740.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.tax.gifi_export import GifiExport, build
from numo9.tax.gifi_mapping import set_mapping

from .asset_helpers import account
from .gifi_helpers import new_account, post, t2_year
from .period_close_helpers import close_books

pytestmark = pytest.mark.django_db

D = Decimal
YEAR_END = dt.date(2026, 12, 31)


@pytest.fixture
def books() -> dict[str, Any]:
    books = close_books()
    t2_year(books["org"])
    return books


def amounts(export: GifiExport, codes: list[str]) -> list[Decimal]:
    return [export.amount(code) for code in codes]


def test_2599_equals_3640_on_the_fixture(books: dict[str, Any]) -> None:
    export = build(books["org"], YEAR_END)
    assert export.amount("2599") == export.amount("3640") == D("128300.25")
    assert export.balanced and export.ready and export.blockers == []
    assert export.checks == {
        "no_blockers": True,
        "balance_sheet_balances": True,
        "ties_to_tax_book": True,
    }


def test_schedule_100_lines(books: dict[str, Any]) -> None:
    export = build(books["org"], YEAR_END)
    assert amounts(export, ["1002", "1063", "1599"]) == [
        D("111800.25"),
        D("-500.00"),
        D("111300.25"),
    ]
    assert amounts(export, ["1740", "1901", "2008", "2009"]) == [
        D("20000.00"),
        D("-3000.00"),  # accumulated CCA (tax book): negative
        D("20000.00"),
        D("-3000.00"),
    ]
    assert "1741" not in export.lines  # the accounting-only amortization is not in the tax book
    assert amounts(export, ["2620", "2680", "3139", "3143", "3450", "3499"]) == [
        D("999.99"),
        D("2500.00"),
        D("3499.99"),
        D("65000.00"),
        D("65000.00"),
        D("68499.99"),
    ]
    assert amounts(export, ["3500", "3660", "3680", "3700", "3849", "3600", "3620"]) == [
        D("10000.00"),
        D("25000.00"),
        D("29800.26"),
        D("5000.00"),
        D("49800.26"),  # 25,000.00 + 29,800.26 − 5,000.00
        D("49800.26"),
        D("59800.26"),
    ]
    assert {line.schedule for line in export.schedule(100)} == {100}
    retained = export.lines["3600"]
    assert [a.code for a in retained.accounts] == ["3200"]


def test_schedule_125_lines(books: dict[str, Any]) -> None:
    export = build(books["org"], YEAR_END)
    assert amounts(export, ["8000", "8089", "8299"]) == [D("80000.50")] * 3
    assert amounts(export, ["8320", "8518", "8519"]) == [
        D("30000.00"),
        D("30000.00"),
        D("50000.50"),
    ]
    assert amounts(export, ["8523", "8590", "8670", "8811", "8911"]) == [
        D("1200.25"),
        D("500.00"),
        D("3000.00"),  # CCA (tax) — not the 4,000.00 accounting amortization
        D("999.99"),
        D("12000.00"),
    ]
    assert amounts(export, ["9367", "9368", "9369", "9970", "9990", "9999"]) == [
        D("17700.24"),
        D("47700.24"),
        D("32300.26"),
        D("32300.26"),
        D("2500.00"),
        D("29800.26"),
    ]
    assert "9659" not in export.lines and "9998" not in export.lines  # no farming, no OCI
    eight670 = export.lines["8670"]
    assert [(a.code, a.amount) for a in eight670.accounts] == [("6520", D("3000.00"))]


def test_tie_out_to_tax_book_trial_balance(books: dict[str, Any]) -> None:
    export = build(books["org"], YEAR_END)
    assert export.tax_trial_balance.balanced
    rows = {row.key: (row.tax_book, row.export, row.difference) for row in export.tie_out}
    assert rows == {
        "assets": (D("128300.25"), D("128300.25"), D("0.00")),
        "liabilities": (D("68499.99"), D("68499.99"), D("0.00")),
        "equity": (D("59800.26"), D("59800.26"), D("0.00")),
        "net_income": (D("29800.26"), D("29800.26"), D("0.00")),
    }


def test_closed_year_exports_the_same_lines(books: dict[str, Any]) -> None:
    from numo9.ledger.period_close import close_year

    before = {code: line.amount for code, line in build(books["org"], YEAR_END).lines.items()}
    close_year(books["org"], YEAR_END, books["owner"])
    after = build(books["org"], YEAR_END)
    assert {code: line.amount for code, line in after.lines.items()} == before
    assert after.ready


def test_blocked_account_is_left_out_and_blocks(books: dict[str, Any]) -> None:
    org = books["org"]
    sundry = new_account(org, "6995", "Sundry", "operating_expense")
    post(org, [(sundry, "100.00", "0"), ("1010", "0", "100.00")])
    export = build(org, YEAR_END)
    assert [b.account.code for b in export.blockers] == ["6995"]
    assert not export.ready and not export.balanced
    assert export.amount("3640") - export.amount("2599") == D("100.00")  # the expense left out
    set_mapping(sundry, "9270")
    assert build(org, YEAR_END).ready


def test_mapping_in_force_on_the_export_date(books: dict[str, Any]) -> None:
    org = books["org"]
    set_mapping(account(org, "6130"), "8910", dt.date(2027, 1, 1))  # after the year end
    assert build(org, YEAR_END).amount("8911") == D("12000.00")
    set_mapping(account(org, "6130"), "8910", dt.date(2026, 7, 1))  # mid-year: in force at the end
    export = build(org, YEAR_END)
    assert export.amount("8910") == D("12000.00") and "8911" not in export.lines


def test_whole_dollars(books: dict[str, Any]) -> None:
    export = build(books["org"], YEAR_END, whole_dollars=True)
    assert all(line.amount == line.amount.to_integral_value() for line in export.lines.values())
    assert export.amount("2599") == export.amount("3640") == D("128300")
    assert export.amount("1002") == D("111800") and export.amount("8000") == D("80001")
    assert export.ties_out  # the tie-out is on the exact figures


def test_whole_dollar_rounding_goes_to_3740() -> None:
    books = close_books()
    org = books["org"]
    post(org, [("1010", "1.00", "0"), ("4000", "0", "0.50"), ("4530", "0", "0.50")])
    exact = build(org, YEAR_END)
    assert exact.balanced and exact.rounding == D("0.00") and "3740" not in exact.lines
    export = build(org, YEAR_END, whole_dollars=True)
    assert (export.amount("8000"), export.amount("8230"), export.amount("1002")) == (
        D("1"),
        D("1"),
        D("1"),
    )
    assert export.rounding == D("-1.00") and export.amount("3740") == D("-1.00")
    assert export.balanced and export.amount("3849") == D("1.00")
