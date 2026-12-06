"""G-09-T05 — obligation builder: payroll remittances from N-07 (per remitter type due dates,
components CPP / CPP2 / EI / income tax, employee + employer). Acceptance: the PD7A-style fixture
totals match."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from freezegun import freeze_time

from numo9.payroll.posting import post
from numo9.remittances.aggregation import refresh as refresh_remittance
from numo9.remittances.payments import record_payment
from numo9.remittances.summary import pd7a
from numo9.taxpayments.obligations import refresh
from tests.loan_posting_helpers import chequing
from tests.payroll_run_helpers import PAY_DATE, approved_run, chart_org, payroll_team
from tests.remittance_helpers import profile

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def frozen() -> Any:
    with freeze_time("2027-01-12 17:00:00", tick=True):
        yield


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    team = payroll_team(org)
    profile(org, "regular")
    post(approved_run(org, team), team["dana"])
    remittance = refresh_remittance(org, PAY_DATE)
    assert remittance is not None
    return {"org": org, "team": team, "rem": remittance}


def test_pd7a_totals_match(ctx: dict[str, Any]) -> None:
    rem = ctx["rem"]
    summary = pd7a(rem)
    [row] = refresh(ctx["org"], ["payroll"])
    assert (row.kind, row.agency, row.program_account) == (
        "payroll_remittance",
        "cra",
        "123456782RP0001",
    )
    assert row.amount_due == Decimal(summary["amount"]) == Decimal("1541.90")
    assert (row.period_start, row.period_end, row.due_date) == (
        rem.period_start,
        rem.period_end,
        rem.due_date,
    )
    components = row.details["components"]
    assert set(components) == {
        "cpp_employee",
        "cpp_employer",
        "cpp2_employee",
        "cpp2_employer",
        "ei_employee",
        "ei_employer",
        "income_tax",
    }
    assert sum(Decimal(v) for v in components.values()) == row.amount_due
    assert components["income_tax"] == "764.20"
    assert Decimal(components["cpp_employee"]) + Decimal(components["cpp_employer"]) + Decimal(
        components["cpp2_employee"]
    ) + Decimal(components["cpp2_employer"]) == Decimal("573.08")
    assert row.details["remitter_type"] == "regular"
    assert row.label == "Payroll source deductions — 2026-12-01 to 2026-12-31"


def test_manual_record_counts_as_paid_elsewhere(ctx: dict[str, Any]) -> None:
    org, rem = ctx["org"], ctx["rem"]
    record_payment(
        rem,
        reference="BANK-123",
        paid_on=rem.period_end,
        bank_account=chequing(org),
        user=ctx["team"]["omar"],
        amount=Decimal("1000.00"),
        override_reason="Paid from the line of credit attached to chequing",
    )
    [row] = refresh(org, ["payroll"])
    assert (row.paid_elsewhere, row.amount_paid, row.balance, row.status) == (
        Decimal("1000.00"),
        Decimal("0.00"),
        Decimal("541.90"),
        "partly_paid",
    )
