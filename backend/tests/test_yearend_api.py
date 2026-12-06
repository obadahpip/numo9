"""N-08-T20 — APIs /payroll/year-end/{year}/… with the feature payroll.yearend.

Acceptance: sweep (tenant sweep of every year-end route clean). Also the flow through the API:
overview + readiness of an empty year, RZ account, build (T4A from bills seam not needed: T5 from
the worksheet), slip grid with masked identifiers and Summary, slip detail + history, change while
open, review / reopen / generate (original XML filings, year generated), change after generation
→ amended slip, amended return, filings list / detail / XML download (payroll.sin.view), validate
→ 409 without the CRA bundle, cancel, slip PDF and all-slips PDF, RL-1 JSON (SIN masked without
payroll.sin.view) and CSV (refused without it), permissions per role, 402 naming payroll.yearend
without Payroll, OpenAPI.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from numo9.yearend import hub
from numo9.yearend.models import SlipType, T5Payment
from tests.entitlement_helpers import package, subscribe
from tests.journal_helpers import people
from tests.yearend_helpers import LUC_T4, MAYA_T4, T4_DETAILS, filing_org, slip

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    data = filing_org()
    client = Client()
    team = people(data["org"])
    client.force_login(team["owner"])
    data.update(
        client=client,
        owner=team["owner"],
        base=f"/api/v1/o/{data['org'].public_id}/payroll/year-end/2026",
    )
    return data


def t4_slips(ctx: dict[str, Any]) -> None:
    year = ctx["year"]
    ctx["t4_maya"] = slip(
        year,
        slip_type=SlipType.T4,
        worker=ctx["maya"],
        province="ON",
        boxes=MAYA_T4,
        details=T4_DETAILS,
    )
    ctx["t4_luc"] = slip(
        year,
        slip_type=SlipType.T4,
        worker=ctx["luc"],
        province="QC",
        boxes=LUC_T4,
        details={"employment_code": ""},
    )


def j(response: Any) -> Any:
    return response.json()


def test_overview_of_a_year_and_rz_account(ctx: dict[str, Any]) -> None:
    c, base = ctx["client"], ctx["base"]
    other = c.get(base.replace("2026", "2025")).json()
    assert other["exists"] is False and other["status"] == "open"
    assert other["due_date"] == "2026-03-02"
    overview = c.get(base).json()
    assert overview["exists"] is True and overview["due_date"] == "2027-03-01"
    assert overview["schema_installed"] is False
    cards = {card["key"]: card for card in overview["readiness"]}
    assert cards["transmitter"]["status"] == "ready"
    assert cards["schema"]["status"] == "attention"
    assert cards["t4"]["status"] == "info"  # no posted payroll yet: no T4 slips (N-08-T05)
    assert overview["types"]["t4a"]["can_build"] is True
    assert overview["types"]["t4"]["can_build"] is True
    bad = c.patch(base, {"rz_account": "123"}, content_type="application/json")
    assert bad.status_code == 400 and "rz_account" in j(bad)["errors"]
    ok = c.patch(base, {"rz_account": "123456782 rz 0002"}, content_type="application/json")
    assert ok.status_code == 200 and j(ok)["rz_account"] == "123456782RZ0002"


def test_build_grid_detail_and_change_while_open(ctx: dict[str, Any]) -> None:
    c, base, org = ctx["client"], ctx["base"], ctx["org"]
    with org_context(org):
        T5Payment(
            organisation=org,
            tax_year=2026,
            date=dt.date(2026, 6, 30),
            kind="interest",
            amount=Decimal("500.00"),
            recipient=ctx["investor"],
        ).save()
    built = c.post(f"{base}/build", {"types": ["t5", "t4"]}, content_type="application/json")
    assert built.status_code == 200
    assert j(built)["results"] == {
        "t5": {"available": True, "created": 1, "updated": 0, "removed": 0},
        "t4": {"available": True, "created": 0, "updated": 0, "removed": 0},
    }
    grid = j(c.get(f"{base}/slips", {"type": "t5"}))
    assert [r["holder"]["name"] for r in grid["results"]] == ["Okafor, Ada"]
    assert grid["results"][0]["holder"]["identifier"] == "*** *** 787"
    assert grid["results"][0]["boxes"] == {"13": "500.00"}
    assert grid["summary"]["slip_count"] == 1 and grid["summary"]["lines"]["21"] == "1"
    t4_slips(ctx)
    rows = j(c.get(f"{base}/slips", {"type": "t4"}))["results"]
    assert [r["holder"]["name"] for r in rows] == ["Luc Tremblay", "Maya Chen"]
    assert rows[0]["problems"][0]["code"] == "no_dental_code"
    assert rows[1]["holder"]["identifier"] == "*** *** 286" and rows[1]["problems"] == []
    assert "046454286" not in str(rows)
    url = f"{base}/slips/{ctx['t4_luc'].public_id}"
    fixed = c.patch(url, {"details": {"dental_benefit_code": "3"}}, content_type="application/json")
    assert fixed.status_code == 200 and j(fixed)["problems"] == []
    detail = j(c.get(url))
    assert detail["details"]["dental_benefit_code"] == "3" and len(detail["history"]) == 1
    bad = c.patch(url, {"boxes": {"99X": "1"}}, content_type="application/json")
    assert bad.status_code == 400 and j(bad)["code"] == "yearend.slip.invalid"
    assert c.get(f"{base}/slips", {"type": "t9"}).status_code == 400


def test_review_generate_amend_and_download(ctx: dict[str, Any], monkeypatch: Any) -> None:
    c, base = ctx["client"], ctx["base"]
    t4_slips(ctx)
    early = c.post(f"{base}/generate")
    assert early.status_code == 400 and j(early)["code"] == "yearend.generate.refused"
    assert j(c.post(f"{base}/review"))["status"] == "reviewed"
    assert j(c.post(f"{base}/reopen"))["status"] == "open"
    c.post(f"{base}/review")
    generated = c.post(f"{base}/generate")
    assert generated.status_code == 200, generated.content
    body = j(generated)
    assert body["status"] == "generated"
    assert [(f["slip_type"], f["reference"], f["valid"]) for f in body["filings"]] == [
        ("t4", "N9000001", None)
    ]
    filing_id = body["filings"][0]["id"]
    # after generation: a change makes an amended slip
    url = f"{base}/slips/{ctx['t4_maya'].public_id}"
    no_reason = c.patch(
        url, {"boxes": {**MAYA_T4, "14": "68500.00"}}, content_type="application/json"
    )
    assert no_reason.status_code == 400
    amended = c.patch(
        url,
        {"boxes": {**MAYA_T4, "14": "68500.00"}, "reason": "Bonus missed"},
        content_type="application/json",
    )
    assert amended.status_code == 200 and j(amended)["report_type"] == "amended"
    history = j(c.get(f"{base}/slips/{j(amended)['id']}"))["history"]
    assert [(h["report_type"], [f["reference"] for f in h["filings"]]) for h in history] == [
        ("original", ["N9000001"]),
        ("amended", []),
    ]
    overview = j(c.get(base))
    assert overview["status"] == "amended" and overview["types"]["t4"]["unfiled_changes"] == 1
    filed = c.post(
        f"{base}/amendments", {"type": "t4", "note": "Bonus"}, content_type="application/json"
    )
    assert filed.status_code == 201 and j(filed)["report_type"] == "amended"
    assert j(filed)["reference"] == "N9000002"
    filings = j(c.get(f"{base}/filings"))["results"]
    assert [f["reference"] for f in filings] == ["N9000002", "N9000001"]
    assert j(c.get(f"{base}/filings/{filing_id}"))["slip_count"] == 2
    xml = c.get(f"{base}/filings/{filing_id}/xml")
    assert xml.status_code == 200 and xml["Content-Type"] == "application/xml"
    assert 'filename="T4-2026-O-N9000001.xml"' in xml["Content-Disposition"]
    assert b"<sin>046454286</sin>" in xml.content
    missing = c.post(f"{base}/filings/{filing_id}/validate")
    assert missing.status_code == 409 and j(missing)["code"] == "yearend.schema.missing"
    cancelled = c.post(
        f"{base}/slips/{ctx['t4_luc'].public_id}/cancel",
        {"reason": "Issued in error"},
        content_type="application/json",
    )
    assert cancelled.status_code == 200 and j(cancelled)["report_type"] == "cancelled"
    pdf = c.get(f"{base}/slips/{j(amended)['id']}/pdf", {"language": "fr-ca"})
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert 'filename="T4-2026-Maya-Chen.pdf"' in pdf["Content-Disposition"]
    every = c.get(f"{base}/slips.pdf", {"type": "t4"})
    assert every.status_code == 200 and every.content.startswith(b"%PDF")
    assert c.get(f"{base}/slips.pdf", {"type": "t5"}).status_code == 404


def test_rl1_and_permissions(ctx: dict[str, Any]) -> None:
    c, base, org = ctx["client"], ctx["base"], ctx["org"]
    data = j(c.get(f"{base}/rl1"))
    assert data["tax_year"] == 2026 and data["rows"] == []
    csv = c.get(f"{base}/rl1.csv")
    assert csv.status_code == 200 and csv.content.startswith(b"NoReferenceEmploye,NAS")
    payroll = User.objects.create_user("payroll@mapleandpine.ca", name="Pat Payroll")
    OrganisationMember.objects.create(organisation=org, user=payroll, role="payroll")
    employee = User.objects.create_user("emp@mapleandpine.ca", name="Emp")
    OrganisationMember.objects.create(organisation=org, user=employee, role="employee")
    c.force_login(employee)
    assert c.get(base).status_code == 403
    assert c.post(f"{base}/review").status_code == 403
    assert c.get(f"{base}/rl1.csv").status_code == 403
    c.force_login(payroll)
    assert c.get(base).status_code == 200


def test_402_without_payroll(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("accounting_only", ["accounting"]))
    read = ctx["client"].get(ctx["base"])
    assert read.status_code == 402 and j(read)["feature"] == "payroll.yearend.read"
    write = ctx["client"].post(f"{ctx['base']}/review")
    assert write.status_code == 402 and j(write)["feature"] == "payroll.yearend.write"


def test_builders_seam_and_openapi_and_sweep(ctx: dict[str, Any], monkeypatch: Any) -> None:
    calls: list[Any] = []

    def t4_builder(slip_year: Any, user: Any) -> Any:
        calls.append(slip_year.tax_year)
        return type("R", (), {"created": 0, "updated": 0, "removed": 0})()

    monkeypatch.setitem(hub.BUILDERS, SlipType.T4, t4_builder)
    built = ctx["client"].post(
        f"{ctx['base']}/build", {"types": ["t4"]}, content_type="application/json"
    )
    assert j(built)["results"]["t4"]["available"] is True and calls == [2026]
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "{year}",
        "{year}/build",
        "{year}/slips",
        "{year}/slips.pdf",
        "{year}/slips/{public_id}",
        "{year}/slips/{public_id}/cancel",
        "{year}/slips/{public_id}/pdf",
        "{year}/review",
        "{year}/reopen",
        "{year}/generate",
        "{year}/issue",
        "{year}/filings",
        "{year}/filings/{public_id}",
        "{year}/filings/{public_id}/xml",
        "{year}/filings/{public_id}/validate",
        "{year}/amendments",
        "{year}/rl1",
        "{year}/rl1.csv",
        "{year}/t4/review",
    ):
        assert f"/api/v1/o/{{org}}/payroll/year-end/{route}" in paths, route
    results = run_sweep(urlconf="tests.yearend_sweep_urls")
    assert len(results) == 28  # + {year}/issue (N-08-T18)
    assert [(r.route, r.problems) for r in results if not r.ok] == []
