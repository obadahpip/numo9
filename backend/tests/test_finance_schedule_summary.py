"""FN-02-T09 — summary service: payment, count, total interest, total cost, payoff date, YTD
interest (calendar and fiscal) and remaining interest, against the summary fixtures
(``tests/fixtures/finance/schedule_summaries.yaml``, worked out from the reference lines)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
import yaml

from numo9.finance.schedule import (
    BalanceEvent,
    ScheduleLine,
    fiscal_year_start,
    generate_schedule,
    loc_schedule,
    summarise,
)
from tests import loan_summary_reference
from tests.loan_schedule_helpers import day, load, terms_of

D = Decimal
CASES: list[dict[str, Any]] = yaml.safe_load(loan_summary_reference.OUT.read_text("utf-8"))["cases"]


def _lines(name: str) -> tuple[list[ScheduleLine], Decimal | None]:
    """The engine's lines of a fixture loan (the stored fixture lines for a loan with an event,
    which the recalculation engine of FN-02-T10 produces)."""
    data = load(name)
    if data["terms"]["payment_type"] == "line_of_credit":
        events = [
            BalanceEvent(day(e["date"]), D(e["amount"]) * (1 if e["kind"] == "draw" else -1))
            for e in data["events"]
        ]
        loc = loc_schedule(
            day(data["terms"]["disbursement_date"]),
            [day(d) for d in data["expected"]["statement_dates"]],
            events,
            D(data["terms"]["nominal_rate"]),
        )
        return list(loc.lines), None
    if data.get("events"):
        lines = [
            ScheduleLine(
                n=row["n"],
                due=day(row.get("due", row["date"])),
                date=day(row["date"]),
                **{
                    k: D(row[k])
                    for k in (
                        "opening",
                        "payment",
                        "interest",
                        "principal",
                        "closing",
                        "cumulative_interest",
                    )
                },
            )
            for row in data["lines"]
        ]
        return lines, D(data["expected"]["payments"][0])
    schedule = generate_schedule(terms_of(data))
    return list(schedule.lines), schedule.payment


def _as_text(value: object) -> object:
    if isinstance(value, (Decimal, dt.date)):
        return str(value)
    return value


@pytest.mark.parametrize(
    "case", CASES, ids=lambda c: f"{c['loan']}@{c['as_of']}/{c['fiscal_year_end']}"
)
def test_summary_fixtures(case: dict[str, Any]) -> None:
    lines, payment = _lines(case["loan"])
    month, dom = (int(x) for x in case["fiscal_year_end"].split("-"))
    summary = summarise(
        lines,
        as_of=day(case["as_of"]),
        payment=payment,
        fiscal_year_end=(month, dom),
        fees=D(case["fees"]),
    )
    got = {name: _as_text(getattr(summary, name)) for name in case["expected"]}
    assert got == case["expected"]


def test_fixture_file_is_what_the_reference_writes() -> None:
    assert loan_summary_reference.summaries() == {"cases": CASES}


def test_fiscal_year_start() -> None:
    assert fiscal_year_start(dt.date(2027, 6, 15), (3, 31)) == dt.date(2027, 4, 1)
    assert fiscal_year_start(dt.date(2027, 3, 31), (3, 31)) == dt.date(2026, 4, 1)  # year end day
    assert fiscal_year_start(dt.date(2027, 4, 1), (3, 31)) == dt.date(2027, 4, 1)
    assert fiscal_year_start(dt.date(2027, 1, 1), (12, 31)) == dt.date(2027, 1, 1)
    assert fiscal_year_start(dt.date(2029, 3, 14), (2, 29)) == dt.date(2029, 3, 1)  # 28 Feb
    assert fiscal_year_start(dt.date(2028, 3, 14), (2, 29)) == dt.date(2028, 3, 1)  # leap: 29 Feb
    with pytest.raises(ValueError, match="fiscal year end"):
        fiscal_year_start(dt.date(2027, 1, 1), (13, 1))


def test_empty_and_revolving() -> None:
    empty = summarise([], as_of=dt.date(2027, 1, 1))
    assert (empty.count, empty.total_interest, empty.payoff_date, empty.balance) == (
        0,
        D("0.00"),
        None,
        D("0.00"),
    )
    lines, _ = _lines("loc_daily")
    loc = summarise(lines, as_of=dt.date(2027, 12, 31))
    assert loc.payment is None and loc.payoff_date is None  # a balance stays: not paid off
    assert loc.balance == D("10000.00") and loc.interest_ytd_calendar == D("330.86")
