"""N-09-T03 — ROE auto-fill from payroll history: dates, insurable hours and earnings per pay period
for the lookback of the pay-period type (``numo9.roe.autofill``, registered in
``prefill.PREFILL_PROVIDERS``).

Acceptance (unit, fixtures): fixture terminations are filled correctly — the expected values are
worked by hand in each test from the pay runs it creates.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.payroll.models import PayItemKind
from numo9.roe.autofill import PayrollHistory, history, insurable_hours
from numo9.roe.models import ROEReasonCode
from numo9.roe.prefill import PREFILL_PROVIDERS, create_roe, prefill
from numo9.roe.validation import validate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_run_helpers import schedule
from tests.people_helpers import worker
from tests.roe_payroll_helpers import hire, pay, payroll_org, regular_runs

pytestmark = pytest.mark.django_db
D = dt.date
M = Decimal
SALARY = "2615.38"  # 68,000.00 ÷ 26


def _prorated(period: Any, days: int) -> list[tuple[str, str]]:
    amount = (M(SALARY) * days / 14).quantize(M("0.01"))
    return [("salary", f"{amount}")]


def test_provider_is_registered() -> None:
    from numo9.roe.autofill import payroll_history

    assert payroll_history in PREFILL_PROVIDERS


def test_biweekly_layoff_lookback_zero_period_bonus_benefit_and_exclusions() -> None:
    """Hired Mon 6 Oct 2025, laid off Fri 13 Nov 2026; bi-weekly Sunday–Saturday periods from
    Sun 4 Jan 2026 (30 periods from 28 Sep 2025 to 21 Nov 2026).

    Hand-worked: final pay period 8–21 Nov (block 12), last day paid 13 Nov (block 11); p1 =
    6 of 14 days = 2,615.38 × 6 ÷ 14 = 1,120.88 and 75 h × 6 ÷ 14 = 32.14 h; p5 (13–26 Sep) unpaid
    leave, no line → 0.00; p10 (5–18 Jul) + bonus 1,000.00 paid Fri 10 Jul → 3,615.38; p3's
    group-term-life benefit is not insurable → 2,615.38. 15C = 27 periods; 15B = p1–p14 =
    1,120.88 + 0 + 3,615.38 + 11 × 2,615.38 = 33,505.44; 15A = p1–p27 = 32.14 + 25 × 75 =
    1,907.14 (salaried, no hours on the pay: 1,950 h ÷ 26 = 75 h a period). A voided run and its
    reversal, a draft correction and another worker stay out."""
    org = payroll_org()
    sched = schedule(org)
    maya = hire(org, hire_date=D(2025, 10, 6), terminated=D(2026, 11, 13))
    regular_runs(
        org,
        maya,
        sched,
        D(2025, 10, 6),
        D(2026, 11, 13),
        [("salary", SALARY)],
        skip=[D(2026, 9, 13), D(2026, 10, 11)],
        partial=_prorated,
    )
    # p3 (11–24 Oct): salary + a non-cash benefit (insurable base = the salary only)
    pay(
        org,
        maya,
        D(2026, 10, 11),
        D(2026, 10, 24),
        [("salary", SALARY), ("group_term_life", "40.00", None, PayItemKind.BENEFIT)],
        sched=sched,
        insurable=SALARY,
    )
    pay(org, maya, D(2026, 7, 10), D(2026, 7, 10), [("bonus", "1000.00")], run_type="bonus")
    voided = pay(
        org,
        maya,
        D(2026, 10, 25),
        D(2026, 10, 25),
        [("bonus", "9999.00")],
        run_type="bonus",
        status="voided",
    )
    pay(
        org,
        maya,
        D(2026, 10, 25),
        D(2026, 10, 25),
        [("bonus", "-9999.00")],
        run_type="reversal",
        reverses=voided.run,
    )
    pay(
        org,
        maya,
        D(2026, 11, 6),
        D(2026, 11, 6),
        [("retro_pay", "500.00")],
        run_type="correction",
        status="draft",
    )
    other = worker(org, legal_first_name="Luc", email="luc@mapleandpine.ca")
    office = schedule(org, name="Office staff")
    pay(org, other, D(2026, 11, 8), D(2026, 11, 21), [("salary", "5000.00")], sched=office)

    with org_context(org):
        found = history(maya, first_day=D(2025, 10, 6))
    assert isinstance(found, PayrollHistory)
    assert found.pay_period_type == "B"
    assert (found.last_day_paid, found.final_pay_period_end) == (D(2026, 11, 13), D(2026, 11, 21))
    assert len(found.periods) == 27 and found.periods[0].start == D(2026, 11, 8)
    amounts = {row["period_number"]: row["amount"] for row in found.pay_periods}
    assert len(amounts) == 27
    assert amounts[1] == M("1120.88")
    assert amounts[5] == M("0.00")
    assert amounts[10] == M("3615.38")
    assert amounts[3] == M(SALARY)
    assert {amounts[n] for n in amounts if n not in (1, 5, 10)} == {M(SALARY)}
    assert found.insurable_earnings == M("33505.44")
    assert found.periods[0].hours == M("32.14")
    assert found.insurable_hours == M("1907.14")
    assert found.schedules == ["Bi-weekly staff"]


def _short_biweekly(org: Organisation) -> Any:
    """Hired Mon 5 Jan 2026, laid off Fri 13 Feb 2026: periods 4–17 Jan (13 days: 2,428.57),
    18–31 Jan, 1–14 Feb (13 days to Fri 13 Feb: 2,428.57)."""
    sched = schedule(org)
    maya = hire(org, terminated=D(2026, 2, 13))
    regular_runs(
        org, maya, sched, D(2026, 1, 5), D(2026, 2, 13), [("salary", SALARY)], partial=_prorated
    )
    return maya


def test_prefill_and_create_write_the_blocks_and_validate() -> None:
    org = payroll_org()
    maya = _short_biweekly(org)
    with org_context(org):
        suggested = prefill(maya)
    values, sources = suggested["values"], suggested["sources"]
    assert values["last_day_paid"] == D(2026, 2, 13)
    assert values["final_pay_period_end"] == D(2026, 2, 14)
    assert values["first_day_worked"] == D(2026, 1, 5)
    assert values["pay_period_type"] == "B"
    # 2,428.57 + 2,615.38 + 2,428.57; hours 69.64 + 75 + 69.64
    assert values["insurable_earnings"] == M("7472.52")
    assert values["insurable_hours"] == M("214.28")
    assert [p["amount"] for p in values["pay_periods"]] == [
        M("2428.57"),
        M(SALARY),
        M("2428.57"),
    ]
    for name in ("last_day_paid", "insurable_hours", "insurable_earnings", "pay_periods"):
        assert sources[name] == "payroll"
    with org_context(org):
        roe = create_roe(maya, {"reason": ROEReasonCode.objects.get(code="A00")})
        rows = list(roe.pay_periods.order_by("period_number").values_list("amount", flat=True))
        report = validate(roe)
    assert rows == [M("2428.57"), M(SALARY), M("2428.57")]
    assert roe.insurable_earnings == M("7472.52")
    assert not [i for i in report.errors if i.block in ("10", "11", "12", "15A", "15B", "15C")]


def test_weekly_hourly_hours_and_overtime() -> None:
    """Weekly Sunday–Saturday; hired Mon 7 Sep 2026, quits Fri 27 Nov 2026: 12 weeks (6 Sep …
    22 Nov), 40 h × 20.00 each; week of 4 Oct + 5 h overtime at 30.00. 15A = 12 × 40 + 5 = 485;
    15B (27 weeks) = 12 × 800 + 150 = 9,750.00; final pay period ends Sat 28 Nov."""
    org = payroll_org()
    sched = schedule(org, name="Weekly crew", frequency="weekly")
    sam = hire(org, hire_date=D(2026, 9, 7), terminated=D(2026, 11, 27))
    regular_runs(
        org,
        sam,
        sched,
        D(2026, 9, 7),
        D(2026, 11, 27),
        [("hourly", "800.00", "40")],
        skip=[D(2026, 10, 4)],
        pay_basis="hourly",
        hours="40",
    )
    pay(
        org,
        sam,
        D(2026, 10, 4),
        D(2026, 10, 10),
        [("hourly", "800.00", "40"), ("overtime", "150.00", "5")],
        sched=sched,
        pay_basis="hourly",
        hours="40",
    )
    with org_context(org):
        found = history(sam)
    assert found is not None and found.pay_period_type == "W"
    assert (found.last_day_paid, found.final_pay_period_end) == (D(2026, 11, 27), D(2026, 11, 28))
    assert len(found.pay_periods) == 12
    assert found.insurable_hours == M("485.00")
    assert found.insurable_earnings == M("9750.00")
    assert found.pay_periods[7]["amount"] == M("950.00")  # p8 = week of 4 Oct


def test_no_payroll_history_leaves_hr_values() -> None:
    org = payroll_org()
    maya = hire(org, terminated=D(2026, 2, 13))
    with org_context(org):
        assert history(maya) is None
        suggested = prefill(maya)
    assert suggested["sources"]["last_day_paid"] == "worker"
    assert "pay_periods" not in suggested["values"]


def test_rehire_reads_only_the_new_employment() -> None:
    """Hired 5 Jan, terminated 13 Feb (runs posted); rehired Mon 4 May, terminated Fri 12 Jun:
    the lookback starts at the rehire (periods 26 Apr–9 May, 10–23 May, 24 May–6 Jun,
    7–20 Jun)."""
    from numo9.payroll.models import PaySchedule
    from numo9.people.lifecycle import rehire, terminate

    org = payroll_org()
    maya = _short_biweekly(org)
    with org_context(org):
        sched = PaySchedule.objects.get(organisation=org)
        rehire(maya, D(2026, 5, 4))
        terminate(maya, D(2026, 6, 12), "Seasonal")
        maya.refresh_from_db()
    regular_runs(
        org, maya, sched, D(2026, 5, 4), D(2026, 6, 12), [("salary", SALARY)], partial=_prorated
    )
    with org_context(org):
        found = history(maya, first_day=D(2026, 5, 4))
    assert found is not None
    assert (found.last_day_paid, found.final_pay_period_end) == (D(2026, 6, 12), D(2026, 6, 20))
    # 7–20 Jun: 6 days (7–12) → 1,120.88; 26 Apr–9 May: 6 days (4–9 May) → 1,120.88
    assert [p["amount"] for p in found.pay_periods] == [
        M("1120.88"),
        M(SALARY),
        M(SALARY),
        M("1120.88"),
    ]


def test_schedule_change_places_runs_in_the_current_schedule() -> None:
    """Weekly until Sat 7 Feb, bi-weekly from Sun 8 Feb (anchor 4 Jan): the weekly runs land in
    the bi-weekly periods by their period end; the history names both schedules."""
    from numo9.payroll.models import PayBasis, WorkerPay

    org = payroll_org()
    weekly = schedule(org, name="Weekly crew", frequency="weekly")
    biweekly = schedule(org)
    maya = hire(org, terminated=D(2026, 2, 20))
    with org_context(org):
        WorkerPay(
            organisation=org,
            worker=maya,
            schedule=weekly,
            pay_basis=PayBasis.HOURLY,
            hourly_rate=M("20"),
            hours_per_period=M("40"),
            effective_from=D(2026, 1, 5),
            effective_to=D(2026, 2, 7),
        ).save()
        WorkerPay(
            organisation=org,
            worker=maya,
            schedule=biweekly,
            pay_basis=PayBasis.HOURLY,
            hourly_rate=M("20"),
            hours_per_period=M("80"),
            effective_from=D(2026, 2, 8),
        ).save()
    for start in (D(2026, 1, 4), D(2026, 1, 11), D(2026, 1, 18), D(2026, 1, 25), D(2026, 2, 1)):
        pay(
            org,
            maya,
            start,
            start + dt.timedelta(days=6),
            [("hourly", "800.00", "40")],
            sched=weekly,
            pay_basis="hourly",
        )
    pay(
        org,
        maya,
        D(2026, 2, 15),
        D(2026, 2, 28),
        [("hourly", "800.00", "40")],
        sched=biweekly,
        pay_basis="hourly",
    )
    with org_context(org):
        found = history(maya)
    assert found is not None and found.pay_period_type == "B"
    assert found.final_pay_period_end == D(2026, 2, 28)
    # p1 15–28 Feb 800; p2 1–14 Feb (week 1–7 Feb) 800; p3 18–31 Jan (2 weeks) 1,600;
    # p4 4–17 Jan (2 weeks) 1,600
    assert [p["amount"] for p in found.pay_periods] == [
        M("800.00"),
        M("800.00"),
        M("1600.00"),
        M("1600.00"),
    ]
    assert found.insurable_hours == M("240.00")
    assert found.schedules == ["Bi-weekly staff", "Weekly crew"]


def test_insurable_hours_of_a_salaried_line_use_the_pay_hours() -> None:
    from tests.payroll_run_helpers import worker_pay

    org = payroll_org()
    sched = schedule(org)
    maya = hire(org)
    worker_pay(org, maya, sched, hours_per_period=M("70"))
    line = pay(org, maya, D(2026, 1, 18), D(2026, 1, 31), [("salary", SALARY)], sched=sched)
    with org_context(org):
        assert insurable_hours(line) == M("70.00")
