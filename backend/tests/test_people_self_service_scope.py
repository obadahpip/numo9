"""M-06-T02 — ``SelfServiceScope`` (worker-bound filtering) and the worker ↔ user link.

Acceptance: another worker's ids → 404. Also: the link (one per worker and per user in an
organisation, members only, unlink), access by employment (terminated employees read stubs and
slips for the configured period, nothing else), user-owned rows, and the seams that matched by
email before (leave routing, timesheet import, policy notifications, direct-deposit
self-submission) now read the link — a worker whose email matches a member but isn't linked has
no user; the migration's backfill links the unambiguous email matches.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.apps import apps as django_apps
from django.core.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.views import APIView

from numo9.accounts.models import User
from numo9.people import lifecycle, worker_users
from numo9.people.models import EmploymentPeriod, Worker
from numo9.people.self_service import FULL, NONE, READ_ONLY, SelfServiceScope, access
from numo9.people.selfservice_models import WorkerUser
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.people_helpers import link_user, worker

pytestmark = pytest.mark.django_db
d = dt.date


def member(org: Organisation, email: str, role: str = "employee") -> User:
    user = User.objects.create_user(email=email, password="x" * 12, name=email.split("@")[0])
    OrganisationMember.objects.create(organisation=org, user=user, role=role)
    return user


@pytest.fixture
def t() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    other = Organisation.objects.create(name="Other Org")
    maya = worker(org)
    omar = worker(org, legal_first_name="Omar", legal_last_name="Haddad", email="omar@mp.ca")
    with org_context(org):
        lifecycle.activate(maya)
        lifecycle.activate(omar)
    users = {
        "u_maya": member(org, "maya.chen@mapleandpine.ca"),
        "u_omar": member(org, "omar@mp.ca"),
    }
    with org_context(org):
        link_user(maya, users["u_maya"])
        link_user(omar, users["u_omar"])
    return {"org": org, "other": other, "maya": maya, "omar": omar, **users}


class Periods(SelfServiceScope, APIView):
    """A self-service view over the worker's employment periods (test only)."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, public_id: Any = None) -> Response:
        rows = EmploymentPeriod.objects.all()
        if public_id is not None:
            return Response({"id": str(self.own(request, rows, public_id).public_id)})
        return Response({"ids": [str(r.public_id) for r in self.scoped(request, rows)]})

    def post(self, request: Request, public_id: Any = None) -> Response:
        return Response({"worker": self.self_worker(request).display_name})


class Stubs(Periods):
    allow_terminated = True


class Members(SelfServiceScope, APIView):
    """User-owned rows: the organisation memberships of the signed-in person (test only)."""

    permission_classes = [IsAuthenticated]
    self_owner = "user"
    self_field = "user"

    def get(self, request: Request) -> Response:
        rows = OrganisationMember.objects.all()
        return Response({"users": sorted(r.user.email for r in self.scoped(request, rows))})


def call(view: type[APIView], org: Organisation, user: User, method: str = "get", **kw: Any) -> Any:
    factory = APIRequestFactory()
    request = getattr(factory, method)("/me/test")
    force_authenticate(request, user=user)
    with org_context(org):
        return view.as_view()(request, **kw)


def period_of(row: Worker) -> str:
    with org_context(row.organisation):
        return str(EmploymentPeriod.objects.get(worker=row).public_id)


# ---- the scope ---------------------------------------------------------------------------------


def test_lists_only_the_signed_in_persons_rows(t: dict[str, Any]) -> None:
    answer = call(Periods, t["org"], t["u_maya"])
    assert answer.status_code == 200
    assert answer.data["ids"] == [period_of(t["maya"])]
    answer = call(Periods, t["org"], t["u_omar"])
    assert answer.data["ids"] == [period_of(t["omar"])]


def test_another_workers_id_is_a_404(t: dict[str, Any]) -> None:
    own = call(Periods, t["org"], t["u_maya"], public_id=period_of(t["maya"]))
    assert own.status_code == 200
    guessed = call(Periods, t["org"], t["u_maya"], public_id=period_of(t["omar"]))
    assert guessed.status_code == 404
    assert guessed.data["detail"].code == "self_service.not_found"
    made_up = call(Periods, t["org"], t["u_maya"], public_id="7d5f8c5e-0000-4000-8000-000000000000")
    assert made_up.status_code == 404 and made_up.data["detail"].code == "self_service.not_found"


def test_hr_rights_widen_nothing_and_unlinked_people_get_not_linked(t: dict[str, Any]) -> None:
    dana = member(t["org"], "dana@mapleandpine.ca", role="owner")
    answer = call(Periods, t["org"], dana)
    assert answer.status_code == 404
    assert answer.data["detail"].code == "self_service.not_linked"
    assert "Ask HR to invite you" in str(answer.data["detail"])
    # The link is per organisation: Maya isn't linked in the other organisation.
    OrganisationMember.objects.create(organisation=t["other"], user=t["u_maya"], role="employee")
    elsewhere = call(Periods, t["other"], t["u_maya"])
    assert (
        elsewhere.status_code == 404 and elsewhere.data["detail"].code == "self_service.not_linked"
    )


def test_user_owned_rows_are_scoped_to_the_linked_user(t: dict[str, Any]) -> None:
    answer = call(Members, t["org"], t["u_omar"])
    assert answer.data["users"] == ["omar@mp.ca"]


def test_terminated_employee_reads_stubs_for_the_configured_period(t: dict[str, Any]) -> None:
    maya, org = t["maya"], t["org"]
    with org_context(org):
        lifecycle.transition(maya, "terminate", day=dt.date.today() - dt.timedelta(days=10))
        maya.refresh_from_db()
        assert access(maya) == READ_ONLY
    assert call(Stubs, org, t["u_maya"]).status_code == 200  # stubs / slips: read
    refused = call(Stubs, org, t["u_maya"], method="post")  # never write
    assert refused.status_code == 403 and refused.data["detail"].code == "self_service.ended"
    other_view = call(Periods, org, t["u_maya"])  # leave, claims, time, profile: closed
    assert other_view.status_code == 403 and other_view.data["detail"].code == "self_service.ended"
    assert "stay available until" in str(other_view.data["detail"])
    # After the window (default 90 days; here set to 5) nothing is left.
    settings = worker_users.settings_for(org)
    with org_context(org):
        settings.terminated_access_days = 5
        settings.save()
        assert access(maya) == NONE
    closed = call(Stubs, org, t["u_maya"])
    assert closed.status_code == 403 and closed.data["detail"].code == "self_service.closed"
    with org_context(org):
        assert access(t["omar"]) == FULL


def test_default_access_period_is_90_days(t: dict[str, Any]) -> None:
    assert worker_users.settings_for(t["org"]).terminated_access_days == 90


# ---- the link ----------------------------------------------------------------------------------


def codes(error: ValidationError) -> list[str]:
    return [str(e.code) for errs in error.error_dict.values() for e in errs]


def test_link_rules(t: dict[str, Any]) -> None:
    org = t["org"]
    lee = worker(org, legal_first_name="Lee", legal_last_name="Wong", email="lee@mp.ca")
    with org_context(org):
        with pytest.raises(ValidationError) as caught:
            worker_users.link(lee, t["u_maya"])  # Maya is already linked to her worker
        assert codes(caught.value) == ["people.self_service.user_linked"]
        sam = member(org, "sam@mp.ca")
        with pytest.raises(ValidationError) as caught:
            worker_users.link(t["omar"], sam)  # Omar's worker already has a user
        assert codes(caught.value) == ["people.self_service.worker_linked"]
        stranger = User.objects.create_user(email="x@else.ca", password="x" * 12, name="X")
        with pytest.raises(ValidationError) as caught:
            worker_users.link(lee, stranger)
        assert codes(caught.value) == ["people.self_service.not_member"]
        row = worker_users.link(lee, sam)
        assert worker_users.link(lee, sam) == row  # idempotent
        assert worker_users.user_of(lee) == sam and worker_users.worker_of(sam) == lee
        assert worker_users.unlink(lee)
        assert worker_users.user_of(lee) is None
        assert WorkerUser._base_manager.filter(worker=lee).count() == 1  # history kept
        worker_users.link(lee, sam)  # relink after unlink
        sam.is_active = False
        sam.save()
        assert worker_users.user_of(lee) is None  # deactivated user: no user


def test_link_is_audited(t: dict[str, Any]) -> None:
    from numo9.audit.models import AuditEvent

    with org_context(t["org"]):
        actions = set(AuditEvent.objects.values_list("action", flat=True))
    assert "people.self_service.linked" in actions


# ---- the seams no longer match by email ---------------------------------------------------------


def test_seams_read_the_link_never_the_email(t: dict[str, Any]) -> None:
    from numo9.leave.routing import user_for_worker
    from numo9.payroll.timesheet_import import user_of

    org = t["org"]
    # Lee's email is a member's sign-in email, but nobody linked them: no user any more.
    lee = worker(org, legal_first_name="Lee", legal_last_name="Wong", email="lee@mp.ca")
    lee_user = member(org, "lee@mp.ca")
    with org_context(org):
        assert user_for_worker(lee) is None and user_of(lee) is None
        assert user_for_worker(t["maya"]) == t["u_maya"] and user_of(t["omar"]) == t["u_omar"]
        worker_users.link(lee, lee_user)
        assert user_for_worker(lee) == lee_user and user_of(lee) == lee_user
        # A worker linked to a user with another email still finds them.
        worker_users.unlink(lee)
        renamed = member(org, "lee.wong.personal@example.ca")
        worker_users.link(lee, renamed)
        assert user_for_worker(lee) == renamed


def test_direct_deposit_self_submission_is_the_linked_users_only(t: dict[str, Any]) -> None:
    from numo9.people import direct_deposit

    with org_context(t["org"]):
        with pytest.raises(ValidationError) as caught:
            direct_deposit.submit(t["maya"], "004", "12345", "0004521", t["u_omar"], "self_service")
        assert codes(caught.value) == ["people.self_service.not_own"]
        row = direct_deposit.submit(
            t["maya"], "004", "12345", "0004521", t["u_maya"], "self_service"
        )
        assert row.status == "pending"


def test_backfill_links_unambiguous_email_matches() -> None:
    from importlib import import_module

    backfill = import_module("numo9.people.migrations.0018_worker_user").backfill_links
    org = Organisation.objects.create(name="Backfill Co.")
    one = worker(org, email="one@b.ca", legal_last_name="One")
    twin_a = worker(org, email="twin@b.ca", legal_last_name="A")
    twin_b = worker(org, email="TWIN@b.ca", legal_last_name="B")
    nobody = worker(org, email="nobody@b.ca", legal_last_name="Nobody")
    one_user = member(org, "One@B.ca")
    member(org, "twin@b.ca")
    backfill(django_apps, None)
    with org_context(org):
        assert worker_users.user_of(one) == one_user
        assert worker_users.user_of(twin_a) is None and worker_users.user_of(twin_b) is None
        assert worker_users.user_of(nobody) is None
