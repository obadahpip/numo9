"""Permission matrix: role × endpoint × method (A-03-T10). Acceptance: the matrix passes.

Generated, not hand-written:

- **endpoints** — every method of every Numo9 API view in ``ROOT_URLCONF`` with its declared
  permission (``numo9.rbac.checks.declarations``, the same walk as the CI gate of A-03-T06);
- **roles** — every system role of the catalogue rules (``SYSTEM_ROLES``: organisation roles as
  members, practice roles as assigned practice staff, platform roles as platform assignments), a
  custom organisation role holding exactly the endpoint's permission, and a signed-out visitor;
- **expected** — from the catalogue: allowed exactly when the role's permission set (its rule
  over the catalogue) contains the key; ``PUBLIC`` → everyone, ``AUTHENTICATED`` → every signed-in
  user.

A refusal must be the permission refusal (``403 permission.denied``; ``401``/``403`` for a
signed-out visitor); an allowed request must get past it (anything but that refusal, and never a
server error). New endpoints and new permissions join the matrix by themselves.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.utils.module_loading import import_string

from numo9.accounts.models import User
from numo9.rbac.catalogue import Scope, catalogue
from numo9.rbac.checks import Declaration, declarations
from numo9.rbac.drf import AUTHENTICATED, PUBLIC, declared_practice_permission
from numo9.rbac.models import ApprovalLimit, Role, RoleAssignment, RoleScope
from numo9.rbac.system_roles import PROFILE_VIEW, SYSTEM_ROLES, SystemRole
from numo9.tenancy.context import org_context
from numo9.tenancy.models import (
    AssignmentRole,
    Organisation,
    OrganisationMember,
    Practice,
    PracticeAssignment,
    PracticeMember,
)
from numo9.tenancy.sweep import Endpoint, build_path, iter_endpoints
from tests.auth_helpers import enrol_two_factor

ENDPOINTS: list[Declaration] = declarations()
_ROUTES = {e.display or e.route: e for e in iter_endpoints()}


@dataclass(frozen=True)
class Subject:
    kind: str  # "member" | "practice" | "platform" | "custom" | "anonymous"
    key: str = ""

    @property
    def label(self) -> str:
        return f"{self.kind}:{self.key}" if self.key else self.kind

    def permissions(self, endpoint_key: str) -> frozenset[str]:
        if self.kind == "custom":
            base = _system("organisation", "employee").permission_keys()
            return base | {endpoint_key}
        if self.kind in {"member", "practice", "platform"}:
            scope = {"member": "organisation", "practice": "practice", "platform": "platform"}
            keys = _system(scope[self.kind], self.key).permission_keys()
            if self.kind == "practice" and self.key == "payroll_specialist":
                # N-10-T02: the organisation's practice payroll access (defaults: no approving
                # pay runs, no SIN reveal until the organisation grants them).
                from numo9.payroll.practice_access import DEFAULT, effective

                keys = effective(keys, DEFAULT)
            return keys
        return frozenset()


def _system(scope: str, key: str) -> SystemRole:
    return next(r for r in SYSTEM_ROLES if r.scope == scope and r.key == key)


SUBJECTS: list[Subject] = [
    *(Subject("member", r.key) for r in SYSTEM_ROLES if r.scope == Scope.ORGANISATION),
    *(Subject("practice", r.key) for r in SYSTEM_ROLES if r.scope == Scope.PRACTICE),
    *(Subject("platform", r.key) for r in SYSTEM_ROLES if r.scope == Scope.PLATFORM),
    Subject("custom"),
    Subject("anonymous"),
]


def expected_allowed(subject: Subject, permission: str) -> bool:
    if permission == PUBLIC:
        return True
    if subject.kind == "anonymous":
        return False
    if permission == AUTHENTICATED:
        return True
    scope = catalogue.get(permission).scope
    if scope == Scope.ORGANISATION:
        # Platform staff are not in the organisation: no organisation permissions (and 404).
        return subject.kind != "platform" and permission in subject.permissions(permission)
    if scope == Scope.PLATFORM:
        return subject.kind == "platform" and permission in subject.permissions(permission)
    raise AssertionError("practice-scope endpoints: extend the matrix with an acting practice")


CASES = [
    pytest.param(e, s, id=f"{e.method} /{e.route} as {s.label}")
    for e in ENDPOINTS
    for s in SUBJECTS
]


# ---- the world each case runs in -------------------------------------------------------------


@dataclass
class World:
    org: Organisation
    custom_role: Role
    target: User
    limit: ApprovalLimit


def _user(email: str) -> User:
    return User.objects.create_user(email=email, password="x" * 12, name=email.split("@")[0])


def build_world() -> World:
    org = Organisation.objects.create(name="Matrix Org Ltd.")
    owner = _user("owner@matrix.ca")
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    target = _user("target@matrix.ca")
    OrganisationMember.objects.create(organisation=org, user=target, role="sales")
    custom = Role.objects.create(scope=RoleScope.ORGANISATION, name="Matrix role", organisation=org)
    RoleAssignment.objects.create(role=custom, user=target, organisation=org)
    with org_context(org):
        limit = ApprovalLimit.objects.create(user=target, doc_type="bill", max_amount=Decimal(10))
    return World(org, custom, target, limit)


def sign_in(subject: Subject, world: World, permission: str) -> Client:
    client = Client(raise_request_exception=False)
    if subject.kind == "anonymous":
        return client
    user = _user(f"{subject.label.replace(':', '-')}@subject.ca")
    if subject.kind == "member":
        OrganisationMember.objects.create(organisation=world.org, user=user, role=subject.key)
    elif subject.kind == "custom":
        OrganisationMember.objects.create(organisation=world.org, user=user, role="employee")
        role = Role.objects.create(
            scope=RoleScope.ORGANISATION, name="Exactly this", organisation=world.org
        )
        # An organisation role can only hold organisation permissions: for a platform key (the
        # console's job dashboard, A-08-T08) the custom subject holds nothing and is refused.
        if (
            permission not in (PUBLIC, AUTHENTICATED)
            and catalogue.get(permission).scope == Scope.ORGANISATION
        ):
            role.grants.create(permission=permission)
        RoleAssignment.objects.create(role=role, user=user, organisation=world.org)
    elif subject.kind == "practice":
        practice = Practice.objects.create(name="Matrix Practice")
        assignment = PracticeAssignment.objects.create(
            practice=practice, organisation=world.org, role=AssignmentRole.FULL_SERVICE
        )
        pm = PracticeMember.objects.create(practice=practice, user=user, role=subject.key)
        assignment.assigned_staff.add(pm)
    elif subject.kind == "platform":
        role = Role.objects.get(is_system=True, scope=RoleScope.PLATFORM, key=subject.key)
        RoleAssignment.objects.create(role=role, user=user)
        enrol_two_factor(user)  # platform owners can't use the API without 2FA (A-02-T06)
    client.force_login(user)
    return client


def path_for(declaration: Declaration, world: World) -> str:
    endpoint: Endpoint = _ROUTES[declaration.route]
    values = {
        "org": str(world.org.public_id),
        "role_id": str(world.custom_role.public_id),
        "user_id": str(world.target.public_id),
        "public_id": str(world.limit.public_id),
        "invitation_id": "00000000-0000-4000-8000-000000000000",
        # Record history (A-04-T07): the custom role's history.
        "object_type": "rbac.Role",
        "object_id": str(world.custom_role.public_id),
        "kind": "csv",  # audit export format (A-04-T08)
        # Packages console (U-02-T07): a package / promo code and a price version that don't
        # exist — the refusal comes first; an allowed subject gets past it (404).
        "code": "matrix",
        "price_id": "00000000-0000-4000-8000-000000000000",
        # Saved directory views (V-01-T08): a view that doesn't exist — signed-in users get past
        # the permission check to the view's own 404.
        "view_id": "00000000-0000-4000-8000-000000000000",
        # Groups and tags (V-02-T07): the acting practice's own group and tag, so a practice role
        # reaches its permission check; anyone else gets the 404 of an unknown one.
        "group_id": "00000000-0000-4000-8000-000000000000",
        "tag_id": "00000000-0000-4000-8000-000000000000",
        "org_id": str(world.org.public_id),
        # Founding admin panel (U-08-T11): a slot that doesn't exist — allowed staff get its 404.
        "slot_no": "999",
        # Demo manager (U-06-T13): a demo that doesn't exist — allowed staff get its 404.
        "demo_id": "00000000-0000-4000-8000-000000000000",
        # Console metrics drill-down (U-06-T06): a tile that exists.
        "metric": "active",
        # Feature flags (U-06-T12): a flag that doesn't exist — allowed staff get its 404.
        "name": "matrix.flag",
        # Bulk actions (V-03-T07): a job that doesn't exist — members get its 404.
        "job_id": "00000000-0000-4000-8000-000000000000",
        # Supplier statement reconciliation (B-02-T09): a statement and line that don't exist —
        # allowed members get past the permission check to their 404.
        "statement_id": "00000000-0000-4000-8000-000000000000",
        "line_id": "00000000-0000-4000-8000-000000000000",
        # Invoice "View invoice" link (D-03a-T12): a bad token — everyone gets its 404.
        "token": "not-a-token",
        # Out-of-cycle filing periods (G-03a-T16): a period that doesn't exist — its 404.
        "period_id": "00000000-0000-4000-8000-000000000000",
        # Report drill-down (K-01-T05): a report that exists.
        "report": "trial-balance",
        # Statement imports (F-02-T11): an account that doesn't exist — allowed members get past
        # the permission check to its 404.
        "account_public_id": "00000000-0000-4000-8000-000000000000",
        # Project tasks (J-01-T07): a project that doesn't exist — allowed members get its 404.
        "project_public_id": "00000000-0000-4000-8000-000000000000",
        # Loan contract documents (FN-01-T12): an attachment that doesn't exist — its 404.
        "attachment_id": "00000000-0000-4000-8000-000000000000",
        # A currency of the organisation (R-01-T08 currencies/<code>): one it hasn't turned on.
        "currency": "XAU",
        # People's time rates (J-02-T07): a person who isn't a member — allowed members get its 404.
        "user_public_id": "00000000-0000-4000-8000-000000000000",
        # The CCA schedule (I-03-T19): a tax year with nothing in it — allowed members get its 404.
        "tax_year": "2099",
        # Sheets tabs (L-01-T13): a workbook that doesn't exist — allowed members get its 404.
        "workbook_public_id": "00000000-0000-4000-8000-000000000000",
        # Worker classification answers (N-11-T08): a question of an assessment that doesn't
        # exist — allowed members get its 404.
        "question": "control_hours",
        # Website CMS public API (Q-03-T07): a language and a page that isn't published.
        "locale": "en-ca",
        "slug": "matrix-page",
        # Practice services (O-01-T07): the acting practice's own service and price (below), so a
        # practice role reaches its permission check; anyone else gets the 404 of an unknown one.
        "service_id": "00000000-0000-4000-8000-000000000000",
        # Engagements (O-02-T11): the acting practice's own engagement (below); a letter that
        # doesn't exist — allowed members get past the permission check to its 404.
        "engagement_id": "00000000-0000-4000-8000-000000000000",
        "letter_id": "00000000-0000-4000-8000-000000000000",
        # Document requests (O-03-T07): the acting practice's own sent request and its item
        # (below), so practice and organisation roles reach their permission checks.
        "request_id": "00000000-0000-4000-8000-000000000000",
        "item_id": "00000000-0000-4000-8000-000000000000",
        # Deadlines (O-04-T12): a deadline that doesn't exist — allowed members get its 404.
        "deadline_id": "00000000-0000-4000-8000-000000000000",
        # Console leads (Q-02-T08): a lead that doesn't exist — Platform owners get its 404.
        "lead_id": "00000000-0000-4000-8000-000000000000",
        # UAT sheet (T-02-T03): a run, row and evidence that don't exist — allowed platform staff
        # get past the permission check to their 404.
        "run_id": "00000000-0000-4000-8000-000000000000",
        "row_id": "00000000-0000-4000-8000-000000000000",
        "evidence_id": "00000000-0000-4000-8000-000000000000",
        # Staff tasks (O-06-T07): a task that doesn't exist — allowed members get its 404.
        "task_id": "00000000-0000-4000-8000-000000000000",
        # Xero import files (T-01-T08): a file that doesn't exist — allowed members get its 404.
        "file_id": "00000000-0000-4000-8000-000000000000",
        # Payment method on file (P-04-T10): a mandate that doesn't exist — its 404.
        "mandate_id": "00000000-0000-4000-8000-000000000000",
        # Training library (T-03-T15): a session that doesn't exist — its 404.
        "session_id": "no-such-session",
        # Cut-over checklist (T-05-T02) and translator workbench (X-01-T23): a step / key that
        # doesn't exist — allowed staff get its 404.
        "key": "CO-77",
        "action": "start",
        "surface": "frontend",
    }
    acting = Practice.objects.filter(name="Matrix Practice").first()
    if acting is not None:
        from numo9.workspace.models import OrgGroup, Tag

        values["group_id"] = str(OrgGroup.add_root(practice=acting, name="Matrix group").public_id)
        values["tag_id"] = str(Tag.objects.create(practice=acting, name="Matrix tag").public_id)
        if "service_id" in endpoint.groups:
            from numo9.practice.models import Service, ServicePrice

            service = Service(
                practice=acting, name="Matrix service", code="MX-1", default_tax_code="sales.x"
            )
            service.save()
            values["service_id"] = str(service.public_id)
            price = ServicePrice(
                practice=acting, service=service, amount=1, effective_from="2026-01-01"
            )
            price.save()
            values["price_id"] = str(price.public_id)
        if "engagement_id" in endpoint.groups:
            from numo9.practice.models import Engagement

            engagement = Engagement(
                practice=acting,
                organisation=world.org,
                number="ENG-9001",
                title="Matrix engagement",
                engagement_date="2026-12-06",
                status="engaged",  # past its letter: no PDF / storage needed to answer
            )
            engagement.save()
            values["engagement_id"] = str(engagement.public_id)
        if "request_id" in endpoint.groups:
            from numo9.practice.models import DocumentRequest, DocumentRequestItem

            request = DocumentRequest(
                practice=acting,
                organisation=world.org,
                number=f"REQ-9{DocumentRequest._base_manager.count():03d}",
                title="Matrix request",
                status="sent",
            )
            request.save()
            item = DocumentRequestItem(practice=acting, request=request, label="Matrix item")
            item.save()
            values["request_id"] = str(request.public_id)
            values["item_id"] = str(item.public_id)
    path = build_path(endpoint, {k: v for k, v in values.items() if k in endpoint.groups})
    assert path is not None, f"cannot build a URL for /{declaration.route}: add its parameter"
    return path


def _code(response: Any) -> str | None:
    # Content type first: a streaming answer (the job event stream, A-08-T06) has no .content.
    if not response.get("Content-Type", "").startswith("application/json") or not response.content:
        return None
    body = response.json()
    return body.get("code") if isinstance(body, dict) else None


# ---- the matrix ------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def billing_gateway(settings: Any) -> None:
    """Billing endpoints (U-04) talk to the test gateway, not to Stripe (billing off = 503)."""
    from tests.billing_helpers import FakeGateway

    FakeGateway.reset()
    settings.NUMO9_BILLING_GATEWAY = "tests.billing_helpers.FakeGateway"


@pytest.mark.django_db
@pytest.mark.parametrize(("declaration", "subject"), CASES)
def test_matrix(declaration: Declaration, subject: Subject) -> None:
    assert declaration.permission is not None  # the CI gate (A-03-T06) refuses undeclared ones
    world = build_world()
    client = sign_in(subject, world, declaration.permission)
    path = path_for(declaration, world)
    response = getattr(client, declaration.method.lower())(
        path, data={} if declaration.method != "GET" else None, content_type="application/json"
    )
    status = response.status_code
    code = _code(response)
    assert status < 500, f"{status}: {response.content[:300]!r}"
    practice_key = declared_practice_permission(import_string(declaration.view), declaration.method)
    if declaration.permission == AUTHENTICATED and practice_key and subject.kind == "practice":
        # An AUTHENTICATED practice endpoint that checks a practice permission itself (V-02-T07):
        # the acting practice role is allowed exactly when its permission set holds the key.
        if practice_key in subject.permissions(practice_key):
            assert code != "permission.denied", (status, code)
        else:
            assert (status, code) == (403, "permission.denied")
        return
    if expected_allowed(subject, declaration.permission):
        assert code != "permission.denied" and status != 401, (status, code)
        if subject.kind != "anonymous":
            assert not (status == 403 and code in {None, "not_authenticated"}), (status, code)
    elif subject.kind == "anonymous":
        assert status in {401, 403}, status
    else:
        scope = catalogue.get(declaration.permission).scope
        if subject.kind == "platform" and scope == Scope.ORGANISATION:
            assert status == 404  # not in the organisation: it does not exist for them
        else:
            assert (status, code) == (403, "permission.denied")


# ---- the matrix is generated, complete and meaningful ----------------------------------------


def test_every_endpoint_method_is_in_the_matrix() -> None:
    assert ENDPOINTS, "no endpoints found"
    covered = {(d.route, d.method) for d in ENDPOINTS}
    assert len(CASES) == len(covered) * len(SUBJECTS)
    assert ("api/v1/o/<uuid:org>/roles", "POST") in covered


def test_every_system_role_is_a_subject() -> None:
    assert {(s.kind, s.key) for s in SUBJECTS if s.key} == {
        ({"organisation": "member", "practice": "practice", "platform": "platform"}[r.scope], r.key)
        for r in SYSTEM_ROLES
    }


def test_no_practice_scope_endpoint_yet() -> None:
    """The matrix handles organisation and platform keys; practice keys need an acting practice."""
    practice = [
        d
        for d in ENDPOINTS
        if d.permission not in (PUBLIC, AUTHENTICATED, None)
        and catalogue.get(d.permission).scope == Scope.PRACTICE
    ]
    assert practice == [], "a practice-scope endpoint exists: extend expected_allowed/sign_in"


def test_each_organisation_key_splits_the_roles() -> None:
    """Every organisation key on an endpoint is allowed to some roles and refused to others —
    except ``organisation.profile.view``, which every role includes by design (A-03-T03), and
    ``purchases.expenses.own`` (E-04-T08): everyone may claim expenses, the rows are scoped."""
    keys = {
        d.permission
        for d in ENDPOINTS
        if d.permission not in (PUBLIC, AUTHENTICATED, None)
        and catalogue.get(d.permission).scope == Scope.ORGANISATION
    } - {PROFILE_VIEW, "purchases.expenses.own"}
    assert keys
    members = [s for s in SUBJECTS if s.kind == "member"]
    for key in keys:
        verdicts = {expected_allowed(s, key) for s in members}
        assert verdicts == {True, False}, key


def test_routes_are_found_by_their_written_form() -> None:
    for declaration in ENDPOINTS:
        assert declaration.route in _ROUTES
        assert not re.search(r"\(\?P<", declaration.route)  # path() routes, not raw regexes
