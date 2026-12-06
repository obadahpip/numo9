"""N-03-T11 — employer contribution types (EHT, WCB / WSIB, RRSP match) with thresholds and rates
as data.

Acceptance (unit): the Ontario EHT exemption threshold is honoured (1.95 % only on remuneration
above 1,000,000.00 in the year, counted across runs and lines in pay order). Also: the default
Ontario EHT rate seeded unconfirmed, provinces without a rate pay nothing, workers'
compensation up to the maximum assessable earnings per worker, the RRSP match (rate, cap per pay,
annual cap), rate validation and overlap, voided / reversal runs left out, row-level security.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import connection

from numo9.payroll.employer import apply_employer_contributions, rate_for
from numo9.payroll.models import (
    EmployerContributionRate,
    PayItemKind,
    PayRun,
    PayRunItem,
    PayRunLine,
)
from numo9.payroll.runs import CALCULATORS, calculate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_item_helpers import assign, system_types
from tests.payroll_run_helpers import line, run
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db
D = Decimal
PAY = dt.date(2026, 12, 11)


@pytest.fixture
def org() -> Organisation:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    system_types(org)
    return org


def bonus_run(org: Organisation, pay_date: dt.date = PAY) -> PayRun:
    return run(
        org, None, run_type="bonus", period_start=pay_date, period_end=pay_date, pay_date=pay_date
    )


def person(org: Organisation, n: int) -> Any:
    return worker(org, legal_first_name=f"W{n}", email=f"w{n}@mapleandpine.ca")


def employer_items(pay_run: PayRun) -> dict[tuple[str, str], Decimal]:
    with org_context(pay_run.organisation):
        return {
            (i.line.worker.legal_first_name, i.code): i.amount
            for i in PayRunItem.objects.filter(
                line__run=pay_run, kind=PayItemKind.EMPLOYER
            ).select_related("line__worker")
        }


def test_rls_and_calculator_order() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
            "WHERE relname = 'payroll_employercontributionrate'"
        )
        assert cursor.fetchone() == (True, True)
    names = [c.__name__ for c in CALCULATORS]
    assert names.index("apply_pay_items") < names.index("apply_employer_contributions")
    assert names.index("apply_employer_contributions") < names.index("record_bases")


def test_default_ontario_eht_seeded_unconfirmed(org: Organisation) -> None:
    eht = system_types(org)["eht"]
    with org_context(org):
        row = rate_for(eht, "ON", PAY)
        assert rate_for(eht, "BC", PAY) is None
    assert row is not None and (row.rate, row.annual_exemption) == (D("0.019500"), D("1000000.00"))
    assert row.confirmed is False and "eligible employer" in row.source


def test_ontario_eht_exemption_threshold_honoured(org: Organisation) -> None:
    earlier = bonus_run(org, dt.date(2026, 6, 30))
    line(earlier, person(org, 1), [(PayItemKind.EARNING, "salary", "990000.00")], province="ON")
    calculate(earlier)
    assert employer_items(earlier) == {}  # under the exemption: nothing
    current = bonus_run(org)
    line(
        current,
        person(org, 2),
        [
            (PayItemKind.EARNING, "salary", "18000.00"),
            (PayItemKind.BENEFIT, "automobile", "2000.00"),
        ],
        province="ON",
    )
    line(current, person(org, 3), [(PayItemKind.EARNING, "salary", "5000.00")], province="ON")
    line(current, person(org, 4), [(PayItemKind.EARNING, "salary", "7000.00")], province="BC")
    calculate(current)
    # 990,000 before; W2's 20,000 (benefits included) crosses the exemption by 10,000.
    assert employer_items(current) == {
        ("W2", "eht"): D("195.00"),  # 1.95 % × 10,000
        ("W3", "eht"): D("97.50"),  # 1.95 % × 5,000
    }  # BC: no rate row → nothing
    current.refresh_from_db()
    assert current.employer_contributions == D("292.50")


def test_voided_and_reversal_runs_left_out(org: Organisation) -> None:
    voided = bonus_run(org, dt.date(2026, 3, 31))
    line(voided, person(org, 1), [(PayItemKind.EARNING, "salary", "995000.00")], province="ON")
    with org_context(org):
        PayRun.objects.filter(pk=voided.pk).update(status="voided")
    current = bonus_run(org)
    line(current, person(org, 2), [(PayItemKind.EARNING, "salary", "10000.00")], province="ON")
    calculate(current)
    assert employer_items(current) == {}


def add_rate(org: Organisation, code: str, **fields: Any) -> EmployerContributionRate:
    values: dict[str, Any] = {"effective_from": dt.date(2026, 1, 1), **fields}
    with org_context(org):
        row = EmployerContributionRate(
            organisation=org, item_type=system_types(org)[code], **values
        )
        row.full_clean()
        row.save()
        return row


def test_workers_compensation_up_to_the_maximum(org: Organisation) -> None:
    add_rate(org, "workers_comp", jurisdiction="ON", rate=D("0.013"), max_assessable=D("100000"))
    maya = person(org, 1)
    earlier = bonus_run(org, dt.date(2026, 11, 27))
    line(earlier, maya, [(PayItemKind.EARNING, "salary", "98000.00")], province="ON")
    current = bonus_run(org)
    with org_context(org):
        target = PayRunLine(organisation=org, run=current, worker=maya, province="ON")
        target.save()
        PayRunItem.objects.create(
            organisation=org, line=target, kind="earning", code="salary", amount=D("5000.00")
        )
    with org_context(org):
        apply_employer_contributions(current, target)
        wcb = PayRunItem.objects.get(line=target, code="workers_comp")
    assert wcb.amount == D("26.00")  # 1.3 % × (100,000 − 98,000)


def test_rrsp_match_rate_and_caps(org: Organisation) -> None:
    from numo9.payroll.population import create_regular_run
    from tests.payroll_run_helpers import PERIOD, employee, schedule

    add_rate(org, "rrsp_match", rate=D("1"), cap_percent_of_gross=D("0.03"), annual_cap=D("2000"))
    sched = schedule(org)
    maya = employee(org, sched, "Maya", "Chen")  # 2,615.38 a pay
    assign(org, maya, "rrsp", amount="150.00")
    assign(org, maya, "rrsp_match")
    pay_run = create_regular_run(sched, *PERIOD)
    with org_context(org):
        match = PayRunItem.objects.get(line__run=pay_run, code="rrsp_match")
    assert match.amount == D("78.46")  # 100 % × 150.00, capped at 3 % × 2,615.38
    assert match.kind == "employer" and match.item_type.t4_code == "40"


@pytest.mark.parametrize(
    ("fields", "rule"),
    [
        ({"rate": D("1.5")}, "payroll.employer_rate.rate"),
        ({"jurisdiction": "ZZ", "rate": D("0.01")}, "payroll.employer_rate.jurisdiction"),
        ({"rate": D("0.01"), "effective_to": dt.date(2025, 1, 1)}, "payroll.employer_rate.dates"),
    ],
)
def test_rate_validation(org: Organisation, fields: dict[str, Any], rule: str) -> None:
    with pytest.raises(ValidationError) as caught:
        add_rate(org, "workers_comp", **fields)
    found = {e.code for errs in caught.value.error_dict.values() for e in errs}
    assert rule in found


def test_rates_only_for_employer_formula_types_and_never_overlap(org: Organisation) -> None:
    with pytest.raises(ValidationError) as caught:
        add_rate(org, "union_dues", rate=D("0.01"))
    assert caught.value.error_dict["item_type"][0].code == "payroll.employer_rate.item_type"
    with pytest.raises(ValidationError) as caught:
        add_rate(org, "eht", jurisdiction="ON", rate=D("0.0195"))  # the seeded row is in force
    assert caught.value.error_dict["effective_from"][0].code == "payroll.employer_rate.overlap"
    add_rate(org, "eht", jurisdiction="MB", rate=D("0.0215"), annual_exemption=D("2250000"))
