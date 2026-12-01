"""FN-02-T12 — version diff service: changed / added / removed payments with the fields that moved,
totals of both versions and the delta, against the diff fixtures
(``tests/fixtures/finance/schedule_diffs.yaml``, worked out from reference calculator A)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
import yaml

from numo9.finance import schedules
from numo9.finance.disbursement import disburse
from numo9.finance.schedule import (
    ChangeKind,
    Event,
    ExtraPayment,
    RateChange,
    diff,
    generate_schedule,
    project,
)
from numo9.finance.status import activate
from tests import loan_diff_reference
from tests.finance_helpers import car_loan, chart_org
from tests.loan_schedule_helpers import day, load, terms_of

D = Decimal
CASES: list[dict[str, Any]] = yaml.safe_load(loan_diff_reference.OUT.read_text("utf-8"))["cases"]
EVENTS: dict[str, Event] = {
    "early_repayment": ExtraPayment(day("2027-12-01"), D("5000.00")),
    "rate_change": RateChange(day("2027-11-01"), D("0.075")),
}


def _text(value: object) -> object:
    return value.isoformat() if isinstance(value, dt.date) else str(value)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["loan"])
def test_diff_fixture(case: dict[str, Any]) -> None:
    terms = terms_of(load(case["loan"]))
    before = generate_schedule(terms)
    after = project(terms, [EVENTS[case["loan"]]])
    result = diff(before.lines, after.lines)
    assert [
        {"n": c.n, "kind": c.kind.value, "fields": [f for f in c.fields if f != "status"]}
        for c in result.changes
    ] == case["changes"]
    for side in ("before", "after"):
        totals = getattr(result, side)
        assert {
            k: _text(getattr(totals, k)) if k != "count" else totals.count for k in case[side]
        } == case[side]
    delta = result.delta
    assert {
        "count": delta.count,
        "total_interest": str(delta.total_interest),
        "total_paid": str(delta.total_paid),
        "payoff_days": delta.payoff_days,
    } == case["delta"]


def test_early_repayment_reads_as_interest_saved() -> None:
    terms = terms_of(load("early_repayment"))
    result = diff(generate_schedule(terms).lines, project(terms, [EVENTS["early_repayment"]]).lines)
    assert result.first_changed == 12
    assert result.interest_saved == D("835.30")
    assert {c.kind for c in result.changes if c.n > 39} == {ChangeKind.REMOVED}
    twelfth = result.changes[0]
    assert twelfth.before is not None and twelfth.after is not None
    assert twelfth.after.payment - twelfth.before.payment == D("5000.00")


def test_no_change_and_added_lines() -> None:
    lines = generate_schedule(terms_of(load("car_loan"))).lines
    same = diff(lines, lines)
    assert same.changes == () and same.first_changed is None and same.delta.count == 0
    longer = diff(lines[:50], lines)
    assert [c.kind for c in longer.changes] == [ChangeKind.ADDED] * 10
    assert longer.before.payoff_date is None and longer.delta.payoff_days is None


@pytest.mark.django_db
def test_version_diff_of_stored_versions() -> None:
    loan = activate(disburse(car_loan(chart_org())))
    v1 = schedules.ensure_schedule(loan)
    result = schedules.commit(loan, ExtraPayment(dt.date(2027, 6, 1), D("5000.00")), "Bonus", None)
    assert result.version is not None
    stored = schedules.version_diff(v1, result.version)
    assert stored.first_changed == 7
    assert stored.delta == result.diff.delta
    assert stored.changed_numbers == result.diff.changed_numbers
    assert stored.interest_saved > 0
