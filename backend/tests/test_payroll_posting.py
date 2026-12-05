"""N-02-T10 — posting a pay run: one balanced ``payroll`` journal through the C-02 posting
engine (lines per mapping, department tracking, employee contact per line — gap-33), Payroll lock
date, idempotency key, row lock.

Acceptance: double post (2 parallel requests) → one journal. Also: the journal's type, category,
date, source and lines; contact created and linked for a worker without one; department
tracking; a repeated post returns the first result, another key is refused; the Payroll lock
date and the GL lock date refuse with the payroll wording; missing GL mapping; only approved runs
post; a stale run doesn't; the posting is audited.
"""

from __future__ import annotations

import threading
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection

from numo9.audit.models import AuditEvent
from numo9.ledger.models import JournalEntry
from numo9.orgsettings.models import LockDate
from numo9.payroll.glmap import GLMappingMissing
from numo9.payroll.models import PayrollGLMap, PayRun, PayRunStatus
from numo9.payroll.posting import PayrollLocked, post
from numo9.payroll.runs import PayRunRefused, send_back
from numo9.tenancy.context import org_context
from tests.payroll_run_helpers import PAY_DATE, approved_run, chart_org, payroll_team

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    team = payroll_team(org)
    return {"org": org, "run": approved_run(org, team), **team}


def journal_lines(entry: JournalEntry) -> list[tuple[str, str, str, str, dict[str, str]]]:
    with org_context(entry.organisation):
        return [
            (
                line.account.code,
                f"{line.debit:.2f}",
                f"{line.credit:.2f}",
                line.contact.display_name if line.contact else "",
                line.tracking,
            )
            for line in entry.lines.select_related("account", "contact").order_by("line_no")
        ]


def test_post_creates_one_balanced_payroll_journal(ctx: dict[str, Any]) -> None:
    result = post(ctx["run"], ctx["dana"])
    assert result.created
    entry, pay_run = result.journal, result.run
    assert pay_run.status == PayRunStatus.POSTED and pay_run.journal == entry
    assert (
        pay_run.posted_by == ctx["dana"]
        and pay_run.posting_key == f"payroll.run:{pay_run.public_id}"
    )
    assert (entry.type, entry.journal_type, entry.date) == ("payroll", "payroll", PAY_DATE)
    assert (entry.source_type, entry.source_id) == ("payroll.payrun", str(pay_run.public_id))
    assert entry.narration == "Pay run 2026-01 · 2026-11-22 – 2026-12-05"
    ops = {"department": "OPS"}
    assert journal_lines(entry) == [
        ("6300", "2818.33", "0.00", "Maya Chen", ops),
        ("2210", "0.00", "286.54", "Maya Chen", ops),
        ("2220", "0.00", "102.31", "Maya Chen", ops),
        ("2230", "0.00", "382.10", "Maya Chen", ops),
        ("2200", "0.00", "2047.38", "Maya Chen", ops),
        ("6300", "3760.64", "0.00", "Omar Haddad", {}),
        ("2210", "0.00", "286.54", "Omar Haddad", {}),
        ("2220", "0.00", "102.31", "Omar Haddad", {}),
        ("2230", "0.00", "382.10", "Omar Haddad", {}),
        ("2200", "0.00", "2989.69", "Omar Haddad", {}),
    ]
    rows = journal_lines(entry)
    debits = sum(Decimal(r[1]) for r in rows)
    assert (
        debits == sum(Decimal(r[2]) for r in rows) == pay_run.gross + pay_run.employer_contributions
    )
    # gap-33: the contact on each line is the worker's own, now linked to the worker record
    with org_context(ctx["org"]):
        maya_line = pay_run.lines.select_related("worker__contact").get(
            worker__legal_first_name="Maya"
        )
        assert maya_line.worker.contact is not None
        assert maya_line.worker.contact.roles == ["employee"]
        assert entry.lines.filter(contact=maya_line.worker.contact).count() == 5


def test_a_run_posts_once(ctx: dict[str, Any]) -> None:
    first = post(ctx["run"], ctx["dana"])
    again = post(ctx["run"], ctx["dana"])  # a double click / retried request
    assert not again.created and again.journal == first.journal
    with pytest.raises(PayRunRefused) as caught:
        post(ctx["run"], ctx["dana"], idempotency_key="another-request")
    assert caught.value.code == "payroll.run.already_posted"
    with org_context(ctx["org"]):
        assert JournalEntry.objects.filter(source_type="payroll.payrun").count() == 1


@pytest.mark.parametrize("module", ["payroll", "gl"])
def test_lock_date_refuses_with_payroll_wording(ctx: dict[str, Any], module: str) -> None:
    with org_context(ctx["org"]):
        LockDate(organisation=ctx["org"], module=module, level="everyone", date=PAY_DATE).save()
    with pytest.raises(PayrollLocked) as caught:
        post(ctx["run"], ctx["dana"])
    detail = caught.value.detail
    label = "Payroll" if module == "payroll" else "General ledger"
    assert str(detail["detail"]) == (  # type: ignore[index, call-overload]
        f"This pay run can't be posted because the {label} lock date is 2026-12-11. Ask an "
        "adviser to move the lock date or change the pay date."
    )
    assert caught.value.status_code == 409
    ctx["run"].refresh_from_db()
    assert ctx["run"].status == PayRunStatus.APPROVED and ctx["run"].journal is None


def test_missing_mapping_blocks_the_posting(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        PayrollGLMap.objects.all().delete()
    with pytest.raises(GLMappingMissing) as caught:
        post(ctx["run"], ctx["dana"])
    assert "Gross wages expense" in caught.value.message % caught.value.params


def test_only_approved_runs_post(ctx: dict[str, Any]) -> None:
    send_back(ctx["run"], ctx["omar"], "Check the hours")
    with pytest.raises(PayRunRefused) as caught:
        post(ctx["run"], ctx["dana"])
    assert caught.value.code == "payroll.run.illegal_transition"


def test_posting_is_audited(ctx: dict[str, Any]) -> None:
    result = post(ctx["run"], ctx["dana"])
    with org_context(ctx["org"]):
        posted = AuditEvent.objects.filter(
            action="ledger.journalentry.posted", object_id=str(result.journal.public_id)
        ).first()
        assert posted is not None and posted.meta["type"] == "payroll"
        changes = list(
            AuditEvent.objects.filter(object_id=str(result.run.public_id))
            .order_by("id")
            .values_list("changes", flat=True)
        )
    assert any(c.get("status") == ["approved", "posted"] for c in changes)


@pytest.mark.django_db(transaction=True)
def test_two_parallel_posts_make_one_journal() -> None:
    org = chart_org("Race Ltd.")
    team = payroll_team(org)
    pay_run = approved_run(org, team)
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []
    results: list[Any] = []

    def request() -> None:
        try:
            barrier.wait(timeout=10)
            results.append(post(PayRun._base_manager.get(pk=pay_run.pk), team["dana"]))
        except BaseException as error:  # noqa: BLE001 — reported below
            errors.append(error)
        finally:
            connection.close()

    threads = [threading.Thread(target=request) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=120)
    assert errors == []
    assert sorted(r.created for r in results) == [False, True]
    assert len({r.journal.pk for r in results}) == 1
    with org_context(org):
        assert JournalEntry.objects.filter(source_type="payroll.payrun").count() == 1
        assert PayRun.objects.get(pk=pay_run.pk).status == PayRunStatus.POSTED
