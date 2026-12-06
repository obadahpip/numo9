"""M-04-T14 — hire → checklist → TD1 → active; terminate → final run draft.

Functional scenario on what exists on this branch (Maya Chen, Ontario, hired 5 Jan 2026):
- hire: the draft worker is activated (M-01 lifecycle) → the job creates "Standard onboarding"
  (10 tasks with due dates) → payroll completes the paperwork tasks, the TD1 task (by hand: the
  TD1 records are M-04-T04 … T06) and the safety orientation; the employee submits direct deposit
  with a void cheque and HR verifies it (the task completes itself) → every required task done:
  the checklist is complete and the worker is Active with direct deposit;
- terminate: last day 18 Dec 2026 → the job creates "Standard offboarding" with the final pay,
  vacation payout and ROE tasks open, required and due 25 Dec / 23 Dec; the worker is Terminated
  with the period closed; the checklist stays open until those are done.

Not executable yet: "TD1 → active" with the TD1 record and the "TD1 missing" default
(M-04-T04 … T06), and "final run draft" (the off-cycle final-pay run is N-02, the offboarding
wizard M-04-T09). Integration points: the offboarding checklist's final_pay / vacation_payout /
roe tasks (codes) are what N-02 / N-09 complete; numo9.people.signals.worker_terminated is where
the wizard / N-02 hook the final-run draft.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from numo9.accounts.models import User
from numo9.files.models import Document, DocumentStatus
from numo9.people import checklists, direct_deposit, lifecycle, pii
from numo9.people.checklist_models import WorkerChecklist
from numo9.people.models import EmploymentPeriod, Worker
from numo9.people.tasks import instantiate_checklist
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.job_helpers import deliver
from tests.people_helpers import SIN_A, link_matching, worker

pytestmark = pytest.mark.django_db
D = dt.date
JOB = "numo9.people.instantiate_checklist"


def user(email: str, name: str) -> User:
    return User.objects.create_user(email=email, password="x" * 12, name=name)


def last_job(sent: list[dict[str, Any]]) -> dict[str, Any]:
    return [m for m in sent if m["task"] == JOB][-1]


def test_hire_checklist_td1_active_then_terminate(sent: list[dict[str, Any]]) -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    dana, omar, maya_user = (
        user("dana@mapleandpine.ca", "Dana Owen"),
        user("omar@mapleandpine.ca", "Omar Haddad"),
        user("maya.chen@mapleandpine.ca", "Maya Chen"),
    )
    maya = worker(org, sin=SIN_A)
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
        checklists.complete_item(
            checklists.item_by_code(onboarding, "td1"), dana, note="TD1 and TD1ON signed, BPA only"
        )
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

        lifecycle.terminate(maya, D(2026, 12, 18), "Resigned")
    assert deliver(instantiate_checklist, last_job(sent))["items"] == 9
    with org_context(org):
        offboarding = WorkerChecklist.objects.get(worker=maya, kind="offboarding")
        assert offboarding.anchor_date == D(2026, 12, 18) and offboarding.status == "open"
        due = {i.code: (i.due_date, i.required, i.status) for i in checklists.items(offboarding)}
        assert due["final_pay"] == (D(2026, 12, 25), True, "open")
        assert due["vacation_payout"] == (D(2026, 12, 25), True, "open")
        assert due["roe"] == (D(2026, 12, 23), True, "open")
        maya.refresh_from_db()
        assert maya.status == "terminated" and maya.termination_date == D(2026, 12, 18)
        period = EmploymentPeriod.objects.get(worker=maya)
        assert period.end_date == D(2026, 12, 18) and period.termination_reason == "Resigned"
        assert checklists.progress(offboarding).required_open == 5
