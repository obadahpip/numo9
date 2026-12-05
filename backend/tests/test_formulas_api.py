"""H-11-T11: Formula Registry APIs — list with in-use and permissions flags, create / new version /
patch / check / test / approve (self-approval refused) / retire; another owner's version can't be
changed (403) and a version the organisation can't see is a 404; RBAC; OpenAPI; tenant sweep."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.accounts.models import User
from numo9.formulas import services
from numo9.tenancy.models import Organisation, OrganisationMember

pytestmark = pytest.mark.django_db
urlpatterns = [path("api/v1/", include("numo9.formulas.urls"))]

INPUTS = [
    {"name": "D", "label": "Annual demand", "unit": "units/year", "min": "0", "sample": "1200"},
    {"name": "S", "label": "Ordering cost", "unit": "CAD/order", "min": "0", "sample": "50"},
    {"name": "H", "label": "Holding cost", "unit": "CAD/unit/year", "min": "0",
     "exclusive_min": True, "sample": "2"},
]  # fmt: skip


def member(org: Organisation, email: str, role: str) -> User:
    user = User.objects.create_user(email, name=email.split("@")[0].title())
    OrganisationMember.objects.create(organisation=org, user=user, role=role)
    return user


def client_for(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    owner = member(org, "owner@maple.ca", "owner")
    admin = member(org, "admin@maple.ca", "admin")
    sales = member(org, "sales@maple.ca", "sales")
    return {
        "org": org, "owner": owner, "admin": admin, "sales": sales,
        "base": f"/api/v1/o/{org.public_id}/formulas",
    }  # fmt: skip


def post(ctx: dict[str, Any], url: str, body: Any = None, user: str = "owner") -> Any:
    return client_for(ctx[user]).post(
        f"{ctx['base']}{url}", body or {}, content_type="application/json"
    )


def test_list_shows_the_seeded_defaults_in_use(ctx: dict[str, Any]) -> None:
    body = client_for(ctx["owner"]).get(ctx["base"], {"key": "inventory.eoq"}).json()
    (eoq,) = body["results"]
    assert (eoq["version"], eoq["status"], eoq["scope"], eoq["in_use"]) == (
        1, "approved", "platform", True,
    )  # fmt: skip
    assert eoq["is_default"] and eoq["source_note"].startswith("Numo9 default")
    assert eoq["can_edit"] is False and eoq["can_approve"] is False
    assert eoq["inputs"][2]["exclusive_min"] is True


@pytest.mark.urls(__name__)
def test_create_check_test_approve_and_retire(ctx: dict[str, Any]) -> None:
    check = post(ctx, "/check", {"expression": "sqrt(2*D*S/H)", "inputs": INPUTS})
    assert check.status_code == 200
    assert check.json()["sample_result"].startswith("244.948974278")
    unknown = post(ctx, "/check", {"expression": "D*K", "inputs": INPUTS})
    assert unknown.status_code == 400
    assert unknown.json()["code"] == "formulas.unknown_variable"
    assert unknown.json()["errors"][0]["field"] == "expression"

    draft = {
        "key": "inventory.eoq", "name": "Client EOQ", "expression": "sqrt(2*D*S/H)*1.1",
        "inputs": INPUTS, "output_unit": "units/order", "effective_from": "2026-11-12",
        "source_note": "Client EOQ memo",
    }  # fmt: skip
    made = post(ctx, "", draft, user="admin")
    assert made.status_code == 201, made.content
    body = made.json()
    assert (body["scope"], body["version"], body["status"]) == ("organisation", 1, "draft")
    assert body["author"] == "Admin" and body["can_edit"] is True
    assert body["can_approve"] is False  # the author
    fid = body["id"]

    patched = client_for(ctx["admin"]).patch(
        f"{ctx['base']}/{fid}", {"name": "Client EOQ (Profitex)"}, content_type="application/json"
    )
    assert patched.status_code == 200 and patched.json()["name"] == "Client EOQ (Profitex)"
    tested = post(ctx, f"/{fid}/test", {"inputs": {"D": "1200", "S": "50", "H": "2"}})
    assert tested.json()["value"].startswith("269.443") and tested.json()["output_unit"]
    zero = post(ctx, f"/{fid}/test", {"inputs": {"D": "1200", "S": "50", "H": "0"}})
    assert zero.status_code == 400 and zero.json()["code"] == "formulas.input_range"

    selfish = post(ctx, f"/{fid}/approve", user="admin")
    assert selfish.status_code == 400 and selfish.json()["code"] == "formulas.self_approval"
    approved = post(ctx, f"/{fid}/approve", user="owner")
    assert approved.status_code == 200
    assert (approved.json()["status"], approved.json()["approved_by"]) == ("approved", "Owner")
    assert approved.json()["in_use"] is True

    detail = client_for(ctx["owner"]).get(f"{ctx['base']}/{fid}").json()
    assert [(h["scope"], h["version"]) for h in detail["history"]] == [
        ("organisation", 1),
        ("platform", 1),
    ]
    platform_id = detail["history"][1]["id"]
    frozen = client_for(ctx["owner"]).patch(
        f"{ctx['base']}/{platform_id}", {"name": "x"}, content_type="application/json"
    )
    assert frozen.status_code == 403 and frozen.json()["code"] == "formulas.not_owner"
    again = post(ctx, "", {"from": platform_id, "effective_from": "2027-01-01"})
    assert again.status_code == 201 and again.json()["version"] == 2
    assert again.json()["source_note"] == ""  # the default label isn't copied

    retired = post(ctx, f"/{fid}/retire")
    assert retired.status_code == 200 and retired.json()["status"] == "retired"
    in_use = services.resolve("inventory.eoq", organisation=ctx["org"])
    assert in_use is not None and in_use.scope == "platform"


@pytest.mark.urls(__name__)
def test_permissions_and_visibility(ctx: dict[str, Any]) -> None:
    assert client_for(ctx["sales"]).get(ctx["base"]).status_code == 403
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    theirs = services.create_draft(
        key="tests.private", name="Theirs", expression="D", inputs=INPUTS[:1],
        effective_from=dt.date(2026, 1, 1), organisation=other,
    )  # fmt: skip
    hidden = client_for(ctx["owner"]).get(f"{ctx['base']}/{theirs.public_id}")
    assert hidden.status_code == 404
    foreign = client_for(ctx["owner"]).get(f"/api/v1/o/{other.public_id}/formulas")
    assert foreign.status_code == 404


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    import yaml

    from numo9.tenancy.sweep import run_sweep

    paths = set(yaml.safe_load(client_for(ctx["owner"]).get("/api/schema/").content)["paths"])
    routes = ("", "/check", "/{public_id}", "/{public_id}/approve", "/{public_id}/retire",
              "/{public_id}/test")  # fmt: skip
    for route in routes:
        assert f"/api/v1/o/{{org}}/formulas{route}" in paths, route
    results = run_sweep(urlconf=__name__)
    mine = [r for r in results if "formulas" in r.route]
    assert len(mine) == len(routes)
    assert [(r.route, r.problems) for r in mine if r.problems] == []
