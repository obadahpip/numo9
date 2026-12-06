"""N-09-T08 — APIs ``/payroll/roe/`` (feature keys ``payroll.core.read`` / ``.write`` — the
``payroll.yearend`` key isn't in the catalogue on this branch; permissions ``payroll.roe.view`` /
``.manage`` / ``.generate``).

Acceptance: sweep (tenant sweep of every ROE route clean). Also: prefill from the worker (dates,
occupation from the primary position, pay-period type from the pay schedule, language, contact);
create → detail with blocks, employer / employee blocks (SIN masked), validation per block and
what the person may do; PATCH a draft; 15C replaced with 15B following the data count; 17 / 19
lines; ready refused with the validation then accepted; submit with serial; amend → 201 draft
with block 2; editing a ready ROE refused; summary PDF; XML export (one and bulk) with the
export permission only, 400 roe.incomplete with the validation; reference data; delete a draft;
402 without the Payroll product; 403 without the permission; another organisation's ROE 404;
OpenAPI.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.payroll_run_helpers import payroll_team
from tests.people_helpers import SIN_A, department, position
from tests.roe_helpers import make_roe, roe_org, roe_worker

pytestmark = pytest.mark.django_db
D = dt.date


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = roe_org()
    team = payroll_team(org)
    base = f"/api/v1/o/{org.public_id}/payroll/roe/"
    return {"org": org, "base": base, **team}


def test_tenant_sweep() -> None:
    """Acceptance: every ROE route answers 404 to another organisation."""
    results = run_sweep("tests.roe_sweep_urls")
    problems = [p for r in results for p in r.problems]
    assert len(results) == 13
    assert problems == []


def test_prefill_and_create(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    worker = roe_worker(
        org, termination_date=D(2026, 11, 13), employee_number="E-0042", language="fr-ca"
    )
    dept = department(org, "WH", "Warehouse")
    pos = position(org, "Warehouse associate", dept)
    from numo9.people.models import WorkerAssignment

    with org_context(org):
        WorkerAssignment.objects.create(
            organisation=org, worker=worker, position=pos, effective_from=D(2026, 1, 5)
        )
    client = browser(ctx["dana"])
    response = client.get(f"{ctx['base']}prefill", {"worker": str(worker.public_id)})
    assert response.status_code == 200
    body = response.json()
    assert body["values"] == {
        "payroll_reference": "E-0042",
        "first_day_worked": "2026-01-05",
        "last_day_paid": "2026-11-13",
        "final_pay_period_end": "2026-11-13",
        "occupation": "Warehouse associate",
        "language": "F",
        "contact_name": "Dana Lee",
        "contact_phone": "416 555 0100",
    }
    assert body["sources"]["occupation"] == "position"
    assert body["payroll_history"] is False

    # No pay schedule: block 6 must be entered.
    refused = client.post(
        ctx["base"],
        {"worker": str(worker.public_id), "reason": "A00"},
        content_type="application/json",
    )
    assert refused.status_code == 400
    assert "pay_period_type" in refused.json()

    created = client.post(
        ctx["base"],
        {
            "worker": str(worker.public_id),
            "reason": "A00",
            "pay_period_type": "B",
            "final_pay_period_end": "2026-11-20",
            "contact_phone": "416 555 0142",
        },
        content_type="application/json",
    )
    assert created.status_code == 201, created.json()
    roe = created.json()
    assert roe["status"] == "draft" and roe["due_on"] == "2026-11-25"
    assert roe["fields"]["occupation"] == "Warehouse associate"
    assert roe["employee"]["sin"] == "*** *** 286"
    assert SIN_A not in created.content.decode()
    assert roe["employer"]["rp_number"] == "123456782 RP 0001"
    assert roe["rule"] == {
        "hours_periods": 27,
        "earnings_periods": 27,
        "total_earnings_periods": 14,
    }
    assert roe["validation"]["valid"] is False
    assert roe["validation"]["blocks"]["15C"]["status"] == "error"
    assert roe["can"]["edit"] and roe["can"]["ready"] and not roe["can"]["submit"]


def test_edit_ready_submit_amend(ctx: dict[str, Any]) -> None:
    roe = make_roe(ctx["org"], periods=None, insurable_earnings=None)
    client = browser(ctx["dana"])
    url = f"{ctx['base']}{roe.public_id}"

    refused = client.post(f"{url}/ready")
    assert refused.status_code == 400
    body = refused.json()
    assert body["code"] == "roe.incomplete"
    assert body["validation"][str(roe.public_id)]["blocks"]["15C"]["status"] == "error"

    periods = [{"period_number": n, "amount": "2000.00"} for n in range(1, 15)]
    periods[2]["amount"] = "0.00"  # a period without earnings
    response = client.put(
        f"{url}/pay-periods", {"pay_periods": periods}, content_type="application/json"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["fields"]["insurable_earnings"] == "26000.00"  # Σ of 14 (bi-weekly 15B count)
    assert len(body["pay_periods"]) == 14
    assert body["validation"]["valid"] is True

    lines = [
        {"block": "17A", "code": "2", "amount": "800.00"},
        {"block": "17B", "start_date": "2026-12-25", "amount": "160.00", "code": "x"},
        {
            "block": "19",
            "code": "PSL01",
            "start_date": "2026-11-16",
            "amount": "300",
            "period": "week",
        },
    ]
    response = client.put(f"{url}/payments", {"payments": lines}, content_type="application/json")
    assert response.status_code == 200, response.json()
    assert [(p["block"], p["code"]) for p in response.json()["payments"]] == [
        ("17A", "2"),
        ("17B", ""),
        ("19", "PSL01"),
    ]
    bad = client.put(
        f"{url}/payments",
        {"payments": [{"block": "17C", "code": "ZZZ", "amount": "1"}]},
        content_type="application/json",
    )
    assert bad.status_code == 400
    assert bad.json()["code"] == ["ZZZ isn't a block 17C code."]

    patched = client.patch(url, {"comments": "Seasonal layoff"}, content_type="application/json")
    assert patched.status_code == 200 and patched.json()["fields"]["comments"] == "Seasonal layoff"
    recall = client.patch(
        url, {"recall_code": "Y", "recall_date": "2027-03-01"}, content_type="application/json"
    )
    assert recall.status_code == 200
    dates = client.patch(url, {"last_day_paid": "2026-12-31"}, content_type="application/json")
    assert dates.status_code == 400  # after block 12 (database order check through clean)

    ready = client.post(f"{url}/ready")
    assert ready.status_code == 200 and ready.json()["status"] == "ready"
    assert client.patch(url, {"comments": "x"}, content_type="application/json").status_code == 400

    wrong = client.post(f"{url}/submit", {"serial_number": "X1"}, content_type="application/json")
    assert wrong.status_code == 400
    assert "W or M followed by 8 digits" in wrong.json()["serial_number"][0]
    submitted = client.post(
        f"{url}/submit", {"serial_number": "W12345678"}, content_type="application/json"
    )
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "submitted"
    assert submitted.json()["can"]["amend"] is True

    amended = client.post(f"{url}/amend")
    assert amended.status_code == 201
    copy = amended.json()
    assert copy["status"] == "draft"
    assert copy["amends"]["serial_number"] == "W12345678"
    assert copy["fields"]["comments"] == "Seasonal layoff"
    assert client.get(url).json()["amendment"] == {"id": copy["id"]}
    again = client.post(f"{url}/amend")
    assert again.status_code == 400


def test_exports_and_summary(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    roe = make_roe(org)
    incomplete = make_roe(org, periods=None, insurable_earnings=None)
    dana = browser(ctx["dana"])

    pdf = dana.get(f"{ctx['base']}{roe.public_id}/summary.pdf")
    assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")

    xml = dana.get(f"{ctx['base']}{roe.public_id}/export.xml")
    assert xml.status_code == 200 and xml["Content-Type"] == "application/xml"
    assert xml["Content-Disposition"] == (
        f'attachment; filename="ROE_chen-maya_{dt.date.today().isoformat()}.xml"'
    )
    assert b"<ROEHEADER" in xml.content and SIN_A.encode() in xml.content

    bulk = dana.get(f"{ctx['base']}export.xml", {"ids": f"{roe.public_id},{incomplete.public_id}"})
    assert bulk.status_code == 400
    assert list(bulk.json()["validation"]) == [str(incomplete.public_id)]
    ok = dana.get(f"{ctx['base']}export.xml", {"ids": str(roe.public_id)})
    assert ok.status_code == 200
    assert dana.get(f"{ctx['base']}export.xml", {"ids": "nope"}).status_code == 404

    listing = dana.get(ctx["base"]).json()
    assert {r["id"]: r["errors"] for r in listing["roes"]}[str(incomplete.public_id)] > 0
    assert listing["can"] == {"manage": True, "export": True}
    assert dana.get(ctx["base"], {"status": "nope"}).status_code == 400
    assert len(dana.get(ctx["base"], {"status": "draft"}).json()["roes"]) == 2

    reference = dana.get(f"{ctx['base']}reference").json()
    assert len(reference["reasons"]) == 30
    assert {r["code"] for r in reference["pay_period_types"]} == set("WBSEMOH")
    assert [s["key"] for s in reference["sections"]][0] == "identification"

    assert dana.delete(f"{ctx['base']}{incomplete.public_id}").status_code == 204
    assert dana.get(f"{ctx['base']}{incomplete.public_id}").status_code == 404


def test_permissions_feature_and_other_org(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    roe = make_roe(org)
    hr = User.objects.create_user("hr@mapleandpine.ca", name="Hana HR")
    OrganisationMember.objects.create(organisation=org, user=hr, role="hr")
    assert browser(hr).get(ctx["base"]).status_code == 403

    other = roe_org("Other Co.")
    stranger = User.objects.create_user("payroll@other.ca", name="Pat Other")
    OrganisationMember.objects.create(organisation=other, user=stranger, role="payroll")
    foreign = browser(stranger).get(f"/api/v1/o/{other.public_id}/payroll/roe/{roe.public_id}")
    assert foreign.status_code == 404

    unpaid = roe_org("No Payroll Co.")
    subscribe(unpaid, package("accounting_only", ["accounting"]))
    member = User.objects.create_user("payroll@unpaid.ca", name="Uma Unpaid")
    OrganisationMember.objects.create(organisation=unpaid, user=member, role="payroll")
    response = browser(member).get(f"/api/v1/o/{unpaid.public_id}/payroll/roe/")
    assert response.status_code == 402


def test_openapi_documents_the_routes(ctx: dict[str, Any]) -> None:
    paths = browser(ctx["omar"]).get("/api/schema/", {"format": "json"}).json()["paths"]
    base = "/api/v1/o/{org}/payroll/roe/"
    routes = [p for p in paths if p.startswith(base)]
    assert len(routes) == 13
    for route in ("", "prefill", "reference", "{public_id}", "{public_id}/submit"):
        assert f"{base}{route}" in paths
    assert paths[f"{base}{{public_id}}/submit"]["post"]["operationId"] == "payroll_roe_submit"
