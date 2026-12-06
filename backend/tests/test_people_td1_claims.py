"""M-04-T04 — ``TD1Claim``: jurisdiction (federal / province), tax year, total claim amount, claim
code, additional tax, exempt flags, signed form (A-06).

Acceptance: a federal and a provincial row per worker and year. Also: start date defaults to
1 January and stays in the tax year; one live form per worker, jurisdiction, year and start date
(a mid-year form starts later); lines add up to the total; claim 0 with more than one employer or
as a non-resident; a provincial form only for a province of employment that year; the form's name
(TD1, TD1ON, TP-1015.3); signed copies attached (quarantined refused); the onboarding task "td1"
completes when both forms are on file; audit history; forced RLS and scoping.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.files.models import Document, DocumentStatus
from numo9.i18n.errors import CatalogueError
from numo9.people import checklists, lifecycle, td1
from numo9.people.provinces import change_province
from numo9.people.td1_models import TD1Claim
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import rls_flags
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def dana() -> User:
    return User.objects.create_user(email="dana@mapleandpine.ca", password="x" * 12, name="Dana")


def codes(error: ValidationError) -> dict[str, list[str]]:
    return {f: [str(e.code) for e in errs] for f, errs in error.error_dict.items()}


def signed(org: Organisation, status: str = DocumentStatus.CLEAN) -> Document:
    row: Document = Document.objects.create(
        organisation=org,
        file_key="org/td1-2026-signed.pdf",
        name="TD1-2026-signed.pdf",
        mime="application/pdf",
        size=52_000,
        status=status,
    )
    return row


def test_federal_and_provincial_row_per_worker_and_year(org: Organisation, dana: User) -> None:
    maya = worker(org)
    with org_context(org):
        fed = td1.capture(
            maya,
            "FED",
            2026,
            "16452.00",
            user=dana,
            lines={"basic_personal": "16452"},
            additional_tax=Decimal("25.00"),
            signed_on=D(2026, 1, 6),
        )
        ont = td1.capture(maya, "ON", 2026, "12989.00", user=dana, source="self_service")
        assert [
            (c.jurisdiction, c.form_name, c.total_claim_amount) for c in td1.claims_of(maya, 2026)
        ] == [
            ("FED", "TD1", Decimal("16452.00")),
            ("ON", "TD1ON", Decimal("12989.00")),
        ]
        assert fed.effective_from == D(2026, 1, 1) and ont.effective_from == D(2026, 1, 1)
        assert fed.lines == {"basic_personal": "16452.00"}
        assert fed.additional_tax == Decimal("25.00") and fed.created_by == dana
        assert fed.claim_code == ""  # worked out from the edition by M-04-T05
        # Capturing the same form again updates it, a mid-year form starts later.
        again = td1.capture(maya, "FED", 2026, "16452.00", user=dana, additional_tax=Decimal(0))
        assert again.pk == fed.pk and again.additional_tax == Decimal(0)
        later = td1.capture(
            maya, "FED", 2026, "0", user=dana, effective_from=D(2026, 7, 1), multiple_employers=True
        )
        assert later.pk != fed.pk and later.zero_claim
        assert TD1Claim.objects.filter(worker=maya, tax_year=2026).count() == 3
        assert td1.claims_of(maya, 2027) == []
        with pytest.raises(IntegrityError), transaction.atomic():
            TD1Claim.objects.bulk_create(
                [
                    TD1Claim(
                        organisation=org,
                        worker=maya,
                        jurisdiction="FED",
                        tax_year=2026,
                        effective_from=D(2026, 1, 1),
                        total_claim_amount=Decimal(1),
                    )
                ]
            )


def test_validation_codes(org: Organisation, dana: User) -> None:
    maya = worker(org)
    with org_context(org):
        cases: list[tuple[dict[str, Any], dict[str, list[str]]]] = [
            ({"jurisdiction": "XX"}, {"jurisdiction": ["people.td1.jurisdiction"]}),
            ({"effective_from": D(2025, 12, 1)}, {"effective_from": ["people.td1.effective_from"]}),
            ({"total_claim_amount": Decimal(-1)}, {"total_claim_amount": ["people.td1.total"]}),
            (
                {"total_claim_amount": Decimal("1.005")},
                {"total_claim_amount": ["people.td1.cents"]},
            ),
            ({"additional_tax": Decimal(-5)}, {"additional_tax": ["people.td1.additional_tax"]}),
            ({"multiple_employers": True}, {"total_claim_amount": ["people.td1.zero_claim"]}),
            ({"non_resident": True}, {"total_claim_amount": ["people.td1.zero_claim"]}),
            (
                {"lines": {"basic_personal": "16452", "age": "100"}},
                {"total_claim_amount": ["people.td1.total_mismatch"]},
            ),
            ({"lines": {"age": "-3"}}, {"lines": ["people.td1.line_amount"]}),
            ({"jurisdiction": "BC"}, {"jurisdiction": ["people.td1.province"]}),
        ]
        for change, expected in cases:
            values = {
                "organisation": org,
                "worker": maya,
                "jurisdiction": "FED",
                "tax_year": 2026,
                "total_claim_amount": Decimal("16452.00"),
                **change,
            }
            with pytest.raises(ValidationError) as refused:
                TD1Claim(**values).save()
            assert codes(refused.value) == expected, change
        # Claim 0 with more than one employer is fine (code 0); a non-resident too.
        zero = td1.capture(maya, "FED", 2026, 0, user=dana, multiple_employers=True)
        assert zero.total_claim_amount == 0


def test_provincial_form_follows_the_province_history(org: Organisation, dana: User) -> None:
    luc = worker(org, legal_first_name="Luc", email="luc@mapleandpine.ca", hire_date=D(2026, 1, 5))
    with org_context(org):
        change_province(luc, "QC", D(2026, 6, 1), today=D(2026, 6, 1))
        on = td1.capture(luc, "ON", 2026, "12989", user=dana)
        qc = td1.capture(luc, "QC", 2026, "18571", user=dana, effective_from=D(2026, 6, 1))
        assert (on.form_name, qc.form_name) == ("TD1ON", "TP-1015.3")
        with pytest.raises(ValidationError) as refused:
            td1.capture(luc, "AB", 2026, "22323", user=dana)
        assert codes(refused.value) == {"jurisdiction": ["people.td1.province"]}


def test_signed_form_attached(org: Organisation, dana: User) -> None:
    maya = worker(org)
    with org_context(org):
        fed = td1.capture(maya, "FED", 2026, "16452", user=dana)
        td1.attach_signed_form(fed, signed(org), dana)
        assert [d.name for d in td1.signed_forms(fed)] == ["TD1-2026-signed.pdf"]
        with pytest.raises(CatalogueError):  # A-06 refuses a quarantined file
            td1.attach_signed_form(fed, signed(org, DocumentStatus.INFECTED), dana)


def test_onboarding_task_completes_with_both_forms(org: Organisation, dana: User) -> None:
    maya = worker(org)
    with org_context(org):
        lifecycle.activate(maya)
        onboarding = checklists.instantiate(maya, "onboarding", maya.hire_date)
        assert onboarding is not None
        td1.capture(maya, "FED", 2026, "16452", user=dana)
        assert checklists.item_by_code(onboarding, "td1").status == "open"
        assert not td1.complete_for_year(maya, 2026)
        td1.capture(maya, "ON", 2026, "12989", user=dana)
        task = checklists.item_by_code(onboarding, "td1")
        assert task.status == "done" and task.completed_by == dana
        assert td1.complete_for_year(maya, 2026)
        actions = set(
            AuditEvent.objects.filter(object_type="people.TD1Claim").values_list(
                "action", flat=True
            )
        )
        assert "people.td1claim.created" in actions


def test_rls_and_scoping(org: Organisation, dana: User) -> None:
    maya = worker(org)
    with org_context(org):
        td1.capture(maya, "FED", 2026, "16452", user=dana)
    assert rls_flags("people_td1claim") == (True, True)
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        assert not TD1Claim.objects.exists()
