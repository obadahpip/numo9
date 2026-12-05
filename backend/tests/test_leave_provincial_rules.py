"""M-03-T02 — ``ProvincialLeaveRule`` + seed for the 13 provinces and territories and federal.

Acceptance: the seed loads; rows are effective-dated. Also: rule lookup by years of service (ON
4 % → 6 % at 5 years, SK 3 → 4 weeks at 10, federal 4 weeks at 10, QC 3 weeks at 3), versions
never overlap (database), validation of the entitlement fields, seed idempotent and flagged
"client to confirm", platform data.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from numo9.leave.models import (
    Jurisdiction,
    LeaveError,
    LeaveType,
    ProvincialLeaveRule,
    rule_for,
)
from numo9.leave.seed import load_seed, seed_rules
from numo9.tenancy.checks import PLATFORM_MODELS

pytestmark = pytest.mark.django_db
D = dt.date
DAY = D(2026, 6, 1)


def test_seed_loads_vacation_for_13_jurisdictions_and_federal() -> None:
    vacation = ProvincialLeaveRule.objects.filter(leave_type=LeaveType.VACATION)
    assert set(vacation.values_list("jurisdiction", flat=True)) == set(Jurisdiction.values)
    assert len(Jurisdiction.values) == 14
    assert ProvincialLeaveRule.objects.count() == len(load_seed()["rules"])
    assert not ProvincialLeaveRule.objects.filter(client_confirmed=True).exists()
    assert all("client to confirm" in r.note for r in ProvincialLeaveRule.objects.all())
    assert all(r.source for r in ProvincialLeaveRule.objects.all())


def test_rows_are_effective_dated() -> None:
    assert set(ProvincialLeaveRule.objects.values_list("effective_from", flat=True)) == {
        D(2026, 1, 1)
    }
    assert ProvincialLeaveRule.objects.on(D(2025, 12, 31)).count() == 0
    assert ProvincialLeaveRule.objects.on(DAY).count() == ProvincialLeaveRule.objects.count()


@pytest.mark.parametrize(
    ("jurisdiction", "years", "weeks", "pct"),
    [
        ("ON", 0, "2", "4"),
        ("ON", 4, "2", "4"),
        ("ON", 5, "3", "6"),
        ("SK", 9, "3", "5.77"),
        ("SK", 10, "4", "7.69"),
        ("QC", 2, "2", "4"),
        ("QC", 3, "3", "6"),
        ("FED", 10, "4", "8"),
        ("NL", 14, "2", "4"),
        ("NL", 15, "3", "6"),
    ],
)
def test_vacation_rule_by_years_of_service(
    jurisdiction: str, years: int, weeks: str, pct: str
) -> None:
    rule = rule_for(jurisdiction, LeaveType.VACATION, years, DAY)
    assert rule is not None
    assert rule.weeks == Decimal(weeks) and rule.vacation_pct == Decimal(pct)


def test_other_leave_rules() -> None:
    on_sick = rule_for("ON", LeaveType.SICK, 0, DAY)
    assert on_sick is not None and on_sick.days == 3 and not on_sick.is_paid
    fed_sick = rule_for("FED", LeaveType.SICK, 0, DAY)
    assert fed_sick is not None and fed_sick.days == 10 and fed_sick.paid_days == 10
    assert rule_for("ON", LeaveType.SICK, 0, D(2025, 1, 1)) is None
    assert rule_for("MB", LeaveType.SICK, 0, DAY) is None  # not seeded


def test_versions_never_overlap_in_the_database() -> None:
    new = ProvincialLeaveRule(
        jurisdiction="ON",
        leave_type=LeaveType.VACATION,
        service_years=5,
        weeks=Decimal("3"),
        vacation_pct=Decimal("6"),
        effective_from=D(2026, 7, 1),
        source="Test",
    )
    with transaction.atomic(), pytest.raises(IntegrityError):
        ProvincialLeaveRule.objects.bulk_create([new])
    # ending the old version the day before makes room
    old = ProvincialLeaveRule.objects.get(jurisdiction="ON", leave_type="vacation", service_years=5)
    old.effective_to = D(2026, 6, 30)
    old.save()
    new.save()
    assert rule_for("ON", LeaveType.VACATION, 6, D(2026, 7, 2)) == new
    assert rule_for("ON", LeaveType.VACATION, 6, D(2026, 6, 2)) == old


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"leave_type": "vacation", "weeks": Decimal("2")}, "leave.rule.vacation"),
        ({"leave_type": "sick"}, "leave.rule.days"),
        (
            {"leave_type": "sick", "days": Decimal("2"), "paid_days": Decimal("3")},
            "leave.rule.paid_days",
        ),
        (
            {
                "leave_type": "sick",
                "days": Decimal("2"),
                "effective_to": D(2025, 1, 1),
            },
            "leave.rule.dates",
        ),
    ],
)
def test_validation(fields: dict[str, object], code: str) -> None:
    rule = ProvincialLeaveRule(
        jurisdiction="MB", effective_from=D(2027, 1, 1), source="Test", **fields
    )
    with pytest.raises(LeaveError) as caught:
        rule.save()
    assert next(iter(caught.value.error_dict.values()))[0].code == code


def test_database_requires_the_entitlement() -> None:
    with transaction.atomic(), pytest.raises(IntegrityError):
        ProvincialLeaveRule.objects.bulk_create(
            [
                ProvincialLeaveRule(
                    jurisdiction="MB",
                    leave_type="vacation",
                    effective_from=D(2027, 1, 1),
                    source="Test",
                )
            ]
        )


def test_seed_is_idempotent() -> None:
    before = ProvincialLeaveRule.objects.count()
    assert seed_rules() == 0
    assert ProvincialLeaveRule.objects.count() == before


def test_platform_data() -> None:
    assert "leave.ProvincialLeaveRule" in PLATFORM_MODELS
