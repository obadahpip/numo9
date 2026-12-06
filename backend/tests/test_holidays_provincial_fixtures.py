"""N-13-T12 — provincial fixtures (ON, BC, AB, QC, NS, federal) for statutory holiday pay and
vacation pay: tests/fixtures/compliance/payroll/stat_vacation/*.yaml (README there).

Every expected value is worked by hand from the seeded rules (N-13-T03 stat-pay rules, M-03
provincial vacation rules) and the statute each file cites; this runner feeds the scenarios to the
real services — ``holiday_pay_for`` (eligibility → amount → premium) for the holidays, and for
vacation pay a pay period's accrual (``accrual_for``), its posting into the bank
(``post_run_vacation``) and the termination payout (``payout_for``) — and compares to the cent.
Acceptance: all pass.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.holidays import vacation
from numo9.holidays.eligibility import Attendance, scheduled_work_days
from numo9.holidays.models import stat_pay_rule_for
from numo9.holidays.premium import holiday_pay_for
from numo9.holidays.statpay import Earning, lookback_window
from numo9.leave import ledger
from numo9.leave.models import EntryKind
from numo9.payroll.models import PayItemKind, PayRunType
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.leave_helpers import policy
from tests.payroll_run_helpers import line, run
from tests.people_helpers import worker

pytestmark = [pytest.mark.django_db, pytest.mark.compliance]

FOLDER = Path(__file__).parent / "fixtures" / "compliance" / "payroll" / "stat_vacation"
JURISDICTIONS = ("on", "bc", "ab", "qc", "ns", "fed")
FILES: dict[str, dict[str, Any]] = {
    name: yaml.safe_load((FOLDER / f"{name}.yaml").read_text(encoding="utf-8"))
    for name in JURISDICTIONS
}
M = Decimal
DAY = dt.timedelta(days=1)


def _day(value: str) -> dt.date:
    return dt.date.fromisoformat(value)


def _stat_cases() -> list[Any]:
    return [
        pytest.param(name, index, id=f"{name}-{index}-{case['name']}")
        for name, data in FILES.items()
        for index, case in enumerate(data["stat_pay"])
    ]


def test_every_jurisdiction_has_its_fixture() -> None:
    assert {data["jurisdiction"] for data in FILES.values()} == {
        "ON",
        "BC",
        "AB",
        "QC",
        "NS",
        "FED",
    }
    for data in FILES.values():
        assert data["stat_pay"] and data["vacation"]


@pytest.mark.parametrize(("name", "index"), _stat_cases())
def test_stat_pay_fixture(name: str, index: int) -> None:
    data = FILES[name]
    case = data["stat_pay"][index]
    jurisdiction = data["jurisdiction"]
    holiday = _day(case["holiday"])
    hire = _day(case["hire_date"])
    rule = stat_pay_rule_for(jurisdiction, holiday, hire_date=hire)
    assert rule is not None and rule.jurisdiction == jurisdiction
    hours = M(case.get("hours_worked", "0"))
    absent = {_day(d) for d in case.get("absent", [])}
    excused = frozenset(_day(d) for d in case.get("excused", []))
    scheduled = set(
        scheduled_work_days(max(hire, holiday - 70 * DAY), holiday + 14 * DAY, jurisdiction)
    )
    if hours > 0:
        scheduled.add(holiday)
    worked = frozenset(scheduled - absent - excused)
    attendance = Attendance(
        hire_date=hire,
        scheduled_days=frozenset(scheduled),
        worked_days=worked,
        excused_days=excused,
    )
    window = lookback_window(rule, holiday)
    in_window = sorted(d for d in worked if window.start <= d <= window.end)
    earnings: list[Earning] = []
    for row in case["earnings"]:
        if "day" in row:
            earnings.append(Earning(_day(row["day"]), row["kind"], M(row["amount"])))
        else:
            earnings += Earning.spread(
                window.start, window.end, row["kind"], M(row["amount"]), in_window
            )
    result = holiday_pay_for(
        rule, holiday, attendance, earnings, hours, M(case.get("regular_rate", "0"))
    )
    expect = case["expect"]
    assert result.eligibility.status == expect["status"]
    assert result.eligibility.codes == expect["reasons"]
    assert [window.start.isoformat(), window.end.isoformat()] == expect["window"]
    assert result.stat_pay.days_worked == expect["days_worked"]
    assert result.stat_pay.amount == M(expect["stat_pay"])
    assert result.premium.holiday_pay == M(expect["holiday_pay"])
    assert result.premium.premium == M(expect["premium"])
    assert result.total == M(expect["total"])


def _items(rows: list[list[str]]) -> list[tuple[str, str, str]]:
    return [(PayItemKind.EARNING, code, amount) for code, amount in rows]


@pytest.mark.parametrize("name", JURISDICTIONS)
def test_vacation_pay_fixture(name: str) -> None:
    from numo9.payroll.item_seed import ensure_system_item_types
    from numo9.people.lifecycle import terminate

    data = FILES[name]
    case = data["vacation"]
    jurisdiction = data["jurisdiction"]
    org = Organisation.objects.create(name=f"Fixture {jurisdiction}")
    ensure_system_item_types(org)
    person = worker(
        org,
        status="active",
        province_of_employment=data["province"],
        hire_date=_day(case["hire_date"]),
    )
    plan = policy(org, name=f"Vacation ({jurisdiction})", jurisdiction=jurisdiction)
    with org_context(org):
        if M(case["bank"]):
            ledger.post(
                person,
                plan,
                EntryKind.ACCRUAL,
                effective_date=_day(case["hire_date"]),
                days=M("10"),
                amount=M(case["bank"]),
            )
    day = _day(case["period"]["day"])
    period = run(
        org, None, run_type=PayRunType.BONUS, period_start=day, period_end=day, pay_date=day
    )
    row = line(period, person, _items(case["period"]["items"]))
    with org_context(org):
        accrual = vacation.accrual_for(period, row)
        assert accrual is not None and accrual.policy == plan
        assert accrual.rate == M(case["rate"])
        assert accrual.vacationable == M(case["vacationable"])
        assert accrual.amount == M(case["accrual"])
        vacation.post_run_vacation(period)
        assert ledger.balance(person, plan).amount == M(case["balance_after"])
        terminate(person, _day(case["terminated"]), "Fixture")
        person.refresh_from_db()
    final_day = _day(case["final"]["day"])
    final = run(
        org,
        None,
        run_type=PayRunType.TERMINATION,
        period_start=final_day,
        period_end=final_day,
        pay_date=final_day,
    )
    final_line = line(final, person, _items(case["final"]["items"]))
    with org_context(org):
        own = vacation.accrual_for(final, final_line)
        assert own is not None and own.amount == M(case["final"]["accrual"])
        payout = vacation.payout_for(final, final_line)
    assert payout is not None and payout.mode == vacation.TERMINATION
    assert payout.item == M(case["final"]["payout"])
