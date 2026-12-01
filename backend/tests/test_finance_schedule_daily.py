"""FN-02-T08 — daily-basis / line-of-credit interest: actual/365 on end-of-day balances from draws
and repayments, rounded once per period. The LOC fixture's interest is matched exactly, line by
line; random lines of credit agree with the independent reference calculator A."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.finance.schedule import (
    BalanceEvent,
    Compounding,
    LoanTerms,
    RateStep,
    RateTimeline,
    WeekendCalendar,
    days_interest,
    generate_schedule,
    loc_schedule,
)
from tests import loan_reference_calculators as ref
from tests.loan_schedule_helpers import day, load

D = Decimal


def _loc_rows(name: str) -> tuple[dict[str, object], list[dict[str, str | int]]]:
    data = load(name)
    t = data["terms"]
    events = [
        BalanceEvent.draw(day(e["date"]), e["amount"])
        if e["kind"] == "draw"
        else BalanceEvent.repayment(day(e["date"]), e["amount"])
        for e in data["events"]
    ]
    schedule = loc_schedule(
        day(t["disbursement_date"]),
        [day(d) for d in data["expected"]["statement_dates"]],
        events,
        D(t["nominal_rate"]),
    )
    rows: list[dict[str, str | int]] = []
    for line in schedule.lines:
        rows.append(
            {
                "n": line.n,
                "date": line.date.isoformat(),
                "days": line.days,
                **{
                    name: str(getattr(line, name))
                    for name in (
                        "opening",
                        "draws",
                        "repayments",
                        "payment",
                        "interest",
                        "principal",
                        "closing",
                        "cumulative_interest",
                    )
                },
            }
        )
    summary = {
        "count": schedule.count,
        "total_interest": str(schedule.total_interest),
        "total_paid": str(schedule.total_paid),
        "closing_balance": str(schedule.closing_balance),
        "periodic_rates": [str(schedule.daily_rate)],
    }
    return summary, rows


def test_loc_fixture_interest_exact() -> None:
    data = load("loc_daily")
    summary, rows = _loc_rows("loc_daily")
    assert rows == data["lines"]
    expected = data["expected"]
    assert summary == {k: expected[k] for k in summary}
    assert [r["interest"] for r in rows] == ["126.55", "112.46", "91.85"]


def test_days_interest_actual_365() -> None:
    rates = RateTimeline("0.0745")
    # 25,000 for 28 days: 25,000 × 0.0745 × 28 / 365 = 142.876… → 142.88
    assert days_interest(D("25000.00"), dt.date(2027, 2, 1), dt.date(2027, 2, 28), rates) == D(
        "142.88"
    )
    # a leap year still divides by 365: 366 days of 10,000 at 3.65 % = 366.00
    leap = days_interest(
        D("10000.00"), dt.date(2028, 1, 1), dt.date(2028, 12, 31), RateTimeline("0.0365")
    )
    assert leap == D("366.00")
    assert days_interest(D("1.00"), dt.date(2027, 1, 2), dt.date(2027, 1, 1), rates) == 0


def test_a_rate_change_splits_the_period_by_days() -> None:
    rates = RateTimeline("0.0365", [RateStep(dt.date(2027, 1, 11), D("0.073"))])
    assert rates.segments(dt.date(2027, 1, 1), dt.date(2027, 1, 31)) == [
        (10, D("0.0365")),
        (21, D("0.073")),
    ]
    # 10,000 × (10 × 0.0365 + 21 × 0.073) / 365 = 10.00 + 42.00
    assert days_interest(D("10000.00"), dt.date(2027, 1, 1), dt.date(2027, 1, 31), rates) == D(
        "52.00"
    )
    schedule = loc_schedule(
        dt.date(2027, 1, 1),
        [dt.date(2027, 1, 31)],
        [BalanceEvent.draw(dt.date(2027, 1, 1), "10000.00")],
        "0.0365",
        rate_changes=[RateStep(dt.date(2027, 1, 11), D("0.073"))],
    )
    assert schedule.lines[0].interest == D("52.00")


def test_same_day_draw_and_repayment_and_opening_balance() -> None:
    schedule = loc_schedule(
        dt.date(2027, 3, 1),
        [dt.date(2027, 3, 31)],
        [
            BalanceEvent.draw(dt.date(2027, 3, 10), "500.00"),
            BalanceEvent.repayment(dt.date(2027, 3, 10), "200.00"),
        ],
        "0.0365",
        opening_balance=D("1000.00"),
    )
    line = schedule.lines[0]
    assert (line.draws, line.repayments, line.principal) == (D("500.00"), D("200.00"), D("-300.00"))
    assert (line.opening, line.closing) == (D("1000.00"), D("1300.00"))
    # 1,000 × 9 days + 1,300 × 22 days = 37,600 balance-days × 0.0001 = 3.76
    assert line.interest == D("3.76")
    assert line.payment == D("203.76")


def test_loc_refusals() -> None:
    with pytest.raises(ValueError, match="in order"):
        loc_schedule(dt.date(2027, 1, 1), [dt.date(2027, 2, 1), dt.date(2027, 1, 31)], [], "0.05")
    with pytest.raises(ValueError, match="opening balance"):
        loc_schedule(
            dt.date(2027, 1, 5),
            [dt.date(2027, 1, 31)],
            [BalanceEvent.draw(dt.date(2027, 1, 1), "1.00")],
            "0.05",
        )


def test_daily_basis_term_loan_counts_actual_days() -> None:
    """A term loan on the daily balance: interest runs from the disbursement (then the previous
    actual payment) date to the actual payment date — a rolled date earns the extra days."""
    terms = LoanTerms(
        D("12000.00"),
        D("0.073"),
        3,
        dt.date(2027, 1, 30),  # a Saturday: rolls to Monday 1 Feb
        compounding=Compounding.DAILY,
        disbursement_date=dt.date(2027, 1, 1),
        business_day_roll=True,
        daily_basis=True,
        calendar=WeekendCalendar(),
    )
    lines = generate_schedule(terms).lines
    assert lines[0].date == dt.date(2027, 2, 1)
    # 12,000 × 0.073 × 31 / 365 = 74.40 (1 Jan … 31 Jan, the payment day 1 Feb excluded)
    assert lines[0].interest == D("74.40")
    days_2 = (lines[1].date - lines[0].date).days
    expected_2 = (lines[1].opening * D("0.073") * days_2 / 365).quantize(D("0.01"))
    assert lines[1].interest == expected_2
    assert lines[-1].closing == 0
    with pytest.raises(ValueError, match="disbursement date"):
        LoanTerms(D("100.00"), D("0.05"), 3, dt.date(2027, 1, 1), daily_basis=True)


@settings(max_examples=150, deadline=None)
@given(
    rate=st.decimals(min_value=D("0"), max_value=D("0.25"), places=4),
    moves=st.lists(
        st.tuples(
            st.integers(min_value=0, max_value=89),
            st.booleans(),
            st.decimals(min_value=D("0.01"), max_value=D("50000.00"), places=2),
        ),
        max_size=12,
    ),
)
def test_matches_reference_calculator_a(
    rate: Decimal, moves: list[tuple[int, bool, Decimal]]
) -> None:
    opening = dt.date(2027, 1, 4)
    statements = (dt.date(2027, 1, 31), dt.date(2027, 2, 28), dt.date(2027, 3, 31))
    loc_events = tuple(
        ref.LocEvent(
            opening + dt.timedelta(days=offset), "draw" if draw else "repayment", str(amount)
        )
        for offset, draw, amount in sorted(moves, key=lambda m: m[0])
    )
    spec = ref.Spec(
        id="h",
        title="",
        currency="CAD",
        principal="0.00",
        nominal_rate=str(rate),
        compounding="daily",
        payment_frequency="monthly",
        payments=3,
        disbursement_date=opening,
        first_payment_date=statements[0],
        payment_type="line_of_credit",
        loc_events=loc_events,
        statement_dates=statements,
    )
    reference = ref.calculate_a(spec)
    schedule = loc_schedule(
        opening,
        statements,
        [
            BalanceEvent(e.date, D(e.amount) if e.kind == "draw" else -D(e.amount))
            for e in loc_events
        ],
        rate,
    )
    assert [(ln.interest, ln.closing, ln.payment) for ln in reference.lines] == [
        (ln.interest, ln.closing, ln.payment) for ln in schedule.lines
    ]
