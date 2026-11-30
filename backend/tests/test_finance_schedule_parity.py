"""FN-02-T13 — what-if projection (stateless) and the Python side of the TypeScript parity:
``frontend/src/finance/schedule/parity.json`` is exactly what the Python engine produces today
(the Vitest suite ``engine.test.ts`` checks the TypeScript port against the same file)."""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal

import pytest

from numo9.finance import schedules
from numo9.finance.disbursement import disburse
from numo9.finance.models import LoanScheduleVersion
from numo9.finance.schedule import ExtraPayment, generate_schedule, project
from numo9.finance.status import activate
from numo9.tenancy.context import org_context
from tests import loan_parity
from tests.finance_helpers import car_loan, chart_org

D = Decimal


def test_parity_file_is_what_the_engine_produces() -> None:
    assert loan_parity.OUT.exists(), "run: python -m tests.loan_parity --write"
    on_disk = json.loads(loan_parity.OUT.read_text(encoding="utf-8"))
    assert on_disk == json.loads(loan_parity.dump(loan_parity.parity())), (
        "the engine changed: regenerate with python -m tests.loan_parity --write"
    )


def test_every_what_if_case_is_exact() -> None:
    """The browser's preview equals the server only when nothing recorded changes the schedule
    after the slider's first payment; every parity case is such a case."""
    assert all(case["start"]["exact"] for case in loan_parity.parity()["whatIf"])


@pytest.mark.django_db
def test_what_if_is_stateless_and_matches_the_engine() -> None:
    loan = activate(disburse(car_loan(chart_org())))
    schedules.ensure_schedule(loan)
    with org_context(loan.organisation):
        before = LoanScheduleVersion.objects.filter(loan=loan).count()
    result = schedules.what_if(loan, D("692.88"), as_of=dt.date(2027, 6, 15))
    with org_context(loan.organisation):
        assert LoanScheduleVersion.objects.filter(loan=loan).count() == before  # nothing saved
    assert result.kept == 7 and result.start.n == 8 and result.start.exact
    terms = schedules.terms_for(loan)
    v1 = generate_schedule(terms).lines
    expected = project(
        terms,
        [ExtraPayment(dt.date(2027, 7, 1), D("692.88"), recurring=True, from_n=8)],
        kept=v1[:7],
    )
    assert result.projection.lines == expected.lines
    assert result.projection.payoff_date == dt.date(2029, 7, 1)
    assert result.payments_saved == 28
    assert result.interest_saved == result.diff.interest_saved > 0
    # the continuation the browser gets is the one in the parity file for the same loan
    case = next(c for c in loan_parity.parity()["whatIf"] if c["id"] == "car_loan@2027-06-15+0")
    assert loan_parity.start_json(result.start) == case["start"]
    zero = schedules.what_if(loan, D("0"), as_of=dt.date(2027, 6, 15))
    assert zero.interest_saved == 0 and zero.projection.lines == v1


@pytest.mark.django_db
def test_what_if_refusals() -> None:
    loan = activate(disburse(car_loan(chart_org())))
    with pytest.raises(schedules.RecalculationRefused, match="zero or more"):
        schedules.what_if(loan, D("-1"))
    with pytest.raises(schedules.RecalculationRefused, match="nothing left"):
        schedules.what_if(loan, D("10"), as_of=dt.date(2040, 1, 1))
