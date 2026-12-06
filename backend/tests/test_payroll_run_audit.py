"""N-02-T20 — audit hooks (A-04) for every pay-run transition.

Acceptance: audit rows per transition. Also: each event carries the status change, the person
and its meta (limit, journal, reason, reversal); routing over the limit and the reversal run have
their own events; the generic field diff no longer duplicates workflow changes; the audit viewer
labels the events and lists them under ``?scope=payroll``.
"""

from __future__ import annotations

from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.audit.presenter import action_label
from numo9.audit.query import SCOPES
from numo9.payroll.approvals import approve, send_back, submit_for_approval
from numo9.payroll.posting import post
from numo9.payroll.reversal import reverse
from numo9.payroll.runs import calculate, mark_paid
from numo9.rbac.approvals import ApprovalLimitExceeded
from numo9.tenancy.context import org_context
from tests.payroll_run_helpers import approved_run, chart_org, payroll_team, priced_run

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    return {"org": org, **payroll_team(org)}


def events(run: Any) -> list[AuditEvent]:
    with org_context(run.organisation):
        return list(
            AuditEvent.objects.filter(object_type="payroll.PayRun", object_id=str(run.public_id))
            .select_related("actor_user")
            .order_by("id")
        )


def test_every_transition_writes_one_audit_row(ctx: dict[str, Any]) -> None:
    pay_run = priced_run(ctx["org"], "22940.00", "1910.12", created_by=ctx["dana"])
    pay_run = calculate(pay_run, ctx["dana"])
    pay_run = submit_for_approval(pay_run, ctx["dana"])
    with pytest.raises(ApprovalLimitExceeded):
        approve(pay_run, ctx["sam"])
    pay_run = send_back(pay_run, ctx["omar"], "Ryan's overtime is missing")
    pay_run = submit_for_approval(calculate(pay_run, ctx["dana"]), ctx["dana"])
    pay_run = approve(pay_run, ctx["omar"])
    posted = post(pay_run, ctx["dana"])
    paid = mark_paid(posted.run, ctx["dana"])
    reversal = reverse(paid, ctx["omar"], "Paid the wrong period")
    rows = events(pay_run)
    assert [
        (e.action, e.changes.get("status"), e.actor_user.name if e.actor_user else None)
        for e in rows
    ] == [
        ("payroll.payrun.created", None, None),  # no request: the actor comes from the context
        ("payroll.payrun.calculated", ["draft", "calculated"], "Dana Lee"),
        ("payroll.payrun.submitted", ["calculated", "submitted"], "Dana Lee"),
        ("payroll.payrun.routed", None, "Sam Patel"),
        ("payroll.payrun.sent_back", ["submitted", "calculated"], "Omar Haddad"),
        ("payroll.payrun.calculated", None, "Dana Lee"),  # recalculated: status unchanged
        ("payroll.payrun.submitted", ["calculated", "submitted"], "Dana Lee"),
        ("payroll.payrun.approved", ["submitted", "approved"], "Omar Haddad"),
        ("payroll.payrun.posted", ["approved", "posted"], "Dana Lee"),
        ("payroll.payrun.paid", ["posted", "paid"], "Dana Lee"),
        ("payroll.payrun.voided", ["paid", "voided"], "Omar Haddad"),
    ]
    by_action = {e.action: e for e in rows}
    assert by_action["payroll.payrun.routed"].meta["limit"] == "20000.00"
    assert by_action["payroll.payrun.routed"].meta["approvers"] == ["Omar Haddad"]
    assert by_action["payroll.payrun.sent_back"].meta["reason"] == "Ryan's overtime is missing"
    assert by_action["payroll.payrun.approved"].meta["limit"] == "50000.00"
    assert by_action["payroll.payrun.posted"].meta["journal"] == posted.journal.number
    assert by_action["payroll.payrun.voided"].meta["reversal"] == reversal.number
    assert all(e.meta["number"] == pay_run.number for e in rows[1:])
    assert by_action["payroll.payrun.approved"].meta["approval_amount"] == "24850.12"
    # the reversal run: created, then its own posting event
    assert [e.action for e in events(reversal)] == [
        "payroll.payrun.created",
        "payroll.payrun.reversal_posted",
    ]
    assert events(reversal)[1].meta["reverses"] == pay_run.number


def test_no_duplicate_generic_diff_for_workflow_fields(ctx: dict[str, Any]) -> None:
    pay_run = approved_run(ctx["org"], ctx)
    post(pay_run, ctx["dana"])
    assert not [e for e in events(pay_run) if e.action == "payroll.payrun.updated"]


def test_audit_viewer_labels_and_scope() -> None:
    assert action_label("payroll.payrun.posted") == "Pay run posted"
    assert action_label("payroll.payrun.routed") == (
        "Pay run sent to the next approver (over the limit)"
    )
    assert "payroll.PayRun" in SCOPES["payroll"] and "payroll.WorkerPay" in SCOPES["payroll"]


def test_stub_and_tieout_labels_in_both_languages() -> None:
    """N-05-T11: the stub and tie-out events are labelled in English and French."""
    from django.utils import translation

    assert action_label("payroll.payrun.stubs_generated") == "Pay stubs generated"
    assert action_label("payroll.payrun.stubs_reissued") == "Pay stubs re-issued"
    assert action_label("payroll.payrun.tieout_failed") == (
        "Payroll register doesn't tie to the journal"
    )
    with translation.override("fr-ca"):
        assert action_label("payroll.payrun.stubs_generated") == "Talons de paie produits"
        assert action_label("payroll.payrun.tieout_failed") == (
            "Le registre de paie ne concorde pas avec l’écriture"
        )
    assert "payroll.PayStub" in SCOPES["payroll"]
