"""M-04-T14 — hire → checklist → TD1 → active; terminate → final run draft.

Functional scenario through the real services, signal → job path included (Maya Chen, Ontario,
hired 5 Jan 2026, Maple & Pine Supply Co.):
- hire: the draft worker is activated (M-01 lifecycle) → the job creates "Standard onboarding"
  (10 tasks with due dates) → payroll completes the paperwork tasks; the first pay run's pre-flight
  warns "TD1 missing" (M-04-T06) until payroll captures the federal TD1 and the TD1ON (M-04-T04),
  which completes the TD1 task by itself; the employee submits direct deposit with a void cheque
  and another person verifies it (the task completes itself); the safety orientation is done →
  every required task done: the checklist is complete and the worker is Active with direct deposit
  and both TD1 forms on file;
- terminate: the offboarding wizard (M-04-T09) with last day Fri 18 Dec 2026 and reason E00 →
  the worker is Terminated with the employment period closed; the job creates nothing new (the
  wizard created "Standard offboarding" at once: final pay, vacation payout and ROE tasks open,
  required, due 25 / 25 / 23 Dec); the **final run draft** exists — an off-cycle termination run
  in draft paying the vacation balance (N-13 "Vacation pay on termination"), pay date Thu 24 Dec
  (Christmas moves the schedule's pay date to the business day before) — and the ROE draft with
  reason E00.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.accounts.models import User
from numo9.files.models import Document, DocumentStatus
from numo9.leave import ledger
from numo9.leave.models import EntryKind
from numo9.payroll.models import PayRun
from numo9.people import checklists, direct_deposit, lifecycle, offboarding, pii, td1
from numo9.people.checklist_models import WorkerChecklist
from numo9.people.models import EmploymentPeriod, Worker
from numo9.people.tasks import instantiate_checklist
from numo9.roe.models import ROE
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.job_helpers import deliver
from tests.leave_helpers import policy
from tests.payroll_run_helpers import schedule, worker_pay
from tests.people_helpers import link_matching
from tests.roe_helpers import roe_worker
from tests.roe_payroll_helpers import payroll_org, regular_runs

pytestmark = pytest.mark.django_db
D = dt.date
M = Decimal
JOB = "numo9.people.instantiate_checklist"
LAST_DAY = D(2026, 12, 18)


def user(email: str, name: str) -> User:
    return User.objects.create_user(email=email, password="x" * 12, name=name)


def last_job(sent: list[dict[str, Any]]) -> dict[str, Any]:
    return [m for m in sent if m["task"] == JOB][-1]


def test_hire_checklist_td1_active_then_terminate(sent: list[dict[str, Any]]) -> None:
    org = payroll_org()
    dana, omar, maya_user = (
        user("dana@mapleandpine.ca", "Dana Owen"),
        user("omar@mapleandpine.ca", "Omar Haddad"),
        user("maya.chen@mapleandpine.ca", "Maya Chen"),
    )
    OrganisationMember.objects.create(organisation=org, user=omar, role="owner")
    maya = roe_worker(org)
    OrganisationMember.objects.create(organisation=org, user=maya_user, role="employee")
    link_matching(org, [maya], [maya_user])  # self-service: her own linked user (M-06)
    assert maya.status == "draft"
    with org_context(org):
        lifecycle.activate(maya)  # the hire
    assert deliver(instantiate_checklist, last_job(sent))["items"] == 10
    with org_context(org):
        onboarding = WorkerChecklist.objects.get(worker=maya, kind="onboarding")
        assert checklists.progress(onboarding).required_open == 4
        for code in ("offer_letter", "sin_address"):
            checklists.complete_item(checklists.item_by_code(onboarding, code), dana)

        # TD1: the first pay date warns until both forms are captured
        first_pay = D(2026, 1, 16)
        (warning,) = td1.missing_td1([maya], first_pay)
        assert warning.forms == ("TD1", "TD1ON")
        td1.capture(maya, "FED", 2026, "16452.00", user=dana, lines={"basic_personal": "16452"})
        assert checklists.item_by_code(onboarding, "td1").status == "open"  # TD1ON still missing
        td1.capture(maya, "ON", 2026, "12989.00", user=dana)
        assert td1.missing_td1([maya], first_pay) == [] and td1.has_td1(maya, first_pay)
        assert checklists.item_by_code(onboarding, "td1").status == "done"

        cheque = Document.objects.create(
            organisation=org,
            file_key="org/void.pdf",
            name="void-cheque.pdf",
            mime="application/pdf",
            size=40_000,
            status=DocumentStatus.CLEAN,
        )
        submission = direct_deposit.submit(
            maya, "003", "12345", "0004521", maya_user, "self_service", document=cheque
        )
        direct_deposit.verify(submission, omar)
        onboarding.refresh_from_db()
        assert onboarding.status == "open"  # safety orientation still to do
        checklists.complete_item(checklists.item_by_code(onboarding, "safety"), omar)
        onboarding.refresh_from_db()
        assert onboarding.status == "complete"
        progress = checklists.progress(onboarding)
        assert (progress.done, progress.total, progress.required_open) == (5, 10, 0)
        maya = Worker.objects.get(pk=maya.pk)
        assert maya.status == "active" and maya.pay_method == "direct_deposit"
        assert pii.bank_masked(maya) == "•••• 4521" and direct_deposit.status(maya) == "verified"

    # Payroll history: bi-weekly 68,000.00, Ontario vacation 4 % with 1,248.40 in the bank
    sched = schedule(org)
    worker_pay(org, maya, sched)
    vacation = policy(org)
    with org_context(org):
        ledger.post(
            maya,
            vacation,
            EntryKind.ACCRUAL,
            effective_date=D(2026, 10, 1),
            days=M("5"),
            amount=M("1248.40"),
        )
    regular_runs(org, maya, sched, D(2026, 11, 22), D(2026, 12, 5), [("salary", "2615.38")])

    # Terminate through the offboarding wizard
    result = offboarding.complete(
        maya, offboarding.Plan(last_day=LAST_DAY, reason_code="E00", note="Resigned"), omar
    )
    assert result.run is not None and result.roe is not None and result.skipped == {}
    assert deliver(instantiate_checklist, last_job(sent))["items"] == 9  # the same checklist
    with org_context(org):
        off = WorkerChecklist.objects.get(worker=maya, kind="offboarding")
        assert off.pk == result.checklist.pk
        assert off.anchor_date == LAST_DAY and off.status == "open"
        due = {i.code: (i.due_date, i.required, i.status) for i in checklists.items(off)}
        assert due["final_pay"] == (D(2026, 12, 25), True, "open")
        assert due["vacation_payout"] == (D(2026, 12, 25), True, "open")
        assert due["roe"] == (D(2026, 12, 23), True, "open")
        assert checklists.progress(off).required_open == 5
        maya.refresh_from_db()
        assert maya.status == "terminated" and maya.termination_date == LAST_DAY
        period = EmploymentPeriod.objects.get(worker=maya)
        assert period.end_date == LAST_DAY
        assert period.termination_reason == "E00 · Quit — Resigned"

        # the final run draft
        run = PayRun.objects.get(pk=result.run.pk)
        assert (run.run_type, run.status) == ("termination", "draft")
        assert (run.period_end, run.pay_date) == (LAST_DAY, D(2026, 12, 24))
        line = run.lines.get()
        assert line.worker_id == maya.pk
        assert [(i.code, i.amount) for i in line.items.all()] == [("vacation_pay", M("1248.40"))]
        roe = ROE.objects.get(pk=result.roe.pk)
        assert (roe.status, roe.reason.code, roe.worker_id) == ("draft", "E00", maya.pk)
    assert offboarding.self_service_ends_on(maya) == D(2027, 3, 18)
