"""J-01-T07 — projects API: /api/v1/o/<org>/projects and tasks; feature key accounting.projects.

Acceptance (402/404 rules): another organisation's project, task or route answers 404 (the tenant
sweep over every route); a package without Accounting gets the 402 naming Accounting — projects
are part of Accounting, not an add-on (gap #51) — and an Accounting-only package uses them.
Also: create / edit / complete / archive, the list with filters, counts and whole-life figures,
the P&L and drill-down of the fixture, delete refused for a project in use, tasks, permissions,
audit trail and the OpenAPI schema.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client
from rest_framework.test import APIClient

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.journal_helpers import people
from tests.project_helpers import customer, pnl_books, project

pytestmark = pytest.mark.django_db


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    return {
        "org": org,
        "client": browser(who["owner"]),
        "base": f"/api/v1/o/{org.public_id}/projects",
        **who,
    }


def call(client: Client, method: str, url: str, data: Any = None, **query: Any) -> Any:
    if method == "get":
        return client.get(url, query)
    return getattr(client, method)(url, data or {}, content_type="application/json")


def test_create_edit_complete_and_archive(ctx: dict[str, Any]) -> None:
    c, base = ctx["client"], ctx["base"]
    buyer = customer(ctx["org"])
    made = call(
        c,
        "post",
        base,
        {
            "code": "RENO-24",
            "name": "Kitchen renovation",
            "customer": str(buyer.public_id),
            "start_date": "2026-11-02",
            "budget_revenue": "18400",
            "budget_cost": "13800",
            "target_margin_pct": "25",
        },
    )
    assert made.status_code == 201, made.content
    body = made.json()
    assert body["customer"]["name"] == "Birchwood Homes" and body["status"] == "active"
    assert body["actual"]["revenue"] == "0.00" and body["actual"]["health"] == "none"
    taken = call(c, "post", base, {"code": "reno-24", "name": "Copy"})
    assert taken.status_code == 400
    assert taken.json()["code"][0].startswith("The code reno-24 is already used")
    url = f"{base}/{body['id']}"
    done = call(c, "patch", url, {"status": "completed"})
    assert done.status_code == 200 and done.json()["status_label"] == "Completed"
    archived = call(c, "patch", url, {"status": "archived"})
    assert archived.json()["status"] == "archived"
    listed = call(c, "get", base).json()
    assert listed["results"] == [] and listed["counts"]["archived"] == 1
    assert [p["code"] for p in call(c, "get", base, status="archived").json()["results"]] == [
        "RENO-24"
    ]
    with org_context(ctx["org"]):
        actions = list(
            AuditEvent.objects.filter(organisation=ctx["org"], object_type="projects.Project")
            .order_by("id")
            .values_list("action", flat=True)
        )
    assert actions == [
        "projects.project.created",
        "projects.project.updated",
        "projects.project.updated",
    ]


def test_bad_values_answer_400_with_the_rule(ctx: dict[str, Any]) -> None:
    c, base = ctx["client"], ctx["base"]
    bad = call(
        c,
        "post",
        base,
        {"code": "has space", "name": "", "start_date": "2026-12-01", "end_date": "2026-11-01"},
    )
    assert bad.status_code == 400 and set(bad.json()) == {"code", "name", "end_date"}
    unknown = call(
        c,
        "post",
        base,
        {"code": "X1", "name": "X", "customer": "00000000-0000-0000-0000-000000000000"},
    )
    assert unknown.status_code == 400 and "customer" in unknown.json()


def test_list_filters_and_whole_life_figures() -> None:
    books = pnl_books()
    org = books["org"]
    client = browser(people(org)["owner"])
    base = f"/api/v1/o/{org.public_id}/projects"
    listed = client.get(base).json()
    rows = {row["code"]: row for row in listed["results"]}
    assert rows["RENO-24"]["actual"] == {
        "revenue": "4250.00",
        "direct_cost": "1275.00",
        "time_cost": "0.00",
        "cost": "1275.00",
        "margin": "2975.00",
        "margin_pct": "70.0",
        "health": "good",
    }
    assert rows["FIT-07"]["actual"]["health"] == "warning"  # 20 % against a 30 % target
    assert listed["counts"] == {"active": 2, "on_hold": 0, "completed": 0, "archived": 0}
    assert [r["code"] for r in client.get(base, {"q": "fit"}).json()["results"]] == ["FIT-07"]
    assert client.get(base, {"status": "nope"}).status_code == 400


def test_pnl_and_drill_down_of_the_fixture() -> None:
    books = pnl_books()
    org = books["org"]
    client = browser(people(org)["owner"])
    url = f"/api/v1/o/{org.public_id}/projects/{books['reno'].public_id}"
    body = client.get(f"{url}/pnl", {"from": "2026-11-01", "to": "2026-11-30"}).json()
    assert body["pnl"]["revenue"] == "3750.00" and body["pnl"]["direct_cost"] == "1200.00"
    assert body["pnl"]["margin"] == "2550.00" and body["pnl"]["margin_pct"] == "68.0"
    assert body["life"]["cost"] == "1275.00" and body["pnl"]["health"] == "good"
    assert body["budget"]["revenue"] == "0.00" and body["time_cost_available"] is True  # J-02
    for kind, figure in (("revenue", "3750.00"), ("cost", "1200.00")):
        lines = client.get(
            f"{url}/lines", {"kind": kind, "from": "2026-11-01", "to": "2026-11-30"}
        ).json()
        assert lines["total"] == figure
        assert sum(float(line["amount"]) for line in lines["lines"]) == float(figure)
        assert all(line["source"]["url"].startswith("/o/") for line in lines["lines"])
    assert client.get(f"{url}/lines", {"kind": "tax"}).status_code == 400
    assert client.get(f"{url}/pnl", {"from": "2026-12-01", "to": "2026-11-01"}).status_code == 400


def test_a_project_in_use_is_archived_not_deleted() -> None:
    books = pnl_books()
    org = books["org"]
    client = browser(people(org)["owner"])
    base = f"/api/v1/o/{org.public_id}/projects"
    refused = client.delete(f"{base}/{books['reno'].public_id}")
    assert refused.status_code == 409 and refused.json()["code"] == "projects.project.in_use"
    assert "Archive it instead" in refused.json()["detail"]
    unused = project(org, "IDLE-1", "Never used")
    assert client.delete(f"{base}/{unused.public_id}").status_code == 204
    assert client.get(f"{base}/{unused.public_id}").status_code == 404


def test_tasks(ctx: dict[str, Any]) -> None:
    c = ctx["client"]
    reno = project(ctx["org"])
    tasks = f"{ctx['base']}/{reno.public_id}/tasks"
    made = call(c, "post", tasks, {"name": "Demolition", "estimate_hours": "16", "rate": "65"})
    assert made.status_code == 201, made.content
    assert made.json()["estimate_value"] == "1040.00" and made.json()["position"] == 0
    second = call(c, "post", tasks, {"name": "Cabinet install"}).json()
    assert second["position"] == 1
    assert call(c, "post", tasks, {"name": "demolition"}).status_code == 400
    changed = call(c, "patch", f"{tasks}/{second['id']}", {"estimate_hours": "40", "rate": "75"})
    assert changed.json()["estimate_value"] == "3000.00"
    assert call(c, "delete", f"{tasks}/{made.json()['id']}").status_code == 204
    detail = call(c, "get", f"{ctx['base']}/{reno.public_id}").json()
    assert [t["name"] for t in detail["tasks"]] == ["Cabinet install"]
    other = project(ctx["org"], "FIT-07")
    wrong = f"{ctx['base']}/{other.public_id}/tasks/{second['id']}"
    assert call(c, "patch", wrong, {"name": "X"}).status_code == 404


def test_another_organisations_project_is_a_404(ctx: dict[str, Any]) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    theirs = project(other, "THEIRS-1")
    url = f"{ctx['base']}/{theirs.public_id}"
    for path in (url, f"{url}/pnl", f"{url}/lines", f"{url}/tasks"):
        assert ctx["client"].get(path).status_code == 404
    assert call(ctx["client"], "patch", url, {"name": "Mine"}).status_code == 404


def test_people_without_the_permission(ctx: dict[str, Any]) -> None:
    clerk = User.objects.create_user("clerk@maple.ca", name="Pat Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="sales")
    client = browser(clerk)
    assert client.get(ctx["base"]).status_code == 403
    assert call(client, "post", ctx["base"], {"code": "X", "name": "X"}).status_code == 403


@pytest.fixture
def owner_api(ctx: dict[str, Any]) -> APIClient:
    client = APIClient()
    client.force_authenticate(ctx["owner"])
    return client


def test_accounting_only_package_uses_projects(ctx: dict[str, Any], owner_api: APIClient) -> None:
    subscribe(ctx["org"], package("starter", ["accounting"], "Starter"))
    made = owner_api.post(ctx["base"], {"code": "RENO-24", "name": "Kitchen"}, format="json")
    assert made.status_code == 201


def test_without_accounting_the_402_names_accounting(
    ctx: dict[str, Any], owner_api: APIClient
) -> None:
    package("starter", ["accounting"], "Starter")
    subscribe(ctx["org"], package("tax_only", ["tax"], "Tax only"))
    for response in (
        owner_api.get(ctx["base"]),
        owner_api.post(ctx["base"], {"code": "X", "name": "X"}, format="json"),
    ):
        assert response.status_code == 402 and not response.has_header("Location")
        assert response.data["code"] == "entitlement.feature_not_in_package"
        assert response.data["product"] == "accounting"


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "projects",
        "projects/{public_id}",
        "projects/{public_id}/pnl",
        "projects/{public_id}/lines",
        "projects/{project_public_id}/tasks",
        "projects/{project_public_id}/tasks/{public_id}",
    ):
        assert f"/api/v1/o/{{org}}/{route}" in paths


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.projects_sweep_urls")
    assert len(results) == 6
    assert [r.problems for r in results if not r.ok] == []
