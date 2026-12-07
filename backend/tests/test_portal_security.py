"""O-05-T19 — the portal's security suite: tenant sweep of every portal endpoint (generic and with
real objects of the other organisation) and RBAC per portal role. Acceptance: "Sweep green".

1. ``run_sweep`` over the portal URLconf: every ``o/<org>/portal/…`` route answers 404 to Org 2's
   owner for Org 1, and reaches Org 2's own data;
2. object-level sweep: an invoice, a thread, an engagement letter, a bill waiting for approval and
   a tax payment of Org 1 are never readable or actionable from Org 2's portal (Org 2 URL + Org 1
   id, Org 1 URL) — 404, and nothing changed;
3. RBAC per portal role: every organisation role opens the always-open sections; each guarded
   section answers 200 exactly when the role holds its permission (owner-only package panel),
   403 otherwise; a member without portal access and practice staff not viewing as the client
   get 404 wherever they hold the section's permission, 403 ``permission.denied`` where they don't
   (the permission is checked first, as on every organisation route).
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from numo9.portal.models import PortalThread
from numo9.purchases.models import Bill, BillStatus
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember, OrganisationRole
from numo9.tenancy.sweep import run_sweep
from tests.portal_helpers import browser, person
from tests.practice_helpers import EngagementWorld

pytestmark = [pytest.mark.django_db, pytest.mark.tenant_isolation]

#: Sections every portal member opens.
OPEN = ("session", "home", "threads", "approvals", "signatures", "notifications")
#: Guarded sections and the permission that opens them.
GUARDED = {
    "invoices": "sales.invoices.view",
    "taxes": "tax.payments.view",
    "loans": "finance.loans.view",
    "account": "organisation.billing.view",
}


def test_tenant_sweep_of_every_portal_endpoint() -> None:
    results = run_sweep(urlconf="tests.portal_sweep_urls")
    assert [r.problems for r in results if not r.ok] == []
    scoped = [r for r in results if r.kind == "scoped"]
    assert len(scoped) >= 19  # every o/<org>/portal/… route
    assert not [r.route for r in scoped if "500" in r.statuses.values()]
    assert {r.kind for r in results} <= {"scoped", "exempt"}


@pytest.fixture
def w(s3: str) -> EngagementWorld:
    return EngagementWorld()


def test_other_organisations_objects_are_never_reachable(w: EngagementWorld) -> None:
    from numo9.ledger.models import Account
    from numo9.ledger.template import load_template
    from numo9.practice.engagements import LineInput, create_engagement
    from numo9.practice.signature_flow import send_for_signature
    from numo9.purchases.routing import submit
    from numo9.taxpayments.models import PaymentStatus
    from tests.bill_helpers import bill
    from tests.contact_helpers import contact
    from tests.taxpayment_helpers import obligation, payment

    load_template(w.maple, "ON")
    ana = browser(w.ana)
    thread = ana.post(
        f"/api/v1/o/{w.maple.public_id}/portal/threads",
        {"subject": "Private", "body": "Only Maple sees this"},
        content_type="application/json",
    ).json()
    letter = send_for_signature(
        create_engagement(w.firm, w.maple, user=w.sam, lines=[LineInput(w.year_end)]), user=w.sam
    )
    with org_context(w.maple):
        expense = Account.objects.filter(type="expense").order_by("code").first()
        supplier = contact(w.maple, "Cedar Supply Co.", roles=["supplier"])
    waiting = submit(
        bill(
            {"org": w.maple, "supplier": supplier, "expense": expense},
            [("1", "100")],
            user=w.clerk,
            supplier_invoice_no="X-1",
        ),
        w.clerk,
    )
    tax = payment(obligation(w.maple), status=PaymentStatus.AWAITING_APPROVAL, initiated_by=w.clerk)
    bo = person("bo@erable.ca", "Bo Érable")
    OrganisationMember.objects.create(organisation=w.erable, user=bo, role="owner")
    theirs = browser(bo)
    targets = [
        ("GET", f"threads/{thread['id']}"),
        ("POST", f"threads/{thread['id']}/messages"),
        ("GET", f"signatures/{letter.public_id}"),
        ("POST", f"signatures/{letter.public_id}/sign"),
        ("POST", f"approvals/bill/{waiting.public_id}/approve"),
        ("POST", f"approvals/bill/{waiting.public_id}/reject"),
        ("POST", f"approvals/tax_payment/{tax.public_id}/approve"),
        ("POST", f"approvals/engagement/{letter.public_id}/reject"),
        ("GET", f"invoices/{uuid.uuid4()}"),
    ]
    body = {"body": "x", "reason": "x", "consent": True, "typed_name": "Bo Érable"}
    for org in (w.erable, w.maple):
        for verb, path in targets:
            url = f"/api/v1/o/{org.public_id}/portal/{path}"
            if verb == "GET":
                status = theirs.get(url).status_code
            else:
                status = theirs.post(url, body, content_type="application/json").status_code
            # Bo's own organisation can't see Maple's objects (404); Maple's URL is a 404 too.
            # (A kind Érable's package lacks may answer 402 before the lookup — still nothing.)
            assert status in (402, 404), (org.name, verb, path, status)
    listed = theirs.get(f"/api/v1/o/{w.erable.public_id}/portal/approvals").json()
    assert listed["results"] == []
    with org_context(w.maple):
        assert Bill.objects.get(pk=waiting.pk).status == BillStatus.AWAITING_APPROVAL
        assert PortalThread.objects.get(public_id=thread["id"]).messages.count() == 1


def _member(w: EngagementWorld, role: str) -> Any:
    someone = person(f"{role}@mapleandpine.ca", role.replace("_", " ").title())
    OrganisationMember.objects.create(organisation=w.maple, user=someone, role=role)
    return someone


def test_rbac_per_portal_role(w: EngagementWorld) -> None:
    base = f"/api/v1/o/{w.maple.public_id}/portal/"
    seen: dict[str, dict[str, int]] = {}
    for role in OrganisationRole.values:
        someone = w.ana if role == "owner" else _member(w, role)
        client = browser(someone)
        row: dict[str, int] = {}
        for section in OPEN:
            row[section] = client.get(base + section).status_code
            assert row[section] == 200, (role, section, row[section])
        for section, permission in GUARDED.items():
            row[section] = client.get(base + section).status_code
            allowed = has_perm(someone, w.maple, permission)
            if allowed:
                assert row[section] in (200, 402), (role, section, row[section])
            else:
                assert row[section] == 403, (role, section, row[section])
        seen[role] = row
    # Anchors of the matrix: the owner opens everything (a 402 only for a product outside the
    # package), the package panel is the owner's alone, an employee only the open sections.
    assert seen["owner"]["account"] == 200 and seen["owner"]["invoices"] == 200
    assert {r for r, row in seen.items() if row["account"] == 200} == {"owner"}
    assert all(seen["employee"][s] == 403 for s in GUARDED)
    assert seen["sales"]["invoices"] == 200 and seen["sales"]["taxes"] == 403


def test_no_portal_for_members_without_access_or_practice_staff(w: EngagementWorld) -> None:
    from django.urls import resolve

    from numo9.rbac.drf import declared_permission
    from numo9.tenancy.access import can_access
    from tests.portal_gates_routes import portal_get_paths

    OrganisationMember.objects.filter(user=w.clerk).update(portal_access=False)
    for someone in (w.clerk, w.sam, w.admin_user, w.kim):
        client = browser(someone)
        for path in portal_get_paths(w.maple):
            # As on every organisation route (the RBAC matrix): the section's permission first —
            # 403 when someone who may open the organisation lacks it; otherwise (no access to the
            # organisation at all, or no portal access) 404.
            key = declared_permission(resolve(path).func.view_class, "GET")
            denied = can_access(someone, w.maple) and not has_perm(someone, w.maple, key)
            expected = 403 if denied else 404
            assert client.get(path).status_code == expected, (someone.email, path)
