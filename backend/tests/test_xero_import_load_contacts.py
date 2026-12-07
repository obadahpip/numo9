"""T-01-T32 — loader: contacts through the B-03 service; idempotent re-run; renamed contact
updated in place (matched on ContactID); accepted duplicate merge → one contact, two refs;
blank cells never clear; extra people added; archived stays archived."""

from __future__ import annotations

from typing import Any

import pytest

from numo9.contacts.models import Contact, ContactPerson
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.xero_import.decisions import decide
from numo9.xero_import.loaders import contacts
from numo9.xero_import.models import Decision, ExternalRef, ImportRow, MappingDecision
from numo9.xero_import.review import build_decisions
from tests.xero_import_helpers import fixture_batch

pytestmark = pytest.mark.django_db
LAKESHORE = "c1a7e0f2-0001-4b9a-9d1e-1a2b3c4d5e01"


@pytest.fixture
def batch() -> Any:
    org = Organisation.objects.create(name="Northbay Trail Outfitters")
    made = fixture_batch(org, {"contacts": None, "sales_invoices": None, "bills": None})
    with org_context(org):
        build_decisions(made)
        for decision in MappingDecision.objects.filter(batch=made, kind="contact"):
            if not decision.source_key.startswith("duplicate:"):
                decide(decision, Decision.ACCEPTED)
    return made


def test_contacts_load_once_and_rerun_changes_nothing(batch: Any) -> None:
    with org_context(batch.organisation):
        report = contacts.run(batch, {})
        assert report.counts["reject"] == 0, report.rejects
        rows = ImportRow.objects.filter(batch=batch, file__export_type="contacts", status="ok")
        assert report.counts["create"] == Contact.objects.count() > 0
        assert ExternalRef.objects.filter(external_type="contact").count() == rows.count()
        lake = Contact.objects.get(display_name="Lakeshore Paddle Club")
        assert "customer" in lake.roles
        people = ContactPerson.objects.filter(contact=lake)
        assert {p.email for p in people} >= {
            "accounts@lakeshorepaddle.example",
            "dev@lakeshorepaddle.example",
        }
        again = contacts.run(batch, {})
        assert (again.counts["create"], again.counts["update"]) == (0, 0)


def test_renamed_contact_updates_in_place_and_blank_never_clears(batch: Any) -> None:
    with org_context(batch.organisation):
        contacts.run(batch, {})
        lake = Contact.objects.get(display_name="Lakeshore Paddle Club")
        # Renamed in Xero; the second export has no account number (blank cell).
        row = ImportRow.objects.filter(batch=batch, file__export_type="contacts").get(
            parsed__contact_id=LAKESHORE
        )
        row.parsed = {**row.parsed, "name": "Lakeshore Paddle & Sail Club"}
        row.parsed.pop("account_number", None)
        row.save(update_fields=["parsed"])
        build_decisions(batch)
        decide(
            MappingDecision.objects.get(batch=batch, kind="contact", source_key=LAKESHORE),
            Decision.ACCEPTED,
        )
        report = contacts.run(batch, {})
        assert report.counts["update"] == 1 and report.counts["create"] == 0
        lake.refresh_from_db()
        assert lake.display_name == "Lakeshore Paddle & Sail Club"
        assert lake.number == "CUS-001"  # the blank cell did not clear it


def test_accepted_duplicate_merge_makes_one_contact(batch: Any) -> None:
    with org_context(batch.organisation):
        pair = MappingDecision.objects.get(
            batch=batch, kind="contact", source_key__startswith="duplicate:"
        )
        decide(pair, Decision.ACCEPTED)
        contacts.run(batch, {})
        assert Contact.objects.filter(display_name="Cedar Coast Rentals").count() == 1
        survivor, merged = pair.final["survivor"], pair.final["merged"]
        a = ExternalRef.objects.get(external_type="contact", external_id=survivor)
        b = ExternalRef.objects.get(external_type="contact", external_id=merged)
        assert a.target_id == b.target_id


def test_archived_contact_and_dry_run(batch: Any) -> None:
    from numo9.xero_import.dryrun import run_dry_run

    with org_context(batch.organisation):
        report = run_dry_run(batch)
        by = {r["name"]: r for r in report["by_type"]}
        assert by["contacts"]["counts"]["create"] > 0 and not by["contacts"]["planned"]
        assert Contact.objects.count() == 0  # the dry run kept nothing
        contacts.run(batch, {})
        archived = [
            r.parsed["name"]
            for r in ImportRow.objects.filter(batch=batch, file__export_type="contacts")
            if r.parsed.get("status") == "archived"
        ]
        assert archived
        for name in archived:
            assert Contact.objects.get(display_name=name).status == "archived"
