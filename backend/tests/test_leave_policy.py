"""M-03-T03 — ``LeavePolicy``: organisation-level policy per leave type (accrual method,
carry-over cap, negative balance) linked to the provincial / federal rule.

Acceptance: CRUD. Also: the rule a policy follows by years of service, validation (rate, days,
no-balance types, rule needed, negative limit, expiry, unique name), DB checks, audit trail,
organisation scoping and row-level security.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.audit.models import AuditEvent
from numo9.leave.models import AccrualMethod, LeaveError, LeavePolicy, LeaveType
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 6, 1)


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def make(org: Organisation, **fields: Any) -> LeavePolicy:
    values: dict[str, Any] = {
        "name": "Vacation (Ontario)",
        "leave_type": LeaveType.VACATION,
        "accrual_method": AccrualMethod.PER_PERIOD_PCT,
        "jurisdiction": "ON",
        "follows_rule": True,
        **fields,
    }
    with org_context(org):
        policy = LeavePolicy(organisation=org, **values)
        policy.save()
        return policy


def code(error: LeaveError) -> str:
    return str(next(iter(error.error_dict.values()))[0].code)


def test_crud(org: Organisation) -> None:
    policy = make(
        org, carry_over_cap_days=Decimal("5"), allow_negative=True, negative_limit_days=Decimal("5")
    )
    with org_context(org):
        loaded = LeavePolicy.objects.get(public_id=policy.public_id)
        assert loaded.carry_over_cap_days == Decimal("5") and loaded.allow_negative
        loaded.carry_over_cap_days = Decimal("10")
        loaded.save()
        assert LeavePolicy.objects.get(pk=policy.pk).carry_over_cap_days == Decimal("10")
        loaded.soft_delete()
        assert LeavePolicy.objects.filter(deleted_at__isnull=True).count() == 0
        # the name is free again once deleted
        make(org)
    actions = list(
        AuditEvent.objects.unscoped(reason="test")
        .filter(object_type="leave.LeavePolicy", object_id=str(policy.public_id))
        .order_by("id")
        .values_list("action", flat=True)
    )
    assert actions == [
        "leave.leavepolicy.created",
        "leave.leavepolicy.updated",
        "leave.leavepolicy.deleted",
    ]


def test_linked_to_the_rule_by_years_of_service(org: Organisation) -> None:
    policy = make(org)
    four = policy.rule(4, DAY)
    five = policy.rule(5, DAY)
    assert four is not None and four.vacation_pct == Decimal("4")
    assert five is not None and five.vacation_pct == Decimal("6") and five.weeks == Decimal("3")
    own = make(org, name="Vacation 8 %", follows_rule=False, accrual_rate=Decimal("8"))
    assert own.rule(5, DAY) is None


def test_own_entitlements(org: Organisation) -> None:
    make(
        org,
        name="Sick days",
        leave_type=LeaveType.SICK,
        accrual_method=AccrualMethod.ANNUAL_GRANT,
        follows_rule=False,
        jurisdiction="",
        annual_days=Decimal("6"),
    )
    make(
        org,
        name="Banked time",
        leave_type=LeaveType.PERSONAL,
        accrual_method=AccrualMethod.PER_HOUR,
        follows_rule=False,
        jurisdiction="",
        accrual_rate=Decimal("0.0385"),
    )
    make(
        org,
        name="Unpaid",
        leave_type=LeaveType.UNPAID,
        accrual_method=AccrualMethod.NONE,
        follows_rule=False,
        jurisdiction="",
    )


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"name": "  "}, "leave.policy.name"),
        ({"follows_rule": False}, "leave.policy.rate"),
        (
            {"follows_rule": False, "accrual_method": AccrualMethod.ANNUAL_GRANT},
            "leave.policy.days",
        ),
        ({"follows_rule": False, "accrual_rate": Decimal("120")}, "leave.policy.rate_range"),
        ({"jurisdiction": ""}, "leave.policy.jurisdiction"),
        (
            {
                "leave_type": LeaveType.SICK,
                "jurisdiction": "MB",
                "accrual_method": AccrualMethod.ANNUAL_GRANT,
            },
            "leave.policy.no_rule",
        ),
        ({"leave_type": LeaveType.UNPAID}, "leave.policy.no_balance_type"),
        ({"negative_limit_days": Decimal("3")}, "leave.policy.negative"),
        ({"carry_over_expiry_months": 0}, "leave.policy.expiry"),
    ],
)
def test_validation(org: Organisation, fields: dict[str, Any], expected: str) -> None:
    with pytest.raises(LeaveError) as caught:
        make(org, **fields)
    assert code(caught.value) == expected


def test_name_unique_per_organisation(org: Organisation) -> None:
    make(org)
    with pytest.raises(LeaveError) as caught:
        make(org, name="vacation (ontario)")
    assert code(caught.value) == "leave.policy.name_taken"
    make(Organisation.objects.create(name="Other Co."))  # another organisation may reuse it


def test_database_checks(org: Organisation) -> None:
    with org_context(org), transaction.atomic(), pytest.raises(IntegrityError):
        LeavePolicy.objects.bulk_create(
            [
                LeavePolicy(
                    organisation=org,
                    name="X",
                    leave_type="vacation",
                    negative_limit_days=Decimal("2"),
                )
            ]
        )


def test_scoped_to_the_organisation_and_row_level_security(org: Organisation) -> None:
    make(org)
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        assert LeavePolicy.objects.count() == 0
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
            "WHERE relname = 'leave_leavepolicy'"
        )
        assert cursor.fetchone() == (True, True)
