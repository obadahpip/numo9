"""G-09-T35 — compliance fixtures (tests/fixtures/compliance/phase4/tax_payments.yaml): GST/HST
quarterly (owing and refund), QST monthly, regular and accelerated payroll remitters, an annual
GST/HST filer's instalments, corporate instalments. Acceptance: the obligations match the
hand-computed answers of the fixture file."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml
from freezegun import freeze_time

from numo9.taxpayments.models import TaxObligation
from numo9.taxpayments.obligations import refresh
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.taxpayment_helpers import confirmed_computation, period, tax_return

pytestmark = pytest.mark.django_db

CASES: dict[str, Any] = yaml.safe_load(
    (Path(__file__).parent / "fixtures/compliance/phase4/tax_payments.yaml").read_text("utf-8")
)


def registration(org: Organisation, spec: dict[str, Any]) -> Any:
    from numo9.tax.registrations import create_registration

    return create_registration(
        org,
        type=spec["type"],
        number=spec["number"],
        effective_from=spec.get("from", dt.date(2026, 1, 1)),
        frequency=spec["frequency"],
    )


def check(row: TaxObligation, expected: dict[str, Any]) -> None:
    for field, value in expected.items():
        got = getattr(row, field)
        if isinstance(got, Decimal):
            got = f"{got:.2f}"
        assert got == value, (row.label, field, got, value)


def kinds(org: Organisation, *names: str) -> list[TaxObligation]:
    with org_context(org):
        return list(TaxObligation.objects.filter(kind__in=names).order_by("due_date", "id"))


@pytest.mark.parametrize("case", ["gst_quarterly", "gst_quarterly_refund", "qst_monthly"])
def test_sales_tax_returns(case: str) -> None:
    spec = CASES[case]
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    rt = registration(org, spec["registration"])
    tax_return(period(rt, spec["period_containing"]), spec["lines"], "filed")
    rows = refresh(org, ["sales_tax"])
    assert len(rows) == len(spec["expected"])
    for row, expected in zip(rows, spec["expected"], strict=True):
        check(row, expected)


def annual_org(prior_lines: dict[str, str]) -> Organisation:
    spec = CASES["gst_annual_instalments"]
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    rt = registration(org, spec["registration"])
    tax_return(period(rt, spec["prior_period_containing"]), prior_lines, "filed")
    refresh(org, ["sales_tax"])
    return org


def test_annual_filer_instalments_by_the_prior_year_method() -> None:
    spec = CASES["gst_annual_instalments"]
    with freeze_time("2026-03-01 15:00:00", tick=True):
        org = annual_org(spec["prior_lines"])
    with org_context(org):
        rows = list(
            TaxObligation.objects.filter(natural_key__startswith="gst_hst_instalment:").order_by(
                "due_date"
            )
        )
    assert len(rows) == 4
    for row, expected in zip(rows, spec["expected"], strict=True):
        check(row, expected)
    assert sum(Decimal(r.amount_due) for r in rows) == Decimal("12000.01")
    assert [r.details["instalment"] for r in rows] == [1, 2, 3, 4]
    assert rows[0].label == "GST/HST instalment 1 of 4 — 2026-01-01 to 2026-03-31"


def test_annual_filer_below_the_threshold_has_no_instalments() -> None:
    with freeze_time("2026-03-01 15:00:00", tick=True):
        org = annual_org(CASES["gst_annual_below_threshold"]["prior_lines"])
    with org_context(org):
        assert not TaxObligation.objects.filter(
            natural_key__startswith="gst_hst_instalment:"
        ).exists()


@pytest.mark.parametrize("case", ["payroll_regular", "payroll_accelerated_1"])
def test_payroll_remitters(case: str) -> None:
    from numo9.payroll.posting import post
    from numo9.remittances.aggregation import refresh as refresh_remittance
    from tests.payroll_run_helpers import PAY_DATE, approved_run, chart_org, payroll_team
    from tests.remittance_helpers import profile

    spec = CASES[case]
    with freeze_time("2026-12-20 17:00:00", tick=True):
        org = chart_org()
        team = payroll_team(org)
        profile(org, spec["remitter_type"])
        post(approved_run(org, team), team["dana"])
        refresh_remittance(org, PAY_DATE)
        refresh(org, ["payroll"])
    rows = [r for r in kinds(org, "payroll_remittance") if r.amount_due > 0]
    assert len(rows) == len(spec["expected"])
    for row, expected in zip(rows, spec["expected"], strict=True):
        check(row, expected)


def test_corporate_instalments_and_balance_due() -> None:
    from numo9.tax.registrations import create_registration

    spec = CASES["corporate_instalments"]
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    create_registration(
        org, type="rc", number="123456782RC0001", effective_from=dt.date(2020, 1, 1)
    )
    confirmed_computation(org, total_tax=spec["total_tax"])
    refresh(org, ["corporate"])
    instalments = kinds(org, "corp_instalment")
    assert len(instalments) == 4
    for row, expected in zip(instalments, spec["expected_instalments"], strict=True):
        check(row, expected)
    [balance] = kinds(org, "corp_balance")
    check(balance, spec["expected_balance"])
