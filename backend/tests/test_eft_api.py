"""N-06-T09 — API: a pay run's direct-deposit file, EFT originators, the decoder (permission
``payroll.eft.generate`` / ``payroll.eft.settings``; feature ``payroll.core``).

Acceptance: tenant sweep clean; RBAC — the Payroll role creates and downloads, an employee or HR
user can't, 402 without the Payroll product. Also: summary before and after, create 201 then the
same file back (200, created false), refusals as 409 with the problems, download as an attachment
with checksum and audit, originator CRUD masked with field errors, decode, another
organisation's run 404, OpenAPI paths.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.eft_helpers import ORIGINATOR_VALUES, line_of, originator, posted_run, verified_deposit
from tests.entitlement_helpers import package, subscribe
from tests.payroll_run_helpers import chart_org, payroll_team

pytestmark = pytest.mark.django_db


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    team = payroll_team(org)
    run = posted_run(org, team)
    verified_deposit(
        line_of(run, "Maya").worker, "004", "10001", "9876501", team["dana"], team["omar"]
    )
    row = originator(org, team["dana"])
    base = f"/api/v1/o/{org.public_id}/payroll/runs/{run.public_id}/eft-file"
    return {"org": org, "run": run, "originator": row, "base": base, **team}


def test_summary_then_create_then_same_file_back(ctx: dict[str, Any]) -> None:
    client = browser(ctx["dana"])
    before = client.get(ctx["base"]).json()
    assert before["posted"] and before["count"] == 1 and before["file"] is None
    assert before["originator"] == str(ctx["originator"].public_id)
    assert [r["reason"] for r in before["excluded"]] == ["cheque"]
    made = client.post(ctx["base"], {}, "application/json")  # the default originator
    assert made.status_code == 201, made.content
    body = made.json()
    assert body["created"] and body["file"]["file_creation_number"] == 1
    assert body["file"]["payment_count"] == 1 and body["file"]["status"] == "generated"
    assert body["file"]["total"] == body["total"] and body["next_file_number"] == 2
    again = client.post(
        ctx["base"], {"originator": str(ctx["originator"].public_id)}, "application/json"
    )
    assert again.status_code == 200 and again.json()["created"] is False
    assert again.json()["file"]["id"] == body["file"]["id"]
    remade = client.post(
        ctx["base"], {"regenerate": True, "reason": "Bank rejected it"}, "application/json"
    )
    assert remade.status_code == 201 and remade.json()["file"]["file_creation_number"] == 2


def test_refusals_are_409_with_problems(ctx: dict[str, Any]) -> None:
    client = browser(ctx["dana"])
    no_reason = client.post(ctx["base"], {}, "application/json")
    assert no_reason.status_code == 201
    refused = client.post(ctx["base"], {"regenerate": True}, "application/json")
    assert refused.status_code == 409 and refused.json()["code"] == "eft.payroll.reason_required"
    omar = line_of(ctx["run"], "Omar").worker
    from numo9.people import pii

    with org_context(ctx["org"]):
        pii.set_bank(omar, "003", "20002", "1234567")
        omar.pay_method = "direct_deposit"
        omar.save()
    blocked = client.post(ctx["base"], {"regenerate": True, "reason": "x"}, "application/json")
    assert blocked.status_code == 409
    body = blocked.json()
    assert body["code"] == "eft.payroll.bank_not_verified" and "Omar Haddad" in body["detail"]
    assert body["problems"][0]["reason_label"] == "Bank details not verified"
    unknown = client.post(
        ctx["base"], {"originator": "00000000-0000-0000-0000-000000000000"}, "application/json"
    )
    assert unknown.status_code == 404


def test_download_as_an_attachment_counted_and_audited(ctx: dict[str, Any]) -> None:
    client = browser(ctx["dana"])
    missing = client.get(f"{ctx['base']}/download")
    assert missing.status_code == 409 and missing.json()["code"] == "eft.payroll.no_file"
    file_ = client.post(ctx["base"], {}, "application/json").json()["file"]
    response = client.get(f"{ctx['base']}/download")
    assert response.status_code == 200
    assert response["Content-Disposition"] == f'attachment; filename="{file_["file_name"]}"'
    assert response["X-Content-SHA256"] == file_["sha256"]
    assert response["Cache-Control"] == "no-store"
    content = response.content
    assert len(content) == 3 * 1466 and content.startswith(b"A000000001MPS0012345")
    import hashlib

    assert hashlib.sha256(content).hexdigest() == file_["sha256"]
    with org_context(ctx["org"]):
        assert AuditEvent.objects.filter(action="eft.file.downloaded").count() == 1
    assert client.get(ctx["base"]).json()["file"]["download_count"] == 1


def test_rbac(ctx: dict[str, Any]) -> None:
    employee = User.objects.create_user("clerk@mapleandpine.ca", name="Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=employee, role="employee")
    hr = User.objects.create_user("hr@mapleandpine.ca", name="HR person")
    OrganisationMember.objects.create(organisation=ctx["org"], user=hr, role="hr")
    for person in (employee, hr):
        client = browser(person)
        assert client.post(ctx["base"], {}, "application/json").status_code == 403
        assert client.get(f"{ctx['base']}/download").status_code == 403
        assert (
            client.post(
                f"/api/v1/o/{ctx['org'].public_id}/eft/originators", {}, "application/json"
            ).status_code
            == 403
        )
    assert browser(employee).get(ctx["base"]).status_code == 403
    owner = browser(ctx["omar"])
    assert owner.post(ctx["base"], {}, "application/json").status_code == 201


def test_402_without_the_payroll_product(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("accounting_only", ["accounting"]))
    client = browser(ctx["omar"])
    read = client.get(ctx["base"])
    assert read.status_code == 402 and read.json()["feature"] == "payroll.core.read"
    write = client.post(ctx["base"], {}, "application/json")
    assert write.status_code == 402 and write.json()["feature"] == "payroll.core.write"


def test_originator_crud_masked(ctx: dict[str, Any]) -> None:
    client = browser(ctx["omar"])
    url = f"/api/v1/o/{ctx['org'].public_id}/eft/originators"
    listed = client.get(url, {"purpose": "payroll"}).json()["results"]
    assert [o["name"] for o in listed] == ["RBC payroll"]
    assert listed[0]["originator_id"] == "•••• 2345" and listed[0]["return_account"] == "•••• 0001"
    values = {**ORIGINATOR_VALUES, "name": "TD payroll", "institution": "004", "is_default": False}
    created = client.post(url, values, "application/json")
    assert created.status_code == 201 and created.json()["institution"] == "004"
    assert "MPS0012345" not in created.content.decode()
    detail = f"{url}/{created.json()['id']}"
    bad = client.patch(detail, {"data_centre": "31", "short_name": ""}, "application/json")
    assert bad.status_code == 400
    assert bad.json()["codes"] == {
        "data_centre": ["eft.originator.data_centre"],
        "short_name": ["eft.originator.short_name"],
    }
    changed = client.patch(detail, {"long_name": "Maple and Pine"}, "application/json")
    assert changed.status_code == 200 and changed.json()["long_name"] == "Maple and Pine"
    assert client.get(detail).json()["name"] == "TD payroll"
    assert client.delete(detail).status_code == 204
    assert client.get(detail).status_code == 404
    dana = browser(ctx["dana"])  # Payroll role: payroll.eft.settings by the module rule
    assert dana.get(url).status_code == 200


def test_decode(ctx: dict[str, Any]) -> None:
    from tests.test_eft_cpa005 import payroll_three

    url = f"/api/v1/o/{ctx['org'].public_id}/eft/decode"
    client = browser(ctx["dana"])
    with org_context(ctx["org"]):
        events = AuditEvent.objects.count()
    body = client.post(url, {"content": payroll_three().decode("ascii")}, "application/json").json()
    assert body["valid"] and [r["type"] for r in body["records"]] == ["A", "C", "Z"]
    assert body["totals"]["credit_count"] == 3
    broken = client.post(url, {"content": "A000000001"}, "application/json").json()
    assert not broken["valid"] and broken["problems"]
    with org_context(ctx["org"]):
        assert AuditEvent.objects.count() == events  # nothing stored or logged


def test_another_organisations_run_is_not_found(ctx: dict[str, Any]) -> None:
    other = chart_org("Other Ltd.")
    stranger = User.objects.create_user("owner@other.ca", name="Other owner")
    OrganisationMember.objects.create(organisation=other, user=stranger, role="owner")
    url = f"/api/v1/o/{other.public_id}/payroll/runs/{ctx['run'].public_id}/eft-file"
    client = browser(stranger)
    assert client.get(url).status_code == 404
    assert client.post(url, {}, "application/json").status_code == 404
    foreign = f"/api/v1/o/{other.public_id}/eft/originators/{ctx['originator'].public_id}"
    assert client.get(foreign).status_code == 404


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.eft_sweep_urls")
    assert len(results) == 5  # eft-file, download, originators, originator detail, decode
    assert [r.problems for r in results if not r.ok] == []


def test_openapi_documents_the_routes(ctx: dict[str, Any]) -> None:
    paths = browser(ctx["omar"]).get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "/api/v1/o/{org}/payroll/runs/{public_id}/eft-file",
        "/api/v1/o/{org}/payroll/runs/{public_id}/eft-file/download",
        "/api/v1/o/{org}/eft/originators",
        "/api/v1/o/{org}/eft/originators/{public_id}",
        "/api/v1/o/{org}/eft/decode",
    ):
        assert route in paths
