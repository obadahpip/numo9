"""N-02-T05 — pay-run state machine: transitions and guards (stale on edit, preparer ≠ approver).

Acceptance: illegal transitions are rejected. Also: the transition table, the happy path,
calculate on an empty run, stale on edit (status kept, submit refused until recalculated), edits
refused once submitted, negative net pay, the preparer (creator or submitter) can't approve,
send back with a reason, calculators hook, mark paid, discard frees the period, allowed actions.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.payroll.models import PayItemKind, PayRun, PayRunLine, PayRunStatus
from numo9.payroll.runs import (
    CALCULATORS,
    TRANSITIONS,
    PayRunRefused,
    add_item,
    allowed_actions,
    approve,
    calculate,
    can_transition,
    change_item,
    discard,
    mark_paid,
    remove_item,
    remove_line,
    send_back,
    submit,
)
from numo9.rbac.duties import SelfApprovalRefused
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.payroll_run_helpers import MAYA_ITEMS, line, run, schedule
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db
S = PayRunStatus


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    pay_run = run(org, schedule(org), created_by=who["owner"])
    maya_line = line(pay_run, worker(org), MAYA_ITEMS)
    return {"org": org, "run": pay_run, "line": maya_line, **who}


def code(error: PayRunRefused) -> str:
    return str(error.code)


def test_transition_table() -> None:
    assert can_transition(S.DRAFT, S.CALCULATED)
    assert can_transition(S.CALCULATED, S.CALCULATED)  # recalculate
    assert can_transition(S.APPROVED, S.POSTED) and can_transition(S.PAID, S.VOIDED)
    illegal = [
        (S.DRAFT, S.SUBMITTED),
        (S.DRAFT, S.POSTED),
        (S.CALCULATED, S.APPROVED),
        (S.SUBMITTED, S.POSTED),
        (S.APPROVED, S.PAID),
        (S.POSTED, S.DRAFT),
        (S.VOIDED, S.DRAFT),
    ]
    assert not any(can_transition(a, b) for a, b in illegal)
    assert TRANSITIONS[S.VOIDED] == frozenset()


def test_happy_path(ctx: dict[str, Any]) -> None:
    pay_run = calculate(ctx["run"], ctx["owner"])
    assert pay_run.status == S.CALCULATED and pay_run.calculated_by == ctx["owner"]
    assert pay_run.net == Decimal("2047.38")
    pay_run = submit(pay_run, ctx["owner"])
    assert pay_run.status == S.SUBMITTED and pay_run.submitted_at is not None
    pay_run = approve(pay_run, ctx["adviser"], limit=Decimal("50000"))
    assert pay_run.status == S.APPROVED and pay_run.approved_by == ctx["adviser"]
    assert pay_run.approval_limit == Decimal("50000")
    assert allowed_actions(pay_run) == ["post", "send_back"]


@pytest.mark.parametrize(
    ("action", "rule"),
    [
        (lambda r, c: submit(r, c["owner"]), "payroll.run.illegal_transition"),
        (lambda r, c: approve(r, c["adviser"]), "payroll.run.illegal_transition"),
        (lambda r, c: mark_paid(r), "payroll.run.illegal_transition"),
        (lambda r, c: send_back(r, c["adviser"], "wrong hours"), "payroll.run.illegal_transition"),
    ],
)
def test_illegal_transitions_from_draft_are_rejected(
    ctx: dict[str, Any], action: Any, rule: str
) -> None:
    with pytest.raises(PayRunRefused) as caught:
        action(ctx["run"], ctx)
    assert code(caught.value) == rule
    ctx["run"].refresh_from_db()
    assert ctx["run"].status == S.DRAFT


def test_illegal_transitions_later_in_the_lifecycle(ctx: dict[str, Any]) -> None:
    pay_run = submit(calculate(ctx["run"]), ctx["owner"])
    for action in (calculate, submit, mark_paid, discard):
        with pytest.raises(PayRunRefused):
            action(pay_run)
    pay_run.refresh_from_db()
    assert pay_run.status == S.SUBMITTED


def test_calculate_needs_a_line(ctx: dict[str, Any]) -> None:
    empty = run(ctx["org"], None, run_type="bonus")
    with pytest.raises(PayRunRefused) as caught:
        calculate(empty)
    assert code(caught.value) == "payroll.run.empty"


def test_editing_a_calculated_run_marks_it_stale(ctx: dict[str, Any]) -> None:
    pay_run = calculate(ctx["run"])
    bonus = add_item(ctx["line"], kind=PayItemKind.EARNING, code="bonus", amount=Decimal("100"))
    pay_run.refresh_from_db()
    assert pay_run.status == S.CALCULATED and pay_run.stale
    assert "submit" not in allowed_actions(pay_run)
    with pytest.raises(PayRunRefused) as caught:
        submit(pay_run)
    assert code(caught.value) == "payroll.run.stale"
    pay_run = calculate(pay_run)
    assert not pay_run.stale and pay_run.gross == Decimal("2715.38")
    change_item(bonus, amount=Decimal("50"))
    pay_run.refresh_from_db()
    assert pay_run.stale
    remove_item(bonus)
    assert submit(calculate(pay_run)).status == S.SUBMITTED


def test_edits_refused_once_submitted(ctx: dict[str, Any]) -> None:
    submit(calculate(ctx["run"]))
    with pytest.raises(PayRunRefused) as caught:
        add_item(ctx["line"], kind=PayItemKind.EARNING, code="bonus", amount=Decimal("1"))
    assert code(caught.value) == "payroll.run.not_editable"
    with pytest.raises(PayRunRefused):
        remove_line(ctx["line"])


def test_negative_net_pay_blocks_submission(ctx: dict[str, Any]) -> None:
    add_item(
        ctx["line"], kind=PayItemKind.DEDUCTION, code="advance_recovery", amount=Decimal("3000")
    )
    pay_run = calculate(ctx["run"])
    with pytest.raises(PayRunRefused) as caught:
        submit(pay_run)
    assert code(caught.value) == "payroll.run.negative_net"
    assert "Maya Chen" in caught.value.message % caught.value.params


def test_preparer_cannot_approve(ctx: dict[str, Any]) -> None:
    # created by the owner: the owner can't approve
    pay_run = submit(calculate(ctx["run"]), ctx["adviser"])
    with pytest.raises(SelfApprovalRefused):
        approve(pay_run, ctx["owner"])
    # submitted by the adviser: the adviser can't either
    with pytest.raises(SelfApprovalRefused):
        approve(pay_run, ctx["adviser"])
    pay_run.refresh_from_db()
    assert pay_run.status == S.SUBMITTED


def test_system_created_run_any_non_submitter_approves(ctx: dict[str, Any]) -> None:
    pay_run = run(ctx["org"], None, run_type="bonus")  # created by a job: no creator
    line(pay_run, worker(ctx["org"], legal_first_name="Omar", email="o@mp.ca"), MAYA_ITEMS)
    submit(calculate(pay_run), ctx["owner"])
    with pytest.raises(SelfApprovalRefused):
        approve(pay_run, ctx["owner"])
    assert approve(pay_run, ctx["adviser"]).status == S.APPROVED


def test_send_back_needs_a_reason_and_clears_the_approval(ctx: dict[str, Any]) -> None:
    pay_run = approve(submit(calculate(ctx["run"]), ctx["owner"]), ctx["adviser"])
    with pytest.raises(PayRunRefused) as caught:
        send_back(pay_run, ctx["adviser"], " ")
    assert code(caught.value) == "payroll.run.reason_required"
    pay_run = send_back(pay_run, ctx["adviser"], "Ryan's overtime is missing")
    assert pay_run.status == S.CALCULATED
    assert pay_run.approved_by is None and pay_run.submitted_by is None


def test_calculators_fill_generated_items(ctx: dict[str, Any]) -> None:
    calls: list[tuple[str, str]] = []

    def fake_engine(pay_run: PayRun, pay_line: PayRunLine) -> None:
        calls.append((pay_run.number, str(pay_line.worker)))

    CALCULATORS.append(fake_engine)
    try:
        calculate(ctx["run"])
    finally:
        CALCULATORS.remove(fake_engine)
    assert calls == [("2026-01", "Maya Chen")]


def test_mark_paid_only_after_posting(ctx: dict[str, Any]) -> None:
    from numo9.ledger.services import post_journal
    from tests.journal_helpers import chart, pay

    pay_run = approve(submit(calculate(ctx["run"]), ctx["owner"]), ctx["adviser"])
    with pytest.raises(PayRunRefused):
        mark_paid(pay_run)
    with org_context(ctx["org"]):
        accounts = chart(ctx["org"])
        entry = post_journal(pay(accounts["rent"], accounts["chequing"], "10.00"))
        PayRun.objects.filter(pk=pay_run.pk).update(status=S.POSTED, journal=entry)
    assert mark_paid(pay_run).status == S.PAID


def test_discard_frees_the_period(ctx: dict[str, Any]) -> None:
    discard(calculate(ctx["run"]))
    with org_context(ctx["org"]):
        assert PayRun.objects.filter(deleted_at__isnull=True).count() == 0
    assert run(ctx["org"], ctx["run"].schedule).number == "2026-02"
