"""T-01-T06 — ExternalRef: a source ID is one record per organisation (a duplicate insert
raises IntegrityError), found again on re-import, never linked to a second record; another
organisation's IDs are separate."""

from __future__ import annotations

import datetime as dt

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction

from numo9.contacts.models import Contact
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.tenancy.sweep import SWEEP_FACTORIES
from numo9.xero_import import refs
from numo9.xero_import.models import ExternalRef, ImportBatch
from tests.contact_helpers import contact

pytestmark = pytest.mark.django_db
GUID = "C1A7E0F2-0001-4B9A-9D1E-1A2B3C4D5E01"


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Northbay Trail Outfitters")


def _contact(org: Organisation, name: str) -> Contact:
    with org_context(org):
        return contact(org, name)


def test_duplicate_insert_raises_integrity_error(org: Organisation) -> None:
    contact = _contact(org, "Lakeshore Paddle Club")
    ct = ContentType.objects.get_for_model(Contact)
    with org_context(org):
        ExternalRef.objects.create(
            organisation=org,
            external_type="contact",
            external_id="abc",
            target_ct=ct,
            target_id=str(contact.public_id),
        )
        with pytest.raises(IntegrityError), transaction.atomic():
            ExternalRef.objects.create(
                organisation=org,
                external_type="contact",
                external_id="abc",
                target_ct=ct,
                target_id=str(contact.public_id),
            )


def test_link_find_and_target(org: Organisation) -> None:
    contact = _contact(org, "Lakeshore Paddle Club")
    with org_context(org):
        batch = ImportBatch.objects.create(organisation=org, conversion_date=dt.date(2026, 7, 1))
        ref = refs.link(contact, "contact", GUID, batch=batch)
        assert ref.external_id == GUID.lower() and ref.batch == batch
        assert refs.link(contact, "contact", f" {GUID.lower()} ") == ref  # same link: no-op
        assert refs.find("contact", GUID) == ref
        assert refs.target_of(Contact, "contact", GUID) == contact
        assert refs.target_of(Contact, "contact", "unknown") is None
        assert refs.refs_of(contact) == [ref]
        other = _contact(org, "Lakeshore Paddle Club (renamed)")
        with pytest.raises(ValidationError) as caught:
            refs.link(other, "contact", GUID)
        assert caught.value.code == "xero_import.ref.conflict"


def test_organisations_are_separate(org: Organisation) -> None:
    other_org = Organisation.objects.create(name="Other Co.")
    mine, theirs = _contact(org, "A"), _contact(other_org, "B")
    with org_context(org):
        refs.link(mine, "contact", GUID)
    with org_context(other_org):
        assert refs.find("contact", GUID) is None
        refs.link(theirs, "contact", GUID)
        assert refs.target_of(Contact, "contact", GUID) == theirs


def test_rls_and_sweep(org: Organisation) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = %s",
            ["xero_import_externalref"],
        )
        assert cursor.fetchone() == (True, True)
    assert isinstance(SWEEP_FACTORIES["xero_import.ExternalRef"](org), ExternalRef)
