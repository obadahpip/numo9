"""K-10-T06 — API /api/v1/o/<org>/reports/adjusted-tb + /proposed-adjustments.

Acceptance: the tenant sweep passes over every route (another organisation's adjustment is a 404
on every verb). Also: the adjusted trial balance (rows, chips, ten columns, totals, book and
period parameters, default financial year); drafting, listing with a status filter, reading,
replacing and discarding adjustments (number kept); problems listed on a draft; post selected
(posted / submitted / refused) and the state awaiting_approval; 409 for an adjustment that can't
change; 400 for bad input; permissions (403) and the 402 naming Accounting; the OpenAPI schema.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from rest_framework.test import APIClient

from numo9.accounts.models import User
from numo9.orgsettings.service import get_settings
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.adjustment_helpers import chart, teardown_postings
from tests.entitlement_helpers import package, subscribe
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db
D = Decimal


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Refined Interiors Inc.")
    who = people(org)
    with org_context(org):
        acc = chart(org)
        teardown_postings(acc)
    base = f"/api/v1/o/{org.public_id}/reports"
    return {
        "org": org,
        "client": browser(who["owner"]),
        "adviser_client": browser(who["adviser"]),
        "tb": f"{base}/adjusted-tb",
        "base": f"{base}/proposed-adjustments",
        "acc": {k: str(v.public_id) for k, v in acc.items()},
        **who,
    }


def call(client: Client, method: str, url: str, data: Any = None, **query: Any) -> Any:
    if method == "get":
        return client.get(url, query)
    return getattr(client, method)(url, data or {}, content_type="application/json")


def body(ctx: dict[str, Any], *lines: tuple[str, str, str], **fields: Any) -> dict[str, Any]:
    return {
        "date": "2026-12-31",
        "description": "Adjustment",
        "lines": [
            {"account": ctx["acc"][key], "debit": debit or "0", "credit": credit or "0"}
            for key, debit, credit in lines
        ],
        **fields,
    }


def drafted(ctx: dict[str, Any], *lines: tuple[str, str, str], **fields: Any) -> dict[str, Any]:
    response = call(ctx["client"], "post", ctx["base"], body(ctx, *lines, **fields))
    assert response.status_code == 201, response.content
    created: dict[str, Any] = response.json()
    return created


RECLASS = (("petty", "994.17", ""), ("shareholder", "", "994.17"))
PREPAID = (("prepaid", "120.00", ""), ("fees", "", "120.00"))


def test_adjusted_tb(ctx: dict[str, Any]) -> None:
    drafted(ctx, *RECLASS, journal_type="reclass")
    drafted(ctx, *PREPAID)
    data = call(ctx["client"], "get", ctx["tb"], date_from="2026-01-01", date_to="2026-12-31")
    assert data.status_code == 200
    tb = data.json()
    assert (tb["book"], tb["date_from"], tb["date_to"]) == (
        "accounting",
        "2026-01-01",
        "2026-12-31",
    )
    assert [r["account"]["code"] for r in tb["rows"]] == [
        "1000",
        "1400",
        "2400",
        "5515",
        "5590",
        "5920",
    ]
    petty = tb["rows"][0]
    assert petty["account"]["id"] == ctx["acc"]["petty"]
    assert (petty["closing"], petty["adjustment_debit"], petty["adjusted"]) == (
        "-994.17",
        "994.17",
        "0.00",
    )
    assert petty["values"] == [
        "0.00", "0.00", "0.00", "994.17", "0.00", "994.17", "994.17", "0.00", "0.00", "0.00"
    ]  # fmt: skip
    assert [a["label"] for a in petty["adjustments"]] == ["AJE-1"]
    assert tb["totals"] == [
        "0.00", "0.00", "994.17", "994.17", "994.17", "994.17",
        "1114.17", "1114.17", "994.17", "994.17",
    ]  # fmt: skip
    assert tb["balanced"] is True and tb["difference"] == "0.00"
    assert [a["label"] for a in tb["adjustments"]] == ["AJE-1", "AJE-2"]
    tax = call(ctx["client"], "get", ctx["tb"], book="tax").json()
    assert tax["book"] == "tax" and len(tax["rows"]) == 6


def test_adjusted_tb_defaults_and_bad_parameters(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        settings = get_settings(ctx["org"])
    data = call(ctx["client"], "get", ctx["tb"]).json()
    assert dt.date.fromisoformat(data["date_from"]) <= dt.date.today()
    assert dt.date.fromisoformat(data["date_to"]) >= dt.date.today()
    assert settings is not None
    for query in (
        {"book": "both"},
        {"date_from": "soon"},
        {"date_from": "2026-12-31", "date_to": "2026-01-01"},
    ):
        response = call(ctx["client"], "get", ctx["tb"], **query)
        assert response.status_code == 400 and response.json()["code"] == "reports.param.invalid"


def test_draft_list_get_update_discard(ctx: dict[str, Any]) -> None:
    c, base = ctx["client"], ctx["base"]
    first = drafted(ctx, *PREPAID, description="Prepaid licence")
    assert (first["label"], first["state"], first["book"], first["journal_type"]) == (
        "AJE-1",
        "draft",
        "both",
        "adjusting",
    )
    assert first["problems"] == [] and first["journal"] is None
    assert [(line["account"]["code"], line["debit"]) for line in first["lines"]] == [
        ("1400", "120.00"),
        ("5590", "0.00"),
    ]
    url = f"{base}/{first['id']}"
    assert call(c, "get", url).json()["description"] == "Prepaid licence"
    changed = call(c, "put", url, body(ctx, ("prepaid", "100.00", ""), ("fees", "", "90.00")))
    assert changed.status_code == 200
    assert {p["code"] for p in changed.json()["problems"]} == {"ledger.journal.unbalanced"}
    second = drafted(ctx, *RECLASS)
    gone = call(c, "delete", url)
    assert gone.status_code == 200 and gone.json()["state"] == "discarded"
    assert call(c, "put", url, body(ctx, *PREPAID)).status_code == 409
    assert call(c, "delete", url).json()["code"] == "adjustments.not_draft"
    third = drafted(ctx, *PREPAID)
    assert third["label"] == "AJE-3"  # AJE-1's number stays taken
    listed = call(c, "get", base).json()["results"]
    assert [a["label"] for a in listed] == ["AJE-3", "AJE-2", "AJE-1"]
    drafts = call(c, "get", base, status="draft").json()["results"]
    assert [a["id"] for a in drafts] == [third["id"], second["id"]]
    assert call(c, "get", base, status="maybe").status_code == 400


def test_bad_input(ctx: dict[str, Any]) -> None:
    c, base = ctx["client"], ctx["base"]
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        theirs = chart(other)["prepaid"]
    payload = body(ctx, *PREPAID)
    payload["lines"][0]["account"] = str(theirs.public_id)
    payload["lines"][1]["tax_category"] = "nope"
    response = call(c, "post", base, payload)
    assert response.status_code == 400
    assert set(response.json()["lines"]) == {"0", "1"}
    negative = body(ctx, ("prepaid", "-1.00", ""), ("fees", "", "1.00"))
    assert call(c, "post", base, negative).status_code == 400
    assert call(c, "post", base, body(ctx, *PREPAID, book="neither")).status_code == 400
    assert call(c, "post", base, body(ctx, *PREPAID, journal_type="general")).status_code == 400


def test_post_selected(ctx: dict[str, Any]) -> None:
    c = ctx["client"]
    with org_context(ctx["org"]):
        settings = get_settings(ctx["org"])
        settings.journal_approval_threshold = D("500.00")
        settings.save()
    big = drafted(ctx, *RECLASS, journal_type="reclass")
    small = drafted(ctx, *PREPAID)
    bad = drafted(ctx, ("prepaid", "5.00", ""), ("fees", "", "4.00"))
    response = call(
        c, "post", f"{ctx['base']}/post", {"adjustments": [bad["id"], small["id"], big["id"]]}
    )
    assert response.status_code == 200
    results = response.json()["results"]
    assert [(r["adjustment"]["label"], r["outcome"]) for r in results] == [
        ("AJE-1", "submitted"),
        ("AJE-2", "posted"),
        ("AJE-3", "refused"),
    ]
    assert results[0]["adjustment"]["state"] == "awaiting_approval"
    assert results[0]["adjustment"]["journal"]["status"] == "awaiting_approval"
    assert results[1]["adjustment"]["journal"]["number"].startswith("JE-")
    assert results[2]["problems"][0]["code"] == "ledger.journal.unbalanced"
    waiting = f"{ctx['base']}/{big['id']}"
    edit = call(c, "put", waiting, body(ctx, *RECLASS))
    assert edit.status_code == 409 and edit.json()["code"] == "adjustments.awaiting_approval"
    tb = call(c, "get", ctx["tb"], date_from="2026-01-01", date_to="2026-12-31").json()
    assert [a["label"] for a in tb["adjustments"]] == ["AJE-1", "AJE-3"]
    unknown = call(
        c,
        "post",
        f"{ctx['base']}/post",
        {"adjustments": [str(ctx["org"].public_id)]},  # not an adjustment's id
    )
    assert unknown.status_code == 400
    assert call(c, "post", f"{ctx['base']}/post", {"adjustments": []}).status_code == 400


def test_permissions(ctx: dict[str, Any]) -> None:
    item = drafted(ctx, *PREPAID)
    clerk = User.objects.create_user("clerk@refined.ca", name="Pat Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="sales")
    staff = User.objects.create_user("staff@refined.ca", name="Sam Staff")
    OrganisationMember.objects.create(organisation=ctx["org"], user=staff, role="employee")
    reader, outsider = browser(clerk), browser(staff)
    # sales reads reports (read-only) but doesn't write journals
    assert reader.get(ctx["tb"]).status_code == 200
    assert reader.get(ctx["base"]).status_code == 200
    assert call(reader, "post", ctx["base"], body(ctx, *PREPAID)).status_code == 403
    post = f"{ctx['base']}/post"
    assert call(reader, "post", post, {"adjustments": [item["id"]]}).status_code == 403
    assert call(reader, "delete", f"{ctx['base']}/{item['id']}").status_code == 403
    assert (
        call(reader, "put", f"{ctx['base']}/{item['id']}", body(ctx, *PREPAID)).status_code == 403
    )
    # an employee doesn't run reports
    assert outsider.get(ctx["tb"]).status_code == 403
    assert outsider.get(f"{ctx['base']}/{item['id']}").status_code == 403


def test_without_accounting_the_402_names_accounting(ctx: dict[str, Any]) -> None:
    api = APIClient()
    api.force_authenticate(ctx["owner"])
    package("starter", ["accounting"], "Starter")
    subscribe(ctx["org"], package("tax_only", ["tax"], "Tax only"))
    response = api.get(ctx["tb"])
    assert response.status_code == 402 and response.data["product"] == "accounting"


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.adjustments_sweep_urls")
    assert len(results) == 5
    assert [r.problems for r in results if not r.ok] == []


def test_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    assert "/api/v1/o/{org}/reports/adjusted-tb" in paths
    assert "/api/v1/o/{org}/reports/proposed-adjustments" in paths
    assert "/api/v1/o/{org}/reports/proposed-adjustments/{public_id}" in paths
    assert "post" in paths["/api/v1/o/{org}/reports/proposed-adjustments/post"]
