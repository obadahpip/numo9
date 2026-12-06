"""M-03-T09 — approval routing (manager → HR fallback) and notifications (A-07).

Acceptance: the manager is notified; self-approval is blocked. Also: the manager comes from the
M-02 "reports to" resolver on the first day of leave; HR (``hr.leave.approve``) when there is no
manager, the manager has no user, or the manager is the one asking; HR may step in; others are
refused; the decision is notified to the employee with the reason, in their language.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest

from numo9.accounts.models import User
from numo9.i18n.errors import CatalogueError
from numo9.leave import ledger, requests, routing
from numo9.leave.models import EntryKind, LeaveError, LeaveRequest
from numo9.notifications.models import Notification
from numo9.notifications.texts import render
from numo9.people.assignments import assign
from numo9.rbac.models import Role, RolePermission
from numo9.rbac.system_roles import sync_system_roles
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.leave_helpers import employee, policy
from tests.people_helpers import department, link_matching, position

pytestmark = pytest.mark.django_db
D = Decimal
d = dt.date


def member(org: Organisation, role: str, email: str, name: str, language: str = "en-ca") -> User:
    user = User.objects.create_user(email=email, password="x" * 12, name=name, locale=language)
    OrganisationMember.objects.create(organisation=org, user=user, role=role)
    return user


@pytest.fixture
def team() -> dict[str, Any]:
    sync_system_roles(Role, RolePermission)  # the reused test DB gets hr.leave.approve
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    people = {
        "dana": member(org, "owner", "dana@mapleandpine.ca", "Dana Owen"),
        "priya": member(org, "hr", "priya@mapleandpine.ca", "Priya Singh"),
        "omar": member(org, "employee", "omar@mapleandpine.ca", "Omar Haddad"),
        "maya": member(org, "employee", "maya.chen@mapleandpine.ca", "Maya Chen", "fr-ca"),
        "sam": member(org, "employee", "sam@mapleandpine.ca", "Sam Patel"),
    }
    maya = employee(org, hire_date=d(2020, 1, 6))
    omar = employee(
        org,
        hire_date=d(2018, 1, 8),
        legal_first_name="Omar",
        legal_last_name="Haddad",
        email="omar@mapleandpine.ca",
    )
    priya = employee(
        org,
        hire_date=d(2019, 1, 7),
        legal_first_name="Priya",
        legal_last_name="Singh",
        email="priya@mapleandpine.ca",
    )
    link_matching(org, (maya, omar, priya), people.values())  # self-service links (M-06)
    ops = department(org, "OPS", "Operations")
    clerk = position(org, "Warehouse clerk", ops)
    with org_context(org):
        assign(maya, clerk, omar, d(2026, 1, 1))
    p = policy(org)
    with org_context(org):
        for w in (maya, omar, priya):
            ledger.post(w, p, EntryKind.ACCRUAL, effective_date=d(2026, 6, 30), days=D("10"))
    return {"org": org, "policy": p, "w_maya": maya, "w_omar": omar, "w_priya": priya, **people}


def ask(t: dict[str, Any], worker: str, by: str, capture: Callable[..., Any]) -> LeaveRequest:
    with org_context(t["org"]), capture(execute=True):
        r = requests.create(
            t[worker], t["policy"], d(2026, 7, 13), d(2026, 7, 15), note="Cottage", user=t[by]
        )
        return requests.submit(r, t[by])


def inbox(t: dict[str, Any], who: str) -> list[Notification]:
    with org_context(t["org"]):
        return list(Notification.objects.filter(recipient=t[who]).order_by("id"))


def test_the_manager_is_notified(
    team: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    r = ask(team, "w_maya", "maya", django_capture_on_commit_callbacks)
    assert (r.routed_to, r.approver) == ("manager", team["omar"])
    [note] = inbox(team, "omar")
    assert note.title_key == "notifications.leave.submitted"
    assert note.link == f"/o/{team['org'].public_id}/people/leave/requests/{r.public_id}"
    title, body = render(note.title_key, note.body_params, "en-ca")
    assert title == "Maya Chen asked for leave: Vacation (Ontario), 2026-07-13 – 2026-07-15"
    assert body == "3 working days, waiting for your approval. Cottage"
    assert inbox(team, "priya") == [] and inbox(team, "maya") == []


def test_self_approval_is_blocked(
    team: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    r = ask(team, "w_maya", "maya", django_capture_on_commit_callbacks)
    with org_context(team["org"]), pytest.raises(CatalogueError) as caught:
        requests.approve(r, team["maya"])
    assert caught.value.get_codes() == "approval.self_approval"
    # HR rights don't help with one's own leave: Priya's request goes to the other HR people
    own = ask(team, "w_priya", "priya", django_capture_on_commit_callbacks)
    assert own.routed_to == "hr" and own.approver is None
    assert [n.title_key for n in inbox(team, "dana")] == ["notifications.leave.submitted"]
    assert inbox(team, "priya") == []
    with org_context(team["org"]), pytest.raises(CatalogueError) as caught:
        requests.approve(own, team["priya"])
    assert caught.value.get_codes() == "approval.self_approval"
    with org_context(team["org"]):
        assert not routing.can_decide(own, team["priya"]) and routing.can_decide(own, team["dana"])
        assert LeaveRequest.objects.get(pk=own.pk).status == "submitted"


def test_manager_approves_and_the_employee_hears_back_in_french(
    team: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    r = ask(team, "w_maya", "maya", django_capture_on_commit_callbacks)
    with org_context(team["org"]), django_capture_on_commit_callbacks(execute=True):
        requests.approve(r, team["omar"])
    [note] = inbox(team, "maya")
    assert note.title_key == "notifications.leave.approved"
    assert team["maya"].locale == "fr-ca"  # read in her language
    title, body = render(note.title_key, note.body_params, team["maya"].locale)
    assert title == "Votre congé a été approuvé : Vacation (Ontario), 2026-07-13 – 2026-07-15"
    assert body == "Omar Haddad a approuvé 3 jours ouvrables."


def test_rejection_reason_reaches_the_employee(
    team: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    r = ask(team, "w_maya", "maya", django_capture_on_commit_callbacks)
    with org_context(team["org"]), django_capture_on_commit_callbacks(execute=True):
        requests.reject(r, team["omar"], "Inventory count that week")
    [note] = inbox(team, "maya")
    assert note.title_key == "notifications.leave.rejected"
    assert render(note.title_key, note.body_params, "en-ca")[1] == (
        "Omar Haddad rejected the request: Inventory count that week"
    )


def test_hr_fallback_without_a_manager(
    team: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    r = ask(team, "w_omar", "omar", django_capture_on_commit_callbacks)  # Omar has no manager
    assert r.routed_to == "hr"
    with org_context(team["org"]):
        assert {u.pk for u in routing.hr_approvers(team["org"])} == {
            team["dana"].pk,
            team["priya"].pk,
        }
    assert len(inbox(team, "priya")) == 1 and len(inbox(team, "dana")) == 1
    with org_context(team["org"]):
        assert requests.approve(r, team["priya"]).status == "approved"


def test_a_manager_asking_for_their_report_goes_to_hr(
    team: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    r = ask(team, "w_maya", "omar", django_capture_on_commit_callbacks)  # Omar files for Maya
    assert r.routed_to == "hr"
    with org_context(team["org"]), pytest.raises(CatalogueError) as caught:
        requests.approve(r, team["omar"])
    assert caught.value.get_codes() == "approval.self_approval"


def test_hr_may_step_in_others_may_not(
    team: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    r = ask(team, "w_maya", "maya", django_capture_on_commit_callbacks)
    with org_context(team["org"]):
        with pytest.raises(LeaveError) as caught:
            requests.approve(r, team["sam"])
        assert next(iter(caught.value.error_dict.values()))[0].code == "leave.request.not_approver"
        assert "waits for Omar Haddad" in str(caught.value.error_dict["approver"][0].message)
        assert requests.approve(r, team["priya"]).status == "approved"


def test_the_manager_is_taken_on_the_first_day_of_leave(team: dict[str, Any]) -> None:
    lead = position(team["org"], "Lead", department(team["org"], "WHS", "Warehouse"))
    with org_context(team["org"]):
        assign(team["w_maya"], lead, team["w_priya"], d(2026, 7, 1))
        june = requests.create(team["w_maya"], team["policy"], d(2026, 6, 22), d(2026, 6, 23))
        july = requests.create(team["w_maya"], team["policy"], d(2026, 7, 20), d(2026, 7, 21))
        assert routing.route(june).manager == team["w_omar"]
        assert routing.route(july).manager == team["w_priya"]


def test_user_for_worker_seam(team: dict[str, Any]) -> None:
    with org_context(team["org"]):
        assert routing.user_for_worker(team["w_maya"]) == team["maya"]
        other = Organisation.objects.create(name="Other Co.")
        stranger = employee(other, email="dana@mapleandpine.ca")
        assert routing.user_for_worker(stranger) is None  # not linked (no email matching, M-06)
