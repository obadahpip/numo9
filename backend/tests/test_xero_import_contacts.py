"""T-01-T21 — contact mapper: ContactID → ExternalRef matching (never the name), roles inferred
from documents, province / currency / BN read, unlimited people, blank cells never clear a
field, duplicate pairs proposed; re-import → 0 creates / 0 updates; a renamed contact updates in
place."""

from __future__ import annotations

from typing import Any

import pytest

from numo9.contacts.models import Address, Contact
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.xero_import import refs
from numo9.xero_import.mappers.contacts import (
    contact_values,
    counts,
    duplicate_pairs,
    map_contact,
    propose_contacts,
)
from numo9.xero_import.models import ImportRow, MappingDecision
from tests.contact_helpers import contact
from tests.xero_import_helpers import fixture_batch, parsed_fixture

pytestmark = pytest.mark.django_db
ROWS = parsed_fixture("contacts")


def test_values_people_province_bn_and_duplicates() -> None:
    values, address, people = contact_values(
        {**ROWS[0], "person2_first_name": "Ana", "person7_email": "x@lake.example"}
    )
    assert values == {
        "display_name": "Lakeshore Paddle Club",
        "number": "CUS-001",
        "currency": "CAD",
    }
    assert address["province"] == "ON" and address["country"] == "CA"
    assert [p.get("first_name") for p in people] == ["Mira", "Dev", "Ana", None]  # unlimited
    supplier, _a, _p = contact_values(ROWS[4])
    assert supplier["bn"] == "812345676" and "tax_id" not in supplier
    quebec = contact_values({"name": "x", "region": "Québec"})[1]
    assert quebec["province"] == "QC"
    pairs = duplicate_pairs(ROWS)
    assert [(p.name, p.reasons) for p in pairs] == [("Cedar Coast Rentals", ("name", "email"))]


def _import_as_loader_would(org: Organisation, proposals: list[Any]) -> None:
    """Create each contact and its ExternalRef (T-01-T32's job), for the re-import test."""
    for proposal in proposals:
        made = contact(
            org,
            proposal.values["display_name"],
            roles=proposal.roles,
            number=proposal.values.get("number", ""),
            currency=proposal.values.get("currency", "CAD"),
            bn=proposal.values.get("bn", ""),
        )
        if proposal.values.get("status") == "archived":
            made.status = "archived"
            made.save()
        if proposal.address:
            Address.objects.create(
                organisation=org, contact=made, kind="billing", **proposal.address
            )
        refs.link(made, "contact", proposal.key)


def test_reimport_changes_nothing_and_rename_updates_in_place() -> None:
    org = Organisation.objects.create(name="Northbay Trail Outfitters")
    batch = fixture_batch(org, {"contacts": None, "sales_invoices": None, "bills": None})
    with org_context(org):
        first, pairs = propose_contacts(batch)
        assert counts(first) == {"create": 8, "update": 0, "unchanged": 0}
        roles = {p.values["display_name"]: p.roles for p in first}
        assert roles["Lakeshore Paddle Club"] == ["customer"]
        assert roles["Trailhead Supply Wholesale"] == ["supplier"]
        assert (
            next(
                p for p in first if p.values["display_name"] == "Old Harbour Marina"
            ).roles_inferred
            is False
        )
        assert (
            MappingDecision.objects.filter(
                kind="contact", source_key__startswith="duplicate:"
            ).count()
            == 1
        )
        unique = [
            p
            for p in first
            if not (p.values["display_name"] == "Cedar Coast Rentals" and "number" not in p.values)
        ]
        _import_as_loader_would(org, first)
        again, _pairs = propose_contacts(batch)
        assert counts(again) == {"create": 0, "update": 0, "unchanged": 8}, [
            p.changes for p in again
        ]
        # Renamed in Xero (same ContactID): the same contact is updated, not a duplicate.
        row = ImportRow.objects.get(batch_id=batch.pk, parsed__name="Granite Ridge Lodge")
        row.parsed = {**row.parsed, "name": "Granite Ridge Lodge & Spa", "email": ""}
        row.save()
        renamed = next(p for p in propose_contacts(batch)[0] if p.key.endswith("5e02"))
        assert renamed.action == "update"
        assert renamed.changes == {
            "display_name": ["Granite Ridge Lodge", "Granite Ridge Lodge & Spa"]
        }
        assert renamed.target == str(
            Contact.objects.get(display_name="Granite Ridge Lodge").public_id
        )
        assert len(unique) == 7


def test_existing_contact_without_link_is_proposed_as_a_match() -> None:
    org = Organisation.objects.create(name="Northbay Trail Outfitters")
    with org_context(org):
        existing = contact(org, "Lakeshore Paddle Club")
        proposal = map_contact(ROWS[0], {})
        assert proposal.action == "update" and proposal.target == str(existing.public_id)
        assert "already in Numo9" in " ".join(proposal.reasons)
