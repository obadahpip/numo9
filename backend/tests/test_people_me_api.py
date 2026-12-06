"""M-06-T03 — the self-service API namespace /api/v1/o/<org>/me/ (pay stubs, slips, leave,
claims, timesheets, profile).

Acceptance: OpenAPI documents every route; each answers only the signed-in employee's own data.
Also: the root (who you are, sections, home cards), the stub with its items, totals = the
register line and year to date, the stub PDF seam (404 until N-05 registers a renderer), slips
of generated years only, leave (balances, request for yourself with routing, preview, cancel),
claims (create as the claimant whatever the body says, submit), time (week, create, edit, submit),
the profile (masked SIN and bank, never the numbers), 402 for a section the package lacks.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from numo9.people import me_api
from numo9.tenancy.context import org_context
from tests.entitlement_helpers import package, subscribe
from tests.me_helpers import claim_payload, client_for, self_service_org, send

pytestmark = pytest.mark.django_db

ROUTES = (
    "",
    "/pay-stubs",
    "/pay-stubs/{public_id}",
    "/pay-stubs/{public_id}/pdf",
    "/slips",
    "/slips/{public_id}",
    "/slips/{public_id}/pdf",
    "/leave",
    "/leave/preview",
    "/leave/requests",
    "/leave/requests/{public_id}",
    "/leave/requests/{public_id}/cancel",
    "/claims",
    "/claims/{public_id}",
    "/claims/{public_id}/submit",
    "/timesheets",
    "/timesheets/submit",
    "/timesheets/{public_id}",
    "/profile",
)


@pytest.fixture
def t() -> dict[str, Any]:
    return self_service_org()


def test_openapi_documents_every_route(t: dict[str, Any]) -> None:
    paths = t["c_maya"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in ROUTES:
        assert f"/api/v1/o/{{org}}/me{route}" in paths, route


def test_root_says_who_you_are_with_the_home_cards(t: dict[str, Any]) -> None:
    answer = send(t["c_maya"], "get", t["base"])
    assert answer.status_code == 200, answer.json()
    body = answer.json()
    assert body["worker"]["name"] == "Maya Chen" and body["access"] == "full"
    assert body["tour_completed"] is False and body["access_until"] is None
    assert body["sections"] == {
        "pay": True,
        "leave": True,
        "claims": True,
        "timesheets": True,
        "documents": True,
        "profile": True,
    }
    cards = body["cards"]
    assert cards["latest_pay"]["net"] == "2047.38"  # the posted line, take-home
    assert cards["vacation"]["available"] == "10"
    assert cards["documents"]["slips"] == 1 and cards["documents"]["latest_slip_year"] == 2025
    assert cards["claims"] == {"draft": 0, "submitted": 0}
    assert cards["timesheet"]["minutes"] == 0


def test_pay_stubs_are_the_posted_lines_with_items_and_year_to_date(t: dict[str, Any]) -> None:
    listed = send(t["c_maya"], "get", f"{t['base']}/pay-stubs").json()
    assert listed["years"] == [2026] and len(listed["results"]) == 1
    row = listed["results"][0]
    with org_context(t["org"]):
        line = t["run"].lines.get(worker=t["maya"])
    assert row["id"] == str(line.public_id)
    assert (row["gross"], row["deductions"], row["net"]) == ("2615.38", "568.00", "2047.38")
    assert row["pay_date"] == "2026-12-11" and row["pdf_available"] is False
    stub = send(t["c_maya"], "get", f"{t['base']}/pay-stubs/{row['id']}").json()
    assert stub["totals"] == {"benefits": "0.00", "deductions": "568.00"}
    # M-06-T07: the stub's figures are the payroll register's (K-01 report of the run)
    register = send(
        client_for(t["dana"]),
        "get",
        f"/api/v1/o/{t['org'].public_id}/payroll/reports/register",
        run=t["run"].number,
    ).json()
    keys = [c["key"] for c in register["columns"]]
    maya = next(r for r in register["rows"] if r["kind"] == "row" and "Maya" in r["label"])
    figures = dict(zip(keys, maya["values"], strict=True))
    assert (figures["gross"], figures["deductions"], figures["net"]) == (
        stub["gross"],
        stub["totals"]["deductions"],
        stub["net"],
    )
    assert [i["code"] for i in stub["earnings"]] == ["salary"]
    assert [i["code"] for i in stub["deductions"]] == ["cpp", "ei", "income_tax"]
    assert "cpp_employer" not in json.dumps(stub)  # employer contributions aren't on a stub
    assert stub["year_to_date"]["statutory"] == {
        "cpp": "143.27",
        "ei": "42.63",
        "income_tax": "382.10",
    }
    assert stub["year_to_date"]["net"] == "2047.38"
    # Omar's stub id is not Maya's: 404.
    with org_context(t["org"]):
        omar_line = t["run"].lines.get(worker=t["omar"])
    guessed = send(t["c_maya"], "get", f"{t['base']}/pay-stubs/{omar_line.public_id}")
    assert (guessed.status_code, guessed.json()["code"]) == (404, "self_service.not_found")


def test_stub_pdf_seam(t: dict[str, Any]) -> None:
    with org_context(t["org"]):
        line = t["run"].lines.get(worker=t["maya"])
    url = f"{t['base']}/pay-stubs/{line.public_id}/pdf"
    # N-05 registers its source (no stub generated for this line yet → unavailable)
    missing = send(t["c_maya"], "get", url)
    assert (missing.status_code, missing.json()["code"]) == (
        404,
        "self_service.stub_pdf_unavailable",
    )
    before = list(me_api.STUB_PDF)
    try:
        me_api.register_stub_pdf(
            lambda row, download: {"url": f"https://files.test/{row.run.pay_date}", "version": 1}
        )
        answer = send(t["c_maya"], "get", url)
        assert answer.status_code == 200
        assert answer.json() == {"url": "https://files.test/2026-12-11", "version": 1}
    finally:
        me_api.STUB_PDF[:] = before


def test_issued_slips_only_and_never_the_sin(t: dict[str, Any]) -> None:
    listed = send(t["c_maya"], "get", f"{t['base']}/slips").json()["results"]
    assert [(s["tax_year"], s["slip_type"]) for s in listed] == [(2025, "t4")]
    assert listed[0]["id"] == str(t["issue_maya"].public_id)
    slip = send(t["c_maya"], "get", f"{t['base']}/slips/{listed[0]['id']}").json()
    assert slip["boxes"] == {"14": "68000.00"}
    assert slip["box_labels"] == {"14": "Employment income"}
    assert "sin" not in json.dumps(slip).lower()
    other = send(t["c_maya"], "get", f"{t['base']}/slips/{t['issue_omar'].public_id}")
    assert other.status_code == 404
    # a generated slip that wasn't issued (N-08-T18) isn't shown, nor is a superseded issue
    from tests.yearend_helpers import slip as make_slip
    from tests.yearend_helpers import slip_year

    year = slip_year(t["org"], 2026, status="generated")
    make_slip(year, slip_type="t4", worker=t["maya"], province="ON", boxes={"14": "1000"})
    with org_context(t["org"]):
        t["issue_maya"].is_current = False
        t["issue_maya"].save()
    assert send(t["c_maya"], "get", f"{t['base']}/slips").json()["results"] == []


def test_leave_for_yourself(t: dict[str, Any], django_capture_on_commit_callbacks: Any) -> None:
    c, base = t["c_maya"], t["base"]
    leave = send(c, "get", f"{base}/leave").json()
    assert [b["policy"]["name"] for b in leave["balances"]] == ["Vacation (Ontario)"]
    assert leave["balances"][0]["available"] == "10" and leave["requests"] == []
    vacation = str(t["vacation"].public_id)
    preview = send(
        c,
        "get",
        f"{base}/leave/preview",
        policy=vacation,
        start_date="2026-12-28",
        end_date="2026-12-31",
    )
    assert preview.status_code == 200, preview.json()
    assert preview.json()["worker"]["name"] == "Maya Chen" and preview.json()["verdict"] == "ok"
    body = {
        "policy": vacation,
        "start_date": "2026-12-28",
        "end_date": "2026-12-31",
        "worker": str(t["omar"].public_id),  # ignored: always yourself
    }
    with django_capture_on_commit_callbacks(execute=True):
        made = send(c, "post", f"{base}/leave/requests", body)
    assert made.status_code == 201, made.json()
    request = made.json()
    assert request["worker"]["name"] == "Maya Chen" and request["status"] == "submitted"
    detail = send(c, "get", f"{base}/leave/requests/{request['id']}")
    assert detail.status_code == 200
    assert send(t["c_omar"], "get", f"{base}/leave/requests/{request['id']}").status_code == 404
    assert (
        send(t["c_omar"], "post", f"{base}/leave/requests/{request['id']}/cancel").status_code
        == 404
    )
    cancelled = send(c, "post", f"{base}/leave/requests/{request['id']}/cancel", {"reason": ""})
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    other_policy = send(
        c, "post", f"{base}/leave/requests", {**body, "policy": str(t["run"].public_id)}
    )
    assert other_policy.status_code == 400 and "policy" in other_policy.json()


def test_claims_for_yourself(t: dict[str, Any]) -> None:
    c, base = t["c_maya"], t["base"]
    made = send(c, "post", f"{base}/claims", claim_payload(t, claimant=str(t["dana"].public_id)))
    assert made.status_code == 201, made.json()
    claim = made.json()
    assert claim["claimant"]["name"] == "Maya Chen"  # the body's claimant is ignored
    assert [r["id"] for r in send(c, "get", f"{base}/claims").json()["results"]] == [claim["id"]]
    assert send(t["c_omar"], "get", f"{base}/claims").json()["results"] == []
    assert send(t["c_omar"], "get", f"{base}/claims/{claim['id']}").status_code == 404
    assert send(t["c_omar"], "post", f"{base}/claims/{claim['id']}/submit").status_code == 404
    submitted = send(c, "post", f"{base}/claims/{claim['id']}/submit")
    assert submitted.status_code == 200, submitted.json()
    assert submitted.json()["status"] == "submitted"
    assert send(c, "get", base).json()["cards"]["claims"] == {"draft": 0, "submitted": 1}


def test_time_for_yourself(t: dict[str, Any]) -> None:
    c, base = t["c_maya"], t["base"]
    body = {
        "project": str(t["project"].public_id),
        "date": "2026-11-23",
        "duration": "7:30",
        "user": str(t["dana"].public_id),  # ignored: always yourself
    }
    made = send(c, "post", f"{base}/timesheets", body)
    assert made.status_code == 201, made.json()
    entry = made.json()
    assert entry["minutes"] == 450
    week = send(c, "get", f"{base}/timesheets", **{"from": "2026-11-23", "to": "2026-11-29"}).json()
    assert week["minutes"] == 450 and week["days"] == {"2026-11-23": 450}
    assert [e["id"] for e in week["results"]] == [entry["id"]]
    other_week = send(t["c_omar"], "get", f"{base}/timesheets", **{"from": "2026-11-23"}).json()
    assert other_week["results"] == []
    assert (
        send(
            t["c_omar"], "patch", f"{base}/timesheets/{entry['id']}", {"duration": "8"}
        ).status_code
        == 404
    )
    edited = send(c, "patch", f"{base}/timesheets/{entry['id']}", {"duration": "8"})
    assert edited.status_code == 200 and edited.json()["minutes"] == 480
    submitted = send(
        c, "post", f"{base}/timesheets/submit", {"date_from": "2026-11-23", "date_to": "2026-11-29"}
    )
    assert submitted.status_code == 200 and submitted.json()["submitted"] == 1


def test_profile_masks_sin_and_bank(t: dict[str, Any]) -> None:
    from numo9.people import pii

    with org_context(t["org"]):
        pii.set_sin(t["maya"], "046454286")
        pii.set_bank(t["maya"], "003", "12345", "0004521")
        t["maya"].save()
    answer = send(t["c_maya"], "get", f"{t['base']}/profile")
    assert answer.status_code == 200
    body = answer.json()
    assert body["legal_first_name"] == "Maya" and body["sin"] == "*** *** 286"
    assert body["direct_deposit"]["account"] == "•••• 4521"
    text = json.dumps(body)
    assert "046454286" not in text and "0004521" not in text and "12345" not in text


def test_a_section_missing_from_the_package_is_402_and_hidden(t: dict[str, Any]) -> None:
    subscribe(t["org"], package("payroll_only", ["payroll"]))
    assert send(t["c_maya"], "get", f"{t['base']}/claims").status_code == 402
    sections = send(t["c_maya"], "get", t["base"]).json()["sections"]
    assert sections["claims"] is False and sections["timesheets"] is False
    assert sections["pay"] is True and sections["leave"] is True
