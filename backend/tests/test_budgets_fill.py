"""K-04-T03 — fill helpers: copy last year's actuals, % change, spread evenly / by last year's
pattern.

Acceptance: spread 12,000 even → 1,000 a month. Also: cents that don't divide go to the last
month (the months add up to the total), seasonal spread in proportion to last year's months and
even without any activity, % change half-up and never below −100 %, last year's actuals in the
natural sign per account (revenue credits, expense debits), per project or the whole account, in
the budget's book only, posted lines only.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.budgets.fill import (
    RowKey,
    change_by_percent,
    fill,
    last_year_actuals,
    spread_even,
    spread_seasonal,
)
from numo9.budgets.models import BudgetError
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.budget_helpers import budget, chart
from tests.project_helpers import project

pytestmark = pytest.mark.django_db
D = Decimal


def test_spread_12000_even_is_1000_a_month() -> None:
    assert spread_even(D("12000"), 12) == [D("1000.00")] * 12


def test_spread_even_puts_leftover_cents_in_the_last_month() -> None:
    months = spread_even(D("1000"), 12)
    assert months[:11] == [D("83.33")] * 11 and months[11] == D("83.37")
    assert sum(months) == D("1000.00")
    negative = spread_even(D("-100"), 3)
    assert negative == [D("-33.33"), D("-33.33"), D("-33.34")] and sum(negative) == D("-100")
    assert spread_even(D("5"), 0) == []


def test_spread_seasonal_follows_last_years_pattern() -> None:
    weights = [D("100"), D("300"), D("0"), D("600")]
    assert spread_seasonal(D("2000"), weights) == [
        D("200.00"),
        D("600.00"),
        D("0.00"),
        D("1200.00"),
    ]
    odd = spread_seasonal(D("100"), [D("1"), D("1"), D("1")])
    assert sum(odd) == D("100.00") and odd[-1] == D("33.34")
    # a refund month (negative actual) still weighs by its size
    assert spread_seasonal(D("30"), [D("-10"), D("20")]) == [D("10.00"), D("20.00")]


def test_spread_seasonal_without_activity_spreads_evenly() -> None:
    assert spread_seasonal(D("12000"), [D("0")] * 12) == [D("1000.00")] * 12


def test_change_by_percent() -> None:
    assert change_by_percent([D("1000"), D("333.33")], D("5")) == [D("1050.00"), D("350.00")]
    assert change_by_percent([D("10.05")], D("-50")) == [D("5.03")]
    assert change_by_percent([D("80")], D("-100")) == [D("0.00")]
    with pytest.raises(BudgetError):
        change_by_percent([D("1")], D("-101"))


@pytest.fixture
def books() -> dict[str, Any]:
    """2025 actuals: sales 1,000 in March (500 of it RENO-24) and a 100 credit note in March;
    materials 400 in March, 200 in July; a tax-only line and a draft, which don't count."""
    from numo9.ledger.services import post_journal, save_draft
    from numo9.ledger.validation import JournalSpec, LineSpec

    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    accounts = chart(org)
    reno = project(org)
    with org_context(org):

        def post(day: dt.date, *lines: LineSpec, **spec: Any) -> None:
            post_journal(JournalSpec(date=day, lines=lines, **spec))

        post(
            dt.date(2025, 3, 10),
            LineSpec(accounts["ar"], debit=D("1000")),
            LineSpec(accounts["sales"], credit=D("500")),
            LineSpec(accounts["sales"], credit=D("500"), project=reno),
        )
        post(
            dt.date(2025, 3, 20),
            LineSpec(accounts["sales"], debit=D("100")),
            LineSpec(accounts["ar"], credit=D("100")),
        )
        post(
            dt.date(2025, 3, 5),
            LineSpec(accounts["materials"], debit=D("400"), project=reno),
            LineSpec(accounts["bank"], credit=D("400")),
        )
        post(
            dt.date(2025, 7, 5),
            LineSpec(accounts["materials"], debit=D("200")),
            LineSpec(accounts["bank"], credit=D("200")),
        )
        post(
            dt.date(2026, 3, 5),  # this year: not last year
            LineSpec(accounts["materials"], debit=D("999")),
            LineSpec(accounts["bank"], credit=D("999")),
        )
        save_draft(
            JournalSpec(
                date=dt.date(2025, 3, 6),
                lines=(
                    LineSpec(accounts["materials"], debit=D("50")),
                    LineSpec(accounts["bank"], credit=D("50")),
                ),
            )
        )
    return {"org": org, "reno": reno, **accounts}


def test_last_year_actuals_in_natural_sign(books: dict[str, Any]) -> None:
    made = budget(books["org"])
    sales = RowKey(books["sales"].pk, None)
    sales_reno = RowKey(books["sales"].pk, books["reno"].pk)
    materials = RowKey(books["materials"].pk, None)
    with org_context(books["org"]):
        found = last_year_actuals(made, [sales, sales_reno, materials])
    assert found[sales][2] == D("900.00") and sum(found[sales]) == D("900.00")
    assert found[sales_reno][2] == D("500.00") and sum(found[sales_reno]) == D("500.00")
    assert found[materials][2] == D("400.00") and found[materials][6] == D("200.00")
    assert sum(found[materials]) == D("600.00")  # the draft and this year's line are out


def test_last_year_actuals_read_the_budgets_book_only(books: dict[str, Any]) -> None:
    tax = budget(books["org"], "Tax plan", book="tax")
    with org_context(books["org"]):
        found = last_year_actuals(tax, [RowKey(books["materials"].pk, None)])
    assert sum(found[RowKey(books["materials"].pk, None)]) == D("600.00")  # "both" lines count


def test_fill_runs_each_helper_over_rows(books: dict[str, Any]) -> None:
    made = budget(books["org"])
    key = RowKey(books["materials"].pk, None)
    with org_context(books["org"]):
        copied = fill(made, "copy_actuals", [{"key": key}])[0]["amounts"]
        assert copied[2] == D("400.00") and copied[6] == D("200.00")
        even = fill(made, "spread_even", [{"key": key}], total=D("12000"))[0]["amounts"]
        assert even == [D("1000.00")] * 12
        own_total = fill(made, "spread_even", [{"key": key, "amounts": ["600", "600"]}])
        assert own_total[0]["amounts"] == [D("100.00")] * 12
        seasonal = fill(made, "spread_seasonal", [{"key": key}], total=D("3000"))[0]["amounts"]
        assert seasonal[2] == D("2000.00") and seasonal[6] == D("1000.00")
        raised = fill(made, "percent", [{"key": key, "amounts": ["100"] * 12}], percent=D("10"))
        assert raised[0]["amounts"] == [D("110.00")] * 12
        with pytest.raises(BudgetError):
            fill(made, "percent", [{"key": key}])
        with pytest.raises(BudgetError):
            fill(made, "guess", [{"key": key}])
