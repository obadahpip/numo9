"""N-02-T08 — pay-run approval with A-03 limits, routing to the next approver over the limit,
notifications (A-07).

Acceptance: a $20,000 limit routes a $24,850.12 run (gross + employer cost) to the next
approver. Gap-40: a $20,000 limit blocks a $20,001 run; the preparer cannot approve. Also: within
the limit, no limit at all, submission notifies who may approve (never the preparer, never
someone whose limit is too low), the preparer hears the approval and a send back with its
reason, the approval history, the limit indicator, a rolled-back action sends nothing.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.notifications.models import Notification
from numo9.notifications.texts import render
from numo9.payroll.approvals import approval_status, approve, send_back, submit_for_approval
from numo9.payroll.models import ApprovalAction, PayRunApproval, PayRunStatus
from numo9.payroll.runs import calculate
from numo9.rbac.approvals import ApprovalLimitExceeded
from numo9.rbac.duties import SelfApprovalRefused
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_run_helpers import payroll_team, priced_run

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    return {"org": org, **payroll_team(org)}


def submitted(ctx: dict[str, Any], gross: str, employer: str = "0.00") -> Any:
    pay_run = priced_run(ctx["org"], gross, employer, created_by=ctx["dana"])
    return submit_for_approval(calculate(pay_run, ctx["dana"]), ctx["dana"])


def inbox(ctx: dict[str, Any], key: str) -> list[tuple[str, str, str]]:
    with org_context(ctx["org"]):
        rows = Notification.objects.filter(recipient=ctx[key]).order_by("pk")
        return [(n.title_key, *render(n.title_key, n.body_params)) for n in rows]


def steps(pay_run: Any) -> list[str]:
    with org_context(pay_run.organisation):
        return list(
            PayRunApproval.objects.filter(run=pay_run)
            .order_by("id")
            .values_list("action", flat=True)
        )


def test_over_the_limit_routes_to_the_next_approver(
    ctx: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        pay_run = submitted(ctx, "22940.00", "1910.12")
    assert pay_run.approval_amount == Decimal("24850.12")
    with (
        django_capture_on_commit_callbacks(execute=True),
        pytest.raises(ApprovalLimitExceeded) as caught,
    ):
        approve(pay_run, ctx["sam"])
    refused = caught.value
    extra = refused.extra or {}
    assert extra["limit"] == "20000.00" and extra["amount"] == "24850.12"
    assert [a["name"] for a in extra["approvers"]] == ["Omar Haddad"]  # not Dana
    message = str(refused.detail)
    assert "20,000.00" in message and "24,850.12" in message and "Omar Haddad" in message
    pay_run.refresh_from_db()
    assert pay_run.status == PayRunStatus.SUBMITTED  # still waiting — for Omar now
    assert steps(pay_run) == [ApprovalAction.SUBMITTED, ApprovalAction.ROUTED]
    with org_context(ctx["org"]):
        routed = PayRunApproval.objects.get(run=pay_run, action=ApprovalAction.ROUTED)
    assert routed.actor == ctx["sam"] and routed.limit == Decimal("20000.00")
    assert [a["name"] for a in routed.approvers] == ["Omar Haddad"]
    omar = [n for n in inbox(ctx, "omar") if n[0] == "notifications.payroll.routed"]
    assert len(omar) == 1 and "sent to you for approval" in omar[0][1]
    assert "20,000.00" in omar[0][2] and "24,850.12" in omar[0][2]
    # Omar approves within his limit; Dana (the preparer) hears it
    with django_capture_on_commit_callbacks(execute=True):
        approved = approve(pay_run, ctx["omar"])
    assert approved.status == PayRunStatus.APPROVED and approved.approval_limit == Decimal("50000")
    assert [n[0] for n in inbox(ctx, "dana")] == ["notifications.payroll.approved"]


def test_gap_40_limit_blocks_20001_and_preparer_cannot_approve(ctx: dict[str, Any]) -> None:
    pay_run = submitted(ctx, "20001.00")
    with pytest.raises(ApprovalLimitExceeded) as caught:
        approve(pay_run, ctx["sam"])  # limit 20,000.00
    assert (caught.value.extra or {})["amount"] == "20001.00"
    with pytest.raises(SelfApprovalRefused):
        approve(pay_run, ctx["dana"])  # her own run, although her limit (30,000) covers it
    pay_run.refresh_from_db()
    assert pay_run.status == PayRunStatus.SUBMITTED
    exactly = submitted(ctx, "20000.00")
    assert approve(exactly, ctx["sam"]).status == PayRunStatus.APPROVED  # the limit itself is ok


def test_no_limit_no_approval(ctx: dict[str, Any]) -> None:
    pay_run = submitted(ctx, "100.00")
    with pytest.raises(ApprovalLimitExceeded) as caught:
        approve(pay_run, ctx["noor"])
    assert caught.value.get_codes() == "approval.no_limit"
    assert (caught.value.extra or {})["limit"] is None


def test_submission_notifies_who_may_approve(
    ctx: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        pay_run = submitted(ctx, "22940.00", "1910.12")
    omar = inbox(ctx, "omar")
    assert [n[0] for n in omar] == ["notifications.payroll.submitted"]
    assert "waiting for your approval" in omar[0][1] and "Pay run 2026-01" in omar[0][1]
    assert inbox(ctx, "sam") == []  # 20,000 doesn't cover 24,850.12
    assert inbox(ctx, "dana") == []  # never the preparer
    with org_context(ctx["org"]):
        step = PayRunApproval.objects.get(run=pay_run, action=ApprovalAction.SUBMITTED)
    assert step.amount == Decimal("24850.12") and step.actor == ctx["dana"]


def test_send_back_tells_the_preparer_why(
    ctx: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    pay_run = submitted(ctx, "1000.00")
    with django_capture_on_commit_callbacks(execute=True):
        returned = send_back(pay_run, ctx["omar"], "Ryan's overtime is missing")
    assert returned.status == PayRunStatus.CALCULATED
    dana = inbox(ctx, "dana")
    assert [n[0] for n in dana] == ["notifications.payroll.sent_back"]
    assert "Ryan's overtime is missing" in dana[0][2]
    assert steps(returned) == [ApprovalAction.SUBMITTED, ApprovalAction.SENT_BACK]


def test_approval_status_for_the_limit_indicator(ctx: dict[str, Any]) -> None:
    pay_run = submitted(ctx, "22940.00", "1910.12")
    sam = approval_status(pay_run, ctx["sam"])
    assert sam == {
        "amount": "24850.12",
        "limit": "20000.00",
        "within_limit": False,
        "is_preparer": False,
        "next_approvers": [
            {"id": str(ctx["omar"].public_id), "name": "Omar Haddad", "limit": "50000.00"}
        ],
    }
    dana = approval_status(pay_run, ctx["dana"])
    assert dana["within_limit"] and dana["is_preparer"]


def test_rolled_back_approval_sends_nothing(
    ctx: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    pay_run = submitted(ctx, "100.00")
    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        approve(pay_run, ctx["omar"])
    assert len(callbacks) == 1  # queued for commit, not sent inside the transaction
    assert inbox(ctx, "dana") == []
