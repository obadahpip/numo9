"""N-13-T07 — vacation pay accrual: % of vacationable earnings each period → the M-03 balance in $.

Acceptance: balance $ = % × vacationable earnings (unit + Hypothesis property). Also: what is
vacationable (N-03 flags; bonus, benefits, deductions and the vacation pay itself are not); the
rate of the period's last day (4 % → 6 % at 5 years in Ontario); a posted run accrues once
however often it is saved; a voided run's accrual is negated by an adjustment; no vacation
policy, a yearly-grant policy, a reversal run → nothing; hours-only policies.
"""

from __future__ import annotations

import datetime as dt
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.holidays import vacation
from numo9.leave import ledger
from numo9.leave.models import AccrualMethod, EntryKind, LeaveEntry
from numo9.payroll.models import PayItemKind, PayRunType
from numo9.payroll.posting import post
from numo9.payroll.reversal import reverse
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.leave_helpers import policy
from tests.payroll_run_helpers import approved_run, chart_org, line, payroll_team, run
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db
D = Decimal
d = dt.date
E = PayItemKind.EARNING


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


DEC_18 = d(2026, 12, 18)


def bonus_run(org: Organisation, day: dt.date = DEC_18) -> Any:
    return run(org, None, run_type=PayRunType.BONUS, period_start=day, period_end=day, pay_date=day)


def balance(w: Any, p: Any) -> ledger.LeaveBalance:
    with org_context(w.organisation):
        return ledger.balance(w, p)


def test_vacationable_earnings_follow_the_item_flags(org: Organisation) -> None:
    from numo9.payroll.item_seed import ensure_system_item_types

    ensure_system_item_types(org)
    w = worker(org, status="active")
    row = line(
        bonus_run(org),
        w,
        [
            (E, "salary", "2000.00"),
            (E, "overtime", "150.00"),
            (E, "stat_holiday_pay", "100.00"),
            (E, "bonus", "500.00"),  # discretionary bonus: not vacationable
            (E, "vacation_pay", "80.00"),  # never on itself
            (PayItemKind.BENEFIT, "group_term_life", "12.00"),
            (PayItemKind.DEDUCTION, "union_dues", "20.00"),
            (PayItemKind.STATUTORY, "cpp", "100.00"),
        ],
    )
    with org_context(org):
        assert vacation.vacationable_earnings(row) == D("2250.00")
        assert vacation.vacationable_earnings(row, exclude_codes=frozenset({"overtime"})) == D(
            "2100.00"
        )


def test_accrual_is_the_percentage_of_vacationable_earnings(org: Organisation) -> None:
    w = worker(org, status="active")  # Ontario, hired 2026-01-05: 4 %
    p = policy(org)
    pay_run = bonus_run(org)
    row = line(pay_run, w, [(E, "salary", "2615.38"), (E, "bonus", "1000.00")])
    with org_context(org):
        preview = vacation.accrual_for(pay_run, row)
        assert preview is not None and preview.policy == p
        assert (preview.rate, preview.vacationable, preview.amount) == (
            D("4"),
            D("2615.38"),
            D("104.62"),  # 104.6152 half up
        )
        assert preview.formula == "2,615.38 × 4 % = 104.62"
        assert vacation.post_run_vacation(pay_run) == 1
        entry = LeaveEntry.objects.get(worker=w, policy=p)
    assert (entry.kind, entry.amount, entry.source_key) == (
        EntryKind.ACCRUAL,
        D("104.62"),
        f"payrun:{pay_run.pk}",
    )
    assert entry.effective_date == pay_run.period_end
    assert balance(w, p).amount == D("104.62")


def test_the_rate_of_the_period_end_applies(org: Organisation) -> None:
    w = worker(org, status="active", hire_date=d(2021, 3, 12))
    p = policy(org)
    before = bonus_run(org, d(2026, 3, 6))
    after = bonus_run(org, d(2026, 3, 20))
    first = line(before, w, [(E, "salary", "2400.00")])
    second = line(after, w, [(E, "salary", "2400.00")])
    with org_context(org):
        one, two = vacation.accrual_for(before, first), vacation.accrual_for(after, second)
        assert one is not None and one.amount == D("96.00")  # 4 %, 4 years
        assert two is not None and two.amount == D("144.00")  # 6 %, 5 years
        vacation.post_run_vacation(before)
        vacation.post_run_vacation(after)
    assert balance(w, p).amount == D("240.00")


def test_hourly_line_accrues_hours_of_vacation_too(org: Organisation) -> None:
    w = worker(org, status="active")
    p = policy(org)
    pay_run = bonus_run(org)
    line(pay_run, w, [(E, "hourly", "1875.00")], hours=D("75"))
    with org_context(org):
        vacation.post_run_vacation(pay_run)
    total = balance(w, p)
    assert (total.hours, total.amount) == (D("3.00"), D("75.00"))  # 75 h × 4 %, 1,875 × 4 %


def test_per_hour_policy_accrues_hours_only(org: Organisation) -> None:
    w = worker(org, status="active")
    p = policy(
        org, accrual_method=AccrualMethod.PER_HOUR, follows_rule=False, accrual_rate=D("0.05")
    )
    pay_run = bonus_run(org)
    row = line(pay_run, w, [(E, "hourly", "1875.00")], hours=D("75"))
    with org_context(org):
        preview = vacation.accrual_for(pay_run, row)
        assert preview is not None and preview.amount is None and preview.hours == D("3.75")
        vacation.post_run_vacation(pay_run)
    assert (balance(w, p).hours, balance(w, p).amount) == (D("3.75"), D("0"))


def test_nothing_accrues_without_a_per_period_policy(org: Organisation) -> None:
    w = worker(org, status="active")
    grant = policy(org, accrual_method=AccrualMethod.ANNUAL_GRANT)
    other = policy(org, name="Vacation (BC)", jurisdiction="BC")  # another province
    pay_run = bonus_run(org)
    row = line(pay_run, w, [(E, "salary", "2000.00")])
    with org_context(org):
        assert vacation.accrual_for(pay_run, row) is None
        assert vacation.post_run_vacation(pay_run) == 0
        assert not LeaveEntry.objects.filter(policy__in=[grant, other]).exists()


def test_negative_or_zero_vacationable_earnings_accrue_nothing(org: Organisation) -> None:
    w = worker(org, status="active")
    policy(org)
    pay_run = run(
        org,
        None,
        run_type=PayRunType.CORRECTION,
        period_start=d(2026, 12, 18),
        period_end=d(2026, 12, 18),
        pay_date=d(2026, 12, 18),
        note="Overpayment",
    )
    line(pay_run, w, [(E, "salary", "-300.00")])
    with org_context(org):
        assert vacation.post_run_vacation(pay_run) == 0
        assert not LeaveEntry.objects.filter(worker=w).exists()


def test_posting_a_run_accrues_once_and_its_reversal_negates_it() -> None:
    org = chart_org()
    team = payroll_team(org)
    approved = approved_run(org, team)
    with org_context(org):
        p = policy(org)
        maya = approved.lines.get(worker__legal_first_name="Maya").worker
        omar = approved.lines.get(worker__legal_first_name="Omar").worker
    result = post(approved, team["dana"])
    assert balance(maya, p).amount == D("104.62")  # 2,615.38 × 4 %
    assert balance(omar, p).amount == D("142.31")  # 92,500 ÷ 26 = 3,557.69 × 4 %
    with org_context(org):
        posted = result.run
        posted.save()  # saved again (e.g. marked paid): no second entry
        assert LeaveEntry.objects.filter(source_key=f"payrun:{posted.pk}").count() == 2
    reverse(posted, team["omar"], "Wrong hours")
    assert balance(maya, p).amount == D("0")
    assert balance(omar, p).amount == D("0")
    with org_context(org):
        adjustments = LeaveEntry.objects.filter(kind=EntryKind.ADJUSTMENT, worker=maya)
        assert [(a.amount, a.reason) for a in adjustments] == [(D("-104.62"), f"{posted} reversed")]
        # the reversal run itself accrues nothing
        assert LeaveEntry.objects.filter(worker=maya).count() == 2


@settings(
    max_examples=25,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(
    periods=st.lists(
        st.lists(
            st.tuples(
                st.sampled_from(["salary", "overtime", "bonus", "commission", "vacation_pay"]),
                st.decimals(min_value=0, max_value=20000, places=2),
            ),
            min_size=1,
            max_size=4,
        ),
        min_size=1,
        max_size=4,
    ),
    rate=st.sampled_from([D("4"), D("6"), D("8"), D("5.5")]),
)
def test_property_balance_is_rate_times_vacationable_earnings(
    periods: list[list[tuple[str, Decimal]]], rate: Decimal
) -> None:
    org = Organisation.objects.create(name="Property Co.")
    w = worker(org, status="active")
    p = policy(org, follows_rule=False, accrual_rate=rate)
    expected = D("0")
    for index, items in enumerate(periods):
        pay_run = bonus_run(org, d(2026, 6, 1) + dt.timedelta(days=index))
        line(pay_run, w, [(E, code, str(amount)) for code, amount in items])
        vacationable = sum((a for c, a in items if c not in ("bonus", "vacation_pay")), D("0"))
        expected += (vacationable * rate / 100).quantize(D("0.01"), ROUND_HALF_UP)
        with org_context(org):
            vacation.post_run_vacation(pay_run)
            vacation.post_run_vacation(pay_run)  # idempotent
    assert balance(w, p).amount == expected
