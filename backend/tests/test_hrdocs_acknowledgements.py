"""M-04-T08 — ``Acknowledgement``: worker, document version, acknowledged_at, IP.

Acceptance: an acknowledgement is stored. Also: the request comes first (pending, requested_at)
and asking again returns the same row; who / when / IP / device recorded (from the request's
audit context by default); self-service only by the worker's own user, HR records a paper copy;
a double acknowledgement keeps the first; an acknowledged row never changes; a superseded version
can't be acknowledged; one row per worker and version (DB); generic over versioned documents;
forced RLS and scoping.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from numo9.accounts.models import User
from numo9.audit.context import audit_context
from numo9.hrdocs import acknowledgements as acks
from numo9.hrdocs.models import Acknowledgement, LetterTemplate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.item_helpers import rls_flags
from tests.people_helpers import link_matching, worker

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def member(org: Organisation, email: str, name: str) -> User:
    user = User.objects.create_user(email=email, password="x" * 12, name=name)
    OrganisationMember.objects.create(organisation=org, user=user, role="employee")
    return user


def codes(error: ValidationError) -> dict[str, list[str]]:
    return {f: [str(e.code) for e in errs] for f, errs in error.error_dict.items()}


def document(org: Organisation) -> LetterTemplate:
    """Any versioned record works; a letter template stands in for a policy version here."""
    with org_context(org):
        row = LetterTemplate(
            organisation=org, name="Code of conduct", letter_type="other", body="Be kind."
        )
        row.save()
        return row


def test_acknowledgement_stored(org: Organisation) -> None:
    maya_user = member(org, "maya.chen@mapleandpine.ca", "Maya Chen")
    maya = worker(org)
    link_matching(org, [maya], [maya_user])
    doc = document(org)
    with org_context(org):
        asked = acks.request(maya, doc)
        assert asked.status == "pending" and asked.requested_at is not None
        assert acks.request(maya, doc).pk == asked.pk
        with audit_context(ip="203.0.113.7", user_agent="Firefox 140 / Windows"):
            row = acks.acknowledge(maya, doc, maya_user)
        assert row.pk == asked.pk and row.status == "acknowledged"
        assert (row.document_type, row.document_id, row.document_version, row.document_title) == (
            "hrdocs.LetterTemplate",
            doc.public_id,
            1,
            "Code of conduct",
        )
        assert row.acknowledged_by == maya_user and row.method == "self_service"
        assert row.ip_address == "203.0.113.7" and row.user_agent == "Firefox 140 / Windows"
        assert row.acknowledged_at is not None
        stored = Acknowledgement.objects.get(pk=row.pk)
        assert stored.ip_address == "203.0.113.7"
        first = stored.acknowledged_at
        again = acks.acknowledge(maya, doc, maya_user, ip="198.51.100.1")
        assert again.acknowledged_at == first and again.ip_address == "203.0.113.7"
        assert list(acks.acknowledgements_of(doc)) == [stored]


def test_rules(org: Organisation) -> None:
    member(org, "maya.chen@mapleandpine.ca", "Maya Chen")
    dana = member(org, "dana@mapleandpine.ca", "Dana Lee")
    maya = worker(org)
    doc = document(org)
    with org_context(org):
        with pytest.raises(ValidationError) as anonymous:
            acks.acknowledge(maya, doc, None)
        assert codes(anonymous.value) == {"acknowledged_by": ["hrdocs.ack.user_required"]}
        with pytest.raises(ValidationError) as other:
            acks.acknowledge(maya, doc, dana)
        assert codes(other.value) == {"acknowledged_by": ["hrdocs.ack.not_yours"]}
        paper = acks.acknowledge(maya, doc, dana, method="recorded", ip="192.0.2.10")
        assert (paper.method, paper.acknowledged_by, paper.ip_address) == (
            "recorded",
            dana,
            "192.0.2.10",
        )
        assert paper.requested_at is None  # acknowledged without a request: still stored
        paper.ip_address = "192.0.2.99"
        with pytest.raises(ValidationError) as locked:
            paper.save()
        assert codes(locked.value) == {"acknowledged_at": ["hrdocs.ack.locked"]}
        paper.refresh_from_db()
        paper.status = "superseded"
        with pytest.raises(ValidationError):
            paper.save()

        luc = worker(org, legal_first_name="Luc", email="luc@mapleandpine.ca")
        old = acks.request(luc, doc)
        Acknowledgement.objects.filter(pk=old.pk).update(status="superseded")
        with pytest.raises(ValidationError) as superseded:
            acks.acknowledge(luc, doc, dana, method="recorded")
        assert codes(superseded.value) == {"document": ["hrdocs.ack.superseded"]}

        with pytest.raises(IntegrityError), transaction.atomic():
            Acknowledgement.objects.bulk_create(
                [
                    Acknowledgement(
                        organisation=org,
                        worker=luc,
                        document_type="hrdocs.LetterTemplate",
                        document_id=doc.public_id,
                        document_version=1,
                        document_title="x",
                    )
                ]
            )
        with pytest.raises(IntegrityError), transaction.atomic():
            Acknowledgement.objects.filter(pk=old.pk).update(status="acknowledged")


def test_rls_and_scoping(org: Organisation) -> None:
    dana = member(org, "dana@mapleandpine.ca", "Dana Lee")
    maya = worker(org, hire_date=dt.date(2026, 1, 5))
    doc = document(org)
    with org_context(org):
        acks.acknowledge(maya, doc, dana, method="recorded")
    assert rls_flags("hrdocs_acknowledgement") == (True, True)
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        assert not Acknowledgement.objects.exists()
