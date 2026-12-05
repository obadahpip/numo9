"""K-06-T08 — API /api/v1/o/<org>/reports/packs + /engagement-templates.

Acceptance: the tenant sweep passes over every route (another organisation's pack or run is a 404
on every verb). Also: definitions CRUD with validation; the section palette (registry, reports,
availability); generate → 202 with a queued run, the job → the run, its PDF download, publish and
the 409s; engagement templates: list (Numo9's + serving practices', in use), placeholders with
this organisation's values, the practice's draft / edit / publish (unknown placeholder 400) /
delete, preview; permissions (403 without the practice permission, Numo9's never editable,
another practice's template a 404); the OpenAPI schema.
"""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.accounts.models import User
from numo9.packs.generator import JOB, generate_pack_job
from numo9.packs.template_models import EngagementTemplate
from numo9.tenancy.models import (
    OrganisationMember,
    Practice,
    PracticeAssignment,
    PracticeMember,
)
from numo9.tenancy.sweep import run_sweep
from tests.assurance_helpers import refined
from tests.job_helpers import deliver
from tests.pack_helpers import STANDARD_SECTIONS, set_legal_name

pytestmark = pytest.mark.django_db


def client_for(user: User, practice: Practice | None = None) -> APIClient:
    api = APIClient()
    api.force_authenticate(user)
    if practice is not None:
        api.credentials(HTTP_X_NUMO9_PRACTICE=str(practice.public_id))
    return api


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = refined(registration=False, conversion=False)
    org = books["org"]
    set_legal_name(org)
    owner = User.objects.create_user("dana@refined.ca", name="Dana Lee")
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    practice = Practice.objects.create(name="North Star CPA")
    assignment = PracticeAssignment.objects.create(practice=practice, organisation=org)
    people: dict[str, Any] = {}
    for role in ("practice_admin", "accountant"):
        user = User.objects.create_user(f"{role}@northstar.ca", name=role.title())
        staff = PracticeMember.objects.create(practice=practice, user=user, role=role)
        assignment.assigned_staff.add(staff)
        people[role] = client_for(user, practice)
    base = f"/api/v1/o/{org.public_id}/reports"
    return {
        "org": org,
        "practice": practice,
        "api": client_for(owner),
        "packs": f"{base}/packs",
        "templates": f"{base}/engagement-templates",
        **people,
    }


PACK = {
    "name": "Year-end pack",
    "sections": [
        {"key": "engagement_report", "options": {"type": "compilation"}},
        *STANDARD_SECTIONS[:2],
    ],
    "options": {"title": "Year-end 2026"},
}


def made(ctx: dict[str, Any], **over: Any) -> dict[str, Any]:
    response = ctx["api"].post(ctx["packs"], {**PACK, **over}, format="json")
    assert response.status_code == 201, response.data
    data: dict[str, Any] = response.data
    return data


def test_definitions_crud(ctx: dict[str, Any]) -> None:
    api, packs = ctx["api"], ctx["packs"]
    pack = made(ctx)
    assert [s["key"] for s in pack["sections"]] == ["engagement_report", "report", "report"]
    assert pack["options"]["title"] == "Year-end 2026" and pack["options"]["cover"] is True
    assert api.post(packs, {**PACK, "name": "year-END pack"}, format="json").status_code == 400
    bad = api.post(packs, {"name": "X", "sections": [{"key": "nope"}]}, format="json")
    assert bad.status_code == 400
    url = f"{packs}/{pack['id']}"
    sections = list(reversed(pack["sections"]))
    changed = api.put(url, {**PACK, "sections": sections}, format="json")
    assert changed.status_code == 200
    assert [s["id"] for s in changed.data["sections"]] == [s["id"] for s in sections]
    assert [p["name"] for p in api.get(packs).data["results"]] == ["Year-end pack"]
    assert api.delete(url).status_code == 204
    assert api.get(url).status_code == 404


def test_section_palette(ctx: dict[str, Any]) -> None:
    data = ctx["api"].get(f"{ctx['packs']}/sections").data
    keys = {s["key"] for s in data["sections"]}
    assert {"report", "kpis", "commentary", "engagement_report"} <= keys
    assert all(s["available"] for s in data["sections"])
    assert [r["id"] for r in data["reports"]][:3] == [
        "profit_and_loss",
        "balance_sheet",
        "cash_flow",
    ]


def test_generate_download_publish(
    ctx: dict[str, Any], s3: str, sent: list[dict[str, Any]]
) -> None:
    api = ctx["api"]
    pack = made(ctx)
    runs = f"{ctx['packs']}/{pack['id']}/runs"
    started = api.post(runs, {"date_from": "2026-01-01", "date_to": "2026-12-31"}, format="json")
    assert started.status_code == 202 and started.data["status"] == "queued"
    assert started.data["job"] is not None
    run_url = f"{ctx['packs']}/runs/{started.data['id']}"
    assert api.get(f"{run_url}/file").status_code == 404  # no file yet
    assert api.post(f"{run_url}/publish").data["code"] == "packs.run.not_ready"
    [message] = [m for m in sent if m["task"] == JOB]
    deliver(generate_pack_job, message)
    run = api.get(run_url).data
    assert (run["status"], run["state"], run["error"]) == ("succeeded", "draft", None)
    assert run["pages"] >= 5 and run["snapshot_at"]
    pdf = api.get(f"{run_url}/file")
    assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert "attachment" in pdf["Content-Disposition"]
    published = api.post(f"{run_url}/publish")
    assert published.status_code == 200 and published.data["state"] == "published"
    again = api.post(f"{run_url}/publish")
    assert again.status_code == 409 and again.data["code"] == "packs.run.published"
    assert [r["state"] for r in api.get(runs).data["results"]] == ["published"]
    bad = api.post(runs, {"date_from": "2026-12-31", "date_to": "2026-01-01"}, format="json")
    assert bad.status_code == 400


def test_engagement_templates(ctx: dict[str, Any]) -> None:
    api, templates = ctx["api"], ctx["templates"]
    listed = api.get(templates, {"type": "compilation", "language": "en-ca"}).data["results"]
    assert [(t["scope"], t["version"], t["in_use"]) for t in listed] == [("numo9", 1, True)]
    assert listed[0]["review_status"] == "pending_client_review"
    chips = api.get(f"{templates}/placeholders").data["placeholders"]
    assert chips[0] == {
        "name": "legal_name",
        "label": "Legal name",
        "value": "Refined Interiors Inc.",
    }
    base = listed[0]["id"]
    # Numo9's wording is never edited in place; the owner isn't working through a practice
    assert api.put(f"{templates}/{base}", {"body": "x"}, format="json").status_code == 400
    admin = ctx["practice_admin"]
    assert admin.put(f"{templates}/{base}", {"body": "x"}, format="json").status_code == 403
    assert ctx["accountant"].post(templates, {"base": base}, format="json").status_code == 403
    draft = admin.post(templates, {"base": base}, format="json")
    assert draft.status_code == 201
    assert (draft.data["scope"], draft.data["version"], draft.data["status"]) == (
        "practice",
        1,
        "draft",
    )
    url = f"{templates}/{draft.data['id']}"
    body = draft.data["body"] + "\n\nOffice: {{ practice_city }}"
    line = len(body.splitlines())
    edited = admin.put(url, {"body": body}, format="json")
    assert edited.data["placeholders"]["unknown"] == [{"name": "practice_city", "line": line}]
    preview = admin.post(f"{url}/preview", {}, format="json").data
    assert preview["unknown"] == [{"name": "practice_city", "line": line}]
    assert "To the management of Refined Interiors Inc." in [b["text"] for b in preview["blocks"]]
    refused = admin.post(f"{url}/publish")
    assert refused.status_code == 400
    assert refused.data["code"] == "packs.template.unknown_placeholder"
    admin.put(url, {"body": draft.data["body"], "name": "Our compilation"}, format="json")
    done = admin.post(f"{url}/publish")
    assert done.status_code == 200 and done.data["status"] == "published"
    assert admin.put(url, {"body": "x"}, format="json").status_code == 409
    assert admin.delete(url).status_code == 409
    listed = api.get(templates, {"type": "compilation", "language": "en-ca"}).data["results"]
    assert {(t["scope"], t["in_use"]) for t in listed} == {("numo9", False), ("practice", True)}
    # a throw-away draft can be deleted
    scrap = admin.post(templates, {"base": base}, format="json").data
    assert admin.delete(f"{templates}/{scrap['id']}").status_code == 204


def test_other_practices_templates_are_404(ctx: dict[str, Any]) -> None:
    other = Practice.objects.create(name="Elsewhere LLP")
    base = EngagementTemplate.objects.get(scope="numo9", type="review", version=1, language="en-ca")
    theirs = EngagementTemplate.objects.create(
        type="review", scope="practice", practice=other, name="Theirs", body=base.body
    )
    assert ctx["api"].get(f"{ctx['templates']}/{theirs.public_id}").status_code == 404
    assert (
        ctx["practice_admin"]
        .post(ctx["templates"], {"base": str(theirs.public_id)}, format="json")
        .status_code
        == 404
    )


def test_permissions(ctx: dict[str, Any]) -> None:
    staff = User.objects.create_user("staff@refined.ca", name="Sam Staff")
    OrganisationMember.objects.create(organisation=ctx["org"], user=staff, role="employee")
    outsider = client_for(staff)
    assert outsider.get(ctx["packs"]).status_code == 403
    assert outsider.get(ctx["templates"]).status_code == 403
    clerk = User.objects.create_user("clerk@refined.ca", name="Pat Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="sales")
    reader = client_for(clerk)
    assert reader.get(ctx["packs"]).status_code == 200
    assert reader.post(ctx["packs"], PACK, format="json").status_code == 403


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.packs_sweep_urls")
    assert len(results) == 12
    assert [r.problems for r in results if not r.ok] == []


def test_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["api"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "packs",
        "packs/sections",
        "packs/{public_id}",
        "packs/{public_id}/runs",
        "packs/runs/{public_id}",
        "packs/runs/{public_id}/file",
        "packs/runs/{public_id}/publish",
        "engagement-templates",
        "engagement-templates/placeholders",
        "engagement-templates/{public_id}",
        "engagement-templates/{public_id}/publish",
        "engagement-templates/{public_id}/preview",
    ):
        assert f"/api/v1/o/{{org}}/reports/{route}" in paths
