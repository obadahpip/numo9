"""M-06-T05 — profile change requests: bank / TD1 → HR approval optional per organisation;
address immediate.

Acceptance: a change is effective from the next run — Maya's 11 Dec 2026 pay run is posted, so
her new TD1 starts 12 Dec: the processed run's pay date still reads the old form, the next pay
date the new one. Also: address, telephone and emergency contact saved at once and audited (old →
new); bank change with a void cheque waits for HR, approved by someone else (numbers never in an
answer); approval switched off → both apply at once; rejection needs a reason and notifies the
employee; nobody decides their own change; a fully processed year is refused; a newer request
replaces a pending one; HR's list and settings; permissions.
"""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.files.models import Document, DocumentStatus
from numo9.i18n.errors import CatalogueError
from numo9.notifications.models import Notification
from numo9.payroll.jurisdictions import FEDERAL
from numo9.people import pii, profile_changes, td1
from numo9.people.models import Worker
from numo9.people.selfservice_models import ProfileChangeRequest
from numo9.tenancy.context import org_context
from tests.me_helpers import client_for, self_service_org, send

pytestmark = pytest.mark.django_db
d = dt.date


@pytest.fixture
def t() -> dict[str, Any]:
    t = self_service_org()
    org = t["org"]
    t["hr"] = f"/api/v1/o/{org.public_id}/people"
    t["c_sam"] = client_for(t["sam"])  # an admin: hr.worker.edit
    return t


def cheque(t: dict[str, Any], user: Any) -> Document:
    with org_context(t["org"]):
        row: Document = Document.objects.create(
            organisation=t["org"],
            file_key="org/void.pdf",
            name="void-cheque.pdf",
            mime="application/pdf",
            size=40_000,
            status=DocumentStatus.CLEAN,
            created_by=user,
        )
    return row


def test_address_and_emergency_contact_apply_at_once_and_are_audited(t: dict[str, Any]) -> None:
    body = {
        "address_line1": "120 Front St W",
        "city": "Toronto",
        "province": "ON",
        "postal_code": "m5j 2l7",
        "phone": "416 555 0101",
        "emergency_contact_name": "Wei Chen",
        "emergency_contact_relationship": "Spouse",
        "emergency_contact_phone": "(416) 555-0144",
    }
    answer = send(t["c_maya"], "patch", f"{t['base']}/profile", body)
    assert answer.status_code == 200, answer.json()
    profile = answer.json()
    assert profile["address"]["postal_code"] == "M5J 2L7"
    assert profile["emergency_contact"] == {
        "name": "Wei Chen",
        "relationship": "Spouse",
        "phone": "+14165550144",
    }
    with org_context(t["org"]):
        maya = Worker.objects.get(pk=t["maya"].pk)
        assert (maya.city, maya.phone) == ("Toronto", "+14165550101")
        updated = AuditEvent.objects.filter(
            action="people.worker.updated", object_id=str(maya.public_id)
        ).last()
        assert updated is not None and updated.changes["city"][1] == "Toronto"
        assert AuditEvent.objects.filter(action="people.self_service.profile_updated").exists()
    bad = send(t["c_maya"], "patch", f"{t['base']}/profile", {"postal_code": "V6B 1A1"})
    assert bad.status_code == 400 and "postal_code" in bad.json()  # V is British Columbia


def test_td1_change_waits_for_hr_and_starts_at_the_next_run(
    t: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    asked = send(
        t["c_maya"],
        "post",
        f"{t['base']}/profile/changes",
        {"kind": "td1", "jurisdiction": FEDERAL, "tax_year": 2026, "total_claim_amount": "20000"},
    )
    assert asked.status_code == 201, asked.json()
    change = asked.json()
    assert change["status"] == "pending"
    assert change["effective_from"] == "2026-12-12"  # the 11 Dec run is posted
    pending = send(t["c_sam"], "get", f"{t['hr']}/profile-changes").json()["results"]
    assert [(r["worker"]["name"], r["kind"]) for r in pending] == [("Maya Chen", "td1")]
    with django_capture_on_commit_callbacks(execute=True):
        decided = send(
            t["c_sam"],
            "post",
            f"{t['hr']}/profile-changes/{change['id']}/decision",
            {"decision": "approve"},
        )
    assert decided.status_code == 200, decided.json()
    assert decided.json()["status"] == "applied"
    with org_context(t["org"]):
        processed = td1.form_on(t["maya"], FEDERAL, d(2026, 12, 11))  # the posted run's pay date
        following = td1.form_on(t["maya"], FEDERAL, d(2026, 12, 25))  # the next pay date
        assert processed is None or processed.total_claim_amount != 20000
        assert following is not None and following.total_claim_amount == 20000
        assert following.effective_from == d(2026, 12, 12) and following.source == "self_service"
    with org_context(t["org"]):
        assert Notification.objects.filter(recipient=t["u_maya"]).exists()


def test_bank_change_with_a_void_cheque_waits_for_hr(t: dict[str, Any]) -> None:
    base = f"{t['base']}/profile/changes"
    bank = {"kind": "bank", "institution": "004", "transit": "12345", "account": "1234567730"}
    no_doc = send(t["c_maya"], "post", base, bank)
    assert no_doc.status_code == 400 and "document" in no_doc.json()
    doc = cheque(t, t["u_maya"])
    asked = send(t["c_maya"], "post", base, {**bank, "document": str(doc.public_id)})
    assert asked.status_code == 201, asked.json()
    assert asked.json()["values"] == {"account": "•••• 7730"}
    foreign = cheque(t, t["u_omar"])  # someone else's upload can't be attached
    refused = send(t["c_maya"], "post", base, {**bank, "document": str(foreign.public_id)})
    assert refused.status_code == 400
    with org_context(t["org"]):
        assert not pii.has_bank(Worker.objects.get(pk=t["maya"].pk))  # not before HR
    row = ProfileChangeRequest._base_manager.get(public_id=asked.json()["id"])
    decided = send(
        t["c_sam"],
        "post",
        f"{t['hr']}/profile-changes/{row.public_id}/decision",
        {"decision": "approve"},
    )
    assert decided.status_code == 200, decided.json()
    assert decided.json()["documents"] == ["void-cheque.pdf"]
    with org_context(t["org"]):
        maya = Worker.objects.get(pk=t["maya"].pk)
        assert pii.bank_masked(maya) == "•••• 7730" and maya.pay_method == "direct_deposit"
    profile = send(t["c_maya"], "get", f"{t['base']}/profile").json()
    text = json.dumps(profile) + json.dumps(decided.json())
    assert "1234567730" not in text and "12345" not in text


def test_without_approval_changes_apply_at_once(t: dict[str, Any]) -> None:
    settings = send(
        t["c_sam"],
        "patch",
        f"{t['hr']}/self-service-settings",
        {"approve_bank_changes": False, "approve_td1_changes": False},
    )
    assert settings.json() == {
        "terminated_access_days": 90,
        "approve_bank_changes": False,
        "approve_td1_changes": False,
    }
    base = f"{t['base']}/profile/changes"
    td1_change = send(
        t["c_maya"],
        "post",
        base,
        {"kind": "td1", "jurisdiction": "ON", "tax_year": 2026, "total_claim_amount": "13500"},
    )
    assert td1_change.json()["status"] == "applied"
    bank = send(
        t["c_maya"],
        "post",
        base,
        {"kind": "bank", "institution": "004", "transit": "12345", "account": "1234567"},
    )
    assert bank.status_code == 201 and bank.json()["status"] == "applied"
    with org_context(t["org"]):
        assert pii.bank_masked(Worker.objects.get(pk=t["maya"].pk)) == "•••• 4567"
        ontario = td1.form_on(t["maya"], "ON", d(2026, 12, 25))
        assert ontario is not None and ontario.total_claim_amount == 13500
        assert AuditEvent.objects.filter(
            action="people.direct_deposit.applied_without_review"
        ).exists()


def test_reject_needs_a_reason_and_nobody_decides_their_own(t: dict[str, Any]) -> None:
    asked = send(
        t["c_maya"],
        "post",
        f"{t['base']}/profile/changes",
        {"kind": "td1", "jurisdiction": FEDERAL, "tax_year": 2026, "total_claim_amount": "1"},
    ).json()
    url = f"{t['hr']}/profile-changes/{asked['id']}/decision"
    no_reason = send(t["c_sam"], "post", url, {"decision": "reject"})
    assert no_reason.status_code == 400 and "reason" in no_reason.json()
    row = ProfileChangeRequest._base_manager.get(public_id=asked["id"])
    with org_context(t["org"]), pytest.raises(CatalogueError) as caught:
        profile_changes.decide(row, t["u_maya"], "approve")
    assert caught.value.get_codes() == "approval.self_approval"
    rejected = send(t["c_sam"], "post", url, {"decision": "reject", "reason": "Amount too low"})
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["rejection_reason"] == "Amount too low"
    again = send(t["c_sam"], "post", url, {"decision": "approve"})
    assert again.status_code == 400  # already decided
    changes = send(t["c_maya"], "get", f"{t['base']}/profile/changes").json()["results"]
    assert changes[0]["status"] == "rejected"


def test_a_processed_year_is_refused_and_a_newer_request_replaces(t: dict[str, Any]) -> None:
    base = f"{t['base']}/profile/changes"
    old_year = send(
        t["c_maya"],
        "post",
        base,
        {"kind": "td1", "jurisdiction": FEDERAL, "tax_year": 2025, "total_claim_amount": "100"},
    )
    assert old_year.status_code == 400 and "tax_year" in old_year.json()
    first = send(
        t["c_maya"],
        "post",
        base,
        {"kind": "td1", "jurisdiction": FEDERAL, "tax_year": 2026, "total_claim_amount": "100"},
    ).json()
    second = send(
        t["c_maya"],
        "post",
        base,
        {"kind": "td1", "jurisdiction": FEDERAL, "tax_year": 2026, "total_claim_amount": "200"},
    ).json()
    statuses = {r.public_id.hex: r.status for r in ProfileChangeRequest._base_manager.all()}
    assert statuses[first["id"].replace("-", "")] == "rejected"
    assert statuses[second["id"].replace("-", "")] == "pending"
    wrong = send(
        t["c_maya"],
        "post",
        base,
        {"kind": "td1", "jurisdiction": "BC", "tax_year": 2026, "total_claim_amount": "1"},
    )
    assert wrong.status_code == 400 and "jurisdiction" in wrong.json()


def test_permissions(t: dict[str, Any]) -> None:
    assert send(t["c_maya"], "get", f"{t['hr']}/profile-changes").status_code == 403
    assert send(t["c_maya"], "patch", f"{t['hr']}/self-service-settings", {}).status_code == 403
    payroll = client_for(t["dana"])  # payroll: hr.worker.view only
    assert send(payroll, "get", f"{t['hr']}/profile-changes").status_code == 200
    assert send(payroll, "patch", f"{t['hr']}/self-service-settings", {}).status_code == 403
