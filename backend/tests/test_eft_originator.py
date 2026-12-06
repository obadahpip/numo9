"""N-06-T02 — EFTOriginator: the bank EFT service settings (create, read, update, archive).

Also: the originator ID and return account are stored encrypted (ciphertext in the database,
last four characters cached for masked views), never in clear in the audit log; values cleaned
(spaces, dashes, case) and checked with ``eft.originator.<field>`` codes; one default per purpose
(moving the default); database checks; another organisation's originators are invisible (RLS).
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction

from numo9.audit.models import AuditEvent
from numo9.eft import originators
from numo9.eft.models import EFTOriginator
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.eft_helpers import ORIGINATOR_VALUES, bank, originator

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    from numo9.ledger.template import load_template

    made = Organisation.objects.create(name="Maple & Pine Supply Co.")
    load_template(made, "ON")
    return made


def codes(error: ValidationError) -> dict[str, list[str]]:
    return {field: [e.code or "" for e in errors] for field, errors in error.error_dict.items()}


def test_create_read_update_archive(org: Organisation) -> None:
    account = bank(org)
    row = originator(org, bank_account=account.public_id)
    with org_context(org):
        found = EFTOriginator.objects.get(public_id=row.public_id)
    assert found.name == "RBC payroll" and found.purpose == "payroll"
    assert found.originator_id == "MPS0012345" and found.return_account == "5550001"
    assert found.bank_account == account and found.is_default and found.active
    assert (found.transaction_code, found.currency, found.record_separator) == (
        "200",
        "CAD",
        "crlf",
    )
    changed = originators.save_originator(
        org, {"short_name": "MAPLE & PINE", "return_account": "777 000-1234"}, originator=found
    )
    assert changed.short_name == "MAPLE & PINE" and changed.return_account == "7770001234"
    assert changed.return_account_last4 == "1234"
    originators.archive(changed)
    with org_context(org):
        assert not EFTOriginator.objects.filter(deleted_at__isnull=True).exists()
        archived = EFTOriginator._base_manager.get(pk=row.pk)
    assert archived.deleted_at is not None and not archived.active and not archived.is_default


def test_secrets_are_encrypted_and_masked(org: Organisation) -> None:
    row = originator(org)
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT originator_id, return_account, originator_last4 FROM eft_eftoriginator "
            "WHERE id = %s",
            [row.pk],
        )
        stored_id, stored_account, last4 = cursor.fetchone()
    assert stored_id.startswith("n9e1:") and "MPS0012345" not in stored_id
    assert stored_account.startswith("n9e1:") and "5550001" not in stored_account
    assert last4 == "2345"
    shown = originators.masked(row)
    assert shown["originator_id"] == "•••• 2345" and shown["return_account"] == "•••• 0001"
    assert "MPS0012345" not in str(shown) and "5550001" not in str(shown)
    with org_context(org):
        events = list(AuditEvent.objects.filter(object_type="eft.EFTOriginator"))
    assert events
    for event in events:
        assert "MPS0012345" not in str(event.changes) and "5550001" not in str(event.changes)
    created = events[0].changes
    assert created["originator_id"] == [{"masked": True}, {"masked": True}]
    assert created["originator_last4"] == [{"masked": True}, {"masked": True}]


def test_plain_values_for_the_builder(org: Organisation) -> None:
    clear = originators.plain(originator(org))
    assert clear.originator_id == "MPS0012345" and clear.return_account == "5550001"
    assert clear.transaction_code == "200" and clear.uppercase is False


def test_values_are_cleaned(org: Organisation) -> None:
    row = originator(
        org,
        originator_id=" mps 001 2345 ",
        data_centre="003 10",
        return_transit="01-234",
        short_name="  MAPLE   PINE ",
    )
    assert row.originator_id == "MPS0012345" and row.data_centre == "00310"
    assert row.return_transit == "01234" and row.short_name == "MAPLE PINE"


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("originator_id", "MPS-12345", "eft.originator.originator_id"),
        ("originator_id", "MPS00123456", "eft.originator.originator_id"),
        ("institution", "03", "eft.originator.institution"),
        ("data_centre", "0031A", "eft.originator.data_centre"),
        ("return_institution", "3", "eft.originator.return_institution"),
        ("return_transit", "1234", "eft.originator.return_transit"),
        ("return_account", "1234567890123", "eft.originator.return_account"),
        ("return_account", "", "eft.originator.return_account"),
        ("transaction_code", "20", "eft.originator.transaction_code"),
        ("short_name", "MAPLE AND PINE SUPPLY", "eft.originator.short_name"),
        ("long_name", "", "eft.originator.long_name"),
        ("name", " ", "eft.originator.name"),
    ],
)
def test_values_are_checked(org: Organisation, field: str, value: str, code: str) -> None:
    with pytest.raises(ValidationError) as caught:
        originator(org, **{field: value})
    assert code in codes(caught.value)[field]


def test_bank_account_of_another_organisation_refused(org: Organisation) -> None:
    from numo9.ledger.template import load_template

    other = Organisation.objects.create(name="Other Ltd.")
    load_template(other, "ON")
    foreign = bank(other)
    with pytest.raises(ValidationError) as caught:
        originator(org, bank_account=foreign)
    assert codes(caught.value) == {"bank_account": ["eft.originator.bank_account"]}


def test_one_default_per_purpose(org: Organisation) -> None:
    first = originator(org)
    second = originator(org, name="TD payroll", institution="004", is_default=True)
    first.refresh_from_db()
    assert second.is_default and not first.is_default
    payables = originator(org, name="RBC payables", purpose="payables", is_default=True)
    second.refresh_from_db()
    assert payables.is_default and second.is_default  # each purpose its own default
    assert originators.default_for(org) == second
    assert [o.name for o in originators.active_for(org)] == ["TD payroll", "RBC payroll"]
    originators.save_originator(org, {"active": False}, originator=second)
    second.refresh_from_db()
    assert not second.is_default and originators.default_for(org) == first


def test_name_unique_in_the_organisation(org: Organisation) -> None:
    originator(org)
    with pytest.raises(ValidationError):
        originator(org, name="rbc PAYROLL", is_default=False)


def test_database_checks(org: Organisation) -> None:
    row = originator(org)
    for field, value in (
        ("data_centre", "31"),
        ("return_transit", "abcde"),
        ("transaction_code", "2"),
        ("currency", "EUR"),
        ("record_separator", "cr"),
        ("unused_segment_fill", "x"),
        ("short_name", ""),
        ("purpose", "other"),
    ):
        with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
            EFTOriginator.objects.filter(pk=row.pk).update(**{field: value})


def test_other_organisations_do_not_see_it(org: Organisation) -> None:
    originator(org)
    other = Organisation.objects.create(name="Other Ltd.")
    with org_context(other):
        assert EFTOriginator.objects.count() == 0
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
            "WHERE relname = 'eft_eftoriginator'"
        )
        assert cursor.fetchone() == (True, True)


def test_values_template_is_complete() -> None:
    required: set[Any] = {
        "name",
        "institution",
        "originator_id",
        "data_centre",
        "short_name",
        "long_name",
        "return_institution",
        "return_transit",
        "return_account",
    }
    assert required <= set(ORIGINATOR_VALUES)
