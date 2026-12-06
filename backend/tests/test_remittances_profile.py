"""N-07-T02 — ``RemitterProfile``: the remitter type per RP program account with effective
dates.

Acceptance: CRUD; one active per date. Also: the RP account must be the organisation's RP
registration, dates in order and not before the account starts; the database refuses overlaps;
change of remitter type on 1 January ends the profile in force the day before; a later profile
blocks a change; archive frees the dates; audit; RLS; organisation scoping.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.remittances.models import RemittanceError, RemitterProfile, RemitterType
from numo9.remittances.profiles import (
    archive_profile,
    change_remitter_type,
    end_profile,
    live,
    profile_on,
    update_profile,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import rls_flags
from tests.remittance_helpers import BN, profile, rp_account

pytestmark = pytest.mark.django_db

JAN_1 = dt.date(2026, 1, 1)


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def codes(error: RemittanceError) -> set[str]:
    return {e.code for errors in error.error_dict.values() for e in errors if e.code}


def test_migration_and_rls() -> None:
    assert rls_flags("remittances_remitterprofile") == (True, True)


def test_create_read_update_archive(org: Organisation) -> None:
    owner = User.objects.create_user("omar@mapleandpine.ca", name="Omar Haddad")
    row = profile(org, "regular", JAN_1, amwa=Decimal("14980.62"), amwa_year=2024, user=owner)
    assert row.registration.number == f"{BN}RP0001" and row.created_by == owner
    assert str(row) == "Regular (monthly) · 2026-01-01"
    assert profile_on(org, dt.date(2026, 7, 15)) == row
    assert profile_on(org, dt.date(2025, 12, 31)) is None
    row = update_profile(row, note="  PD7A voucher Jan 2026 ", user=owner)
    assert row.note == "PD7A voucher Jan 2026"
    row = end_profile(row, dt.date(2026, 12, 31), user=owner)
    assert profile_on(org, dt.date(2027, 1, 1)) is None and profile_on(org, dt.date(2026, 12, 31))
    with pytest.raises(ValueError):
        update_profile(row, remitter_type="quarterly")
    archive_profile(row, user=owner)
    assert list(live(org)) == [] and profile_on(org, dt.date(2026, 7, 1)) is None
    with org_context(org):
        actions = list(
            AuditEvent.objects.filter(object_id=str(row.public_id))
            .order_by("id")
            .values_list("action", "actor_user")
        )
    assert actions == [
        ("remittances.remitterprofile.created", owner.pk),
        ("remittances.remitterprofile.updated", owner.pk),
        ("remittances.remitterprofile.updated", owner.pk),
        ("remittances.remitterprofile.deleted", owner.pk),
    ]


def test_one_active_per_date(org: Organisation) -> None:
    profile(org, "regular", JAN_1)
    with pytest.raises(RemittanceError) as refused:
        profile(org, "quarterly", dt.date(2026, 4, 1))
    assert codes(refused.value) == {"remittances.profile.overlap"}
    # The database refuses it too (no model validation on this path).
    first = profile_on(org, JAN_1)
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        RemitterProfile.objects.create(
            organisation=org,
            registration=first.registration,  # type: ignore[union-attr]
            remitter_type="quarterly",
            effective_from=dt.date(2026, 4, 1),
        )


def test_change_remitter_type_on_1_january(org: Organisation) -> None:
    regular = profile(org, "regular", dt.date(2025, 1, 1))
    accelerated = change_remitter_type(
        org,
        remitter_type=RemitterType.ACCELERATED_1,
        effective_from=JAN_1,
        amwa=Decimal("31500.00"),
        amwa_year=2024,
        note="CRA letter Nov 2025",
    )
    regular.refresh_from_db()
    assert regular.effective_to == dt.date(2025, 12, 31)
    assert accelerated.registration == regular.registration
    assert profile_on(org, dt.date(2025, 12, 31)) == regular
    assert profile_on(org, JAN_1) == accelerated
    with pytest.raises(RemittanceError) as refused:
        change_remitter_type(org, remitter_type="regular", effective_from=dt.date(2025, 7, 1))
    assert codes(refused.value) == {"remittances.profile.later"}


def test_first_change_needs_an_account(org: Organisation) -> None:
    with pytest.raises(RemittanceError) as refused:
        change_remitter_type(org, remitter_type="regular", effective_from=JAN_1)
    assert codes(refused.value) == {"remittances.profile.registration"}
    made = change_remitter_type(
        org, remitter_type="regular", effective_from=JAN_1, registration=rp_account(org)
    )
    assert profile_on(org, dt.date(2026, 3, 3)) == made


def test_validation_codes(org: Organisation) -> None:
    from numo9.tax.registrations import create_registration

    bn = create_registration(org, type="bn", number=BN)
    with pytest.raises(RemittanceError) as refused:
        profile(org, registration=bn)
    assert codes(refused.value) == {"remittances.profile.registration"}
    other = Organisation.objects.create(name="Other Co.")
    foreign = rp_account(other)
    with pytest.raises(RemittanceError) as refused:
        profile(org, registration=foreign)
    assert codes(refused.value) == {"remittances.profile.registration"}
    late = rp_account(org, effective_from=dt.date(2026, 3, 1))
    with pytest.raises(RemittanceError) as refused:
        profile(org, registration=late, effective_from=JAN_1)
    assert codes(refused.value) == {"remittances.profile.before_registration"}
    with pytest.raises(RemittanceError) as refused:
        profile(
            org,
            registration=late,
            effective_from=dt.date(2026, 4, 1),
            effective_to=dt.date(2026, 3, 31),
        )
    assert "remittances.profile.period" in codes(refused.value)
    with pytest.raises(RemittanceError) as refused:
        profile(org, "monthly", registration=late, effective_from=dt.date(2026, 4, 1))
    assert "remittances.profile.type" in codes(refused.value)


def test_database_checks(org: Organisation) -> None:
    registration = rp_account(org)
    for bad in (
        {"remitter_type": "weekly"},
        {"effective_to": dt.date(2025, 12, 31)},
        {"amwa": Decimal("-1.00")},
    ):
        values = {"remitter_type": "regular", "effective_from": JAN_1, **bad}
        with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
            RemitterProfile.objects.create(organisation=org, registration=registration, **values)


def test_scoped_to_the_organisation(org: Organisation) -> None:
    profile(org)
    other = Organisation.objects.create(name="Other Co.")
    assert profile_on(other, dt.date(2026, 5, 1)) is None
    profile(other, "quarterly")  # its own profile for the same dates is fine
    with org_context(other):
        assert RemitterProfile.objects.count() == 1
