"""N-02-T02 — ``PaySchedule``: frequency, periods a year, anchor, pay-date offset, holiday rule.

Acceptance: CRUD. Also: periods a year follow the frequency (T4127 P), anchor rules for
semi-monthly / monthly, offset range, unique name, DB checks, audit trail, organisation scoping
and row-level security.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.audit.models import AuditEvent
from numo9.payroll.models import HolidayRule, PayFrequency, PaySchedule, PayScheduleError
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def make(org: Organisation, **fields: Any) -> PaySchedule:
    values: dict[str, Any] = {
        "name": "Bi-weekly staff",
        "frequency": PayFrequency.BIWEEKLY,
        "anchor_date": dt.date(2026, 1, 4),
        "pay_date_offset_days": 6,
        **fields,
    }
    with org_context(org):
        schedule = PaySchedule(organisation=org, **values)
        schedule.full_clean()
        schedule.save()
        return schedule


def codes(error: PayScheduleError) -> set[str]:
    return {str(e.code) for errors in error.error_dict.values() for e in errors}


def test_crud(org: Organisation) -> None:
    schedule = make(org)
    with org_context(org):
        loaded = PaySchedule.objects.get(public_id=schedule.public_id)
        assert loaded.periods_per_year == 26
        assert loaded.holiday_rule == HolidayRule.PREVIOUS_BUSINESS_DAY and loaded.active
        loaded.frequency = PayFrequency.WEEKLY
        loaded.holiday_rule = HolidayRule.NEXT_BUSINESS_DAY
        loaded.full_clean()
        loaded.save()
        again = PaySchedule.objects.get(pk=schedule.pk)
        assert again.periods_per_year == 52 and again.holiday_rule == "next"
        again.soft_delete()
        assert PaySchedule.objects.filter(deleted_at__isnull=True).count() == 0


@pytest.mark.parametrize(
    ("frequency", "anchor", "periods"),
    [
        (PayFrequency.WEEKLY, dt.date(2026, 1, 3), 52),
        (PayFrequency.BIWEEKLY, dt.date(2026, 1, 4), 26),
        (PayFrequency.SEMI_MONTHLY, dt.date(2026, 1, 16), 24),
        (PayFrequency.MONTHLY, dt.date(2026, 1, 1), 12),
    ],
)
def test_periods_a_year_follow_the_frequency(
    org: Organisation, frequency: str, anchor: dt.date, periods: int
) -> None:
    assert make(org, frequency=frequency, anchor_date=anchor).periods_per_year == periods


def test_nominal_pay_date(org: Organisation) -> None:
    schedule = make(org)
    assert schedule.nominal_pay_date(dt.date(2026, 12, 5)) == dt.date(2026, 12, 11)
    early = make(org, name="Current", pay_date_offset_days=-2)
    assert early.nominal_pay_date(dt.date(2026, 12, 5)) == dt.date(2026, 12, 3)


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"name": "  "}, "payroll.schedule.name"),
        (
            {"frequency": PayFrequency.SEMI_MONTHLY, "anchor_date": dt.date(2026, 1, 5)},
            "payroll.schedule.anchor_semi_monthly",
        ),
        (
            {"frequency": PayFrequency.MONTHLY, "anchor_date": dt.date(2026, 1, 29)},
            "payroll.schedule.anchor_monthly",
        ),
        ({"pay_date_offset_days": 32}, "payroll.schedule.offset"),
        ({"pay_date_offset_days": -8}, "payroll.schedule.offset"),
    ],
)
def test_validation(org: Organisation, fields: dict[str, Any], code: str) -> None:
    with org_context(org):
        schedule = PaySchedule(
            organisation=org,
            **{
                "name": "Staff",
                "frequency": PayFrequency.BIWEEKLY,
                "anchor_date": dt.date(2026, 1, 4),
                **fields,
            },
        )
        with pytest.raises(PayScheduleError) as caught:
            schedule.clean()
    assert code in codes(caught.value)


def test_name_unique_case_insensitive_among_live(org: Organisation) -> None:
    first = make(org, name="Bi-weekly staff")
    with org_context(org):
        twin = PaySchedule(
            organisation=org,
            name="BI-WEEKLY   staff",
            frequency=PayFrequency.WEEKLY,
            anchor_date=dt.date(2026, 1, 3),
        )
        with pytest.raises(PayScheduleError) as caught:
            twin.clean()
        assert "payroll.schedule.name_taken" in codes(caught.value)
        first.soft_delete()
        twin.clean()
        twin.save()


def test_database_checks(org: Organisation) -> None:
    schedule = make(org)
    with org_context(org):
        for values in (
            {"periods_per_year": 27},
            {"frequency": "fortnightly"},
            {"pay_date_offset_days": 90},
            {"holiday_rule": "sometimes"},
            {"frequency": PayFrequency.SEMI_MONTHLY, "periods_per_year": 24},
        ):
            with pytest.raises(IntegrityError), transaction.atomic():
                PaySchedule.objects.filter(pk=schedule.pk).update(**values)


def test_changes_are_audited(org: Organisation) -> None:
    schedule = make(org)
    with org_context(org):
        schedule.pay_date_offset_days = 5
        schedule.save()
        actions = list(
            AuditEvent.objects.filter(object_id=str(schedule.public_id))
            .order_by("id")
            .values_list("action", "changes")
        )
    assert [a for a, _c in actions] == [
        "payroll.payschedule.created",
        "payroll.payschedule.updated",
    ]
    assert actions[1][1]["pay_date_offset_days"] == [6, 5]


def test_scoped_to_the_organisation_and_row_level_security(org: Organisation) -> None:
    make(org)
    other = Organisation.objects.create(name="Other Ltd.")
    with org_context(other):
        assert PaySchedule.objects.count() == 0
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
            "WHERE relname = 'payroll_payschedule'"
        )
        assert cursor.fetchone() == (True, True)
