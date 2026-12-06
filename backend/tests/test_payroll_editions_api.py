"""N-12-T13 — CRA payroll tables API: platform ``/api/v1/platform/payroll-editions…`` (upload,
validate, diff, activate) and the organisation's read-only ``/api/v1/o/<org>/payroll/editions``.

Acceptance (RBAC): organisation users can't upload (403); the platform owner can. Also: the
row-level validation report (parse errors → nothing stored; semantic problems → a draft with its
report), duplicate upload refused, validate / reopen / delete draft, the diff lists changed values
only, activation with an effective date supersedes the previous edition, the uploader can't
activate it (two-person rule), the activation announces ``edition_activated`` (seam for N-12-T10),
platform support may look but not change, the template download, the organisation sees the
edition per jurisdiction for a date (July after 1 July) and never drafts, 402 without Payroll,
the tenant sweep and the OpenAPI document.
"""

from __future__ import annotations

import copy
import io
from typing import Any

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.payroll.activation import edition_activated
from numo9.payroll.models import PayrollEdition
from numo9.rbac.models import Role, RoleAssignment, RoleScope
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.auth_helpers import enrol_two_factor
from tests.entitlement_helpers import package, subscribe
from tests.payroll_helpers import payload_bytes, payload_xlsx, sample_payload

pytestmark = pytest.mark.django_db

BASE = "/api/v1/platform/payroll-editions"


@pytest.fixture(autouse=True)
def _fresh() -> None:
    cache.clear()


def staff(email: str, role: str = "platform_owner") -> tuple[User, Client]:
    person = User.objects.create_user(email, name=email.split("@")[0].title())
    RoleAssignment.objects.create(
        user=person, role=Role.objects.get(scope=RoleScope.PLATFORM, key=role)
    )
    enrol_two_factor(person)
    browser = Client()
    browser.force_login(person)
    return person, browser


def upload(client: Client, data: bytes, name: str = "edition.json") -> Any:
    return client.post(BASE, {"file": SimpleUploadedFile(name, data)})


def july_payload() -> dict[str, Any]:
    payload = sample_payload(effective_from="2026-07-01")
    for row in payload["misc"]:
        if row["code"] == "cea":
            row["value"] = "1600"
    return payload


@pytest.fixture
def owners() -> dict[str, Any]:
    alex, uploader = staff("alex@numo9.ca")
    blair, activator = staff("blair@numo9.ca")
    return {"alex": alex, "uploader": uploader, "blair": blair, "activator": activator}


def test_org_users_cannot_upload_and_the_platform_owner_can(owners: dict[str, Any]) -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    dana = User.objects.create_user("dana@maple.ca", name="Dana Lee")
    OrganisationMember.objects.create(organisation=org, user=dana, role="owner")
    member = Client()
    member.force_login(dana)
    data = payload_bytes(sample_payload())
    refused = upload(member, data)
    assert refused.status_code == 403
    assert refused.json()["code"] == "permission.denied"
    assert member.get(BASE).status_code == 403
    assert PayrollEdition.objects.count() == 0

    response = upload(owners["uploader"], data)
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["status"] == "validated" and body["problems"] == 0
    assert body["name"] == "Test edition 2026-01-01"
    assert body["uploaded_by"]["email"] == "alex@numo9.ca"
    assert body["uploaded_by_you"] is True and body["can_activate"] is False
    assert body["figures"]["federalbracket"] == 5
    assert Client().post(BASE).status_code in (401, 403)


def test_support_may_look_but_not_change(owners: dict[str, Any]) -> None:
    _, support = staff("help@numo9.ca", "platform_support")
    upload(owners["uploader"], payload_bytes(sample_payload()))
    edition = PayrollEdition.objects.get()
    assert support.get(BASE).status_code == 200
    assert support.get(f"{BASE}/{edition.public_id}").status_code == 200
    assert support.get(f"{BASE}/{edition.public_id}/diff").status_code == 200
    assert upload(support, payload_bytes(july_payload())).status_code == 403
    assert support.post(f"{BASE}/{edition.public_id}/activate").status_code == 403
    assert support.delete(f"{BASE}/{edition.public_id}").status_code == 403


def test_parse_errors_give_the_row_level_report_and_store_nothing(
    owners: dict[str, Any],
) -> None:
    payload = sample_payload()
    payload["federal"][1]["rate"] = "20.5%"
    response = upload(owners["uploader"], payload_xlsx(payload), "edition.xlsx")
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "payroll.edition.parse"
    assert body["file"]
    rows = [(e["sheet"], e["row"], e["field"]) for e in body["errors"]]
    assert ("federal", 3, "rate") in rows
    assert all(e["message"] and e["code"].startswith("payroll.") for e in body["errors"])
    assert PayrollEdition.objects.count() == 0


def test_semantic_problems_keep_a_draft_with_its_report(owners: dict[str, Any]) -> None:
    payload = sample_payload()
    for row in payload["statutory"]:
        if row["plan"] == "CPP" and row["code"] == "max_contribution":
            row["value"] = "4230.47"
    response = upload(owners["uploader"], payload_bytes(payload))
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "draft" and body["problems"] == 1
    problem = body["validation_report"][0]
    assert (problem["sheet"], problem["field"], problem["code"]) == (
        "statutory",
        "value",
        "payroll.validate.maximum",
    )
    assert "4,230.45" in problem["message"]
    # Validating again changes nothing while the figures are wrong; activation is refused.
    url = f"{BASE}/{body['id']}"
    assert owners["activator"].post(f"{url}/validate").json()["status"] == "draft"
    refused = owners["activator"].post(f"{url}/activate", {}, "application/json")
    assert refused.status_code == 400 and refused.json()["code"] == "payroll.edition.transition"
    # A draft can be deleted (its figures with it).
    assert owners["uploader"].delete(url).status_code == 204
    assert PayrollEdition.objects.count() == 0


def test_duplicate_upload_is_refused(owners: dict[str, Any]) -> None:
    data = payload_bytes(sample_payload())
    upload(owners["uploader"], data)
    again = upload(owners["activator"], data, "renamed.json")
    assert again.status_code == 400
    assert again.json()["code"] == "payroll.edition.duplicate"
    assert "already uploaded" in again.json()["file"][0]
    assert PayrollEdition.objects.count() == 1


def test_missing_file(owners: dict[str, Any]) -> None:
    response = owners["uploader"].post(BASE, {})
    assert response.status_code == 400 and response.json()["code"] == "payroll.edition.file"


def test_reopen_and_delete_rules(owners: dict[str, Any]) -> None:
    body = upload(owners["uploader"], payload_bytes(sample_payload())).json()
    url = f"{BASE}/{body['id']}"
    refused = owners["uploader"].delete(url)
    assert refused.status_code == 400 and refused.json()["code"] == "payroll.edition.not_draft"
    reopened = owners["uploader"].post(f"{url}/reopen")
    assert reopened.status_code == 200 and reopened.json()["status"] == "draft"
    validated = owners["uploader"].post(f"{url}/validate")
    assert validated.json()["status"] == "validated"


def test_diff_lists_changed_values_only(owners: dict[str, Any]) -> None:
    january = upload(owners["uploader"], payload_bytes(sample_payload())).json()
    owners["activator"].post(f"{BASE}/{january['id']}/activate", {}, "application/json")
    july = upload(owners["uploader"], payload_bytes(july_payload())).json()
    diff = owners["activator"].get(f"{BASE}/{july['id']}/diff")
    assert diff.status_code == 200
    data = diff.json()
    assert data["previous"]["id"] == january["id"]
    assert data["changes"] == [
        {
            "section": "misc",
            "key": "cea",
            "field": "value",
            "old": "1501",
            "new": "1600",
            "change": "changed",
        }
    ]
    assert data["counts"] == {"changed": 1, "added": 0, "removed": 0}
    explicit = owners["activator"].get(f"{BASE}/{july['id']}/diff", {"against": january["id"]})
    assert explicit.json()["changes"] == data["changes"]
    bad = owners["activator"].get(f"{BASE}/{july['id']}/diff", {"against": "nope"})
    assert bad.status_code == 400 and bad.json()["code"] == "payroll.edition.against"


def test_first_edition_diff_is_all_added(owners: dict[str, Any]) -> None:
    january = upload(owners["uploader"], payload_bytes(sample_payload())).json()
    data = owners["activator"].get(f"{BASE}/{january['id']}/diff").json()
    assert data["previous"] is None
    assert data["counts"]["changed"] == 0 and data["counts"]["added"] > 0


def test_activate_supersedes_the_previous_edition(
    owners: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    received: list[dict[str, Any]] = []

    def listener(sender: Any, **kwargs: Any) -> None:
        received.append(kwargs)

    edition_activated.connect(listener, dispatch_uid="test-editions-api")
    try:
        january = upload(owners["uploader"], payload_bytes(sample_payload())).json()
        same_person = owners["uploader"].post(
            f"{BASE}/{january['id']}/activate", {}, "application/json"
        )
        assert same_person.status_code == 400
        assert same_person.json()["code"] == "payroll.edition.same_person"

        with django_capture_on_commit_callbacks(execute=True):
            first = owners["activator"].post(
                f"{BASE}/{january['id']}/activate", {}, "application/json"
            )
        assert first.status_code == 200, first.content
        assert first.json()["status"] == "active" and first.json()["superseded"] == []

        july = upload(owners["uploader"], payload_bytes(july_payload())).json()
        bad_date = owners["activator"].post(
            f"{BASE}/{july['id']}/activate", {"effective_from": "2027-01-01"}, "application/json"
        )
        assert bad_date.status_code == 400
        assert bad_date.json()["code"] == "payroll.edition.effective_year"
        not_a_date = owners["activator"].post(
            f"{BASE}/{july['id']}/activate", {"effective_from": "1 July"}, "application/json"
        )
        assert not_a_date.status_code == 400

        with django_capture_on_commit_callbacks(execute=True):
            response = owners["activator"].post(
                f"{BASE}/{july['id']}/activate",
                {"effective_from": "2026-07-01"},
                "application/json",
            )
        assert response.status_code == 200, response.content
        body = response.json()
        assert body["status"] == "active" and body["effective_from"] == "2026-07-01"
        assert body["activated_by"]["email"] == "blair@numo9.ca"
        assert [(e["id"], e["status"], e["effective_until"]) for e in body["superseded"]] == [
            (january["id"], "superseded", "2026-07-01")
        ]
    finally:
        edition_activated.disconnect(dispatch_uid="test-editions-api")
    # The seam for N-12-T10 (draft-run recompute): announced once per activation, after commit.
    assert [str(r["edition"].public_id) for r in received] == [january["id"], july["id"]]
    assert [str(e.public_id) for e in received[1]["superseded"]] == [january["id"]]
    assert AuditEvent._base_manager.filter(action="payroll.edition.activated").count() == 2
    listing = owners["activator"].get(BASE).json()["editions"]
    assert [(e["name"], e["status"]) for e in listing] == [
        ("Test edition 2026-07-01", "active"),
        ("Test edition 2026-01-01", "superseded"),
    ]


def test_template_download(owners: dict[str, Any]) -> None:
    xlsx = owners["uploader"].get(f"{BASE}/template")
    assert xlsx.status_code == 200
    assert xlsx["Content-Disposition"].endswith('.xlsx"')
    assert xlsx.content[:2] == b"PK"
    schema = owners["uploader"].get(f"{BASE}/template", {"kind": "schema"})
    assert schema.status_code == 200 and b'"$schema"' in schema.content
    assert owners["uploader"].get(f"{BASE}/template", {"kind": "pdf"}).status_code == 400


def test_unknown_edition_is_404(owners: dict[str, Any]) -> None:
    assert owners["uploader"].get(f"{BASE}/00000000-0000-0000-0000-000000000000").status_code == 404


# ---- organisation: tables in use ---------------------------------------------------------------


@pytest.fixture
def org_ctx(owners: dict[str, Any]) -> dict[str, Any]:
    from django.core.management import call_command

    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    # A draft the Platform Owner is still working on: never shown to organisations.
    draft = copy.deepcopy(july_payload())
    draft["metadata"]["edition_name"] = "Draft edition"
    upload(owners["uploader"], payload_bytes(draft))
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    owner = User.objects.create_user("dana@maple.ca", name="Dana Lee")
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    client = Client()
    client.force_login(owner)
    return {"org": org, "client": client, "url": f"/api/v1/o/{org.public_id}/payroll/editions"}


def test_org_sees_the_edition_per_jurisdiction(org_ctx: dict[str, Any]) -> None:
    response = org_ctx["client"].get(org_ctx["url"], {"date": "2026-07-17"})
    assert response.status_code == 200, response.content
    data = response.json()
    assert data["date"] == "2026-07-17"
    assert [row["jurisdiction"] for row in data["in_use"]][:3] == ["FED", "AB", "BC"]
    assert len(data["in_use"]) == 14
    assert {row["edition"]["name"] for row in data["in_use"]} == {"T4127 July 2026"}
    assert data["in_use"][0]["jurisdiction_label"] == "Federal"
    july = data["in_use"][0]["edition"]
    assert (july["effective_from"], july["effective_until"]) == ("2026-07-01", None)
    names = [(e["name"], e["in_use"]) for e in data["editions"]]
    assert names == [("T4127 July 2026", True), ("T4127 January 2026", False)]
    assert "checksum" not in data["editions"][0] and "uploaded_by" not in data["editions"][0]

    before = org_ctx["client"].get(org_ctx["url"], {"date": "2026-06-30"}).json()
    assert before["in_use"][5]["edition"]["name"] == "T4127 January 2026"
    assert before["in_use"][5]["edition"]["effective_until"] == "2026-07-01"


def test_org_without_tables_and_bad_date(org_ctx: dict[str, Any]) -> None:
    data = org_ctx["client"].get(org_ctx["url"], {"date": "2025-12-31"}).json()
    assert {row["edition"] for row in data["in_use"]} == {None}
    bad = org_ctx["client"].get(org_ctx["url"], {"date": "31/12/2025"})
    assert bad.status_code == 400 and bad.json()["code"] == "payroll.edition.date"
    assert org_ctx["client"].get(org_ctx["url"]).status_code == 200


def test_org_402_without_payroll_and_403_without_the_permission(org_ctx: dict[str, Any]) -> None:
    clerk = User.objects.create_user("sam@maple.ca", name="Sam Clerk")
    OrganisationMember.objects.create(organisation=org_ctx["org"], user=clerk, role="sales")
    client = Client()
    client.force_login(clerk)
    assert client.get(org_ctx["url"]).status_code == 403
    subscribe(org_ctx["org"], package("starter", ["accounting", "tax"], "Starter"))
    assert org_ctx["client"].get(org_ctx["url"]).status_code == 402


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.payroll_editions_sweep_urls")
    assert [r.kind for r in results].count("scoped") == 1  # the organisation's tables in use
    assert [r.kind for r in results].count("exempt") == 7  # the platform console routes
    assert [r.problems for r in results if not r.ok] == []


def test_openapi_documents_the_routes(owners: dict[str, Any]) -> None:
    paths = owners["uploader"].get("/api/schema/", {"format": "json"}).json()["paths"]
    assert paths["/api/v1/platform/payroll-editions"]["post"]["operationId"] == (
        "platform_payroll_editions_upload"
    )
    assert "/api/v1/platform/payroll-editions/{public_id}/activate" in paths
    assert "/api/v1/o/{org}/payroll/editions" in paths
