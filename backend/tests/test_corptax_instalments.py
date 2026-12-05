"""G-08-T10 — step 8: the next-year instalment schedule per the data rules (dates and amounts)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from numo9.corptax.rates import rules
from numo9.corptax.steps import InstalmentSteps, instalment_steps

D = Decimal


def schedule(
    total: str, *, small: bool = True, income: str = "170000.00", year_end: dt.date | None = None
) -> InstalmentSteps:
    return instalment_steps(
        total_tax=D(total),
        year_end=year_end or dt.date(2026, 12, 31),
        ccpc_small_business=small,
        taxable_income=D(income),
        rules=rules(),
    )


def test_t2_fixture_quarterly() -> None:
    steps = schedule("19883.01")
    assert steps.required and steps.frequency == "quarterly"
    assert steps.schedule == (
        (dt.date(2027, 3, 31), D("4970.75")),
        (dt.date(2027, 6, 30), D("4970.75")),
        (dt.date(2027, 9, 30), D("4970.75")),
        (dt.date(2027, 12, 31), D("4970.76")),
    )
    assert steps.total == D("19883.01")


def test_monthly_when_not_a_small_ccpc() -> None:
    steps = schedule("60000.00", small=False, income="600000.00")
    assert steps.frequency == "monthly" and len(steps.schedule) == 12
    assert steps.schedule[0] == (dt.date(2027, 1, 31), D("5000.00"))
    assert steps.schedule[1][0] == dt.date(2027, 2, 28)
    assert steps.schedule[-1][0] == dt.date(2027, 12, 31)
    assert schedule("60000.00", small=True, income="500000.01").frequency == "monthly"


def test_threshold_from_the_data() -> None:
    assert schedule("3000.00").as_dict() == {
        "required": False,
        "frequency": "none",
        "basis": "3000.00",
        "threshold": "3000.00",
        "schedule": [],
        "total": "0.00",
    }
    assert schedule("3000.01").required


def test_march_year_end_and_rounding() -> None:
    steps = schedule("10000.00", small=False, year_end=dt.date(2026, 3, 31))
    assert steps.schedule[0] == (dt.date(2026, 4, 30), D("833.33"))
    assert steps.schedule[-1] == (dt.date(2027, 3, 31), D("833.37"))
    assert steps.total == D("10000.00")
