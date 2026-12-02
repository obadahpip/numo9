"""I-04-T05: the worked-example self-test — the template's example re-computed with the I-02
calculators and compared to the cent; a mismatch blocks publishing with the diff."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.assets.template_selftest import (
    SelfTestFailed,
    fiscal_periods,
    require_reproduced,
    self_test,
)
from numo9.assets.template_validation import RowData, WorkedExample, YearFigure

D = Decimal


def row(category: str, method: str, *, rate: str | None = None, life: int | None = None,
        convention: str = "full_month", residual: str = "0") -> RowData:  # fmt: skip
    return RowData(
        number=2,
        category=category,
        label="",
        book_method=method,
        rate=D(rate) if rate else None,
        life_months=life,
        convention=convention,
        residual_pct=D(residual),
        cca_class_no="8",
        half_year_rule=None,
    )


def example(category: str, cost: str, start: str, *years: tuple[int, str, str],
            year_end: tuple[int, int] = (12, 31)) -> WorkedExample:  # fmt: skip
    return WorkedExample(
        category=category,
        cost=D(cost),
        in_service_date=dt.date.fromisoformat(start),
        fiscal_year_end=year_end,
        years=tuple(YearFigure(y, D(c), D(n)) for y, c, n in years),
    )


ROWS = (row("furniture", "db", rate="20"), row("leasehold", "sl", life=60))
FURNITURE = example(
    "Furniture and fixtures",
    "10000.00",
    "2026-07-01",
    (2026, "1000.00", "9000.00"),
    (2027, "1800.00", "7200.00"),
    (2028, "1440.00", "5760.00"),
)


def test_client_furniture_example_reproduced_to_the_cent() -> None:
    result = self_test(ROWS, FURNITURE)
    assert result.ok and result.status == "passed" and result.method == "db"
    assert result.message == "Worked example reproduced to the cent."
    assert [(line.year, str(line.computed_charge)) for line in result.lines] == [
        (2026, "1000.00"),
        (2027, "1800.00"),
        (2028, "1440.00"),
    ]
    assert require_reproduced(ROWS, FURNITURE) == result


def test_straight_line_residual_half_month_and_31_march_year_end() -> None:
    # 6,000.00 less 10 % residual = 5,400.00 over 60 months, in service 20 Jul 2026 (half
    # month → August); years end 31 March: FY2027 = Aug…Mar 8 months = 720.00, then 1,080.00.
    rows = (row("leasehold", "sl", life=60, convention="half_month", residual="10"),)
    shown = example(
        "leasehold",
        "6000.00",
        "2026-07-20",
        (2027, "720.00", "5280.00"),
        (2028, "1080.00", "4200.00"),
        year_end=(3, 31),
    )
    result = self_test(rows, shown)
    assert result.ok, result.as_json()
    assert [(p.start, p.end) for p in fiscal_periods(shown)] == [
        (dt.date(2026, 4, 1), dt.date(2027, 3, 31)),
        (dt.date(2027, 4, 1), dt.date(2028, 3, 31)),
    ]


def test_declining_balance_rounding_to_the_cent() -> None:
    # 1,234.56 at 30 %, in service 20 Mar 2026 half month → April: 9/12 → 277.776 = 277.78;
    # 2027: 956.78 × 30 % = 287.034 = 287.03.
    rows = (row("vehicles", "db", rate="30", convention="half_month"),)
    shown = example(
        "vehicles", "1234.56", "2026-03-20", (2026, "277.78", "956.78"), (2027, "287.03", "669.75")
    )
    assert self_test(rows, shown).ok
    off_by_a_cent = example(
        "vehicles", "1234.56", "2026-03-20", (2026, "277.77", "956.79"), (2027, "287.03", "669.75")
    )
    assert self_test(rows, off_by_a_cent).status == "failed"


def test_mismatch_blocks_publish_with_the_diff() -> None:
    wrong = example(
        "furniture",
        "10000.00",
        "2026-07-01",
        (2026, "1000.00", "9000.00"),
        (2027, "1850.00", "7150.00"),
    )
    with pytest.raises(SelfTestFailed) as caught:
        require_reproduced(ROWS, wrong)
    result = caught.value.result
    assert caught.value.code == "assets.templates.self_test_failed"
    assert result.status == "failed" and "2027" in result.message
    diff = result.as_json()["lines"]
    assert diff[0]["ok"] is True
    assert diff[1] == {
        "year": 2027,
        "period_start": "2027-01-01",
        "period_end": "2027-12-31",
        "expected_charge": "1850.00",
        "computed_charge": "1800.00",
        "charge_difference": "-50.00",
        "expected_nbv": "7150.00",
        "computed_nbv": "7200.00",
        "nbv_difference": "50.00",
        "ok": False,
    }


def test_missing_example_or_row_blocks_publish() -> None:
    assert self_test(ROWS, None).status == "missing"
    with pytest.raises(SelfTestFailed) as caught:
        require_reproduced(ROWS, None)
    assert caught.value.code == "assets.templates.self_test_missing"
    boats = example("boats", "100.00", "2026-01-01", (2026, "1.00", "99.00"))
    assert self_test(ROWS, boats).status == "no_row"
    assert "boats" in self_test(ROWS, boats).message
