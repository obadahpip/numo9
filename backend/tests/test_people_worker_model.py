"""M-01-T02 — ``Worker`` model (OrgOwnedModel): identity, contact, address, employment.

Acceptance: the migration applies and the model inherits ``OrgOwnedModel`` (A-01-T08 lint). Also:
defaults (Draft, cheque, en-CA, employee), employee numbers (E-0001 …, unique per organisation
among live workers, case ignored, a deleted worker's number reusable), required names and province
of employment, termination not before hire (model and database), postal code normalised and
matched to the province, phone as E.164, display / legal names, Québec flag, linked contact,
tenant scoping with forced RLS, audit events.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from numo9.audit.models import AuditEvent
from numo9.contacts.models import Contact
from numo9.people.models import PayMethod, Worker, WorkerStatus, WorkerType
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrgOwnedModel
from tests.item_helpers import ordinary_role, raw_count, rls_flags
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def codes(error: ValidationError) -> dict[str, list[str]]:
    return {f: [e.code or "" for e in errs] for f, errs in error.error_dict.items()}


def test_inherits_org_owned_model_and_defaults(org: Organisation) -> None:
    assert issubclass(Worker, OrgOwnedModel)
    maya = worker(org)
    assert maya.status == WorkerStatus.DRAFT
    assert maya.pay_method == PayMethod.CHEQUE
    assert maya.type == WorkerType.EMPLOYEE
    assert maya.language == "en-ca"
    assert maya.employee_number == "E-0001"
    assert maya.public_id and maya.created_at


def test_employee_numbers(org: Organisation) -> None:
    assert worker(org).employee_number == "E-0001"
    assert worker(org, legal_first_name="Julien").employee_number == "E-0002"
    worker(org, legal_first_name="Ewan", employee_number="E-0040")
    assert worker(org, legal_first_name="Priya").employee_number == "E-0041"
    with pytest.raises(ValidationError) as caught:
        worker(org, legal_first_name="Dup", employee_number="e-0040")
    assert codes(caught.value) == {"employee_number": ["people.worker.number_taken"]}
    # Another organisation may use the same number.
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    assert worker(other, employee_number="E-0040").employee_number == "E-0040"
    # A deleted worker's number is free again (database constraint is on live rows).
    with org_context(org):
        Worker.objects.get(employee_number="E-0040").soft_delete()
    assert worker(org, legal_first_name="Again", employee_number="E-0040").pk


def test_database_refuses_duplicate_live_numbers(org: Organisation) -> None:
    worker(org, employee_number="A-7")
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        Worker.objects.create(
            organisation=org,
            legal_first_name="X",
            legal_last_name="Y",
            province_of_employment="ON",
            hire_date=dt.date(2026, 1, 1),
            employee_number="a-7",
        )


def test_required_fields_and_dates(org: Organisation) -> None:
    with pytest.raises(ValidationError) as caught:
        worker(
            org,
            legal_first_name=" ",
            province_of_employment="",
            termination_date=dt.date(2025, 12, 31),
        )
    found = codes(caught.value)
    assert found["legal_first_name"] == ["people.worker.required"]
    assert "people.worker.province_required" in found["province_of_employment"]
    assert found["termination_date"] == ["people.worker.termination_before_hire"]
    # Same day is fine.
    assert worker(org, termination_date=dt.date(2026, 1, 5)).termination_date


def test_database_refuses_termination_before_hire(org: Organisation) -> None:
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        Worker.objects.create(
            organisation=org,
            legal_first_name="X",
            legal_last_name="Y",
            province_of_employment="ON",
            hire_date=dt.date(2026, 3, 1),
            termination_date=dt.date(2026, 2, 1),
        )


def test_address_and_phone_normalised(org: Organisation) -> None:
    maya = worker(
        org,
        address_line1="200 King St W",
        city="Toronto",
        province="ON",
        postal_code="m5h3t4",
        phone="416 555 0142",
    )
    assert maya.postal_code == "M5H 3T4"
    assert maya.phone == "+14165550142"
    with pytest.raises(ValidationError) as caught:
        worker(org, province="BC", postal_code="M5H 3T4", phone="12")
    found = codes(caught.value)
    assert found["postal_code"] == ["orgsettings.postal_code.province_mismatch"]
    assert found["phone"] == ["orgsettings.phone.invalid"]


def test_names_quebec_and_contact(org: Organisation) -> None:
    with org_context(org):
        contact = Contact.objects.create(
            organisation=org, display_name="Grace Okafor", roles=["employee"]
        )
    gigi = worker(
        org,
        legal_first_name="Grace",
        legal_last_name="Okafor",
        preferred_name="Gigi",
        contact=contact,
        type=WorkerType.CONTRACTOR,
    )
    assert gigi.display_name == "Gigi Okafor" and str(gigi) == "Gigi Okafor"
    assert gigi.legal_name == "Grace Okafor"
    assert not gigi.is_quebec
    assert worker(org, legal_first_name="Julien", province_of_employment="QC").is_quebec
    with org_context(org):
        assert list(contact.workers.all()) == [gigi]


def test_tenant_scoping_and_row_level_security(org: Organisation) -> None:
    assert rls_flags("people_worker") == (True, True)
    worker(Organisation.objects.create(name="Northern Lights Ltd."), legal_first_name="Theirs")
    worker(org, legal_first_name="Ours")
    with org_context(org):
        assert list(Worker.objects.values_list("legal_first_name", flat=True)) == ["Ours"]
    with org_context(org), ordinary_role():
        assert raw_count("people_worker") == 1


def test_changes_are_audited(org: Organisation) -> None:
    maya = worker(org)
    with org_context(org):
        maya.legal_last_name = "Chen-Li"
        maya.save()
        actions = list(
            AuditEvent.objects.filter(
                object_type="people.Worker", object_id=str(maya.public_id)
            ).values_list("action", flat=True)
        )
    assert "people.worker.created" in actions and "people.worker.updated" in actions
