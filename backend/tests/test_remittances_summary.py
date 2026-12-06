"""N-07-T07 — PD7A-style summary: gross payroll, employees in the last pay period, the amount by
component.

Acceptance: PD7A-style summary correct on fixture (the N-02 regular run of Maya Chen and Omar
Haddad plus a bonus run for Maya, posted in December 2026, regular remitter). Also: the
components add up to the amount, each run's share adds up too (a reversal negative), the Québec
note only when there are Québec amounts, the rolled due date and labels.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from freezegun import freeze_time

from numo9.payroll.models import PayItemKind
from numo9.payroll.posting import post
from numo9.payroll.reversal import reverse
from numo9.remittances.aggregation import refresh
from numo9.remittances.models import Remittance
from numo9.remittances.summary import pd7a
from numo9.tenancy.context import org_context
from tests.payroll_run_helpers import PAY_DATE, approved_run, chart_org, payroll_team
from tests.remittance_helpers import posted_run, profile

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def frozen() -> Any:
    with freeze_time("2026-12-06 15:00:00", tick=True):  # statuses depend on "today"
        yield


S, E = PayItemKind.STATUTORY, PayItemKind.EMPLOYER
BONUS = [
    (PayItemKind.EARNING, "bonus", "1000.00"),
    (S, "cpp", "59.50"),
    (S, "ei", "16.30"),
    (S, "income_tax", "250.00"),
    (E, "cpp_employer", "59.50"),
    (E, "ei_employer", "22.82"),
]


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    team = payroll_team(org)
    profile(org, "regular")
    regular = post(approved_run(org, team), team["dana"]).run
    with org_context(org):
        maya = regular.lines.get(worker__legal_last_name="Chen").worker
    bonus = posted_run(org, team, [(maya, BONUS)])
    remittance = refresh(org, PAY_DATE)
    assert remittance is not None
    return {"org": org, "team": team, "regular": regular, "bonus": bonus, "rem": remittance}


def test_pd7a_summary_on_the_fixture(ctx: dict[str, Any]) -> None:
    body = pd7a(ctx["rem"])
    assert body["rp_account"] == "123456782 RP 0001"
    assert (body["remitter_type"], body["remitter_type_label"]) == ("regular", "Regular (monthly)")
    assert (body["period_start"], body["period_end"], body["due_date"]) == (
        "2026-12-01",
        "2026-12-31",
        "2027-01-15",
    )
    assert (body["rolled"], body["holidays_checked"]) == (False, True)
    assert (body["status"], body["status_label"]) == ("open", "Open")
    # Gross payroll = 6,173.07 regular + 1,000.00 bonus; employees of the last regular pay period.
    assert (body["gross_payroll"], body["employee_count"], body["run_count"]) == ("7173.07", 2, 2)
    assert body["components"] == [
        {
            "key": "cpp",
            "label": "CPP",
            "employee": "346.04",
            "employer": "346.04",
            "total": "692.08",
        },
        {"key": "cpp2", "label": "CPP2", "employee": "0.00", "employer": "0.00", "total": "0.00"},
        {"key": "ei", "label": "EI", "employee": "101.56", "employer": "142.18", "total": "243.74"},
        {
            "key": "income_tax",
            "label": "Income tax (federal + provincial)",
            "employee": "1014.20",
            "employer": None,
            "total": "1014.20",
        },
    ]
    assert (body["amount"], body["paid_amount"], body["balance"]) == ("1950.02", "0.00", "1950.02")
    assert sum(Decimal(c["total"]) for c in body["components"]) == Decimal(body["amount"])
    assert (body["rq_amount"], body["rq_note"], body["recalculated_after_payment"]) == (
        "0.00",
        "",
        False,
    )
    assert [
        (r["number"], r["run_type"], r["pay_date"], r["off_cycle"], r["amount"])
        for r in body["runs"]
    ] == [
        ("2026-01", "regular", "2026-12-11", False, "1541.90"),
        ("2026-02", "bonus", "2026-12-18", True, "408.12"),
    ]


def test_shares_add_up_with_a_reversal_and_the_quebec_note(ctx: dict[str, Any]) -> None:
    org, team = ctx["org"], ctx["team"]
    reverse(ctx["regular"], team["omar"], "Wrong hours for both employees")
    rem = refresh(org, PAY_DATE)
    assert rem is not None
    body = pd7a(rem)
    shares = [(r["number"], r["reversal"], r["amount"]) for r in body["runs"]]
    assert shares == [  # by pay date: the reversal is dated the original's pay date
        ("2026-01", False, "1541.90"),
        ("2026-03", True, "-1541.90"),
        ("2026-02", False, "408.12"),
    ]
    assert (
        sum(Decimal(r["amount"]) for r in body["runs"])
        == Decimal(body["amount"])
        == Decimal("408.12")
    )
    assert body["employee_count"] == 1
    with org_context(org):
        Remittance.objects.filter(pk=rem.pk).update(rq_amount=Decimal("286.32"))
        rem.refresh_from_db()
    note = pd7a(rem)["rq_note"]
    assert note.startswith("Québec amounts (QPP, QPIP, Québec income tax) of 286.32")


def test_rolled_due_date(ctx: dict[str, Any]) -> None:
    rem = ctx["rem"]
    with org_context(rem.organisation):
        Remittance.objects.filter(pk=rem.pk).update(
            nominal_due_date=dt.date(2027, 1, 10), due_date=dt.date(2027, 1, 11)
        )
        rem.refresh_from_db()
    body = pd7a(rem)
    assert (body["nominal_due_date"], body["due_date"], body["rolled"]) == (
        "2027-01-10",
        "2027-01-11",
        True,
    )
