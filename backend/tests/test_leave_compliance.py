"""M-03-T15 — provincial accrual fixtures (ON, BC, AB, QC, NS, federal).

Acceptance: all pass (fixture suite). Each file of ``tests/fixtures/compliance/leave/`` holds
hand-computed expectations from the statute it cites (README there): per-period accruals around
the service anniversary (rate, hours of leave, vacation pay, years of service), yearly grants of
the rule's weeks, and the next step by years of service — run against the accrual service
(M-03-T05) and the seeded provincial rules (M-03-T02).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.leave import accrual
from numo9.leave.models import ProvincialLeaveRule
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.leave_helpers import employee, policy

pytestmark = pytest.mark.django_db
FIXTURES = Path(__file__).parent / "fixtures" / "compliance" / "leave"
FILES = sorted(FIXTURES.glob("*.yaml"))
D = Decimal


def load(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data


def day(value: str) -> dt.date:
    return dt.date.fromisoformat(value)


def test_the_six_jurisdictions_are_covered() -> None:
    assert {load(path)["jurisdiction"] for path in FILES} == {"ON", "BC", "AB", "QC", "NS", "FED"}


@pytest.mark.parametrize("path", FILES, ids=[path.stem for path in FILES])
def test_fixture(path: Path) -> None:
    case = load(path)
    org = Organisation.objects.create(name=f"Fixture {case['jurisdiction']}")
    worker = employee(
        org, hire_date=day(case["hire_date"]), province_of_employment=case["province"]
    )
    jurisdiction = case["jurisdiction"]
    per_period = policy(org, name=f"Vacation pay ({jurisdiction})", jurisdiction=jurisdiction)
    grant = policy(
        org,
        name=f"Vacation time ({jurisdiction})",
        jurisdiction=jurisdiction,
        accrual_method="annual_grant",
    )
    with org_context(org):
        for row in case["accruals"]:
            posted = accrual.accrue_period(
                per_period,
                worker,
                period_start=day(row["start"]),
                period_end=day(row["end"]),
                hours_worked=D(row["hours_worked"]),
                earnings=D(row["earnings"]),
            )
            assert posted is not None, row["name"]
            entry = posted.entry
            got = (entry.rate, entry.hours, entry.amount, entry.detail["years_of_service"])
            want = (D(row["rate"]), D(row["hours"]), D(row["amount"]), row["years"])
            assert got == want, f"{path.stem}: {row['name']}"
        for row in case["grants"]:
            posted = accrual.grant_year(grant, worker, row["year"])
            assert posted is not None, f"{path.stem}: grant {row['year']}"
            assert (posted.entry.days, posted.entry.detail["years_of_service"]) == (
                D(row["days"]),
                row["years"],
            ), f"{path.stem}: grant {row['year']}"
        step = case["next_step"]
        found = accrual.next_step(per_period, worker, day(step["seen_on"]))
        assert found is not None, path.stem
        when, rule = found
        assert (when, rule.vacation_pct, rule.weeks) == (
            day(step["day"]),
            D(step["pct"]),
            D(step["weeks"]),
        ), path.stem
    # the rules used are the seeded ones, still awaiting the client's confirmation
    assert not ProvincialLeaveRule.objects.filter(
        jurisdiction=jurisdiction, client_confirmed=True
    ).exists()
