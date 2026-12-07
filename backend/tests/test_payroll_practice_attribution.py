"""N-10-T04 — "on behalf of practice" attribution in the audit log and in pay-run approvals.

Acceptance: the audit log shows the practice name (integration). A practice payroll specialist
submitting a client's pay run through the API: the audit event names the practice (``practice``,
``meta.on_behalf_of``, actor label "Priya Nair (priya@…) — on behalf of Northfield CPA LLP"), the
audit API returns it in ``actor.on_behalf_of`` and the run's approval history step carries it.
The organisation's own people act as themselves; a person working for two practices assigned to
the same organisation is attributed to the practice they act through (``X-Numo9-Practice``);
system events are untouched.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.audit.context import audit_context
from numo9.audit.models import ActorKind, AuditEvent
from numo9.audit.on_behalf import acting_for
from numo9.audit.service import record
from numo9.payroll import runs as machine
from numo9.payroll.models import PayRunApproval
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember, OrganisationRole, PracticeRole
from tests.payroll_run_helpers import priced_run
from tests.workspace_helpers import client_org, member, practice, user

pytestmark = pytest.mark.django_db

FIRM = "Northfield CPA LLP"


def _world() -> dict[str, Any]:
    firm = practice(FIRM)
    omar = user("omar@mapleandpine.ca", name="Omar Haddad")
    priya_user = user("priya@northfieldcpa.ca", name="Priya Nair")
    priya = member(firm, priya_user, role=PracticeRole.PAYROLL_SPECIALIST)
    org = client_org(firm, "Maple & Pine Supply Co.", staff=[priya], owner=omar)
    return {"firm": firm, "omar": omar, "priya": priya_user, "org": org}


def _browser(person: Any, **headers: str) -> Client:
    browser = Client(raise_request_exception=False, headers=headers)
    browser.force_login(person)
    return browser


def _events(org: Any, action: str) -> list[AuditEvent]:
    with org_context(org):
        return list(AuditEvent.objects.filter(action=action).order_by("id"))


def test_submit_by_practice_specialist_is_on_behalf_of_the_practice() -> None:
    w = _world()
    org = w["org"]
    run = priced_run(org, "2615.38")
    machine.calculate(run, w["omar"])
    base = f"/api/v1/o/{org.public_id}/payroll/runs/{run.public_id}"

    submitted = _browser(w["priya"]).post(f"{base}/submit", {}, "application/json")
    assert submitted.status_code == 200, submitted.content

    [event] = _events(org, "payroll.payrun.submitted")
    assert event.actor_user_id == w["priya"].pk
    assert event.practice_id == w["firm"].pk
    assert event.actor_label == f"Priya Nair (priya@northfieldcpa.ca) — on behalf of {FIRM}"
    assert event.meta["on_behalf_of"] == {"id": str(w["firm"].public_id), "name": FIRM}

    # The audit log API (organisation viewer) shows the practice name.
    listing = _browser(w["omar"]).get(f"/api/v1/o/{org.public_id}/audit/events")
    assert listing.status_code == 200, listing.content
    rows = [r for r in listing.json()["results"] if r["action"] == "payroll.payrun.submitted"]
    assert rows[0]["actor"]["on_behalf_of"] == {"id": str(w["firm"].public_id), "name": FIRM}
    assert rows[0]["actor"]["label"].endswith(f"on behalf of {FIRM}")

    # The approval history step too.
    with org_context(org):
        step = PayRunApproval.objects.get(run=run, action="submitted")
    assert step.practice_id == w["firm"].pk
    summary = _browser(w["omar"]).get(base).json()
    history = {h["action"]: h for h in summary["history"]}
    assert history["submitted"]["on_behalf_of"] == {"id": str(w["firm"].public_id), "name": FIRM}

    # The owner sends it back: acts as themselves.
    back = _browser(w["omar"]).post(f"{base}/send-back", {"reason": "Hours"}, "application/json")
    assert back.status_code == 200, back.content
    [sent_back] = _events(org, "payroll.payrun.sent_back")
    assert sent_back.practice_id is None
    assert "on behalf of" not in sent_back.actor_label
    assert "on_behalf_of" not in sent_back.meta
    summary = _browser(w["omar"]).get(base).json()
    history = {h["action"]: h for h in summary["history"]}
    assert history["sent_back"]["on_behalf_of"] is None


def test_organisation_members_act_as_themselves() -> None:
    w = _world()
    assert acting_for(w["omar"], w["org"]) is None
    assert acting_for(w["priya"], w["org"]) == w["firm"]
    # A specialist who is also a member of the organisation acts as a member.
    OrganisationMember.objects.create(
        organisation=w["org"], user=w["priya"], role=OrganisationRole.PAYROLL
    )
    assert acting_for(w["priya"], w["org"]) is None


def test_two_practices_the_acting_one_wins() -> None:
    w = _world()
    second = practice("Second Opinion CPA")
    helper = member(second, w["priya"], role=PracticeRole.PAYROLL_SPECIALIST)
    from numo9.tenancy.models import PracticeAssignment

    PracticeAssignment.objects.create(practice=second, organisation=w["org"]).assigned_staff.add(
        helper
    )
    assert acting_for(w["priya"], w["org"]) is None  # ambiguous without an acting practice
    with org_context(w["org"], second):
        assert acting_for(w["priya"], w["org"]) == second
    # Through the API: X-Numo9-Practice names it.
    run = priced_run(w["org"], "1000.00")
    machine.calculate(run, w["omar"])
    browser = _browser(w["priya"], **{"X-Numo9-Practice": str(second.public_id)})
    url = f"/api/v1/o/{w['org'].public_id}/payroll/runs/{run.public_id}/submit"
    assert browser.post(url, {}, "application/json").status_code == 200
    [event] = _events(w["org"], "payroll.payrun.submitted")
    assert event.practice_id == second.pk
    assert event.actor_label.endswith("on behalf of Second Opinion CPA")


def test_inactive_assignment_or_suspended_member_is_no_attribution() -> None:
    from numo9.tenancy.models import PracticeAssignment, PracticeMember

    w = _world()
    PracticeMember.objects.filter(user=w["priya"]).update(suspended_at="2026-12-01T00:00:00Z")
    assert acting_for(w["priya"], w["org"]) is None
    PracticeMember.objects.filter(user=w["priya"]).update(suspended_at=None)
    PracticeAssignment.objects.filter(organisation=w["org"]).update(active=False)
    assert acting_for(w["priya"], w["org"]) is None


def test_service_hook_leaves_system_and_impersonation_events_alone() -> None:
    w = _world()
    with org_context(w["org"], w["firm"]):
        system = record("tests.sweep.updated", organisation=w["org"], object_type="tests.Sweep")
        with audit_context(kind=ActorKind.USER.value, user=w["priya"], label="Priya Nair"):
            mine = record("tests.sweep.updated", organisation=w["org"], object_type="tests.Sweep")
        staff = user("support@numo9.ca", name="Support")
        with audit_context(
            kind=ActorKind.IMPERSONATION.value,
            user=w["priya"],
            impersonator=staff,
            label="Priya Nair — signed in by Support",
        ):
            seen = record("tests.sweep.updated", organisation=w["org"], object_type="tests.Sweep")
    assert system.practice_id is None and "on_behalf_of" not in system.meta
    assert mine.practice_id == w["firm"].pk
    assert mine.actor_label == f"Priya Nair — on behalf of {FIRM}"
    assert seen.practice_id is None and seen.actor_label == "Priya Nair — signed in by Support"
