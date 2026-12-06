"""M-04-T10 — APIs /checklists/, /td1/, /direct-deposit/, /offboarding/ (feature hr.core =
payroll.hr_core); tenant sweep.

Acceptance: OpenAPI documents every route; the sweep passes (another organisation's worker,
checklist, TD1 form or submission is a 404 on every verb). Also: checklist list / detail with
items in words (owner, due, overdue days, status, accessible label), progress and "my roles";
complete with a note → progress moves; skip needs a note; required can't be skipped; reopen.
TD1: forms needed and missing with the message, helper lines and the edition's basic personal
amounts, capture (lines add up, claim code from the edition), live preview (code, and an empty
code with the reason without an edition), signed copy attached. Direct deposit: HR enters details
with a void cheque — masked only, never a number in any answer —, the submitter can't verify,
someone else verifies (status verified, onboarding task done), reject needs a reason. Offboarding:
last day, reason, the final-pay tasks and completion. Permissions (Payroll reads, can't change;
Employee nothing), 402 without Payroll.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.core.cache import cache
from django.test import Client

from numo9.accounts.models import User
from numo9.files.models import Document, DocumentStatus
from numo9.payroll.activation import activate_edition
from numo9.payroll.constants import clear_cache as clear_constants
from numo9.payroll.editions import upload_edition
from numo9.people import checklists, lifecycle, td1
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.journal_helpers import people
from tests.payroll_helpers import payload_bytes, sample_payload
from tests.people_helpers import worker
from tests.test_people_td1_claim_codes import federal_table, ontario_table

pytestmark = pytest.mark.django_db
SECRETS = ("0004521", "12345")
ROUTES = (
    "checklists",
    "checklists/{public_id}",
    "checklists/{public_id}/items/{code}",
    "td1",
    "td1/preview",
    "td1/{public_id}",
    "td1/{public_id}/signed-forms",
    "direct-deposit",
    "direct-deposit/{public_id}/documents",
    "direct-deposit/{public_id}/verify",
    "direct-deposit/{public_id}/reject",
    "offboarding",
    "offboarding/preview",
)


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


def member(org: Organisation, email: str, role: str) -> tuple[User, Client]:
    user = User.objects.create_user(email, name=email.split("@")[0].title())
    OrganisationMember.objects.create(organisation=org, user=user, role=role)
    return user, browser(user)


def edition() -> None:
    cache.clear()
    clear_constants()
    td1.clear_cache()
    payload = sample_payload()
    payload["claim_codes"] = federal_table() + ontario_table()
    for row in payload["provincial_constants"]:
        if row["jurisdiction"] == "ON":
            row["value"] = "12989"
    found = upload_edition(payload_bytes(payload), "e.json").edition
    assert found is not None
    activate_edition(found)


def document(org: Organisation, name: str) -> Document:
    with org_context(org):
        found: Document = Document.objects.create(
            organisation=org,
            file_key=f"org/{name}",
            name=name,
            mime="application/pdf",
            size=1000,
            status=DocumentStatus.CLEAN,
        )
        return found


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    maya = worker(org)
    with org_context(org):
        lifecycle.activate(maya)
        checklist = checklists.instantiate(maya, "onboarding", maya.hire_date)
    return {
        "org": org,
        "client": browser(who["owner"]),
        "base": f"/api/v1/o/{org.public_id}/people",
        "maya": maya,
        "checklist": checklist,
        **who,
    }


def call(c: Client, method: str, url: str, data: Any = None, **query: Any) -> Any:
    if method == "get":
        response = c.get(url, query)
    else:
        response = getattr(c, method)(url, data or {}, content_type="application/json")
    text = response.content.decode() if response.content else ""
    for secret in SECRETS:
        assert secret not in text, (url, secret)
    return response


def test_checklist_list_detail_and_item_actions(ctx: dict[str, Any]) -> None:
    c, base, maya = ctx["client"], ctx["base"], ctx["maya"]
    listed = call(c, "get", f"{base}/checklists", worker=str(maya.public_id)).json()["results"]
    assert [(r["kind"], r["name"]) for r in listed] == [("onboarding", "Standard onboarding")]
    assert listed[0]["progress"]["total"] == 10
    url = f"{base}/checklists/{listed[0]['id']}"
    d = call(c, "get", url).json()
    assert d["my_roles"] == ["hr", "payroll", "manager", "it"]  # the owner
    td1_item = next(i for i in d["items"] if i["code"] == "td1")
    assert td1_item["owner_label"] == "Payroll" and td1_item["required"] is True
    assert td1_item["due_date"] == "2026-01-09" and td1_item["overdue"] is True
    assert td1_item["overdue_days"] > 0 and td1_item["label"].endswith(", required")
    assert d["progress"]["text"] == "Tasks complete: 0 of 10."

    done = call(c, "post", f"{url}/items/offer_letter", {"action": "complete", "note": "On file"})
    assert done.status_code == 200
    offer = next(i for i in done.json()["items"] if i["code"] == "offer_letter")
    assert offer["status"] == "done" and offer["note"] == "On file"
    assert offer["completed_by"]["name"] == "Dana Lee"
    assert done.json()["progress"]["done"] == 1
    no_note = call(c, "post", f"{url}/items/first_week", {"action": "skip"})
    assert no_note.status_code == 400 and "note" in no_note.json()
    required = call(c, "post", f"{url}/items/td1", {"action": "skip", "note": "later"})
    assert required.status_code == 400 and "status" in required.json()
    skipped = call(c, "post", f"{url}/items/first_week", {"action": "skip", "note": "Remote"})
    assert skipped.json()["progress"]["skipped"] == 1
    reopened = call(c, "post", f"{url}/items/offer_letter", {"action": "reopen"}).json()
    assert reopened["progress"]["done"] == 0
    assert call(c, "post", f"{url}/items/nope", {"action": "complete"}).status_code == 404


def test_td1_needed_capture_preview_and_signed_form(ctx: dict[str, Any]) -> None:
    c, base, maya = ctx["client"], ctx["base"], ctx["maya"]
    before = call(c, "get", f"{base}/td1", worker=str(maya.public_id), tax_year=2026).json()
    assert [f["form_name"] for f in before["forms"]] == ["TD1", "TD1ON"]
    assert before["missing"] == ["TD1", "TD1ON"]
    assert "basic personal amount is used" in before["missing_message"]
    assert before["edition"] is None and before["forms"][0]["basic_personal_amount"] is None
    assert before["forms"][0]["lines"][0]["key"] == "basic_personal"
    assert len(before["forms"][0]["lines"]) == 12
    assert "multiple_employers" in before["flags_help"]
    empty = call(
        c,
        "post",
        f"{base}/td1/preview",
        {"jurisdiction": "FED", "tax_year": 2026, "total_claim_amount": "16452.00"},
    ).json()
    assert empty["code"] == "" and "2026" in empty["reason"]

    edition()
    after = call(c, "get", f"{base}/td1", worker=str(maya.public_id), tax_year=2026).json()
    assert after["edition"] and after["forms"][1]["basic_personal_amount"] == "12989.00"
    preview = call(
        c,
        "post",
        f"{base}/td1/preview",
        {"jurisdiction": "FED", "tax_year": 2026, "total_claim_amount": "20000.00"},
    ).json()
    assert preview["code"] == "3" and preview["from_table"] is True
    exempt = call(
        c,
        "post",
        f"{base}/td1/preview",
        {"jurisdiction": "ON", "tax_year": 2026, "total_claim_amount": "5", "exempt": True},
    ).json()
    assert exempt["code"] == "E"

    lines: dict[str, str] = {"basic_personal": "16452.00", "tuition": "3000.00"}
    body: dict[str, Any] = {
        "worker": str(maya.public_id),
        "jurisdiction": "FED",
        "tax_year": 2026,
        "total_claim_amount": "20000.00",
        "lines": lines,
        "additional_tax": "25.00",
    }
    mismatch = call(c, "post", f"{base}/td1", body)
    assert mismatch.status_code == 400 and "total_claim_amount" in mismatch.json()
    lines["age"] = "548.00"
    captured = call(c, "post", f"{base}/td1", body)
    assert captured.status_code == 201, captured.content
    claim = captured.json()
    assert claim["form_name"] == "TD1" and claim["claim_code"] == "3"
    assert claim["source"] == "hr" and claim["additional_tax"] == "25.00"
    doc = document(ctx["org"], "TD1 signed.pdf")
    signed = call(
        c, "post", f"{base}/td1/{claim['id']}/signed-forms", {"document": str(doc.public_id)}
    )
    assert signed.status_code == 201
    assert [d["name"] for d in signed.json()["signed_forms"]] == ["TD1 signed.pdf"]
    listed = call(c, "get", f"{base}/td1/{claim['id']}/signed-forms").json()["results"]
    assert len(listed) == 1
    still = call(c, "get", f"{base}/td1", worker=str(maya.public_id), tax_year=2026).json()
    assert still["missing"] == ["TD1ON"] and still["forms"][0]["on_file"] is True
    assert call(c, "get", f"{base}/td1").status_code == 400


def test_direct_deposit_masked_flow(ctx: dict[str, Any]) -> None:
    c, base, maya, org = ctx["client"], ctx["base"], ctx["maya"], ctx["org"]
    hana, hr = member(org, "hana@x.ca", "hr")
    doc = document(org, "void cheque.pdf")
    entered = call(
        hr,
        "post",
        f"{base}/direct-deposit",
        {
            "worker": str(maya.public_id),
            "institution": "003",
            "transit": "12345",
            "account": "0004521",
            "document": str(doc.public_id),
        },
    )
    assert entered.status_code == 201, entered.content
    row = entered.json()
    assert row["masked"] == "•••• 4521" and row["status"] == "pending" and row["source"] == "hr"
    assert [d["name"] for d in row["documents"]] == ["void cheque.pdf"]
    state = call(c, "get", f"{base}/direct-deposit", worker=str(maya.public_id)).json()
    assert state["status"] == "pending" and len(state["submissions"]) == 1
    own = call(hr, "post", f"{base}/direct-deposit/{row['id']}/verify")
    assert own.status_code == 400 and "reviewed_by" in own.json()
    verified = call(c, "post", f"{base}/direct-deposit/{row['id']}/verify")
    assert verified.status_code == 200 and verified.json()["status"] == "verified"
    state = call(c, "get", f"{base}/direct-deposit", worker=str(maya.public_id)).json()
    assert state["status"] == "verified" and state["account"].endswith("4521")
    detail = call(c, "get", f"{base}/checklists/{ctx['checklist'].public_id}").json()
    assert next(i for i in detail["items"] if i["code"] == "direct_deposit")["status"] == "done"
    # a second submission, rejected with a reason
    again = call(
        hr,
        "post",
        f"{base}/direct-deposit",
        {
            "worker": str(maya.public_id),
            "institution": "003",
            "transit": "12345",
            "account": "0009999",
        },
    ).json()
    no_reason = call(c, "post", f"{base}/direct-deposit/{again['id']}/reject", {"reason": ""})
    assert no_reason.status_code == 400 and "rejection_reason" in no_reason.json()
    rejected = call(
        c, "post", f"{base}/direct-deposit/{again['id']}/reject", {"reason": "Wrong transit"}
    )
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["rejection_reason"] == "Wrong transit"


def test_offboarding_state(ctx: dict[str, Any]) -> None:
    c, base, maya = ctx["client"], ctx["base"], ctx["maya"]
    with org_context(ctx["org"]):
        lifecycle.terminate(maya, dt.date(2026, 12, 18), "Resigned")
        checklists.instantiate(maya, "offboarding", dt.date(2026, 12, 18))
    state = call(c, "get", f"{base}/offboarding", worker=str(maya.public_id)).json()
    assert state["last_day"] == "2026-12-18" and state["reason"] == "Resigned"
    assert state["wizard_available"] is True  # M-04-T09
    (only,) = state["checklists"]
    assert [t["code"] for t in only["final_pay_tasks"]] == ["final_pay", "vacation_payout", "roe"]
    assert only["final_pay_tasks"][0]["due_date"] == "2026-12-25"
    assert only["complete"] is False


def test_permissions(ctx: dict[str, Any]) -> None:
    org, base = ctx["org"], ctx["base"]
    url = f"{base}/checklists/{ctx['checklist'].public_id}"
    _payroll_user, payroll = member(org, "pat@x.ca", "payroll")
    _employee_user, employee = member(org, "eli@x.ca", "employee")
    assert payroll.get(url).status_code == 200
    assert (
        call(payroll, "post", f"{url}/items/offer_letter", {"action": "complete"}).status_code
        == 403
    )
    assert employee.get(url).status_code == 403


def test_402_without_payroll(ctx: dict[str, Any]) -> None:
    org, base = ctx["org"], ctx["base"]
    url = f"{base}/checklists/{ctx['checklist'].public_id}"
    subscribe(org, package("accounting_only", ["accounting"]))
    denied = ctx["client"].get(url)
    assert denied.status_code == 402 and denied.json()["feature"] == "payroll.hr_core.read"


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in ROUTES:
        assert f"/api/v1/o/{{org}}/people/{route}" in paths, route
    names = ("checklists", "td1", "direct-deposit", "offboarding")
    results = [
        r
        for r in run_sweep(urlconf="tests.people_sweep_urls")
        if any(f"people/{n}" in r.route for n in names)
    ]
    assert len(results) == len(ROUTES)
    assert [r.problems for r in results if not r.ok] == []
