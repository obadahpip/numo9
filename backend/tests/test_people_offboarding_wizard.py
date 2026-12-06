"""M-04-T09 — offboarding wizard: last day, reason (ROE code), final pay off-cycle run draft,
vacation payout, access revocation, ROE draft (``numo9.people.offboarding`` and
``/api/v1/o/<org>/people/offboarding``).

Acceptance: completing the wizard creates the draft final run and the ROE draft; self-service
access ends after the last day + 90 days (slips remain). Also: the state for step 1 (reason codes,
wizard available), the final-pay step (pay date of the period containing the last day, the
vacation bank, timesheet hours after the last day, the regular run covering it), severance on the
run, the vacation payout added by N-13 when Payroll calculates the run, the access / equipment
tasks ticked, the audit event; completing twice reuses the run and the ROE; another last day,
K00 without a note, a pay date before the last day refused; HR without payroll permissions
skips the run and the ROE (tasks stay for Payroll); a contractor gets neither; Payroll can't
complete it; OpenAPI.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.leave import ledger
from numo9.leave.models import EntryKind
from numo9.payroll.models import PayRun
from numo9.payroll.runs import calculate
from numo9.people import offboarding
from numo9.people.checklist_models import WorkerChecklist
from numo9.roe.models import ROE
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.leave_helpers import policy
from tests.payroll_run_helpers import schedule, worker_pay
from tests.roe_payroll_helpers import hire, payroll_org, regular_runs

pytestmark = pytest.mark.django_db
D = dt.date
M = Decimal
LAST_DAY = D(2026, 12, 4)  # Friday, in the bi-weekly period 22 Nov – 5 Dec (pay date Fri 11 Dec)


def member(org: Organisation, email: str, role: str) -> tuple[User, Client]:
    user = User.objects.create_user(email, name=email.split("@")[0].title())
    OrganisationMember.objects.create(organisation=org, user=user, role=role)
    client = Client()
    client.force_login(user)
    return user, client


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = payroll_org()
    sched = schedule(org)
    maya = hire(org)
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
    regular_runs(org, maya, sched, D(2026, 10, 25), D(2026, 11, 21), [("salary", "2615.38")])
    owner, client = member(org, "dana@mapleandpine.ca", "owner")
    return {
        "org": org,
        "maya": maya,
        "owner": owner,
        "client": client,
        "base": f"/api/v1/o/{org.public_id}/people/offboarding",
    }


def post(c: Client, url: str, body: dict[str, Any]) -> Any:
    return c.post(url, body, content_type="application/json")


def plan(maya: Any, **fields: Any) -> dict[str, Any]:
    return {
        "worker": str(maya.public_id),
        "last_day": LAST_DAY.isoformat(),
        "reason_code": "A00",
        "severance": "5000.00",
        "access_revoked": True,
        **fields,
    }


def test_state_and_final_pay_step(ctx: dict[str, Any]) -> None:
    c, base, maya = ctx["client"], ctx["base"], ctx["maya"]
    state = c.get(base, {"worker": str(maya.public_id)}).json()
    assert state["wizard_available"] is True
    assert state["final_run"] is None and state["roe"] is None
    assert state["self_service_ends_on"] is None and state["self_service_days"] == 90
    codes = {r["code"]: r for r in state["reasons"]}
    assert {"A00", "E00", "M00", "K00"} <= set(codes) and codes["K00"]["needs_comment"] is True

    step = c.get(
        f"{base}/preview", {"worker": str(maya.public_id), "last_day": LAST_DAY.isoformat()}
    ).json()
    assert step["employee"] is True and step["schedule"]["name"] == "Bi-weekly staff"
    assert step["pay_date"] == "2026-12-11"
    assert step["regular_run"] is None  # 22 Nov – 5 Dec has no run yet
    assert step["vacation"]["amount"] == "1248.40" and step["vacation"]["days"] == "5"
    assert step["hours_after_last_day"] == "0.00"
    assert step["self_service_ends_on"] == "2027-03-04"
    bad = c.get(f"{base}/preview", {"worker": str(maya.public_id), "last_day": "2020-01-01"})
    assert bad.status_code == 400 and "last_day" in bad.json()


def test_completing_creates_the_final_run_draft_and_the_roe_draft(ctx: dict[str, Any]) -> None:
    """Acceptance."""
    org, c, base, maya = ctx["org"], ctx["client"], ctx["base"], ctx["maya"]
    response = post(c, base, plan(maya))
    assert response.status_code == 201, response.content
    body = response.json()
    result = body["result"]
    assert result["final_run_created"] is True and result["roe_created"] is True
    assert result["skipped"] == {} and result["ticked"] == ["access"]
    assert body["worker"]["status"] == "terminated" and body["last_day"] == "2026-12-04"
    assert body["reason"] == "A00 · Shortage of work / end of contract or season"
    assert body["self_service_ends_on"] == "2027-03-04"
    with org_context(org):
        run = PayRun.objects.get(public_id=result["final_run"]["id"])
        assert (run.run_type, run.status, run.pay_date) == ("termination", "draft", D(2026, 12, 11))
        assert (run.period_start, run.period_end, run.tax_method) == (LAST_DAY, LAST_DAY, "bonus")
        line = run.lines.get()
        assert line.worker_id == maya.pk
        # the vacation payout is added when the worker joins the run (N-13 population hook)
        assert sorted((i.code, i.amount) for i in line.items.all()) == [
            ("severance", M("5000.00")),
            ("vacation_pay", M("1248.40")),
        ]
        roe = ROE.objects.get(public_id=result["roe"]["id"])
        assert (roe.status, roe.reason.code, roe.pay_period_type) == ("draft", "A00", "B")
        assert roe.worker_id == maya.pk
        checklist = WorkerChecklist.objects.get(public_id=result["checklist"])
        items = {i.code: i.status for i in checklist.items.all()}
        assert checklist.kind == "offboarding" and checklist.anchor_date == LAST_DAY
        assert items["access"] == "done" and items["final_pay"] == "open"
        assert items["roe"] == "open" and items["equipment"] == "open"
        event = AuditEvent.objects.filter(action="people.worker.offboarded").get()
        assert event.meta["reason_code"] == "A00" and event.meta["last_day"] == "2026-12-04"
        assert event.meta["final_run"] == str(run.public_id)
        maya.refresh_from_db()
    # the state shows them afterwards
    state = c.get(base, {"worker": str(maya.public_id)}).json()
    assert state["final_run"]["status"] == "draft" and state["roe"]["reason"] == "A00"
    # vacation payout: N-13 adds the bank (+ this run's accrual) when Payroll calculates
    run = calculate(run)
    with org_context(org):
        paid = {i.code: i.amount for i in run.lines.get().items.all()}
    assert paid["vacation_pay"] >= M("1248.40") and paid["severance"] == M("5000.00")


def test_self_service_ends_90_days_after_the_last_day(ctx: dict[str, Any]) -> None:
    """Acceptance: access ends after the last day + 90 days; slips stay (documents)."""
    maya = ctx["maya"]
    assert offboarding.self_service_allowed(maya, D(2027, 6, 1)) is True  # still employed
    assert post(ctx["client"], ctx["base"], plan(maya)).status_code == 201
    maya.refresh_from_db()
    assert offboarding.self_service_ends_on(maya) == D(2027, 3, 4)
    assert offboarding.self_service_allowed(maya, D(2027, 3, 4)) is True
    assert offboarding.self_service_allowed(maya, D(2027, 3, 5)) is False


def test_completing_again_reuses_the_run_and_the_roe(ctx: dict[str, Any]) -> None:
    org, c, base, maya = ctx["org"], ctx["client"], ctx["base"], ctx["maya"]
    first = post(c, base, plan(maya)).json()["result"]
    again = post(
        c,
        base,
        plan(
            maya, severance="0", pay_in_lieu="2615.38", reason_code="E00", equipment_returned=True
        ),
    )
    assert again.status_code == 201
    second = again.json()["result"]
    assert second["final_run"]["id"] == first["final_run"]["id"]
    assert second["final_run_created"] is False and second["roe_created"] is False
    assert second["roe"]["id"] == first["roe"]["id"] and second["roe"]["reason"] == "E00"
    assert second["ticked"] == ["equipment"]
    with org_context(org):
        run = PayRun.objects.get(public_id=first["final_run"]["id"])
        assert sorted((i.code, i.amount) for i in run.lines.get().items.all()) == [
            ("pay_in_lieu", M("2615.38")),
            ("vacation_pay", M("1248.40")),
        ]
        assert PayRun.objects.filter(run_type="termination").count() == 1


def test_refusals(ctx: dict[str, Any]) -> None:
    c, base, maya = ctx["client"], ctx["base"], ctx["maya"]
    no_note = post(c, base, plan(maya, reason_code="K00"))
    assert no_note.status_code == 400 and "note" in no_note.json()
    early = post(c, base, plan(maya, pay_date="2026-12-01"))
    assert early.status_code == 400 and "pay_date" in early.json()
    unknown = post(c, base, plan(maya, reason_code="C00"))
    assert unknown.status_code == 400 and "reason_code" in unknown.json()
    assert post(c, base, plan(maya)).status_code == 201
    other_day = post(c, base, plan(maya, last_day="2026-12-11"))
    assert other_day.status_code == 400
    assert "already terminated on 2026-12-04" in str(other_day.json()["last_day"])


def test_hr_without_payroll_permissions_skips_the_run_and_the_roe(ctx: dict[str, Any]) -> None:
    org, base, maya = ctx["org"], ctx["base"], ctx["maya"]
    _hr, hr = member(org, "harper@mapleandpine.ca", "hr")
    response = post(hr, base, plan(maya))
    assert response.status_code == 201, response.content
    result = response.json()["result"]
    assert result["skipped"] == {"final_pay": "permission", "roe": "permission"}
    assert result["final_run"] is None and result["roe"] is None
    assert response.json()["worker"]["status"] == "terminated"
    with org_context(org):
        assert not PayRun.objects.filter(run_type="termination").exists()
        assert not ROE.objects.exists()
    _pay, payroll = member(org, "pat@mapleandpine.ca", "payroll")
    assert post(payroll, base, plan(maya)).status_code == 403


def test_contractor_gets_no_final_run_or_roe(ctx: dict[str, Any]) -> None:
    org, c, base = ctx["org"], ctx["client"], ctx["base"]
    from tests.people_helpers import worker

    sole = worker(
        org,
        type="contractor",
        legal_first_name="Ravi",
        legal_last_name="Singh",
        email="ravi@example.ca",
        status="active",
    )
    response = post(c, base, plan(sole, severance="0"))
    assert response.status_code == 201, response.content
    assert response.json()["result"]["skipped"] == {"final_pay": "contractor", "roe": "contractor"}


def test_openapi(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    assert "post" in paths["/api/v1/o/{org}/people/offboarding"]
    assert "/api/v1/o/{org}/people/offboarding/preview" in paths
