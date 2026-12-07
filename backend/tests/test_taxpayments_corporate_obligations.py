"""G-09-T06 — obligation builder: corporate instalments and balance due from G-08; provincial
payroll taxes (configurable, e.g. Ontario EHT). Acceptance: the fixture instalments match the G-08
schedule."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from freezegun import freeze_time

from numo9.corptax.models import InstalmentPayment
from numo9.payroll.posting import post
from numo9.tax.registrations import create_registration
from numo9.taxpayments.models import ProvincialPayrollTax, TaxObligation
from numo9.taxpayments.obligations import refresh
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import rls_flags
from tests.payroll_run_helpers import approved_run, chart_org, payroll_team
from tests.taxpayment_helpers import D, confirmed_computation

pytestmark = pytest.mark.django_db


def rows(org: Organisation, kind: str) -> list[TaxObligation]:
    with org_context(org):
        return list(TaxObligation.objects.filter(kind=kind).order_by("due_date"))


def test_instalments_match_the_g08_schedule_and_balance_due() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    create_registration(org, type="rc", number="123456782RC0001", effective_from=D(2020, 1, 1))
    computation = confirmed_computation(org)
    refresh(org, ["corporate"])
    instalments = rows(org, "corp_instalment")
    schedule = computation.confirmed_version.steps["instalments"]["schedule"]
    assert [(r.due_date.isoformat(), f"{r.amount_due:.2f}") for r in instalments] == [
        (item["due_date"], item["amount"]) for item in schedule
    ]
    assert {r.program_account for r in instalments} == {"123456782RC0001"}
    assert instalments[0].label == "Corporate tax instalment — 2027-03-31 (tax year 2027)"
    assert instalments[0].details == {
        "tax_year": 2027,
        "based_on_year": 2026,
        "frequency": "quarterly",
    }
    [balance] = rows(org, "corp_balance")
    assert (balance.amount_due, balance.due_date, balance.period_end) == (
        Decimal("12000.00"),
        D(2027, 3, 31),
        D(2026, 12, 31),
    )


def test_payments_recorded_outside_reduce_what_is_owing() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    confirmed_computation(org)
    with org_context(org):
        for year, amount in ((2026, "11000.00"), (2027, "4000.00")):
            InstalmentPayment.objects.create(
                organisation=org, tax_year=year, paid_on=D(2026, 12, 1), amount=Decimal(amount)
            )
    refresh(org, ["corporate"])
    [balance] = rows(org, "corp_balance")
    assert (balance.paid_elsewhere, balance.balance, balance.status) == (
        Decimal("11000.00"),
        Decimal("1000.00"),
        "partly_paid",
    )
    first, second, third, _fourth = rows(org, "corp_instalment")
    assert [(r.paid_elsewhere, r.status) for r in (first, second, third)] == [
        (Decimal("3000.00"), "paid"),
        (Decimal("1000.00"), "partly_paid"),
        (Decimal("0.00"), "owing"),
    ]
    assert first.program_account == ""  # no RC registration: the pre-flight will say so


@pytest.fixture
def payroll() -> dict[str, Any]:
    with freeze_time("2027-01-12 17:00:00", tick=True):
        org = chart_org()
        team = payroll_team(org)
        run = post(approved_run(org, team), team["dana"]).run
    return {"org": org, "team": team, "run": run}


def test_provincial_payroll_tax_only_when_turned_on(payroll: dict[str, Any]) -> None:
    from numo9.payroll.models import PayRunItem

    org, run = payroll["org"], payroll["run"]
    assert rls_flags("taxpayments_provincialpayrolltax") == (True, True)
    with org_context(org):
        line = run.lines.first()
        PayRunItem.objects.create(
            organisation=org, line=line, kind="employer", code="eht", amount=Decimal("195.00")
        )
    assert refresh(org, ["provincial_payroll"]) == []
    with org_context(org):
        tax = ProvincialPayrollTax(
            organisation=org,
            jurisdiction="ON",
            name="Ontario Employer Health Tax",
            account_number="1234567",
        )
        tax.save()
    [row] = refresh(org, ["provincial_payroll"])
    year = run.pay_date.year
    assert (row.kind, row.amount_due, row.due_date, row.program_account) == (
        "prov_payroll",
        Decimal("195.00"),
        dt.date(year + 1, 3, 15),
        "1234567",
    )
    assert row.label == f"Ontario Employer Health Tax — {year}"
