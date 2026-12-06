"""N-05-T08 — APIs /payroll/runs/{id}/stubs, /payroll/stubs/{id}(/pdf), /payroll/runs/{id}/tieout,
/payroll/reports/register (permissions, feature payroll.core, tenant sweep).

Acceptance: the tenant sweep is clean; employees have no access here (their scope is M-06
self-service, which reads ``stubs.current_stubs``). Also: the run's stubs with the batch and the
tie-out, start a generation (409 before posting), retry failed stubs, a stub's figures and
versions, the signed PDF URL (409 while pending), the tie-out rerun, the register with its runs
and tie-outs and its exports, the result card links now available, 402 without Payroll, 403 for
the Employee and HR roles, another organisation's ids 404, the OpenAPI paths.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.payroll import stubs as service
from numo9.payroll.models import PayStub
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.payroll_run_helpers import payroll_team
from tests.payroll_stub_helpers import MAYA, add_line, approve_run, new_run, posted, stub_org
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db
DEC_11 = dt.date(2026, 12, 11)


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx(s3: str) -> dict[str, Any]:
    org = stub_org()
    team = payroll_team(org)
    pay_run = new_run(org, DEC_11, run_type="correction")
    add_line(pay_run, worker(org, status="active"), MAYA)
    add_line(pay_run, worker(org, legal_first_name="Luc", email="l@x.ca"), MAYA)
    pay_run = posted(pay_run, team)
    base = f"/api/v1/o/{org.public_id}/payroll"
    return {"org": org, "run": pay_run, "base": base, "team": team, **team}


def member(org: Organisation, role: str) -> User:
    user = User.objects.create_user(f"{role}@mapleandpine.ca", name=role.title())
    OrganisationMember.objects.create(organisation=org, user=user, role=role)
    return user


def test_run_stubs_generate_detail_and_pdf(ctx: dict[str, Any]) -> None:
    client = browser(ctx["dana"])
    url = f"{ctx['base']}/runs/{ctx['run'].public_id}/stubs"
    empty = client.get(url).json()
    assert empty["batch"] is None and empty["stubs"] == [] and empty["can"]["generate"]
    assert empty["run"]["posted"] and empty["run"]["journal"]["number"]
    started = client.post(url, {}, "application/json")
    assert started.status_code == 202
    batch = started.json()["batch"]
    assert (batch["kind"], batch["status"], batch["total"]) == ("initial", "queued", 2)
    with org_context(ctx["org"]):
        service.dispatch(ctx["run"].stub_batches.get())  # what the job does
    body = client.get(url).json()
    assert body["batch"]["status"] == "done" and body["batch"]["ready"] == 2
    assert sorted(s["worker"]["name"] for s in body["stubs"]) == ["Luc Chen", "Maya Chen"]
    first = body["stubs"][0]
    assert first["net"] == "1892.57" and first["version"] == 1 and first["status"] == "ready"
    detail = client.get(f"{ctx['base']}/stubs/{first['id']}").json()
    assert detail["data"]["totals"]["net"] == "1892.57"
    assert detail["run"]["journal"]["number"] == ctx["run"].journal.number
    assert [h["version"] for h in detail["history"]] == [1] and detail["can"]["reissue"]
    pdf = client.get(f"{ctx['base']}/stubs/{first['id']}/pdf", {"download": "1"}).json()
    assert pdf["url"].startswith("http") and pdf["name"].endswith("-v1.pdf")
    assert "attachment" in pdf["url"]
    assert body["tieout"] is None or body["tieout"]["status"] == "ok"


def test_refusals_and_retry(ctx: dict[str, Any]) -> None:
    client = browser(ctx["dana"])
    draft = new_run(ctx["org"], dt.date(2026, 12, 18))
    add_line(draft, worker(ctx["org"], email="z@x.ca"), MAYA)
    approve_run(draft, ctx["team"])
    refused = client.post(f"{ctx['base']}/runs/{draft.public_id}/stubs", {}, "application/json")
    assert refused.status_code == 409 and refused.json()["code"] == "payroll.stubs.not_posted"
    tie = client.post(f"{ctx['base']}/runs/{draft.public_id}/tieout")
    assert tie.status_code == 409 and tie.json()["code"] == "payroll.tieout.not_posted"
    url = f"{ctx['base']}/runs/{ctx['run'].public_id}/stubs"
    nothing = client.post(url, {"retry": True}, "application/json")
    assert nothing.json()["code"] == "payroll.stubs.nothing_to_retry"
    batch = service.prepare(ctx["run"], ctx["dana"])
    with org_context(ctx["org"]):
        stub = PayStub.objects.filter(batch=batch).first()
    assert stub is not None
    pending = client.get(f"{ctx['base']}/stubs/{stub.public_id}/pdf")
    assert pending.status_code == 409 and pending.json()["code"] == "payroll.stubs.not_ready"
    with org_context(ctx["org"]):
        PayStub.objects.filter(pk=stub.pk).update(status="failed", error="boom")
        type(batch).objects.filter(pk=batch.pk).update(failed=1, status="partial")
    retried = client.post(url, {"retry": True}, "application/json")
    assert retried.status_code == 202
    with org_context(ctx["org"]):
        assert PayStub.objects.get(pk=stub.pk).status == "pending"


def test_tieout_rerun_and_register(ctx: dict[str, Any]) -> None:
    client = browser(ctx["dana"])
    tie = client.post(f"{ctx['base']}/runs/{ctx['run'].public_id}/tieout")
    assert tie.status_code == 200 and tie.json()["status"] == "ok"
    assert tie.json()["checked_by"] == "Dana Lee"
    body = client.get(f"{ctx['base']}/reports/register", {"run": ctx["run"].number}).json()
    assert body["report"] == "payroll_register" and body["totals"][0]["values"][-2] == "3785.14"
    assert [r["number"] for r in body["runs"]] == [ctx["run"].number]
    assert body["runs"][0]["tieout"]["status"] == "ok"
    ranged = client.get(
        f"{ctx['base']}/reports/register", {"date_from": "2026-12-01", "date_to": "2026-12-31"}
    )
    assert ranged.status_code == 200
    bad = client.get(f"{ctx['base']}/reports/register")
    assert bad.status_code == 400 and bad.json()["code"] == "reports.param.required"
    csv = client.get(f"{ctx['base']}/reports/register", {"run": ctx["run"].number, "file": "csv"})
    assert csv.status_code == 200 and b"1892.57" in csv.content
    assert (
        client.get(
            f"{ctx['base']}/reports/register", {"run": ctx["run"].number, "file": "doc"}
        ).status_code
        == 400
    )


def test_result_card_links_are_available_after_posting(ctx: dict[str, Any]) -> None:
    body = browser(ctx["dana"]).get(f"{ctx['base']}/runs/{ctx['run'].public_id}").json()
    links = {link["key"]: link for link in body["links"]}
    org, run = ctx["org"].public_id, ctx["run"]
    assert links["register"] == {
        "key": "register",
        "available": True,
        "available_after": None,
        "href": f"/o/{org}/payroll/register?run={run.number}",
    }
    assert links["stubs"]["available"] and links["stubs"]["href"] == (
        f"/o/{org}/payroll/runs/{run.public_id}/stubs"
    )


def test_permissions_feature_and_other_organisations(ctx: dict[str, Any]) -> None:
    run_url = f"{ctx['base']}/runs/{ctx['run'].public_id}/stubs"
    register = f"{ctx['base']}/reports/register"
    for role in ("employee", "hr"):
        user = member(ctx["org"], role)
        assert browser(user).get(run_url).status_code == 403
        assert browser(user).get(register, {"run": ctx["run"].number}).status_code == 403
    other = stub_org("Other Co.")
    stranger = User.objects.create_user("payroll@other.ca", name="Pat Other")
    OrganisationMember.objects.create(organisation=other, user=stranger, role="payroll")
    assert (
        browser(stranger)
        .get(f"/api/v1/o/{other.public_id}/payroll/runs/{ctx['run'].public_id}/stubs")
        .status_code
        == 404
    )
    subscribe(ctx["org"], package("accounting_only", ["accounting"]))
    denied = browser(ctx["dana"]).get(run_url)
    assert denied.status_code == 402 and denied.json()["feature"] == "payroll.core.read"
    write = browser(ctx["dana"]).post(run_url, {}, "application/json")
    assert write.status_code == 402 and write.json()["feature"] == "payroll.core.write"


def test_tenant_sweep_and_openapi(ctx: dict[str, Any]) -> None:
    results = run_sweep(urlconf="tests.payroll_sweep_urls")
    routes = {r.route for r in results}
    for route in ("/stubs", "/tieout", "stubs/<uuid:public_id>", "reports/register"):
        assert any(route in r for r in routes), route
    assert [r.problems for r in results if not r.ok] == []
    paths = browser(ctx["omar"]).get("/api/schema/", {"format": "json"}).json()["paths"]
    for path in (
        "/api/v1/o/{org}/payroll/runs/{public_id}/stubs",
        "/api/v1/o/{org}/payroll/runs/{public_id}/tieout",
        "/api/v1/o/{org}/payroll/stubs/{public_id}",
        "/api/v1/o/{org}/payroll/stubs/{public_id}/pdf",
        "/api/v1/o/{org}/payroll/reports/register",
    ):
        assert path in paths, path
