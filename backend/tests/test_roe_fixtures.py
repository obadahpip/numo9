"""N-09-T10 — ROE fixtures: 5 terminations (bi-weekly, weekly, semi-monthly, Québec, rehire) →
expected ROE blocks (tests/fixtures/compliance/payroll/roe_terminations.yaml).

Each scenario is built with real records — the worker hired / terminated / rehired through the
M-01 lifecycle, posted pay runs with their journals (regular runs over the schedule's pay periods,
off-cycle runs, the termination run of the final pay) — then the ROE is started from the prefill
(N-09-T03 auto-fill + T04 block 17), its blocks are compared with the hand-worked expectations, and
it must be **complete**: no validation error, marked ready, exported to the ROE Web XML.
Acceptance: fields complete for the fixture terminations.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.accounts.models import User
from numo9.payroll.models import PayItemType, PaySchedule
from numo9.people.lifecycle import rehire, terminate
from numo9.roe import workflow
from numo9.roe.export import build_xml
from numo9.roe.models import ROE, ROEReasonCode
from numo9.roe.prefill import create_roe
from numo9.roe.validation import validate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_run_helpers import schedule
from tests.roe_payroll_helpers import hire, pay, payroll_org, regular_runs

pytestmark = [pytest.mark.django_db, pytest.mark.compliance]

FIXTURE = Path(__file__).parent / "fixtures" / "compliance" / "payroll" / "roe_terminations.yaml"
CASES: list[dict[str, Any]] = yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))["terminations"]
M = Decimal


def _day(value: str) -> dt.date:
    return dt.date.fromisoformat(value)


def _items(rows: list[list[str]]) -> list[tuple[str, ...]]:
    return [tuple(str(v) for v in row) for row in rows]


def _runs(
    org: Organisation,
    person: Any,
    sched: PaySchedule,
    case: dict[str, Any],
    first: dt.date,
    last: dt.date,
) -> None:
    """The regular runs of one employment (module docstring of the fixture)."""
    full = _items(case["per_period"])
    overrides = {_day(k): _items(v) for k, v in (case.get("overrides") or {}).items()}
    basis = case.get("pay_basis", "salary")

    def partial(period: Any, days: int) -> list[tuple[str, ...]]:
        if period.start in overrides:
            return overrides[period.start]
        if not case.get("prorate"):
            return full
        return [
            (code, f"{(M(amount) * days / period.days).quantize(M('0.01'))}", *rest)
            for code, amount, *rest in full
        ]

    skip = [_day(d) for d in case.get("skip", [])]
    for start, items in overrides.items():
        skip.append(start)
        pay(
            org,
            person,
            start,
            _period_end(sched, start),
            items,
            sched=sched,
            pay_basis=basis,
            province=case["province"],
        )
    regular_runs(
        org,
        person,
        sched,
        first,
        last,
        full,
        skip=skip,
        partial=partial,
        pay_basis=basis,
        province=case["province"],
    )


def _period_end(sched: PaySchedule, start: dt.date) -> dt.date:
    from numo9.payroll.periods import period_containing

    return period_containing(sched, start, days_off=lambda day: False).end


def _final(org: Organisation, person: Any, final: dict[str, Any], province: str) -> None:
    day = _day(final["pay_date"])
    pay(
        org,
        person,
        day,
        day,
        _items(final["items"]),
        pay_date=day,
        run_type="termination",
        insurable=final["insurable"],
        province=province,
    )


def _roe(org: Organisation, person: Any, reason: str, entered: dict[str, Any], user: User) -> ROE:
    data: dict[str, Any] = {"reason": ROEReasonCode.objects.get(code=reason)}
    for key, value in (entered or {}).items():
        data[key] = _day(value) if key.endswith("_date") else value
    with org_context(org):
        return create_roe(person, data, user=user)


def _check(roe: ROE, expect: dict[str, Any]) -> None:
    with org_context(roe.organisation):
        _compare(roe, expect)


def _compare(roe: ROE, expect: dict[str, Any]) -> None:
    for name in ("first_day_worked", "last_day_paid", "final_pay_period_end"):
        assert getattr(roe, name) == _day(expect[name]), name
    for name in ("pay_period_type", "language", "recall_code"):
        if name in expect:
            assert getattr(roe, name) == expect[name], name
    assert roe.insurable_hours == M(expect["insurable_hours"])
    assert roe.insurable_earnings == M(expect["insurable_earnings"])
    periods = dict(roe.pay_periods.values_list("period_number", "amount"))
    shape = expect["pay_periods"]
    assert sorted(periods) == list(range(1, shape["count"] + 1))
    for number, amount in periods.items():
        wanted = shape["amounts"].get(number, shape["others"])
        assert amount == M(wanted), (number, amount, wanted)
    if "payments" in expect:
        found = sorted(
            (p.block, p.code, f"{p.amount:.2f}")
            for p in roe.payments.all()
            if p.block != "17B" or p.start_date
        )
        assert found == sorted((p["block"], p["code"], p["amount"]) for p in expect["payments"])


def _complete(roe: ROE) -> None:
    with org_context(roe.organisation):
        report = validate(roe)
        assert [i.as_dict() for i in report.errors] == []
        ready = workflow.mark_ready(roe)
        assert ready.status == "ready"
        xml = build_xml([ready]).decode()
    assert xml.count("<ROE ") + xml.count("<ROE>") == 1


def test_five_terminations_are_in_the_fixture() -> None:
    assert len(CASES) == 5
    kinds = {c["schedule"]["frequency"] for c in CASES} | {c["province"] for c in CASES}
    assert {"biweekly", "weekly", "semi_monthly", "QC"} <= kinds
    assert any("rehire" in c for c in CASES)


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_roe_fixture(case: dict[str, Any]) -> None:
    org = payroll_org()
    preparer = User.objects.create_user("dana@mapleandpine.ca", name="Dana Roy")
    sched = schedule(
        org,
        name="Staff",
        frequency=case["schedule"]["frequency"],
        anchor_date=_day(case["schedule"]["anchor"]),
    )
    with org_context(org):
        for spec in case.get("item_types", []):
            PayItemType(
                organisation=org,
                code=spec["code"],
                name=spec["code"].replace("_", " ").title(),
                category="earning",
                calc_method="fixed",
                taxable_federal=True,
                taxable_provincial=True,
                taxable_quebec=True,
                insurable=spec["insurable"],
                pensionable=False,
            ).save()
    person = hire(
        org,
        hire_date=_day(case["hire_date"]),
        terminated=_day(case["terminated"]),
        province_of_employment=case["province"],
        **case.get("worker", {}),
    )
    _runs(org, person, sched, case, _day(case["hire_date"]), _day(case["terminated"]))
    for extra in case.get("extra", []):
        day = _day(extra["pay_date"])
        pay(
            org,
            person,
            day,
            day,
            _items(extra["items"]),
            pay_date=day,
            run_type=extra["run_type"],
            province=case["province"],
        )
    if "final" in case:
        _final(org, person, case["final"], case["province"])

    if "rehire" not in case:
        roe = _roe(org, person, case["reason"], case.get("entered", {}), preparer)
        _check(roe, case["expect"])
        _complete(roe)
        return

    # Rehire: the first ROE is completed and submitted, then the second employment.
    first = _roe(org, person, case["reason"], {}, preparer)
    _check(first, case["first_roe"]["expect"])
    _complete(first)
    with org_context(org):
        workflow.submit(ROE.objects.get(pk=first.pk), case["first_roe"]["serial"], user=preparer)
    again = case["rehire"]
    with org_context(org):
        rehire(person, _day(again["hire_date"]))
        terminate(person, _day(again["terminated"]), "Quit")
        person.refresh_from_db()
    _runs(org, person, sched, case, _day(again["hire_date"]), _day(again["terminated"]))
    _final(org, person, again["final"], case["province"])
    second = _roe(org, person, again["reason"], {}, preparer)
    _check(second, case["expect"])
    _complete(second)
    assert second.pk != first.pk
