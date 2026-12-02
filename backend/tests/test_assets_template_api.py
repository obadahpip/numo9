"""I-04-T08: /api/v1/o/<org>/assets/templates — validate (dry run, errors as XLSX), save a draft,
publish (self-test), compare, apply to existing assets; permission assets.templates (Practice
Admin / Org Admin) with the permission matrix; practice templates; tenant isolation, 402, OpenAPI,
sweep."""

from __future__ import annotations

import datetime as dt
import io
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import load_workbook
from rest_framework.test import APIClient

from numo9.accounts.models import User
from numo9.assets.creation import apply_type_defaults
from numo9.assets.models import AssetType, FixedAsset, TemplateStatus, TemplateVersion
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Practice, PracticeAssignment, PracticeMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe

from .asset_helpers import org_with_chart
from .depreciation_helpers import registered_asset
from .purchase_helpers import member
from .template_helpers import classes_bytes, example_bytes, furniture_xlsx, version

pytestmark = pytest.mark.django_db
WRONG_EXAMPLE = (
    b"Category,Cost,In-service date,Fiscal year end,Fiscal year,Amortization,Closing NBV\r\n"
    b"furniture,10000,2026-07-01,12-31,2026,1000.00,9000.00\r\n"
    b",,,,2027,1850.00,7150.00\r\n"
)


def upload(
    *,
    classes: bytes | None = None,
    example: bytes | None = None,
    xlsx: bool = False,
    tax_year: int = 2026,
    **extra: Any,
) -> dict[str, Any]:
    if xlsx:
        files = {"file": SimpleUploadedFile("client_furniture.xlsx", furniture_xlsx())}
    else:
        files = {
            "file": SimpleUploadedFile("classes.csv", classes or classes_bytes()),
            "example": SimpleUploadedFile("example.csv", example or example_bytes()),
        }
    return {**files, "tax_year": str(tax_year), **extra}


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = org_with_chart()
    owner = member(org, "owner@maple.ca", "owner")
    client = APIClient()
    client.force_authenticate(owner)
    return {
        "org": org,
        "owner": owner,
        "api": client,
        "base": f"/api/v1/o/{org.public_id}/assets/templates",
    }


def test_validate_save_publish_and_new_furniture_defaults(ctx: dict[str, Any]) -> None:
    api, base = ctx["api"], ctx["base"]
    checked = api.post(f"{base}/validate", upload(), format="multipart")
    assert checked.status_code == 200, checked.data
    body = checked.data
    assert body["ok"] and body["publishable"] and body["errors"] == []
    assert body["columns"]["Asset category"] == "category" and len(body["rows"]) == 6
    assert body["self_test"]["status"] == "passed"
    assert body["self_test"]["message"] == "Worked example reproduced to the cent."
    assert not TemplateVersion.objects.exists()  # a dry run
    saved = api.post(base, upload(xlsx=True), format="multipart")
    assert saved.status_code == 201, saved.data
    draft = saved.data
    assert draft["status"] == "draft" and draft["level"] == "organisation"
    assert draft["number"] == 1 and len(draft["rows"]) == 6
    listed = api.get(base).data
    assert [v["id"] for v in listed["results"]] == [draft["id"]]
    assert listed["can_manage"] is True and listed["results"][0]["active"] is False
    published = api.post(f"{base}/{draft['id']}/publish")
    assert published.status_code == 200, published.data
    assert published.data["status"] == "published"
    listed = api.get(base).data
    assert listed["results"][0]["active"] is True
    assert listed["active"] == [{"tax_year": 2026, "organisation": draft["id"], "practice": None}]
    again = api.post(f"{base}/{draft['id']}/publish")
    assert again.status_code == 409 and again.data["code"] == "assets.templates.not_draft"
    detail = api.get(f"{base}/{draft['id']}").data
    assert detail["self_test"]["status"] == "passed" and detail["example"]["cost"] == "10000.00"
    created = api.post(
        f"/api/v1/o/{ctx['org'].public_id}/assets",
        {
            "name": "Boardroom table",
            "asset_type": str(
                AssetType._base_manager.get(
                    organisation=ctx["org"], template_key="furniture"
                ).public_id
            ),
            "in_service_date": "2026-07-01",
            "cost": "10000.00",
        },
        format="json",
    )
    assert created.status_code == 201, created.data
    assert created.data["book_method"] == "db" and created.data["book_rate"] == "20.00"
    assert created.data["cca_class"]["class_no"] == "8"


def test_invalid_file_errors_with_row_and_column_and_xlsx_download(ctx: dict[str, Any]) -> None:
    api, base = ctx["api"], ctx["base"]
    bad = b"Category,Book method,Rate (%),CCA class\r\nFurniture,DB,150,8\r\nBoats,DB,20,99\r\n"
    checked = api.post(f"{base}/validate", upload(classes=bad), format="multipart").data
    assert not checked["ok"]
    assert {(e["row"], e["column"], e["code"]) for e in checked["errors"]} == {
        (2, "Rate (%)", "assets.templates.rate"),
        (3, "CCA class", "assets.templates.cca_class"),
    }
    refused = api.post(base, upload(classes=bad), format="multipart")
    assert refused.status_code == 400 and len(refused.data["errors"]) == 2
    download = api.post(f"{base}/validate/errors.xlsx", upload(classes=bad), format="multipart")
    assert download.status_code == 200
    assert download["Content-Disposition"].endswith('template-errors.xlsx"')
    rows = list(load_workbook(io.BytesIO(download.content)).active.iter_rows(values_only=True))
    assert rows[0] == ("Sheet", "Row", "Column", "Value", "Reason") and len(rows) == 3
    no_year = api.post(f"{base}/validate", upload(tax_year=1990), format="multipart")
    assert no_year.status_code == 400 and "tax_year" in no_year.data
    missing = api.post(f"{base}/validate", {"tax_year": "2026"}, format="multipart")
    assert missing.status_code == 400 and "file" in missing.data


def test_self_test_mismatch_blocks_publish_with_the_diff(ctx: dict[str, Any]) -> None:
    api, base = ctx["api"], ctx["base"]
    checked = api.post(f"{base}/validate", upload(example=WRONG_EXAMPLE), format="multipart")
    assert checked.data["ok"] and not checked.data["publishable"]
    assert checked.data["self_test"]["lines"][1]["charge_difference"] == "-50.00"
    draft = api.post(base, upload(example=WRONG_EXAMPLE), format="multipart").data
    refused = api.post(f"{base}/{draft['id']}/publish")
    assert refused.status_code == 409
    assert refused.data["code"] == "assets.templates.self_test_failed"
    assert refused.data["self_test"]["lines"][1]["computed_charge"] == "1800.00"
    assert TemplateVersion.objects.get(public_id=draft["id"]).status == TemplateStatus.DRAFT


def test_compare_and_apply_to_existing(ctx: dict[str, Any], sent: list[dict[str, Any]]) -> None:
    api, base, org = ctx["api"], ctx["base"], ctx["org"]
    furniture = AssetType._base_manager.get(organisation=org, template_key="furniture")
    desk = registered_asset(org, furniture)
    first = version(org, 2026, published=True)
    second = version(
        org,
        2027,
        rows=(("furniture", "db", "30", None, "8"), ("vehicles", "db", "30", None, "10")),
    )
    compared = api.get(f"{base}/{first.public_id}/compare", {"with": str(second.public_id)})
    assert compared.status_code == 200
    rows = {r["category"]: r for r in compared.data["rows"]}
    assert rows["furniture"]["status"] == "changed" and rows["furniture"]["changed"] == ["rate"]
    assert rows["leasehold"]["status"] == "removed" and rows["vehicles"]["status"] == "added"
    bad = api.get(f"{base}/{first.public_id}/compare", {"with": "nope"})
    assert bad.status_code == 400
    preview = api.get(f"{base}/{first.public_id}/apply-preview")
    assert preview.status_code == 200 and preview.data["count"] == 1
    assert preview.data["lines"][0]["asset_id"] == str(desk.public_id)
    desk.refresh_from_db()
    assert desk.book_method == "sl"
    draft_preview = api.get(f"{base}/{second.public_id}/apply-preview")
    assert draft_preview.status_code == 409
    applied = api.post(
        f"{base}/{first.public_id}/apply", {"asset_ids": [str(desk.public_id)]}, format="json"
    )
    assert applied.status_code == 202 and applied.data["job"]["status"] == "queued"
    assert len(sent) == 1


def practice_people(org: Any) -> dict[str, Any]:
    practice = Practice.objects.create(name="North Star CPA")
    assignment = PracticeAssignment.objects.create(practice=practice, organisation=org)
    people: dict[str, Any] = {"practice": practice}
    for role in ("practice_admin", "accountant", "reviewer", "read_only"):
        user = User.objects.create_user(f"{role}@northstar.ca", name=role.title())
        staff = PracticeMember.objects.create(practice=practice, user=user, role=role)
        assignment.assigned_staff.add(staff)
        people[role] = user
    return people


def practice_client(people: dict[str, Any], role: str) -> APIClient:
    """A practice member's client; the acting practice named by the header (forced
    authentication happens after the tenant middleware, which can't derive it)."""
    client = APIClient()
    client.force_authenticate(people[role])
    client.credentials(HTTP_X_NUMO9_PRACTICE=str(people["practice"].public_id))
    return client


def test_practice_template_needs_the_practice_admin(ctx: dict[str, Any]) -> None:
    base = ctx["base"]
    people = practice_people(ctx["org"])
    admin = practice_client(people, "practice_admin")
    saved = admin.post(base, upload(scope="practice"), format="multipart")
    assert saved.status_code == 201, saved.data
    assert saved.data["level"] == "practice" and saved.data["owner"] == "North Star CPA"
    owner_try = ctx["api"].post(base, upload(scope="practice"), format="multipart")
    assert owner_try.status_code == 400  # the org owner acts through no practice
    assert owner_try.data["scope"][0].code == "assets.templates.no_practice"
    refused = ctx["api"].post(f"{base}/{saved.data['id']}/publish")
    assert refused.status_code == 400  # publishing a practice version needs the practice
    published = admin.post(f"{base}/{saved.data['id']}/publish")
    assert published.status_code == 200, published.data
    listed = ctx["api"].get(base).data
    assert listed["active"][0]["practice"] == saved.data["id"]
    assert listed["can_manage_practice"] is False
    assert admin.get(base).data["can_manage_practice"] is True
    # A furniture asset of the served organisation now starts from the practice's template.
    with_type = AssetType._base_manager.get(organisation=ctx["org"], template_key="furniture")
    with org_context(ctx["org"]):
        asset = FixedAsset(
            organisation=ctx["org"],
            name="Desk",
            asset_type=with_type,
            in_service_date=dt.date(2026, 7, 1),
        )
        apply_type_defaults(asset)
    assert (asset.book_method, str(asset.book_rate)) == ("db", "20.00")


#: assets.templates: Owner, Admin, Practice admin (Risk.CRITICAL); reading needs assets.view.
MATRIX = {
    "owner": (200, 200),
    "admin": (200, 200),
    "accountant_delegate": (200, 403),
    "sales": (403, 403),
    "purchasing": (403, 403),
    "payroll": (403, 403),
    "hr": (403, 403),
    "employee": (403, 403),
}


def test_permission_matrix(ctx: dict[str, Any]) -> None:
    from numo9.rbac.system_roles import system_role

    org, base = ctx["org"], ctx["base"]
    draft = version(org)
    for role, (view, manage) in MATRIX.items():
        client = APIClient()
        client.force_authenticate(member(org, f"matrix-{role}@maple.ca", role))
        assert client.get(base).status_code == view, role
        assert client.get(f"{base}/{draft.public_id}").status_code == view, role
        checked = client.post(f"{base}/validate", upload(), format="multipart")
        assert checked.status_code == manage, role
        assert client.get(f"{base}/{draft.public_id}/apply-preview").status_code in (
            {409} if manage == 200 else {403}
        ), role
    people = practice_people(org)
    for role, (view, manage) in {
        "practice_admin": (200, 200),
        "accountant": (200, 403),
        "reviewer": (200, 403),
        "read_only": (200, 403),
    }.items():
        client = practice_client(people, role)
        assert client.get(base).status_code == view, role
        checked = client.post(f"{base}/validate", upload(), format="multipart")
        assert checked.status_code == manage, role
        practice_scope = client.post(
            f"{base}/validate", upload(scope="practice"), format="multipart"
        )
        assert practice_scope.status_code == manage, role
    for scope, role in (("practice", "practice_admin"), ("organisation", "admin")):
        assert "assets.templates" in system_role(scope, role).permission_keys()
    for scope, role in (("practice", "accountant"), ("organisation", "accountant_delegate")):
        assert "assets.templates" not in system_role(scope, role).permission_keys()
    assert TemplateVersion.objects.count() == 1  # nothing saved by the matrix


def test_other_organisations_and_practices_are_404(ctx: dict[str, Any]) -> None:
    mine = version(ctx["org"], published=True)
    other = org_with_chart("Another Org Ltd.")
    client = APIClient()
    client.force_authenticate(member(other, "owner@another.ca", "owner"))
    theirs = f"/api/v1/o/{other.public_id}/assets/templates"
    assert client.get(theirs).data["results"] == []
    for path in (f"{theirs}/{mine.public_id}", f"{theirs}/{mine.public_id}/apply-preview"):
        assert client.get(path).status_code == 404
    assert client.post(f"{theirs}/{mine.public_id}/publish").status_code == 404
    applied = client.post(
        f"{theirs}/{mine.public_id}/apply", {"asset_ids": [str(mine.public_id)]}, format="json"
    )
    assert applied.status_code == 404
    stranger = Practice.objects.create(name="Unassigned CPA")
    hidden = version(stranger, published=True)
    assert ctx["api"].get(f"{ctx['base']}/{hidden.public_id}").status_code == 404
    assert [v["id"] for v in ctx["api"].get(ctx["base"]).data["results"]] == [str(mine.public_id)]
    assert client.get(f"{ctx['base']}").status_code == 404  # not a member of Maple


def test_without_accounting_the_402_names_accounting(ctx: dict[str, Any]) -> None:
    package("starter", ["accounting"], "Starter")
    subscribe(ctx["org"], package("tax_only", ["tax"], "Tax only"))
    for response in (
        ctx["api"].get(ctx["base"]),
        ctx["api"].post(ctx["base"], upload(), format="multipart"),
    ):
        assert response.status_code == 402
        assert response.data["product"] == "accounting"


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["api"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "assets/templates",
        "assets/templates/validate",
        "assets/templates/validate/errors.xlsx",
        "assets/templates/{public_id}",
        "assets/templates/{public_id}/publish",
        "assets/templates/{public_id}/compare",
        "assets/templates/{public_id}/apply-preview",
        "assets/templates/{public_id}/apply",
    ):
        assert f"/api/v1/o/{{org}}/{route}" in paths


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.template_sweep_urls")
    assert len(results) == 8
    assert [r.problems for r in results if not r.ok] == []
