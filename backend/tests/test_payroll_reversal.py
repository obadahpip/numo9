"""N-02-T11 — reversal run: full negation of a posted run, linked to it.

Acceptance: the reversal journal nets the original to zero. Also: the reversal run (type, link,
negated lines, items and totals, posted at once), the original voided and its period free again,
a paid run can be reversed, refusals (not posted, twice, a reversal, no reason, Payroll lock date
on the reversal date), reversal dated another day.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from decimal import Decimal
from typing import Any

import pytest

from numo9.ledger.models import JournalLine, JournalStatus
from numo9.orgsettings.models import LockDate
from numo9.payroll.models import PayItemKind, PayRun, PayRunStatus, PayRunType
from numo9.payroll.population import create_regular_run
from numo9.payroll.posting import PayrollLocked, post
from numo9.payroll.reversal import reverse
from numo9.payroll.runs import PayRunRefused, mark_paid
from numo9.tenancy.context import org_context
from tests.payroll_run_helpers import PERIOD, approved_run, chart_org, payroll_team

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    team = payroll_team(org)
    posted = post(approved_run(org, team), team["dana"]).run
    return {"org": org, "run": posted, **team}


def test_reversal_journal_nets_the_original_to_zero(ctx: dict[str, Any]) -> None:
    original = ctx["run"]
    reversal = reverse(original, ctx["omar"], "Wrong salary for Maya")
    with org_context(ctx["org"]):
        net: dict[tuple[str, int | None], Decimal] = defaultdict(Decimal)
        for line in JournalLine.objects.filter(entry__in=[original.journal, reversal.journal]):
            net[(line.account.code, line.contact_id)] += line.debit - line.credit
        assert net and all(value == 0 for value in net.values())
        assert reversal.journal is not None and original.journal is not None
        assert reversal.journal.reversal_of == original.journal
        original.journal.refresh_from_db()
        assert original.journal.status == JournalStatus.REVERSED
        assert reversal.journal.lines.count() == original.journal.lines.count()


def test_reversal_run_negates_every_line(ctx: dict[str, Any]) -> None:
    original = ctx["run"]
    reversal = reverse(original, ctx["omar"], "Wrong salary for Maya")
    assert (reversal.run_type, reversal.reverses, reversal.status) == (
        PayRunType.REVERSAL,
        original,
        PayRunStatus.POSTED,
    )
    assert reversal.number == "2026-02" and reversal.note == "Wrong salary for Maya"
    assert reversal.pay_date == original.pay_date
    for field in ("gross", "employee_deductions", "employer_contributions", "net"):
        assert getattr(reversal, field) == -getattr(original, field)
    with org_context(ctx["org"]):
        maya = original.lines.order_by("id").first()
        assert maya is not None
        first = sorted((i.line.worker_id, i.kind, i.code, i.amount) for i in maya.items.all())
        copy = reversal.lines.get(worker=maya.worker)
        assert (
            sorted((i.line.worker_id, i.kind, i.code, -i.amount) for i in copy.items.all()) == first
        )
        assert copy.items.get(kind=PayItemKind.EARNING).amount == -maya.gross
    original.refresh_from_db()
    assert original.status == PayRunStatus.VOIDED and original.voided_at is not None
    assert original.reversal == reversal


def test_the_period_is_free_again(ctx: dict[str, Any]) -> None:
    reverse(ctx["run"], ctx["omar"], "Redo the run")
    again = create_regular_run(ctx["run"].schedule, *PERIOD, user=ctx["dana"])
    assert again.status == PayRunStatus.DRAFT and again.run_type == PayRunType.REGULAR


def test_a_paid_run_can_be_reversed_on_another_day(ctx: dict[str, Any]) -> None:
    paid = mark_paid(ctx["run"])
    reversal = reverse(paid, ctx["omar"], "Paid twice by mistake", date=dt.date(2026, 12, 18))
    assert reversal.pay_date == dt.date(2026, 12, 18)
    assert reversal.journal is not None and reversal.journal.date == dt.date(2026, 12, 18)


def test_refusals(ctx: dict[str, Any]) -> None:
    with pytest.raises(PayRunRefused) as caught:
        reverse(ctx["run"], ctx["omar"], "")
    assert caught.value.code == "payroll.run.reason_required"
    reversal = reverse(ctx["run"], ctx["omar"], "Wrong salary")
    for target, rule in (
        (ctx["run"], "payroll.run.already_reversed"),
        (reversal, "payroll.run.reversal_of_reversal"),
    ):
        with pytest.raises(PayRunRefused) as caught:
            reverse(target, ctx["omar"], "Again please")
        assert caught.value.code == rule
    draft = create_regular_run(ctx["run"].schedule, *PERIOD, user=ctx["dana"])
    with pytest.raises(PayRunRefused) as caught:
        reverse(draft, ctx["omar"], "Not posted")
    assert caught.value.code == "payroll.run.not_posted"


def test_payroll_lock_date_on_the_reversal_date(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        LockDate(
            organisation=ctx["org"], module="payroll", level="everyone", date=dt.date(2026, 12, 15)
        ).save()
    with pytest.raises(PayrollLocked):
        reverse(ctx["run"], ctx["omar"], "Wrong salary")
    reversal = reverse(ctx["run"], ctx["omar"], "Wrong salary", date=dt.date(2026, 12, 16))
    assert reversal.status == PayRunStatus.POSTED
    with org_context(ctx["org"]):
        assert PayRun.objects.get(pk=ctx["run"].pk).status == PayRunStatus.VOIDED
