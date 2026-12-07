"""T-01-T12 — column mapping and practice profiles: a renamed / re-ordered chart of accounts maps
after one confirmation saved as the practice's profile; a second organisation of the same
practice reuses it; an organisation without a practice keeps a B-03 saved mapping; validation
names what is missing."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from numo9.accounts.models import User
from numo9.imports.fields import get_entity
from numo9.tenancy.models import (
    Organisation,
    OrganisationMember,
    Practice,
    PracticeAssignment,
    PracticeMember,
)
from numo9.xero_import.models import ImportMappingProfile
from tests.xero_import_helpers import fixture_bytes

pytestmark = pytest.mark.django_db
RENAMED = fixture_bytes("chart_of_accounts", "refined_chart_of_accounts_renamed.csv")
CONFIRMED = {
    "Account No.": "code",
    "Account Title": "name",
    "Category": "type",
    "Default Tax": "tax_code",
    "Balance": "balance",
    "Status": "status",
    "Description": "description",
    "Dashboard": "",
    "Expense Claims": "",
    "Enable Payments": "",
}


@pytest.fixture
def practice() -> dict[str, Any]:
    firm = Practice.objects.create(name="Lakeview CPA")
    accountant = User.objects.create_user("lee@lakeview.example", name="Lee Accountant")
    member = PracticeMember.objects.create(practice=firm, user=accountant, role="accountant")
    orgs = []
    for name in ("Northbay Trail Outfitters", "Granite Ridge Lodge"):
        org = Organisation.objects.create(name=name)
        assignment = PracticeAssignment.objects.create(practice=firm, organisation=org)
        assignment.assigned_staff.add(member)
        orgs.append(org)
    client = Client()
    client.force_login(accountant)
    return {"practice": firm, "orgs": orgs, "client": client}


def _upload(client: Client, org: Organisation, data: bytes = RENAMED) -> str:
    base = f"/api/v1/o/{org.public_id}/imports/xero/batches"
    batch = client.post(base, {"conversion_date": "2026-07-01"}, content_type="application/json")
    assert batch.status_code == 201, batch.content
    answer = client.post(
        f"{base}/{batch.json()['id']}/files", {"file": SimpleUploadedFile("coa.csv", data)}
    )
    assert answer.status_code == 201, answer.content
    file = answer.json()["files"][0]
    return f"{base}/{batch.json()['id']}/files/{file['id']}/columns"


def test_entities_registered() -> None:
    entity = get_entity("xero.chart_of_accounts")
    assert entity.required_keys == ("code", "name", "type")
    assert "*Tax Code" in entity.field("tax_code").names_en


def test_renamed_maps_after_one_confirmation_and_second_org_reuses(
    practice: dict[str, Any], s3: str, clamd: Any
) -> None:
    client, (first, second) = practice["client"], practice["orgs"]
    url = _upload(client, first)
    answer = client.get(url, {"export_type": "chart_of_accounts"})
    assert answer.status_code == 200, answer.content[:3000]
    proposed = answer.json()
    by_header = {c["header"]: c for c in proposed["columns"]}
    assert by_header["Balance"]["confidence"] == "exact"
    assert by_header["Account No."]["confidence"] in ("similar", "none")
    assert by_header["Account No."]["samples"][0] == "1000"
    assert by_header["Category"]["field"] == ""  # like no field name: chosen by the person
    assert {f["key"] for f in proposed["fields"] if f["required"]} == {"code", "name", "type"}
    missing = client.put(
        url,
        {"columns": {"Balance": "balance"}, "export_type": "chart_of_accounts"},
        content_type="application/json",
    )
    assert (
        missing.status_code == 400 and missing.json()["code"] == "imports.mapping.required_missing"
    )
    done = client.put(
        url,
        {"columns": CONFIRMED, "export_type": "chart_of_accounts", "save_as": "Xero CoA (renamed)"},
        content_type="application/json",
    )
    assert done.status_code == 200, done.content
    assert done.json()["export_type"] == "chart_of_accounts" and done.json()["columns"] == CONFIRMED
    profile = ImportMappingProfile.objects.for_practice(practice["practice"]).get()
    assert (profile.name, profile.use_count) == ("Xero CoA (renamed)", 1)
    # A second organisation of the practice: the same headers map themselves (unknown type too).
    reused = client.get(_upload(client, second)).json()
    assert (
        reused["export_type"] == "chart_of_accounts" and reused["profile"] == "Xero CoA (renamed)"
    )
    assert {c["header"]: c["field"] for c in reused["columns"]} == CONFIRMED
    assert {c["confidence"] for c in reused["columns"]} == {"profile"}


def test_organisation_without_practice_keeps_a_saved_mapping(s3: str, clamd: Any) -> None:
    from numo9.imports.models import ImportMapping
    from numo9.tenancy.context import org_context

    org = Organisation.objects.create(name="Solo Shop Inc.")
    owner = User.objects.create_user("owner@solo.example", name="Owner")
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    client = Client()
    client.force_login(owner)
    url = _upload(client, org)
    done = client.put(
        url,
        {"columns": CONFIRMED, "export_type": "chart_of_accounts", "save_as": "Mine"},
        content_type="application/json",
    )
    assert done.status_code == 200
    with org_context(org):
        assert ImportMapping.objects.get().entity == "xero.chart_of_accounts"
    again = client.get(url, {"export_type": "chart_of_accounts"}).json()
    assert {c["confidence"] for c in again["columns"]} == {"saved"} and again["profile"] == "Mine"
