"""M-02-T08 — APIs /api/v1/o/<org>/people/departments, /positions, /assignments, /org-chart
(feature payroll.hr_core).

Acceptance: OpenAPI documented; tenant sweep registered (another organisation's department,
position or assignment is a 404 on every verb). Also: departments create / list with counts /
move with previous_parent / loop refused / archive blocked while assigned or with children /
restore; positions create / patch / archive blocked while held; assignments create (manager loop
refused) / list by worker and date / archive; org chart on a date with managers, secondary
(dashed) managers and a manager without a position as a root; the workers list's department
filter; permissions; 402 without Payroll.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from numo9.accounts.models import User
from numo9.people.assignments import assign
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.journal_helpers import people
from tests.people_helpers import department, position, worker

pytestmark = pytest.mark.django_db
D = dt.date


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    client = Client()
    client.force_login(people(org)["owner"])
    return {"org": org, "client": client, "base": f"/api/v1/o/{org.public_id}/people"}


def call(client: Client, method: str, url: str, data: Any = None, **query: Any) -> Any:
    if method == "get":
        return client.get(url, query)
    return getattr(client, method)(url, data or {}, content_type="application/json")


def test_departments(ctx: dict[str, Any]) -> None:
    c, base = ctx["client"], ctx["base"]
    ops = call(c, "post", f"{base}/departments", {"code": "OPS", "name": "Operations"}).json()
    whs = call(
        c, "post", f"{base}/departments", {"code": "WHS", "name": "Warehouse", "parent": ops["id"]}
    ).json()
    north = call(
        c,
        "post",
        f"{base}/departments",
        {"code": "WHS-N", "name": "Warehouse North", "parent": whs["id"]},
    ).json()
    assert whs["parent"] == ops["id"] and whs["tracking_option"] == "WHS"
    dup = call(c, "post", f"{base}/departments", {"code": "ops", "name": "X"})
    assert dup.status_code == 400 and "code" in dup.json()
    loop = call(c, "patch", f"{base}/departments/{whs['id']}", {"parent": north["id"]})
    assert loop.status_code == 400 and "loop" in str(loop.json()["parent"])
    moved = call(c, "patch", f"{base}/departments/{north['id']}", {"parent": ops["id"]}).json()
    assert moved["parent"] == ops["id"] and moved["previous_parent"] == whs["id"]
    undo = call(c, "patch", f"{base}/departments/{north['id']}", {"parent": whs["id"]}).json()
    assert undo["parent"] == whs["id"]
    blocked = call(c, "delete", f"{base}/departments/{whs['id']}")
    assert blocked.status_code == 409 and blocked.json()["code"] == "people.department.has_children"
    assert call(c, "delete", f"{base}/departments/{north['id']}").status_code == 204
    listed = call(c, "get", f"{base}/departments").json()["results"]
    assert [d["code"] for d in listed] == ["OPS", "WHS"]
    archived = call(c, "get", f"{base}/departments", archived="true").json()["results"]
    assert [d["archived"] for d in archived if d["code"] == "WHS-N"] == [True]
    back = call(c, "post", f"{base}/departments/{north['id']}/restore").json()
    assert back["archived"] is False


def test_positions_assignments_and_archive_guards(ctx: dict[str, Any]) -> None:
    c, base, org = ctx["client"], ctx["base"], ctx["org"]
    whs = department(org, "WHS", "Warehouse")
    lead = call(
        c,
        "post",
        f"{base}/positions",
        {
            "title": "Warehouse lead",
            "department": str(whs.public_id),
            "fte": "1.00",
            "pay_grade_min": "52000",
            "pay_grade_max": "64000",
        },
    ).json()
    assert lead["pay_grade_max"] == "64000.00" and lead["department_code"] == "WHS"
    bad = call(c, "patch", f"{base}/positions/{lead['id']}", {"pay_grade_max": "1"})
    assert bad.status_code == 400 and "pay_grade_max" in bad.json()
    maya = worker(org)
    dana = worker(org, legal_first_name="Dana", legal_last_name="Owen")
    first = call(
        c,
        "post",
        f"{base}/assignments",
        {
            "worker": str(maya.public_id),
            "position": lead["id"],
            "manager": str(dana.public_id),
            "effective_from": "2026-01-05",
        },
    )
    assert first.status_code == 201, first.content
    assert first.json()["manager"]["name"] == "Dana Owen"
    loop = call(
        c,
        "post",
        f"{base}/assignments",
        {
            "worker": str(dana.public_id),
            "position": lead["id"],
            "manager": str(maya.public_id),
            "effective_from": "2026-01-05",
        },
    )
    assert loop.status_code == 400 and "loop" in str(loop.json()["manager"])
    history = call(c, "get", f"{base}/assignments", worker=str(maya.public_id)).json()["results"]
    assert [a["position"]["title"] for a in history] == ["Warehouse lead"]
    held = call(c, "delete", f"{base}/positions/{lead['id']}")
    assert held.status_code == 409 and held.json()["code"] == "people.position.assigned"
    gone = call(c, "delete", f"{base}/departments/{whs.public_id}")
    assert gone.status_code == 409 and gone.json()["code"] == "people.department.assigned"
    counted = call(c, "get", f"{base}/departments").json()["results"][0]
    assert (counted["people"], counted["positions"]) == (1, 1)
    workers = call(c, "get", f"{base}/workers", department=str(whs.public_id)).json()
    assert [w["display_name"] for w in workers["results"]] == ["Maya Chen"]
    assert call(c, "delete", f"{base}/assignments/{first.json()['id']}").status_code == 204
    assert call(c, "delete", f"{base}/positions/{lead['id']}").status_code == 204


def test_org_chart_on_a_date(ctx: dict[str, Any]) -> None:
    c, base, org = ctx["client"], ctx["base"], ctx["org"]
    ops = department(org, "OPS", "Operations")
    mgr, picker, project = (
        position(org, "Operations manager", ops),
        position(org, "Picker", ops),
        position(org, "Project lead", ops),
    )
    dana = worker(org, legal_first_name="Dana", legal_last_name="Owen")
    maya = worker(org)
    gigi = worker(org, legal_first_name="Grace", legal_last_name="Okafor", preferred_name="Gigi")
    with org_context(org):
        assign(maya, mgr, dana, D(2026, 1, 5))  # Dana has no position: a root card
        assign(gigi, picker, maya, D(2026, 1, 5))
        assign(gigi, project, dana, D(2026, 3, 1), primary=False)
        assign(gigi, picker, dana, D(2026, 9, 1))
    march = call(c, "get", f"{base}/org-chart", date="2026-03-15").json()
    nodes = {n["name"]: n for n in march["nodes"]}
    assert set(nodes) == {"Dana Owen", "Maya Chen", "Gigi Okafor"}
    assert nodes["Dana Owen"]["manager"] is None and nodes["Dana Owen"]["title"] == ""
    assert nodes["Maya Chen"]["manager"] == str(dana.public_id)
    assert nodes["Gigi Okafor"]["manager"] == str(maya.public_id)
    assert nodes["Gigi Okafor"]["secondary_managers"] == [str(dana.public_id)]
    october = call(c, "get", f"{base}/org-chart", date="2026-10-01").json()
    assert {n["name"]: n["manager"] for n in october["nodes"]}["Gigi Okafor"] == str(dana.public_id)
    assert march["tracking_options"][0]["value"] == "OPS"
    january = call(c, "get", f"{base}/org-chart", date="2025-01-01").json()
    assert january["nodes"] == []
    assert call(c, "get", f"{base}/org-chart", date="soon").status_code == 400
    today = call(c, "get", f"{base}/org-chart").json()
    assert today["date"] == timezone.localdate().isoformat()


def test_permissions(ctx: dict[str, Any]) -> None:
    org, base = ctx["org"], ctx["base"]
    payroll = User.objects.create_user("pay@mapleandpine.ca", name="Pay")
    OrganisationMember.objects.create(organisation=org, user=payroll, role="payroll")
    client = Client()
    client.force_login(payroll)
    assert call(client, "get", f"{base}/org-chart").status_code == 200
    assert call(client, "post", f"{base}/departments", {"code": "X", "name": "X"}).status_code == (
        403
    )


def test_402_without_payroll(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("accounting_only", ["accounting"]))
    answer = call(ctx["client"], "get", f"{ctx['base']}/departments")
    assert answer.status_code == 402 and answer.json()["feature"] == "payroll.hr_core.read"


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "departments",
        "departments/{public_id}",
        "departments/{public_id}/restore",
        "positions",
        "positions/{public_id}",
        "assignments",
        "assignments/{public_id}",
        "org-chart",
    ):
        assert f"/api/v1/o/{{org}}/people/{route}" in paths
    results = run_sweep(urlconf="tests.people_sweep_urls")
    # 7 worker (M-01) + 8 structure (M-02) + 9 classification (N-11-T08) + 12 onboarding (M-04-T10)
    # + self-service access (M-06-T11) + profile changes, decision, self-service settings (M-06-T05)
    assert len(results) == 40
    assert [r.problems for r in results if not r.ok] == []
