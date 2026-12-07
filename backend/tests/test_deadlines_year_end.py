"""O-04-T07 — year-end slips (T4 / T4A / T5 / RL-1, last day of February, rolled), engagement due
dates and custom entries. Acceptance: the fixtures give the expected deadlines; only custom
entries can be written."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from freezegun import freeze_time

from numo9.audit.models import AuditEvent
from numo9.deadlines.custom import add_custom, delete_custom, update_custom
from numo9.deadlines.generators import Context, engagements, year_end
from numo9.deadlines.models import Deadline
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.deadline_helpers import seeded  # noqa: F401 - fixture
from tests.remittance_helpers import profile, rp_account

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("seeded")]

day = dt.date
TODAY = day(2026, 6, 15)


def _plan(org: Organisation, generator: Any, today: dt.date = TODAY) -> list[Any]:
    with org_context(org):
        rows: list[Any] = generator(Context.of(org, today))
    return rows


def test_slips_due_last_day_of_february_rolled() -> None:
    org = Organisation.objects.create(name="Employer Ltd.")
    rp_account(org, effective_from=day(2025, 3, 1))
    rows = _plan(org, year_end)
    assert sorted((r.type, r.period_start.year, r.due_date) for r in rows) == [
        ("t4", 2025, day(2026, 3, 2)),  # 28 Feb 2026 is a Saturday
        ("t4", 2026, day(2027, 3, 1)),  # 28 Feb 2027 is a Sunday
    ]
    first = min(rows, key=lambda r: r.period_start)
    assert first.nominal_due_date == day(2026, 2, 28)
    assert first.natural_key.endswith(":t4:" + str(first.registration.public_id) + ":2025-01-01")


def test_t4a_t5_and_rl1_when_the_organisation_has_them() -> None:
    from numo9.ledger.models import Account
    from numo9.remittances.models import Remittance
    from numo9.yearend.models import T5AccountFlag
    from tests.payroll_run_helpers import chart_org

    org = chart_org("Québec Employer inc.")
    prof = profile(org, "regular")
    with org_context(org):
        Remittance.objects.create(
            organisation=org,
            profile=prof,
            registration=prof.registration,
            agency="rq",
            remitter_type="regular",
            period_start=day(2026, 1, 1),
            period_end=day(2026, 1, 31),
            nominal_due_date=day(2026, 2, 15),
            due_date=day(2026, 2, 16),
            amount=Decimal("800.00"),
        )
        account = Account.objects.filter(code__startswith="7").first() or Account.objects.first()
        assert account is not None
        T5AccountFlag.objects.create(organisation=org, account=account, kind="interest")
    rows = _plan(org, year_end)
    types_2026 = {r.type for r in rows if r.period_start.year == 2026}
    assert {"t4", "rl1"} <= types_2026
    rl1 = next(r for r in rows if r.type == "rl1" and r.period_start.year == 2026)
    assert rl1.due_date == day(2027, 3, 1)
    t5 = next(r for r in rows if r.type == "t5" and r.period_start.year == 2026)
    assert t5.registration is None and t5.natural_key.split(":")[2] == "-"
    assert t5.due_date == day(2027, 3, 1)
    assert not [r for r in rows if r.type == "t4a"]


def test_engagement_due_dates(monkeypatch: pytest.MonkeyPatch) -> None:
    from numo9.practice import catalogue
    from numo9.practice.engagements import LineInput, create_engagement
    from numo9.practice.models import Engagement
    from tests.practice_helpers import EngagementWorld

    monkeypatch.setattr(catalogue, "today", lambda: day(2026, 6, 1))
    w = EngagementWorld()
    eng = create_engagement(
        w.firm, w.maple, user=w.sam, lines=[LineInput(w.year_end)], due_date=day(2026, 8, 1)
    )
    [row] = _plan(w.maple, engagements)
    assert (row.type, row.due_date, row.source_ref) == (
        "engagement",
        day(2026, 8, 1),  # a Saturday: practice dates don't roll
        str(eng.public_id),
    )
    assert row.natural_key.endswith(f":engagement:-:{eng.public_id}")
    assert row.label == f"{eng.number} · {eng.title}"
    assert row.details["practice"] == str(w.firm.public_id)
    Engagement._base_manager.filter(pk=eng.pk).update(
        status="cancelled", cancelled_reason="Client left"
    )
    assert _plan(w.maple, engagements) == []


@freeze_time("2026-06-15 12:00:00")
def test_custom_entries_are_the_only_ones_people_write() -> None:
    org = Organisation.objects.create(name="Custom Ltd.")
    entry = add_custom(org, title="  Call Ana about T2 records ", due_date="2026-08-01")
    assert (entry.label, entry.due_date, entry.derived, entry.type) == (
        "Call Ana about T2 records",
        day(2026, 8, 1),  # custom dates don't roll
        False,
        "custom",
    )
    assert entry.due_at.isoformat() == "2026-08-01T23:59:59-04:00"
    assert entry.status == "upcoming"
    update_custom(entry, due_date=day(2026, 6, 20), title="Call Ana")
    entry.refresh_from_db()
    assert (entry.label, entry.due_date, entry.status) == ("Call Ana", day(2026, 6, 20), "due_soon")
    with pytest.raises(ValidationError) as refused:
        add_custom(org, title=" ", due_date="2026-08-01")
    assert refused.value.error_dict["title"][0].code == "deadlines.title"
    with pytest.raises(ValidationError):
        add_custom(org, title="x", due_date="next friday")
    delete_custom(entry)
    with org_context(org):
        assert not Deadline.objects.filter(deleted_at__isnull=True).exists()
        actions = list(
            AuditEvent.objects.filter(object_id=str(entry.public_id))
            .order_by("id")
            .values_list("action", flat=True)
        )
    assert actions == [
        "deadlines.custom.created",
        "deadlines.custom.updated",
        "deadlines.custom.deleted",
    ]
    derived = Deadline(organisation=org, type="t4", derived=True)
    with pytest.raises(ValidationError) as read_only:
        update_custom(derived, title="x")
    assert read_only.value.error_dict["non_field_errors"][0].code == "deadlines.derived_read_only"
