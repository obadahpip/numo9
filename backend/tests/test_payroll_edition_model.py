"""N-12-T02 — ``PayrollEdition`` and its status machine (draft → validated → active → superseded).

Acceptance: illegal transitions are rejected. Also: a new edition starts as a draft, in-force
editions are never edited nor deleted, only drafts are deleted, the effective date is in the tax
year, the checksum is unique, the model is platform data and its changes reach the platform
audit log.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.audit.models import AuditEvent
from numo9.payroll.models import (
    TRANSITIONS,
    EditionStatus,
    PayrollEdition,
    PayrollError,
    can_transition,
)
from numo9.tenancy.checks import PLATFORM_MODELS
from tests.payroll_helpers import make_edition

pytestmark = pytest.mark.django_db

D, V, A, S = (
    EditionStatus.DRAFT,
    EditionStatus.VALIDATED,
    EditionStatus.ACTIVE,
    EditionStatus.SUPERSEDED,
)


def code_of(error: PayrollError) -> str:
    return str(next(iter(error.error_dict.values()))[0].code)


def moved(edition: PayrollEdition, *statuses: str) -> PayrollEdition:
    for status in statuses:
        edition.transition(status)
        edition.save()
    return edition


@pytest.mark.parametrize(
    ("current", "target", "allowed"),
    [
        (D, V, True),
        (D, A, False),
        (D, S, False),
        (V, A, True),
        (V, D, True),
        (V, S, False),
        (A, S, True),
        (A, D, False),
        (A, V, False),
        (S, A, False),
        (S, D, False),
        (S, V, False),
    ],
)
def test_transition_table(current: str, target: str, allowed: bool) -> None:
    assert can_transition(current, target) is allowed


def test_every_status_has_an_entry() -> None:
    assert set(TRANSITIONS) == set(EditionStatus.values)


def test_happy_path_through_every_status() -> None:
    edition = moved(make_edition(), V, A, S)
    edition.refresh_from_db()
    assert edition.status == S


@pytest.mark.parametrize("path", [(A,), (S,), (V, S), (V, A, V), (V, A, D)])
def test_illegal_transition_is_rejected(path: tuple[str, ...]) -> None:
    edition = make_edition()
    with pytest.raises(PayrollError) as caught:
        moved(edition, *path)
    assert code_of(caught.value) == "payroll.edition.transition"


def test_assigning_an_illegal_status_directly_is_rejected_on_save() -> None:
    edition = make_edition()
    edition.status = A
    with pytest.raises(PayrollError) as caught:
        edition.save()
    assert code_of(caught.value) == "payroll.edition.transition"
    assert PayrollEdition.objects.get(pk=edition.pk).status == D


def test_a_new_edition_starts_as_a_draft() -> None:
    with pytest.raises(PayrollError):
        make_edition(status=A)


def test_an_active_edition_is_never_edited() -> None:
    edition = moved(make_edition(), V, A)
    edition.name = "Changed"
    with pytest.raises(PayrollError) as caught:
        edition.save()
    assert code_of(caught.value) == "payroll.edition.frozen"
    edition.refresh_from_db()
    edition.effective_until = dt.date(2026, 7, 1)
    edition.transition(S)
    edition.save()  # activation bookkeeping is allowed
    edition.metadata = {"x": 1}
    with pytest.raises(PayrollError):
        edition.save()


def test_only_drafts_are_deleted() -> None:
    draft = make_edition(name="Draft")
    draft.delete()
    active = moved(make_edition(name="Active"), V, A)
    with pytest.raises(PayrollError) as caught:
        active.delete()
    assert code_of(caught.value) == "payroll.edition.not_draft"
    with pytest.raises(PayrollError):
        PayrollEdition.objects.filter(pk=active.pk).delete()
    assert PayrollEdition.objects.filter(pk=active.pk).exists()


def test_effective_date_must_be_in_the_tax_year() -> None:
    with pytest.raises(PayrollError) as caught:
        make_edition(effective_from=dt.date(2025, 12, 31))
    assert code_of(caught.value) == "payroll.edition.effective_year"


def test_effective_until_not_before_effective_from() -> None:
    with pytest.raises(PayrollError):
        make_edition(effective_until=dt.date(2025, 12, 1), tax_year=2026)


def test_checksum_is_unique_in_the_database() -> None:
    first = make_edition()
    kwargs: dict[str, Any] = {"checksum": first.checksum}
    with transaction.atomic(), pytest.raises(IntegrityError):
        PayrollEdition.objects.bulk_create(
            [
                PayrollEdition(
                    name="Copy",
                    tax_year=2026,
                    effective_from=dt.date(2026, 1, 1),
                    source_format="json",
                    **kwargs,
                )
            ]
        )


def test_in_force_on() -> None:
    edition = moved(make_edition(), V, A)
    assert edition.in_force_on(dt.date(2026, 3, 1))
    assert not edition.in_force_on(dt.date(2025, 12, 31))
    edition.effective_until = dt.date(2026, 7, 1)
    assert edition.in_force_on(dt.date(2026, 6, 30))
    assert not edition.in_force_on(dt.date(2026, 7, 1))
    assert not make_edition(name="Draft").in_force_on(dt.date(2026, 3, 1))


def test_platform_model_and_platform_audit() -> None:
    assert "payroll.PayrollEdition" in PLATFORM_MODELS
    edition = moved(make_edition(), V)
    events = (
        AuditEvent.objects.unscoped(reason="test")
        .filter(object_type="payroll.PayrollEdition", object_id=str(edition.public_id))
        .order_by("id")
    )
    actions = [e.action for e in events]
    assert actions == ["payroll.payrolledition.created", "payroll.payrolledition.updated"]
    assert all(e.organisation_id is None for e in events)
    assert "source_payload" not in (events[0].changes or {})
