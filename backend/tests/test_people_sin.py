"""M-01-T05 — SIN validator service: format, CRA check digit (Luhn), temporary SIN (9…) needs an
expiry date, unique among the organisation's active workers.

Acceptance: an invalid SIN is rejected with a message; a temporary SIN without expiry is rejected.
Also: spaces / dashes accepted, letters and wrong lengths refused, all zeros refused, expiry on a
non-temporary SIN refused, duplicate names the other worker (and never the number), the same SIN
allowed for a terminated or archived worker and in another organisation, editing a worker keeps its
own SIN, and the stored SIN is normalised to digits with ``sin_last3``.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.exceptions import ValidationError

from numo9.people import pii
from numo9.people.models import Worker, WorkerStatus
from numo9.people.sin import check_number, is_temporary
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.people_helpers import SIN_A, SIN_B, SIN_TEMP, make_sin, worker

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def refused(org: Organisation, **fields: object) -> dict[str, list[str]]:
    with pytest.raises(ValidationError) as caught:
        worker(org, **fields)
    return {f: [e.code or "" for e in errs] for f, errs in caught.value.error_dict.items()}


@pytest.mark.parametrize("value", ["046 454 286", "046-454-286", "046454286"])
def test_accepted_forms(value: str) -> None:
    assert check_number(value) == SIN_A


@pytest.mark.parametrize(
    ("value", "code"),
    [
        ("046 454 287", "people.sin.check_digit"),
        ("04645428", "people.sin.format"),
        ("0464542861", "people.sin.format"),
        ("046a454286", "people.sin.format"),
        ("000000000", "people.sin.format"),
    ],
)
def test_refused_numbers(value: str, code: str) -> None:
    with pytest.raises(ValidationError) as caught:
        check_number(value)
    assert caught.value.code == code
    assert "4542" not in str(caught.value.message)  # the number is never repeated


def test_generated_test_sins_pass() -> None:
    for seed in range(50):
        assert check_number(make_sin(seed)) == make_sin(seed)


def test_invalid_sin_rejected_with_message(org: Organisation) -> None:
    assert refused(org, sin="046 454 287") == {"sin": ["people.sin.check_digit"]}


def test_temporary_sin_needs_expiry(org: Organisation) -> None:
    assert is_temporary(SIN_TEMP)
    assert refused(org, sin=SIN_TEMP) == {"sin_expiry": ["people.sin.expiry_required"]}
    ok = worker(org, sin=SIN_TEMP, sin_expiry=dt.date(2027, 6, 30))
    assert pii.sin_masked(ok) == "*** *** 675"


def test_expiry_only_for_temporary(org: Organisation) -> None:
    assert refused(org, sin=SIN_A, sin_expiry=dt.date(2027, 1, 1)) == {
        "sin_expiry": ["people.sin.expiry_not_temporary"]
    }
    assert refused(org, sin_expiry=dt.date(2027, 1, 1)) == {
        "sin_expiry": ["people.sin.expiry_not_temporary"]
    }


def test_unique_among_active_workers(org: Organisation) -> None:
    maya = worker(org, sin=SIN_A)
    with pytest.raises(ValidationError) as caught:
        worker(org, legal_first_name="Julien", legal_last_name="Tremblay", sin="046-454-286")
    [error] = caught.value.error_dict["sin"]
    assert error.code == "people.sin.duplicate"
    assert "Maya Chen (E-0001)" in error.messages[0] and "286" not in error.messages[0]
    # Same last three digits, different SIN: fine.
    worker(org, legal_first_name="Other", sin="130004286")
    # Editing the same worker keeps its own SIN.
    with org_context(org):
        same = Worker.objects.get(pk=maya.pk)
        same.city = "Toronto"
        same.full_clean()


def test_terminated_archived_and_other_org_may_share(org: Organisation) -> None:
    gone = worker(org, sin=SIN_B, status=WorkerStatus.TERMINATED)
    assert worker(org, legal_first_name="Rehired", sin=SIN_B).pk
    archived = worker(org, legal_first_name="Old", sin=SIN_A)
    with org_context(org):
        archived.soft_delete()
    assert worker(org, legal_first_name="New", sin=SIN_A).pk
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    assert worker(other, sin=SIN_A).pk
    assert gone.pk


def test_stored_normalised(org: Organisation) -> None:
    maya = worker(org, sin="046 454-286")
    assert pii.plain_sin(maya) == SIN_A and maya.sin_last3 == "286"
