"""Y-03-T14 / T15 / T21 / T22 — the employee app's additions to ``/api/v1/me/employee/*``:

- claims list / detail carry the reimbursement date: ``reimbursement_due`` (the reimbursement
  bill's due date) once approved, ``reimbursed_on`` once that bill is paid (T14);
- the send queue's creates are idempotent: the same ``Idempotency-Key`` never makes a second
  claim (T15) or time entry (T21); another key does; a refused create frees its key;
- the profile has the primary assignment's position, department and manager — and still no SIN
  (T22).
"""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.notifications.models import Notification
from numo9.people import assignments, pii
from numo9.people.models import Department, Position
from numo9.purchases import expense_claims
from numo9.purchases.models import Bill, BillStatus, ExpenseClaim
from numo9.rbac.models import ApprovalLimit
from numo9.tenancy.context import org_context
from numo9.timesheets.models import TimeEntry
from tests.me_helpers import claim_payload, self_service_org

pytestmark = pytest.mark.django_db

BASE = "/api/v1/me/employee"


@pytest.fixture
def t() -> dict[str, Any]:
    t = self_service_org()
    for key in ("maya", "omar"):
        client = Client(HTTP_X_NUMO9_ORG=str(t["org"].public_id))
        client.force_login(t[f"u_{key}"])
        t[f"m_{key}"] = client
    with org_context(t["org"]):
        ApprovalLimit.objects.create(
            user=t["dana"], doc_type="expense_claim", max_amount=Decimal("5000")
        )
    return t


def call(c: Client, method: str, path: str, body: Any = None, **extra: Any) -> Any:
    if method == "get":
        return c.get(f"{BASE}{path}", extra)
    return getattr(c, method)(f"{BASE}{path}", body or {}, content_type="application/json", **extra)


def inbox(t: dict[str, Any], who: str, key: str) -> list[Notification]:
    with org_context(t["org"]):
        return list(
            Notification.objects.filter(
                recipient=t.get(f"u_{who}") or t[who], title_key=key
            ).order_by("id")
        )


def submitted_claim(t: dict[str, Any]) -> ExpenseClaim:
    made = call(t["m_maya"], "post", "/claims", claim_payload(t)).json()
    assert call(t["m_maya"], "post", f"/claims/{made['id']}/submit").status_code == 200
    with org_context(t["org"]):
        found: ExpenseClaim = ExpenseClaim.objects.get(public_id=made["id"])
    return found


# ---- T14 -----------------------------------------------------------------------------------------


def test_reimbursement_due_then_reimbursed_on(
    t: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    claim = submitted_claim(t)
    row = call(t["m_maya"], "get", "/claims").json()["results"][0]
    assert (row["reimbursed_on"], row["reimbursement_due"]) == (None, None)
    with django_capture_on_commit_callbacks(execute=True):
        approved = expense_claims.approve(claim, t["dana"])
    with org_context(t["org"]):
        bill = Bill.objects.get(pk=approved.bill_id)
    row = call(t["m_maya"], "get", "/claims").json()["results"][0]
    assert row["status"] == "approved"
    assert row["reimbursement_due"] == (bill.due_date.isoformat() if bill.due_date else None)
    assert row["reimbursed_on"] is None
    # the reimbursement bill is paid (as bill_payments saves it)
    with org_context(t["org"]), django_capture_on_commit_callbacks(execute=True):
        bill.status = BillStatus.PAID
        bill.save(update_fields=["status", "updated_at"])
    detail = call(t["m_maya"], "get", f"/claims/{claim.public_id}").json()
    assert detail["reimbursed_on"] == bill.updated_at.date().isoformat()
    assert detail["reimbursement_due"] is None
    listed = call(t["m_maya"], "get", "/claims").json()["results"][0]
    assert listed["reimbursed_on"] == detail["reimbursed_on"]


# ---- T15 / T21: one record per Idempotency-Key ---------------------------------------------------


def test_claim_create_is_idempotent_per_key(t: dict[str, Any]) -> None:
    c = t["m_maya"]
    first = call(c, "post", "/claims", claim_payload(t), HTTP_IDEMPOTENCY_KEY="job-1")
    again = call(c, "post", "/claims", claim_payload(t), HTTP_IDEMPOTENCY_KEY="job-1")
    assert first.status_code == again.status_code == 201
    assert first.json()["id"] == again.json()["id"]
    assert again.headers["Idempotent-Replayed"] == "true"
    other = call(c, "post", "/claims", claim_payload(t), HTTP_IDEMPOTENCY_KEY="job-2")
    assert other.json()["id"] != first.json()["id"]
    with org_context(t["org"]):
        assert ExpenseClaim.objects.filter(claimant=t["u_maya"]).count() == 2
    # a refused create (no lines' date) frees the key: the corrected retry makes the claim
    bad = dict(claim_payload(t), lines=[{"kind": "receipt"}])
    assert call(c, "post", "/claims", bad, HTTP_IDEMPOTENCY_KEY="job-3").status_code == 400
    fixed = call(c, "post", "/claims", claim_payload(t), HTTP_IDEMPOTENCY_KEY="job-3")
    assert fixed.status_code == 201


def test_time_entry_create_is_idempotent_per_key(t: dict[str, Any]) -> None:
    c = t["m_maya"]
    body = {"project": str(t["project"].public_id), "date": "2026-11-24", "minutes": 90}
    first = call(c, "post", "/timesheets", body, HTTP_IDEMPOTENCY_KEY="entry-1")
    again = call(c, "post", "/timesheets", body, HTTP_IDEMPOTENCY_KEY="entry-1")
    assert first.status_code == again.status_code == 201, first.content[:300]
    assert first.json()["id"] == again.json()["id"]
    with org_context(t["org"]):
        assert TimeEntry.objects.filter(user=t["u_maya"]).count() == 1
    call(c, "post", "/timesheets", body, HTTP_IDEMPOTENCY_KEY="entry-2")
    with org_context(t["org"]):
        assert TimeEntry.objects.filter(user=t["u_maya"]).count() == 2


# ---- T22 -----------------------------------------------------------------------------------------


def test_profile_position_department_manager_and_no_sin(t: dict[str, Any]) -> None:
    with org_context(t["org"]):
        pii.set_sin(t["maya"], "046454286")
        department = Department.objects.create(organisation=t["org"], code="REN", name="Renos")
        position = Position.objects.create(
            organisation=t["org"], department=department, title="Site lead"
        )
        assignments.assign(t["maya"], position, t["omar"], dt.date(2026, 1, 5))
    body = call(t["m_maya"], "get", "/profile").json()
    assert (body["position"], body["department"]) == ("Site lead", "Renos")
    assert body["manager"] == t["omar"].display_name
    assert "sin" not in body and "046454286" not in json.dumps(body)
    # nobody assigned: the three are null
    other = call(t["m_omar"], "get", "/profile").json()
    assert (other["position"], other["department"], other["manager"]) == (None, None, None)


# ---- T18 -----------------------------------------------------------------------------------------


def test_resubmitting_a_rejected_claim_records_a_new_submission(t: dict[str, Any]) -> None:
    from numo9.audit.models import AuditEvent

    claim = submitted_claim(t)
    expense_claims.reject(claim, t["dana"], "Missing receipt")
    edited = call(t["m_maya"], "patch", f"/claims/{claim.public_id}", claim_payload(t))
    assert edited.status_code == 200
    again = call(t["m_maya"], "post", f"/claims/{claim.public_id}/resubmit")
    assert again.status_code == 200 and again.json()["status"] == "submitted"
    with org_context(t["org"]):
        submissions = AuditEvent.objects.filter(
            action="purchases.expenseclaim.submitted", object_id=str(claim.public_id)
        )
        assert submissions.count() == 2  # the first submission and the resubmission
