"""Y-03-T23 — employee self-service notifications (``numo9.people.self_service_notices``): stub
ready, slips issued, claim approved / rejected / reimbursed, the Friday timesheet reminder — each
once where it should be, each with the self-service link the app opens (``/o/<org>/me/…``); the
employee's copy of a leave decision links to their self-service; every message has French text.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.notifications.models import Notification
from numo9.notifications.texts import render
from numo9.payroll import stubs
from numo9.payroll.models import PayStub, PayStubStatus
from numo9.people import self_service_notices as notices
from numo9.purchases import expense_claims
from numo9.purchases.models import Bill, BillStatus, ExpenseClaim
from numo9.rbac.models import ApprovalLimit
from numo9.tenancy.context import org_context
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


def test_claim_approved_then_reimbursed_told_once(
    t: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    claim = submitted_claim(t)
    with django_capture_on_commit_callbacks(execute=True):
        approved = expense_claims.approve(claim, t["dana"])
    (note,) = inbox(t, "maya", "notifications.self_service.claim_approved")
    assert note.link == f"/o/{t['org'].public_id}/me/claims?claim={claim.public_id}"
    title, _ = render(note.title_key, note.body_params, "en-ca")
    assert title == f"Your expense claim {approved.number} was approved"
    assert inbox(t, "dana", "notifications.self_service.claim_approved") == []
    with org_context(t["org"]):
        bill = Bill.objects.get(pk=approved.bill_id)
    # the reimbursement bill is paid (saved the way bill_payments saves it)
    with org_context(t["org"]), django_capture_on_commit_callbacks(execute=True):
        bill.status = BillStatus.PAID
        bill.save(update_fields=["status", "updated_at"])
    (paid,) = inbox(t, "maya", "notifications.self_service.claim_reimbursed")
    assert paid.link == note.link
    # saved as paid again (reopened and paid): told once
    with org_context(t["org"]), django_capture_on_commit_callbacks(execute=True):
        bill.save(update_fields=["status", "updated_at"])
    assert len(inbox(t, "maya", "notifications.self_service.claim_reimbursed")) == 1
    # a save that doesn't touch the status tells nobody
    with org_context(t["org"]), django_capture_on_commit_callbacks(execute=True):
        bill.save(update_fields=["updated_at"])
    assert len(inbox(t, "maya", "notifications.self_service.claim_reimbursed")) == 1


def test_rejection_tells_the_claimant_with_the_reason(
    t: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    claim = submitted_claim(t)
    with django_capture_on_commit_callbacks(execute=True):
        expense_claims.reject(claim, t["dana"], "Missing receipt")
    (note,) = inbox(t, "maya", "notifications.self_service.claim_rejected")
    _, body = render(note.title_key, note.body_params, "en-ca")
    assert body.endswith("rejected it: Missing receipt")
    title_fr, _ = render(note.title_key, note.body_params, "fr-ca")
    assert title_fr.startswith("Votre demande de remboursement")
    assert inbox(t, "dana", "notifications.self_service.claim_rejected") == []


# ---- stubs, slips, timesheets, leave -----------------------------------------------------------


def test_stub_ready_told_once_per_stub(t: dict[str, Any]) -> None:
    with org_context(t["org"]):
        batch = stubs.prepare(t["run"], t["dana"])
        PayStub.objects.filter(batch=batch).update(
            status=PayStubStatus.READY, file_key="org/stubs/stub.pdf"
        )
        line = t["run"].lines.get(worker=t["maya"])
    assert notices.stubs_ready(batch) == 2  # Maya and Omar are linked
    assert notices.stubs_ready(batch) == 0  # a retried finish tells nobody again
    (note,) = inbox(t, "maya", "notifications.self_service.stub_ready")
    assert note.link == f"/o/{t['org'].public_id}/me/pay?stub={line.public_id}"
    assert set(note.body_params) == {"pay_date"}  # no amount on a lock screen


def test_slips_issued_told_once(t: dict[str, Any]) -> None:
    assert notices.slips_issued([t["issue_maya"]]) == 1
    assert notices.slips_issued([t["issue_maya"]]) == 0
    (note,) = inbox(t, "maya", "notifications.self_service.slip_issued")
    assert note.link == f"/o/{t['org'].public_id}/me/slips?slip={t['issue_maya'].public_id}"
    title, _ = render(note.title_key, note.body_params, "en-ca")
    assert title == "Your 2025 tax slips are ready"


def test_timesheet_reminder_once_a_week(t: dict[str, Any]) -> None:
    friday = dt.date(2026, 11, 27)
    call(
        t["m_maya"],
        "post",
        "/timesheets",
        {"project": str(t["project"].public_id), "date": "2026-11-24", "duration": "2:30"},
    )
    assert notices.remind_timesheets(friday) == 1
    assert notices.remind_timesheets(friday) == 0
    (note,) = inbox(t, "maya", "notifications.self_service.timesheet_reminder")
    assert note.link == f"/o/{t['org'].public_id}/me/timesheets?week=2026-11-23"
    assert note.body_params == {"week": "2026-11-23", "hours": "2:30"}
    # submitted: nothing left to remind the next week either
    assert inbox(t, "omar", "notifications.self_service.timesheet_reminder") == []


def test_leave_decision_links_to_the_employee_self_service(
    t: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    from numo9.leave import requests
    from numo9.leave.models import LeaveRequest

    made = call(
        t["m_maya"],
        "post",
        "/leave/requests",
        {
            "policy": str(t["vacation"].public_id),
            "start_date": "2027-01-05",
            "end_date": "2027-01-06",
        },
    ).json()
    with org_context(t["org"]):
        row = LeaveRequest.objects.get(public_id=made["id"])
        with django_capture_on_commit_callbacks(execute=True):
            requests.approve(row, t["owner"])
    (note,) = inbox(t, "maya", "notifications.leave.approved")
    assert note.link == f"/o/{t['org'].public_id}/me/leave?request={row.public_id}"


def test_every_new_event_has_a_french_text() -> None:
    for key in (
        notices.STUB_READY,
        notices.SLIP_ISSUED,
        notices.CLAIM_APPROVED,
        notices.CLAIM_REJECTED,
        notices.CLAIM_REIMBURSED,
        notices.TIMESHEET_REMINDER,
    ):
        from numo9.notifications.events import get_event

        title_key = get_event(key).title_key
        params = {
            "pay_date": "2026-12-18",
            "tax_year": "2025",
            "slips": "T4",
            "organisation": "Maple",
            "number": "EXP-0001",
            "person": "Dana",
            "reason": "x",
            "date": "2026-12-18",
            "week": "2026-12-14",
            "hours": "2:30",
        }
        en = render(title_key, params, "en-ca")
        fr = render(title_key, params, "fr-ca")
        assert fr != en, key
