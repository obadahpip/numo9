"""N-03-T12 — APIs ``/payroll/item-types/``, ``/payroll/workers/{id}/pay-items/`` (+ box codes,
employer rates, automobile calculator), feature ``payroll.core``, permissions declared.

Acceptance (integration + sweep): the tenant sweep passes for every new route. Also: system types
seeded on first list with flags and reporting, a custom type created and refused with the
field's cause, system types locked and not archived, the box / code picker in English and
French, employer rates, an employee's pay items with status, PATCH and archive, the automobile
calculator, 402 without Payroll, 403 without the permission, OpenAPI.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.tenancy.models import OrganisationMember
from tests.entitlement_helpers import package, subscribe
from tests.payroll_run_helpers import chart_org, payroll_team
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db


def browser(user: User, language: str = "en-ca") -> Client:
    client = Client(HTTP_ACCEPT_LANGUAGE=language)
    client.force_login(user)
    return client


def call(client: Client, verb: str, url: str, data: Any = None) -> Any:
    return getattr(client, verb)(url, data or {}, "application/json")


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    team = payroll_team(org)
    base = f"/api/v1/o/{org.public_id}/payroll"
    return {"org": org, "base": base, **team}


def test_item_types_listed_with_treatment_and_reporting(ctx: dict[str, Any]) -> None:
    body = browser(ctx["dana"]).get(f"{ctx['base']}/item-types").json()["results"]
    by_code = {t["code"]: t for t in body}
    life = by_code["group_term_life"]
    assert life["is_system"] and life["kind"] == "benefit" and life["category"] == "taxable_benefit"
    assert life["flags"]["pensionable"] and not life["flags"]["insurable"]
    assert life["reporting"] == [
        {"slip": "T4", "code": "14"},
        {"slip": "T4", "code": "40"},
        {"slip": "RL1", "code": "A"},
        {"slip": "RL1", "code": "L"},
    ]
    assert "t4_code" in life["locked"]
    deductions = browser(ctx["dana"]).get(f"{ctx['base']}/item-types?category=pre_tax_deduction")
    assert {t["code"] for t in deductions.json()["results"]} == {"rrsp", "union_dues"}
    found = browser(ctx["dana"]).get(f"{ctx['base']}/item-types?q=34").json()["results"]
    assert [t["code"] for t in found] == ["automobile"]


def test_custom_type_created_refused_and_archived(ctx: dict[str, Any]) -> None:
    client = browser(ctx["dana"])
    bad = call(
        client,
        "post",
        f"{ctx['base']}/item-types",
        {"code": "mileage", "name": "Mileage", "category": "reimbursement", "t4_code": "40",
         "flags": {"taxable_federal": True}},
    )  # fmt: skip
    assert bad.status_code == 400 and "category" in bad.json() and "not_reported" in bad.json()
    made = call(
        client,
        "post",
        f"{ctx['base']}/item-types",
        {"code": "mileage", "name": "Mileage", "category": "reimbursement", "not_reported": True},
    )
    assert made.status_code == 201, made.content
    body = made.json()
    assert body["kind"] == "reimbursement" and body["reporting"] == [] and not body["is_system"]
    renamed = call(client, "patch", f"{ctx['base']}/item-types/{body['id']}", {"name": "Km"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "Km"
    assert client.delete(f"{ctx['base']}/item-types/{body['id']}").status_code == 204
    assert client.get(f"{ctx['base']}/item-types/{body['id']}").status_code == 404


def test_system_types_locked_and_not_archived(ctx: dict[str, Any]) -> None:
    client = browser(ctx["dana"])
    types = {t["code"]: t for t in client.get(f"{ctx['base']}/item-types").json()["results"]}
    url = f"{ctx['base']}/item-types/{types['housing']['id']}"
    locked = call(client, "patch", url, {"t4_code": "40"})
    assert locked.status_code == 400 and "t4_code" in locked.json()
    assert call(client, "patch", url, {"name": "Staff housing"}).status_code == 200
    refused = client.delete(url)
    assert refused.status_code == 409 and refused.json()["code"] == "payroll.item_type.system"


def test_box_code_picker_in_both_languages(ctx: dict[str, Any]) -> None:
    rows = browser(ctx["dana"]).get(f"{ctx['base']}/box-codes?q=lodging&slip=T4").json()
    assert rows["results"][0] == {
        "slip": "T4",
        "kind": "code",
        "code": "30",
        "title": "Board and lodging",
        "description": "Housing, rent-free or low-rent lodging, meals provided.",
        "included_in": "14",
    }
    ctx["dana"].locale = "fr-ca"
    ctx["dana"].save(update_fields=["locale"])
    french = browser(ctx["dana"]).get(f"{ctx['base']}/box-codes?q=W&slip=RL1").json()
    assert french["results"][0]["title"] == "Véhicule à moteur"
    bad = browser(ctx["dana"]).get(f"{ctx['base']}/box-codes?slip=T5")
    assert bad.status_code == 400 and bad.json()["code"] == "payroll.box_code.slip"


def test_employer_rates(ctx: dict[str, Any]) -> None:
    client = browser(ctx["dana"])
    rates = client.get(f"{ctx['base']}/employer-rates").json()["results"]
    assert [(r["item_type_code"], r["jurisdiction"], r["rate"]) for r in rates] == [
        ("eht", "ON", "0.019500")
    ]
    types = {t["code"]: t for t in client.get(f"{ctx['base']}/item-types").json()["results"]}
    made = call(
        client,
        "post",
        f"{ctx['base']}/employer-rates",
        {"item_type": types["workers_comp"]["id"], "jurisdiction": "ON", "rate": "0.013",
         "max_assessable": "117000", "effective_from": "2026-01-01", "source": "WSIB 2026"},
    )  # fmt: skip
    assert made.status_code == 201, made.content
    assert made.json()["source"] == "WSIB 2026"
    rate_url = f"{ctx['base']}/employer-rates/{made.json()['id']}"
    assert call(client, "patch", rate_url, {"confirmed": True}).json()["confirmed"] is True
    assert client.delete(rate_url).status_code == 204


def test_worker_pay_items(ctx: dict[str, Any]) -> None:
    client = browser(ctx["dana"])
    maya = worker(ctx["org"], status="active")
    types = {t["code"]: t for t in client.get(f"{ctx['base']}/item-types").json()["results"]}
    url = f"{ctx['base']}/workers/{maya.public_id}/pay-items"
    missing = call(client, "post", url, {"item_type": types["union_dues"]["id"]})
    assert missing.status_code == 400 and "effective_from" in missing.json()
    refused = call(
        client,
        "post",
        url,
        {"item_type": types["union_dues"]["id"], "effective_from": "2026-01-01"},
    )
    assert refused.status_code == 400 and "amount" in refused.json()
    made = call(
        client,
        "post",
        url,
        {"item_type": types["union_dues"]["id"], "effective_from": "2026-01-01", "amount": "22.50"},
    )
    assert made.status_code == 201, made.content
    body = made.json()
    assert body["status"] == "current" and body["amount"] == "22.50"
    assert body["item_type"]["code"] == "union_dues"
    car = call(
        client,
        "post",
        url,
        {"item_type": types["automobile"]["id"], "effective_from": "2027-01-01",
         "inputs": {"cost": "36000", "days_available": 365}, "amount": "296.89"},
    )  # fmt: skip
    assert car.status_code == 201 and car.json()["inputs"]["days_available"] == 365
    listed = client.get(f"{url}?date=2026-12-01").json()["results"]
    assert [(r["item_type"]["code"], r["status"]) for r in listed] == [
        ("union_dues", "current"),
        ("automobile", "scheduled"),
    ]
    item_url = f"{url}/{body['id']}"
    ended = call(client, "patch", item_url, {"effective_to": "2026-06-30"})
    assert ended.status_code == 200 and ended.json()["status"] == "ended"
    assert client.delete(item_url).status_code == 204
    assert client.get(item_url).status_code == 404


def test_automobile_calculator(ctx: dict[str, Any]) -> None:
    import io

    from django.core.management import call_command

    from numo9.payroll.constants import clear_cache

    clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    client = browser(ctx["dana"])
    body = call(
        client,
        "post",
        f"{ctx['base']}/automobile-benefit",
        {"pay_date": "2026-12-11", "cost": "36000", "days_available": 365,
         "personal_km": 10000, "total_km": 30000, "periods_per_year": 26},
    )  # fmt: skip
    assert body.status_code == 200, body.content
    assert body.json()["total"] == "7719.14" and body.json()["per_pay"] == "296.89"
    assert body.json()["edition"] == "T4127 July 2026"
    bad = call(client, "post", f"{ctx['base']}/automobile-benefit", {"cost": "abc"})
    assert bad.status_code == 400 and "cost" in bad.json()


def test_402_and_403(ctx: dict[str, Any]) -> None:
    clerk = User.objects.create_user("clerk@mapleandpine.ca", name="Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="employee")
    assert browser(clerk).get(f"{ctx['base']}/item-types").status_code == 403
    hr = User.objects.create_user("hr@mapleandpine.ca", name="HR person")
    OrganisationMember.objects.create(organisation=ctx["org"], user=hr, role="hr")
    maya = worker(ctx["org"], status="active")
    assert (
        call(
            browser(hr), "post", f"{ctx['base']}/workers/{maya.public_id}/pay-items", {}
        ).status_code
        == 403
    )
    subscribe(ctx["org"], package("accounting_only", ["accounting"]))
    read = browser(ctx["omar"]).get(f"{ctx['base']}/item-types")
    assert read.status_code == 402 and read.json()["feature"] == "payroll.core.read"
    write = call(browser(ctx["omar"]), "post", f"{ctx['base']}/item-types", {})
    assert write.status_code == 402 and write.json()["feature"] == "payroll.core.write"


def test_openapi_documents_the_routes(ctx: dict[str, Any]) -> None:
    paths = browser(ctx["omar"]).get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "item-types",
        "item-types/{public_id}",
        "box-codes",
        "employer-rates",
        "employer-rates/{public_id}",
        "workers/{worker_public_id}/pay-items",
        "workers/{worker_public_id}/pay-items/{public_id}",
        "automobile-benefit",
    ):
        assert f"/api/v1/o/{{org}}/payroll/{route}" in paths, route
