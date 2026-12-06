"""M-04-T07 — direct-deposit capture flow: bank fields encrypted (existing EncryptedField),
void-cheque upload (A-06), verification status; audit without values.

Acceptance: bank details set by the employee; HR sees them masked. Also: the database holds
ciphertext only; the worker's details change only on verification, by someone other than the
submitter and with a document attached; the pay method becomes direct deposit and the onboarding
task is completed; a new submission supersedes a pending one; rejection needs a reason; status
none / pending / verified / unverified; format checks; quarantined files refused; anonymous
refused; no bank number in any audit event; forced RLS.
"""

from __future__ import annotations

import json

import pytest
from django.core.exceptions import ValidationError
from django.db import connection

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.files.models import Document, DocumentStatus
from numo9.i18n.errors import CatalogueError
from numo9.people import checklists, direct_deposit, lifecycle, pii
from numo9.people.models import DirectDepositSubmission, Worker
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.item_helpers import rls_flags
from tests.people_helpers import link_matching, worker

pytestmark = pytest.mark.django_db
BANK = ("003", "12345", "0004521")


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def user(email: str, name: str) -> User:
    return User.objects.create_user(email=email, password="x" * 12, name=name)


@pytest.fixture
def maya_user(org: Organisation) -> User:
    row = user("maya.chen@mapleandpine.ca", "Maya Chen")
    OrganisationMember.objects.create(organisation=org, user=row, role="employee")
    return row


@pytest.fixture
def dana() -> User:
    return user("dana@mapleandpine.ca", "Dana Owen")


def cheque(org: Organisation, status: str = DocumentStatus.CLEAN) -> Document:
    row: Document = Document.objects.create(
        organisation=org,
        file_key="org/void-cheque.pdf",
        name="void-cheque.pdf",
        mime="application/pdf",
        size=48_000,
        status=status,
    )
    return row


def codes(error: ValidationError) -> dict[str, list[str]]:
    return {f: [str(e.code) for e in errs] for f, errs in error.error_dict.items()}


def raw(row: DirectDepositSubmission) -> tuple[str, str, str]:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT bank_institution, bank_transit, bank_account "
            "FROM people_directdepositsubmission WHERE id = %s",
            [row.pk],
        )
        values = cursor.fetchone()
    return (str(values[0]), str(values[1]), str(values[2]))


def audit_text(org: Organisation) -> str:
    with org_context(org):
        events = AuditEvent.objects.all()
        return json.dumps([[e.action, e.changes, e.meta] for e in events], default=str)


def test_employee_sets_bank_details_and_hr_sees_them_masked(
    org: Organisation, maya_user: User, dana: User
) -> None:
    maya = worker(org)
    link_matching(org, [maya], [maya_user])  # self-service: her own linked user (M-06)
    with org_context(org):
        lifecycle.activate(maya)
        onboarding = checklists.instantiate(maya, "onboarding", maya.hire_date)
        assert onboarding is not None
        row = direct_deposit.submit(maya, *BANK, maya_user, "self_service", document=cheque(org))
        assert all(value.startswith("n9e1:") for value in raw(row))
        assert "0004521" not in "".join(raw(row))
        assert row.status == "pending" and row.account_last4 == "4521"
        assert direct_deposit.masked(row) == "•••• 4521"  # what HR sees
        maya.refresh_from_db()
        assert not pii.has_bank(maya) and maya.pay_method == "cheque"  # not before verification
        assert direct_deposit.status(maya) == "pending"
        assert [d.name for d in direct_deposit.documents(row)] == ["void-cheque.pdf"]

        direct_deposit.verify(row, dana)
        row.refresh_from_db()
        assert (row.status, row.reviewed_by) == ("verified", dana)
        maya = Worker.objects.get(pk=maya.pk)
        assert pii.plain_bank(maya) == pii.Bank(*BANK)
        assert pii.bank_masked(maya) == "•••• 4521" and maya.pay_method == "direct_deposit"
        assert direct_deposit.status(maya) == "verified"
        task = checklists.item_by_code(onboarding, "direct_deposit")
        assert task.status == "done" and task.completed_by == dana
    text = audit_text(org)
    for number in BANK:
        assert number not in text
    assert "people.direct_deposit.submitted" in text and "people.direct_deposit.verified" in text
    assert '"masked": true' in text


def test_verification_rules(org: Organisation, maya_user: User, dana: User) -> None:
    maya = worker(org)
    with org_context(org):
        row = direct_deposit.submit(maya, *BANK, dana, "hr")
        with pytest.raises(ValidationError) as own:
            direct_deposit.verify(row, dana)
        assert codes(own.value) == {"reviewed_by": ["people.direct_deposit.self_verify"]}
        with pytest.raises(ValidationError) as paper:
            direct_deposit.verify(row, maya_user)
        assert codes(paper.value) == {"document": ["people.direct_deposit.no_document"]}
        with pytest.raises(CatalogueError):  # A-06 refuses a quarantined file
            direct_deposit.attach_document(row, cheque(org, DocumentStatus.INFECTED), dana)
        direct_deposit.attach_document(row, cheque(org), dana)
        direct_deposit.verify(row, maya_user)
        with pytest.raises(ValidationError) as twice:
            direct_deposit.verify(row, maya_user)
        assert codes(twice.value) == {"status": ["people.direct_deposit.not_pending"]}
        with pytest.raises(ValidationError) as anonymous:
            direct_deposit.submit(maya, *BANK, None)
        assert codes(anonymous.value) == {"submitted_by": ["people.direct_deposit.user_required"]}


def test_supersede_reject_and_formats(org: Organisation, maya_user: User, dana: User) -> None:
    maya = worker(org)
    link_matching(org, [maya], [maya_user])  # self-service: her own linked user (M-06)
    with org_context(org):
        first = direct_deposit.submit(maya, *BANK, maya_user)
        second = direct_deposit.submit(maya, "004", "54321", "123456789", maya_user)
        first.refresh_from_db()
        assert first.status == "superseded" and direct_deposit.pending_of(maya) == second
        with pytest.raises(ValidationError) as no_reason:
            direct_deposit.reject(second, dana, "  ")
        assert codes(no_reason.value) == {
            "rejection_reason": ["people.direct_deposit.reason_required"]
        }
        direct_deposit.reject(second, dana, "The cheque shows another account holder.")
        second.refresh_from_db()
        assert second.status == "rejected" and direct_deposit.status(maya) == "none"
        with pytest.raises(ValidationError) as bad:
            direct_deposit.submit(maya, "3", "1234a", "", maya_user)
        assert codes(bad.value) == {
            "bank_institution": ["people.bank.format"],
            "bank_transit": ["people.bank.format"],
            "bank_account": ["people.bank.incomplete"],
        }


def test_unverified_when_entered_directly_and_rls(org: Organisation) -> None:
    maya = worker(org)
    with org_context(org):
        pii.set_bank(maya, *BANK)  # the M-01 profile path
        maya.full_clean()
        maya.save()
        assert direct_deposit.status(maya) == "unverified"
    assert rls_flags("people_directdepositsubmission") == (True, True)
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        assert not DirectDepositSubmission.objects.exists()
