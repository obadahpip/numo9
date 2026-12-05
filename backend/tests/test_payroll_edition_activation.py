"""N-12-T08 — activation: effective date, no overlap, supersede previous, audit.

Acceptance: two editions in force on the same date are impossible (unit + property). Also: only
validated editions are activated, the effective date is in the tax year, the uploader can't
activate (two-person rule), the previous edition keeps the earlier pay dates, a corrected edition
for the same date replaces the old one, an earlier edition activated after a later one stops when
the later one starts, the activation is audited and announced after commit.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.payroll.activation import activate_edition, edition_activated
from numo9.payroll.models import EditionStatus, PayrollEdition, PayrollError
from tests.payroll_helpers import make_edition

pytestmark = pytest.mark.django_db

D = dt.date


def UserFactory() -> User:  # noqa: N802
    return User.objects.create_user(f"pat{User.objects.count()}@maple.ca", name="Pat Owner")


JAN_1 = D(2026, 1, 1)


def validated(day: dt.date = JAN_1, **kwargs: Any) -> PayrollEdition:
    edition = make_edition(name=f"Edition {day} {kwargs}", effective_from=day, **kwargs)
    edition.transition(EditionStatus.VALIDATED)
    edition.save()
    return edition


def in_force(day: dt.date) -> list[PayrollEdition]:
    return [e for e in PayrollEdition.objects.in_force() if e.in_force_on(day)]


def test_activation_sets_dates_status_and_actor() -> None:
    edition = validated()
    user = UserFactory()
    activate_edition(edition, activated_by=user)
    edition.refresh_from_db()
    assert edition.status == EditionStatus.ACTIVE
    assert edition.effective_from == D(2026, 1, 1) and edition.effective_until is None
    assert edition.activated_by == user and edition.activated_at is not None


def test_only_validated_editions_are_activated() -> None:
    draft = make_edition()
    with pytest.raises(PayrollError) as caught:
        activate_edition(draft)
    assert caught.value.error_dict["status"][0].code == "payroll.edition.transition"


def test_effective_date_must_be_in_the_tax_year() -> None:
    with pytest.raises(PayrollError) as caught:
        activate_edition(validated(), effective_from=D(2027, 1, 1))
    assert caught.value.error_dict["effective_from"][0].code == "payroll.edition.effective_year"


def test_uploader_cannot_activate() -> None:
    uploader = UserFactory()
    edition = validated(uploaded_by=uploader)
    with pytest.raises(PayrollError) as caught:
        activate_edition(edition, activated_by=uploader)
    assert caught.value.error_dict["activated_by"][0].code == "payroll.edition.same_person"
    activate_edition(edition, activated_by=UserFactory())


def test_july_supersedes_january_from_1_july() -> None:
    january = activate_edition(validated(D(2026, 1, 1)))
    july = activate_edition(validated(D(2026, 7, 1)))
    january.refresh_from_db()
    assert january.status == EditionStatus.SUPERSEDED
    assert january.effective_until == D(2026, 7, 1) and january.superseded_at is not None
    assert in_force(D(2026, 6, 30)) == [january]
    assert in_force(D(2026, 7, 1)) == [july]
    assert in_force(D(2026, 12, 31)) == [july]


def test_effective_date_can_be_chosen_at_activation() -> None:
    edition = activate_edition(validated(D(2026, 7, 1)), effective_from=D(2026, 7, 15))
    assert edition.effective_from == D(2026, 7, 15)


def test_corrected_edition_for_the_same_date_replaces_the_old_one() -> None:
    old = activate_edition(validated(D(2026, 1, 1)))
    corrected = activate_edition(validated(D(2026, 1, 1)))
    old.refresh_from_db()
    assert old.status == EditionStatus.SUPERSEDED
    assert old.effective_until == old.effective_from  # never in force any more
    assert in_force(D(2026, 1, 1)) == [corrected]


def test_correcting_january_after_july_stops_at_july() -> None:
    january = activate_edition(validated(D(2026, 1, 1)))
    july = activate_edition(validated(D(2026, 7, 1)))
    fixed = activate_edition(validated(D(2026, 1, 1)))
    january.refresh_from_db()
    july.refresh_from_db()
    assert fixed.status == EditionStatus.SUPERSEDED and fixed.effective_until == D(2026, 7, 1)
    assert july.status == EditionStatus.ACTIVE
    assert in_force(D(2026, 3, 1)) == [fixed]
    assert in_force(D(2026, 8, 1)) == [july]
    assert january.effective_until == january.effective_from


def test_two_editions_in_force_on_the_same_date_are_impossible_in_the_database() -> None:
    first = activate_edition(validated(D(2026, 1, 1)))
    second = validated(D(2026, 7, 1))
    with transaction.atomic(), pytest.raises(IntegrityError):
        PayrollEdition._base_manager.filter(pk=second.pk).update(status=EditionStatus.ACTIVE)
    assert first.status == EditionStatus.ACTIVE


def test_activation_is_audited_and_announced_after_commit(
    django_capture_on_commit_callbacks: Any,
) -> None:
    january = activate_edition(validated(D(2026, 1, 1)))
    received: list[dict[str, Any]] = []

    def listener(**kwargs: Any) -> None:
        received.append(kwargs)

    edition_activated.connect(listener)
    try:
        with django_capture_on_commit_callbacks(execute=True):
            july = activate_edition(validated(D(2026, 7, 1)))
    finally:
        edition_activated.disconnect(listener)
    assert received and received[0]["edition"] == july
    assert [e.pk for e in received[0]["superseded"]] == [january.pk]
    event = (
        AuditEvent.objects.unscoped(reason="test")
        .filter(action="payroll.edition.activated", object_id=str(july.public_id))
        .get()
    )
    assert event.organisation_id is None
    assert event.meta["superseded"] == [str(january.public_id)]


DAYS = st.dates(min_value=D(2026, 1, 1), max_value=D(2026, 12, 31))


@settings(max_examples=25, deadline=None)
@given(starts=st.lists(DAYS, min_size=1, max_size=6))
def test_property_never_two_editions_in_force_on_one_day(starts: list[dt.date]) -> None:
    with transaction.atomic():
        activated: list[PayrollEdition] = []
        for start in starts:
            activated.append(activate_edition(validated(start)))
            # the edition just activated is in force on its first day
            assert in_force(start) == [activated[-1]]
        probe = sorted({*starts, D(2026, 12, 31), *(s - dt.timedelta(days=1) for s in starts)})
        for day in probe:
            assert len(in_force(day)) <= 1
        # every day from the earliest start is covered
        first = min(starts)
        for day in probe:
            if day >= first:
                assert len(in_force(day)) == 1
        transaction.set_rollback(True)
