"""M-03-T05 — the accrual service: per-period % of earnings, per hour worked, yearly grant; the
years-of-service resolver.

Acceptance: an Ontario employee at 5 years moves from 4 % to 6 % on the anniversary (the seeded
Ontario rule). Also: service across rehires (reset or kept), termination, 29 February; the floor
of the rule under a policy's own rate; per-hour and yearly grants; once per source key; refusals;
the next step by years of service; which policies apply to a worker.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.leave import accrual, ledger
from numo9.leave.models import LeaveError
from numo9.people.lifecycle import rehire, terminate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.leave_helpers import employee, policy

pytestmark = pytest.mark.django_db
D = Decimal
d = dt.date


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def code(error: LeaveError) -> str:
    return str(next(iter(error.error_dict.values()))[0].code)


def test_years_of_service_count_completed_years(org: Organisation) -> None:
    w = employee(org, hire_date=d(2021, 3, 12))
    with org_context(org):
        assert accrual.years_of_service(w, d(2021, 3, 1)) == 0  # before the hire
        assert accrual.years_of_service(w, d(2026, 3, 11)) == 4
        assert accrual.years_of_service(w, d(2026, 3, 12)) == 5
    assert accrual.anniversary(d(2024, 2, 29), 1) == d(2025, 3, 1)
    assert accrual.completed_years(d(2024, 2, 29), d(2025, 2, 28)) == 0
    assert accrual.completed_years(d(2024, 2, 29), d(2025, 3, 1)) == 1


def test_rehire_resets_service_unless_the_policy_keeps_it(org: Organisation) -> None:
    w = employee(org, hire_date=d(2015, 1, 5))
    with org_context(org):
        terminate(w, d(2020, 6, 30), "Moved away")
        # terminated: service stops at the termination
        assert accrual.years_of_service(w, d(2021, 12, 31)) == 5
        rehire(w, d(2022, 1, 10))
        assert accrual.service_start(w, d(2026, 6, 1)) == d(2022, 1, 10)
        assert accrual.years_of_service(w, d(2026, 6, 1)) == 4
        # kept: 2,004 days + 1,604 days = 3,608 days served → 9 completed years
        assert accrual.service_start(w, d(2026, 6, 1), keep_service=True) == d(2016, 7, 16)
        assert accrual.years_of_service(w, d(2026, 6, 1), keep_service=True) == 9


def test_ontario_employee_moves_from_4_to_6_percent_on_the_5th_anniversary(
    org: Organisation,
) -> None:
    w = employee(org, hire_date=d(2021, 3, 12))
    p = policy(org)  # Ontario vacation, follows the rule, each pay period
    with org_context(org):
        before = accrual.accrue_period(
            p,
            w,
            period_start=d(2026, 2, 21),
            period_end=d(2026, 3, 6),
            hours_worked=D("75"),
            earnings=D("2400.00"),
        )
        after = accrual.accrue_period(
            p,
            w,
            period_start=d(2026, 3, 7),
            period_end=d(2026, 3, 20),
            hours_worked=D("75"),
            earnings=D("2400.00"),
        )
        assert before is not None and after is not None
        assert (before.entry.rate, before.entry.hours, before.entry.amount) == (
            D("4.00"),
            D("3.00"),
            D("96.00"),
        )
        assert before.entry.detail["years_of_service"] == 4
        assert (after.entry.rate, after.entry.hours, after.entry.amount) == (
            D("6.00"),
            D("4.50"),
            D("144.00"),
        )
        assert after.entry.detail["years_of_service"] == 5
        assert after.entry.days == D("0.6")  # 4.50 h ÷ 7.5 h a day
        total = ledger.balance(w, p)
        assert (total.hours, total.amount) == (D("7.50"), D("240.00"))


def test_a_policy_never_gives_less_than_the_rule(org: Organisation) -> None:
    w = employee(org, hire_date=d(2024, 1, 8))
    mean = policy(org, name="Mean", follows_rule=False, accrual_rate=D("3"))
    generous = policy(org, name="Generous", follows_rule=False, accrual_rate=D("8"))
    own = policy(
        org, name="No jurisdiction", follows_rule=False, jurisdiction="", accrual_rate=D("3")
    )
    with org_context(org):
        day = d(2026, 6, 30)
        assert accrual.entitlement(mean, w, day).pct == D("4.00")  # Ontario minimum
        assert accrual.entitlement(generous, w, day).pct == D("8")
        assert accrual.entitlement(own, w, day).pct == D("3")  # no rule to compare with


def test_per_hour_accrual(org: Organisation) -> None:
    w = employee(org, hire_date=d(2024, 1, 8))
    own = policy(
        org,
        name="Sick per hour",
        leave_type="sick",
        accrual_method="per_hour",
        follows_rule=False,
        jurisdiction="",
        accrual_rate=D("0.0333"),
    )
    rule = policy(org, name="Vacation per hour", accrual_method="per_hour")
    with org_context(org):
        first = accrual.accrue_period(
            own, w, period_start=d(2026, 6, 1), period_end=d(2026, 6, 14), hours_worked=D("60")
        )
        second = accrual.accrue_period(
            rule, w, period_start=d(2026, 6, 1), period_end=d(2026, 6, 14), hours_worked=D("60")
        )
        assert first is not None and second is not None
        assert (first.entry.hours, first.entry.amount) == (D("2.00"), None)
        assert (second.entry.rate, second.entry.hours) == (D("0.04"), D("2.40"))


def test_yearly_grant_on_1_january_or_the_hire_day(org: Organisation) -> None:
    sick = policy(org, name="Sick (Ontario)", leave_type="sick", accrual_method="annual_grant")
    w = employee(org, hire_date=d(2020, 5, 4))
    new = employee(
        org, hire_date=d(2026, 9, 14), legal_first_name="Omar", email="omar@mapleandpine.ca"
    )
    with org_context(org):
        g = accrual.grant_year(sick, w, 2026)
        assert g is not None and (g.entry.effective_date, g.entry.days) == (d(2026, 1, 1), D("3"))
        assert accrual.grant_year(sick, w, 2026).created is False  # type: ignore[union-attr]
        h = accrual.grant_year(sick, new, 2026)
        assert h is not None and h.entry.effective_date == d(2026, 9, 14)
        assert accrual.grant_year(sick, new, 2025) is None  # not hired yet
        assert ledger.balance(w, sick).days == D("3")


def test_federal_vacation_grant_grows_with_service(org: Organisation) -> None:
    fed = policy(org, name="Vacation (federal)", jurisdiction="FED", accrual_method="annual_grant")
    w = employee(org, hire_date=d(2016, 1, 4))
    with org_context(org):
        assert accrual.grant_year(fed, w, 2026).entry.days == D("15")  # type: ignore[union-attr]
        assert accrual.grant_year(fed, w, 2027).entry.days == D("20")  # type: ignore[union-attr]


def test_a_period_accrues_once(org: Organisation) -> None:
    w = employee(org, hire_date=d(2024, 1, 8))
    p = policy(org)
    with org_context(org):
        kwargs: dict[str, Any] = {
            "period_start": d(2026, 6, 1),
            "period_end": d(2026, 6, 14),
            "hours_worked": D("75"),
            "earnings": D("2000"),
        }
        assert accrual.accrue_period(p, w, **kwargs).created  # type: ignore[union-attr]
        assert not accrual.accrue_period(p, w, **kwargs).created  # type: ignore[union-attr]
        # a pay run passes its own key: an off-cycle run in the same period accrues too
        assert accrual.accrue_period(p, w, source_key="payrun:7", **kwargs).created  # type: ignore[union-attr]
        assert ledger.balance(w, p).entries == 2
        # nothing worked, nothing earned: no entry
        assert (
            accrual.accrue_period(
                p, w, period_start=d(2026, 6, 15), period_end=d(2026, 6, 28), hours_worked=D("0")
            )
            is None
        )


def test_refusals(org: Organisation) -> None:
    w = employee(org, hire_date=d(2024, 1, 8))
    contractor = employee(
        org,
        hire_date=d(2024, 1, 8),
        type="contractor",
        legal_first_name="Ira",
        email="ira@example.ca",
    )
    p = policy(org)
    sick = policy(org, name="Sick", leave_type="sick", accrual_method="per_hour")
    grant = policy(org, name="Grant", leave_type="sick", accrual_method="annual_grant")
    period: dict[str, Any] = {"period_start": d(2026, 6, 1), "period_end": d(2026, 6, 14)}
    cases: list[tuple[Any, str]] = [
        (
            lambda: accrual.accrue_period(grant, w, hours_worked=D("1"), **period),
            "leave.accrual.method",
        ),
        (lambda: accrual.grant_year(p, w, 2026), "leave.accrual.method"),
        (
            lambda: accrual.accrue_period(p, contractor, hours_worked=D("1"), **period),
            "leave.accrual.contractor",
        ),
        (
            lambda: accrual.accrue_period(p, w, hours_worked=D("-1"), **period),
            "leave.accrual.negative",
        ),
        (
            lambda: accrual.accrue_period(
                p, w, hours_worked=D("1"), period_start=d(2026, 6, 14), period_end=d(2026, 6, 1)
            ),
            "leave.accrual.period",
        ),
        (
            lambda: accrual.accrue_period(sick, w, hours_worked=D("1"), **period),
            "leave.accrual.no_rate",
        ),  # Ontario sick leave has no hourly rate
    ]
    with org_context(org):
        for call, expected in cases:
            with pytest.raises(LeaveError) as caught:
                call()
            assert code(caught.value) == expected
        p.active = False
        p.save()
        with pytest.raises(LeaveError) as caught:
            accrual.accrue_period(p, w, hours_worked=D("1"), **period)
        assert code(caught.value) == "leave.accrual.inactive"


def test_next_step_by_years_of_service(org: Organisation) -> None:
    w = employee(org, hire_date=d(2022, 3, 12))
    p = policy(org)
    with org_context(org):
        step = accrual.next_step(p, w, d(2026, 12, 2))
        assert step is not None
        day, rule = step
        assert day == d(2027, 3, 12) and rule.vacation_pct == D("6.00") and rule.weeks == D("3")
        assert accrual.next_step(p, w, d(2027, 3, 12)) is None  # Ontario has no higher step


def test_which_policies_apply(org: Organisation) -> None:
    on = policy(org)
    bc = policy(org, name="Vacation (BC)", jurisdiction="BC")
    everyone = policy(
        org,
        name="Personal days",
        leave_type="personal",
        accrual_method="annual_grant",
        follows_rule=False,
        jurisdiction="",
        annual_days=D("2"),
    )
    policy(org, name="Old", active=False)
    maya = employee(org)
    raj = employee(org, legal_first_name="Raj", email="raj@example.ca", province_of_employment="BC")
    contractor = employee(org, type="contractor", legal_first_name="Ira", email="ira@example.ca")
    day = d(2026, 6, 1)
    with org_context(org):
        assert accrual.policies_for(maya, day) == [everyone, on]
        assert accrual.policies_for(raj, day) == [everyone, bc]
        assert accrual.policies_for(raj, day, "vacation") == [bc]
        assert accrual.policies_for(contractor, day) == []
