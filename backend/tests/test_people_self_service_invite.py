"""M-06-T11 — invite acceptance links the worker; the first-login tour is remembered.

Acceptance (backend part of "Tour dismissible, remembered" + invite acceptance): HR invites an
employee to self-service from the worker record (an A-02 invitation with the Employee role, even
though HR isn't an owner / admin); accepting it as the invited person links their sign-in to
that worker (the self-service root answers for them); the tour, once finished or skipped, is
remembered. Also: state none / invited / linked, re-invite replaces a pending invitation,
already-linked and no-email refusals, unlink, permissions, and the A-02 rule kept for every
other kind of invitation.
"""

from __future__ import annotations

import re
from typing import Any

import pytest
from django.core import mail
from django.test import Client

from numo9.accounts.models import User
from numo9.i18n.errors import CatalogueError
from numo9.people import worker_users
from numo9.people.lifecycle import activate
from numo9.rbac.models import Role, RolePermission
from numo9.rbac.system_roles import sync_system_roles
from numo9.tenancy import invitations
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Invitation, Organisation, OrganisationMember
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db


def member(org: Organisation, email: str, role: str) -> User:
    user = User.objects.create_user(email=email, password="x" * 12, name=email.split("@")[0])
    OrganisationMember.objects.create(organisation=org, user=user, role=role)
    return user


def client_for(user: User) -> Client:
    c = Client()
    c.force_login(user)
    return c


def token_of(message: Any) -> str:
    found = re.search(r"/invite/(\S+)", str(message.body))
    assert found, message.body
    return found.group(1)


@pytest.fixture
def t() -> dict[str, Any]:
    sync_system_roles(Role, RolePermission)
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    maya = worker(org, email="maya.chen@mapleandpine.ca")
    with org_context(org):
        activate(maya)
    priya = member(org, "priya@mapleandpine.ca", "hr")
    base = f"/api/v1/o/{org.public_id}"
    return {
        "org": org,
        "maya": maya,
        "priya": priya,
        "c_priya": client_for(priya),
        "url": f"{base}/people/workers/{maya.public_id}/self-service",
        "me": f"{base}/me",
    }


def test_hr_invites_and_acceptance_links_the_worker(t: dict[str, Any]) -> None:
    c = t["c_priya"]
    assert c.get(t["url"]).json() == {"state": "none", "email": "maya.chen@mapleandpine.ca"}
    invited = c.post(t["url"], {}, content_type="application/json")
    assert invited.status_code == 201, invited.json()
    body = invited.json()
    assert body["state"] == "invited" and body["email"] == "maya.chen@mapleandpine.ca"
    assert body["invitation"]["status"] == "pending"
    invitation = Invitation.objects.get(email="maya.chen@mapleandpine.ca")
    assert (invitation.kind, invitation.role) == ("organisation_user", "employee")
    assert invitation.inviter == t["priya"]  # HR, not an owner or admin
    [message] = mail.outbox
    token = token_of(message)

    # Maya creates her account with the invited email and accepts.
    maya_user = User.objects.create_user(
        email="maya.chen@mapleandpine.ca", password="x" * 12, name="Maya Chen"
    )
    accepted = client_for(maya_user).post(
        "/api/v1/invitations/accept", {"token": token}, content_type="application/json"
    )
    assert accepted.status_code == 200, accepted.json()
    with org_context(t["org"]):
        assert worker_users.user_of(t["maya"]) == maya_user
    state = c.get(t["url"]).json()
    assert state["state"] == "linked" and state["user"]["email"] == "maya.chen@mapleandpine.ca"
    assert state["tour_completed"] is False
    me = client_for(maya_user).get(t["me"])
    assert me.status_code == 200 and me.json()["worker"]["name"] == "Maya Chen"
    assert OrganisationMember.objects.get(user=maya_user).role == "employee"


def test_tour_is_remembered(t: dict[str, Any]) -> None:
    maya_user = member(t["org"], "maya.chen@mapleandpine.ca", "employee")
    with org_context(t["org"]):
        worker_users.link(t["maya"], maya_user)
    c = client_for(maya_user)
    assert c.get(t["me"]).json()["tour_completed"] is False
    done = c.post(f"{t['me']}/tour")
    assert done.status_code == 200 and done.json() == {"tour_completed": True}
    assert c.get(t["me"]).json()["tour_completed"] is True
    assert c.post(f"{t['me']}/tour").json() == {"tour_completed": True}  # idempotent
    assert t["c_priya"].get(t["url"]).json()["tour_completed"] is True
    # Someone else's tour state is theirs: an unlinked person gets not_linked.
    other = client_for(member(t["org"], "lee@mapleandpine.ca", "employee"))
    assert other.post(f"{t['me']}/tour").json()["code"] == "self_service.not_linked"


def test_reinvite_replaces_a_pending_invitation_and_refusals(t: dict[str, Any]) -> None:
    c = t["c_priya"]
    c.post(t["url"], {}, content_type="application/json")
    again = c.post(t["url"], {"email": "maya@home.example"}, content_type="application/json")
    assert again.status_code == 201 and again.json()["email"] == "maya@home.example"
    first, second = Invitation.objects.order_by("id")
    assert first.status == "revoked" and second.status == "pending"
    with org_context(t["org"]):
        no_email = worker(t["org"], legal_first_name="Lee", legal_last_name="Wong", email="")
    refused = c.post(
        f"/api/v1/o/{t['org'].public_id}/people/workers/{no_email.public_id}/self-service",
        {},
        content_type="application/json",
    )
    assert refused.status_code == 400 and "email" in refused.json()
    maya_user = member(t["org"], "maya.chen@mapleandpine.ca", "employee")
    with org_context(t["org"]):
        worker_users.link(t["maya"], maya_user)
    linked = c.post(t["url"], {}, content_type="application/json")
    assert linked.status_code == 400 and "worker" in linked.json()
    gone = c.delete(t["url"])
    assert gone.status_code == 204
    assert c.get(t["url"]).json()["state"] == "none"


def test_permissions(t: dict[str, Any]) -> None:
    employee = client_for(member(t["org"], "sam@mapleandpine.ca", "employee"))
    assert employee.get(t["url"]).status_code == 403
    assert employee.post(t["url"], {}, content_type="application/json").status_code == 403
    payroll = client_for(member(t["org"], "pat@mapleandpine.ca", "payroll"))
    assert payroll.get(t["url"]).status_code == 200  # hr.worker.view
    assert payroll.post(t["url"], {}, content_type="application/json").status_code == 403


def test_the_a02_rule_stands_for_other_invitations(t: dict[str, Any]) -> None:
    # The self-service path skips the owner / admin check for organisation-user invitations
    # only; HR still can't invite an owner, nor anyone through the plain invitation service.
    with pytest.raises(CatalogueError):
        invitations.create(
            inviter=t["priya"],
            kind="organisation_owner",
            email="boss@mapleandpine.ca",
            role="owner",
            target=t["org"],
            authorised=True,
        )
    with pytest.raises(CatalogueError):
        invitations.create(
            inviter=t["priya"],
            kind="organisation_user",
            email="x@mapleandpine.ca",
            role="employee",
            target=t["org"],
        )
